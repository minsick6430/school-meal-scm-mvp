"""Monthly NEIS collector writing directly to zstd Parquet partitions.

Reuses `etl/fetch_neis.py` v2.5.5 helpers (concurrent per-school SD_SCHUL_CODE,
max_workers=8, 5xx retry, ERROR-* fail-fast guard, INFO-200 as normal empty).
Reads `dim_school_bridge` read-only from SQLite (never modifies scm_mvp.db / .db.gz)
and upserts into:
  - `<data-dir>/meals/YYYY-MM.parquet`
  - `<data-dir>/schedules/YYYY-MM.parquet`
  - `<data-dir>/manifest.json`

Usage:
    python etl/fetch_neis_monthly.py --year-month 2026-12 --office F10 --dry-run
    python etl/fetch_neis_monthly.py --year-month 2026-12 --office F10 --db data/scm_mvp.db
"""
from __future__ import annotations

import argparse
import calendar
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_access.parquet_store import (
    DEFAULT_DATA_DIR,
    normalize_year_month,
    rebuild_month_manifest,
    upsert_meals_month,
    upsert_schedules_month,
)
from db import DEFAULT_DB_PATH
from etl.fetch_neis import (
    NeisRateLimitError,
    NeisReadOnlyClient,
    _load_office_bridge_sets,
    aggregate_schedule_rows,
    iter_yyyymmdd,
)
from etl.guardrails import (
    classify_potato_signal,
    clean_menu_text,
    detect_orplc_quality_flag,
    enforce_meal_code,
    normalize_origin_text,
    parse_nullable_float,
    parse_nullable_int,
)


def month_date_bounds(year_month: str) -> tuple[str, str]:
    """Return (YYYYMM01, YYYYMM<last_day>) for a given YYYY-MM string."""
    ym = normalize_year_month(year_month)
    y = int(ym[:4])
    m = int(ym[5:7])
    last_day = calendar.monthrange(y, m)[1]
    return f"{y:04d}{m:02d}01", f"{y:04d}{m:02d}{last_day:02d}"


def _transform_meal_row(row: dict[str, Any], load_dtm: str) -> dict[str, Any] | None:
    neis_code = str(row.get("SD_SCHUL_CODE", "")).strip()
    atpt_code = str(row.get("ATPT_OFCDC_SC_CODE", "")).strip()
    meal_date = str(row.get("MLSV_YMD", "")).strip()
    if not neis_code or not meal_date:
        return None
    menu_raw = str(row.get("DDISH_NM", "")).strip()
    orplc_raw = str(row.get("ORPLC_INFO", "")).strip()
    cal_info = str(row.get("CAL_INFO", "")).replace("Kcal", "").replace("kcal", "").strip()
    return {
        "neis_code": neis_code,
        "atpt_code": atpt_code,
        "meal_date": meal_date,
        "meal_code": enforce_meal_code(row.get("MMEAL_SC_CODE")),
        "mlsv_fgr": parse_nullable_int(row.get("MLSV_FGR")),
        "menu_raw": menu_raw,
        "menu_clean": clean_menu_text(menu_raw),
        "potato_signal": classify_potato_signal(menu_raw),
        "orplc_raw": orplc_raw,
        "orplc_clean": normalize_origin_text(orplc_raw),
        "orplc_quality_flag": detect_orplc_quality_flag(orplc_raw),
        "cal_kcal": parse_nullable_float(cal_info),
        "load_dtm": load_dtm,
    }


def _transform_sched_agg(agg: dict[str, Any], load_dtm: str) -> dict[str, Any]:
    return {
        "neis_code": str(agg.get("neis_code") or "").strip(),
        "atpt_code": str(agg.get("atpt_code") or "").strip(),
        "aa_ymd": str(agg.get("aa_ymd") or "").strip(),
        "api_result_code": str(agg.get("api_result_code") or "INFO-000"),
        "is_normal_school_day": int(agg.get("is_normal_school_day") or 0),
        "raw_row_count": int(agg.get("raw_row_count") or 0),
        "event_names_json": json.dumps(agg.get("event_names") or [], ensure_ascii=False),
        "sbtr_types_json": json.dumps(agg.get("sbtr_types") or [], ensure_ascii=False),
        "grade_flags_json": json.dumps(agg.get("grade_flags") or {}, ensure_ascii=False),
        "meal_rule_summary": agg.get("meal_rule_summary"),
        "breakfast_served": agg.get("breakfast_served"),
        "lunch_served": agg.get("lunch_served"),
        "dinner_served": agg.get("dinner_served"),
        "load_dtm": load_dtm,
    }


def collect_office_month_to_parquet(
    year_month: str,
    office_code: str,
    db_path: Path | str = DEFAULT_DB_PATH,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    workers: int = 8,
    dry_run: bool = False,
    schedule_key: str | None = None,
    meal_key: str | None = None,
) -> dict[str, Any]:
    """Fetch a single `(year_month, office_code)` window into zstd Parquet partitions (DB is read-only)."""
    ym = normalize_year_month(year_month)
    atpt_code = str(office_code or "").strip().upper()
    from_ymd, to_ymd = month_date_bounds(ym)
    dates = iter_yyyymmdd(from_ymd, to_ymd)

    uri = f"file:{Path(db_path).resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        target_codes, unmatched_cnt, non_target_cnt = _load_office_bridge_sets(conn, atpt_code)
    finally:
        conn.close()

    sorted_codes = sorted(target_codes)
    if dry_run:
        return {
            "status": "DRY_RUN",
            "year_month": ym,
            "office_code": atpt_code,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "matched_target_schools": len(sorted_codes),
            "unmatched_in_bridge": unmatched_cnt,
            "code25_or_non_target_in_bridge": non_target_cnt,
        }

    client = NeisReadOnlyClient()
    if schedule_key:
        client.keys["SchoolSchedule"] = str(schedule_key).strip()
    if meal_key:
        client.keys["mealServiceDietInfo"] = str(meal_key).strip()

    def _fetch_one(neis_code: str) -> tuple[str, str, list[dict[str, Any]], str, list[dict[str, Any]], str | None]:
        try:
            sc_code, sched_raw = client.fetch_schedule(atpt_code, neis_code, from_ymd, to_ymd)
            ml_code, meal_raw = client.fetch_meals(atpt_code, neis_code, from_ymd, to_ymd)
            if str(sc_code).startswith("ERROR-"):
                msg = client.last_result_message.get("SchoolSchedule", "")
                return neis_code, sc_code, [], ml_code, [], f"SchoolSchedule {sc_code}: {msg}"
            if str(ml_code).startswith("ERROR-"):
                msg = client.last_result_message.get("mealServiceDietInfo", "")
                return neis_code, sc_code, sched_raw, ml_code, [], f"mealServiceDietInfo {ml_code}: {msg}"
            return neis_code, sc_code, sched_raw, ml_code, meal_raw, None
        except NeisRateLimitError:
            raise
        except Exception as exc:
            return neis_code, "ERROR", [], "ERROR", [], str(exc)

    load_dtm = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    meal_records: list[dict[str, Any]] = []
    sched_records: list[dict[str, Any]] = []
    ok_cnt = 0
    fail_cnt = 0
    first_err: str | None = None

    with ThreadPoolExecutor(max_workers=max(1, min(16, int(workers)))) as pool:
        futures = {pool.submit(_fetch_one, sc): sc for sc in sorted_codes}
        for fut in as_completed(futures):
            neis_code, sc_code, sched_raw, ml_code, meal_raw, err = fut.result()
            if err:
                fail_cnt += 1
                if first_err is None:
                    first_err = f"{neis_code}: {err}"
                continue
            ok_cnt += 1

            for m_row in meal_raw:
                t_row = _transform_meal_row(m_row, load_dtm)
                if t_row is not None:
                    meal_records.append(t_row)

            by_date: dict[str, list[dict[str, Any]]] = {}
            for s_row in sched_raw:
                ymd = str(s_row.get("AA_YMD", "")).strip()
                if ymd:
                    by_date.setdefault(ymd, []).append(s_row)
            for ymd in dates:
                day_rows = by_date.get(ymd) or []
                day_code = "INFO-000" if day_rows else "INFO-200"
                agg = aggregate_schedule_rows(atpt_code, neis_code, ymd, day_code, day_rows)
                sched_records.append(_transform_sched_agg(agg, load_dtm))

    meals_total = upsert_meals_month(ym, meal_records, data_dir=data_dir)
    sched_total = upsert_schedules_month(ym, sched_records, data_dir=data_dir)
    rebuild_month_manifest(ym, data_dir=data_dir)

    return {
        "status": "SUCCESS" if fail_cnt == 0 else ("ERROR" if ok_cnt == 0 and sorted_codes else "PARTIAL"),
        "year_month": ym,
        "office_code": atpt_code,
        "date_range": {"from": from_ymd, "to": to_ymd},
        "schools_attempted": len(sorted_codes),
        "schools_succeeded": ok_cnt,
        "schools_failed": fail_cnt,
        "first_error": first_err,
        "meal_rows_written": len(meal_records),
        "meal_partition_total": meals_total,
        "sched_rows_written": len(sched_records),
        "sched_partition_total": sched_total,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect one (YYYY-MM, office_code) NEIS window into monthly zstd Parquet.")
    parser.add_argument("--year-month", required=True, help="Target month (YYYY-MM)")
    parser.add_argument("--office", required=True, help="Office code (e.g. F10, J10)")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Read-only SQLite DB path for dim_school_bridge lookup")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Target data directory for Parquet & manifest.json")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent worker count (default: 8)")
    parser.add_argument("--dry-run", action="store_true", help="Report target schools without calling NEIS API")
    args = parser.parse_args(argv)

    res = collect_office_month_to_parquet(
        year_month=args.year_month,
        office_code=args.office,
        db_path=args.db,
        data_dir=args.data_dir,
        workers=args.workers,
        dry_run=args.dry_run,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["status"] in {"SUCCESS", "DRY_RUN", "PARTIAL"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
