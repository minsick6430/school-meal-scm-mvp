"""Monthly NEIS bulk collector (v3.1.0) — office + date-range pagination to zstd Parquet.

Replaces per-school (`SD_SCHUL_CODE`, ~24,000 calls/month) collection with
education-office + date-range bulk pagination (`ATPT_OFCDC_SC_CODE` +
`MLSV_FROM_YMD`/`MLSV_TO_YMD` and `AA_FROM_YMD`/`AA_TO_YMD`, `pSize=1000`),
cutting API calls ~35x–45x while preserving 100% compatibility with:
  - `data/manifest.json` schema (v1) and `data_access/parquet_store.py`
  - SQLite schema & natural PK upsert keys (`fact_meal_daily`, `fact_schedule_daily`)
  - G1–G5 & G6 guardrails (`etl/guardrails.py`), `unmatched`/`region_patched` handling
  - `2025-12` baseline protection (never auto-queued or overwritten without
    explicit `--allow-overwrite-baseline`)

Key v3.1.0 additions over v3.0.0:
  - Bulk office pagination using `list_total_count` and clean `INFO-200` handling.
  - Per-`(office, month)` checkpointing (including endpoint-level `bulk_sched_done`
    / `bulk_meal_done` resume after `ERROR-337` mid-office pause).
  - Configurable light concurrency (`--workers`, safe default `4`).
  - Exponential backoff (`2s -> 4s -> 8s`, max 3 retries) around every page fetch
    for HTTP 429 / 5xx / timeout (never retries `ERROR-337` or `INFO-200`).
  - Targeted CLI flags: `--months`, `--range START:END`, `--offices`, `--force`,
    `--page-size`, `--max-pages`, `--mode bulk|per-school`, `--sqlite-out`,
    `--allow-overwrite-baseline`.
  - Bugfix: preserves `event_names_json` / `sbtr_types_json` / `grade_flags_json`
    already serialized as JSON strings by `etl.fetch_neis.aggregate_schedule_rows`.

Usage:
    python etl/fetch_neis_monthly.py --months 2026-12 --offices N10,P10,R10,S10,T10 --dry-run
    python etl/fetch_neis_monthly.py --range 2026-01:2026-11 --workers 4
    python etl/fetch_neis_monthly.py --auto-queue --github-output "$GITHUB_OUTPUT"
"""
from __future__ import annotations

import argparse
import calendar
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any, Callable, TypeVar

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_access.parquet_store import (
    DEFAULT_DATA_DIR,
    load_manifest,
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

T = TypeVar("T")

ALL_OFFICES: tuple[str, ...] = (
    "B10",  # 서울
    "C10",  # 부산
    "D10",  # 대구
    "E10",  # 인천
    "F10",  # 광주
    "G10",  # 대전
    "H10",  # 울산
    "I10",  # 세종
    "J10",  # 경기
    "K10",  # 강원
    "M10",  # 충북
    "N10",  # 충남
    "P10",  # 전북
    "Q10",  # 전남
    "R10",  # 경북
    "S10",  # 경남
    "T10",  # 제주
)

BIG_OFFICES: frozenset[str] = frozenset({"J10", "B10"})
PROTECTED_BASELINES: frozenset[str] = frozenset({"2025-12"})
DEFAULT_MAX_SCHOOLS_PER_RUN = 2500
DEFAULT_CHUNK_SIZE = 100
DEFAULT_WORKERS = 4
DEFAULT_BULK_PAGE_SIZE = 1000
DEFAULT_BULK_MAX_PAGES = 150
DEFAULT_PAUSE_SEC = 0.05
BACKOFF_SCHEDULE_SEC: tuple[float, ...] = (2.0, 4.0, 8.0)
MAX_TRANSIENT_RETRIES = 3

# Approximate school counts (fallback when DB lookup is unavailable during queue planning).
DEFAULT_OFFICE_SCHOOL_COUNTS: dict[str, int] = {
    "J10": 2405,
    "B10": 1294,
    "S10": 970,
    "R10": 920,
    "Q10": 820,
    "P10": 760,
    "N10": 710,
    "K10": 620,
    "C10": 610,
    "E10": 540,
    "M10": 470,
    "D10": 450,
    "F10": 310,
    "G10": 300,
    "H10": 240,
    "T10": 190,
    "I10": 110,
}

# Exact backfill queue priority:
#   P1: 2026-12 remaining uncollected offices
#   P2: 2026-11 down to 2026-01 (reverse chronological)
#   P3: 2025-11 down to 2025-01 (reverse chronological)
#   (2025-12 baseline is intentionally excluded!)
BACKFILL_PRIORITY_MONTHS: tuple[str, ...] = (
    "2026-12",
    *[f"2026-{m:02d}" for m in range(11, 0, -1)],
    *[f"2025-{m:02d}" for m in range(11, 0, -1)],
)

DONE_STATUSES: frozenset[str] = frozenset({"complete", "empty_verified"})
RESUMABLE_STATUSES: frozenset[str] = frozenset({"quota_paused", "partial", "failed"})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def month_date_bounds(year_month: str) -> tuple[str, str]:
    """Return (YYYYMM01, YYYYMM<last_day>) for a given YYYY-MM string."""
    ym = normalize_year_month(year_month)
    y = int(ym[:4])
    m = int(ym[5:7])
    last_day = calendar.monthrange(y, m)[1]
    return f"{y:04d}{m:02d}01", f"{y:04d}{m:02d}{last_day:02d}"


def expand_month_range(
    spec: str,
    protected_months: set[str] | frozenset[str] | None = PROTECTED_BASELINES,
    allow_protected: bool = False,
) -> list[str]:
    """Expand 'YYYY-MM:YYYY-MM' (inclusive) into sorted YYYY-MM list.

    Automatically excludes `protected_months` (default: `{"2025-12"}`) unless
    `allow_protected=True`.
    """
    parts = [p.strip() for p in str(spec or "").split(":")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(f"Invalid --range format: {spec!r} (expected YYYY-MM:YYYY-MM)")
    start = normalize_year_month(parts[0])
    end = normalize_year_month(parts[1])
    sy, sm = int(start[:4]), int(start[5:7])
    ey, em = int(end[:4]), int(end[5:7])
    if (ey, em) < (sy, sm):
        raise ValueError(f"Invalid --range: start {start} > end {end}")

    protected = frozenset() if allow_protected else frozenset(protected_months or ())
    out: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        ym = f"{y:04d}-{m:02d}"
        if ym not in protected:
            out.append(ym)
        if m == 12:
            y += 1
            m = 1
        else:
            m += 1
    return out


def parse_csv_months(raw: str) -> list[str]:
    """Parse comma-separated months into deduplicated normalized YYYY-MM list."""
    out: list[str] = []
    seen: set[str] = set()
    for token in str(raw or "").split(","):
        tok = token.strip()
        if not tok:
            continue
        ym = normalize_year_month(tok)
        if ym not in seen:
            seen.add(ym)
            out.append(ym)
    return out


def parse_csv_offices(raw: str) -> list[str]:
    """Parse comma-separated office codes into deduplicated uppercase list."""
    out: list[str] = []
    seen: set[str] = set()
    for token in str(raw or "").split(","):
        off = token.strip().upper()
        if not off:
            continue
        if off not in ALL_OFFICES:
            raise ValueError(f"Unknown office code: {off!r} (expected one of {ALL_OFFICES})")
        if off not in seen:
            seen.add(off)
            out.append(off)
    return out


def is_error_337(code: Any, message: Any = "") -> bool:
    """Return True if NEIS ERROR-337 (daily traffic limit exceeded) appears in code or message."""
    return "ERROR-337" in str(code or "").upper() or "ERROR-337" in str(message or "").upper()


def is_transient_error(exc: BaseException) -> bool:
    """Return True for HTTP 429, HTTP 5xx, timeouts, and transient connection errors."""
    if isinstance(exc, (requests.Timeout, requests.ConnectionError, TimeoutError, ConnectionError)):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        status = getattr(exc.response, "status_code", None)
        if status == 429 or (isinstance(status, int) and 500 <= status < 600):
            return True
    text = str(exc)
    if "HTTP 429" in text or "429 Too Many Requests" in text:
        return True
    for code in ("500", "502", "503", "504"):
        if f"HTTP {code}" in text:
            return True
    return False


def call_with_backoff(
    fn: Callable[[], T],
    max_retries: int = MAX_TRANSIENT_RETRIES,
    backoff_schedule: tuple[float, ...] = BACKOFF_SCHEDULE_SEC,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """Execute `fn()` with exponential backoff (2s -> 4s -> 8s, max 3 retries) on 429/5xx/timeout.

    `NeisRateLimitError` (ERROR-337) and non-transient errors propagate immediately without retry.
    """
    attempt = 0
    while True:
        try:
            return fn()
        except NeisRateLimitError:
            raise
        except Exception as exc:
            if not is_transient_error(exc) or attempt >= max_retries:
                raise
            delay = backoff_schedule[min(attempt, len(backoff_schedule) - 1)]
            sleep_fn(delay)
            attempt += 1


def write_github_output(output_path: str | Path | None, values: dict[str, Any]) -> None:
    """Append key=value lines to GitHub Actions `$GITHUB_OUTPUT` file if configured."""
    if not output_path:
        return
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for k, v in values.items():
        clean_v = str("" if v is None else v).replace("\n", " ").replace("\r", " ")
        lines.append(f"{k}={clean_v}\n")
    with p.open("a", encoding="utf-8") as fh:
        fh.writelines(lines)


def _is_office_done(office_meta: dict[str, Any] | None) -> bool:
    """Determine whether an office entry in `manifest.json` is already complete."""
    if not isinstance(office_meta, dict):
        return False
    status = str(office_meta.get("status") or "").strip().lower()
    if status in DONE_STATUSES:
        return True
    if status in RESUMABLE_STATUSES:
        return False
    # Legacy v2.8 / v2.9 manifest entries have no `status` key;
    # treat non-empty row counts (e.g. 2025-12 baseline, 2026-12 F10/Q10) as complete.
    meal_rows = int(office_meta.get("meal_rows") or 0)
    sched_rows = int(office_meta.get("sched_rows") or 0)
    return meal_rows > 0 or sched_rows > 0


def select_auto_queue_targets(
    manifest: dict[str, Any],
    school_counts: dict[str, int] | None = None,
    max_schools_per_run: int = DEFAULT_MAX_SCHOOLS_PER_RUN,
    priority_months: tuple[str, ...] | list[str] | None = None,
    protected_months: set[str] | frozenset[str] | None = None,
    offices: tuple[str, ...] | list[str] | None = None,
) -> list[tuple[str, str]]:
    """Pick the next safe batch of `(year_month, office_code)` targets from `manifest.json`.

    Rules:
      - Walks `BACKFILL_PRIORITY_MONTHS`: 2026-12 -> 2026-11..01 -> 2025-11..01.
      - Never selects a month in `protected_months` (default: `{"2025-12"}`).
      - Resumes `quota_paused` / `partial` / `failed` offices before starting new ones.
      - Big offices (`J10`, `B10`) always run solo (1 office per run).
      - Smaller offices batch 1–2 per run while total schools stay within `max_schools_per_run`.
    """
    counts = dict(DEFAULT_OFFICE_SCHOOL_COUNTS)
    if school_counts:
        for k, v in school_counts.items():
            counts[str(k).strip().upper()] = int(v)

    months = tuple(priority_months) if priority_months is not None else BACKFILL_PRIORITY_MONTHS
    protected = PROTECTED_BASELINES if protected_months is None else frozenset(protected_months)
    office_list = tuple(offices) if offices is not None else ALL_OFFICES
    partitions = manifest.get("partitions") or {}
    cap = max(1, int(max_schools_per_run))

    for raw_ym in months:
        ym = normalize_year_month(raw_ym)
        if ym in protected:
            continue
        part_offices = (partitions.get(ym) or {}).get("offices") or {}

        resumable: list[str] = []
        pending: list[str] = []
        for off in office_list:
            meta = part_offices.get(off)
            if _is_office_done(meta):
                continue
            status = str((meta or {}).get("status") or "").strip().lower()
            if status in RESUMABLE_STATUSES:
                resumable.append(off)
            else:
                pending.append(off)

        candidates = resumable + pending
        if not candidates:
            continue

        first = candidates[0]
        if first in BIG_OFFICES:
            return [(ym, first)]

        batch: list[tuple[str, str]] = [(ym, first)]
        total_schools = counts.get(first, 500)

        for nxt in candidates[1:]:
            if len(batch) >= 2:
                break
            if nxt in BIG_OFFICES:
                continue
            nxt_schools = counts.get(nxt, 500)
            if total_schools + nxt_schools <= cap:
                batch.append((ym, nxt))
                total_schools += nxt_schools
        return batch

    return []


def _load_all_office_school_counts(db_path: Path | str) -> dict[str, int]:
    """Read target school counts per office from SQLite read-only, falling back to defaults."""
    p = Path(db_path)
    if not p.exists():
        return dict(DEFAULT_OFFICE_SCHOOL_COUNTS)
    counts = dict(DEFAULT_OFFICE_SCHOOL_COUNTS)
    try:
        uri = f"file:{p.resolve()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            for off in ALL_OFFICES:
                target_codes, _unmatched, _non_target = _load_office_bridge_sets(conn, off)
                if target_codes:
                    counts[off] = len(target_codes)
        finally:
            conn.close()
    except Exception:
        return dict(DEFAULT_OFFICE_SCHOOL_COUNTS)
    return counts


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


def _json_field(agg: dict[str, Any], json_key: str, raw_key: str, default: Any) -> str:
    """Preserve pre-serialized JSON strings from `etl.fetch_neis.aggregate_schedule_rows`.

    Also supports stubbed tests that return raw `event_names` / `sbtr_types` / `grade_flags`.
    """
    if json_key in agg and agg[json_key] is not None:
        val = agg[json_key]
        if isinstance(val, str):
            return val
        return json.dumps(val, ensure_ascii=False)
    return json.dumps(agg.get(raw_key) if agg.get(raw_key) is not None else default, ensure_ascii=False)


def _transform_sched_agg(agg: dict[str, Any], load_dtm: str) -> dict[str, Any]:
    return {
        "neis_code": str(agg.get("neis_code") or "").strip(),
        "atpt_code": str(agg.get("atpt_code") or "").strip(),
        "aa_ymd": str(agg.get("aa_ymd") or "").strip(),
        "api_result_code": str(agg.get("api_result_code") or "INFO-000"),
        "is_normal_school_day": int(agg.get("is_normal_school_day") or 0),
        "raw_row_count": int(agg.get("raw_row_count") or 0),
        "event_names_json": _json_field(agg, "event_names_json", "event_names", []),
        "sbtr_types_json": _json_field(agg, "sbtr_types_json", "sbtr_types", []),
        "grade_flags_json": _json_field(agg, "grade_flags_json", "grade_flags", {}),
        "meal_rule_summary": agg.get("meal_rule_summary"),
        "breakfast_served": agg.get("breakfast_served"),
        "lunch_served": agg.get("lunch_served"),
        "dinner_served": agg.get("dinner_served"),
        "load_dtm": load_dtm,
    }


def _load_target_codes_ro(db_path: Path | str, atpt_code: str) -> tuple[list[str], int, int]:
    uri = f"file:{Path(db_path).resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        target_codes, unmatched_cnt, non_target_cnt = _load_office_bridge_sets(conn, atpt_code)
    finally:
        conn.close()
    return sorted(target_codes), unmatched_cnt, non_target_cnt


def _upsert_sqlite_transformed(
    sqlite_path: Path | str,
    meal_rows: list[dict[str, Any]],
    sched_rows: list[dict[str, Any]],
) -> None:
    """Optionally upsert already-transformed rows into SQLite matching `db/schema.sql`."""
    conn = sqlite3.connect(str(sqlite_path))
    try:
        if meal_rows:
            conn.executemany(
                """
                INSERT INTO fact_meal_daily (
                    neis_code, atpt_code, meal_date, meal_code,
                    mlsv_fgr, menu_raw, menu_clean, potato_signal,
                    orplc_raw, orplc_clean, orplc_quality_flag, cal_kcal, load_dtm
                )
                VALUES (
                    :neis_code, :atpt_code, :meal_date, :meal_code,
                    :mlsv_fgr, :menu_raw, :menu_clean, :potato_signal,
                    :orplc_raw, :orplc_clean, :orplc_quality_flag, :cal_kcal, :load_dtm
                )
                ON CONFLICT(neis_code, meal_date, meal_code) DO UPDATE SET
                    mlsv_fgr = excluded.mlsv_fgr,
                    menu_raw = excluded.menu_raw,
                    menu_clean = excluded.menu_clean,
                    potato_signal = excluded.potato_signal,
                    orplc_raw = excluded.orplc_raw,
                    orplc_clean = excluded.orplc_clean,
                    orplc_quality_flag = excluded.orplc_quality_flag,
                    cal_kcal = excluded.cal_kcal,
                    load_dtm = excluded.load_dtm
                """,
                meal_rows,
            )
        if sched_rows:
            conn.executemany(
                """
                INSERT OR REPLACE INTO fact_schedule_daily (
                    neis_code, atpt_code, aa_ymd, api_result_code, is_normal_school_day,
                    raw_row_count, event_names_json, sbtr_types_json, grade_flags_json,
                    meal_rule_summary, breakfast_served, lunch_served, dinner_served, load_dtm
                ) VALUES (
                    :neis_code, :atpt_code, :aa_ymd, :api_result_code, :is_normal_school_day,
                    :raw_row_count, :event_names_json, :sbtr_types_json, :grade_flags_json,
                    :meal_rule_summary, :breakfast_served, :lunch_served, :dinner_served, :load_dtm
                )
                """,
                sched_rows,
            )
        conn.commit()
    finally:
        conn.close()


def _fetch_office_paginated(
    client: Any,
    endpoint: str,
    params: dict[str, Any],
    page_size: int = DEFAULT_BULK_PAGE_SIZE,
    max_pages: int = DEFAULT_BULK_MAX_PAGES,
    workers: int = DEFAULT_WORKERS,
    pause_sec: float = DEFAULT_PAUSE_SEC,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[str, list[dict[str, Any]], int, str | None]:
    """Fetch all pages for an `(office, date-range)` query using `list_total_count` and `INFO-200`.

    Returns: `(result_code, all_rows, calls_used, error_message)`
      - Fetches page 1 first with exponential backoff to discover `list_total_count`.
      - Stops immediately with zero retries on `INFO-200`.
      - Propagates `NeisRateLimitError` (`ERROR-337`) immediately without retrying.
      - Fetches pages `2..N` concurrently with bounded `workers` when `total_count` is known;
        otherwise pages sequentially until `len(rows) < page_size` or `INFO-200`.
    """
    eff_page_size = max(1, min(1000, int(page_size)))
    eff_max_pages = max(1, int(max_pages))
    eff_workers = max(1, min(8, int(workers)))

    orig_page_size = getattr(client, "page_size", None)
    if orig_page_size is not None:
        client.page_size = eff_page_size

    calls_used = 0
    try:
        def _get_page_with_retry(p_index: int) -> tuple[str, list[dict[str, Any]], int | None]:
            def _do() -> tuple[str, list[dict[str, Any]], int | None]:
                code, rows, total = client._get_page(endpoint, params, p_index)
                msg = str((getattr(client, "last_result_message", {}) or {}).get(endpoint, ""))
                if is_error_337(code, msg):
                    raise NeisRateLimitError(f"NEIS API ERROR-337 ({endpoint}): {msg}")
                return str(code), list(rows or []), total

            return call_with_backoff(_do, sleep_fn=sleep_fn)

        calls_used += 1
        code1, rows1, total_count = _get_page_with_retry(1)
        msg1 = str((getattr(client, "last_result_message", {}) or {}).get(endpoint, ""))

        if code1 == "INFO-200" or (code1 == "INFO-000" and not rows1):
            return "INFO-200", [], calls_used, None
        if str(code1).startswith("ERROR-"):
            return str(code1), [], calls_used, f"{endpoint} {code1}: {msg1}"

        all_rows: list[dict[str, Any]] = list(rows1)

        if total_count is not None and total_count > len(all_rows):
            total_pages = min(eff_max_pages, math.ceil(total_count / eff_page_size))
            remaining_pages = list(range(2, total_pages + 1))

            if remaining_pages:
                if eff_workers <= 1 or len(remaining_pages) == 1:
                    for p_idx in remaining_pages:
                        if pause_sec > 0:
                            sleep_fn(pause_sec)
                        calls_used += 1
                        code_p, rows_p, _ = _get_page_with_retry(p_idx)
                        if code_p == "INFO-200" or not rows_p:
                            break
                        if str(code_p).startswith("ERROR-"):
                            msg_p = str((getattr(client, "last_result_message", {}) or {}).get(endpoint, ""))
                            return str(code_p), all_rows, calls_used, f"{endpoint} p{p_idx} {code_p}: {msg_p}"
                        all_rows.extend(rows_p)
                        if len(all_rows) >= total_count:
                            break
                else:
                    page_results: dict[int, tuple[str, list[dict[str, Any]]]] = {}
                    rate_limit_exc: NeisRateLimitError | None = None
                    first_page_err: tuple[str, str] | None = None

                    with ThreadPoolExecutor(max_workers=eff_workers) as pool:
                        futures = {pool.submit(_get_page_with_retry, p_idx): p_idx for p_idx in remaining_pages}
                        calls_used += len(futures)
                        for fut in as_completed(futures):
                            p_idx = futures[fut]
                            try:
                                code_p, rows_p, _ = fut.result()
                            except NeisRateLimitError as rl_exc:
                                rate_limit_exc = rl_exc
                                for pending in futures:
                                    if pending is not fut:
                                        pending.cancel()
                                break
                            except Exception as exc:
                                if first_page_err is None:
                                    first_page_err = ("HTTP_ERROR", f"{endpoint} p{p_idx}: {exc}")
                                continue

                            if str(code_p).startswith("ERROR-"):
                                if first_page_err is None:
                                    msg_p = str((getattr(client, "last_result_message", {}) or {}).get(endpoint, ""))
                                    first_page_err = (str(code_p), f"{endpoint} p{p_idx} {code_p}: {msg_p}")
                                continue
                            page_results[p_idx] = (code_p, rows_p)

                    if rate_limit_exc is not None:
                        raise rate_limit_exc
                    for p_idx in sorted(page_results):
                        code_p, rows_p = page_results[p_idx]
                        if code_p == "INFO-200" or not rows_p:
                            continue
                        all_rows.extend(rows_p)
                    if first_page_err is not None:
                        return first_page_err[0], all_rows, calls_used, first_page_err[1]

        elif total_count is None and len(rows1) >= eff_page_size:
            # Fallback when list_total_count is omitted by the API response
            for p_idx in range(2, eff_max_pages + 1):
                if pause_sec > 0:
                    sleep_fn(pause_sec)
                calls_used += 1
                code_p, rows_p, _ = _get_page_with_retry(p_idx)
                if code_p == "INFO-200" or not rows_p:
                    break
                if str(code_p).startswith("ERROR-"):
                    msg_p = str((getattr(client, "last_result_message", {}) or {}).get(endpoint, ""))
                    return str(code_p), all_rows, calls_used, f"{endpoint} p{p_idx} {code_p}: {msg_p}"
                all_rows.extend(rows_p)
                if len(rows_p) < eff_page_size:
                    break

        return ("INFO-000" if all_rows else "INFO-200"), all_rows, calls_used, None
    finally:
        if orig_page_size is not None:
            client.page_size = orig_page_size


def collect_office_month_bulk(
    year_month: str,
    office_code: str,
    db_path: Path | str = DEFAULT_DB_PATH,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    workers: int = DEFAULT_WORKERS,
    dry_run: bool = False,
    schedule_key: str | None = None,
    meal_key: str | None = None,
    page_size: int = DEFAULT_BULK_PAGE_SIZE,
    max_pages: int = DEFAULT_BULK_MAX_PAGES,
    pause_sec: float = DEFAULT_PAUSE_SEC,
    force: bool = False,
    allow_overwrite_baseline: bool = False,
    sqlite_out: Path | str | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Bulk-collect one `(year_month, office_code)` window via office + date-range pagination.

    Preserves G2 (`code 25` / non-target exclusion), G5 (NULL preservation), G6 (text/origin
    cleaning), `unmatched` / `region_patched` integrity, `2025-12` baseline protection,
    endpoint-level checkpoint resume, and `manifest.json` v1 schema compatibility.
    """
    ym = normalize_year_month(year_month)
    atpt_code = str(office_code or "").strip().upper()
    from_ymd, to_ymd = month_date_bounds(ym)
    dates = iter_yyyymmdd(from_ymd, to_ymd)

    # Hard 2025-12 baseline protection
    if ym in PROTECTED_BASELINES and not allow_overwrite_baseline:
        return {
            "status": "SKIPPED_PROTECTED",
            "manifest_status": "skipped_protected_baseline",
            "collection_mode": "bulk_office",
            "year_month": ym,
            "office_code": atpt_code,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "reason": f"{ym} is a protected baseline; pass --allow-overwrite-baseline to overwrite.",
            "calls_used": 0,
            "rows_added": 0,
        }

    sorted_codes, unmatched_cnt, non_target_cnt = _load_target_codes_ro(db_path, atpt_code)
    target_set = set(sorted_codes)

    manifest = load_manifest(data_dir)
    prev_meta = (((manifest.get("partitions") or {}).get(ym) or {}).get("offices") or {}).get(atpt_code) or {}
    prev_status = str(prev_meta.get("status") or "").strip().lower()

    if not force and _is_office_done(prev_meta):
        return {
            "status": "SKIPPED_COMPLETE",
            "manifest_status": "skipped_complete",
            "collection_mode": "bulk_office",
            "year_month": ym,
            "office_code": atpt_code,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "calls_used": 0,
            "rows_added": 0,
        }

    # Endpoint-level checkpoint resume flags (only honored when resuming a paused/partial run)
    resume_sched_done = bool(prev_meta.get("bulk_sched_done")) if (not force and prev_status in RESUMABLE_STATUSES) else False
    resume_meal_done = bool(prev_meta.get("bulk_meal_done")) if (not force and prev_status in RESUMABLE_STATUSES) else False

    if dry_run:
        est_calls = max(2, math.ceil(len(sorted_codes) * 22 / max(1, page_size)) + math.ceil(len(sorted_codes) * 15 / max(1, page_size)))
        return {
            "status": "DRY_RUN",
            "manifest_status": "dry_run",
            "collection_mode": "bulk_office",
            "year_month": ym,
            "office_code": atpt_code,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "matched_target_schools": len(sorted_codes),
            "unmatched_in_bridge": unmatched_cnt,
            "code25_or_non_target_in_bridge": non_target_cnt,
            "resume_sched_done": resume_sched_done,
            "resume_meal_done": resume_meal_done,
            "page_size": page_size,
            "workers": workers,
            "estimated_api_calls": est_calls,
            "calls_used": 0,
            "rows_added": 0,
        }

    client = NeisReadOnlyClient()
    if not hasattr(client, "_get_page") and not hasattr(client, "fetch_schedule_by_office"):
        # Legacy stubbed client (e.g. unit test FakeClient with per-school methods only)
        return collect_office_month_to_parquet(
            year_month=ym,
            office_code=atpt_code,
            db_path=db_path,
            data_dir=data_dir,
            workers=workers,
            dry_run=dry_run,
            schedule_key=schedule_key,
            meal_key=meal_key,
            sleep_fn=sleep_fn,
            allow_overwrite_baseline=allow_overwrite_baseline,
        )
    if hasattr(client, "page_size"):
        client.page_size = page_size
    if hasattr(client, "max_pages"):
        client.max_pages = max_pages
    if hasattr(client, "pause_sec"):
        client.pause_sec = pause_sec
    if schedule_key:
        client.keys["SchoolSchedule"] = str(schedule_key).strip()
    if meal_key:
        client.keys["mealServiceDietInfo"] = str(meal_key).strip()

    load_dtm = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    total_calls_used = 0
    total_meal_written = 0
    total_sched_written = 0
    skipped_non_target_rows = 0
    meals_total = 0
    sched_total = 0
    sched_done = resume_sched_done
    meal_done = resume_meal_done
    first_err: str | None = None
    last_error_code: str | None = None
    quota_paused = False
    partial_failed = False

    def _save_manifest(status_label: str, err_code: str | None, keep_ep_flags: bool) -> None:
        patch: dict[str, Any] = {
            "status": status_label,
            "collection_mode": "bulk_office",
            "last_error_code": err_code,
            "last_attempt_at": _utc_now_iso(),
            "calls_used": total_calls_used,
            "rows_added": total_meal_written + total_sched_written,
            "completed_codes": None,
            "bulk_sched_done": sched_done if keep_ep_flags else None,
            "bulk_meal_done": meal_done if keep_ep_flags else None,
        }
        rebuild_month_manifest(ym, data_dir=data_dir, office_updates={atpt_code: patch})

    # ── 1) SchoolSchedule bulk fetch ─────────────────────────────────────────
    if not sched_done:
        sched_params = {
            "ATPT_OFCDC_SC_CODE": atpt_code,
            "AA_FROM_YMD": from_ymd,
            "AA_TO_YMD": to_ymd,
        }
        try:
            if hasattr(client, "_get_page"):
                sc_code, sched_raw, sc_calls, sc_err = _fetch_office_paginated(
                    client,
                    "SchoolSchedule",
                    sched_params,
                    page_size=page_size,
                    max_pages=max_pages,
                    workers=workers,
                    pause_sec=pause_sec,
                    sleep_fn=sleep_fn,
                )
            else:
                sc_code, sched_raw = call_with_backoff(
                    lambda: client.fetch_schedule_by_office(atpt_code, from_ymd, to_ymd),
                    sleep_fn=sleep_fn,
                )
                sc_calls, sc_err = 1, None
            total_calls_used += sc_calls

            if sc_err:
                partial_failed = True
                last_error_code = sc_code
                first_err = sc_err
            else:
                by_school_date: dict[str, dict[str, list[dict[str, Any]]]] = {}
                for s_row in sched_raw:
                    nc = str(s_row.get("SD_SCHUL_CODE", "")).strip()
                    ymd = str(s_row.get("AA_YMD", "")).strip()
                    if not nc or not ymd:
                        continue
                    if target_set and nc not in target_set:
                        skipped_non_target_rows += 1
                        continue
                    by_school_date.setdefault(nc, {}).setdefault(ymd, []).append(s_row)

                schools_to_expand = sorted_codes if target_set else sorted(by_school_date.keys())
                sched_transformed: list[dict[str, Any]] = []
                for nc in schools_to_expand:
                    school_dates = by_school_date.get(nc) or {}
                    for ymd in dates:
                        day_rows = school_dates.get(ymd) or []
                        day_code = "INFO-000" if day_rows else "INFO-200"
                        agg = aggregate_schedule_rows(atpt_code, nc, ymd, day_code, day_rows)
                        sched_transformed.append(_transform_sched_agg(agg, load_dtm))

                if sched_transformed:
                    sched_total = upsert_schedules_month(ym, sched_transformed, data_dir=data_dir)
                    total_sched_written = len(sched_transformed)
                    if sqlite_out:
                        _upsert_sqlite_transformed(sqlite_out, [], sched_transformed)

                sched_done = True
                _save_manifest("partial", None, keep_ep_flags=True)

        except NeisRateLimitError as rl_exc:
            quota_paused = True
            last_error_code = "ERROR-337"
            first_err = str(rl_exc)
            _save_manifest("quota_paused", "ERROR-337", keep_ep_flags=True)
        except Exception as exc:
            partial_failed = True
            last_error_code = "HTTP_ERROR"
            first_err = f"SchoolSchedule: {exc}"
            _save_manifest("failed", last_error_code, keep_ep_flags=True)

    # ── 2) mealServiceDietInfo bulk fetch ────────────────────────────────────
    if not quota_paused and not partial_failed and not meal_done:
        meal_params = {
            "ATPT_OFCDC_SC_CODE": atpt_code,
            "MLSV_FROM_YMD": from_ymd,
            "MLSV_TO_YMD": to_ymd,
        }
        try:
            if hasattr(client, "_get_page"):
                ml_code, meal_raw, ml_calls, ml_err = _fetch_office_paginated(
                    client,
                    "mealServiceDietInfo",
                    meal_params,
                    page_size=page_size,
                    max_pages=max_pages,
                    workers=workers,
                    pause_sec=pause_sec,
                    sleep_fn=sleep_fn,
                )
            else:
                ml_code, meal_raw = call_with_backoff(
                    lambda: client.fetch_meals_by_office(atpt_code, from_ymd, to_ymd),
                    sleep_fn=sleep_fn,
                )
                ml_calls, ml_err = 1, None
            total_calls_used += ml_calls

            if ml_err:
                partial_failed = True
                last_error_code = ml_code
                first_err = first_err or ml_err
            else:
                meal_transformed: list[dict[str, Any]] = []
                for m_row in meal_raw:
                    nc = str(m_row.get("SD_SCHUL_CODE", "")).strip()
                    if target_set and nc not in target_set:
                        skipped_non_target_rows += 1
                        continue
                    t_row = _transform_meal_row(m_row, load_dtm)
                    if t_row is not None:
                        meal_transformed.append(t_row)

                if meal_transformed:
                    meals_total = upsert_meals_month(ym, meal_transformed, data_dir=data_dir)
                    total_meal_written = len(meal_transformed)
                    if sqlite_out:
                        _upsert_sqlite_transformed(sqlite_out, meal_transformed, [])

                meal_done = True

        except NeisRateLimitError as rl_exc:
            quota_paused = True
            last_error_code = "ERROR-337"
            first_err = first_err or str(rl_exc)
            _save_manifest("quota_paused", "ERROR-337", keep_ep_flags=True)
        except Exception as exc:
            partial_failed = True
            last_error_code = "HTTP_ERROR"
            first_err = first_err or f"mealServiceDietInfo: {exc}"
            _save_manifest("partial" if sched_done else "failed", last_error_code, keep_ep_flags=True)

    # ── 3) Finalize manifest status ──────────────────────────────────────────
    if quota_paused:
        final_manifest_status = "quota_paused"
    elif partial_failed:
        final_manifest_status = "partial" if (sched_done or meal_done) else "failed"
        _save_manifest(final_manifest_status, last_error_code, keep_ep_flags=True)
    elif total_meal_written == 0 and not resume_meal_done:
        final_manifest_status = "empty_verified"
        _save_manifest("empty_verified", None, keep_ep_flags=False)
    else:
        final_manifest_status = "complete"
        _save_manifest("complete", None, keep_ep_flags=False)

    legacy_status = {
        "complete": "SUCCESS",
        "empty_verified": "SUCCESS",
        "quota_paused": "QUOTA_PAUSED",
        "partial": "PARTIAL",
        "failed": "ERROR",
    }.get(final_manifest_status, "ERROR")

    return {
        "status": legacy_status,
        "manifest_status": final_manifest_status,
        "collection_mode": "bulk_office",
        "year_month": ym,
        "office_code": atpt_code,
        "date_range": {"from": from_ymd, "to": to_ymd},
        "matched_target_schools": len(sorted_codes),
        "unmatched_in_bridge": unmatched_cnt,
        "code25_or_non_target_in_bridge": non_target_cnt,
        "skipped_non_target_rows": skipped_non_target_rows,
        "calls_used": total_calls_used,
        "rows_added": total_meal_written + total_sched_written,
        "first_error": first_err,
        "last_error_code": last_error_code,
        "meal_rows_written": total_meal_written,
        "meal_partition_total": meals_total,
        "sched_rows_written": total_sched_written,
        "sched_partition_total": sched_total,
        "bulk_sched_done": sched_done,
        "bulk_meal_done": meal_done,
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
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sleep_fn: Callable[[float], None] = time.sleep,
    allow_overwrite_baseline: bool = False,
) -> dict[str, Any]:
    """Legacy per-school collector retained for `--mode per-school` and backwards compatibility."""
    ym = normalize_year_month(year_month)
    atpt_code = str(office_code or "").strip().upper()
    from_ymd, to_ymd = month_date_bounds(ym)
    dates = iter_yyyymmdd(from_ymd, to_ymd)

    if ym in PROTECTED_BASELINES and not allow_overwrite_baseline:
        return {
            "status": "SKIPPED_PROTECTED",
            "manifest_status": "skipped_protected_baseline",
            "year_month": ym,
            "office_code": atpt_code,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "reason": f"{ym} is a protected baseline; pass --allow-overwrite-baseline to overwrite.",
            "calls_used": 0,
            "rows_added": 0,
        }

    sorted_codes, unmatched_cnt, non_target_cnt = _load_target_codes_ro(db_path, atpt_code)

    manifest = load_manifest(data_dir)
    prev_meta = (((manifest.get("partitions") or {}).get(ym) or {}).get("offices") or {}).get(atpt_code) or {}
    prev_status = str(prev_meta.get("status") or "").strip().lower()
    prev_completed: set[str] = set()
    if prev_status in RESUMABLE_STATUSES:
        prev_completed = {str(c).strip() for c in (prev_meta.get("completed_codes") or []) if str(c).strip()}

    remaining_codes = [sc for sc in sorted_codes if sc not in prev_completed]

    if dry_run:
        return {
            "status": "DRY_RUN",
            "manifest_status": "dry_run",
            "year_month": ym,
            "office_code": atpt_code,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "matched_target_schools": len(sorted_codes),
            "already_completed_checkpoint": len(prev_completed),
            "remaining_target_schools": len(remaining_codes),
            "unmatched_in_bridge": unmatched_cnt,
            "code25_or_non_target_in_bridge": non_target_cnt,
            "calls_used": 0,
            "rows_added": 0,
        }

    if not remaining_codes and sorted_codes:
        now_iso = _utc_now_iso()
        rebuild_month_manifest(
            ym,
            data_dir=data_dir,
            office_updates={
                atpt_code: {
                    "status": "complete",
                    "last_error_code": None,
                    "last_attempt_at": now_iso,
                    "calls_used": 0,
                    "rows_added": 0,
                    "completed_codes": None,
                }
            },
        )
        return {
            "status": "SUCCESS",
            "manifest_status": "complete",
            "year_month": ym,
            "office_code": atpt_code,
            "date_range": {"from": from_ymd, "to": to_ymd},
            "schools_attempted": 0,
            "schools_succeeded": len(prev_completed),
            "schools_failed": 0,
            "calls_used": 0,
            "rows_added": 0,
            "first_error": None,
            "last_error_code": None,
            "meal_rows_written": 0,
            "sched_rows_written": 0,
        }

    client = NeisReadOnlyClient()
    if schedule_key:
        client.keys["SchoolSchedule"] = str(schedule_key).strip()
    if meal_key:
        client.keys["mealServiceDietInfo"] = str(meal_key).strip()

    def _fetch_one(
        neis_code: str,
    ) -> tuple[str, str, list[dict[str, Any]], str, list[dict[str, Any]], int, str | None, str | None]:
        calls = 0
        try:
            calls += 1
            sc_code, sched_raw = call_with_backoff(
                lambda: client.fetch_schedule(atpt_code, neis_code, from_ymd, to_ymd),
                sleep_fn=sleep_fn,
            )
            sc_msg = str(client.last_result_message.get("SchoolSchedule", ""))
            if is_error_337(sc_code, sc_msg):
                raise NeisRateLimitError(f"NEIS API ERROR-337 (SchoolSchedule): {sc_msg}")
            if str(sc_code).startswith("ERROR-"):
                return neis_code, str(sc_code), [], "SKIPPED", [], calls, str(sc_code), f"SchoolSchedule {sc_code}: {sc_msg}"

            calls += 1
            ml_code, meal_raw = call_with_backoff(
                lambda: client.fetch_meals(atpt_code, neis_code, from_ymd, to_ymd),
                sleep_fn=sleep_fn,
            )
            ml_msg = str(client.last_result_message.get("mealServiceDietInfo", ""))
            if is_error_337(ml_code, ml_msg):
                raise NeisRateLimitError(f"NEIS API ERROR-337 (mealServiceDietInfo): {ml_msg}")
            if str(ml_code).startswith("ERROR-"):
                return (
                    neis_code,
                    str(sc_code),
                    sched_raw,
                    str(ml_code),
                    [],
                    calls,
                    str(ml_code),
                    f"mealServiceDietInfo {ml_code}: {ml_msg}",
                )

            return neis_code, str(sc_code), sched_raw, str(ml_code), meal_raw, calls, None, None
        except NeisRateLimitError:
            raise
        except Exception as exc:
            err_code = "ERROR-337" if is_error_337(exc) else "HTTP_ERROR"
            if err_code == "ERROR-337":
                raise NeisRateLimitError(str(exc)) from None
            return neis_code, "ERROR", [], "ERROR", [], calls, err_code, str(exc)

    load_dtm = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    completed_codes: set[str] = set(prev_completed)
    total_meal_written = 0
    total_sched_written = 0
    total_calls_used = 0
    ok_cnt = 0
    fail_cnt = 0
    first_err: str | None = None
    last_error_code: str | None = None
    quota_paused = False
    meals_total = 0
    sched_total = 0

    eff_chunk = max(1, int(chunk_size))
    eff_workers = max(1, min(16, int(workers)))

    def _flush_checkpoint(
        chunk_meals: list[dict[str, Any]],
        chunk_scheds: list[dict[str, Any]],
        status_label: str,
        err_code: str | None,
        keep_checkpoint: bool,
    ) -> None:
        nonlocal meals_total, sched_total
        if chunk_meals:
            meals_total = upsert_meals_month(ym, chunk_meals, data_dir=data_dir)
        if chunk_scheds:
            sched_total = upsert_schedules_month(ym, chunk_scheds, data_dir=data_dir)

        office_patch: dict[str, Any] = {
            "status": status_label,
            "last_error_code": err_code,
            "last_attempt_at": _utc_now_iso(),
            "calls_used": total_calls_used,
            "rows_added": total_meal_written + total_sched_written,
            "completed_codes": sorted(completed_codes) if keep_checkpoint else None,
        }
        rebuild_month_manifest(ym, data_dir=data_dir, office_updates={atpt_code: office_patch})

    for start in range(0, len(remaining_codes), eff_chunk):
        chunk = remaining_codes[start : start + eff_chunk]
        chunk_meals: list[dict[str, Any]] = []
        chunk_scheds: list[dict[str, Any]] = []

        with ThreadPoolExecutor(max_workers=eff_workers) as pool:
            futures = {pool.submit(_fetch_one, sc): sc for sc in chunk}
            for fut in as_completed(futures):
                try:
                    neis_code, sc_code, sched_raw, ml_code, meal_raw, calls, err_code, err = fut.result()
                except NeisRateLimitError as rl_exc:
                    quota_paused = True
                    last_error_code = "ERROR-337"
                    first_err = first_err or str(rl_exc)
                    for pending_fut in futures:
                        if pending_fut is not fut:
                            pending_fut.cancel()
                    break

                total_calls_used += calls
                if err:
                    fail_cnt += 1
                    last_error_code = err_code or "ERROR"
                    if first_err is None:
                        first_err = f"{neis_code}: {err}"
                    continue

                ok_cnt += 1
                completed_codes.add(neis_code)

                for m_row in meal_raw:
                    t_row = _transform_meal_row(m_row, load_dtm)
                    if t_row is not None:
                        chunk_meals.append(t_row)

                by_date: dict[str, list[dict[str, Any]]] = {}
                for s_row in sched_raw:
                    ymd = str(s_row.get("AA_YMD", "")).strip()
                    if ymd:
                        by_date.setdefault(ymd, []).append(s_row)
                for ymd in dates:
                    day_rows = by_date.get(ymd) or []
                    day_code = "INFO-000" if day_rows else "INFO-200"
                    agg = aggregate_schedule_rows(atpt_code, neis_code, ymd, day_code, day_rows)
                    chunk_scheds.append(_transform_sched_agg(agg, load_dtm))

        total_meal_written += len(chunk_meals)
        total_sched_written += len(chunk_scheds)

        if quota_paused:
            _flush_checkpoint(chunk_meals, chunk_scheds, "quota_paused", "ERROR-337", keep_checkpoint=True)
            break

        has_more_chunks = (start + eff_chunk) < len(remaining_codes)
        if has_more_chunks:
            _flush_checkpoint(chunk_meals, chunk_scheds, "partial", last_error_code, keep_checkpoint=True)
        else:
            if fail_cnt > 0 and ok_cnt == 0 and remaining_codes:
                final_status = "failed"
                keep_ckpt = True
            elif fail_cnt > 0:
                final_status = "partial"
                keep_ckpt = True
            elif total_meal_written == 0 and not prev_completed:
                final_status = "empty_verified"
                keep_ckpt = False
            else:
                final_status = "complete"
                keep_ckpt = False
            _flush_checkpoint(
                chunk_meals,
                chunk_scheds,
                final_status,
                last_error_code if final_status in {"partial", "failed"} else None,
                keep_checkpoint=keep_ckpt,
            )

    if not remaining_codes and not sorted_codes:
        final_manifest_status = "empty_verified"
        _flush_checkpoint([], [], final_manifest_status, None, keep_checkpoint=False)
    elif quota_paused:
        final_manifest_status = "quota_paused"
    elif fail_cnt > 0 and ok_cnt == 0 and remaining_codes:
        final_manifest_status = "failed"
    elif fail_cnt > 0:
        final_manifest_status = "partial"
    elif total_meal_written == 0 and not prev_completed:
        final_manifest_status = "empty_verified"
    else:
        final_manifest_status = "complete"

    legacy_status = {
        "complete": "SUCCESS",
        "empty_verified": "SUCCESS",
        "quota_paused": "QUOTA_PAUSED",
        "partial": "PARTIAL",
        "failed": "ERROR",
    }.get(final_manifest_status, "ERROR")

    return {
        "status": legacy_status,
        "manifest_status": final_manifest_status,
        "year_month": ym,
        "office_code": atpt_code,
        "date_range": {"from": from_ymd, "to": to_ymd},
        "schools_attempted": ok_cnt + fail_cnt,
        "schools_succeeded": ok_cnt,
        "schools_failed": fail_cnt,
        "calls_used": total_calls_used,
        "rows_added": total_meal_written + total_sched_written,
        "first_error": first_err,
        "last_error_code": last_error_code,
        "meal_rows_written": total_meal_written,
        "meal_partition_total": meals_total,
        "sched_rows_written": total_sched_written,
        "sched_partition_total": sched_total,
    }


def _aggregate_run_status(results: list[dict[str, Any]]) -> str:
    """Compute a single workflow output status across 1+ offices in a run."""
    if not results:
        return "nothing_todo"
    statuses = [str(r.get("manifest_status") or "").lower() for r in results]
    if "dry_run" in statuses:
        return "dry_run"
    if "quota_paused" in statuses:
        return "quota_paused"
    if "failed" in statuses:
        return "failed"
    if "partial" in statuses:
        return "partial"
    if all(s in {"skipped_complete", "skipped_protected_baseline"} for s in statuses):
        return "nothing_todo"
    active = [s for s in statuses if s not in {"skipped_complete", "skipped_protected_baseline"}]
    if active and all(s == "empty_verified" for s in active):
        return "empty_verified"
    return "complete"


def _resolve_cli_targets(args: argparse.Namespace) -> list[tuple[str, str]]:
    """Resolve CLI arguments into ordered `(year_month, office_code)` targets."""
    has_explicit_months = bool(args.months or args.month_range or args.year_month)
    has_explicit_offices = bool(args.offices or args.office)

    if args.auto_queue or (not has_explicit_months and not has_explicit_offices):
        manifest = load_manifest(args.data_dir)
        school_counts = _load_all_office_school_counts(args.db)
        offices = parse_csv_offices(args.offices) if args.offices else (
            [args.office.strip().upper()] if args.office else None
        )
        return select_auto_queue_targets(
            manifest,
            school_counts=school_counts,
            max_schools_per_run=args.max_schools_per_run,
            offices=offices,
        )

    months: list[str] = []
    if args.month_range:
        months.extend(
            expand_month_range(
                args.month_range,
                protected_months=PROTECTED_BASELINES,
                allow_protected=args.allow_overwrite_baseline,
            )
        )
    if args.months:
        for ym in parse_csv_months(args.months):
            if ym not in months:
                months.append(ym)
    if args.year_month:
        ym = normalize_year_month(args.year_month)
        if ym not in months:
            months.append(ym)

    if not months:
        raise ValueError("No target months resolved (check --months / --range / --year-month).")

    if args.offices:
        offices = parse_csv_offices(args.offices)
    elif args.office:
        offices = parse_csv_offices(args.office)
    else:
        offices = list(ALL_OFFICES)

    return [(ym, off) for ym in months for off in offices]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Collect NEIS monthly windows into zstd Parquet partitions (v3.1.0 bulk office pagination)."
    )
    # Legacy single-target flags (kept for GitHub Actions & backward compatibility)
    parser.add_argument("--year-month", default="", help="Target month (YYYY-MM) for manual override")
    parser.add_argument("--office", default="", help="Office code (e.g. F10, J10) for manual override")
    # New batch / targeted backfill flags
    parser.add_argument("--months", default="", help="Comma-separated target months (e.g. 2026-12 or 2026-10,2026-11)")
    parser.add_argument("--range", dest="month_range", default="", help="Inclusive month range YYYY-MM:YYYY-MM (auto-skips 2025-12)")
    parser.add_argument("--offices", default="", help="Comma-separated office codes (e.g. N10,P10,R10,S10,T10)")
    parser.add_argument("--mode", choices=["bulk", "per-school"], default="bulk", help="Collection mode (default: bulk)")
    parser.add_argument("--page-size", type=int, default=DEFAULT_BULK_PAGE_SIZE, help=f"NEIS page size for bulk mode (default: {DEFAULT_BULK_PAGE_SIZE})")
    parser.add_argument("--max-pages", type=int, default=DEFAULT_BULK_MAX_PAGES, help=f"Safety cap on pages per (office, month, endpoint) (default: {DEFAULT_BULK_MAX_PAGES})")
    parser.add_argument("--pause", type=float, default=DEFAULT_PAUSE_SEC, help=f"Pause seconds between sequential pages (default: {DEFAULT_PAUSE_SEC})")
    parser.add_argument("--force", action="store_true", help="Re-collect offices already marked complete in manifest.json")
    parser.add_argument("--allow-overwrite-baseline", action="store_true", help="Explicitly allow overwriting protected baseline (2025-12)")
    parser.add_argument("--sqlite-out", default="", help="Optional SQLite DB path for dual upsert into fact_meal_daily/fact_schedule_daily")
    # Existing queue / runtime flags
    parser.add_argument("--auto-queue", action="store_true", help="Auto-select next targets from data/manifest.json")
    parser.add_argument(
        "--max-schools-per-run",
        type=int,
        default=DEFAULT_MAX_SCHOOLS_PER_RUN,
        help=f"Maximum school budget per auto-queue run (default: {DEFAULT_MAX_SCHOOLS_PER_RUN})",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"Checkpoint flush interval in schools for per-school mode (default: {DEFAULT_CHUNK_SIZE})",
    )
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Read-only SQLite DB path for dim_school_bridge lookup")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Target data directory for Parquet & manifest.json")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help=f"Concurrent worker count (default: {DEFAULT_WORKERS})")
    parser.add_argument("--dry-run", action="store_true", help="Plan targets without calling NEIS API or writing files")
    parser.add_argument("--github-output", default="", help="Path to GitHub Actions $GITHUB_OUTPUT file")
    args = parser.parse_args(argv)

    use_auto = bool(args.auto_queue) or not (args.months or args.month_range or args.year_month or args.offices or args.office)

    if not use_auto and not (args.months or args.month_range or args.year_month):
        parser.error("Provide --months, --range, --year-month, or --auto-queue.")

    targets = _resolve_cli_targets(args)
    if not targets:
        payload = {"status": "NOTHING_TODO", "manifest_status": "nothing_todo", "targets": []}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        write_github_output(
            args.github_output,
            {
                "status": "nothing_todo",
                "targets": "",
                "rows_added": 0,
                "calls_used": 0,
                "last_error_code": "",
            },
        )
        return 0

    results: list[dict[str, Any]] = []
    for ym, off in targets:
        if args.mode == "per-school":
            res = collect_office_month_to_parquet(
                year_month=ym,
                office_code=off,
                db_path=args.db,
                data_dir=args.data_dir,
                workers=args.workers,
                dry_run=args.dry_run,
                chunk_size=args.chunk_size,
                allow_overwrite_baseline=args.allow_overwrite_baseline,
            )
        else:
            res = collect_office_month_bulk(
                year_month=ym,
                office_code=off,
                db_path=args.db,
                data_dir=args.data_dir,
                workers=args.workers,
                dry_run=args.dry_run,
                page_size=args.page_size,
                max_pages=args.max_pages,
                pause_sec=args.pause,
                force=args.force,
                allow_overwrite_baseline=args.allow_overwrite_baseline,
                sqlite_out=args.sqlite_out or None,
            )
        results.append(res)
        if res.get("manifest_status") in {"quota_paused", "failed"}:
            # Stop immediately on ERROR-337 or hard failure; never touch the next target.
            break

    agg_status = _aggregate_run_status(results)
    total_rows_added = sum(int(r.get("rows_added") or 0) for r in results)
    total_calls_used = sum(int(r.get("calls_used") or 0) for r in results)
    last_err = next((r.get("last_error_code") for r in reversed(results) if r.get("last_error_code")), "")
    target_summary = ",".join(f"{r.get('year_month')}:{r.get('office_code')}" for r in results)

    write_github_output(
        args.github_output,
        {
            "status": agg_status,
            "targets": target_summary,
            "rows_added": total_rows_added,
            "calls_used": total_calls_used,
            "last_error_code": last_err or "",
        },
    )

    if len(results) == 1 and not use_auto:
        print(json.dumps(results[0], ensure_ascii=False, indent=2))
    else:
        print(
            json.dumps(
                {
                    "status": agg_status,
                    "targets": target_summary,
                    "rows_added": total_rows_added,
                    "calls_used": total_calls_used,
                    "last_error_code": last_err or None,
                    "results": results,
                },
                ensure_ascii=False,
                indent=2,
            )
        )

    return 1 if agg_status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
