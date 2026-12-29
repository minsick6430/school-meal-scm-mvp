"""Self-contained unit tests for isolated mcp_server (Group A · v3.1.0)."""
from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

# Ensure repo root is importable regardless of cwd
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp_server.loader import DataStoreConfigError, DataStoreLoader
from mcp_server.server import REGISTERED_TOOL_NAMES, list_registered_tool_names
from mcp_server.tools import (
    MAX_ROWS_HARD_CAP,
    get_collection_and_quality_status,
    get_monthly_meal_summary,
    get_school_profile,
)


def _create_synthetic_data(data_dir: Path, *, gzip_only: bool = False) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "scm_mvp.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE dim_school_bridge (
                schoolinfo_code TEXT PRIMARY KEY,
                school_name TEXT,
                school_level_code TEXT,
                is_meal_target INTEGER,
                atpt_code TEXT,
                sd_schul_code TEXT,
                ju_org_nm TEXT,
                region_patched TEXT,
                region_patched_flag INTEGER,
                match_status TEXT,
                meal_mode TEXT,
                student_count INTEGER,
                meal_student_count INTEGER,
                meal_ratio_pct REAL,
                staff_count INTEGER,
                serving_place TEXT,
                unit_error_flag INTEGER,
                high_meal_ratio_flag INTEGER,
                has_zero_staff_direct_flag INTEGER,
                source_note TEXT
            );
            CREATE TABLE fact_school_annual (
                schoolinfo_code TEXT PRIMARY KEY,
                disclosure_year INTEGER,
                metric_basis_year INTEGER,
                edu_office_amt INTEGER,
                local_gov_amt INTEGER,
                parent_amt INTEGER,
                other_amt INTEGER,
                total_amt INTEGER,
                total_amt_clean INTEGER,
                excluded_flag INTEGER,
                per_student_krw REAL,
                unit_error_reason TEXT
            );
            CREATE TABLE etl_audit_log (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_at TEXT,
                pipeline_name TEXT,
                status TEXT,
                records_read INTEGER,
                records_written INTEGER,
                warnings_count INTEGER,
                details_json TEXT
            );
            """
        )

        # Normal school, G1 unit-error school, G2 code 25, G3 high ratio, G4 zero staff, G5 excluded, unmatched, region_patched
        bridge_rows = [
            ("S090000001", "테스트초등학교", "02", 1, "J10", "7530001", "경기도교육청", "경기도 양평군", 0, "MATCHED", "직영", 500, 480, 96.0, 10, "식당", 0, 0, 0, ""),
            ("S090003508", "대현초등학교", "02", 1, "J10", "7530002", "경기도교육청", "경기도 수원시", 0, "MATCHED", "직영", 600, 600, 100.0, 12, "교실", 1, 0, 0, ""),
            ("S090000003", "테스트방통중", "25", 0, "B10", "7010001", "서울특별시교육청", "서울특별시 종로구", 0, "MATCHED", "비급식", 100, 0, 0.0, 0, "", 0, 0, 0, ""),
            ("S090000004", "테스트한남초", "02", 1, "B10", "7061086", "서울특별시교육청", "서울특별시 용산구", 0, "MATCHED", "직영", 200, 243, 121.5, 5, "식당", 0, 1, 0, ""),
            ("S090000005", "테스트운반초", "02", 1, "J10", "7530005", "경기도교육청", "경기도 광주시", 1, "MATCHED", "직영", 150, 150, 100.0, 0, "교실", 0, 0, 1, "region_patched"),
            ("S090000006", "테스트제외초", "02", 1, "F10", None, "광주광역시교육청", "광주광역시 서구", 0, "UNMATCHED", "위탁", 300, 290, 96.7, 6, "식당", 0, 0, 0, ""),
        ]
        # Add extra schools to verify max_rows capping
        for i in range(60):
            bridge_rows.append(
                (f"S99{i:07d}", f"캡테스트초{i:02d}", "02", 1, "J10", f"800{i:04d}", "경기도교육청", "경기도 성남시", 0, "MATCHED", "직영", 400, 390, 97.5, 8, "식당", 0, 0, 0, "")
            )
        conn.executemany(
            "INSERT INTO dim_school_bridge VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            bridge_rows,
        )

        annual_rows = [
            ("S090000001", 2026, 2025, 300000, 150000, 50000, 0, 500000, 500000, 0, 1041666.7, None),
            ("S090003508", 2026, 2025, 228576720, 0, 0, 0, 228576720, None, 0, 380961200.0, "G1 > 100억 원"),
            ("S090000006", 2026, 2025, None, None, None, None, None, None, 1, None, None),
        ]
        conn.executemany(
            "INSERT INTO fact_school_annual VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            annual_rows,
        )
        conn.execute(
            "INSERT INTO etl_audit_log (run_at, pipeline_name, status, records_read, records_written, warnings_count, details_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("2026-12-28T02:17:00Z", "neis_monthly_collect", "success", 100, 100, 1, json.dumps({"note": "ok"})),
        )
        conn.commit()
    finally:
        conn.close()

    if gzip_only:
        gz_path = data_dir / "scm_mvp.db.gz"
        with open(db_path, "rb") as src, gzip.open(gz_path, "wb") as dst:
            shutil.copyfileobj(src, dst)
        db_path.unlink()

    # Create synthetic Parquet partitions for 2025-12
    meals_dir = data_dir / "meals"
    sched_dir = data_dir / "schedules"
    meals_dir.mkdir(exist_ok=True)
    sched_dir.mkdir(exist_ok=True)

    meals_df = pd.DataFrame(
        [
            {"neis_code": "7530001", "atpt_code": "J10", "meal_date": "20251201", "meal_code": "1", "mlsv_fgr": 100, "menu_raw": "죽", "menu_clean": "죽", "potato_signal": "none", "orplc_raw": "국내산", "orplc_clean": "국내산", "orplc_quality_flag": "detailed", "cal_kcal": 400.0, "load_dtm": "20251208"},
            {"neis_code": "7530001", "atpt_code": "J10", "meal_date": "20251201", "meal_code": "2", "mlsv_fgr": 480, "menu_raw": "밥", "menu_clean": "밥", "potato_signal": "none", "orplc_raw": "쌀:국내산 / 돼지고기:미국", "orplc_clean": "쌀:국내산 / 돼지고기:미국", "orplc_quality_flag": "detailed", "cal_kcal": 650.0, "load_dtm": "20251208"},
            {"neis_code": "7530001", "atpt_code": "J10", "meal_date": "20251201", "meal_code": "3", "mlsv_fgr": 120, "menu_raw": "국", "menu_clean": "국", "potato_signal": "none", "orplc_raw": "외국산", "orplc_clean": "외국산", "orplc_quality_flag": "all_domestic_template", "cal_kcal": 580.0, "load_dtm": "20251208"},
            {"neis_code": "7061086", "atpt_code": "B10", "meal_date": "20251201", "meal_code": "2", "mlsv_fgr": 237, "menu_raw": "카레", "menu_clean": "카레", "potato_signal": "hidden", "orplc_raw": "", "orplc_clean": "", "orplc_quality_flag": "missing", "cal_kcal": 600.0, "load_dtm": "20251208"},
        ]
    )
    pq.write_table(pa.Table.from_pandas(meals_df, preserve_index=False), meals_dir / "2025-12.parquet", compression="zstd")

    sched_df = pd.DataFrame(
        [
            {"neis_code": "7530001", "atpt_code": "J10", "aa_ymd": "20251201", "api_result_code": "INFO-000", "is_normal_school_day": 1, "raw_row_count": 1, "event_names_json": json.dumps(["학부모상담주간"], ensure_ascii=False), "sbtr_types_json": "[]", "grade_flags_json": "{}", "meal_rule_summary": "정상", "breakfast_served": 1, "lunch_served": 1, "dinner_served": 1, "load_dtm": "20251208"},
            {"neis_code": "7061086", "atpt_code": "B10", "aa_ymd": "20251201", "api_result_code": "INFO-200", "is_normal_school_day": 1, "raw_row_count": 0, "event_names_json": "[]", "sbtr_types_json": "[]", "grade_flags_json": "{}", "meal_rule_summary": "정상", "breakfast_served": 0, "lunch_served": 1, "dinner_served": 0, "load_dtm": "20251208"},
            {"neis_code": "7061086", "atpt_code": "B10", "aa_ymd": "20251202", "api_result_code": "INFO-000", "is_normal_school_day": 0, "raw_row_count": 2, "event_names_json": json.dumps(["휴업일", "해당없음"], ensure_ascii=False), "sbtr_types_json": "[]", "grade_flags_json": "{}", "meal_rule_summary": "휴업", "breakfast_served": 0, "lunch_served": 0, "dinner_served": 0, "load_dtm": "20251208"},
        ]
    )
    pq.write_table(pa.Table.from_pandas(sched_df, preserve_index=False), sched_dir / "2025-12.parquet", compression="zstd")

    manifest = {
        "schema_version": 1,
        "months": ["2025-12", "2026-12"],
        "updated_at": "2026-12-28T02:30:00Z",
        "partitions": {
            "2025-12": {
                "meal_rows": 4,
                "meal_schools": 2,
                "sched_rows": 3,
                "sched_schools": 2,
                "updated_at": "2026-12-28T02:30:00Z",
                "offices": {
                    "J10": {"status": "complete", "meal_rows": 3, "meal_schools": 1, "sched_rows": 1, "sched_schools": 1, "last_error_code": None, "last_attempt_at": "2026-12-28T02:20:00Z"},
                    "B10": {"status": "empty_verified", "meal_rows": 1, "meal_schools": 1, "sched_rows": 2, "sched_schools": 1, "last_error_code": None, "last_attempt_at": "2026-12-28T02:22:00Z"},
                },
            },
            "2026-12": {
                "meal_rows": 0,
                "meal_schools": 0,
                "sched_rows": 0,
                "sched_schools": 0,
                "updated_at": "2026-12-28T02:30:00Z",
                "offices": {
                    "J10": {"status": "quota_paused", "meal_rows": 0, "meal_schools": 0, "sched_rows": 0, "sched_schools": 0, "last_error_code": "ERROR-337", "last_attempt_at": "2026-12-28T02:25:00Z"},
                    "C10": {"status": "partial", "meal_rows": 0, "meal_schools": 0, "sched_rows": 0, "sched_schools": 0, "last_error_code": None, "last_attempt_at": "2026-12-28T02:26:00Z"},
                    "D10": {"status": "failed", "meal_rows": 0, "meal_schools": 0, "sched_rows": 0, "sched_schools": 0, "last_error_code": "HTTP-500", "last_attempt_at": "2026-12-28T02:27:00Z"},
                },
            },
        },
    }
    (data_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return data_dir


def test_loader_local_readonly_and_gzip_cache(tmp_path: Path) -> None:
    data_dir = _create_synthetic_data(tmp_path / "data", gzip_only=True)
    cache_dir = tmp_path / "cache"
    loader = DataStoreLoader(backend="local", data_dir=data_dir, cache_dir=cache_dir)

    p1 = loader.resolve_sqlite_path()
    assert p1.exists()
    assert cache_dir in p1.parents
    mtime_1 = p1.stat().st_mtime_ns

    # Second call reuses cached extraction without rewriting
    p2 = loader.resolve_sqlite_path()
    assert p2 == p1
    assert p2.stat().st_mtime_ns == mtime_1

    # Strict read-only enforcement
    conn = loader.open_sqlite_readonly()
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("CREATE TABLE should_fail (x INT)")
    finally:
        conn.close()

    assert loader.list_available_months() == ["2025-12", "2026-12"]
    assert not (data_dir / "scm_mvp.db").exists()  # Never writes into repo data/


def test_loader_backend_validation_and_remote_hooks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(DataStoreConfigError):
        DataStoreLoader(backend="s3_unknown", data_dir=tmp_path)

    for k in ("SCM_R2_ENDPOINT_URL", "SCM_R2_BUCKET", "SCM_R2_ACCESS_KEY_ID", "SCM_R2_SECRET_ACCESS_KEY", "SCM_RELEASE_BASE_URL"):
        monkeypatch.delenv(k, raising=False)

    with pytest.raises(DataStoreConfigError):
        DataStoreLoader(backend="r2", data_dir=tmp_path)

    with pytest.raises(DataStoreConfigError):
        DataStoreLoader(backend="release_url", data_dir=tmp_path)

    monkeypatch.setenv("SCM_RELEASE_BASE_URL", "https://example.invalid/releases")
    remote_loader = DataStoreLoader(backend="release_url", data_dir=tmp_path)
    with pytest.raises(NotImplementedError):
        remote_loader.load_manifest()


def test_get_school_profile_guardrails_and_max_rows(tmp_path: Path) -> None:
    data_dir = _create_synthetic_data(tmp_path / "data")
    loader = DataStoreLoader(backend="local", data_dir=data_dir)

    res_g1 = get_school_profile("대현초", office_code="J10", loader=loader)
    assert res_g1["basis_year"] == "2025"
    assert res_g1["source_backend"] == "local"
    assert res_g1["total_matched"] == 1
    row = res_g1["rows"][0]
    assert row["flags"]["unit_error_flag"] is True
    assert row["settlement_2025_thousand_krw"]["isolated_by_g1_or_g5"] is True
    assert row["settlement_2025_thousand_krw"]["total_amt_clean"] is None
    assert any("G1" in c for c in res_g1["data_caveats"])

    res_cap = get_school_profile("캡테스트초", max_rows=999, loader=loader)
    assert res_cap["max_rows_applied"] == MAX_ROWS_HARD_CAP
    assert res_cap["total_matched"] == 60
    assert res_cap["returned_rows"] == MAX_ROWS_HARD_CAP
    assert res_cap["truncated"] is True


def test_get_monthly_meal_summary_valid_and_missing(tmp_path: Path) -> None:
    data_dir = _create_synthetic_data(tmp_path / "data")
    loader = DataStoreLoader(backend="local", data_dir=data_dir)

    missing = get_monthly_meal_summary("2024-01", loader=loader)
    assert missing["available"] is False
    assert "아직 없습니다" in missing["message"]
    assert missing["basis_year"] == "2024"
    assert "2025-12" in missing["available_months"]

    valid = get_monthly_meal_summary("2025-12", max_rows=2, loader=loader)
    assert valid["available"] is True
    assert valid["total_meal_rows"] == 4
    assert valid["unique_meal_schools"] == 2
    assert valid["meal_code_breakdown"]["조식"]["rows"] == 1
    assert valid["meal_code_breakdown"]["중식"]["rows"] == 2
    assert valid["meal_code_breakdown"]["석식"]["rows"] == 1
    assert valid["origin_quality"]["counts"] == {"국내산": 1, "수입산": 1, "혼합": 1, "미표기": 1}
    assert valid["origin_quality"]["ratios"]["국내산"] == 0.25
    assert valid["schedule_summary"]["distinct_school_days"] == 3
    assert valid["schedule_summary"]["distinct_event_count"] == 2
    assert valid["truncated"] is True
    assert len(valid["sample_rows"]) == 2
    assert any("2025-12" in c for c in valid["data_caveats"])


def test_get_collection_and_quality_status(tmp_path: Path) -> None:
    data_dir = _create_synthetic_data(tmp_path / "data")
    loader = DataStoreLoader(backend="local", data_dir=data_dir)

    res = get_collection_and_quality_status(loader=loader)
    assert res["source_backend"] == "local"
    assert res["manifest"]["exists"] is True
    assert res["manifest"]["partitions"]["2025-12"]["status_counts"]["complete"] == 1
    assert res["manifest"]["partitions"]["2025-12"]["status_counts"]["empty_verified"] == 1
    assert res["manifest"]["partitions"]["2026-12"]["status_counts"]["quota_paused"] == 1
    assert res["manifest"]["partitions"]["2026-12"]["status_counts"]["partial"] == 1
    assert res["manifest"]["partitions"]["2026-12"]["status_counts"]["failed"] == 1
    assert res["manifest"]["partitions"]["2026-12"]["offices"]["J10"]["last_error_code"] == "ERROR-337"

    gr = res["guardrails"]
    assert gr["g1_unit_error"] == 1
    assert gr["g2_non_meal_code25"] == 1
    assert gr["g3_high_meal_ratio"] == 1
    assert gr["g4_zero_staff_direct"] == 1
    assert gr["g5_excluded_null"] == 1
    assert gr["region_patched"] == 1
    assert gr["unmatched"] == 1
    assert len(res["etl_audit_log_recent"]) == 1


def test_server_registers_strictly_three_readonly_tools() -> None:
    registered = list_registered_tool_names()
    assert sorted(REGISTERED_TOOL_NAMES) == registered
    assert len(registered) == 3
    forbidden = ("write", "delete", "remove", "drop", "exec", "run_sql", "update", "insert")
    for name in registered:
        assert not any(tok in name.lower() for tok in forbidden), f"Unexpected mutable tool: {name}"
