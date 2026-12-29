"""Self-contained unit tests for isolated mcp_server (Group A + B · v3.2.0)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
import shutil
import sqlite3
import sys

import httpx
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

# Ensure repo root is importable regardless of cwd
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp_server.clients.data_go_kr import (
    CANONICAL_API_KEY_ENV,
    DataGoKrAPIError,
    DataGoKrClient,
    DataGoKrQuotaError,
    mask_secret,
    normalize_service_key,
)
from mcp_server.loader import DataStoreConfigError, DataStoreLoader
from mcp_server.server import REGISTERED_TOOL_NAMES, list_registered_tool_names
from mcp_server.tools import (
    MAX_ROWS_HARD_CAP,
    check_business_status,
    get_collection_and_quality_status,
    get_monthly_meal_summary,
    get_school_profile,
    search_meal_bids,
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


# ---------------------------------------------------------------------------
# Group A tests (6 preserved)
# ---------------------------------------------------------------------------


def test_loader_local_readonly_and_gzip_cache(tmp_path: Path) -> None:
    data_dir = _create_synthetic_data(tmp_path / "data", gzip_only=True)
    cache_dir = tmp_path / "cache"
    loader = DataStoreLoader(backend="local", data_dir=data_dir, cache_dir=cache_dir)

    p1 = loader.resolve_sqlite_path()
    assert p1.exists()
    assert cache_dir in p1.parents
    mtime_1 = p1.stat().st_mtime_ns

    p2 = loader.resolve_sqlite_path()
    assert p2 == p1
    assert p2.stat().st_mtime_ns == mtime_1

    conn = loader.open_sqlite_readonly()
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("CREATE TABLE should_fail (x INT)")
    finally:
        conn.close()

    assert loader.list_available_months() == ["2025-12", "2026-12"]
    assert not (data_dir / "scm_mvp.db").exists()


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


def test_server_registers_strictly_seven_readonly_tools() -> None:
    registered = list_registered_tool_names()
    assert sorted(REGISTERED_TOOL_NAMES) == registered
    assert len(registered) == 7
    assert {"get_daily_scm_risk", "get_ingredient_price_alerts"}.issubset(set(registered))
    forbidden = ("write", "delete", "remove", "drop", "exec", "run_sql", "update", "insert")
    for name in registered:
        assert not any(tok in name.lower() for tok in forbidden), f"Unexpected mutable tool: {name}"


# ---------------------------------------------------------------------------
# Group B tests & distinct_event_names bugfix tests
# ---------------------------------------------------------------------------


def test_distinct_event_names_across_aliases_and_types(tmp_path: Path) -> None:
    data_dir = _create_synthetic_data(tmp_path / "data")
    # Write a 2026-12 schedule Parquet using alternative live column names & types
    sched_df = pd.DataFrame(
        [
            {"neis_code": "7530001", "atpt_code": "J10", "aa_ymd": "20261201", "is_normal_school_day": 1, "EVENT_NM": "기말고사, 학부모상담", "event_names": ["겨울방학식", "해당없음"]},
            {"neis_code": "7530001", "atpt_code": "J10", "aa_ymd": "20261202", "is_normal_school_day": 0, "EVENT_NM": "해당없음", "event_names": ["토요휴업일"]},
            {"neis_code": "7530002", "atpt_code": "J10", "aa_ymd": "20261203", "is_normal_school_day": 1, "EVENT_NM": "기말고사", "event_names": []},
        ]
    )
    pq.write_table(
        pa.Table.from_pandas(sched_df, preserve_index=False),
        data_dir / "schedules" / "2026-12.parquet",
        compression="zstd",
    )
    loader = DataStoreLoader(backend="local", data_dir=data_dir)
    res = get_monthly_meal_summary("2026-12", loader=loader)
    assert res["available"] is True
    assert res["schedule_summary"]["distinct_event_count"] == 4
    assert res["schedule_summary"]["distinct_event_names"] == ["겨울방학식", "기말고사", "토요휴업일", "학부모상담"]

    # Also verify aa_evnt_nm single-string column
    sched_alias = pd.DataFrame(
        [{"neis_code": "7530001", "atpt_code": "J10", "aa_ymd": "20261101", "is_normal_school_day": 1, "aa_evnt_nm": "현장체험학습; 안전교육"}]
    )
    pq.write_table(
        pa.Table.from_pandas(sched_alias, preserve_index=False),
        data_dir / "schedules" / "2026-11.parquet",
        compression="zstd",
    )
    res_alias = get_monthly_meal_summary("2026-11", loader=loader)
    assert res_alias["schedule_summary"]["distinct_event_count"] == 2
    assert res_alias["schedule_summary"]["distinct_event_names"] == ["안전교육", "현장체험학습"]


def test_service_key_single_unquote_no_double_encoding() -> None:
    decoded_key = "abc+def/123=="
    encoded_key = "abc%2Bdef%2F123%3D%3D"
    assert normalize_service_key(decoded_key) == decoded_key
    assert normalize_service_key(encoded_key) == decoded_key

    captured_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        return httpx.Response(200, json={"data": []})

    client = DataGoKrClient(api_key=encoded_key, transport=httpx.MockTransport(handler))
    client.check_business_status(["1234567890"])
    assert len(captured_urls) == 1
    assert "%252B" not in captured_urls[0]
    assert "%2B" in captured_urls[0] or "abc+def" in captured_urls[0]


def test_missing_api_key_graceful_and_group_a_still_works(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(CANONICAL_API_KEY_ENV, raising=False)
    empty_client = DataGoKrClient(api_key="")

    biz = check_business_status(["123-45-67890"], client=empty_client)
    assert biz["status"] == "missing_api_key"
    assert biz["source_backend"] == "data_go_kr"
    assert "DATA_GO_KR_API_KEY" in biz["message"]

    bids = search_meal_bids(keyword="학교급식", client=empty_client)
    assert bids["status"] == "missing_api_key"
    assert bids["source_backend"] == "data_go_kr"
    assert "DATA_GO_KR_API_KEY" in bids["message"]

    # Group A continues working 100% offline
    data_dir = _create_synthetic_data(tmp_path / "data")
    loader = DataStoreLoader(backend="local", data_dir=data_dir)
    profile = get_school_profile("테스트초등학교", loader=loader)
    assert profile["total_matched"] == 1
    assert profile["source_backend"] == "local"


def test_check_business_status_normalization_and_summary() -> None:
    captured_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "data": [
                    {"b_no": "1234567890", "b_stt": "계속사업자", "b_stt_cd": "01", "tax_type": "부가가치세 일반과세자", "tax_type_cd": "01"},
                    {"b_no": "2223344444", "b_stt": "휴업자", "b_stt_cd": "02", "tax_type": "간이과세자", "tax_type_cd": "02"},
                    {"b_no": "3334455555", "b_stt": "폐업자", "b_stt_cd": "03", "end_dt": "20250131"},
                    {"b_no": "4445566666", "b_stt": "", "b_stt_cd": "", "tax_type": "국세청에 등록되지 않은 사업자등록번호입니다."},
                ]
            },
        )

    client = DataGoKrClient(api_key="test-key", transport=httpx.MockTransport(handler))
    res = check_business_status(
        ["123-45-67890", " 222 33 44444 ", "1234567890", "333-44-55555", "4445566666", "invalid-no"],
        client=client,
    )
    assert captured_bodies == [{"b_no": ["1234567890", "2223344444", "3334455555", "4445566666"]}]
    assert res["status"] == "ok"
    assert res["valid_count"] == 4
    assert len(res["invalid_numbers"]) == 1
    assert res["summary_counts"] == {"계속사업자": 1, "휴업자": 1, "폐업자": 1, "미등록/기타": 1}
    assert res["source_backend"] == "data_go_kr"
    assert res["truncated"] is False


def test_search_meal_bids_clamping_and_normalization() -> None:
    captured_params: dict[str, str] = {}
    fixed_now = datetime(2026, 12, 29, 10, 0, tzinfo=timezone(timedelta(hours=9)))

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_params
        captured_params = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "response": {
                    "header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."},
                    "body": {
                        "totalCount": 3,
                        "items": [
                            {
                                "bidNtceNo": "R26BK00001",
                                "bidNtceOrd": "000",
                                "bidNtceNm": "2027학년도 경기도 양평 학교급식 식재료 구매",
                                "ntceInsttNm": "양평초등학교",
                                "dminsttNm": "경기도양평교육지원청",
                                "bidNtceDt": "2026-12-28 09:00:00",
                                "bidClseDt": "2026-12-30 15:00:00",
                                "asignBdgtAmt": "120000000",
                                "presmptPrce": "109090909",
                                "cntrctCnclsMthdNm": "제한경쟁",
                                "bidNtceDtlUrl": "https://www.g2b.go.kr/example/1",
                            },
                            {
                                "bidNtceNo": "R26BK00002",
                                "bidNtceOrd": "000",
                                "bidNtceNm": "서울 초등학교 학교급식 우유 구매",
                                "ntceInsttNm": "서울초등학교",
                                "dminsttNm": "서울특별시교육청",
                                "bidNtceDt": "2026-12-25 09:00:00",
                                "bidClseDt": "2027-01-05 15:00:00",
                                "asignBdgtAmt": "50000000",
                                "presmptPrce": "45454545",
                            },
                        ],
                    },
                }
            },
        )

    client = DataGoKrClient(api_key="test-key", transport=httpx.MockTransport(handler))
    res = search_meal_bids(keyword="학교급식", days=30, region="경기도", max_rows=999, client=client, now=fixed_now)
    assert res["status"] == "ok"
    assert res["days_applied"] == 7
    assert res["max_rows_applied"] == MAX_ROWS_HARD_CAP
    assert captured_params["inqryBgnDt"] == "202612230000"
    assert captured_params["inqryEndDt"] == "202612292359"
    assert res["total_matched"] == 1
    assert res["closing_soon_count"] == 1
    assert res["budget_summary"] == {"priced_count": 1, "min_krw": 120000000, "max_krw": 120000000, "total_krw": 120000000}
    assert res["rows"][0]["bid_notice_no"] == "R26BK00001"
    assert res["rows"][0]["closing_soon"] is True
    assert any("최대 7일" in c for c in res["data_caveats"])


def test_backoff_retries_and_secret_masking() -> None:
    secret = "MY%2BSUPER%2BSECRET%3D%3D"
    sleeps: list[float] = []
    attempts = {"count": 0}

    def flaky_handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, text=f"rate limit key={secret}")
        if attempts["count"] == 2:
            return httpx.Response(503, text="service unavailable")
        if attempts["count"] == 3:
            return httpx.Response(500, text="internal error")
        return httpx.Response(200, json={"data": [{"b_no": "1234567890", "b_stt_cd": "01", "b_stt": "계속사업자"}]})

    client = DataGoKrClient(
        api_key=secret,
        transport=httpx.MockTransport(flaky_handler),
        sleep_fn=sleeps.append,
    )
    rows = client.check_business_status(["1234567890"])
    assert len(rows) == 1
    assert attempts["count"] == 4
    assert sleeps == [2.0, 4.0, 8.0]

    # Verify error masking and data.go.kr error codes
    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"response": {"header": {"resultCode": "22", "resultMsg": f"LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR {secret}"}}},
        )

    err_client = DataGoKrClient(api_key=secret, transport=httpx.MockTransport(err_handler), sleep_fn=lambda _: None)
    with pytest.raises(DataGoKrQuotaError) as exc_info:
        err_client.search_meal_bids(keyword="학교급식", days=7, max_rows=5)
    assert secret not in str(exc_info.value)
    assert "resultCode=22" in str(exc_info.value)

    def unregistered_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=f"<err>SERVICE_KEY_IS_NOT_REGISTERED_ERROR key={secret}</err>")

    unreg_client = DataGoKrClient(api_key=secret, transport=httpx.MockTransport(unregistered_handler), sleep_fn=lambda _: None)
    with pytest.raises(DataGoKrAPIError) as unreg_exc:
        unreg_client.search_meal_bids(keyword="학교급식")
    assert secret not in str(unreg_exc.value)
    assert "SERVICE_KEY_IS_NOT_REGISTERED_ERROR" in str(unreg_exc.value)

    assert "***" in mask_secret(f"leak={secret}", secret)
    assert secret not in mask_secret(f"leak={secret}", secret)


def test_search_meal_bids_seven_day_inclusive_range() -> None:
    captured_params: dict[str, str] = {}
    fixed_now = datetime(2026, 12, 29, 14, 0, tzinfo=timezone(timedelta(hours=9)))

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_params
        captured_params = dict(request.url.params)
        return httpx.Response(
            200,
            json={"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."}, "body": {"totalCount": 0, "items": []}}},
        )

    client = DataGoKrClient(api_key="test-key", transport=httpx.MockTransport(handler))
    res = search_meal_bids(days=7, now=fixed_now, client=client)
    assert res["status"] == "ok"
    assert res["days_applied"] == 7
    assert captured_params["inqryBgnDt"] == "202612230000"
    assert captured_params["inqryEndDt"] == "202612292359"


def test_search_meal_bids_nkoneps_response_error_http_200() -> None:
    secret = "NKONEPS%2BSECRET%3D%3D"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "nkoneps.com.response.ResponseError": {
                    "header": {
                        "resultCode": "07",
                        "resultMsg": f"입력범위값 초과 에러 ({secret})",
                    }
                }
            },
        )

    client = DataGoKrClient(api_key=secret, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None)
    res = search_meal_bids(days=7, client=client)
    assert res["status"] == "error"
    assert res["error_code"] == "07"
    assert "입력범위값 초과 에러" in res["error_message"]
    assert secret not in res["error_message"]
    assert res["source_backend"] == "data_go_kr"
    assert "basis_year" in res
    assert "data_caveats" in res
    assert res["truncated"] is False


def _run_asgi_request(
    app,
    *,
    method: str = "GET",
    path: str = "/health",
    headers: list[tuple[bytes, bytes]] | None = None,
    query_string: bytes = b"",
) -> tuple[int, dict]:
    import asyncio

    messages: list[dict] = []

    async def _receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def _send(msg: dict):
        messages.append(msg)

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query_string,
        "headers": headers or [],
    }
    asyncio.run(app(scope, _receive, _send))
    start = next(m for m in messages if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return int(start["status"]), json.loads(body.decode("utf-8"))


def test_http_health_unauthenticated_and_auth_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    from mcp_server.server import (
        SERVER_VERSION,
        build_http_app,
        ensure_http_auth_config,
        resolve_transport,
    )

    monkeypatch.delenv("MCP_TRANSPORT", raising=False)
    assert resolve_transport() == "stdio"
    assert resolve_transport("streamable-http") == "streamable-http"

    with pytest.raises(ValueError):
        resolve_transport("invalid-mode")

    # Fail-closed when MCP_AUTH_TOKEN is missing
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("MCP_ALLOW_UNAUTHENTICATED", raising=False)
    with pytest.raises(RuntimeError):
        ensure_http_auth_config(None, allow_unauthenticated=False)
    with pytest.raises(RuntimeError):
        build_http_app(mcp_app=lambda *a, **kw: None)

    async def dummy_mcp(scope, receive, send):
        body = json.dumps({"ok": True}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode("ascii"))],
            }
        )
        await send({"type": "http.response.body", "body": body})

    # Explicit local unauthenticated override works for local testing
    open_app = build_http_app(mcp_app=dummy_mcp, auth_token=None, allow_unauthenticated=True)
    status, payload = _run_asgi_request(open_app, method="GET", path="/health")
    assert status == 200
    assert payload == {"status": "ok", "version": SERVER_VERSION, "transport": "streamable-http"}


def test_http_mcp_auth_bearer_query_and_secret_masking(monkeypatch: pytest.MonkeyPatch) -> None:
    from mcp_server.server import SERVER_VERSION, build_http_app, is_token_valid

    auth_secret = "super-secret-mcp-token-xyz"
    api_secret = "super-secret-datagokr-key"
    monkeypatch.setenv("DATA_GO_KR_API_KEY", api_secret)

    assert is_token_valid(auth_secret, auth_secret) is True
    assert is_token_valid("wrong-token", auth_secret) is False
    assert is_token_valid(None, auth_secret) is False

    async def dummy_mcp(scope, receive, send):
        if scope.get("path") == "/mcp/boom":
            raise RuntimeError(f"boom {auth_secret} {api_secret}")
        body = json.dumps({"mcp": "ok"}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode("ascii"))],
            }
        )
        await send({"type": "http.response.body", "body": body})

    app = build_http_app(mcp_app=dummy_mcp, auth_token=auth_secret)

    # /health stays unauthenticated
    status, payload = _run_asgi_request(app, method="GET", path="/health")
    assert status == 200
    assert payload["version"] == SERVER_VERSION

    # Missing token -> 401
    status, payload = _run_asgi_request(app, method="POST", path="/mcp")
    assert status == 401
    assert payload["status"] == "unauthorized"
    assert auth_secret not in json.dumps(payload)

    # Wrong token -> 401
    status, payload = _run_asgi_request(
        app,
        method="POST",
        path="/mcp",
        headers=[(b"authorization", b"Bearer wrong-token")],
    )
    assert status == 401
    assert auth_secret not in json.dumps(payload)

    # Valid Bearer header -> 200
    status, payload = _run_asgi_request(
        app,
        method="POST",
        path="/mcp",
        headers=[(b"authorization", f"Bearer {auth_secret}".encode("ascii"))],
    )
    assert status == 200
    assert payload == {"mcp": "ok"}

    # Valid ?token= query param -> 200
    status, payload = _run_asgi_request(
        app,
        method="POST",
        path="/mcp",
        query_string=f"token={auth_secret}".encode("ascii"),
    )
    assert status == 200
    assert payload == {"mcp": "ok"}

    # Secret masking on unexpected 500 errors
    status, payload = _run_asgi_request(
        app,
        method="GET",
        path="/mcp/boom",
        headers=[(b"authorization", f"Bearer {auth_secret}".encode("ascii"))],
    )
    assert status == 500
    assert auth_secret not in payload["message"]
    assert api_secret not in payload["message"]
