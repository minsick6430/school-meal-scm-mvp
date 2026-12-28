"""Non-destructive export from SQLite (scm_mvp.db or .db.gz) to monthly zstd Parquet partitions.

Reads `fact_meal_daily` and `fact_schedule_daily` read-only and splits them into:
  - `<data-dir>/meals/YYYY-MM.parquet`
  - `<data-dir>/schedules/YYYY-MM.parquet`
  - `<data-dir>/manifest.json`

Never modifies or deletes the source SQLite DB.

Usage:
    python etl/export_db_to_parquet.py --dry-run
    python etl/export_db_to_parquet.py --db data/scm_mvp.db --data-dir data
"""
from __future__ import annotations

import argparse
import gzip
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_access.parquet_store import (
    DEFAULT_DATA_DIR,
    MEAL_COLUMNS,
    SCHEDULE_COLUMNS,
    rebuild_month_manifest,
    upsert_meals_month,
    upsert_schedules_month,
    ymd_to_year_month,
)
from db import DEFAULT_DB_PATH


def _open_readonly_maybe_gz(db_path: Path) -> tuple[sqlite3.Connection, Path | None]:
    """Open SQLite read-only, transparently extracting `.db.gz` to a temp file if needed."""
    tmp_file: Path | None = None
    src = Path(db_path)
    gz_candidate = src.with_suffix(src.suffix + ".gz") if not str(src).endswith(".gz") else src
    if str(src).endswith(".gz") or (not src.exists() and gz_candidate.exists()):
        real_gz = src if str(src).endswith(".gz") else gz_candidate
        fd, tmp_name = tempfile.mkstemp(prefix="scm_export_", suffix=".db")
        os.close(fd)
        tmp_file = Path(tmp_name)
        with gzip.open(real_gz, "rb") as f_in, open(tmp_file, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)
        target = tmp_file
    else:
        target = src

    uri = f"file:{target.resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn, tmp_file


def export_db_to_parquet(
    db_path: Path | str = DEFAULT_DB_PATH,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Export all `fact_meal_daily` and `fact_schedule_daily` rows by YYYY-MM into Parquet partitions."""
    conn, tmp_file = _open_readonly_maybe_gz(Path(db_path))
    try:
        meals_df = pd.read_sql_query(
            f"SELECT {', '.join(MEAL_COLUMNS)} FROM fact_meal_daily",
            conn,
        )
        sched_df = pd.read_sql_query(
            f"SELECT {', '.join(SCHEDULE_COLUMNS)} FROM fact_schedule_daily",
            conn,
        )
    finally:
        conn.close()
        if tmp_file and tmp_file.exists():
            tmp_file.unlink(missing_ok=True)

    meals_df["_ym"] = meals_df["meal_date"].map(ymd_to_year_month) if not meals_df.empty else []
    sched_df["_ym"] = sched_df["aa_ymd"].map(ymd_to_year_month) if not sched_df.empty else []

    meal_months = sorted({m for m in meals_df["_ym"].dropna().tolist()}) if not meals_df.empty else []
    sched_months = sorted({m for m in sched_df["_ym"].dropna().tolist()}) if not sched_df.empty else []
    all_months = sorted(set(meal_months) | set(sched_months))

    summary: dict[str, dict[str, int]] = {}
    for ym in all_months:
        m_part = meals_df[meals_df["_ym"] == ym][MEAL_COLUMNS] if not meals_df.empty else pd.DataFrame(columns=MEAL_COLUMNS)
        s_part = sched_df[sched_df["_ym"] == ym][SCHEDULE_COLUMNS] if not sched_df.empty else pd.DataFrame(columns=SCHEDULE_COLUMNS)
        if not dry_run:
            m_tot = upsert_meals_month(ym, m_part, data_dir=data_dir) if not m_part.empty else 0
            s_tot = upsert_schedules_month(ym, s_part, data_dir=data_dir) if not s_part.empty else 0
            rebuild_month_manifest(ym, data_dir=data_dir)
            summary[ym] = {
                "meals_exported": int(len(m_part)),
                "meals_partition_total": int(m_tot),
                "sched_exported": int(len(s_part)),
                "sched_partition_total": int(s_tot),
            }
        else:
            summary[ym] = {
                "meals_exported": int(len(m_part)),
                "sched_exported": int(len(s_part)),
            }

    return {
        "status": "DRY_RUN" if dry_run else "SUCCESS",
        "db_path": str(db_path),
        "data_dir": str(data_dir),
        "months": all_months,
        "meal_rows_total": int(len(meals_df)),
        "sched_rows_total": int(len(sched_df)),
        "partitions": summary,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Non-destructively export SQLite meal/schedule facts to monthly zstd Parquet.")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Source SQLite DB path (scm_mvp.db or .db.gz)")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Target data directory for meals/, schedules/, manifest.json")
    parser.add_argument("--dry-run", action="store_true", help="Inspect row counts by YYYY-MM without writing Parquet files")
    args = parser.parse_args(argv)

    res = export_db_to_parquet(args.db, args.data_dir, dry_run=args.dry_run)
    print(f"[{res['status']}] months={len(res['months'])} meals={res['meal_rows_total']:,} sched={res['sched_rows_total']:,}")
    for ym, st in res["partitions"].items():
        print(f"  {ym}: meals={st['meals_exported']:,}, sched={st['sched_exported']:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
