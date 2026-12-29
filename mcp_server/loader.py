"""Read-only DataStoreLoader abstraction for school-meal-scm-mvp MCP server.

Supports:
  - ``local`` (default): reads ``scm_mvp.db`` / ``scm_mvp.db.gz``,
    ``meals/YYYY-MM.parquet``, ``schedules/YYYY-MM.parquet``, and ``manifest.json``
    from ``SCM_DATA_DIR`` (defaults to repo-relative ``../data``).
  - ``r2`` / ``release_url``: extensible backend hooks that validate required
    environment configuration and raise explicit config / NotImplemented errors
    until remote storage credentials are configured.

Guarantees:
  - Strictly read-only: NEVER writes, deletes, or mutates anything inside ``data/``.
  - ``.db.gz`` auto-extraction writes ONLY to the OS temp directory, keyed by
    ``(st_mtime_ns, st_size)`` so repeated calls reuse the cached file safely.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
from typing import Any

import pandas as pd
import pyarrow.parquet as pq

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SUPPORTED_BACKENDS = ("local", "r2", "release_url")
_YM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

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


class DataStoreConfigError(ValueError):
    """Raised when SCM_DATA_BACKEND or remote backend configuration is invalid."""


def normalize_year_month(value: str) -> str:
    """Validate and normalize ``YYYY-MM`` (also accepts ``YYYYMM``)."""
    s = str(value or "").strip()
    if len(s) == 6 and s.isdigit():
        s = f"{s[:4]}-{s[4:6]}"
    if not _YM_RE.match(s):
        raise ValueError(f"Invalid year_month format: {value!r} (expected YYYY-MM)")
    return s


def _extract_gzip_db_cached(gz_path: Path, cache_dir: Path | None = None) -> Path:
    """Decompress a ``.db.gz`` file to a temp path keyed by ``(st_mtime_ns, st_size)``."""
    st = gz_path.stat()
    sig = f"{st.st_mtime_ns}:{st.st_size}"
    digest = hashlib.sha256(str(gz_path.resolve()).encode("utf-8")).hexdigest()[:12]
    tmp_dir = Path(cache_dir) if cache_dir else Path(tempfile.gettempdir())
    tmp_dir.mkdir(parents=True, exist_ok=True)

    runtime_path = tmp_dir / f"school_meal_scm_mcp_{digest}.db"
    marker_path = tmp_dir / f"school_meal_scm_mcp_{digest}.db.marker"

    try:
        if runtime_path.exists() and marker_path.exists():
            if marker_path.read_text(encoding="utf-8").strip() == sig:
                return runtime_path
    except OSError:
        pass

    tmp_out = tmp_dir / f"school_meal_scm_mcp_{digest}.{os.getpid()}.tmp"
    marker_tmp = tmp_dir / f"school_meal_scm_mcp_{digest}.{os.getpid()}.marker.tmp"
    try:
        with gzip.open(gz_path, "rb") as src, open(tmp_out, "wb") as dst:
            shutil.copyfileobj(src, dst)
        os.replace(tmp_out, runtime_path)
        marker_tmp.write_text(sig, encoding="utf-8")
        os.replace(marker_tmp, marker_path)
    finally:
        for leftover in (tmp_out, marker_tmp):
            if leftover.exists():
                try:
                    leftover.unlink()
                except OSError:
                    pass
    return runtime_path


class DataStoreLoader:
    """Unified read-only loader for SQLite, Parquet partitions, and manifest.json."""

    def __init__(
        self,
        backend: str | None = None,
        data_dir: Path | str | None = None,
        cache_dir: Path | str | None = None,
    ) -> None:
        raw_backend = backend if backend is not None else os.getenv("SCM_DATA_BACKEND", "local")
        self.backend = str(raw_backend or "local").strip().lower()
        if self.backend not in SUPPORTED_BACKENDS:
            raise DataStoreConfigError(
                f"Unsupported SCM_DATA_BACKEND={self.backend!r}. "
                f"Supported values: {', '.join(SUPPORTED_BACKENDS)}."
            )

        if data_dir is not None:
            self.data_dir = Path(data_dir).expanduser().resolve()
        else:
            env_dir = os.getenv("SCM_DATA_DIR", "").strip()
            self.data_dir = (
                Path(env_dir).expanduser().resolve()
                if env_dir
                else DEFAULT_DATA_DIR.resolve()
            )
        self.cache_dir = Path(cache_dir).expanduser().resolve() if cache_dir else None

        if self.backend == "r2":
            self._validate_r2_config()
        elif self.backend == "release_url":
            self._validate_release_url_config()

    @staticmethod
    def _validate_r2_config() -> None:
        required = ("SCM_R2_ENDPOINT_URL", "SCM_R2_BUCKET", "SCM_R2_ACCESS_KEY_ID", "SCM_R2_SECRET_ACCESS_KEY")
        missing = [k for k in required if not os.getenv(k, "").strip()]
        if missing:
            raise DataStoreConfigError(
                f"SCM_DATA_BACKEND='r2' requires environment variables: {', '.join(missing)}."
            )

    @staticmethod
    def _validate_release_url_config() -> None:
        if not os.getenv("SCM_RELEASE_BASE_URL", "").strip():
            raise DataStoreConfigError(
                "SCM_DATA_BACKEND='release_url' requires SCM_RELEASE_BASE_URL environment variable."
            )

    def _ensure_local_or_raise(self, operation: str) -> None:
        if self.backend != "local":
            raise NotImplementedError(
                f"Remote backend {self.backend!r} hook is configured but not yet implemented "
                f"for {operation}. Planned for Step 4 migration (500MB .git threshold)."
            )

    def resolve_sqlite_path(self) -> Path:
        """Return path to readable SQLite file (auto-extracting ``.db.gz`` to temp if needed)."""
        self._ensure_local_or_raise("resolve_sqlite_path")
        raw_path = self.data_dir / "scm_mvp.db"
        gz_path = self.data_dir / "scm_mvp.db.gz"

        use_gz = False
        if gz_path.exists():
            if not raw_path.exists():
                use_gz = True
            else:
                try:
                    use_gz = gz_path.stat().st_mtime_ns > raw_path.stat().st_mtime_ns
                except OSError:
                    use_gz = False

        if use_gz:
            return _extract_gzip_db_cached(gz_path, cache_dir=self.cache_dir)
        if not raw_path.exists():
            raise FileNotFoundError(
                f"Neither scm_mvp.db nor scm_mvp.db.gz found under {self.data_dir}"
            )
        return raw_path

    def open_sqlite_readonly(self) -> sqlite3.Connection:
        """Open SQLite strictly in read-only URI mode (``?mode=ro``)."""
        resolved = self.resolve_sqlite_path()
        uri = f"file:{resolved.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def _parquet_path(self, kind: str, ym: str) -> Path:
        return self.data_dir / kind / f"{normalize_year_month(ym)}.parquet"

    def _load_parquet(
        self,
        kind: str,
        ym: str,
        default_columns: list[str],
        columns: list[str] | None = None,
        office_code: str | None = None,
        school_code: str | None = None,
    ) -> tuple[pd.DataFrame, bool]:
        """Return ``(dataframe, exists)`` for ``{kind}/{ym}.parquet`` with optional filters."""
        self._ensure_local_or_raise(f"load_{kind}_parquet")
        path = self._parquet_path(kind, ym)
        if not path.exists():
            return pd.DataFrame(columns=columns or default_columns), False

        filters: list[tuple[str, str, Any]] = []
        if office_code:
            filters.append(("atpt_code", "=", str(office_code).strip().upper()))
        if school_code:
            filters.append(("neis_code", "=", str(school_code).strip()))

        read_cols = columns
        if columns is not None:
            # Ensure filter columns stay available if caller requested a subset
            needed = set(columns)
            if office_code:
                needed.add("atpt_code")
            if school_code:
                needed.add("neis_code")
            read_cols = [c for c in default_columns if c in needed]

        table = pq.read_table(path, columns=read_cols, filters=filters or None)
        df = table.to_pandas()
        if columns is not None:
            keep = [c for c in columns if c in df.columns]
            df = df[keep]
        return df, True

    def load_meals_parquet(
        self,
        ym: str,
        office_code: str | None = None,
        school_code: str | None = None,
        columns: list[str] | None = None,
    ) -> pd.DataFrame:
        """Load monthly meals Parquet partition (empty DataFrame if month is absent)."""
        df, _ = self._load_parquet(
            "meals", ym, MEAL_COLUMNS, columns=columns, office_code=office_code, school_code=school_code
        )
        return df

    def load_schedules_parquet(
        self,
        ym: str,
        office_code: str | None = None,
        school_code: str | None = None,
        columns: list[str] | None = None,
    ) -> pd.DataFrame:
        """Load monthly schedules Parquet partition (empty DataFrame if month is absent)."""
        df, _ = self._load_parquet(
            "schedules", ym, SCHEDULE_COLUMNS, columns=columns, office_code=office_code, school_code=school_code
        )
        return df

    def has_meals_partition(self, ym: str) -> bool:
        self._ensure_local_or_raise("has_meals_partition")
        return self._parquet_path("meals", ym).exists()

    def has_schedules_partition(self, ym: str) -> bool:
        self._ensure_local_or_raise("has_schedules_partition")
        return self._parquet_path("schedules", ym).exists()

    def load_manifest(self) -> dict[str, Any]:
        """Load ``manifest.json`` if present, else return a clean empty structure."""
        self._ensure_local_or_raise("load_manifest")
        mp = self.data_dir / "manifest.json"
        if not mp.exists():
            return {"schema_version": 1, "months": [], "partitions": {}, "updated_at": None, "exists": False}
        data = json.loads(mp.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"schema_version": 1, "months": [], "partitions": {}, "updated_at": None, "exists": False}
        data.setdefault("schema_version", 1)
        data.setdefault("months", [])
        data.setdefault("partitions", {})
        data["exists"] = True
        return data

    def list_available_months(self) -> list[str]:
        """Return sorted union of ``YYYY-MM`` months available in manifest or Parquet dirs."""
        self._ensure_local_or_raise("list_available_months")
        months: set[str] = set()
        manifest = self.load_manifest()
        for m in manifest.get("months") or []:
            try:
                months.add(normalize_year_month(str(m)))
            except ValueError:
                pass
        for kind in ("meals", "schedules"):
            d = self.data_dir / kind
            if d.is_dir():
                for p in d.glob("*.parquet"):
                    try:
                        months.add(normalize_year_month(p.stem))
                    except ValueError:
                        pass
        return sorted(months)
