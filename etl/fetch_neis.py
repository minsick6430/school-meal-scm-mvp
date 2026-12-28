"""Read-only NEIS Open API fetcher (v1.1.0) — CLI runner, pagination & INFO-200 expansion.

Endpoints (read-only GET):
  - schoolInfo
  - SchoolSchedule
  - mealServiceDietInfo

Privacy & Safety Rules:
  - Never hardcode or print API keys. Reads exclusively from environment / .env:
      NEIS_SCHOOL_INFO_KEY, NEIS_SCHEDULE_KEY, NEIS_MEAL_KEY
  - Handles INFO-000 (OK), INFO-200 (no data -> full date-range expansion as normal school days),
    and ERROR-337 (daily rate limit exceeded -> graceful stop with RATE_LIMITED audit log).
  - Existing GPT / Apps Script pipelines remain untouched (read-only connector only).

Usage examples:
    python etl/fetch_neis.py --preset verified6 --dry-run
    python etl/fetch_neis.py --preset verified6 --from 20261116 --to 20261122
    python etl/fetch_neis.py --atpt J10 --code 7530112 --name 이천고등학교 --from 20261116 --to 20261122
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any

from dotenv import load_dotenv
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import DEFAULT_DB_PATH, get_connection, init_schema
from etl.guardrails import (
    classify_potato_signal,
    clean_menu_text,
    clean_postal_code,
    detect_orplc_quality_flag,
    enforce_meal_code,
    normalize_origin_text,
    parse_nullable_float,
    parse_nullable_int,
)

load_dotenv(PROJECT_ROOT / ".env")

NEIS_BASE_URL = "https://open.neis.go.kr/hub"
DEFAULT_FROM_YMD = "20261116"
DEFAULT_TO_YMD = "20261122"
DEFAULT_PAUSE_SEC = 0.25
DEFAULT_PAGE_SIZE = 1000
MAX_PAGES_PER_QUERY = 20
MAX_BULK_PAGES = 100
MAX_HTTP_RETRIES = 3
RETRY_BASE_SEC = 0.5

VERIFIED6_SCHOOLS: list[dict[str, str]] = [
    {"atpt_code": "J10", "sd_schul_code": "7530112", "name": "이천고등학교"},
    {"atpt_code": "J10", "sd_schul_code": "7621034", "name": "지도중학교"},
    {"atpt_code": "J10", "sd_schul_code": "7631209", "name": "가내초등학교"},
    {"atpt_code": "J10", "sd_schul_code": "7530977", "name": "고양국제고등학교"},
    {"atpt_code": "B10", "sd_schul_code": "7061086", "name": "서울한남초등학교"},
    {"atpt_code": "P10", "sd_schul_code": "8321090", "name": "상산고등학교"},
]


class NeisRateLimitError(RuntimeError):
    """Raised when NEIS returns ERROR-337 (daily traffic limit exceeded)."""


def _redact_secrets(text: str, secrets: list[str]) -> str:
    masked = str(text)
    for sec in secrets:
        if sec and len(sec) >= 4:
            masked = masked.replace(sec, "***REDACTED***")
    return masked


def iter_yyyymmdd(from_ymd: str, to_ymd: str) -> list[str]:
    """Return inclusive list of YYYYMMDD date strings between from_ymd and to_ymd."""
    start = date(int(from_ymd[0:4]), int(from_ymd[4:6]), int(from_ymd[6:8]))
    end = date(int(to_ymd[0:4]), int(to_ymd[4:6]), int(to_ymd[6:8]))
    if end < start:
        raise ValueError(f"Invalid date range: from_ymd ({from_ymd}) > to_ymd ({to_ymd})")
    out: list[str] = []
    cur = start
    while cur <= end:
        out.append(cur.strftime("%Y%m%d"))
        cur += timedelta(days=1)
    return out


def env_key_status() -> dict[str, str]:
    """Return SET / MISSING status for each NEIS env var without ever exposing key values."""
    return {
        "NEIS_SCHOOL_INFO_KEY": "SET" if os.getenv("NEIS_SCHOOL_INFO_KEY", "").strip() else "MISSING",
        "NEIS_SCHEDULE_KEY": "SET" if os.getenv("NEIS_SCHEDULE_KEY", "").strip() else "MISSING",
        "NEIS_MEAL_KEY": "SET" if os.getenv("NEIS_MEAL_KEY", "").strip() else "MISSING",
    }


class NeisReadOnlyClient:
    """Minimal read-only NEIS Open API client with automatic pIndex pagination."""

    def __init__(
        self,
        timeout_sec: int = 15,
        page_size: int = DEFAULT_PAGE_SIZE,
        max_pages: int = MAX_PAGES_PER_QUERY,
        pause_sec: float = DEFAULT_PAUSE_SEC,
    ) -> None:
        self.timeout_sec = timeout_sec
        self.page_size = page_size
        self.max_pages = max_pages
        self.pause_sec = pause_sec
        self.keys = {
            "schoolInfo": os.getenv("NEIS_SCHOOL_INFO_KEY", "").strip(),
            "SchoolSchedule": os.getenv("NEIS_SCHEDULE_KEY", "").strip(),
            "mealServiceDietInfo": os.getenv("NEIS_MEAL_KEY", "").strip(),
        }
        self.last_result_message: dict[str, str] = {}

    def _secret_values(self) -> list[str]:
        return [v for v in self.keys.values() if v]

    def _get_page(
        self, endpoint: str, params: dict[str, Any], p_index: int
    ) -> tuple[str, list[dict[str, Any]], int | None]:
        api_key = self.keys.get(endpoint, "")
        if not api_key:
            raise EnvironmentError(
                f"환경변수 키가 설정되지 않았습니다 ({endpoint}). .env.example을 복사해 .env를 설정하세요."
            )

        query = {
            "KEY": api_key,
            "Type": "json",
            "pIndex": p_index,
            "pSize": self.page_size,
            **params,
        }
        payload: dict[str, Any] | None = None
        last_err: Exception | None = None
        for attempt in range(1, MAX_HTTP_RETRIES + 1):
            try:
                resp = requests.get(f"{NEIS_BASE_URL}/{endpoint}", params=query, timeout=self.timeout_sec)
                if resp.status_code >= 500 and attempt < MAX_HTTP_RETRIES:
                    last_err = requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
                    time.sleep(RETRY_BASE_SEC * (2 ** (attempt - 1)))
                    continue
                resp.raise_for_status()
                payload = resp.json()
                break
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_err = exc
                if attempt < MAX_HTTP_RETRIES:
                    time.sleep(RETRY_BASE_SEC * (2 ** (attempt - 1)))
                    continue
            except requests.RequestException as exc:
                last_err = exc
                break
        if payload is None:
            raise requests.RequestException(_redact_secrets(str(last_err or "NEIS request failed"), self._secret_values())) from None

        # Case 1: Error / INFO-200 at top-level RESULT
        if "RESULT" in payload:
            res_obj = payload["RESULT"] if isinstance(payload["RESULT"], dict) else {}
            code = str(res_obj.get("CODE", "UNKNOWN"))
            msg = _redact_secrets(str(res_obj.get("MESSAGE", "")), self._secret_values())
            self.last_result_message[endpoint] = msg
            if code == "ERROR-337":
                raise NeisRateLimitError("NEIS API ERROR-337: 일일 트래픽 제한 도달 — 안전 중단")
            return code, [], 0

        # Case 2: Standard data wrapper
        blocks = payload.get(endpoint, [])
        if not blocks or len(blocks) < 2:
            return "INFO-200", [], 0

        head = blocks[0].get("head", [])
        result_code = "INFO-000"
        list_total_count: int | None = None
        for item in head:
            if "RESULT" in item:
                res_obj = item["RESULT"] if isinstance(item["RESULT"], dict) else {}
                result_code = str(res_obj.get("CODE", "INFO-000"))
                self.last_result_message[endpoint] = _redact_secrets(
                    str(res_obj.get("MESSAGE", "")), self._secret_values()
                )
            if "list_total_count" in item:
                try:
                    list_total_count = int(item["list_total_count"])
                except (ValueError, TypeError):
                    list_total_count = None

        if result_code == "ERROR-337":
            raise NeisRateLimitError("NEIS API ERROR-337: 일일 트래픽 제한 도달 — 안전 중단")

        rows = blocks[1].get("row", [])
        return result_code, rows, list_total_count

    def _get(self, endpoint: str, params: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        """Fetch all pages via automatic pIndex pagination (capped at self.max_pages)."""
        all_rows: list[dict[str, Any]] = []
        last_code = "INFO-200"

        for p_index in range(1, self.max_pages + 1):
            code, rows, total_count = self._get_page(endpoint, params, p_index)
            last_code = code
            if p_index == 1 and (code == "INFO-200" or not rows):
                return code, []
            if code != "INFO-000" and not rows:
                return code, all_rows
            all_rows.extend(rows)

            if len(rows) < self.page_size:
                break
            if total_count is not None and len(all_rows) >= total_count:
                break
            if self.pause_sec > 0:
                time.sleep(self.pause_sec)

        return ("INFO-000" if all_rows else last_code), all_rows

    def fetch_school_info(self, atpt_code: str, sd_schul_code: str) -> tuple[str, list[dict[str, Any]]]:
        return self._get(
            "schoolInfo",
            {"ATPT_OFCDC_SC_CODE": atpt_code, "SD_SCHUL_CODE": sd_schul_code},
        )

    def fetch_schedule(
        self, atpt_code: str, sd_schul_code: str, from_ymd: str, to_ymd: str
    ) -> tuple[str, list[dict[str, Any]]]:
        return self._get(
            "SchoolSchedule",
            {
                "ATPT_OFCDC_SC_CODE": atpt_code,
                "SD_SCHUL_CODE": sd_schul_code,
                "AA_FROM_YMD": from_ymd,
                "AA_TO_YMD": to_ymd,
            },
        )

    def fetch_meals(
        self, atpt_code: str, sd_schul_code: str, from_ymd: str, to_ymd: str
    ) -> tuple[str, list[dict[str, Any]]]:
        return self._get(
            "mealServiceDietInfo",
            {
                "ATPT_OFCDC_SC_CODE": atpt_code,
                "SD_SCHUL_CODE": sd_schul_code,
                "MLSV_FROM_YMD": from_ymd,
                "MLSV_TO_YMD": to_ymd,
            },
        )

    def fetch_schedule_by_office(
        self, atpt_code: str, from_ymd: str, to_ymd: str
    ) -> tuple[str, list[dict[str, Any]]]:
        """Bulk fetch SchoolSchedule for an entire education office (pSize=1000, paginated)."""
        orig_max = self.max_pages
        self.max_pages = max(self.max_pages, MAX_BULK_PAGES)
        try:
            return self._get(
                "SchoolSchedule",
                {
                    "ATPT_OFCDC_SC_CODE": atpt_code,
                    "AA_FROM_YMD": from_ymd,
                    "AA_TO_YMD": to_ymd,
                },
            )
        finally:
            self.max_pages = orig_max

    def fetch_meals_by_office(
        self, atpt_code: str, from_ymd: str, to_ymd: str
    ) -> tuple[str, list[dict[str, Any]]]:
        """Bulk fetch mealServiceDietInfo for an entire education office (pSize=1000, paginated)."""
        orig_max = self.max_pages
        self.max_pages = max(self.max_pages, MAX_BULK_PAGES)
        try:
            return self._get(
                "mealServiceDietInfo",
                {
                    "ATPT_OFCDC_SC_CODE": atpt_code,
                    "MLSV_FROM_YMD": from_ymd,
                    "MLSV_TO_YMD": to_ymd,
                },
            )
        finally:
            self.max_pages = orig_max


def aggregate_schedule_rows(
    atpt_code: str,
    neis_code: str,
    aa_ymd: str,
    api_result_code: str,
    raw_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deduplicate NEIS SchoolSchedule rows to (neis_code × aa_ymd) grain.

    INFO-200 (no data) is treated explicitly as a normal school day (is_normal_school_day=1).
    """
    if api_result_code == "INFO-200" or not raw_rows:
        return {
            "neis_code": neis_code,
            "atpt_code": atpt_code,
            "aa_ymd": aa_ymd,
            "api_result_code": "INFO-200",
            "is_normal_school_day": 1,
            "raw_row_count": 0,
            "event_names_json": json.dumps([], ensure_ascii=False),
            "sbtr_types_json": json.dumps(["해당없음"], ensure_ascii=False),
            "grade_flags_json": json.dumps({}, ensure_ascii=False),
            "meal_rule_summary": "INFO-200 (행사 없음 → 정상 등교일 간주)",
        }

    event_names: list[str] = []
    sbtr_types: list[str] = []
    grade_flags: dict[str, bool] = defaultdict(bool)

    for row in raw_rows:
        ev = str(row.get("EVENT_NM", "")).strip()
        if ev and ev not in event_names:
            event_names.append(ev)
        sb = str(row.get("SBTR_DD_SC_NM", "")).strip()
        if sb and sb not in sbtr_types:
            sbtr_types.append(sb)
        for grade_key in (
            "ONE_GRADE_EVENT_YN",
            "TW_GRADE_EVENT_YN",
            "THREE_GRADE_EVENT_YN",
            "FR_GRADE_EVENT_YN",
            "FIV_GRADE_EVENT_YN",
            "SIX_GRADE_EVENT_YN",
        ):
            if str(row.get(grade_key, "")).strip().upper() == "Y":
                grade_flags[grade_key] = True

    is_closed = any(sb in {"휴업일", "공휴일"} for sb in sbtr_types)
    return {
        "neis_code": neis_code,
        "atpt_code": atpt_code,
        "aa_ymd": aa_ymd,
        "api_result_code": api_result_code,
        "is_normal_school_day": 0 if is_closed else 1,
        "raw_row_count": len(raw_rows),
        "event_names_json": json.dumps(event_names, ensure_ascii=False),
        "sbtr_types_json": json.dumps(sbtr_types, ensure_ascii=False),
        "grade_flags_json": json.dumps(dict(grade_flags), ensure_ascii=False),
        "meal_rule_summary": " / ".join(event_names) if event_names else "학사일정 확인",
    }


def upsert_meal_rows(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    """Apply G6 guardrails and upsert mealServiceDietInfo rows into fact_meal_daily."""
    written = 0
    for row in rows:
        meal_code = enforce_meal_code(row.get("MMEAL_SC_CODE"))
        neis_code = str(row.get("SD_SCHUL_CODE", "")).strip()
        atpt_code = str(row.get("ATPT_OFCDC_SC_CODE", "")).strip()
        meal_date = str(row.get("MLSV_YMD", "")).strip()
        if not neis_code or not meal_date:
            continue

        menu_raw = str(row.get("DDISH_NM", "")).strip()
        menu_clean = clean_menu_text(menu_raw)
        potato_signal = classify_potato_signal(menu_raw)
        orplc_raw = str(row.get("ORPLC_INFO", "")).strip()
        orplc_clean = normalize_origin_text(orplc_raw)
        orplc_quality_flag = detect_orplc_quality_flag(orplc_raw)

        cal_info = str(row.get("CAL_INFO", "")).replace("Kcal", "").replace("kcal", "").strip()
        cal_kcal = parse_nullable_float(cal_info)
        mlsv_fgr = parse_nullable_int(row.get("MLSV_FGR"))

        conn.execute(
            """
            INSERT INTO fact_meal_daily (
                neis_code, atpt_code, meal_date, meal_code,
                mlsv_fgr, menu_raw, menu_clean, potato_signal,
                orplc_raw, orplc_clean, orplc_quality_flag, cal_kcal, load_dtm
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(neis_code, meal_date, meal_code) DO UPDATE SET
                mlsv_fgr = excluded.mlsv_fgr,
                menu_raw = excluded.menu_raw,
                menu_clean = excluded.menu_clean,
                potato_signal = excluded.potato_signal,
                orplc_raw = excluded.orplc_raw,
                orplc_clean = excluded.orplc_clean,
                orplc_quality_flag = excluded.orplc_quality_flag,
                cal_kcal = excluded.cal_kcal,
                load_dtm = datetime('now')
            """,
            (
                neis_code,
                atpt_code,
                meal_date,
                meal_code,
                mlsv_fgr,
                menu_raw,
                menu_clean,
                potato_signal,
                orplc_raw,
                orplc_clean,
                orplc_quality_flag,
                cal_kcal,
            ),
        )
        written += 1
    return written


def _upsert_schedule_agg(conn: sqlite3.Connection, agg: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO fact_schedule_daily (
            neis_code, atpt_code, aa_ymd, api_result_code, is_normal_school_day,
            raw_row_count, event_names_json, sbtr_types_json, grade_flags_json,
            meal_rule_summary, load_dtm
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            agg["neis_code"],
            agg["atpt_code"],
            agg["aa_ymd"],
            agg["api_result_code"],
            agg["is_normal_school_day"],
            agg["raw_row_count"],
            agg["event_names_json"],
            agg["sbtr_types_json"],
            agg["grade_flags_json"],
            agg["meal_rule_summary"],
        ),
    )


def sync_school_range(
    atpt_code: str,
    sd_schul_code: str,
    from_ymd: str,
    to_ymd: str,
    db_path: Path | str = DEFAULT_DB_PATH,
    pause_sec: float = DEFAULT_PAUSE_SEC,
    client: NeisReadOnlyClient | None = None,
) -> dict[str, Any]:
    """Fetch NEIS read-only data for a single school and persist into SQLite."""
    neis_client = client or NeisReadOnlyClient(pause_sec=pause_sec)
    conn = get_connection(db_path)
    init_schema(conn)

    try:
        _, info_rows = neis_client.fetch_school_info(atpt_code, sd_schul_code)
        postal_clean = clean_postal_code(info_rows[0].get("ORG_RDNZC")) if info_rows else None
        if pause_sec > 0:
            time.sleep(pause_sec)

        sched_code, sched_rows = neis_client.fetch_schedule(atpt_code, sd_schul_code, from_ymd, to_ymd)
        if pause_sec > 0:
            time.sleep(pause_sec)

        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in sched_rows:
            ymd = str(r.get("AA_YMD", "")).strip()
            if ymd:
                grouped[ymd].append(r)

        sched_written = 0
        info200_dates_expanded = 0
        if sched_code == "INFO-200":
            for ymd in iter_yyyymmdd(from_ymd, to_ymd):
                agg = aggregate_schedule_rows(atpt_code, sd_schul_code, ymd, "INFO-200", [])
                _upsert_schedule_agg(conn, agg)
                sched_written += 1
                info200_dates_expanded += 1
        else:
            for ymd, rows in sorted(grouped.items()):
                agg = aggregate_schedule_rows(atpt_code, sd_schul_code, ymd, sched_code, rows)
                _upsert_schedule_agg(conn, agg)
                sched_written += 1

        meal_code, meal_rows = neis_client.fetch_meals(atpt_code, sd_schul_code, from_ymd, to_ymd)
        meal_written = upsert_meal_rows(conn, meal_rows) if meal_code == "INFO-000" else 0

        details = {
            "atpt_code": atpt_code,
            "sd_schul_code": sd_schul_code,
            "postal_code_clean": postal_clean,
            "schedule_rows": sched_written,
            "info200_dates_expanded": info200_dates_expanded,
            "meal_rows": meal_written,
        }
        conn.execute(
            """
            INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
            VALUES ('fetch_neis', 'SUCCESS', ?, ?, 0, ?)
            """,
            (len(sched_rows) + len(meal_rows), sched_written + meal_written, json.dumps(details, ensure_ascii=False)),
        )
        conn.commit()
        return {"status": "SUCCESS", **details}
    except NeisRateLimitError as exc:
        conn.execute(
            """
            INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
            VALUES ('fetch_neis', 'RATE_LIMITED', 0, 0, 1, ?)
            """,
            (json.dumps({"error": str(exc), "atpt_code": atpt_code, "sd_schul_code": sd_schul_code}, ensure_ascii=False),),
        )
        conn.commit()
        return {"status": "RATE_LIMITED", "error": str(exc)}
    finally:
        conn.close()


def run_batch(
    schools: list[dict[str, str]],
    from_ymd: str = DEFAULT_FROM_YMD,
    to_ymd: str = DEFAULT_TO_YMD,
    db_path: Path | str = DEFAULT_DB_PATH,
    pause_sec: float = DEFAULT_PAUSE_SEC,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Run NEIS fetch across target schools (or report dry-run status without network/DB writes)."""
    if dry_run:
        return {
            "status": "DRY_RUN",
            "env_keys": env_key_status(),
            "date_range": {"from": from_ymd, "to": to_ymd},
            "pause_sec": pause_sec,
            "db_path": str(db_path),
            "schools_count": len(schools),
            "schools": schools,
        }

    client = NeisReadOnlyClient(pause_sec=pause_sec)
    total_sched = 0
    total_meals = 0
    total_info200_expanded = 0
    results: list[dict[str, Any]] = []
    final_status = "SUCCESS"

    for idx, sch in enumerate(schools):
        res = sync_school_range(
            atpt_code=sch["atpt_code"],
            sd_schul_code=sch["sd_schul_code"],
            from_ymd=from_ymd,
            to_ymd=to_ymd,
            db_path=db_path,
            pause_sec=pause_sec,
            client=client,
        )
        results.append({"name": sch.get("name", sch["sd_schul_code"]), **res})
        if res.get("status") == "RATE_LIMITED":
            final_status = "RATE_LIMITED"
            break
        total_sched += int(res.get("schedule_rows", 0))
        total_meals += int(res.get("meal_rows", 0))
        total_info200_expanded += int(res.get("info200_dates_expanded", 0))
        if pause_sec > 0 and idx < len(schools) - 1:
            time.sleep(pause_sec)

    return {
        "status": final_status,
        "date_range": {"from": from_ymd, "to": to_ymd},
        "schools_attempted": len(results),
        "schools_requested": len(schools),
        "schedule_rows_written": total_sched,
        "meal_rows_written": total_meals,
        "info200_dates_expanded": total_info200_expanded,
        "results": results,
    }



def _load_office_bridge_sets(conn: sqlite3.Connection, atpt_code: str) -> tuple[set[str], int, int]:
    """Return (matched_target_neis_codes, unmatched_count, code25_count) for an office."""
    office = atpt_code.strip().upper()
    rows = conn.execute(
        """
        SELECT sd_schul_code, school_level_code, is_meal_target
        FROM dim_school_bridge
        WHERE UPPER(TRIM(COALESCE(atpt_code, ''))) = ?
        """,
        (office,),
    ).fetchall()
    matched_targets: set[str] = set()
    unmatched = 0
    code25 = 0
    for r in rows:
        neis_code = str(r[0] or "").strip()
        lvl = str(r[1] or "").strip()
        is_tgt = int(r[2] or 0) == 1
        if lvl == "25" or not is_tgt:
            code25 += 1
            continue
        if neis_code:
            matched_targets.add(neis_code)
        else:
            unmatched += 1
    return matched_targets, unmatched, code25


def sync_office_bulk(
    atpt_code: str,
    from_ymd: str = DEFAULT_FROM_YMD,
    to_ymd: str = DEFAULT_TO_YMD,
    db_path: Path | str = DEFAULT_DB_PATH,
    pause_sec: float = DEFAULT_PAUSE_SEC,
    dry_run: bool = False,
    client: NeisReadOnlyClient | None = None,
    workers: int = 8,
    limit: int = 0,
) -> dict[str, Any]:
    """Collect NEIS schedule + meals for all matched meal-target schools in an office.

    NEIS SchoolSchedule and mealServiceDietInfo require SD_SCHUL_CODE (omitting it causes
    ERROR-300). This function skips redundant schoolInfo calls, fetches each matched school
    with bounded ThreadPoolExecutor concurrency, and performs ALL SQLite writes safely on
    the main thread with a single etl_audit_log summary row.
    """
    office = atpt_code.strip().upper()
    dates = iter_yyyymmdd(from_ymd, to_ymd)
    max_workers = max(1, int(workers or 1))

    db_file = Path(db_path)
    matched_targets: set[str] = set()
    unmatched_cnt = 0
    code25_cnt = 0
    if db_file.exists():
        conn_ro = get_connection(db_file)
        try:
            init_schema(conn_ro)
            matched_targets, unmatched_cnt, code25_cnt = _load_office_bridge_sets(conn_ro, office)
        finally:
            conn_ro.close()

    target_codes = sorted(matched_targets)
    if limit and int(limit) > 0:
        target_codes = target_codes[: int(limit)]

    if dry_run:
        return {
            "status": "DRY_RUN",
            "mode": "office_per_school",
            "office": office,
            "env_keys": env_key_status(),
            "date_range": {"from": from_ymd, "to": to_ymd},
            "days_count": len(dates),
            "workers": max_workers,
            "limit": int(limit or 0),
            "pause_sec": pause_sec,
            "db_path": str(db_path),
            "matched_target_schools": len(target_codes),
            "total_matched_in_office": len(matched_targets),
            "unmatched_skipped": unmatched_cnt,
            "code25_or_non_target_skipped": code25_cnt,
            "estimated_api_calls": len(target_codes) * 2,
        }

    neis_client = client or NeisReadOnlyClient(pause_sec=pause_sec)
    secrets = getattr(neis_client, "_secret_values", lambda: [])()

    conn = get_connection(db_path)
    init_schema(conn)
    try:
        matched_targets, unmatched_cnt, code25_cnt = _load_office_bridge_sets(conn, office)
        target_codes = sorted(matched_targets)
        if limit and int(limit) > 0:
            target_codes = target_codes[: int(limit)]

        if not target_codes:
            summary = {
                "mode": "office_per_school",
                "office": office,
                "date_range": {"from": from_ymd, "to": to_ymd},
                "matched_target_schools": 0,
                "note": "No matched meal-target schools found in dim_school_bridge for this office.",
            }
            conn.execute(
                """
                INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
                VALUES ('fetch_neis_bulk', 'NO_TARGETS', 0, 0, 1, ?)
                """,
                (json.dumps(summary, ensure_ascii=False),),
            )
            conn.commit()
            return {"status": "NO_TARGETS", **summary}

        def _fetch_one(nc: str) -> dict[str, Any]:
            sc_code = "UNKNOWN"
            sc_msg = ""
            sc_rows: list[dict[str, Any]] = []
            ml_code = "UNKNOWN"
            ml_msg = ""
            ml_rows: list[dict[str, Any]] = []
            try:
                sc_code, sc_rows = neis_client.fetch_schedule(office, nc, from_ymd, to_ymd)
                sc_msg = _redact_secrets(
                    str((getattr(neis_client, "last_result_message", {}) or {}).get("SchoolSchedule", "")),
                    secrets,
                )
                if pause_sec > 0:
                    time.sleep(pause_sec)
                ml_code, ml_rows = neis_client.fetch_meals(office, nc, from_ymd, to_ymd)
                ml_msg = _redact_secrets(
                    str((getattr(neis_client, "last_result_message", {}) or {}).get("mealServiceDietInfo", "")),
                    secrets,
                )
                return {
                    "neis_code": nc,
                    "rate_limited": False,
                    "sched_code": sc_code,
                    "sched_msg": sc_msg,
                    "sched_rows": sc_rows,
                    "meal_code": ml_code,
                    "meal_msg": ml_msg,
                    "meal_rows": ml_rows,
                    "error": "",
                }
            except NeisRateLimitError as exc:
                return {
                    "neis_code": nc,
                    "rate_limited": True,
                    "sched_code": "ERROR-337",
                    "sched_msg": _redact_secrets(str(exc), secrets),
                    "sched_rows": [],
                    "meal_code": "ERROR-337",
                    "meal_msg": _redact_secrets(str(exc), secrets),
                    "meal_rows": [],
                    "error": _redact_secrets(str(exc), secrets),
                }
            except Exception as exc:
                return {
                    "neis_code": nc,
                    "rate_limited": False,
                    "sched_code": "EXCEPTION",
                    "sched_msg": _redact_secrets(str(exc), secrets),
                    "sched_rows": [],
                    "meal_code": "EXCEPTION",
                    "meal_msg": _redact_secrets(str(exc), secrets),
                    "meal_rows": [],
                    "error": _redact_secrets(str(exc), secrets),
                }

        ok_codes = {"INFO-000", "INFO-200"}
        schools_attempted = 0
        schools_succeeded = 0
        schools_failed = 0
        rate_limited = False
        first_sched_error = ""
        first_meal_error = ""
        sched_rows_read = 0
        sched_rows_written = 0
        info200_expanded = 0
        meal_rows_read = 0
        meal_rows_written = 0

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(_fetch_one, nc): nc for nc in target_codes}
            for fut in as_completed(futures):
                schools_attempted += 1
                item = fut.result()
                nc = item["neis_code"]

                if item["rate_limited"]:
                    rate_limited = True
                    schools_failed += 1
                    if not first_sched_error:
                        first_sched_error = f"ERROR-337: {item['sched_msg']}"
                    for pending in futures:
                        if not pending.done():
                            pending.cancel()
                    break

                sc_code = item["sched_code"]
                ml_code = item["meal_code"]
                sc_ok = sc_code in ok_codes
                ml_ok = ml_code in ok_codes

                if not sc_ok and not first_sched_error:
                    first_sched_error = f"{sc_code}: {item['sched_msg']}"
                if not ml_ok and not first_meal_error:
                    first_meal_error = f"{ml_code}: {item['meal_msg']}"

                if sc_ok and ml_ok:
                    schools_succeeded += 1
                else:
                    schools_failed += 1

                # Main-thread SQLite writes ONLY (thread-safe)
                sc_rows = item["sched_rows"]
                sched_rows_read += len(sc_rows)
                if sc_code == "INFO-200":
                    for ymd in dates:
                        agg = aggregate_schedule_rows(office, nc, ymd, "INFO-200", [])
                        _upsert_schedule_agg(conn, agg)
                        sched_rows_written += 1
                        info200_expanded += 1
                elif sc_code == "INFO-000":
                    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
                    for r in sc_rows:
                        ymd = str(r.get("AA_YMD", "")).strip()
                        if ymd:
                            grouped[ymd].append(r)
                    for ymd, grp_rows in sorted(grouped.items()):
                        agg = aggregate_schedule_rows(office, nc, ymd, "INFO-000", grp_rows)
                        _upsert_schedule_agg(conn, agg)
                        sched_rows_written += 1

                ml_rows = item["meal_rows"]
                meal_rows_read += len(ml_rows)
                if ml_code == "INFO-000" and ml_rows:
                    meal_rows_written += upsert_meal_rows(conn, ml_rows)

                if schools_attempted % 100 == 0 or schools_attempted == len(target_codes):
                    print(
                        f"[progress] {office} {schools_attempted}/{len(target_codes)} "
                        f"(ok={schools_succeeded}, fail={schools_failed}, "
                        f"meals={meal_rows_written}, sched={sched_rows_written})",
                        file=sys.stderr,
                        flush=True,
                    )

        details = {
            "mode": "office_per_school",
            "office": office,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "workers": max_workers,
            "matched_target_schools": len(target_codes),
            "unmatched_in_bridge": unmatched_cnt,
            "code25_or_non_target_in_bridge": code25_cnt,
            "schools_attempted": schools_attempted,
            "schools_succeeded": schools_succeeded,
            "schools_failed": schools_failed,
            "first_schedule_error": first_sched_error,
            "first_meal_error": first_meal_error,
            "schedule_rows_read": sched_rows_read,
            "schedule_rows_written": sched_rows_written,
            "info200_dates_expanded": info200_expanded,
            "meal_rows_read": meal_rows_read,
            "meal_rows_written": meal_rows_written,
        }

        if rate_limited:
            conn.execute(
                """
                INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
                VALUES ('fetch_neis_bulk', 'RATE_LIMITED', ?, ?, 1, ?)
                """,
                (sched_rows_read + meal_rows_read, sched_rows_written + meal_rows_written, json.dumps(details, ensure_ascii=False)),
            )
            conn.commit()
            return {"status": "RATE_LIMITED", **details}

        if schools_succeeded == 0 and schools_failed > 0:
            conn.rollback()
            return {"status": "ERROR", **details}

        if sched_rows_written == 0 and meal_rows_written == 0:
            conn.rollback()
            return {"status": "NO_DATA", **details}

        conn.execute(
            """
            INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
            VALUES ('fetch_neis_bulk', 'SUCCESS', ?, ?, ?, ?)
            """,
            (
                sched_rows_read + meal_rows_read,
                sched_rows_written + meal_rows_written,
                schools_failed,
                json.dumps(details, ensure_ascii=False),
            ),
        )
        conn.commit()
        return {"status": "SUCCESS", **details}
    finally:
        conn.close()


def _resolve_db_path(cli_db: str | None) -> Path:
    if cli_db:
        return Path(cli_db)
    env_path = os.getenv("SCM_DB_PATH", "").strip()
    if env_path:
        p = Path(env_path)
        return p if p.is_absolute() else PROJECT_ROOT / p
    return DEFAULT_DB_PATH


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only NEIS Open API CLI fetcher (v1.1.0)."
    )
    parser.add_argument("--preset", choices=["verified6"], help="Run empirically verified 6-school preset.")
    parser.add_argument("--office", help="Bulk-collect entire education office by ATPT_OFCDC_SC_CODE (e.g., B10 for Seoul).")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent HTTP workers for --office mode (default: 8).")
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on number of schools for smoke testing (0 = all).")
    parser.add_argument("--atpt", help="Single school ATPT_OFCDC_SC_CODE (e.g., J10).")
    parser.add_argument("--code", help="Single school SD_SCHUL_CODE (e.g., 7530112).")
    parser.add_argument("--name", help="Optional display name for single-school mode.")
    parser.add_argument("--from", dest="from_ymd", default=DEFAULT_FROM_YMD, help="Start date YYYYMMDD (default: 20261116).")
    parser.add_argument("--to", dest="to_ymd", default=DEFAULT_TO_YMD, help="End date YYYYMMDD (default: 20261122).")
    parser.add_argument("--pause", type=float, default=DEFAULT_PAUSE_SEC, help="Delay seconds between calls (default: 0.25).")
    parser.add_argument("--db", default=None, help="Optional SQLite DB path (default: data/scm_mvp.db).")
    parser.add_argument("--dry-run", action="store_true", help="Check env key presence (SET/MISSING) and print plan without API/DB calls.")
    args = parser.parse_args(argv)

    # Validate date strings early
    iter_yyyymmdd(args.from_ymd, args.to_ymd)

    db_path = _resolve_db_path(args.db)
    if args.office:
        summary = sync_office_bulk(
            atpt_code=args.office,
            from_ymd=args.from_ymd,
            to_ymd=args.to_ymd,
            db_path=db_path,
            pause_sec=args.pause,
            dry_run=args.dry_run,
            workers=args.workers,
            limit=args.limit,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if summary.get("status") not in ("SUCCESS", "DRY_RUN"):
            return 1
        return 0

    if args.preset == "verified6":
        schools = list(VERIFIED6_SCHOOLS)
    elif args.atpt and args.code:
        schools = [{"atpt_code": args.atpt.strip(), "sd_schul_code": args.code.strip(), "name": (args.name or args.code).strip()}]
    else:
        parser.error("Provide --office <ATPT_CODE>, --preset verified6, or both --atpt and --code.")
        return 2

    summary = run_batch(
        schools=schools,
        from_ymd=args.from_ymd,
        to_ymd=args.to_ymd,
        db_path=db_path,
        pause_sec=args.pause,
        dry_run=args.dry_run,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# Read-only connector stub notice:
# Existing GPT / Apps Script automation pipelines are intentionally untouched.
# Phase 2+ may read exported views from SQLite without mutating external sheets.
