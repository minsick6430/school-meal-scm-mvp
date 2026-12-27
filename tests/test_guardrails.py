"""Pytest suite for school-meal-scm-mvp schema, baseline seeding, G1-G6 guardrails, and app.py syntax."""
from __future__ import annotations

import py_compile
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import get_connection, init_schema
from etl.fetch_neis import aggregate_schedule_rows
from etl.guardrails import (
    check_high_meal_ratio,
    check_unit_error,
    check_zero_staff_direct,
    classify_potato_signal,
    clean_menu_text,
    clean_postal_code,
    detect_orplc_quality_flag,
    enforce_meal_code,
    is_meal_target_for_level,
    normalize_origin_text,
    normalize_vendor_name,
    parse_nullable_int,
)
from etl.seed_baseline import seed_database


def test_schema_and_seed_baseline(tmp_path: Path) -> None:
    db_file = tmp_path / "test_scm.db"
    result = seed_database(db_file)
    assert result["featured_schools"] == 6

    conn = get_connection(db_file)
    try:
        # 6 featured schools + 3 guardrail demo schools
        total_schools = conn.execute("SELECT COUNT(*) FROM dim_school_bridge").fetchone()[0]
        assert total_schools == 9

        # G2: 방송통신중 is preserved with is_meal_target = 0
        bc = conn.execute(
            "SELECT is_meal_target FROM dim_school_bridge WHERE school_level_code = '25'"
        ).fetchone()
        assert bc is not None and bc[0] == 0

        # G1: 대현초 / 대월중 flagged and total_amt_clean is NULL
        flagged = conn.execute(
            "SELECT school_name, total_amt_clean FROM fact_school_annual a "
            "JOIN dim_school_bridge b ON a.schoolinfo_code = b.schoolinfo_code "
            "WHERE b.unit_error_flag = 1 ORDER BY school_name"
        ).fetchall()
        assert len(flagged) == 2
        assert all(row[1] is None for row in flagged)

        # G3: 서울한남초 preserved with high_meal_ratio_flag = 1
        hannam = conn.execute(
            "SELECT meal_ratio_pct, high_meal_ratio_flag FROM dim_school_bridge WHERE sd_schul_code = '7061086'"
        ).fetchone()
        assert hannam is not None and hannam[0] == 121.5 and hannam[1] == 1

        # Verify vendor normalization table populated
        vendor_cnt = conn.execute("SELECT COUNT(*) FROM ref_vendor_norm WHERE canonical_name = '엘에스씨푸드'").fetchone()[0]
        assert vendor_cnt == 3
    finally:
        conn.close()


def test_g1_unit_error_flagging() -> None:
    from etl.guardrails import is_per_student_cost_outlier

    # 대현초 228,576,720천원 / 520명 -> strict G1 unit error (> 10,000,000 천원)
    err_dh, per_dh, _ = check_unit_error(228_576_720, 520)
    assert err_dh is True and per_dh is not None and per_dh > 3_000_000

    # 대월중 231,585,000천원 / 210명 -> strict G1 unit error (> 10,000,000 천원)
    err_dw, per_dw, _ = check_unit_error(231_585_000, 210)
    assert err_dw is True and per_dw is not None and per_dw > 3_000_000

    # Tiny rural school: 180,000천원 / 40명 = 4,500,000 KRW/student -> NOT a G1 unit error, soft review only!
    err_rural, per_rural, _ = check_unit_error(180_000, 40)
    assert err_rural is False
    assert is_per_student_cost_outlier(per_rural) is True

    # Normal case: 지도중 701,049천원 / 510명 -> ~1,374,606 KRW
    err_ok, per_ok, reason_ok = check_unit_error(701_049, 510)
    assert err_ok is False and reason_ok is None and 500_000 <= per_ok <= 3_000_000
    assert is_per_student_cost_outlier(per_ok) is False


def test_g2_g3_g4_g5_guardrails() -> None:
    # G2
    assert is_meal_target_for_level("25") is False
    assert is_meal_target_for_level("03") is True
    # G3
    assert check_high_meal_ratio(121.5) is True
    assert check_high_meal_ratio(99.5) is False
    # G4
    assert check_zero_staff_direct(0, "직영") is True
    assert check_zero_staff_direct(3, "직영") is False
    assert check_zero_staff_direct(0, "위탁") is False
    # G5
    assert parse_nullable_int("", None) is None
    assert parse_nullable_int("1000", "Y") is None
    assert parse_nullable_int("1,234", "N") == 1234


def test_g6_text_and_schedule_cleaners() -> None:
    assert enforce_meal_code("1") == "1"
    assert enforce_meal_code("2") == "2"
    assert enforce_meal_code("3") == "3"
    assert clean_postal_code(" 10435  ") == "10435"

    cleaned = clean_menu_text("현미밥<br/>감자수제비국 (5.6.)<br/>j*우유 (2)")
    assert "<br" not in cleaned
    assert "(5.6.)" not in cleaned
    assert "j*" not in cleaned
    assert "우유 (2)" not in cleaned
    assert "우유" in cleaned

    assert normalize_origin_text("쌀: 국산<br/>돼지고기: 국내산") == "쌀: 국내산 / 돼지고기: 국내산"
    assert classify_potato_signal("감자조림 (5.6.)") == "explicit"
    assert classify_potato_signal("카레라이스 (2.5.6.)") == "hidden"
    assert classify_potato_signal("모둠튀김 (1.5.6.)") == "ambiguous"
    assert classify_potato_signal("쌀밥, 미역국") == "none"

    assert detect_orplc_quality_flag("쌀: 국산<br/>배추: 국산") == "all_domestic_template"
    assert detect_orplc_quality_flag("쌀: 국내산<br/>닭고기: 브라질산") == "detailed"
    assert normalize_vendor_name("(주)엘에스씨푸드") == "엘에스씨푸드"

    info200 = aggregate_schedule_rows("J10", "7621034", "20261120", "INFO-200", [])
    assert info200["is_normal_school_day"] == 1
    assert info200["api_result_code"] == "INFO-200"


def test_app_py_compiles_cleanly() -> None:
    app_path = PROJECT_ROOT / "app.py"
    py_compile.compile(str(app_path), doraise=True)


def test_raw_korean_csv_autodiscovery_and_guardrails(tmp_path: Path) -> None:
    """Verify v1.0.4 load_schoolinfo auto-discovers raw Korean CSVs, runs LEFT JOIN and G1-G5, and logs audit."""
    from etl.load_schoolinfo import load_schoolinfo_csvs

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    db_file = tmp_path / "test_raw_load.db"

    # 1. 학생수 (LEFT JOIN base)
    (raw_dir / "2026년도_학년별·학급별 학생수(중)_전체.csv").write_text(
        "정보공시 학교코드,학교명,학교급코드,시도교육청,지역,학생수(계),제외여부\n"
        "S001,테스트중학교,03,경기도교육청,경기 고양시,500,N\n"
        "S002,대월중학교,03,경기도교육청,경기 이천시,210,N\n"
        "S003,부설방송통신중,25,서울특별시교육청,,120,N\n"
        "S004,제외학교,03,경기도교육청,경기 수원시,300,Y\n",
        encoding="utf-8-sig",
    )
    # 2. 급식비 집행 실적 (실제 2026 학교알리미 컬럼명: 교육청금액, 자치단체금액, 보호자금액, 기타금액, 금액계)
    (raw_dir / "2026년도_급식비 집행 실적(급식비 부담)_전체.csv").write_text(
        "시도교육청,정보공시 학교코드,교육청금액,자치단체금액,보호자금액,기타금액,금액계,제외여부\n"
        "경기도교육청,S001,200000,400000,100000,1049,701049,N\n"
        "경기도교육청,S002,100000,200000,0,0,231585000,N\n"
        "경기도교육청,S004,50000,50000,0,0,100000,Y\n",
        encoding="utf-8-sig",
    )
    # 3. 직원 현황 (실제 2026 학교알리미 컬럼명: 일반직(계), 교육공무직(계) — 조리사/조리원 없음)
    (raw_dir / "2026년도_직원 현황(중)_전체.csv").write_text(
        "시도교육청,정보공시 학교코드,일반직(계),교육공무직(계),제외여부\n"
        "경기도교육청,S001,3,10,N\n"
        "경기도교육청,S002,2,4,N\n",
        encoding="utf-8-sig",
    )
    # 4. 급식 실시 현황 (실제 2026 학교알리미 위치: 조리사, 조리원 포함)
    (raw_dir / "2026년도_급식 실시 현황(중)_전체.csv").write_text(
        "정보공시 학교코드,급식방식,급식학생수,급식비율,배식방법,위탁업체,조리사,조리원,제외여부\n"
        "S001,직영(단독),608,121.6,식당,,1,5,N\n"
        "S002,직영(공동),205,97.6,식당,(주)엘에스씨푸드,0,0,N\n",
        encoding="utf-8-sig",
    )

    result = load_schoolinfo_csvs(raw_dir, db_file)
    assert result["status"] == "SUCCESS", f"Unexpected warnings: {result.get('column_warnings')}"
    assert result["column_warnings"] == []
    assert result["bridge_rows"] == 4
    assert result["annual_rows"] == 3
    assert result["guardrails"]["g1_unit_error_count"] == 1
    assert result["guardrails"]["g2_non_meal_code25_count"] == 1
    assert result["guardrails"]["g3_high_meal_ratio_count"] == 1
    assert result["guardrails"]["g4_zero_staff_direct_count"] == 1
    assert result["guardrails"]["g5_excluded_null_count"] == 1
    assert result["guardrails"]["region_patched_count"] == 1

    conn = get_connection(db_file)
    try:
        # G2 preserved
        s3 = conn.execute("SELECT is_meal_target, region_patched FROM dim_school_bridge WHERE schoolinfo_code='S003'").fetchone()
        assert s3 is not None and s3[0] == 0 and s3[1] is not None
        # G1 flagged + total_amt_clean NULL
        s2 = conn.execute("SELECT total_amt, total_amt_clean FROM fact_school_annual WHERE schoolinfo_code='S002'").fetchone()
        assert s2[0] == 231585000 and s2[1] is None
        # G5 excluded NULL
        s4 = conn.execute("SELECT total_amt, total_amt_clean FROM fact_school_annual WHERE schoolinfo_code='S004'").fetchone()
        assert s4[0] is None and s4[1] is None
        # Vendor normalized
        vnd = conn.execute("SELECT canonical_name FROM ref_vendor_norm WHERE raw_name='(주)엘에스씨푸드'").fetchone()
        assert vnd is not None and vnd[0] == "엘에스씨푸드"
        # Audit log written
        audit_cnt = conn.execute("SELECT COUNT(*) FROM etl_audit_log WHERE pipeline_name='load_schoolinfo'").fetchone()[0]
        assert audit_cnt == 1
    finally:
        conn.close()
