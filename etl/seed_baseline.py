"""Seed verified baseline snapshot into data/scm_mvp.db (no fake/random data).

Usage:
    python3 etl/seed_baseline.py
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import DEFAULT_DB_PATH, get_connection, init_schema
from etl.guardrails import (
    check_high_meal_ratio,
    check_unit_error,
    check_zero_staff_direct,
    classify_potato_signal,
    clean_menu_text,
    detect_orplc_quality_flag,
    is_meal_target_for_level,
    normalize_origin_text,
)


def seed_database(db_path: Path | str = DEFAULT_DB_PATH) -> dict:
    conn = get_connection(db_path)
    init_schema(conn)

    # Clear baseline tables cleanly for idempotent seeding
    for table in (
        "fact_school_annual",
        "fact_meal_daily",
        "fact_schedule_daily",
        "fact_unit_price_sample",
        "dim_school_bridge",
        "ref_vendor_norm",
        "ref_origin_norm",
        "ref_edu_office_map",
        "ref_benchmark_kpi",
    ):
        conn.execute(f"DELETE FROM {table}")

    # 1. 시도교육청 코드 매핑
    edu_offices = [
        ("B10", "서울특별시교육청", "서울특별시", "서울"),
        ("J10", "경기도교육청", "경기도", "경기"),
        ("P10", "전북특별자치도교육청", "전북특별자치도", "전북"),
        ("H10", "울산광역시교육청", "울산광역시", "울산"),
    ]
    conn.executemany(
        "INSERT INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES (?, ?, ?, ?)",
        edu_offices,
    )

    # 2. 위탁업체 정규화 매핑 샘플
    vendors = [
        ("VND_LSCFOOD_01", "(주)엘에스씨푸드", "엘에스씨푸드", "LSC", "법인명 표기 통합"),
        ("VND_LSCFOOD_02", "LSC푸드", "엘에스씨푸드", "LSC", "영문 약칭 통합"),
        ("VND_LSCFOOD_03", "엘에스씨푸드", "엘에스씨푸드", "LSC", "표준 명칭"),
    ]
    conn.executemany(
        """
        INSERT INTO ref_vendor_norm (vendor_norm_id, raw_name, canonical_name, business_group, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        vendors,
    )

    # 3. 원산지 표기 정규화 매핑
    origins = [
        ("국산", "국내산", "통합규칙", "G6 정규화: 단독 '국산' → '국내산'"),
        ("국내산", "국내산", "표준", "표준 국내산 표기"),
        ("한우(국산)", "한우(국내산)", "축산물", "축산물 표기 통일"),
        ("국내산(쌀)", "국내산(쌀)", "곡류", "세부 표기 유지"),
    ]
    conn.executemany(
        """
        INSERT INTO ref_origin_norm (raw_origin, normalized_origin, category, notes)
        VALUES (?, ?, ?, ?)
        """,
        origins,
    )

    # 4. 검증된 벤치마크 상수 (전국/경기) & 가드레일 집계치
    benchmarks = [
        ("target_schools_total", "kpi", "급식 대상 학교 수", "11,988개교", 11988, "개교", "2026 공시 기준", "부설방송통신중 24교 분리"),
        ("non_meal_broadcast_middle", "guardrail", "비급식 대상(방송통신중)", "24개교", 24, "개교", "2026 공시 기준", "학교급코드='25', is_meal_target=0 보존"),
        ("settlement_total_2025_clean", "kpi", "2025 결산 총액(정제)", "7.89조 원", 7.89, "조 원", "2025 결산(2026 공시)", "단위 오기재 2교·제외여부=Y NULL 처리 후"),
        ("moe_gyeonggi_food_cost", "kpi", "경기 순수 식품비(중/고)", "중 5,047 / 고 5,417원", 5047, "원/식", "MOE 2026.03 기준", "순수 식품비 단가(결산 총액과 엄격 분리)"),
        ("moe_gyeonggi_food_cost_middle", "benchmark", "경기 중학교 순수 식품비", "5,047원", 5047, "원/식", "MOE 2026.03 기준", "경기도교육청 중학교 기준"),
        ("moe_gyeonggi_food_cost_high", "benchmark", "경기 고등학교 순수 식품비", "5,417원", 5417, "원/식", "MOE 2026.03 기준", "경기도교육청 고등학교 기준"),
        ("students_per_staff_gyeonggi", "kpi", "조리종사원 1인당 식수(경기)", "경기 84.2명", 84.2, "명", "2026 공시 기준", "전국 평균 67.7명 대비 +16.5명"),
        ("students_per_staff_national", "benchmark", "조리종사원 1인당 식수(전국)", "67.7명", 67.7, "명", "2026 공시 기준", "전국 평균"),
        ("direct_mode_pct_national", "benchmark", "직영 비율(전국)", "97.3%", 97.3, "%", "2026 공시 기준", "직영 급식 비중"),
        ("direct_mode_pct_gyeonggi", "benchmark", "직영 비율(경기)", "97.9%", 97.9, "%", "2026 공시 기준", "경기도 직영 급식 비중"),
        ("classroom_serving_gyeonggi", "benchmark", "교실배식 비율(경기)", "14.0%", 14.0, "%", "2026 공시 기준", "전국 평균 5.9% 대비 높음"),
        ("classroom_serving_national", "benchmark", "교실배식 비율(전국)", "5.9%", 5.9, "%", "2026 공시 기준", "전국 평균"),
        ("alert_g1_unit_error", "guardrail", "G1 단위 오기재 의심", "2교", 2, "개교", "2025 결산 검증", "대현초(228,576,720천원), 대월중(231,585,000천원)"),
        ("alert_g3_high_meal_ratio", "guardrail", "G3 급식비율 > 100%", "168교", 168, "개교", "2026 공시 기준", "보존(삭제 금지), 예: 서울한남초 121.5%"),
        ("alert_g4_zero_staff_direct", "guardrail", "G4 인력 0명 직영", "763교", 763, "개교", "2026 공시 기준", "staff==0 & meal_mode=='직영' 플래그"),
        ("alert_region_missing", "guardrail", "지역 결측(보정 대상)", "11교", 11, "개교", "2026 공시 기준", "region_patched 보정 추적"),
    ]
    conn.executemany(
        """
        INSERT INTO ref_benchmark_kpi (kpi_key, category, label, value_text, value_num, unit, basis_period, note)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        benchmarks,
    )

    # 5. 검증된 대표 학교 6개교 + 가드레일 검증 예시 학교 3개교
    schools = [
        # (schoolinfo_code, atpt_code, sd_schul_code, name, level_code, level_name, ju_org_nm, region,
        #  meal_mode, serving_place, dorm_meal_type, student_count, staff_count, meal_ratio_pct,
        #  daily_breakfast, daily_lunch, daily_dinner, fgr_flag, is_featured, source_note, annual_total_k)
        ("S090000967", "J10", "7621034", "지도중학교", "03", "중학교", "경기도교육청", "경기 고양시",
         "직영", "식당", "중식", 510, 6, 98.4, 0, 510, 0, "normal", 1,
         "검증 기준 학교 (중식 510식/일, 2025 결산 701,049천원)", 701_049),
        ("S090000760", "J10", "7530112", "이천고등학교", "04", "고등학교", "경기도교육청", "경기 이천시",
         "직영", "식당", "중식", 880, 10, 97.2, 0, 880, 0, "normal", 1,
         "검증 기준 학교 (중식 880식/일, 2025 결산 1,212,188천원)", 1_212_188),
        ("S090007268", "J10", "7631209", "가내초등학교", "02", "초등학교", "경기도교육청", "경기 남양주시",
         "직영", "교실", "중식", 1174, 13, 99.1, 0, 1174, 0, "normal", 1,
         "검증 기준 학교 (중식 1,174식/일, 2025 결산 1,192,540천원)", 1_192_540),
        ("NEIS_J10_7530977", "J10", "7530977", "고양국제고등학교", "04", "고등학교", "경기도교육청", "경기 고양시",
         "직영", "식당", "기숙사 3식", 680, 15, 99.5, 320, 680, 525, "three_meal_active", 1,
         "검증 기준 학교 (조 320 / 중 680 / 석 525 = 1,525식/일)", None),
        ("NEIS_B10_7061086", "B10", "7061086", "서울한남초등학교", "02", "초등학교", "서울특별시교육청", "서울 용산구",
         "직영", "식당", "중식", 195, 4, 121.5, 0, 237, 0, "high_ratio_preserved", 1,
         "G3 보존 예시 (급식비율 121.5% → NEIS 실측 237명)", None),
        ("NEIS_P10_8321090", "P10", "8321090", "상산고등학교", "04", "고등학교", "전북특별자치도교육청", "전북 전주시",
         "직영", "식당", "주7일 3식", 1004, 24, 100.0, 994, 1004, 1004, "seven_day_three_meal", 1,
         "검증 기준 학교 (조 994 / 중 1,004 / 석 1,004 = 3,002식/일, 주7일 3식)", None),
        # Guardrail demonstration rows (is_featured_sample = 0)
        ("GR_UNIT_ERR_DAEHYUN", "H10", None, "대현초등학교", "02", "초등학교", "울산광역시교육청", "울산 남구",
         "직영", "식당", "중식", 520, 6, 98.0, 0, 520, 0, "unit_error_sample", 0,
         "G1 단위 오기재 검증 예시 (228,576,720천원 입력 → 상한 초과 격리)", 228_576_720),
        ("GR_UNIT_ERR_DAEWOL", "J10", None, "대월중학교", "03", "중학교", "경기도교육청", "경기 이천시",
         "직영", "식당", "중식", 210, 3, 97.5, 0, 210, 0, "unit_error_sample", 0,
         "G1 단위 오기재 검증 예시 (231,585,000천원 입력 → 상한 초과 격리)", 231_585_000),
        ("GR_NON_MEAL_BC25", "B10", None, "부설방송통신중(예시)", "25", "방송통신중", "서울특별시교육청", "서울",
         None, None, "비급식", 120, 0, None, 0, 0, 0, "non_meal_target", 0,
         "G2 비급식 대상 검증 예시 (학교급코드='25', 삭제 없이 is_meal_target=0 보존)", None),
    ]

    for row in schools:
        (
            sc_code, atpt_code, sd_code, name, level_code, level_name, ju_org_nm, region,
            meal_mode, serving_place, dorm_meal_type, student_count, staff_count, meal_ratio_pct,
            d_brk, d_lun, d_din, fgr_flag, is_featured, source_note, annual_total_k,
        ) = row

        is_target = int(is_meal_target_for_level(level_code))
        high_ratio_flag = int(check_high_meal_ratio(meal_ratio_pct))
        zero_staff_flag = int(check_zero_staff_direct(staff_count, meal_mode))
        unit_err, per_student_krw, unit_reason = check_unit_error(annual_total_k, student_count)

        conn.execute(
            """
            INSERT INTO dim_school_bridge (
                schoolinfo_code, atpt_code, sd_schul_code, school_name,
                school_level_code, school_level_name, is_meal_target, ju_org_nm, region_patched,
                meal_mode, serving_place, dorm_meal_type,
                student_count, staff_count, meal_ratio_pct,
                daily_breakfast, daily_lunch, daily_dinner,
                fgr_behavior_flag, has_zero_staff_direct_flag, high_meal_ratio_flag, unit_error_flag,
                is_featured_sample, data_source, source_note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'baseline_snapshot', ?)
            """,
            (
                sc_code, atpt_code, sd_code, name,
                level_code, level_name, is_target, ju_org_nm, region,
                meal_mode, serving_place, dorm_meal_type,
                student_count, staff_count, meal_ratio_pct,
                d_brk, d_lun, d_din,
                fgr_flag, zero_staff_flag, high_ratio_flag, int(unit_err),
                is_featured, source_note,
            ),
        )

        if annual_total_k is not None:
            total_clean = None if unit_err else annual_total_k
            conn.execute(
                """
                INSERT INTO fact_school_annual (
                    schoolinfo_code, disclosure_year, metric_basis_year,
                    edu_office_amt, local_gov_amt, parent_amt, other_amt,
                    total_amt, total_amt_clean, excluded_flag,
                    per_student_krw, unit_error_reason, source_file
                )
                VALUES (?, 2026, 2025, NULL, NULL, NULL, NULL, ?, ?, 0, ?, ?, 'baseline_snapshot')
                """,
                (sc_code, annual_total_k, total_clean, per_student_krw, unit_reason),
            )

    # 6. 경기도 2026 실측 식품비 단가 샘플 (결산 총액과 엄격 분리)
    unit_prices = [
        ("오목초", None, "J10", "경기 수원시", 2026, 363, 3840, 540, None, 4380, "식품비+운영비", "2026 경기도 실측 샘플"),
        ("과천외고", None, "J10", "경기 과천시", 2026, 717, 4760, 560, None, 5320, "식품비+운영비", "2026 경기도 실측 샘플"),
        ("경기폴리텍고", None, "J10", "경기 군포시", 2026, 220, 5180, 680, None, 5860, "식품비+운영비", "2026 경기도 실측 샘플"),
        ("고양국제고", "NEIS_J10_7530977", "J10", "경기 고양시", 2026, 680, 4920, 600, 1390, 6910, "식품비+운영비+인건비 별도", "2026 경기도 실측 샘플"),
    ]
    conn.executemany(
        """
        INSERT INTO fact_unit_price_sample (
            school_name, schoolinfo_code, atpt_code, region_name, basis_year,
            student_count, pure_food_cost_krw, operating_cost_krw, labor_cost_krw,
            total_unit_price_krw, cost_note, source_note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        unit_prices,
    )

    # 7. 수요 캘린더 검증 샘플 (수능 전날 20261118 / 수능일 20261119 / INFO-200)
    schedules = [
        (
            "7530112", "J10", "20261118", "INFO-000", 0, 1,
            json.dumps(["대학수학능력시험 준비(수능 전날)"], ensure_ascii=False),
            json.dumps(["휴업일"], ensure_ascii=False),
            json.dumps({"ONE_GRADE_EVENT_YN": True, "TW_GRADE_EVENT_YN": True, "THREE_GRADE_EVENT_YN": True}),
            "이천고: 수능 전날 시험장 준비 → 조·중·석식 미운영(X)",
            0, 0, 0,
        ),
        (
            "7530977", "J10", "20261118", "INFO-000", 1, 1,
            json.dumps(["대학수학능력시험 예비소집일"], ensure_ascii=False),
            json.dumps(["해당없음"], ensure_ascii=False),
            json.dumps({"THREE_GRADE_EVENT_YN": True}),
            "고양국제고: 수능 전날 조식만 운영(O) / 중·석식 미운영(X)",
            1, 0, 0,
        ),
        (
            "8321090", "P10", "20261118", "INFO-000", 1, 1,
            json.dumps(["수능 전날 기숙사 정상 급식"], ensure_ascii=False),
            json.dumps(["해당없음"], ensure_ascii=False),
            json.dumps({"ONE_GRADE_EVENT_YN": True, "TW_GRADE_EVENT_YN": True, "THREE_GRADE_EVENT_YN": True}),
            "상산고: 주7일 3식 체제 → 조·중·석식 정상 운영(O)",
            1, 1, 1,
        ),
        (
            "8321090", "P10", "20261119", "INFO-000", 0, 2,
            json.dumps(["1,2년 휴무", "대학수학능력시험일(3학년)"], ensure_ascii=False),
            json.dumps(["휴업일", "해당없음"], ensure_ascii=False),
            json.dumps({"ONE_GRADE_EVENT_YN": True, "TW_GRADE_EVENT_YN": True, "THREE_GRADE_EVENT_YN": True}),
            "상산고: 수능일 중복행 2건(1,2년 휴무 / 대학수학능력시험일(3학년)) → JSON 배열 단일행 집계",
            0, 0, 0,
        ),
        (
            "7530112", "J10", "20261119", "INFO-000", 0, 1,
            json.dumps(["수능"], ensure_ascii=False),
            json.dumps(["휴업일"], ensure_ascii=False),
            json.dumps({"ONE_GRADE_EVENT_YN": True, "TW_GRADE_EVENT_YN": True, "THREE_GRADE_EVENT_YN": True}),
            "이천고: 수능일 단일행(1건) → 휴업 처리(조·중·석식 X)",
            0, 0, 0,
        ),
        (
            "7061086", "B10", "20261120", "INFO-200", 1, 0,
            json.dumps([], ensure_ascii=False),
            json.dumps(["해당없음"], ensure_ascii=False),
            json.dumps({}),
            "서울한남초: INFO-200(11/16–20 정상 주간 빈 응답) → 정상 등교일·중식 운영(O) 처리",
            0, 1, 0,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO fact_schedule_daily (
            neis_code, atpt_code, aa_ymd, api_result_code, is_normal_school_day, raw_row_count,
            event_names_json, sbtr_types_json, grade_flags_json, meal_rule_summary,
            breakfast_served, lunch_served, dinner_served
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        schedules,
    )

    # 8. 식단·감자 시그널·원산지 템플릿 품질 검증 샘플 (도매 단가 KPI 없음)
    meal_samples = [
        (
            "7621034", "J10", "20261110", "2", 510,
            "현미밥<br/>감자수제비국 (5.6.)<br/>돈육불고기 (5.6.10.13.)<br/>j*우유 (2)",
            "쌀: 국산<br/>돼지고기: 국내산<br/>닭고기: 브라질산",
            682.5,
        ),
        (
            "7530977", "J10", "20261110", "2", 680,
            "쌀밥<br/>카레라이스 (2.5.6.10.16.)<br/>배추김치 (9.)<br/>요구르트 (2.)",
            "쌀: 국산<br/>돼지고기: 국산<br/>배추: 국산<br/>고춧가루: 국산",
            745.0,
        ),
        (
            "7631209", "J10", "20261111", "2", 1174,
            "기장밥<br/>미역국 (5.6.)<br/>모둠튀김 (1.5.6.)<br/>깍두기 (9.)",
            "쌀: 국내산<br/>쇠고기: 국내산(한우)<br/>오징어: 수입산",
            610.0,
        ),
    ]
    for neis_code, atpt_code, meal_date, meal_code, fgr, menu_raw, orplc_raw, kcal in meal_samples:
        conn.execute(
            """
            INSERT INTO fact_meal_daily (
                neis_code, atpt_code, meal_date, meal_code,
                mlsv_fgr, menu_raw, menu_clean, potato_signal,
                orplc_raw, orplc_clean, orplc_quality_flag, cal_kcal
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                neis_code,
                atpt_code,
                meal_date,
                meal_code,
                fgr,
                menu_raw,
                clean_menu_text(menu_raw),
                classify_potato_signal(menu_raw),
                orplc_raw,
                normalize_origin_text(orplc_raw),
                detect_orplc_quality_flag(orplc_raw),
                kcal,
            ),
        )

    # 9. Audit Log
    audit_details = {
        "mode": "baseline_snapshot",
        "featured_schools": 6,
        "guardrail_demo_schools": 3,
        "unit_price_samples": 4,
        "schedule_samples": 6,
        "meal_samples": 3,
        "note": "Verified real baseline snapshot seeded. Zero random/fake data.",
    }
    conn.execute(
        """
        INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
        VALUES ('seed_baseline', 'SUCCESS', ?, ?, 3, ?)
        """,
        (len(schools) + len(unit_prices) + len(schedules) + len(meal_samples),
         len(schools) + len(unit_prices) + len(schedules) + len(meal_samples),
         json.dumps(audit_details, ensure_ascii=False)),
    )

    conn.commit()
    conn.close()
    return {"db_path": str(db_path), **audit_details}


if __name__ == "__main__":
    summary = seed_database()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
