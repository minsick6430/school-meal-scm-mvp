"""Monthly NEIS collector (v3.0.0) writing directly to zstd Parquet partitions.

Key v3.0.0 additions over v2.8.2:
  - `--auto-queue`: selects the next safe `(year_month, office_code)` batch from
    `data/manifest.json` using priority order:
      P1: `2026-12` remaining uncollected offices (skips completed F10/Q10)
      P2: `2026-11` down to `2026-01` (reverse chronological)
      P3: `2025-11` down to `2025-01` (reverse chronological)
      Protected baseline `2025-12` is NEVER auto-queued or overwritten unless
      explicitly requested via manual `--year-month 2025-12 --office ...`.
  - Big-office solo batching (`J10` 경기, `B10` 서울 run solo); smaller offices
    batch 1–2 per run within `--max-schools-per-run` (default: 2500).
  - `ERROR-337` (daily traffic limit exceeded) graceful stop:
    saves all already-fetched rows atomically, marks office `quota_paused` in
    `manifest.json`, emits `status=quota_paused` to `--github-output`, exits 0.
  - `INFO-200` (no data) treated as normal empty result (never retry-looped);
    whole-office empty sets `status=empty_verified`.
  - HTTP 429 / 5xx / network timeout exponential backoff (`2s -> 4s -> 8s`, max 3 retries).
  - Chunk checkpointing (`--chunk-size`, default 100) + idempotent PK upsert.
  - Zero API key echoing/leakage.

Usage:
    python etl/fetch_neis_monthly.py --year-month 2026-12 --office F10 --dry-run
    python etl/fetch_neis_monthly.py --auto-queue --max-schools-per-run 2500 --github-output "$GITHUB_OUTPUT"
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
    # treat non-empty row counts (e.g. 2026-12 F10, Q10) as complete.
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


def _load_target_codes_ro(db_path: Path | str, atpt_code: str) -> tuple[list[str], int, int]:
    uri = f"file:{Path(db_path).resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        target_codes, unmatched_cnt, non_target_cnt = _load_office_bridge_sets(conn, atpt_code)
    finally:
        conn.close()
    return sorted(target_codes), unmatched_cnt, non_target_cnt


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
) -> dict[str, Any]:
    """Fetch a single `(year_month, office_code)` window into zstd Parquet partitions (DB is read-only).

    Supports checkpoint resumption, chunked atomic writes, HTTP 429/5xx exponential backoff,
    `INFO-200` empty handling, and immediate graceful `ERROR-337` stop (`quota_paused`).
    """
    ym = normalize_year_month(year_month)
    atpt_code = str(office_code or "").strip().upper()
    from_ymd, to_ymd = month_date_bounds(ym)
    dates = iter_yyyymmdd(from_ymd, to_ymd)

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
        # Already checkpointed every school; mark complete atomically.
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
                    # Cancel all unstarted futures immediately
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
            # Final chunk for this office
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
    """Compute a single workflow output status across 1–2 offices in a run."""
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
    if all(s == "empty_verified" for s in statuses):
        return "empty_verified"
    return "complete"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Collect NEIS monthly windows into zstd Parquet partitions (v3.0.0 safe auto-collect)."
    )
    parser.add_argument("--year-month", default="", help="Target month (YYYY-MM) for manual override")
    parser.add_argument("--office", default="", help="Office code (e.g. F10, J10) for manual override")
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
        help=f"Checkpoint flush interval in schools (default: {DEFAULT_CHUNK_SIZE})",
    )
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Read-only SQLite DB path for dim_school_bridge lookup")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Target data directory for Parquet & manifest.json")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent worker count (default: 8)")
    parser.add_argument("--dry-run", action="store_true", help="Plan targets without calling NEIS API or writing files")
    parser.add_argument("--github-output", default="", help="Path to GitHub Actions $GITHUB_OUTPUT file")
    args = parser.parse_args(argv)

    use_auto = bool(args.auto_queue) or (not args.year_month and not args.office)

    if use_auto:
        manifest = load_manifest(args.data_dir)
        school_counts = _load_all_office_school_counts(args.db)
        targets = select_auto_queue_targets(
            manifest,
            school_counts=school_counts,
            max_schools_per_run=args.max_schools_per_run,
        )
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
    else:
        if not args.year_month or not args.office:
            parser.error("Provide both --year-month and --office, or pass --auto-queue.")
        targets = [(normalize_year_month(args.year_month), str(args.office).strip().upper())]

    results: list[dict[str, Any]] = []
    for ym, off in targets:
        res = collect_office_month_to_parquet(
            year_month=ym,
            office_code=off,
            db_path=args.db,
            data_dir=args.data_dir,
            workers=args.workers,
            dry_run=args.dry_run,
            chunk_size=args.chunk_size,
        )
        results.append(res)
        if res.get("manifest_status") in {"quota_paused", "failed"}:
            # Stop immediately on ERROR-337 or hard failure; never touch the next office in the batch.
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

    # ERROR-337 (quota_paused), dry_run, nothing_todo, complete, empty_verified, partial all exit 0
    # so GitHub Actions does NOT send panic failure emails on expected quota pauses.
    return 1 if agg_status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
