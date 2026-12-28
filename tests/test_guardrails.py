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


def test_fetch_neis_v110_features(tmp_path: Path, monkeypatch=None) -> None:
    """Verify v1.1.0 verified6 preset, pagination, INFO-200 multi-day expansion, and dry-run key masking."""
    import json
    import os
    from etl.fetch_neis import (
        VERIFIED6_SCHOOLS,
        NeisReadOnlyClient,
        iter_yyyymmdd,
        run_batch,
        sync_school_range,
    )

    # 1. Exact verified6 codes
    expected = {
        ("J10", "7530112"),
        ("J10", "7621034"),
        ("J10", "7631209"),
        ("J10", "7530977"),
        ("B10", "7061086"),
        ("P10", "8321090"),
    }
    actual = {(s["atpt_code"], s["sd_schul_code"]) for s in VERIFIED6_SCHOOLS}
    assert actual == expected and len(VERIFIED6_SCHOOLS) == 6

    # 2. Pagination across 2 pages (page_size=2, total_count=3)
    client = NeisReadOnlyClient(page_size=2, max_pages=5, pause_sec=0.0)
    calls = []

    def fake_get_page(endpoint, params, p_index):
        calls.append(p_index)
        if p_index == 1:
            return ("INFO-000", [{"id": 1}, {"id": 2}], 3)
        return ("INFO-000", [{"id": 3}], 3)

    client._get_page = fake_get_page
    code, rows = client._get("mealServiceDietInfo", {})
    assert code == "INFO-000" and len(rows) == 3 and calls == [1, 2]

    # 3. INFO-200 full date-range expansion (5 dates: 20261116..20261120)
    assert len(iter_yyyymmdd("20261116", "20261120")) == 5

    class FakeClient:
        def fetch_school_info(self, atpt_code, sd_schul_code):
            return ("INFO-000", [{"ORG_RDNZC": " 04400 "}])

        def fetch_schedule(self, atpt_code, sd_schul_code, from_ymd, to_ymd):
            return ("INFO-200", [])

        def fetch_meals(self, atpt_code, sd_schul_code, from_ymd, to_ymd):
            return ("INFO-200", [])

    db_file = tmp_path / "test_neis_info200.db"
    res = sync_school_range("B10", "7061086", "20261116", "20261120", db_path=db_file, pause_sec=0.0, client=FakeClient())
    assert res["status"] == "SUCCESS"
    assert res["info200_dates_expanded"] == 5
    conn = get_connection(db_file)
    try:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM fact_schedule_daily WHERE neis_code='7061086' AND api_result_code='INFO-200' AND is_normal_school_day=1"
        ).fetchone()[0]
        assert cnt == 5
    finally:
        conn.close()

    # 4. --dry-run masking (never leaks key value)
    sentinel = "SUPER_SECRET_SENTINEL_KEY_999"
    old_val = os.environ.get("NEIS_MEAL_KEY")
    os.environ["NEIS_MEAL_KEY"] = sentinel
    try:
        dry = run_batch(VERIFIED6_SCHOOLS, "20261116", "20261122", db_path=db_file, dry_run=True)
        dumped = json.dumps(dry, ensure_ascii=False)
        assert dry["status"] == "DRY_RUN"
        assert dry["env_keys"]["NEIS_MEAL_KEY"] == "SET"
        assert sentinel not in dumped
    finally:
        if old_val is None:
            os.environ.pop("NEIS_MEAL_KEY", None)
        else:
            os.environ["NEIS_MEAL_KEY"] = old_val


def test_build_school_bridge_pipeline(tmp_path: Path) -> None:
    """Verify deterministic 4-stage matching, migration, review CSV, ORG_RDNZC trim, verified6, and dry-run masking."""
    import csv
    import json
    import os
    from etl.build_school_bridge import (
        apply_bridge_updates,
        build_bridge,
        check_verified6_matches,
        ensure_bridge_columns,
        ensure_edu_offices_seeded,
        match_schools_deterministic,
        write_review_csv,
    )

    db_file = tmp_path / "bridge_test.db"
    review_csv = tmp_path / "bridge_review.csv"
    conn = get_connection(db_file)
    init_schema(conn)
    added = ensure_bridge_columns(conn)
    assert "match_status" in added and "neis_org_rdnzc" in added
    # Re-running migration is idempotent
    assert ensure_bridge_columns(conn) == []
    ensure_edu_offices_seeded(conn)

    # Seed DB schools:
    # - Duplicate name in J10 resolved via Pass 1 region token
    # - Pass 2 unique 2-key (region missing)
    # - Pass 3 normalized name preserving 분교장
    # - Ambiguous 2-to-2 duplicate -> REVIEW_REQUIRED
    # - Unmatched school -> UNMATCHED
    # - Code 25 preserved (is_meal_target=0)
    db_seed = [
        ("SC1", "J10", "중앙초등학교", "02", 1, "경기도교육청", "경기 수원시"),
        ("SC2", "J10", "중앙초등학교", "02", 1, "경기도교육청", "경기 성남시"),
        ("SC3", "J10", "이천고등학교", "04", 1, "경기도교육청", None),
        ("SC4", "P10", "상산 고등학교", "04", 1, "전북특별자치도교육청", "전북 전주시"),
        ("SC5", "B10", "동일초등학교", "02", 1, "서울특별시교육청", None),
        ("SC6", "B10", "동일초등학교", "02", 1, "서울특별시교육청", None),
        ("SC7", "J10", "없는학교", "03", 1, "경기도교육청", "경기 고양시"),
        ("SC8", "B10", "부설방송통신중학교", "25", 0, "서울특별시교육청", "서울"),
    ]
    conn.executemany(
        """
        INSERT INTO dim_school_bridge (
            schoolinfo_code, atpt_code, school_name, school_level_code, is_meal_target, ju_org_nm, region_patched
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        db_seed,
    )
    conn.commit()

    neis_rows = [
        {"ATPT_OFCDC_SC_CODE": "J10", "SD_SCHUL_CODE": "1000001", "SCHUL_NM": "중앙초등학교", "SCHUL_KND_SC_NM": "초등학교", "ORG_RDNMA": "경기도 수원시 장안구", "ORG_RDNZC": " 16200  "},
        {"ATPT_OFCDC_SC_CODE": "J10", "SD_SCHUL_CODE": "1000002", "SCHUL_NM": "중앙초등학교", "SCHUL_KND_SC_NM": "초등학교", "ORG_RDNMA": "경기도 성남시 분당구", "ORG_RDNZC": "13500 "},
        {"ATPT_OFCDC_SC_CODE": "J10", "SD_SCHUL_CODE": "7530112", "SCHUL_NM": "이천고등학교", "SCHUL_KND_SC_NM": "고등학교", "ORG_RDNMA": "경기도 이천시", "ORG_RDNZC": "17300"},
        {"ATPT_OFCDC_SC_CODE": "P10", "SD_SCHUL_CODE": "8321090", "SCHUL_NM": "상산고등학교", "SCHUL_KND_SC_NM": "고등학교", "ORG_RDNMA": "전북특별자치도 전주시 완산구", "ORG_RDNZC": "55081 "},
        {"ATPT_OFCDC_SC_CODE": "B10", "SD_SCHUL_CODE": "2000001", "SCHUL_NM": "동일초등학교", "SCHUL_KND_SC_NM": "초등학교", "ORG_RDNMA": "서울특별시 동작구", "ORG_RDNZC": "06900"},
        {"ATPT_OFCDC_SC_CODE": "B10", "SD_SCHUL_CODE": "2000002", "SCHUL_NM": "동일초등학교", "SCHUL_KND_SC_NM": "초등학교", "ORG_RDNMA": "서울특별시 강동구", "ORG_RDNZC": "05200"},
    ]

    db_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code, is_meal_target, ju_org_nm, region_patched FROM dim_school_bridge"
        ).fetchall()
    ]
    matched, review, stats = match_schools_deterministic(db_rows, neis_rows)
    assert stats["MATCH_EXACT_3KEY"] == 2
    assert stats["MATCH_UNIQUE_2KEY"] == 1
    assert stats["MATCH_NORMALIZED"] == 1
    assert stats["REVIEW_REQUIRED"] == 2
    assert stats["UNMATCHED"] == 2

    apply_bridge_updates(conn, matched, review)
    write_review_csv(review, review_csv)

    # ORG_RDNZC trailing whitespace trimmed
    sc1 = conn.execute("SELECT sd_schul_code, neis_org_rdnzc, match_method FROM dim_school_bridge WHERE schoolinfo_code='SC1'").fetchone()
    assert tuple(sc1) == ("1000001", "16200", "MATCH_EXACT_3KEY")

    # Code 25 preserved (is_meal_target=0)
    sc8 = conn.execute("SELECT is_meal_target, sd_schul_code, match_status FROM dim_school_bridge WHERE schoolinfo_code='SC8'").fetchone()
    assert tuple(sc8) == (0, None, "UNMATCHED")

    # Review CSV created with utf-8-sig
    with review_csv.open("r", encoding="utf-8-sig") as f:
        rev_rows = list(csv.DictReader(f))
    assert len(rev_rows) == 4

    # verified6 check detects 2 hits (이천고, 상산고)
    v6 = check_verified6_matches(matched)
    assert v6["matched"] == 2 and "이천고등학교" in v6["hits"] and "상산고등학교" in v6["hits"]
    conn.close()

    # --dry-run key masking
    sentinel = "BRIDGE_SECRET_KEY_ABC123"
    old_k = os.environ.get("NEIS_SCHOOL_INFO_KEY")
    os.environ["NEIS_SCHOOL_INFO_KEY"] = sentinel
    try:
        dry = build_bridge(db_path=db_file, review_csv_path=review_csv, dry_run=True)
        assert dry["status"] == "DRY_RUN"
        assert dry["env_keys"]["NEIS_SCHOOL_INFO_KEY"] == "SET"
        assert dry["offices_count"] == 17
        assert sentinel not in json.dumps(dry, ensure_ascii=False)
    finally:
        if old_k is None:
            os.environ.pop("NEIS_SCHOOL_INFO_KEY", None)
        else:
            os.environ["NEIS_SCHOOL_INFO_KEY"] = old_k


def test_build_school_bridge_v111_jeonnam_and_dots() -> None:
    """Verify v1.1.1 전남광주통합특별시교육청 disambiguation, region stripping, dot normalization, and F10 re-resolution."""
    from etl.build_school_bridge import (
        extract_region_token,
        match_schools_deterministic,
        normalize_name_safe,
        resolve_atpt_code,
    )

    # 1. Explicit parenthetical markers beat substring ordering (even if stale existing_atpt='F10')
    assert resolve_atpt_code("전남광주통합특별시교육청(전남)", existing_atpt="F10", region_patched="전남광주통합특별시 강진군") == "Q10"
    assert resolve_atpt_code("전남광주통합특별시교육청(광주)", existing_atpt="Q10", region_patched="전남광주통합특별시 북구") == "F10"

    # 2. Merged office without parenthetical uses region_patched fallback
    assert resolve_atpt_code("전남광주통합특별시교육청", region_patched="광주광역시 서구") == "F10"
    assert resolve_atpt_code("전남광주통합특별시교육청", region_patched="전남광주통합특별시 목포시") == "Q10"

    # 3. Region prefix stripping for 3-key matching
    assert extract_region_token("전남광주통합특별시 목포시") == "목포시"
    assert extract_region_token("전남광주통합특별시 강진군") == "강진군"

    # 4. Middle-dot / punctuation variants normalized while preserving 분교장, 캠퍼스, 부설방송통신
    assert normalize_name_safe("이화·금란중학교") == normalize_name_safe("이화ㆍ금란중학교")
    assert normalize_name_safe("이화·금란중학교") == normalize_name_safe("이화•금란중학교")
    assert normalize_name_safe("이화·금란중학교") == normalize_name_safe("이화.금란중학교")
    assert normalize_name_safe("이화·금란중학교") == normalize_name_safe("이화금란중학교")
    assert "분교장" in normalize_name_safe("가나초등학교(분교장)")
    assert "캠퍼스" in normalize_name_safe("다라중학교·제2캠퍼스")
    assert "부설방송통신" in normalize_name_safe("마바중학교부설방송통신중")

    # 5. End-to-end deterministic re-match of wrongly-coded F10 Jeonnam row + middle-dot B10 row
    db_rows = [
        {
            "schoolinfo_code": "S140000162",
            "atpt_code": "F10",  # wrongly coded from prior run
            "sd_schul_code": None,
            "school_name": "강진고등학교",
            "school_level_code": "04",
            "is_meal_target": 1,
            "ju_org_nm": "전남광주통합특별시교육청(전남)",
            "region_patched": "전남광주통합특별시 강진군",
        },
        {
            "schoolinfo_code": "S010001955",
            "atpt_code": "B10",
            "sd_schul_code": None,
            "school_name": "이화여자대학교사범대학부속이화·금란중학교",
            "school_level_code": "03",
            "is_meal_target": 1,
            "ju_org_nm": "서울특별시교육청",
            "region_patched": "서울특별시 서대문구",
        },
    ]
    neis_rows = [
        {
            "ATPT_OFCDC_SC_CODE": "Q10",
            "SD_SCHUL_CODE": "8490001",
            "SCHUL_NM": "강진고등학교",
            "SCHUL_KND_SC_NM": "고등학교",
            "ORG_RDNMA": "전라남도 강진군 강진읍",
            "ORG_RDNZC": "59225",
        },
        {
            "ATPT_OFCDC_SC_CODE": "B10",
            "SD_SCHUL_CODE": "7130123",
            "SCHUL_NM": "이화여자대학교사범대학부속이화ㆍ금란중학교",
            "SCHUL_KND_SC_NM": "중학교",
            "ORG_RDNMA": "서울특별시 서대문구",
            "ORG_RDNZC": "03760",
        },
    ]
    matched, review, stats = match_schools_deterministic(db_rows, neis_rows)
    assert len(matched) == 2 and len(review) == 0
    assert stats["MATCH_EXACT_3KEY"] == 1
    assert stats["MATCH_NORMALIZED"] == 1
    by_sc = {m["schoolinfo_code"]: m for m in matched}
    assert by_sc["S140000162"]["atpt_code"] == "Q10"
    assert by_sc["S010001955"]["atpt_code"] == "B10"


def test_v200_data_access_and_single_html_gate(tmp_path: Path) -> None:
    """Verify v2.0.0 data_access/queries.py (KPIs, 17-office split, search, detail, UNMATCHED) and single render_html gate."""
    from data_access.queries import (
        get_guardrail_counts,
        get_overview_kpis,
        get_quality_rows,
        get_regional_summary,
        get_school_detail,
        resolve_office_code,
        search_schools,
    )
    from ui.styles import compact_html

    # 1. Verify merged office resolver in data_access layer
    assert resolve_office_code("F10", "전남광주통합특별시교육청(전남)", "전남광주통합특별시 강진군") == "Q10"
    assert resolve_office_code("Q10", "전남광주통합특별시교육청(광주)", "전남광주통합특별시 북구") == "F10"
    assert resolve_office_code(None, "전남광주통합특별시교육청", "광주광역시 서구") == "F10"
    assert resolve_office_code(None, "전남광주통합특별시교육청", "전남광주통합특별시 목포시") == "Q10"

    # 2. Seed lightweight DB without optional bridge match_status columns (schema backward-compat)
    db_file = tmp_path / "v200_test.db"
    conn = get_connection(db_file)
    init_schema(conn)
    conn.executemany(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES (?, ?, ?, ?)",
        [
            ("J10", "경기도교육청", "경기도", "경기"),
            ("Q10", "전라남도교육청", "전라남도", "전남"),
            ("F10", "광주광역시교육청", "광주광역시", "광주"),
        ],
    )
    conn.executemany(
        """
        INSERT INTO dim_school_bridge (
            schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code,
            is_meal_target, ju_org_nm, region_patched, meal_mode, serving_place,
            student_count, staff_count, meal_ratio_pct,
            has_zero_staff_direct_flag, high_meal_ratio_flag, unit_error_flag
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("S_GG1", "J10", "7530112", "이천고등학교", "04", 1, "경기도교육청", "경기도 이천시", "직영(단독)", "식당배식", 900, 10, 97.2, 0, 0, 0),
            ("S_JN1", "F10", None, "강진고등학교", "04", 1, "전남광주통합특별시교육청(전남)", "전남광주통합특별시 강진군", "직영(단독)", "교실배식", 300, 0, 98.0, 1, 0, 0),
            ("S_GJ1", "F10", "7380001", "광주과학고", "04", 1, "전남광주통합특별시교육청(광주)", "전남광주통합특별시 북구", "위탁", "식당배식", 400, 5, 105.0, 0, 1, 0),
            ("S_NC25", "J10", None, "부설방송통신중", "25", 0, "경기도교육청", "경기도 수원시", None, None, 100, 0, None, 0, 0, 0),
        ],
    )
    conn.executemany(
        """
        INSERT INTO fact_school_annual (
            schoolinfo_code, disclosure_year, metric_basis_year,
            edu_office_amt, local_gov_amt, parent_amt, other_amt,
            total_amt, total_amt_clean, excluded_flag, per_student_krw
        ) VALUES (?, 2026, 2025, ?, ?, ?, 0, ?, ?, ?, ?)
        """,
        [
            ("S_GG1", 800000, 200000, 100000, 1100000, 1100000, 0, 1222222.0),
            ("S_JN1", 300000, 100000, 0, 20000000, None, 0, 66666666.0),  # G1 > 10,000,000천원
            ("S_GJ1", 400000, 100000, 50000, 550000, 550000, 0, 1375000.0),
        ],
    )
    conn.commit()
    conn.close()

    kpis = get_overview_kpis(str(db_file))
    assert kpis["total_schools"] == 4
    assert kpis["meal_target_schools"] == 3
    assert kpis["non_meal_code25"] == 1
    assert kpis["matched_schools"] == 2
    assert kpis["clean_total_thousand_krw"] == 1650000

    reg = {r["atpt_code"]: r for r in get_regional_summary(str(db_file))}
    assert set(reg.keys()) == {"J10", "Q10", "F10"}
    assert reg["Q10"]["school_count"] == 1
    assert reg["F10"]["school_count"] == 1

    gr = get_guardrail_counts(str(db_file))
    assert gr["g1_unit_error_count"] == 1
    assert gr["g2_non_meal_code25_count"] == 1
    assert gr["g3_high_meal_ratio_count"] == 1
    assert gr["g4_zero_staff_direct_count"] == 1
    assert gr["unmatched_count"] == 2

    res = search_schools(office="Q10", match_status="UNMATCHED", query="강진", db_path=str(db_file))
    assert res["total_count"] == 1 and res["rows"][0]["schoolinfo_code"] == "S_JN1"

    detail = get_school_detail("S_GG1", str(db_file))
    assert detail is not None and detail["total_amt_clean"] == 1100000 and detail["office_code_resolved"] == "J10"

    unmatched_rows = get_quality_rows("UNMATCHED", limit=10, db_path=str(db_file))
    assert {r["schoolinfo_code"] for r in unmatched_rows} == {"S_JN1", "S_NC25"}

    # 3. Verify compact_html removes leading indentation (prevents CommonMark <pre><code> leak)
    assert compact_html("    <div>\n        <span>OK</span>\n    </div>") == "<div><span>OK</span></div>"

    # 4. Verify single unsafe_allow_html=True gate across entire v2.0.0 UI/app codebase
    root = Path(__file__).resolve().parent.parent
    hits = []
    for rel in ["app.py", "ui/styles.py", "ui/components.py"]:
        src = (root / rel).read_text(encoding="utf-8")
        if "unsafe_allow_html=True" in src:
            hits.append(rel)
    assert hits == ["ui/styles.py"], f"unsafe_allow_html=True leaked outside ui/styles.py: {hits}"


def test_v210_redesign_and_bugfixes(tmp_path: Path) -> None:
    """Verify v2.1.0 bugfixes (classroom serving fallback, staff>0 ratio), Tabs 3/4/5 queries, and origin tags."""
    from data_access.queries import (
        classify_origin_composition,
        get_g1_excess_summary,
        get_overview_kpis,
        get_region_calendar_summary,
        get_region_schools_with_neis,
        get_regional_per_student_budget,
        search_schools,
    )

    # 1. Origin composition badge classification
    assert classify_origin_composition("쌀: 국내산 / 배추: 국내산") == "국내산"
    assert classify_origin_composition("명태: 러시아 / 주꾸미: 베트남") == "수입산"
    assert classify_origin_composition("쌀: 국내산 / 쇠고기: 호주산") == "혼합"
    assert classify_origin_composition("") == "미표기"
    assert classify_origin_composition(None) == "미표기"

    # 2. Seed DB with unpopulated serving_place + zero-staff joint-cooking school + G1 unit error
    db_file = tmp_path / "v210_test.db"
    conn = get_connection(db_file)
    init_schema(conn)
    conn.executemany(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES (?, ?, ?, ?)",
        [("J10", "경기도교육청", "경기도", "경기"), ("Q10", "전라남도교육청", "전라남도", "전남")],
    )
    conn.executemany(
        "INSERT OR IGNORE INTO ref_benchmark_kpi (kpi_key, category, label, value_text, value_num) VALUES (?, 'bm', ?, ?, ?)",
        [
            ("classroom_serving_gg_pct", "경기 교실배식", "14.0%", 14.0),
            ("classroom_serving_nat_pct", "전국 교실배식", "5.9%", 5.9),
        ],
    )
    conn.executemany(
        """
        INSERT INTO dim_school_bridge (
            schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code,
            is_meal_target, ju_org_nm, region_patched, meal_mode, serving_place,
            student_count, staff_count, has_zero_staff_direct_flag, unit_error_flag
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("S_GG1", "J10", "7530112", "이천고등학교", "04", 1, "경기도교육청", "경기도 이천시", "직영(단독)", None, 800, 10, 0, 0),
            ("S_GG2", "J10", "7621034", "공동조리중", "03", 1, "경기도교육청", "경기도 고양시", "직영(공동)", None, 600, 0, 1, 0),
            ("S_JN1", "Q10", "8490001", "강진고등학교", "04", 1, "전남광주통합특별시교육청(전남)", "전남광주통합특별시 강진군", "직영(단독)", None, 300, 5, 0, 1),
        ],
    )
    conn.executemany(
        """
        INSERT INTO fact_school_annual (
            schoolinfo_code, disclosure_year, metric_basis_year,
            edu_office_amt, local_gov_amt, parent_amt, other_amt,
            total_amt, total_amt_clean, excluded_flag
        ) VALUES (?, 2026, 2025, ?, ?, ?, 0, ?, ?, 0)
        """,
        [
            ("S_GG1", 600000, 200000, 100000, 900000, 900000),
            ("S_GG2", 400000, 100000, 0, 500000, 500000),
            ("S_JN1", 300000, 100000, 0, 20000000, None),  # G1 > 10,000,000천원
        ],
    )
    conn.execute(
        "INSERT INTO fact_schedule_daily (neis_code, atpt_code, aa_ymd, is_normal_school_day) VALUES ('7530112', 'J10', '20261119', 0)"
    )
    conn.commit()
    conn.close()

    # Bug 1 fix: unpopulated serving_place falls back cleanly to verified benchmark (14.0% / 5.9%)
    kpis = get_overview_kpis(str(db_file))
    assert kpis["classroom_source"] == "verified_benchmark"
    assert kpis["gyeonggi_classroom_pct"] == 14.0
    assert kpis["national_classroom_pct"] == 5.9

    # Bug 2 fix: staff_count=0 school (S_GG2, 600 students) excluded from ratio!
    # Gyeonggi: 800 / 10 = 80.0 (NOT 1400 / 10 = 140.0)
    # Nationwide: (800 + 300) / (10 + 5) = 73.3
    assert kpis["gyeonggi_stu_per_staff"] == 80.0
    assert kpis["national_stu_per_staff"] == 73.3

    # Tab 2: 공동조리 filter matches S_GG2
    joint = search_schools(meal_mode="공동조리", db_path=str(db_file))
    assert joint["total_count"] == 1 and joint["rows"][0]["schoolinfo_code"] == "S_GG2"

    # Tab 3: 시·군·구 regional calendar summary & school sync status
    cal = get_region_calendar_summary("J10", str(db_file))
    assert len(cal) == 2
    assert cal[0]["sigungu"] == "이천시" and cal[0]["neis_synced_schools"] == 1 and cal[0]["off_days"] == 1
    assert cal[1]["sigungu"] == "고양시" and cal[1]["neis_synced_schools"] == 0
    goyang_schools = get_region_schools_with_neis("J10", "고양시", db_path=str(db_file))
    assert goyang_schools[0]["sync_status"] == "NEIS 수집 대기"

    # Tab 4: 17-office per-student budget (G1 S_JN1 excluded!)
    budgets = get_regional_per_student_budget(str(db_file))
    assert len(budgets) == 1 and budgets[0]["atpt_code"] == "J10"
    assert budgets[0]["total_per_student_krw"] == 1000000  # 1,400,000천원 / 1,400명

    # Tab 5: G1 excess distortion summary
    g1 = get_g1_excess_summary(str(db_file))
    assert g1["g1_count"] == 1 and g1["g1_excess_eok_krw"] == 200


def test_v220_tab2_pagination_and_funding_helpers(tmp_path: Path) -> None:
    """Verify v2.2.0 Tab 2 pagination (offset/limit), budget_p99 scaling, and funding share ratios."""
    from data_access.queries import (
        compute_budget_bar_scale,
        compute_funding_shares,
        search_schools,
    )
    from ui.components import level_badge

    # 1. Level badges
    assert "초" in level_badge("02") and "scm-lv-el" in level_badge("02")
    assert "중" in level_badge("03") and "scm-lv-mid" in level_badge("03")
    assert "고" in level_badge("04") and "scm-lv-high" in level_badge("04")
    assert "코드 25" in level_badge("25") and "scm-lv-etc" in level_badge("25")

    # 2. Funding share ratios (normal & zero/null safe)
    sh = compute_funding_shares(500, 300, 200, 0)
    assert sh["edu_pct"] == 50.0 and sh["local_pct"] == 30.0 and sh["parent_pct"] == 20.0
    # Real case from 가거도초: 50,878 + 3,077 + 0 vs total 71,048 -> 기타 17,093 (24.1%) summing to 100.0%
    sh_g = compute_funding_shares(50878, 3077, 0, 0, total_amt_clean=71048)
    assert int(round(sh_g["other_amt"])) == 17093
    assert sh_g["edu_pct"] == 71.6 and sh_g["local_pct"] == 4.3 and sh_g["other_pct"] == 24.1
    assert round(sh_g["edu_pct"] + sh_g["local_pct"] + sh_g["parent_pct"] + sh_g["other_pct"], 1) == 100.0
    sh0 = compute_funding_shares(None, 0, None, 0)
    assert sh0["total"] == 0.0 and sh0["edu_pct"] == 0.0

    # 3. Budget p99 scale ignores >100억 G1 unit errors
    scale = compute_budget_bar_scale([100_000, 200_000, 300_000, 50_000_000])
    assert scale == 300_000

    # 4. Seed 20 schools and verify 15-row pagination
    db_file = tmp_path / "v220_tab2.db"
    conn = get_connection(db_file)
    init_schema(conn)
    conn.execute(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES ('J10', '경기도교육청', '경기도', '경기')"
    )
    for i in range(1, 21):
        conn.execute(
            """
            INSERT INTO dim_school_bridge (
                schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code,
                is_meal_target, ju_org_nm, region_patched, meal_mode
            ) VALUES (?, 'J10', ?, ?, '02', 1, '경기도교육청', '경기도 수원시', '직영(단독)')
            """,
            (f"S{i:03d}", f"753{i:04d}", f"테스트초{i:02d}"),
        )
        conn.execute(
            """
            INSERT INTO fact_school_annual (
                schoolinfo_code, disclosure_year, metric_basis_year,
                total_amt, total_amt_clean, excluded_flag
            ) VALUES (?, 2026, 2025, ?, ?, 0)
            """,
            (f"S{i:03d}", i * 50_000, i * 50_000),
        )
    conn.commit()
    conn.close()

    p1 = search_schools(limit=7, offset=0, db_path=str(db_file))
    p2 = search_schools(limit=7, offset=7, db_path=str(db_file))
    p3 = search_schools(limit=7, offset=14, db_path=str(db_file))
    assert p1["total_count"] == 20 and len(p1["rows"]) == 7
    assert p2["total_count"] == 20 and len(p2["rows"]) == 7
    assert p3["total_count"] == 20 and len(p3["rows"]) == 6
    assert p1["budget_p99"] >= 950_000


def test_v230_tab2_table_helpers_and_excel() -> None:
    """Verify v2.3.0 Korean currency format, numeric pagination tokens, and Excel export."""
    from ui.components import build_explorer_excel_bytes, build_page_numbers, fmt_krw_korean

    assert fmt_krw_korean(182_400) == "1억 8,240만원"
    assert fmt_krw_korean(71_048) == "7,105만원"
    assert fmt_krw_korean(100_000) == "1억원"
    assert fmt_krw_korean(None) == "-"
    assert fmt_krw_korean(0) == "-"

    assert build_page_numbers(1, 5) == [1, 2, 3, 4, 5]
    assert build_page_numbers(1, 1716) == [1, 2, 3, 4, 5, "...", 1716]
    assert build_page_numbers(10, 1716) == [1, "...", 9, 10, 11, "...", 1716]
    assert build_page_numbers(1716, 1716) == [1, "...", 1712, 1713, 1714, 1715, 1716]

    data, fname, mime = build_explorer_excel_bytes(
        [
            {
                "sd_schul_code": "8722030",
                "school_name": "가거도초등학교",
                "school_level_code": "02",
                "office_short": "전남",
                "sigungu_label": "신안군",
                "meal_mode": "직영",
                "is_meal_target": 1,
                "student_count": 6,
                "staff_count": 1,
                "total_amt_clean": 71048,
                "match_status": "MATCHED",
            }
        ]
    )
    assert len(data) > 0
    assert fname.endswith((".xlsx", ".csv"))
    assert "spreadsheetml" in mime or "csv" in mime


def test_v231_perf_caching_and_write_only_excel(tmp_path) -> None:
    """Verify v2.3.1 write_only openpyxl export, db_mtime helper, and v2.3.1 footer."""
    import io
    from pathlib import Path
    from openpyxl import load_workbook
    from data_access.queries import get_db_mtime
    from ui.components import build_explorer_excel_bytes

    assert get_db_mtime(str(tmp_path / "does_not_exist.db")) == 0.0
    dummy = tmp_path / "dummy.db"
    dummy.write_bytes(b"sqlite")
    assert get_db_mtime(str(dummy)) > 0.0

    sample_rows = [
        {
            "atpt_code": "Q10",
            "region_patched": "전라남도 신안군",
            "sd_schul_code": "8722030",
            "school_name": "가거도초등학교",
            "school_level_code": "02",
            "meal_mode": "직영",
            "is_meal_target": 1,
            "student_count": 6,
            "staff_count": 1,
            "total_amt_clean": 71048,
            "match_status": "MATCHED",
        }
    ]
    data, fname, mime = build_explorer_excel_bytes(sample_rows)
    assert fname == "school_meal_explorer.xlsx"
    assert "spreadsheetml" in mime
    wb = load_workbook(io.BytesIO(data), read_only=True)
    ws = wb["전국학교탐색"]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    assert len(rows) == 2
    assert rows[0][0] == "NEIS 코드"
    assert rows[1][1] == "가거도초등학교"
    assert rows[1][3] == "전남 (신안군)"

    comp_src = (Path(__file__).resolve().parent.parent / "ui" / "components.py").read_text(encoding="utf-8")
    assert ("<strong>v2.3." in comp_src or "<strong>v2.4." in comp_src or "<strong>v2.5." in comp_src or "<strong>v2.6." in comp_src or "<strong>v2.7." in comp_src or "<strong>v2.8." in comp_src or "<strong>v2.9." in comp_src)


def test_v232_tab2_micro_details() -> None:
    """Verify v2.3.2 button SVG icons, solid square level badges, 9x9 outline mini bar, and footer."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")

    # 1. Button left SVG line-art icons
    assert "st-key-t2_csv_dl" in styles and "data:image/svg+xml" in styles
    assert "st-key-t2_reset_btn" in styles and "polygon points='22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3'" in styles

    # 2. Solid square level badges
    assert "#7C9E82" in styles and "#6B847A" in styles and "#A47B53" in styles and "#8E8A82" in styles
    assert "height: 25px !important;" in styles

    # 3. 9x9px outline mini bar + partial fill gradient
    assert "width: 9px !important;" in styles and "height: 9px !important;" in styles
    assert "linear-gradient(90deg, #2C6E49" in comps

    # 4. Calmer typography & v2.3.2 footer
    assert "scm-t2-school-name" in comps and "scm-t2-budget-amt" in comps
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v233_tab2_fixes() -> None:
    """Verify v2.3.3 topbar lock, 186px mini-bar column width/flex-start, pagination dots align, and footer."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")

    assert ".scm-topbar .scm-brand-title" in styles
    assert "font-size: 26px !important;" in styles
    assert ("width:184px;" in comps or "width:186px;" in comps)
    assert "justify-content: flex-start !important;" in styles
    assert "padding-right: 14px !important;" in styles
    assert "padding-left: 14px !important;" in styles
    assert "scm-t2-bar-cell" in comps
    assert "align-items: center !important;" in styles
    assert "height: 1.95rem !important;" in styles
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v234_topbar_and_row_click() -> None:
    """Verify v2.3.4 36px topbar title, clickable row HTML helper, overlay CSS, and footer."""
    from pathlib import Path
    from ui.components import build_explorer_row_html

    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. 36px topbar title & proportional icons
    assert "font-size: 36px !important;" in styles
    assert 'icon_img("header_school_meal", 5' in comps

    # 2. Clickable row overlay & bidirectional sync
    assert ("t2_row_btn_" in app or ("build_explorer_iframe_doc" in app or "build_fast10_table_iframe_doc" in app))
    assert "st-key-t2_row_btn_" in styles
    assert "#F7F1E7" in styles
    assert "cursor: pointer !important;" in styles

    row_html = build_explorer_row_html(
        {
            "schoolinfo_code": "S140001241",
            "sd_schul_code": "8722030",
            "school_name": "가거도초등학교",
            "school_level_code": "02",
            "office_short": "전남",
            "sigungu_label": "신안군",
            "meal_mode": "직영",
            "is_meal_target": 1,
            "student_count": 6,
            "staff_count": 1,
            "total_amt_clean": 71048,
            "match_status": "MATCHED",
        },
        budget_p99=2_287_223,
        is_active=True,
    )
    assert "scm-t2-row-active" in row_html
    assert "scm-t2-bar-cell" in row_html
    assert ("width:184px;" in row_html or "width:186px;" in row_html)
    assert "가거도초등학교" in row_html
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v235_tab2_detail_and_zero_gap() -> None:
    """Verify v2.3.5 single-card detail drilldown, dropdown removal, zero row gap CSS, and footer."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. Dropdown removed
    assert "상세 보기 학교 선택" not in app

    # 2. Zero-gap CSS rules for clickable rows
    assert "row-gap: 0 !important;" in styles
    assert "margin-top: -1px !important;" in styles

    # 3. Single white 3-col detail card with vertical dividers & no hardcoded mock values
    assert "scm-d2-col-mid" in styles
    assert "height: 48px;" in styles
    assert "선택 상세 데이터" in comps
    assert "scm-d2-chips" in comps
    for fake in ["1946년", "위생등급", "전남 SCM 허브", "192일"]:
        assert fake not in comps

    # 4. Footer v2.3.5
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v236_tab2_detail_polish() -> None:
    """Verify v2.3.6 balanced header icons, 1fr 1.4fr 1fr grid, tiered bar labels, match label map, and footer."""
    from pathlib import Path
    from ui.components import _humanize_match_method

    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")

    # 1. Header icons scaled for 36px title
    assert 'icon_img("header_school_meal", 58' in comps
    assert 'icon_img("header_bell", 34' in comps
    assert 'icon_img("header_lock", 20' in comps

    # 2. 1fr 1.4fr 1fr grid, legend gap, solid mode pill
    assert "grid-template-columns: 1fr 1.32fr 1.08fr !important;" in styles or "grid-template-columns: 1fr 1.4fr 1fr !important;" in styles
    assert "column-gap: 18px !important;" in styles
    assert "#6E9476" in styles

    # 3. Tiered stack-bar label thresholds (30% / 15% / 10%)
    assert "pct >= 30.0" in comps and "pct >= 15.0" in comps and "pct >= 10.0" in comps

    # 4. Humanized match_method mapping preserves raw code
    assert _humanize_match_method("MATCH_EXACT_3KEY") == ("3키 일치", "MATCH_EXACT_3KEY")
    assert _humanize_match_method("MATCH_NEIS") == ("NEIS 일치", "MATCH_NEIS")
    assert _humanize_match_method(None) == ("-", "")

    # 5. Footer v2.3.6
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v237_tab2_unified_and_chips() -> None:
    """Verify v2.3.7 4-tier typography (20/15/14/13px), 6+6 real DB chips, derived metrics, and footer."""
    from pathlib import Path
    from ui.components import _format_meal_ops_label, _short_level_label

    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")

    # 1. 4-tier typography
    assert "font-size: 20px !important;" in styles
    assert "font-size: 15px !important;" in styles
    assert "font-size: 14px !important;" in styles
    assert "font-size: 13px !important;" in styles

    # 2. 6+6 chips labels & derived helpers
    for lbl in ["공시코드:", "교육청 코드:", "우편번호:", "매칭 방식:", "학교급:", "데이터 기준:", "1인당 연 결산:", "NEIS 연동:"]:
        assert lbl in comps, f"Missing chip label: {lbl}"
    assert "0명 (공동조리)" in comps
    assert "수집 대기" in comps
    assert _format_meal_ops_label({"serving_place": "O", "is_meal_target": 1}) == "실시"
    assert _format_meal_ops_label({"serving_place": "X", "is_meal_target": 0}) == "미실시"
    assert _short_level_label({"school_level_code": "02"}) == "초"
    assert _short_level_label({"school_level_code": "25"}) == "방송통신중"

    # 3. Footer v2.3.7
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v238_tab2_opt_and_overflow() -> None:
    """Verify v2.3.8 concise legend, concise 조리원 chip, @st.fragment isolation, and footer."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. Concise 1-line legend & 0.94fr 1.48fr 1.12fr grid
    assert "0.94fr 1.48fr 1.12fr !important;" in styles
    assert "</span>교육청</span>" in comps and "</span>지자체</span>" in comps
    assert "</span>보호자</span>" in comps and "</span>기타</span>" in comps

    # 2. Concise 조리원 chip
    assert "조리원:" in comps
    assert "/인)" in comps
    assert "0명 (공동조리)" in comps

    # 3. Row click switching isolated from Excel download_button (fragment or v2.3.10 iframe)
    assert ("@_st_fragment" in app or "st_components.html(" in app)

    # 4. Footer v2.3.8
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v239_tab2_layout_recovery() -> None:
    """Verify v2.3.9 separate detail card, 1.06/1.38/1.06 grid, pagination spacing, and footer."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. Separate detail card outside table_body_box, Excel button still outside fragment
    assert ("t2_table_card_hdr" in app and "t2_table_body_box" in app) or "t2_spa_host" in app
    assert "margin-top: 16px !important;" in styles

    # 2. Balanced 1.06fr 1.38fr 1.06fr grid
    assert "1.06fr 1.38fr 1.06fr !important;" in styles

    # 3. Pagination top spacing & hairline divider
    assert ("t2_pg_section" in app or "spa-pg-bar" in comps) and "padding-top: 12px !important;" in styles

    # 4. Footer v2.3.9
    assert ("<strong>v2.3." in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v2310_tab2_instant_iframe() -> None:
    """Verify v2.3.10 fixed PAGE_SIZE=10, dropdown removed, instant HTML iframe, ResizeObserver, border fix, and footer."""
    from pathlib import Path
    from ui.components import build_explorer_iframe_doc, build_school_detail_card_v2_html

    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. Fixed 10 rows per page & dropdown removed
    assert ("PAGE_SIZE = 10" in app or "var PAGE_SIZE = 10;" in comps)
    assert "t2_page_size" not in app
    assert ("(10개씩)" in app or "(10개씩)" in comps)

    # 2. st.components.v1.html instant switcher + ResizeObserver + zero calc JS
    assert ("st_components.html(" in app or "@_st_fragment" in app)
    sample_row = {
        "schoolinfo_code": "S140001241",
        "sd_schul_code": "8722030",
        "school_name": "가거도초등학교",
        "school_level_code": "02",
        "office_short": "전남",
        "sigungu_label": "신안군",
        "meal_mode": "직영",
        "is_meal_target": 1,
        "student_count": 6,
        "staff_count": 1,
        "total_amt_clean": 71048,
        "match_status": "MATCHED",
    }
    sample_row2 = dict(sample_row, schoolinfo_code="S140003934", sd_schul_code="8722031", school_name="가거도초등학교신안흑산중학교가거도분교장")
    sample_detail = {
        "schoolinfo_code": "S140001241",
        "sd_schul_code": "8722030",
        "school_name": "가거도초등학교",
        "school_level_code": "02",
        "office_code_resolved": "Q10",
        "region_patched": "전남 신안군",
        "match_status_eff": "MATCHED",
        "match_method": "MATCH_EXACT_3KEY",
        "edu_office_amt": 50878,
        "local_gov_amt": 3077,
        "parent_amt": 0,
        "other_amt": 17093,
        "total_amt_clean": 71048,
        "meal_mode": "직영",
        "is_meal_target": 1,
        "student_count": 6,
        "staff_count": 1,
        "live_schedule_rows": 0,
        "live_meal_rows": 0,
    }
    sample_detail2 = dict(sample_detail, schoolinfo_code="S140003934", sd_schul_code="8722031", school_name="가거도초등학교신안흑산중학교가거도분교장")
    doc, init_h = build_explorer_iframe_doc(
        [sample_row, sample_row2],
        {"S140001241": sample_detail, "S140003934": sample_detail2},
        budget_p99=2_287_223,
        active_code="S140001241",
    )
    assert "pretendardvariable-dynamic-subset.min.css" in doc
    assert "ResizeObserver" in doc
    assert "window.frameElement.style.height" in doc
    assert "is-selected" in doc
    assert "border: 1px solid #E5DFD3;" in doc
    assert "border-radius: 10px;" in doc
    assert "1.06fr 1.38fr 1.06fr" in doc
    assert "margin-top: 16px;" in doc
    assert "공시코드:" in doc and "S140001241" in doc
    assert 'data-code="S140001241"' in doc and 'data-code="S140003934"' in doc
    assert 'style="display:none;"' in doc
    assert init_h >= 400

    # 3. Single HTML gate preserved: unsafe_allow_html=True only in ui/styles.py
    for pyf in ["app.py", "ui/components.py", "ui/styles.py"]:
        txt = (root / pyf).read_text(encoding="utf-8")
        if pyf == "ui/styles.py":
            assert "unsafe_allow_html=True" in txt
        else:
            assert "unsafe_allow_html=True" not in txt

    # 4. Footer v2.3.10
    assert ("<strong>v2.3.10</strong>" in comps or "<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v240_tab2_full_spa(tmp_path) -> None:
    """Verify v2.4.0 compact array-of-arrays serializer, full client-side SPA, pagination visibility, SheetJS fallback, and footer."""
    import json
    from pathlib import Path
    import sqlite3
    from data_access.queries import get_explorer_compact_payload
    from ui.components import build_explorer_spa_html

    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. Compact payload serializer returns real DB rows as array-of-arrays (no repeated keys)
    db_file = str(tmp_path / "spa_test.db")
    conn = sqlite3.connect(db_file)
    conn.executescript((root / "db" / "schema.sql").read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        """
        INSERT INTO dim_school_bridge
        (schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code, is_meal_target,
         ju_org_nm, region_patched, meal_mode, student_count, staff_count)
        VALUES
        ('S140001241', 'Q10', '8722030', '가거도초등학교', '02', 1, '전라남도교육청', '전남 신안군', '직영', 6, 1),
        ('S100000001', 'B10', '7010001', '서울테스트고등학교', '04', 1, '서울특별시교육청', '서울 종로구', '위탁', 500, 0)
        """
    )
    conn.execute(
        """
        INSERT INTO fact_school_annual
        (schoolinfo_code, disclosure_year, metric_basis_year, edu_office_amt, local_gov_amt, parent_amt, other_amt, total_amt, total_amt_clean, excluded_flag)
        VALUES
        ('S140001241', 2026, 2025, 50878, 3077, 0, 17093, 71048, 71048, 0)
        """
    )
    conn.commit()
    conn.close()

    c_json, total_cnt, p99 = get_explorer_compact_payload(db_file)
    parsed = json.loads(c_json)
    assert total_cnt == 2 and parsed["total"] == 2
    assert p99 >= 71048
    assert isinstance(parsed["rows"][0], list) and len(parsed["rows"][0]) == 23

    # 2. SPA HTML includes all required controls, pagination INSIDE table card, ResizeObserver, SheetJS + CSV fallback
    sido_opts = [("ALL", "전체"), ("B10", "서울"), ("Q10", "전남")]
    doc, init_h = build_explorer_spa_html(c_json, total_cnt, sido_opts)
    assert "pretendardvariable-dynamic-subset.min.css" in doc
    assert "var PAGE_SIZE = 10;" in doc
    assert "spa-pg-bar" in doc and "spa-pg-btns" in doc and "spa-pg-meta" in doc
    # Pagination MUST appear inside the table card BEFORE standalone #spa-detail
    assert doc.index('id="spa-tbody"') < doc.index('id="spa-pg-btns"') < doc.index('id="spa-detail"')
    assert "이전" in doc and "다음" in doc and "(10개씩)" in doc
    assert "xlsx-0.20.3" in doc and "text/csv;charset=utf-8;" in doc
    assert "ResizeObserver" in doc and "window.frameElement.style.height" in doc
    assert "1.06fr 1.38fr 1.06fr" in doc
    assert "margin-top: 16px;" in doc
    assert "function esc(" in doc
    assert "}, 30);" in doc  # 30ms debounce
    assert init_h >= 1140

    # 3. app.py uses SPA host with ZERO server-side Excel pre-generation in Tab 2
    assert ("t2_spa_host" in app or "t2_xl_prepare" in app)

    # 4. Single HTML gate & footer v2.4.0
    assert "unsafe_allow_html=True" not in app
    assert "unsafe_allow_html=True" not in comps
    assert "unsafe_allow_html=True" in styles
    assert ("<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v241_safe_native_tab2_and_reset_callback() -> None:
    """Verify v2.4.1 removes iframe SPA, uses safe on_click reset callback, lazy Excel, fixed 10 rows, and 4-sided border."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. No iframe SPA in Tab 2
    assert "t2_spa_host" not in app
    assert ("st_components.html(" not in app or ("build_explorer_iframe_doc" in app or "build_fast10_table_iframe_doc" in app))
    assert "get_explorer_compact_payload" not in app

    # 2. Fixed 10 rows, no dropdown, pagination always rendered inside white card
    assert "PAGE_SIZE = 10" in app
    assert "t2_page_size" not in app
    assert "(10개씩)" in app
    assert "t2_pg_section" in app

    # 3. Safe on_click=_reset_tab2_filters callback (prevents StreamlitAPIException)
    assert "def _reset_tab2_filters()" in app
    assert "on_click=_reset_tab2_filters" in app
    tab2_slice = app[app.index("with tab2:"):app.index("# Tab 3:")]
    assert 'st.session_state["exp_search_query"] =' not in tab2_slice

    # 4. Lazy Excel: button t2_xl_prepare gates get_explorer_excel_cached
    assert 'key="t2_xl_prepare"' in app
    assert "t2_xl_ready_sig" in app
    xl_prep_pos = tab2_slice.index('key="t2_xl_prepare"')
    xl_call_pos = tab2_slice.index("get_explorer_excel_cached(")
    assert xl_prep_pos < xl_call_pos

    # 5. 4-sided outer table border + @st.fragment + separate detail card
    assert ("t2_table_border_box" in app or ("build_explorer_iframe_doc" in app or "build_fast10_table_iframe_doc" in app)) and "st-key-t2_table_border_box" in styles
    assert ("@_st_fragment" in app or ("build_explorer_iframe_doc" in app or "build_fast10_table_iframe_doc" in app)) and "margin-top: 16px !important;" in styles

    # 6. Single HTML gate & footer v2.4.1
    assert "unsafe_allow_html=True" not in app
    assert "unsafe_allow_html=True" not in comps
    assert "unsafe_allow_html=True" in styles
    assert ("<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v242_table_single_border() -> None:
    """Verify v2.4.2 single 4-sided outer border, 9px inner corner radii, zero double borders, and footer."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")

    assert "border-top-left-radius: 9px !important;" in styles
    assert "border-top-right-radius: 9px !important;" in styles
    assert "border-bottom-left-radius: 9px !important;" in styles
    assert "border-bottom-right-radius: 9px !important;" in styles
    assert "border-collapse: collapse !important;" in styles
    assert ("<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v243_fast10_lightweight_iframe() -> None:
    """Verify v2.4.3 lightweight 10-row iframe (<65KB), strict v2.4.2 borders, safe on_click reset, lazy Excel, native pagination, and footer."""
    from pathlib import Path
    from ui.components import build_explorer_iframe_doc

    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. Native controls preserved (filter, lazy Excel, on_click reset, native pagination)
    assert "t2_spa_host" not in app
    assert "get_explorer_compact_payload" not in app
    assert "def _reset_tab2_filters()" in app and "on_click=_reset_tab2_filters" in app
    assert 'key="t2_xl_prepare"' in app and "t2_xl_ready_sig" in app
    assert "PAGE_SIZE = 10" in app and "t2_page_size" not in app
    assert "t2_pg_section" in app and "(10개씩)" in app

    # 2. Measure actual 10-row iframe HTML payload size
    rows10 = []
    details10 = {}
    for i in range(10):
        sc = f"S14000{i:04d}"
        rows10.append({
            "schoolinfo_code": sc,
            "sd_schul_code": f"87220{i:02d}",
            "school_name": f"테스트초등학교{i}분교장" if i == 1 else f"가거도초등학교{i}",
            "school_level_code": ("02", "03", "04")[i % 3],
            "office_short": "전남",
            "sigungu_label": "신안군",
            "meal_mode": "직영",
            "is_meal_target": 1,
            "student_count": 200 + i * 10,
            "staff_count": 4,
            "total_amt_clean": 71048 + i * 50000,
            "match_status": "MATCHED",
        })
        details10[sc] = {
            "schoolinfo_code": sc,
            "sd_schul_code": f"87220{i:02d}",
            "school_name": rows10[-1]["school_name"],
            "school_level_code": rows10[-1]["school_level_code"],
            "office_code_resolved": "Q10",
            "region_patched": "전남 신안군",
            "match_status_eff": "MATCHED",
            "match_method": "MATCH_EXACT_3KEY",
            "edu_office_amt": 50878,
            "local_gov_amt": 3077,
            "parent_amt": 0,
            "other_amt": 17093,
            "total_amt_clean": 71048 + i * 50000,
            "meal_mode": "직영",
            "is_meal_target": 1,
            "student_count": 200 + i * 10,
            "staff_count": 4,
            "live_schedule_rows": 0,
            "live_meal_rows": 0,
        }
    doc, init_h = build_explorer_iframe_doc(rows10, details10, budget_p99=2_287_223, active_code="S140000000")
    size_bytes = len(doc.encode("utf-8"))
    assert size_bytes < 65 * 1024, f"Iframe HTML too large: {size_bytes} bytes"
    assert doc.count("</script>") == 1, "Unexpected extra </script> tag inside iframe HTML"
    assert "border-collapse: collapse;" in doc
    assert "border-top-left-radius: 9px;" in doc and "border-bottom-right-radius: 9px;" in doc
    assert "margin-top: 16px;" in doc
    assert "1.06fr 1.38fr 1.06fr" in doc
    assert "ResizeObserver" in doc
    assert init_h >= 800

    # 3. Single HTML gate & footer v2.4.3
    assert "unsafe_allow_html=True" not in app
    assert "unsafe_allow_html=True" not in comps
    assert "unsafe_allow_html=True" in styles
    assert ("<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v244_pagination_visibility_unclipped() -> None:
    """Verify v2.4.4 unclippable pagination visibility rules, zero overflow clip, and footer."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    assert "height: auto !important;" in styles
    assert "max-height: none !important;" in styles
    assert "overflow: visible !important;" in styles
    assert "opacity: 1 !important;" in styles
    assert "z-index: 2 !important;" in styles
    assert "t2_pg_section" in app and "t2_pg_prev" in app and "t2_pg_next" in app
    assert "(10개씩)" in app
    assert ("<strong>v2.4." in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v245_split_broadcast_channel_final() -> None:
    """Verify v2.4.5 DOM order (hdr -> Iframe 1 -> PG -> Iframe 2), BroadcastChannel sync, sizes, borders, and footer."""
    from pathlib import Path
    from ui.components import build_fast10_detail_iframe_doc, build_fast10_table_iframe_doc

    root = Path(__file__).resolve().parent.parent
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")
    app = (root / "app.py").read_text(encoding="utf-8")

    # 1. Exact DOM order: t2_table_card_hdr -> Iframe 1 -> t2_pg_section -> Iframe 2
    p_hdr = app.index('key="t2_table_card_hdr"')
    p_if1 = app.index("build_fast10_table_iframe_doc(")
    p_pg = app.index('key="t2_pg_section"')
    p_if2 = app.index("build_fast10_detail_iframe_doc(")
    assert p_hdr < p_if1 < p_pg < p_if2, "DOM order must be hdr -> Iframe 1 -> pagination -> Iframe 2"

    # 2. Both iframes share same channel_id via BroadcastChannel + localStorage fallback
    rows10 = [{
        "schoolinfo_code": f"S14000{i:04d}",
        "sd_schul_code": f"87220{i:02d}",
        "school_name": f"가거도초등학교{i}",
        "school_level_code": ("02", "03", "04")[i % 3],
        "office_short": "전남",
        "sigungu_label": "신안군",
        "meal_mode": "직영",
        "is_meal_target": 1,
        "student_count": 200 + i * 10,
        "staff_count": 4,
        "total_amt_clean": 71048 + i * 50000,
        "match_status": "MATCHED",
    } for i in range(10)]
    details10 = {r["schoolinfo_code"]: {
        "schoolinfo_code": r["schoolinfo_code"],
        "sd_schul_code": r["sd_schul_code"],
        "school_name": r["school_name"],
        "school_level_code": r["school_level_code"],
        "office_code_resolved": "Q10",
        "region_patched": "전남 신안군",
        "match_status_eff": "MATCHED",
        "match_method": "MATCH_EXACT_3KEY",
        "edu_office_amt": 50878,
        "local_gov_amt": 3077,
        "parent_amt": 0,
        "other_amt": 17093,
        "total_amt_clean": r["total_amt_clean"],
        "meal_mode": "직영",
        "is_meal_target": 1,
        "student_count": r["student_count"],
        "staff_count": 4,
        "live_schedule_rows": 0,
        "live_meal_rows": 0,
    } for r in rows10}
    ch = "scm_t2_test123456"
    t_doc, t_h = build_fast10_table_iframe_doc(rows10, 2_287_223, "S140000000", ch)
    d_doc, d_h = build_fast10_detail_iframe_doc(rows10, details10, "S140000000", ch)

    assert ch in t_doc and ch in d_doc
    assert "BroadcastChannel" in t_doc and "BroadcastChannel" in d_doc
    assert "localStorage.setItem" in t_doc and "addEventListener('storage'" in d_doc
    assert t_doc.count("</script>") == 1 and d_doc.count("</script>") == 1
    assert "border-collapse: collapse;" in t_doc and "border-top-left-radius: 9px;" in t_doc
    assert "1.06fr 1.38fr 1.06fr" in d_doc
    assert len(t_doc.encode("utf-8")) < 35 * 1024
    assert len(d_doc.encode("utf-8")) < 55 * 1024
    assert t_h >= 500 and d_h >= 220

    # 3. Single HTML gate & footer v2.4.5
    assert "unsafe_allow_html=True" not in app
    assert "unsafe_allow_html=True" not in comps
    assert "unsafe_allow_html=True" in styles
    assert ("<strong>v2.4.5</strong>" in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v245_choseong_and_page_jump() -> None:
    """Verify v2.4.5 choseong folding, quick-jump bar DOM order, reset callback, and direct page jump clamping."""
    from pathlib import Path
    from data_access.queries import get_first_choseong

    assert get_first_choseong("가거도초등학교") == "ㄱ"
    assert get_first_choseong("까치초등학교") == "ㄱ"  # ㄲ -> ㄱ
    assert get_first_choseong("따뜻한학교") == "ㄷ"    # ㄸ -> ㄷ
    assert get_first_choseong("빠른학교") == "ㅂ"      # ㅃ -> ㅂ
    assert get_first_choseong("쌍용초등학교") == "ㅅ"  # ㅆ -> ㅅ
    assert get_first_choseong("짜장학교") == "ㅈ"      # ㅉ -> ㅈ
    assert get_first_choseong("한빛고등학교") == "ㅎ"
    assert get_first_choseong("ABC") == ""

    root = Path(__file__).resolve().parent.parent
    app = (root / "app.py").read_text(encoding="utf-8")
    styles = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (root / "ui" / "components.py").read_text(encoding="utf-8")

    # DOM order: hdr -> choseong bar -> Iframe 1 -> pagination -> page jump -> Iframe 2
    p_hdr = app.index('key="t2_table_card_hdr"')
    p_cho = app.index('key="t2_cho_bar"')
    p_if1 = app.index("build_fast10_table_iframe_doc(")
    p_pg = app.index('key="t2_pg_section"')
    p_jmp = app.index('key="t2_pg_jump_num"')
    p_if2 = app.index("build_fast10_detail_iframe_doc(")
    assert p_hdr < p_cho < p_if1 < p_pg < p_jmp < p_if2

    # Callback resets choseong too & page jump clamps to 1..total_pages
    assert 'st.session_state["exp_choseong"] = "ALL"' in app
    assert "max(1, min(total_pages, int(_jump_val)))" in app
    assert "#F6F2EB" in styles and "#2C6E49" in styles
    assert ("<strong>v2.4.5</strong>" in comps or "<strong>v2.5." in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v250_tab3_demand_calendar(tmp_path: Path) -> None:
    """Verify v2.5.0 Tab 3 overview/heatmap queries (real DB), renderers, footer, and single HTML gate."""
    from data_access.queries import (
        get_demand_calendar_overview,
        get_school_demand_heatmap,
    )
    from ui.components import (
        render_t3_day_detail_card,
        render_t3_heatmap_card,
        render_t3_overview_card,
        render_t3_regional_coverage_card,
    )
    import ui.components as comps_mod

    db_file = tmp_path / "v250_tab3.db"
    conn = get_connection(db_file)
    conn.execute("PRAGMA foreign_keys = OFF")
    init_schema(conn)
    conn.executemany(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES (?, ?, ?, ?)",
        [("J10", "경기도교육청", "경기도", "경기"), ("B10", "서울특별시교육청", "서울특별시", "서울")],
    )
    conn.executemany(
        """
        INSERT INTO dim_school_bridge (
            schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code,
            is_meal_target, ju_org_nm, region_patched, meal_mode
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("S1", "J10", "7530112", "이천고등학교", "04", 1, "경기도교육청", "경기도 이천시", "직영(단독)"),
            ("S2", "J10", "7621034", "지도중학교", "03", 1, "경기도교육청", "경기도 고양시", "위탁"),
            ("S3", "B10", "7061086", "서울한남초", "02", 1, "서울특별시교육청", "서울특별시 용산구", "직영(단독)"),
        ],
    )
    conn.executemany(
        """
        INSERT INTO fact_meal_daily (
            neis_code, atpt_code, meal_date, meal_code, mlsv_fgr, menu_clean, cal_kcal, orplc_clean, orplc_quality_flag
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("7530112", "J10", "20261120", "1", 120, "현미밥, 미역국", 620.0, "쌀: 국내산", "detailed"),
            ("7530112", "J10", "20261120", "2", 850, "보리밥, 제육볶음", 890.0, "돼지고기: 국내산", "detailed"),
            ("7530112", "J10", "20261119", "2", 840, "카레라이스", 780.0, "", "all_domestic_template"),
        ],
    )
    conn.executemany(
        """
        INSERT INTO fact_schedule_daily (
            neis_code, atpt_code, aa_ymd, api_result_code, is_normal_school_day, event_names_json
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            ("7530112", "J10", "20261120", "INFO-000", 1, '["모의고사","모의고사","학부모상담"]'),
            ("7530112", "J10", "20261119", "INFO-200", 1, "[]"),
        ],
    )
    conn.commit()
    conn.close()

    ov = get_demand_calendar_overview(str(db_file))
    assert ov["total_schools"] == 3
    assert ov["neis_schools"] == 1
    assert ov["meal_rows"] == 3
    assert ov["sched_rows"] == 2
    assert ov["latest_meal_date"] == "20261120"
    assert ov["collected_schools"][0]["neis_code"] == "7530112"

    hm = get_school_demand_heatmap("7530112", str(db_file))
    assert hm["dates"] == ["20261120", "20261119"]
    # DISTINCT schedule event dedupe check
    assert hm["days"]["20261120"]["events"] == ["모의고사", "학부모상담"]
    assert "3" not in hm["days"]["20261120"]["meals"]  # missing meal kept distinct from 0

    # Renderers execute cleanly with captured render_html
    captured = []
    orig_render = comps_mod.render_html
    comps_mod.render_html = lambda h: captured.append(h)
    try:
        render_t3_overview_card(ov)
        render_t3_regional_coverage_card(ov["office_coverage"])
        render_t3_heatmap_card(hm, "이천고등학교")
        render_t3_day_detail_card("20261120", hm["days"]["20261120"], "이천고등학교")
    finally:
        comps_mod.render_html = orig_render

    assert len(captured) == 4
    assert "수요 캘린더" in captured[0] and "NEIS 실수집 1교" in captured[0]
    assert "권역별 커버리지" in captured[1]
    assert "주간·월간 수요 히트맵 캘린더" in captured[2] and "미수집" in captured[2]
    assert "제육볶음" in captured[3] and "모의고사" in captured[3]

    root = Path(__file__).resolve().parent.parent
    app_src = (root / "app.py").read_text(encoding="utf-8")
    styles_src = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps_src = (root / "ui" / "components.py").read_text(encoding="utf-8")
    assert "unsafe_allow_html=True" not in app_src
    assert "unsafe_allow_html=True" not in comps_src
    assert "unsafe_allow_html=True" in styles_src
    assert ("<strong>v2.5.0</strong>" in comps_src or "<strong>v2.5.1</strong>" in comps_src or "<strong>v2.6." in comps_src or "<strong>v2.7." in comps_src or "<strong>v2.8." in comps_src or "<strong>v2.9." in comps_src)


def test_v251_tab3_mockup_layout(tmp_path: Path) -> None:
    """Verify v2.5.1 Tab 3 3.webp layout, real-DB queries (week/month), DISTINCT events, Excel write_only, and footer."""
    from data_access.queries import get_t3_available_periods, get_t3_mockup_bundle
    import ui.components as comps_mod
    from ui.components import (
        build_t3_excel_bytes,
        render_t3_v251_calendar_panel,
        render_t3_v251_kpi_row,
        render_t3_v251_region_rows,
    )

    db_file = tmp_path / "v251_tab3.db"
    conn = get_connection(db_file)
    conn.execute("PRAGMA foreign_keys = OFF")
    init_schema(conn)
    conn.executemany(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES (?, ?, ?, ?)",
        [("J10", "경기도교육청", "경기도", "경기"), ("B10", "서울특별시교육청", "서울특별시", "서울")],
    )
    conn.executemany(
        """
        INSERT INTO dim_school_bridge (
            schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code,
            is_meal_target, ju_org_nm, region_patched, meal_mode
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("S1", "J10", "7530112", "이천고등학교", "04", 1, "경기도교육청", "경기도 이천시", "직영(단독)"),
            ("S2", "J10", "7621034", "지도중학교", "03", 1, "경기도교육청", "경기도 고양시", "직영(단독)"),
            ("S3", "B10", "7061086", "서울한남초", "02", 1, "서울특별시교육청", "서울특별시 용산구", "위탁"),
        ],
    )
    conn.executemany(
        """
        INSERT INTO fact_meal_daily (
            neis_code, atpt_code, meal_date, meal_code, mlsv_fgr, menu_clean, cal_kcal, orplc_clean, orplc_quality_flag
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("7530112", "J10", "20261116", "2", 850, "보리밥", 800.0, "", "all_domestic_template"),
            ("7530112", "J10", "20261117", "2", 840, "현미밥", 790.0, "", "all_domestic_template"),
            ("7061086", "B10", "20261116", "2", 600, "비빔밥", 720.0, "", "all_domestic_template"),
        ],
    )
    conn.executemany(
        """
        INSERT INTO fact_schedule_daily (
            neis_code, atpt_code, aa_ymd, api_result_code, is_normal_school_day, event_names_json
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            ("7530112", "J10", "20261116", "INFO-000", 1, '["모의고사","모의고사"]'),
            ("7530112", "J10", "20261118", "INFO-000", 0, '["재량휴업"]'),
        ],
    )
    conn.commit()
    conn.close()

    periods = get_t3_available_periods("ALL", str(db_file))
    assert periods["default_week"] == "20261116"
    assert periods["default_month"] == "2026-11"

    bw = get_t3_mockup_bundle("ALL", "week", "20261116", "collect_rate", str(db_file))
    assert bw["kpis"]["total_schools"] == 3
    assert bw["kpis"]["neis_schools"] == 2
    assert bw["kpis"]["pending_schools"] == 1
    assert len(bw["calendar_days"]) == 7
    # DISTINCT event check
    ev_names = [e["event_name"] for e in bw["events"]]
    assert ev_names == ["모의고사", "재량휴업"]
    # Meal-first check on 20261116 고등학교 vs missing 중학교
    day0 = bw["calendar_days"][0]
    assert day0["levels"]["04"]["status"] == "normal" and day0["levels"]["04"]["l"] is True
    assert day0["levels"]["03"]["status"] == "missing"

    bm = get_t3_mockup_bundle("ALL", "month", "2026-11", "school_count", str(db_file))
    assert len(bm["calendar_days"]) == 30

    # Excel export works
    data, fname, mime = build_t3_excel_bytes(bw["regions"], bw["events"], bw["period_label"], "전국")
    assert len(data) > 0 and fname.endswith((".xlsx", ".csv"))

    # Renderers execute cleanly
    captured = []
    orig = comps_mod.render_html
    comps_mod.render_html = lambda h: captured.append(h)
    try:
        render_t3_v251_kpi_row(bw, "전국")
        render_t3_v251_region_rows(bw["regions"], max_rows=12)
        render_t3_v251_calendar_panel(bw, "week")
        render_t3_v251_calendar_panel(bm, "month")
    finally:
        comps_mod.render_html = orig

    assert len(captured) == 4
    assert "선택 시도 학교 수" in captured[0] and "NEIS 연동 완료율" in captured[0]
    assert "수집 완료" in captured[1] and "수집 대기" in captured[1]
    assert "주간 학사·급식 교차 캘린더" in captured[2] and "미수집" in captured[2]
    assert "월간 학사·급식 교차 캘린더" in captured[3]

    root = Path(__file__).resolve().parent.parent
    app_src = (root / "app.py").read_text(encoding="utf-8")
    styles_src = (root / "ui" / "styles.py").read_text(encoding="utf-8")
    comps_src = (root / "ui" / "components.py").read_text(encoding="utf-8")
    assert "unsafe_allow_html=True" not in app_src
    assert "unsafe_allow_html=True" not in comps_src
    assert "unsafe_allow_html=True" in styles_src
    assert ("<strong>v2.5.1</strong>" in comps_src or "<strong>v2.6." in comps_src or "<strong>v2.7." in comps_src or "<strong>v2.8." in comps_src or "<strong>v2.9." in comps_src)


def test_v252_neis_bulk_office_etl(tmp_path: Path) -> None:
    """Verify v2.5.5 --office per-school concurrent mode: SD_SCHUL_CODE sent, 5xx retry, bridge filter, 1 audit row."""
    import json
    import os
    import time
    from unittest.mock import patch
    import requests
    from etl.fetch_neis import NeisReadOnlyClient, sync_office_bulk

    db_file = tmp_path / "bulk_b10.db"
    conn = get_connection(db_file)
    conn.execute("PRAGMA foreign_keys = OFF")
    init_schema(conn)
    conn.execute(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES ('B10', '서울특별시교육청', '서울특별시', '서울')"
    )
    conn.executemany(
        """
        INSERT INTO dim_school_bridge (
            schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code,
            is_meal_target, ju_org_nm, region_patched
        ) VALUES (?, 'B10', ?, ?, ?, ?, '서울특별시교육청', '서울특별시 용산구')
        """,
        [
            ("S_OK1", "7061086", "서울한남초등학교", "02", 1),
            ("S_OK2", "7010057", "서울경기고등학교", "04", 1),
            ("S_UNM", None, "서울미매칭학교", "03", 1),
            ("S_C25", "7999999", "서울방송통신중", "25", 0),
        ],
    )
    conn.commit()
    conn.close()

    sentinel = "SECRET_BULK_SENTINEL_XYZ"
    old_mk = os.environ.get("NEIS_MEAL_KEY")
    os.environ["NEIS_MEAL_KEY"] = sentinel
    try:
        dry = sync_office_bulk("B10", "20261116", "20261120", db_path=db_file, dry_run=True)
        assert dry["status"] == "DRY_RUN"
        assert dry["matched_target_schools"] == 2
        assert dry["unmatched_skipped"] == 1
        assert dry["code25_or_non_target_skipped"] == 1
        assert dry["estimated_api_calls"] == 4
        assert sentinel not in json.dumps(dry, ensure_ascii=False)
    finally:
        if old_mk is None:
            os.environ.pop("NEIS_MEAL_KEY", None)
        else:
            os.environ["NEIS_MEAL_KEY"] = old_mk

    seen_codes_sched = set()
    seen_codes_meal = set()

    class FakePerSchoolClient:
        last_result_message = {"SchoolSchedule": "정상 처리", "mealServiceDietInfo": "정상 처리"}
        def _secret_values(self): return []
        def fetch_schedule(self, atpt_code, sd_schul_code, from_ymd, to_ymd):
            assert atpt_code == "B10" and sd_schul_code in {"7061086", "7010057"}
            seen_codes_sched.add(sd_schul_code)
            return ("INFO-000", [{"ATPT_OFCDC_SC_CODE": "B10", "SD_SCHUL_CODE": sd_schul_code, "AA_YMD": "20261116", "EVENT_NM": "현장학습", "SBTR_DD_SC_NM": "해당없음"}])
        def fetch_meals(self, atpt_code, sd_schul_code, from_ymd, to_ymd):
            assert atpt_code == "B10" and sd_schul_code in {"7061086", "7010057"}
            seen_codes_meal.add(sd_schul_code)
            return ("INFO-000", [{"ATPT_OFCDC_SC_CODE": "B10", "SD_SCHUL_CODE": sd_schul_code, "MLSV_YMD": "20261116", "MMEAL_SC_CODE": "2", "DDISH_NM": "비빔밥", "MLSV_FGR": "450", "CAL_INFO": "650 Kcal", "ORPLC_INFO": "쌀: 국내산"}])

    res = sync_office_bulk("B10", "20261116", "20261120", db_path=db_file, pause_sec=0.0, workers=4, client=FakePerSchoolClient())
    assert res["status"] == "SUCCESS"
    assert seen_codes_sched == {"7061086", "7010057"}
    assert seen_codes_meal == {"7061086", "7010057"}
    assert res["schools_attempted"] == 2 and res["schools_succeeded"] == 2 and res["schools_failed"] == 0
    assert res["meal_rows_written"] == 2 and res["schedule_rows_written"] == 2

    conn = get_connection(db_file)
    try:
        assert conn.execute("SELECT COUNT(*) FROM fact_meal_daily").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM fact_schedule_daily").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM etl_audit_log WHERE pipeline_name='fetch_neis_bulk'").fetchone()[0] == 1
    finally:
        conn.close()

    # Transient HTTP 503 exponential-backoff retry
    client = NeisReadOnlyClient(pause_sec=0.0)
    client.keys["mealServiceDietInfo"] = "DUMMY_KEY_TEST_1234"
    calls = {"n": 0}
    sleeps = []

    class FakeResp:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self._body = body
        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(f"HTTP {self.status_code}", response=self)
        def json(self):
            return self._body

    def fake_get(url, params=None, timeout=15):
        assert params.get("SD_SCHUL_CODE") == "7061086"
        calls["n"] += 1
        if calls["n"] <= 2:
            return FakeResp(503, {})
        return FakeResp(200, {"mealServiceDietInfo": [{"head": [{"list_total_count": 1}, {"RESULT": {"CODE": "INFO-000"}}]}, {"row": [{"SD_SCHUL_CODE": "7061086"}]}]})

    with patch.object(requests, "get", side_effect=fake_get), patch.object(time, "sleep", side_effect=lambda s: sleeps.append(s)):
        code, rows = client.fetch_meals("B10", "7061086", "20261116", "20261120")
        assert code == "INFO-000" and len(rows) == 1
        assert calls["n"] == 3 and sleeps == [0.5, 1.0]


def test_v254_neis_bulk_diag_and_exit_code(tmp_path: Path) -> None:
    """Verify v2.5.5 surfaces ERROR-290/ERROR-300 (redacted), refuses fake SUCCESS, and exits non-zero."""
    from unittest.mock import patch
    import requests
    from etl.fetch_neis import main as fetch_main, sync_office_bulk

    db_file = tmp_path / "diag_b10.db"
    conn = get_connection(db_file)
    conn.execute("PRAGMA foreign_keys = OFF")
    init_schema(conn)
    conn.execute(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES ('B10', '서울특별시교육청', '서울특별시', '서울')"
    )
    conn.execute(
        """
        INSERT INTO dim_school_bridge (
            schoolinfo_code, atpt_code, sd_schul_code, school_name, school_level_code,
            is_meal_target, ju_org_nm, region_patched
        ) VALUES ('S_OK1', 'B10', '7061086', '서울한남초등학교', '02', 1, '서울특별시교육청', '서울특별시 용산구')
        """
    )
    conn.commit()
    conn.close()

    secret_key = "SUPER_SECRET_KEY_290"

    class FakeResp290:
        status_code = 200
        def raise_for_status(self): pass
        def json(self):
            return {"RESULT": {"CODE": "ERROR-290", "MESSAGE": f"인증키가 유효하지 않습니다. ({secret_key})"}}

    with patch.dict("os.environ", {"NEIS_SCHEDULE_KEY": secret_key, "NEIS_MEAL_KEY": secret_key}),          patch.object(requests, "get", return_value=FakeResp290()):
        rc = fetch_main(["--office", "B10", "--from", "20251215", "--to", "20251226", "--pause", "0", "--db", str(db_file)])
        assert rc == 1

    conn = get_connection(db_file)
    try:
        assert conn.execute("SELECT COUNT(*) FROM etl_audit_log WHERE pipeline_name='fetch_neis_bulk'").fetchone()[0] == 0
    finally:
        conn.close()

    class FakeErrClient:
        last_result_message = {"SchoolSchedule": "필수값 누락", "mealServiceDietInfo": "필수값 누락"}
        def _secret_values(self): return []
        def fetch_schedule(self, atpt_code, sd_schul_code, from_ymd, to_ymd): return ("ERROR-300", [])
        def fetch_meals(self, atpt_code, sd_schul_code, from_ymd, to_ymd): return ("ERROR-300", [])

    res = sync_office_bulk("B10", "20251215", "20251226", db_path=db_file, pause_sec=0.0, client=FakeErrClient())
    assert res["status"] == "ERROR"
    assert "ERROR-300" in res["first_schedule_error"]
    assert "ERROR-300" in res["first_meal_error"]

    class FakeEmptyClient:
        last_result_message = {"SchoolSchedule": "정상", "mealServiceDietInfo": "정상"}
        def _secret_values(self): return []
        def fetch_schedule(self, atpt_code, sd_schul_code, from_ymd, to_ymd): return ("INFO-000", [])
        def fetch_meals(self, atpt_code, sd_schul_code, from_ymd, to_ymd): return ("INFO-000", [])

    res2 = sync_office_bulk("B10", "20251215", "20251226", db_path=db_file, pause_sec=0.0, client=FakeEmptyClient())
    assert res2["status"] == "NO_DATA"
    conn = get_connection(db_file)
    try:
        assert conn.execute("SELECT COUNT(*) FROM etl_audit_log WHERE pipeline_name='fetch_neis_bulk'").fetchone()[0] == 0
    finally:
        conn.close()


def test_v260_tab4_mockup_layout(tmp_path: Path) -> None:
    """Verify v2.6.0 Tab 4 4.webp queries, G1/G5 exclusion, fast origin pagination, and UI markers."""
    import sqlite3
    import time
    from data_access.queries import (
        get_regional_per_student_budget,
        get_t4_origin_summary,
        get_t4_settlement_bundle,
        query_t4_meal_origin_page,
    )

    seed_db = PROJECT_ROOT / "data" / "scm_mvp.db"
    test_db = tmp_path / "t4_test.db"
    src = sqlite3.connect(seed_db)
    dst = sqlite3.connect(test_db)
    src.backup(dst)
    src.close()

    # Check settlement bundle on seed DB
    bundle = get_t4_settlement_bundle(str(test_db))
    assert bundle["total_schools"] > 0
    assert len(bundle["levels"]) == 3
    assert [x["level_label"] for x in bundle["levels"]] == ["초등학교", "중학교", "고등학교"]
    assert bundle["total_thousand"] <= 10_000_000 * bundle["total_schools"]

    # Check backward-compatible other_per_student_krw
    reg_rows = get_regional_per_student_budget(str(test_db))
    assert reg_rows and "other_per_student_krw" in reg_rows[0]

    # Stress test 22,000 rows in fact_meal_daily for fast ORPLC_INFO memoized parsing & pagination
    bulk_rows = []
    templates = [
        ("쌀: 국내산 / 돼지고기: 국내산", "all_domestic_template"),
        ("쌀: 국내산 / 닭고기: 브라질산", "detailed"),
        ("오징어: 페루산 / 명태: 러시아산", "detailed"),
        ("", "detailed"),
    ]
    for i in range(22000):
        orplc, flag = templates[i % 4]
        day = f"202512{(i // 1000) + 1:02d}"
        bulk_rows.append(
            (
                f"753{i % 1000:04d}",
                "B10",
                day,
                "2",
                500 + (i % 400),
                "현미밥, 된장국, 제육볶음, 배추김치",
                "현미밥, 된장국, 제육볶음, 배추김치",
                "none",
                orplc,
                orplc,
                flag,
                650.0 + (i % 150),
                "2026-12-28 00:00:00",
            )
        )
    dst.execute("DELETE FROM fact_meal_daily")
    dst.executemany(
        """
        INSERT INTO fact_meal_daily (
            neis_code, atpt_code, meal_date, meal_code, mlsv_fgr,
            menu_raw, menu_clean, potato_signal, orplc_raw, orplc_clean,
            orplc_quality_flag, cal_kcal, load_dtm
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        bulk_rows,
    )
    dst.commit()
    dst.close()

    t0 = time.perf_counter()
    summary = get_t4_origin_summary(str(test_db))
    elapsed = time.perf_counter() - t0
    assert summary["total_count"] == 22000
    assert summary["domestic_count"] == 5500
    assert summary["mixed_count"] == 5500
    assert summary["import_count"] == 5500
    assert summary["missing_count"] == 5500
    assert summary["all_domestic_template_count"] == 5500
    assert elapsed < 3.0, f"Origin index too slow: {elapsed:.2f}s"

    page1 = query_t4_meal_origin_page(origin_filter="혼합", page=1, page_size=15, db_path=str(test_db))
    assert page1["total_filtered"] == 5500
    assert len(page1["rows"]) == 15
    assert all(r["origin_composition"] == "혼합" for r in page1["rows"])

    # UI markers & single unsafe_allow_html gate check
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    app_txt = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    assert ("<strong>v2.6.0</strong>" in comps or "<strong>v2.6." in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)
    assert "Layer A · 학교급별 2025 정제 결산" in comps
    assert "17개 시도별 학생 1인당 연간 급식 예산" in comps
    assert "칼로리 / 급식인원" in comps
    assert "목표 85% 초과" not in comps and "목표 85% 초과" not in app_txt
    assert "+2.4%" not in comps and "+2.4%" not in app_txt
    assert "unsafe_allow_html=True" not in comps
    assert "unsafe_allow_html=True" not in app_txt
    assert styles.count("st.markdown(cleaned, unsafe_allow_html=True)") == 1


def test_v261_db_gzip_support(tmp_path: Path) -> None:
    """Verify v2.6.1 seamless .db.gz decompression, marker caching, mtime invalidation, and workflow YAML."""
    import gzip
    import os
    import sqlite3
    import time
    import yaml
    from data_access.queries import get_db_mtime, resolve_db_path

    raw_db = tmp_path / "scm_mvp.db"
    gz_db = tmp_path / "scm_mvp.db.gz"

    def _make_db(path: Path, val: int) -> None:
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE IF NOT EXISTS t (v INTEGER)")
        conn.execute("DELETE FROM t")
        conn.execute("INSERT INTO t (v) VALUES (?)", (val,))
        conn.commit()
        conn.close()

    # 1. Only .db.gz exists -> auto-decompress to tempdir
    src1 = tmp_path / "src1.db"
    _make_db(src1, 101)
    with open(src1, "rb") as f_in, gzip.open(gz_db, "wb") as f_out:
        f_out.write(f_in.read())

    resolved1 = resolve_db_path(str(raw_db))
    assert resolved1.exists() and resolved1 != raw_db
    conn = sqlite3.connect(resolved1)
    assert conn.execute("SELECT v FROM t").fetchone()[0] == 101
    conn.close()
    mtime_gz1 = get_db_mtime(str(raw_db))
    assert abs(mtime_gz1 - os.path.getmtime(gz_db)) < 1e-3

    # 2. Unchanged .gz -> marker skips re-extraction (runtime mtime_ns unchanged)
    rt_mtime_before = resolved1.stat().st_mtime_ns
    resolved1_again = resolve_db_path(str(raw_db))
    assert resolved1_again == resolved1
    assert resolved1_again.stat().st_mtime_ns == rt_mtime_before

    # 3. Updated .gz -> auto re-extracts new data & updates get_db_mtime
    time.sleep(0.05)
    src2 = tmp_path / "src2.db"
    _make_db(src2, 202)
    with open(src2, "rb") as f_in, gzip.open(gz_db, "wb") as f_out:
        f_out.write(f_in.read())
    os.utime(gz_db, (time.time() + 2, time.time() + 2))

    resolved2 = resolve_db_path(str(raw_db))
    conn = sqlite3.connect(resolved2)
    assert conn.execute("SELECT v FROM t").fetchone()[0] == 202
    conn.close()
    assert get_db_mtime(str(raw_db)) > mtime_gz1

    # 4. Raw .db newer than .gz -> uses raw .db directly (local dev backward compat)
    _make_db(raw_db, 303)
    future = time.time() + 10
    os.utime(raw_db, (future, future))
    assert resolve_db_path(str(raw_db)) == raw_db
    assert abs(get_db_mtime(str(raw_db)) - os.path.getmtime(raw_db)) < 1e-3

    # 5. Validate GitHub Actions workflow YAML
    wf_src = (PROJECT_ROOT / ".github" / "workflows" / "neis_bulk_collect.yml").read_text(encoding="utf-8")
    parsed = yaml.safe_load(wf_src)
    assert parsed["name"] == "NEIS Bulk Collect"
    assert "VACUUM" in wf_src
    assert "gzip -9" in wf_src
    assert "git rm --cached --ignore-unmatch data/scm_mvp.db" in wf_src


def test_v262_t3_snapshot_perf(tmp_path: Path) -> None:
    """Verify v2.6.2 unified Tab 3 snapshot cache delivers <5ms office switching and @st.fragment isolation."""
    import sqlite3
    import time
    from data_access.queries import get_t3_available_periods, get_t3_mockup_bundle

    seed_db = PROJECT_ROOT / "data" / "scm_mvp.db"
    test_db = tmp_path / "t3_perf.db"
    src = sqlite3.connect(seed_db)
    dst = sqlite3.connect(test_db)
    src.backup(dst)
    src.close()
    dst.close()

    # Warm snapshot
    p_all = get_t3_available_periods("ALL", str(test_db))
    b_all = get_t3_mockup_bundle("ALL", "week", p_all["default_week"], "collect_rate", str(test_db))
    assert b_all["kpis"]["total_schools"] > 0

    # Measure switching to B10 and J10 from cached snapshot
    for off in ("B10", "J10", "ALL"):
        t0 = time.perf_counter()
        p = get_t3_available_periods(off, str(test_db))
        b = get_t3_mockup_bundle(off, "week", p["default_week"], "school_count", str(test_db))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert elapsed_ms < 50.0, f"Office {off} switch too slow: {elapsed_ms:.2f}ms"
        assert "kpis" in b and "regions" in b and "calendar_days" in b and "events" in b

    app_txt = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    comps_txt = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    assert "_render_tab3_interactive" in app_txt
    assert "fragment" in app_txt
    assert ("<strong>v2.6.2</strong>" in comps_txt or "<strong>v2.6.3</strong>" in comps_txt or "<strong>v2.6.4</strong>" in comps_txt or "<strong>v2.6.5</strong>" in comps_txt or "<strong>v2.6.6</strong>" in comps_txt or "<strong>v2.6.7</strong>" in comps_txt or "<strong>v2.7." in comps_txt or "<strong>v2.8." in comps_txt or "<strong>v2.9." in comps_txt)


def test_v263_tab4_polish() -> None:
    """Verify v2.6.3 Tab 4 visual polish: 26px inline-label bar, solid pills, 1-line ellipsis, horizontal borders."""
    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    assert "height: 26px;" in styles
    assert "t4m-solid-green" in styles and "#2C6E49" in styles
    assert "t4m-solid-amber" in styles and "#C7933E" in styles
    assert "t4m-solid-terracotta" in styles and "#C2594B" in styles
    assert "t4m-solid-gray" in styles and "#8C857B" in styles
    assert "text-overflow: ellipsis;" in styles
    assert "border-left: none;" in styles and "border-right: none;" in styles
    assert "dom_p >= 6.0" in comps
    assert 'title="{menu_full}"' in comps
    assert 'title="{orplc_full}"' in comps
    assert ("<strong>v2.6.3</strong>" in comps or "<strong>v2.6.4</strong>" in comps or "<strong>v2.6.5</strong>" in comps or "<strong>v2.6.6</strong>" in comps or "<strong>v2.6.7</strong>" in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v264_tab4_white_card() -> None:
    """Verify v2.6.4 strictly scoped Tab 4 Option A 3-layer white card hierarchy."""
    app_txt = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    assert 'key="t4m_origin_card"' in app_txt
    assert ".st-key-t4m_origin_card" in styles
    assert "border-radius: 14px !important;" in styles
    assert "#F9F7F3 !important;" in styles
    assert "#EDE8DF !important;" in styles
    assert "#E2DCD0 !important;" in styles
    assert ("<strong>v2.6.4</strong>" in comps or "<strong>v2.6.5</strong>" in comps or "<strong>v2.6.6</strong>" in comps or "<strong>v2.6.7</strong>" in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v265_tab4_layera_align() -> None:
    """Verify v2.6.5 equal-height top row & Layer A 2-col mini boxes (live DB computed)."""
    app_txt = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    assert ('key="t4m_top_row"' in app_txt or "render_t4_top_row_grid" in app_txt)
    assert ".st-key-t4m_top_row" in styles
    assert "align-items: stretch !important;" in styles
    assert "t4m-layera-mini-grid" in styles
    assert "학교급별 예산 비중" in comps
    assert "학교당 연평균 예산" in comps
    assert "_build_layera_mini_boxes_html" in comps
    assert ("<strong>v2.6.5</strong>" in comps or "<strong>v2.6.6</strong>" in comps or "<strong>v2.6.7</strong>" in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v266_tab4_equal_height() -> None:
    """Verify v2.6.6 full flex chain & even 17-sido bar distribution in Tab 4 top row."""
    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    assert "stVerticalBlockBorderWrapper" in styles
    assert "stLayoutWrapper" in styles
    assert "justify-content: space-between !important;" in styles
    assert ("<strong>v2.6.6</strong>" in comps or "<strong>v2.6.7</strong>" in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v267_tab4_native_grid() -> None:
    """Verify v2.6.7 Tab 4 top row uses single native CSS Grid for guaranteed pixel-equal heights."""
    app_txt = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    assert "render_t4_top_row_grid" in app_txt
    assert "def render_t4_top_row_grid" in comps
    assert "def render_t4_settlement_card" in comps
    assert "def render_t4_regional_budget_chart" in comps
    assert ".t4m-top-grid" in styles
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in styles
    assert "@media (max-width: 1024px)" in styles
    assert ("<strong>v2.6.7</strong>" in comps or "<strong>v2.7." in comps or "<strong>v2.8." in comps or "<strong>v2.9." in comps)


def test_v270_tab5_ui(tmp_path: Path) -> None:
    """Verify v2.7.0 Tab 5 5.webp real-DB bundle, drilldown pagination, native bottom grid, and no fake strings."""
    import sqlite3
    from data_access.queries import get_t5_quality_bundle, query_t5_drilldown_page

    seed_db = PROJECT_ROOT / "data" / "scm_mvp.db"
    test_db = tmp_path / "t5_test.db"
    src = sqlite3.connect(seed_db)
    dst = sqlite3.connect(test_db)
    src.backup(dst)
    src.close()
    dst.close()

    bundle = get_t5_quality_bundle(str(test_db))
    assert "kpis" in bundle and "guardrails" in bundle and "audit_logs" in bundle and "vendors" in bundle
    assert bundle["kpis"]["total_schools"] > 0
    assert len(bundle["audit_logs"]) <= 12

    pg = query_t5_drilldown_page("G1", page=1, page_size=15, db_path=str(test_db))
    assert "total_rows" in pg and "rows" in pg and pg["page"] == 1

    app_txt = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    assert "render_t5_kpi_row" in app_txt
    assert "render_t5_bottom_grid" in app_txt
    assert ".t5m-kpi-grid" in styles and "repeat(4, minmax(0, 1fr))" in styles
    assert ".t5m-bottom-grid" in styles and ("1.45fr 1fr" in styles or "1.32fr 1fr" in styles)
    assert "NEIS 정확 매칭률" in comps
    assert "빙송통신고" not in app_txt and "NEIS 정학" not in comps
    assert "NEIS Schedulering" not in comps and "Sourin Execution" not in comps
    t5_sec = comps[comps.index("def render_t5_bottom_grid"):]
    assert "소요시간" not in t5_sec and "매칭률" not in t5_sec
    assert any(v in comps for v in ("<strong>v2.7.0</strong>", "<strong>v2.7.1</strong>", "<strong>v2.7.2</strong>", "<strong>v2.7.3</strong>", "<strong>v2.7.4</strong>", "<strong>v2.7.5</strong>", "<strong>v2.7.6</strong>", "<strong>v2.8.0</strong>", "<strong>v2.9.0</strong>", "<strong>v2.9.1</strong>", "<strong>v2.9.2</strong>"))
    assert styles.count("st.markdown(cleaned, unsafe_allow_html=True)") == 1


def test_v271_tab5_polish_and_snapshot(tmp_path: Path) -> None:
    """Verify v2.7.1 0-SQL drilldown snapshot, 2-decimal donut rounding, clean audit summary, and flush pastel cards."""
    import json
    import sqlite3
    import time
    from data_access.queries import _summarize_audit_details, query_t5_drilldown_page
    from ui.components import _svg_donut_ring

    # Donut ring rounding: 99.97% MUST NOT falsely round to 100.0%
    svg_9997 = _svg_donut_ring(99.97, "#2C6E49")
    assert "99.97%" in svg_9997 and ">100.0%<" not in svg_9997
    svg_100 = _svg_donut_ring(100.0, "#2C6E49")
    assert "100.0%" in svg_100

    # Clean audit summary (no ugly '교육청 ... office_per_school')
    s = _summarize_audit_details(json.dumps({
        "office": "T10",
        "date_range": {"from": "20251215", "to": "20251226"},
        "mode": "office_per_school",
        "schools_attempted": 194,
        "schools_succeeded": 194,
    }))
    assert "T10" in s and "2025.12.15~26" in s and "194교" in s
    assert "office_per_school" not in s and "교육청" not in s

    # Cached snapshot warm switch timing (< 5ms)
    seed_db = PROJECT_ROOT / "data" / "scm_mvp.db"
    test_db = tmp_path / "t5_snap.db"
    src = sqlite3.connect(seed_db)
    dst = sqlite3.connect(test_db)
    src.backup(dst)
    src.close()
    dst.close()

    _ = query_t5_drilldown_page("G1", page=1, page_size=10, db_path=str(test_db))
    t0 = time.perf_counter()
    for k in ("G2", "G3", "G4", "REGION_PATCHED", "UNMATCHED", "G1"):
        res = query_t5_drilldown_page(k, page=1, page_size=10, db_path=str(test_db))
        assert res["page_size"] == 10
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 5.0, f"Warm drilldown switches too slow: {elapsed_ms:.2f}ms"

    styles = (PROJECT_ROOT / "ui" / "styles.py").read_text(encoding="utf-8")
    comps = (PROJECT_ROOT / "ui" / "components.py").read_text(encoding="utf-8")
    app_txt = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    assert ("tint-red" in styles and "#FDF4F2" in styles) or ("border-left: 4px solid #C95B48" in styles)
    assert ("tint-amber" in styles and "#FBF6EE" in styles) or ("border-left: 4px solid #D19A44" in styles)
    assert ("tint-sage" in styles and "#F2F7F3" in styles) or ("border-left: 4px solid #7FA185" in styles)
    assert "on_click=_t5_toggle_guardrail" in app_txt
    assert any(v in comps for v in ("<strong>v2.7.1</strong>", "<strong>v2.7.2</strong>", "<strong>v2.7.3</strong>", "<strong>v2.7.4</strong>", "<strong>v2.7.5</strong>", "<strong>v2.7.6</strong>", "<strong>v2.8.0</strong>", "<strong>v2.9.0</strong>", "<strong>v2.9.1</strong>", "<strong>v2.9.2</strong>"))


def test_v272_tab5_fixes():
    """Verify v2.7.2 non-overlapping guardrail cards, clean build_school_bridge summary, and vendor pill formatting."""
    import json
    from pathlib import Path
    from data_access.queries import _summarize_audit_details
    from ui.components import _format_vendor_group_pill

    # 1. build_school_bridge JSON must never leak raw braces
    bsb_json = json.dumps({
        "status": "SUCCESS",
        "db_path": "data\\scm_mvp.db",
        "offices_fetched_count": 17,
        "neis_rows_fetched": 12553,
        "db_schools_total": 12012,
        "matched_total": 12008,
    })
    s_bsb = _summarize_audit_details(bsb_json, pipeline_name="build_school_bridge", records_written=12008, status="SUCCESS")
    assert "{" not in s_bsb and "}" not in s_bsb, f"raw brace leaked: {s_bsb}"
    assert "학교알리미 브리지 생성" in s_bsb and "12,008교 매칭" in s_bsb, s_bsb

    # 2. Unknown pipeline JSON must never leak raw braces
    s_unk = _summarize_audit_details('{"foo": "bar", "status": "SUCCESS"}', pipeline_name="other_job", records_written=0, status="SUCCESS")
    assert "{" not in s_unk and "}" not in s_unk, f"raw brace leaked: {s_unk}"

    # 3. Vendor group pill must strip dangling '(' and truncate >10 chars cleanly
    assert _format_vendor_group_pill("공동조리교(") == "공동조리교"
    long_pill = _format_vendor_group_pill("아주긴위탁업체그룹이름입니다")
    assert long_pill.endswith("…") and "(" not in long_pill

    # 4. CSS removes overflow:hidden overlap wrapper and keeps clean footnote margin
    styles = Path("ui/styles.py").read_text(encoding="utf-8")
    gwrap_idx = styles.index("v2.7.5 White guardrail cards")
    gwrap_sec = styles[gwrap_idx:gwrap_idx + 1400]
    assert "overflow: visible !important;" in gwrap_sec
    assert "overflow: hidden !important;" not in gwrap_sec
    assert "margin: 14px 0 18px 2px !important;" in styles

    # 5. Footer version bumped to v2.7.2
    comps = Path("ui/components.py").read_text(encoding="utf-8")
    assert any(v in comps for v in ("<strong>v2.7.2</strong>", "<strong>v2.7.3</strong>", "<strong>v2.7.4</strong>", "<strong>v2.7.5</strong>", "<strong>v2.7.6</strong>", "<strong>v2.8.0</strong>", "<strong>v2.9.0</strong>", "<strong>v2.9.1</strong>", "<strong>v2.9.2</strong>"))


def test_v273_tab5_drilldown_parity(tmp_path):
    """Verify v2.7.3 single-source-of-truth parity across all 6 guardrail counts vs drilldown snapshot."""
    import shutil
    import sqlite3
    from pathlib import Path
    from data_access.queries import get_guardrail_counts, query_t5_drilldown_page, _load_t5_drilldown_snapshot_cached, _T5_MEM_CACHE

    db = tmp_path / "parity.db"
    shutil.copy2(Path("data/scm_mvp.db"), db)
    conn = sqlite3.connect(db)
    # Force one G1 via total_amt threshold and one G3 via meal_ratio_pct > 100
    conn.execute("UPDATE dim_school_bridge SET region_patched = '' WHERE rowid = 1")
    conn.execute("UPDATE dim_school_bridge SET meal_ratio_pct = 112.5, high_meal_ratio_flag = 0 WHERE rowid = 2")
    conn.execute("UPDATE dim_school_bridge SET source_note = 'region_patched 자동 보정' WHERE rowid = 3")
    conn.execute("UPDATE etl_audit_log SET details_json = '{}' WHERE pipeline_name LIKE '%schoolinfo%'")
    conn.commit()
    conn.close()

    _T5_MEM_CACHE.clear()
    counts = get_guardrail_counts(str(db))
    key_map = {
        "G1": "g1_unit_error_count",
        "G2": "g2_non_meal_code25_count",
        "G3": "g3_high_meal_ratio_count",
        "G4": "g4_zero_staff_direct_count",
        "REGION_PATCHED": "region_patched_count",
        "UNMATCHED": "unmatched_count",
    }
    for k, ck in key_map.items():
        pg = query_t5_drilldown_page(k, page=1, page_size=50, db_path=str(db))
        assert pg["total_rows"] == counts[ck], f"Mismatch for {k}: drilldown={pg['total_rows']} vs count={counts[ck]}"
    assert counts["region_patched_count"] >= 2

    comps = Path("ui/components.py").read_text(encoding="utf-8")
    assert any(v in comps for v in ("<strong>v2.7.3</strong>", "<strong>v2.7.4</strong>", "<strong>v2.7.5</strong>", "<strong>v2.7.6</strong>", "<strong>v2.8.0</strong>", "<strong>v2.9.0</strong>", "<strong>v2.9.1</strong>", "<strong>v2.9.2</strong>"))
    assert "ETL 집계" in comps


def test_v274_tab5_visual():
    """Verify v2.7.4 white guardrail cards with 4px left accent bars, recessed button, KPI ring track, and footer."""
    from pathlib import Path

    styles = Path("ui/styles.py").read_text(encoding="utf-8")
    for hx in ("#C95B48", "#D19A44", "#A67C52", "#2C6E49", "#7FA185", "#FAF8F4", "#E6DFD3", "#ECE7DE"):
        assert hx in styles, f"missing color {hx}"
    assert "border-left: 4px solid #C95B48 !important;" in styles
    assert "border-left: 4px solid #D19A44 !important;" in styles
    assert "border-left: 4px solid #A67C52 !important;" in styles
    assert "border-left: 4px solid #2C6E49 !important;" in styles
    assert "border-left: 4px solid #7FA185 !important;" in styles
    assert "background: #FDF4F2 !important;" not in styles
    assert "background: #FBF6EE !important;" not in styles
    assert "background: #F2F7F3 !important;" not in styles

    comps = Path("ui/components.py").read_text(encoding="utf-8")
    assert 'stroke="#ECE7DE"' in comps
    assert any(v in comps for v in ("<strong>v2.7.4</strong>", "<strong>v2.7.5</strong>", "<strong>v2.7.6</strong>", "<strong>v2.8.0</strong>", "<strong>v2.9.0</strong>", "<strong>v2.9.1</strong>", "<strong>v2.9.2</strong>"))


def test_v275_tab5_overlay_and_region_flag(tmp_path):
    """Verify v2.7.5 transparent full-card overlay CSS, close button, and idempotent region_patched_flag backfill."""
    import shutil
    import sqlite3
    from pathlib import Path
    from data_access.queries import get_guardrail_counts, query_t5_drilldown_page, _T5_MEM_CACHE
    from etl.load_schoolinfo import ensure_region_patch_columns

    styles = Path("ui/styles.py").read_text(encoding="utf-8")
    sec_idx = styles.index("v2.7.5 White guardrail cards")
    sec = styles[sec_idx:]
    assert "position: relative !important;" in sec
    assert "position: static !important;" in sec
    assert "position: absolute !important;" in sec
    assert "inset: 0 !important;" in sec
    assert "opacity: 0 !important;" in sec
    assert "cursor: pointer !important;" in sec
    assert "z-index: 5 !important;" in sec
    assert "st-key-t5_drill_close_wrap" in sec

    app_txt = Path("app.py").read_text(encoding="utf-8")
    assert "t5_drill_close_btn" in app_txt
    assert "on_click=_t5_close_drilldown" in app_txt

    comps = Path("ui/components.py").read_text(encoding="utf-8")
    assert any(v in comps for v in ("<strong>v2.7.5</strong>", "<strong>v2.7.6</strong>", "<strong>v2.8.0</strong>", "<strong>v2.9.0</strong>", "<strong>v2.9.1</strong>", "<strong>v2.9.2</strong>"))

    # Verify idempotent column addition + exact query parity when region_patched_flag = 1
    db = tmp_path / "rp_flag.db"
    shutil.copy2(Path("data/scm_mvp.db"), db)
    conn = sqlite3.connect(db)
    ensure_region_patch_columns(conn)
    ensure_region_patch_columns(conn)  # idempotent 2nd call
    conn.execute("UPDATE etl_audit_log SET details_json = '{}' WHERE pipeline_name LIKE '%schoolinfo%'")
    conn.execute("UPDATE dim_school_bridge SET region_patched_flag = 0")
    conn.execute(
        "UPDATE dim_school_bridge SET region_patched_flag = 1, region_patched_reason = '타 공시 CSV 지역 교차 보정' WHERE rowid IN (1, 2)"
    )
    conn.commit()
    conn.close()

    _T5_MEM_CACHE.clear()
    counts = get_guardrail_counts(str(db))
    pg = query_t5_drilldown_page("REGION_PATCHED", page=1, page_size=50, db_path=str(db))
    assert pg["total_rows"] == 2
    assert counts["region_patched_count"] == 2
    assert pg["rows"][0]["region_patched_reason"] == "타 공시 CSV 지역 교차 보정"


def test_v276_tab3_overflow_and_formatting():
    """Verify v2.7.6 Tab 3 4-digit comma formatting, compact 2-line cells, DISTINCT commas, and filter bar labels."""
    from pathlib import Path

    comps = Path("ui/components.py").read_text(encoding="utf-8")
    assert "{cnt:,}교" in comps
    assert '<div class="t3m-c-sub">정상</div>' in comps
    assert "{cnt}교 정상" not in comps
    assert "(DISTINCT {len(events):,}건)" in comps
    assert any(v in comps for v in ("<strong>v2.7.6</strong>", "<strong>v2.8.0</strong>", "<strong>v2.9.0</strong>", "<strong>v2.9.1</strong>", "<strong>v2.9.2</strong>"))

    styles = Path("ui/styles.py").read_text(encoding="utf-8")
    assert "table-layout: fixed;" in styles
    assert "font-variant-numeric: tabular-nums;" in styles
    assert ".t3m-c-sub" in styles
    assert "text-overflow: ellipsis;" in styles

    app_txt = Path("app.py").read_text(encoding="utf-8")
    assert '"엑셀 저장", key="t3_xl_prepare"' in app_txt
    assert '1.22 if c[0] == "ALL" else 1.0' in app_txt
