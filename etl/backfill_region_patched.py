"""Idempotent, non-destructive backfill for dim_school_bridge.region_patched_flag.

Updates ONLY `region_patched_flag` and `region_patched_reason` on matching schools
from raw 2026 학교알리미 CSVs — NEVER modifies or deletes `fact_meal_daily`,
`fact_schedule_daily`, or `fact_school_annual`.

Usage:
    python etl/backfill_region_patched.py --dry-run
    python etl/backfill_region_patched.py --raw-dir data/raw --db data/scm_mvp.db
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import DEFAULT_DB_PATH
from etl.load_schoolinfo import (
    _concat_group,
    _discover_raw_groups,
    _extract_group_dict,
    _find_col,
    _patch_region_with_reason,
    ensure_region_patch_columns,
)


def backfill_region_patched(
    raw_dir: Path | str = PROJECT_ROOT / "data" / "raw",
    db_path: Path | str = DEFAULT_DB_PATH,
    dry_run: bool = False,
) -> dict[str, Any]:
    raw_path = Path(raw_dir)
    groups = _discover_raw_groups(raw_path)
    if not groups.get("students"):
        return {
            "status": "NO_RAW_CSVS",
            "raw_dir": str(raw_path),
            "patched_count": 0,
            "updated_rows": 0,
            "schools": [],
        }

    stu_df, _ = _concat_group(groups["students"])
    ms_df, _ = _concat_group(groups.get("meal_status") or [])
    stf_df, _ = _concat_group(groups.get("staff") or [])
    set_df, _ = _concat_group(groups.get("settlement") or [])

    if stu_df is None or stu_df.empty:
        return {"status": "EMPTY_STUDENTS_CSV", "patched_count": 0, "updated_rows": 0, "schools": []}

    stu_key = _find_col(stu_df, ["학교코드", "정보공시학교코드", "schoolinfo_code"])
    ms_key = _find_col(ms_df, ["학교코드", "정보공시학교코드", "schoolinfo_code"]) if ms_df is not None else None
    stf_key = _find_col(stf_df, ["학교코드", "정보공시학교코드", "schoolinfo_code"]) if stf_df is not None else None
    set_key = _find_col(set_df, ["학교코드", "정보공시학교코드", "schoolinfo_code"]) if set_df is not None else None

    if not stu_key:
        raise ValueError(f"Could not find schoolinfo_code column in students CSV: {list(stu_df.columns)[:20]}")

    stu_name_col = _find_col(stu_df, ["학교명", "school_name"])
    stu_org_col = _find_col(stu_df, ["관할교육청", "시도교육청", "소속교육청", "교육청명"])
    stu_region_col = _find_col(stu_df, ["지역", "시도명", "시군구", "지역명"])
    ms_region_col = _find_col(ms_df, ["지역", "시도명", "시군구", "지역명"]) if ms_df is not None else None
    stf_region_col = _find_col(stf_df, ["지역", "시도명", "시군구", "지역명"]) if stf_df is not None else None
    set_region_col = _find_col(set_df, ["지역", "시도명", "시군구", "지역명"]) if set_df is not None else None

    ms_map = _extract_group_dict(ms_df, ms_key)
    stf_map = _extract_group_dict(stf_df, stf_key)
    set_map = _extract_group_dict(set_df, set_key)

    patched_schools: list[dict[str, Any]] = []
    seen: set[str] = set()
    for _, stu_row in stu_df.iterrows():
        code = str(stu_row.get(stu_key, "")).strip()
        if not code or code in seen or code.lower() == "nan":
            continue
        seen.add(code)

        ms_row = ms_map.get(code)
        stf_row = stf_map.get(code)
        set_row = set_map.get(code)
        ju_org_nm = str(stu_row.get(stu_org_col, "")).strip() if stu_org_col else None
        raw_region = str(stu_row.get(stu_region_col, "")).strip() if stu_region_col else None
        fb_regions = [
            str(ms_row.get(ms_region_col, "")).strip() if ms_region_col and ms_row else None,
            str(stf_row.get(stf_region_col, "")).strip() if stf_region_col and stf_row else None,
            str(set_row.get(set_region_col, "")).strip() if set_region_col and set_row else None,
        ]
        region_patched, was_patched, reason = _patch_region_with_reason(raw_region, fb_regions, ju_org_nm)
        if was_patched:
            patched_schools.append(
                {
                    "schoolinfo_code": code,
                    "school_name": str(stu_row.get(stu_name_col, "")).strip() if stu_name_col else "",
                    "region_patched": region_patched or "",
                    "reason": reason or "자동 보정",
                }
            )

    updated_rows = 0
    if not dry_run:
        conn = sqlite3.connect(str(db_path))
        try:
            ensure_region_patch_columns(conn)
            conn.execute("UPDATE dim_school_bridge SET region_patched_flag = 0, region_patched_reason = NULL")
            for item in patched_schools:
                cur = conn.execute(
                    """
                    UPDATE dim_school_bridge
                    SET region_patched_flag = 1,
                        region_patched_reason = ?
                    WHERE schoolinfo_code = ?
                    """,
                    (item["reason"], item["schoolinfo_code"]),
                )
                updated_rows += max(0, int(cur.rowcount or 0))
            conn.commit()
        finally:
            conn.close()

    return {
        "status": "DRY_RUN" if dry_run else "SUCCESS",
        "raw_dir": str(raw_path),
        "db_path": str(db_path),
        "patched_count": len(patched_schools),
        "updated_rows": updated_rows,
        "schools": patched_schools,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backfill dim_school_bridge.region_patched_flag without touching NEIS facts.")
    parser.add_argument("--raw-dir", default=str(PROJECT_ROOT / "data" / "raw"), help="Directory containing 2026 학교알리미 CSVs")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to SQLite DB (decompressed scm_mvp.db)")
    parser.add_argument("--dry-run", action="store_true", help="Report patched schools without writing to DB")
    args = parser.parse_args(argv)

    res = backfill_region_patched(args.raw_dir, args.db, dry_run=args.dry_run)
    print(f"[{res['status']}] patched={res['patched_count']} updated_rows={res['updated_rows']}")
    for s in res["schools"]:
        print(f"  - {s['schoolinfo_code']} | {s['school_name']} | {s['region_patched']} ({s['reason']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
