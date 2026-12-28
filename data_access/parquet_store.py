"""Monthly zstd Parquet partition store for NEIS meal & schedule facts.

Layout under `data_dir` (default: `<project_root>/data`):
  - `meals/YYYY-MM.parquet`      (natural PK: neis_code, meal_date, meal_code)
  - `schedules/YYYY-MM.parquet`  (natural PK: neis_code, aa_ymd)
  - `manifest.json`              (per-month, per-office coverage & status metadata)
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"

MEAL_COLUMNS = [
    "neis_code",
    "atpt_code",
    "meal_date",
    "meal_code",
    "mlsv_fgr",
    "menu_raw",
    "menu_clean",
    "potato_signal",
    "orplc_raw",
    "orplc_clean",
    "orplc_quality_flag",
    "cal_kcal",
    "load_dtm",
]
MEAL_PK = ["neis_code", "meal_date", "meal_code"]

SCHEDULE_COLUMNS = [
    "neis_code",
    "atpt_code",
    "aa_ymd",
    "api_result_code",
    "is_normal_school_day",
    "raw_row_count",
    "event_names_json",
    "sbtr_types_json",
    "grade_flags_json",
    "meal_rule_summary",
    "breakfast_served",
    "lunch_served",
    "dinner_served",
    "load_dtm",
]
SCHEDULE_PK = ["neis_code", "aa_ymd"]

MEAL_SCHEMA = pa.schema(
    [
        ("neis_code", pa.string()),
        ("atpt_code", pa.string()),
        ("meal_date", pa.string()),
        ("meal_code", pa.string()),
        ("mlsv_fgr", pa.int64()),
        ("menu_raw", pa.string()),
        ("menu_clean", pa.string()),
        ("potato_signal", pa.string()),
        ("orplc_raw", pa.string()),
        ("orplc_clean", pa.string()),
        ("orplc_quality_flag", pa.string()),
        ("cal_kcal", pa.float64()),
        ("load_dtm", pa.string()),
    ]
)

SCHEDULE_SCHEMA = pa.schema(
    [
        ("neis_code", pa.string()),
        ("atpt_code", pa.string()),
        ("aa_ymd", pa.string()),
        ("api_result_code", pa.string()),
        ("is_normal_school_day", pa.int64()),
        ("raw_row_count", pa.int64()),
        ("event_names_json", pa.string()),
        ("sbtr_types_json", pa.string()),
        ("grade_flags_json", pa.string()),
        ("meal_rule_summary", pa.string()),
        ("breakfast_served", pa.int64()),
        ("lunch_served", pa.int64()),
        ("dinner_served", pa.int64()),
        ("load_dtm", pa.string()),
    ]
)

_YM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def normalize_year_month(value: str) -> str:
    """Validate and normalize YYYY-MM (also accepts YYYYMM)."""
    s = str(value or "").strip()
    if len(s) == 6 and s.isdigit():
        s = f"{s[:4]}-{s[4:6]}"
    if not _YM_RE.match(s):
        raise ValueError(f"Invalid year_month format: {value!r} (expected YYYY-MM)")
    return s


def ymd_to_year_month(ymd: str | None) -> str | None:
    s = str(ymd or "").strip()
    if len(s) >= 6 and s[:6].isdigit():
        ym = f"{s[:4]}-{s[4:6]}"
        return ym if _YM_RE.match(ym) else None
    return None


def _meals_path(year_month: str, data_dir: Path | str = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "meals" / f"{normalize_year_month(year_month)}.parquet"


def _schedules_path(year_month: str, data_dir: Path | str = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "schedules" / f"{normalize_year_month(year_month)}.parquet"


def _manifest_path(data_dir: Path | str = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "manifest.json"


def _rows_to_df(rows: list[dict[str, Any]] | pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    if isinstance(rows, pd.DataFrame):
        df = rows.copy()
    else:
        df = pd.DataFrame(rows or [])
    for col in columns:
        if col not in df.columns:
            df[col] = None
    return df[columns]


def _coerce_table(df: pd.DataFrame, schema: pa.Schema) -> pa.Table:
    arrays: list[pa.Array] = []
    for field in schema:
        s = df[field.name]
        if pa.types.is_int64(field.type):
            num = pd.to_numeric(s, errors="coerce")
            vals = [None if pd.isna(v) else int(v) for v in num]
            arrays.append(pa.array(vals, type=pa.int64()))
        elif pa.types.is_float64(field.type):
            num = pd.to_numeric(s, errors="coerce")
            vals = [None if pd.isna(v) else float(v) for v in num]
            arrays.append(pa.array(vals, type=pa.float64()))
        else:
            vals = [None if (v is None or pd.isna(v)) else str(v) for v in s]
            arrays.append(pa.array(vals, type=pa.string()))
    return pa.Table.from_arrays(arrays, schema=schema)


def write_parquet_atomic(
    path: Path | str,
    df: pd.DataFrame,
    schema: pa.Schema,
    compression: str = "zstd",
) -> int:
    """Atomically write a DataFrame to a zstd-compressed Parquet file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    table = _coerce_table(df, schema)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}_",
        suffix=".parquet.tmp",
        dir=str(target.parent),
    )
    os.close(fd)
    try:
        pq.write_table(table, tmp_name, compression=compression)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise
    return int(table.num_rows)


def write_manifest_atomic(
    manifest: dict[str, Any],
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Atomically write `manifest.json` via temp file + `os.replace` with rollback cleanup."""
    d = Path(data_dir)
    d.mkdir(parents=True, exist_ok=True)
    mp = _manifest_path(d)
    fd, tmp_name = tempfile.mkstemp(prefix=".manifest_", suffix=".json.tmp", dir=str(d))
    os.close(fd)
    try:
        payload = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        Path(tmp_name).write_text(payload, encoding="utf-8")
        os.replace(tmp_name, mp)
    except Exception:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise
    return manifest


def read_meals_month(
    year_month: str,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    columns: list[str] | None = None,
    office_code: str | None = None,
) -> pd.DataFrame:
    """Read a single month's meal Parquet partition (empty DataFrame if absent)."""
    p = _meals_path(year_month, data_dir)
    if not p.exists():
        return pd.DataFrame(columns=columns or MEAL_COLUMNS)
    filters = [("atpt_code", "=", str(office_code).strip().upper())] if office_code else None
    table = pq.read_table(p, columns=columns, filters=filters)
    return table.to_pandas()


def read_schedules_month(
    year_month: str,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    columns: list[str] | None = None,
    office_code: str | None = None,
) -> pd.DataFrame:
    """Read a single month's schedule Parquet partition (empty DataFrame if absent)."""
    p = _schedules_path(year_month, data_dir)
    if not p.exists():
        return pd.DataFrame(columns=columns or SCHEDULE_COLUMNS)
    filters = [("atpt_code", "=", str(office_code).strip().upper())] if office_code else None
    table = pq.read_table(p, columns=columns, filters=filters)
    return table.to_pandas()


def _upsert_partition(
    path: Path,
    new_rows: list[dict[str, Any]] | pd.DataFrame,
    columns: list[str],
    pk_cols: list[str],
    schema: pa.Schema,
    sort_cols: list[str],
) -> pd.DataFrame:
    incoming = _rows_to_df(new_rows, columns)
    if path.exists():
        existing = pq.read_table(path).to_pandas()
        existing = _rows_to_df(existing, columns)
        combined = pd.concat([existing, incoming], ignore_index=True) if not incoming.empty else existing
    else:
        combined = incoming

    if combined.empty:
        write_parquet_atomic(path, combined, schema, compression="zstd")
        return combined

    for pk in pk_cols:
        combined[pk] = combined[pk].fillna("").astype(str).str.strip()
    combined = combined.drop_duplicates(subset=pk_cols, keep="last")
    combined = combined.sort_values(by=sort_cols, kind="mergesort").reset_index(drop=True)
    write_parquet_atomic(path, combined, schema, compression="zstd")
    return combined


def upsert_meals_month(
    year_month: str,
    rows: list[dict[str, Any]] | pd.DataFrame,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> int:
    """Idempotently upsert meal rows into `data/meals/YYYY-MM.parquet` (PK: neis_code, meal_date, meal_code)."""
    ym = normalize_year_month(year_month)
    df = _upsert_partition(
        _meals_path(ym, data_dir),
        rows,
        MEAL_COLUMNS,
        MEAL_PK,
        MEAL_SCHEMA,
        sort_cols=["atpt_code", "meal_date", "neis_code", "meal_code"],
    )
    return int(len(df))


def upsert_schedules_month(
    year_month: str,
    rows: list[dict[str, Any]] | pd.DataFrame,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> int:
    """Idempotently upsert schedule rows into `data/schedules/YYYY-MM.parquet` (PK: neis_code, aa_ymd)."""
    ym = normalize_year_month(year_month)
    df = _upsert_partition(
        _schedules_path(ym, data_dir),
        rows,
        SCHEDULE_COLUMNS,
        SCHEDULE_PK,
        SCHEDULE_SCHEMA,
        sort_cols=["atpt_code", "aa_ymd", "neis_code"],
    )
    return int(len(df))


def load_manifest(data_dir: Path | str = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Load `data/manifest.json` if present, else return an empty manifest structure."""
    mp = _manifest_path(data_dir)
    if not mp.exists():
        return {"schema_version": 1, "months": [], "partitions": {}, "updated_at": None}
    try:
        data = json.loads(mp.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("schema_version", 1)
            data.setdefault("months", [])
            data.setdefault("partitions", {})
            return data
    except Exception:
        pass
    return {"schema_version": 1, "months": [], "partitions": {}, "updated_at": None}


def rebuild_month_manifest(
    year_month: str,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    office_updates: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Recompute per-office stats for `year_month` from Parquet and atomically update `manifest.json`.

    Preserves existing per-office collector metadata (e.g., `status`, `last_error_code`,
    `last_attempt_at`, `calls_used`, `rows_added`, `completed_codes`) and merges any
    optional `office_updates` entries.
    """
    ym = normalize_year_month(year_month)
    d = Path(data_dir)
    d.mkdir(parents=True, exist_ok=True)

    meals_df = read_meals_month(ym, d, columns=["neis_code", "atpt_code"])
    sched_df = read_schedules_month(ym, d, columns=["neis_code", "atpt_code"])

    manifest = load_manifest(d)
    partitions = dict(manifest.get("partitions") or {})
    prev_offices = dict((partitions.get(ym) or {}).get("offices") or {})

    # Preserve non-count metadata for offices already tracked in manifest
    offices: dict[str, dict[str, Any]] = {}
    for off_key, prev_meta in prev_offices.items():
        if isinstance(prev_meta, dict):
            preserved = dict(prev_meta)
            preserved["meal_rows"] = 0
            preserved["meal_schools"] = 0
            preserved["sched_rows"] = 0
            preserved["sched_schools"] = 0
            offices[str(off_key).strip().upper()] = preserved

    if not meals_df.empty:
        meals_df["atpt_code"] = meals_df["atpt_code"].fillna("UNK").astype(str).str.strip().str.upper()
        for off, grp in meals_df.groupby("atpt_code"):
            rec = offices.setdefault(off, {"meal_rows": 0, "meal_schools": 0, "sched_rows": 0, "sched_schools": 0})
            rec["meal_rows"] = int(len(grp))
            rec["meal_schools"] = int(grp["neis_code"].astype(str).nunique())

    if not sched_df.empty:
        sched_df["atpt_code"] = sched_df["atpt_code"].fillna("UNK").astype(str).str.strip().str.upper()
        for off, grp in sched_df.groupby("atpt_code"):
            rec = offices.setdefault(off, {"meal_rows": 0, "meal_schools": 0, "sched_rows": 0, "sched_schools": 0})
            rec["sched_rows"] = int(len(grp))
            rec["sched_schools"] = int(grp["neis_code"].astype(str).nunique())

    if office_updates:
        for raw_off, patch in office_updates.items():
            off = str(raw_off).strip().upper()
            rec = offices.setdefault(off, {"meal_rows": 0, "meal_schools": 0, "sched_rows": 0, "sched_schools": 0})
            for k, v in patch.items():
                if k in {"meal_rows", "meal_schools", "sched_rows", "sched_schools"}:
                    continue
                if v is None:
                    rec.pop(k, None)
                else:
                    rec[k] = v

    # Drop empty ghost offices that have neither rows nor status metadata
    cleaned_offices: dict[str, dict[str, Any]] = {}
    for off in sorted(offices):
        rec = offices[off]
        has_counts = any(rec.get(k, 0) for k in ("meal_rows", "meal_schools", "sched_rows", "sched_schools"))
        has_meta = any(k not in {"meal_rows", "meal_schools", "sched_rows", "sched_schools"} for k in rec)
        if has_counts or has_meta:
            cleaned_offices[off] = rec

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    partitions[ym] = {
        "meal_rows": int(len(meals_df)),
        "meal_schools": int(meals_df["neis_code"].astype(str).nunique()) if not meals_df.empty else 0,
        "sched_rows": int(len(sched_df)),
        "sched_schools": int(sched_df["neis_code"].astype(str).nunique()) if not sched_df.empty else 0,
        "offices": cleaned_offices,
        "updated_at": now_iso,
    }
    months = sorted(partitions.keys())
    updated = {
        "schema_version": 1,
        "months": months,
        "partitions": {m: partitions[m] for m in months},
        "updated_at": now_iso,
    }
    return write_manifest_atomic(updated, data_dir=d)


def update_office_manifest_status(
    year_month: str,
    office_code: str,
    metadata: dict[str, Any],
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Atomically update status metadata for a single `(year_month, office_code)` entry."""
    return rebuild_month_manifest(
        year_month,
        data_dir=data_dir,
        office_updates={str(office_code).strip().upper(): metadata},
    )
