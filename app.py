"""전국 학교급식 SCM 컨트롤타워 — v2.0.0 Thin 5-Tab Router.

Architecture:
  - ui/styles.py       : Warm Ivory design tokens + CSS + single render_html() gate
  - ui/components.py   : Reusable SVG icons, KPI cards, bars, tables, drilldown card
  - data_access/       : Read-only deterministic SQL query layer
  - app.py             : Thin 5-tab UI composition (all HTML routed via render_html())

Strict scope guardrails:
  - Never hardcode or display API keys.
  - Pure food cost (식품비) is strictly separated from total expenditure (결산 총액).
  - External wholesale price KPIs are excluded in Phase 1 MVP.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
import sys

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_access.queries import (
    get_audit_log_rows,
    get_footer_metadata,
    get_guardrail_counts,
    get_meal_rows,
    get_office_filter_options,
    get_overview_kpis,
    get_quality_rows,
    get_regional_summary,
    get_schedule_rows,
    get_schedule_schools,
    get_school_detail,
    get_settlement_by_level,
    get_unit_price_samples,
    get_vendor_norm_rows,
    resolve_db_path,
    search_schools,
)
from ui.components import (
    fmt_num,
    render_callout,
    render_footer_strip,
    render_guardrail_card,
    render_kpi_grid,
    render_regional_bars,
    render_school_detail_card,
    render_table_card,
    render_top_bar,
    status_pill,
)
from ui.styles import BRONZE, DOT_AMBER, DOT_CORAL, FOREST_GREEN, GLOBAL_CSS, render_html

st.set_page_config(
    page_title="전국 학교급식 SCM 컨트롤타워 v2.0",
    page_icon="🍚",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Apply global Warm Ivory stylesheet through the single centralized gate
render_html(GLOBAL_CSS)

DB_PATH = str(resolve_db_path())

if not Path(DB_PATH).exists():
    render_callout(
        "SQLite 데이터베이스 미발견",
        f"현재 경로(<code>{html.escape(DB_PATH)}</code>)에 <code>scm_mvp.db</code>가 없습니다. "
        "기존 로컬 DB를 유지한 채 실행하거나 <code>python etl/seed_baseline.py</code>로 기준선 DB를 생성하세요.",
        tone="coral",
    )
    st.stop()

# Fetch core live summaries (read-only cached)
kpis = get_overview_kpis(DB_PATH)
regional_rows = get_regional_summary(DB_PATH)
guardrails = get_guardrail_counts(DB_PATH)
footer_meta = get_footer_metadata(DB_PATH)

# Slim top header bar
render_top_bar(
    title="전국 학교급식 SCM 컨트롤타워",
    subtitle="2026 공시 · 2025 결산 · NEIS 실증 연동 (Layer A/B 엄격 분리)",
    badges=[
        ("읽기 전용 스냅샷", "lock", "green"),
        (f"감시 6항목", "bell", "gray"),
        (f"매칭 {kpis['match_rate_pct']:.2f}%", "bridge", "green"),
    ],
)

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "종합 상황판",
        "전국 학교 탐색",
        "수요 캘린더",
        "식단·원가 분석",
        "데이터 품질 점검",
    ]
)

# ---------------------------------------------------------------------------
# Tab 1: 종합 상황판 (v2.0.0 approved mockup)
# ---------------------------------------------------------------------------
with tab1:
    render_kpi_grid(
        [
            {
                "label": "급식 대상 학교",
                "value": f"{kpis['meal_target_schools']:,}개교",
                "sub": f"전체 {kpis['total_schools']:,}교 중 비급식(코드 25) {kpis['non_meal_code25']:,}교 분리",
                "icon": "school",
                "icon_color": FOREST_GREEN,
            },
            {
                "label": "2025 결산 총액(정제)",
                "value": f"{kpis['clean_total_jo_krw']:.2f}조 원",
                "sub": f"100억 원 초과 오기재 제외 · {kpis['clean_school_count']:,}개교 합산",
                "icon": "won",
                "icon_color": FOREST_GREEN,
            },
            {
                "label": "NEIS 코드 매칭률",
                "value": f"{kpis['match_rate_pct']:.2f}%",
                "sub": f"{kpis['matched_schools']:,} / {kpis['total_schools']:,}교 브리지 연동",
                "icon": "bridge",
                "icon_color": FOREST_GREEN,
            },
            {
                "label": "조리원 1인당 학생",
                "value": f"{kpis['gyeonggi_stu_per_staff']:.1f}명",
                "sub": f"경기 기준 · 전국 평균 {kpis['national_stu_per_staff']:.1f}명",
                "icon": "users",
                "icon_color": BRONZE,
            },
        ]
    )

    col_left, col_right = st.columns([1.85, 1.0], gap="medium")
    with col_left:
        render_regional_bars(
            regional_rows,
            title="17개 시도교육청 학교 수 · 직영 비중",
            subtitle="실제 DB 17개 시도 집계 (전남광주통합특별시교육청 전남 Q10 / 광주 F10 분리)",
        )
    with col_right:
        gr_items = [
            {
                "badge": "단위 오류",
                "label": "G1 · 100억 원 초과 오기재 격리",
                "count_text": f"{guardrails['g1_unit_error_count']:,}교",
                "tone": "coral" if guardrails["g1_unit_error_count"] > 0 else "green",
                "active": guardrails["g1_unit_error_count"] > 0,
            },
            {
                "badge": "비급식",
                "label": "G2 · 학교급코드 25 분리 보존",
                "count_text": f"{guardrails['g2_non_meal_code25_count']:,}교",
                "tone": "gray",
                "active": False,
            },
            {
                "badge": "검증 유지",
                "label": "G3 · 급식비율 100% 초과 유지",
                "count_text": f"{guardrails['g3_high_meal_ratio_count']:,}교",
                "tone": "amber" if guardrails["g3_high_meal_ratio_count"] > 0 else "green",
                "active": guardrails["g3_high_meal_ratio_count"] > 0,
            },
            {
                "badge": "공동조리",
                "label": "G4 · 직영 조리인력 0명 추정",
                "count_text": f"{guardrails['g4_zero_staff_direct_count']:,}교",
                "tone": "amber" if guardrails["g4_zero_staff_direct_count"] > 0 else "green",
                "active": guardrails["g4_zero_staff_direct_count"] > 0,
            },
            {
                "badge": "지역 보정",
                "label": "지역명 결측 자동 보정",
                "count_text": f"{guardrails['region_patched_count']:,}교",
                "tone": "coral" if guardrails["region_patched_count"] > 0 else "green",
                "active": guardrails["region_patched_count"] > 0,
            },
            {
                "badge": "미매칭",
                "label": "NEIS 미매칭 (폐교·구교명 검토)",
                "count_text": f"{guardrails['unmatched_count']:,}교",
                "tone": "coral" if guardrails["unmatched_count"] > 0 else "green",
                "active": guardrails["unmatched_count"] > 0,
            },
        ]
        render_guardrail_card(
            gr_items,
            title="데이터 품질 · 브리지 가드레일",
            subtitle="G1–G6 자동 탐지 · 보존 규칙",
            badge_text="6항목 감시",
        )

    render_footer_strip(
        [
            f"전국 직영 비중 <strong>{kpis['direct_pct']:.1f}%</strong>",
            f"경기 교실배식 <strong>{kpis['gyeonggi_classroom_pct']:.1f}%</strong> (전국 {kpis['national_classroom_pct']:.1f}%)",
            f"최근 ETL: <strong>{html.escape(footer_meta['last_pipeline'])}</strong> ({html.escape(footer_meta['last_run_at'])})",
            "재원: 교육청·지자체·보호자·기타",
        ]
    )


# ---------------------------------------------------------------------------
# Tab 2: 전국 학교 탐색 (12,012 rows multi-filter explorer + drilldown)
# ---------------------------------------------------------------------------
with tab2:
    office_opts = get_office_filter_options(DB_PATH)
    office_labels = {k: v for k, v in office_opts}

    f1, f2, f3, f4, f5 = st.columns([1.2, 0.9, 0.9, 0.95, 1.4])
    with f1:
        sel_office = st.selectbox(
            "시도교육청",
            options=[k for k, _ in office_opts],
            format_func=lambda k: office_labels.get(k, k),
            key="explorer_office",
        )
    with f2:
        sel_level = st.selectbox(
            "학교급",
            options=["ALL", "02", "03", "04", "25"],
            format_func=lambda k: {"ALL": "전체", "02": "초등학교", "03": "중학교", "04": "고등학교", "25": "코드 25(비급식)"}.get(k, k),
            key="explorer_level",
        )
    with f3:
        sel_mode = st.selectbox(
            "급식방식",
            options=["ALL", "직영", "위탁", "비급식"],
            format_func=lambda k: "전체" if k == "ALL" else k,
            key="explorer_mode",
        )
    with f4:
        sel_match = st.selectbox(
            "매칭상태",
            options=["ALL", "MATCHED", "UNMATCHED", "REVIEW_REQUIRED"],
            format_func=lambda k: {"ALL": "전체", "MATCHED": "매칭 완료", "UNMATCHED": "미매칭", "REVIEW_REQUIRED": "검토 필요"}.get(k, k),
            key="explorer_match",
        )
    with f5:
        q_text = st.text_input("학교명 / 지역 / 코드 검색", placeholder="예: 이천고, 목포시, 7530112", key="explorer_query")

    res = search_schools(
        office=sel_office,
        level_code=sel_level,
        meal_mode=sel_mode,
        match_status=sel_match,
        query=q_text,
        limit=100,
        db_path=DB_PATH,
    )
    matched_list = res["rows"]
    total_found = res["total_count"]

    table_rows = []
    for r in matched_list:
        st_val = r["match_status"]
        tone = "green" if st_val == "MATCHED" else ("amber" if st_val == "REVIEW_REQUIRED" else "coral")
        table_rows.append(
            {
                "schoolinfo_code": r["schoolinfo_code"],
                "sd_schul_code": r["sd_schul_code"] or "-",
                "school_name": r["school_name"],
                "office_region": f"{r['office_short']} · {r['region_patched'] or '-'}",
                "meal_mode": r["meal_mode"] or ("비급식" if r["is_meal_target"] == 0 else "-"),
                "total_amt_clean": r["total_amt_clean"],
                "match_pill": status_pill(st_val, tone),
            }
        )

    render_table_card(
        title="전국 학교 브리지 탐색",
        subtitle="학교알리미 ↔ NEIS 1:1 매핑 결과, 급식방식, 2025 정제 결산액 조회",
        columns=[
            ("schoolinfo_code", "정보공시 코드", False),
            ("sd_schul_code", "NEIS 코드", False),
            ("school_name", "학교명", False),
            ("office_region", "교육청 / 지역", False),
            ("meal_mode", "급식방식", False),
            ("total_amt_clean", "결산(천원)", True),
            ("match_pill", "매칭상태", False),
        ],
        rows=table_rows,
        right_badge=f"총 {total_found:,}건 중 상위 {len(matched_list):,}건",
        empty_text="선택한 필터 조건에 일치하는 학교가 없습니다.",
    )

    if matched_list:
        pick_options = [r["schoolinfo_code"] for r in matched_list]
        pick_labels = {
            r["schoolinfo_code"]: f"{r['school_name']} ({r['office_short']} · {r['schoolinfo_code']})"
            for r in matched_list
        }
        selected_sc = st.selectbox(
            "상세 드릴다운 학교 선택",
            options=pick_options,
            format_func=lambda k: pick_labels.get(k, k),
            key="explorer_detail_pick",
        )
        detail = get_school_detail(selected_sc, DB_PATH)
        if detail:
            render_school_detail_card(detail)


# ---------------------------------------------------------------------------
# Tab 3: 수요 캘린더 (NEIS schedule cross-validation)
# ---------------------------------------------------------------------------
with tab3:
    render_callout(
        "학사일정 교차검증 규칙 (INFO-200 정상등교 판정)",
        "NEIS <code>SchoolSchedule</code>이 <code>INFO-200</code>(데이터 없음)을 반환하면 결측이 아닌 "
        "<strong>정상 등교일</strong>로 확장합니다. 동일 일자 복수 행(예: 수능+개교기념일)은 JSON 배열로 집계해 "
        "조·중·석식 제공 여부(<code>O</code>/<code>X</code>)와 대조합니다.",
        tone="info",
    )

    sched_schools = get_schedule_schools(DB_PATH)
    sched_opts = ["ALL"] + [code for code, _ in sched_schools]
    sched_labels = {"ALL": "전체 실증 학교"}
    sched_labels.update({code: f"{name} ({code})" for code, name in sched_schools})

    sel_sched_code = st.selectbox(
        "검증 학교 선택",
        options=sched_opts,
        format_func=lambda k: sched_labels.get(k, k),
        key="sched_school_pick",
    )

    sched_rows = get_schedule_rows(sel_sched_code, DB_PATH)
    sched_table = []
    for r in sched_rows:
        day_pill = (
            status_pill("정상", "green")
            if int(r.get("is_normal_school_day") or 0) == 1
            else status_pill("휴업·준비", "amber")
        )
        api_pill = (
            status_pill("INFO-200", "gray")
            if r.get("api_result_code") == "INFO-200"
            else status_pill(str(r.get("api_result_code") or "INFO-000"), "green")
        )
        def _ox(v: object) -> str:
            if v is None:
                return "-"
            return status_pill("O", "green") if int(v) == 1 else status_pill("X", "coral")

        try:
            events = json.loads(r.get("event_names_json") or "[]")
            ev_text = ", ".join(str(x) for x in events) if events else "정상수업(일정없음)"
        except Exception:
            ev_text = str(r.get("event_names_json") or "-")

        sched_table.append(
            {
                "aa_ymd": r.get("aa_ymd"),
                "school_name": r.get("school_name_display"),
                "api_pill": api_pill,
                "day_pill": day_pill,
                "raw_row_count": r.get("raw_row_count"),
                "events": ev_text,
                "b": _ox(r.get("breakfast_served")),
                "l": _ox(r.get("lunch_served")),
                "d": _ox(r.get("dinner_served")),
            }
        )

    render_table_card(
        title="학사일정 ↔ 급식 제공 교차검증",
        subtitle="조·중·석식 제공 여부(O/X) 및 동일 일자 중복 행 집계",
        columns=[
            ("aa_ymd", "일자", False),
            ("school_name", "학교명", False),
            ("api_pill", "API 코드", False),
            ("day_pill", "구분", False),
            ("raw_row_count", "행수", True),
            ("events", "행사명 집계", False),
            ("b", "조식", False),
            ("l", "중식", False),
            ("d", "석식", False),
        ],
        rows=sched_table,
        right_badge=f"총 {len(sched_table):,}건",
        empty_text="적재된 학사일정 데이터가 없습니다.",
    )

    if sched_rows:
        with st.expander("원본 집계 JSON 보기 (event_names_json / sbtr_types_json)"):
            sample_json = [
                {
                    "aa_ymd": r["aa_ymd"],
                    "school_name": r["school_name_display"],
                    "neis_code": r["neis_code"],
                    "api_result_code": r["api_result_code"],
                    "event_names": r["event_names_json"],
                    "sbtr_types": r["sbtr_types_json"],
                }
                for r in sched_rows[:30]
            ]
            st.json(sample_json)


# ---------------------------------------------------------------------------
# Tab 4: 식단·원가 분석 (Layer A vs Layer B strict separation + ORPLC_INFO audit)
# ---------------------------------------------------------------------------
with tab4:
    render_callout(
        "Layer A (2025 결산 총액) vs Layer B (2026 경기 순수 식품비 단가) 엄격 분리",
        "<strong>학교알리미 결산 총액</strong>에는 식품비·운영비·인건비가 혼재되어 있으므로 "
        "<strong>순수 식품비 단가(원/식)</strong>와 절대 직접 합산·비교하지 않습니다. "
        "심층 식재료·감자 메뉴 빈도 시계열 분석은 Phase 2B에서 별도 확장 예정입니다.",
        tone="warn",
    )

    c_a, c_b = st.columns([1.05, 1.0], gap="medium")
    with c_a:
        level_rows = get_settlement_by_level(DB_PATH)
        level_table = [
            {
                "level_label": r["level_label"],
                "school_count": r["school_count"],
                "edu_office_amt": r["edu_office_amt"],
                "local_gov_amt": r["local_gov_amt"],
                "parent_amt": r["parent_amt"],
                "clean_total_amt": r["clean_total_amt"],
            }
            for r in level_rows
        ]
        render_table_card(
            title="Layer A · 학교급별 2025 정제 결산 (천원)",
            subtitle="100억 원 초과 단위 오기재 제외 · 재원별 분해",
            columns=[
                ("level_label", "학교급", False),
                ("school_count", "학교수", True),
                ("edu_office_amt", "교육청", True),
                ("local_gov_amt", "지자체", True),
                ("parent_amt", "보호자", True),
                ("clean_total_amt", "합계(정제)", True),
            ],
            rows=level_table,
            right_badge="결산 총액",
        )
    with c_b:
        unit_rows = get_unit_price_samples(DB_PATH)
        unit_table = [
            {
                "school_name": r["school_name"],
                "student_count": r["student_count"],
                "pure_food_cost_krw": r["pure_food_cost_krw"],
                "operating_cost_krw": r["operating_cost_krw"],
                "labor_cost_krw": r["labor_cost_krw"],
                "total_unit_price_krw": r["total_unit_price_krw"],
            }
            for r in unit_rows
        ]
        render_table_card(
            title="Layer B · 2026 경기 실측 단가 샘플 (원/식)",
            subtitle="식품비 · 운영비 · 인건비(별도 표기) 분리",
            columns=[
                ("school_name", "학교명", False),
                ("student_count", "학생수", True),
                ("pure_food_cost_krw", "식품비", True),
                ("operating_cost_krw", "운영비", True),
                ("labor_cost_krw", "인건비", True),
                ("total_unit_price_krw", "합계", True),
            ],
            rows=unit_table,
            right_badge="실측 샘플",
        )

    # Meal & ORPLC_INFO audit table
    meal_rows = get_meal_rows(limit=150, db_path=DB_PATH)
    meal_table = []
    meal_code_label = {"1": "조식", "2": "중식", "3": "석식"}
    for r in meal_rows:
        sig = str(r.get("potato_signal") or "none")
        sig_tone = "coral" if sig == "explicit" else ("amber" if sig in {"hidden", "ambiguous"} else "gray")
        orplc_flag = str(r.get("orplc_quality_flag") or "detailed")
        orplc_tone = "amber" if orplc_flag == "all_domestic_template" else "green"
        meal_table.append(
            {
                "meal_date": r.get("meal_date"),
                "school_name": r.get("school_name_display"),
                "meal_label": meal_code_label.get(str(r.get("meal_code") or ""), "-"),
                "menu_clean": (str(r.get("menu_clean") or "-"))[:90],
                "potato_pill": status_pill(sig, sig_tone),
                "orplc_clean": (str(r.get("orplc_clean") or "-"))[:110],
                "orplc_pill": status_pill(orplc_flag, orplc_tone),
            }
        )

    render_table_card(
        title="식단 정규화 · 원산지(ORPLC_INFO) 품질 점검",
        subtitle="G6 정제 결과 · 일괄 국내산 템플릿 탐지 (심층 식재료 시계열 분석은 Phase 2B 예정)",
        columns=[
            ("meal_date", "일자", False),
            ("school_name", "학교명", False),
            ("meal_label", "끼니", False),
            ("menu_clean", "정제 식단", False),
            ("potato_pill", "감자 시그널", False),
            ("orplc_clean", "원산지 정제", False),
            ("orplc_pill", "원산지 품질", False),
        ],
        rows=meal_table,
        right_badge=f"샘플 {len(meal_table):,}건",
        empty_text="적재된 식단 데이터가 없습니다.",
    )


# ---------------------------------------------------------------------------
# Tab 5: 데이터 품질 점검 (G1-G4 KPIs + UNMATCHED filter + Vendor Norm + Audit)
# ---------------------------------------------------------------------------
with tab5:
    render_kpi_grid(
        [
            {
                "label": "G1 · 단위 오기재 격리",
                "value": f"{guardrails['g1_unit_error_count']:,}교",
                "sub": "100억 원 초과 단위 오기재 격리(NULL)",
                "icon": "alert",
                "icon_color": DOT_CORAL,
            },
            {
                "label": "G2 · 비급식(코드 25)",
                "value": f"{guardrails['g2_non_meal_code25_count']:,}교",
                "sub": "삭제 금지 · is_meal_target=0 보존",
                "icon": "shield",
                "icon_color": FOREST_GREEN,
            },
            {
                "label": "G3 · 급식비율 > 100%",
                "value": f"{guardrails['g3_high_meal_ratio_count']:,}교",
                "sub": "교직원·다식 포함 추정 · 검증 유지",
                "icon": "percent",
                "icon_color": DOT_AMBER,
            },
            {
                "label": "G4 · 직영 인력 0명",
                "value": f"{guardrails['g4_zero_staff_direct_count']:,}교",
                "sub": "공동조리 · 미기재 추정 플래그",
                "icon": "users",
                "icon_color": DOT_AMBER,
            },
        ]
    )

    q_filter = st.selectbox(
        "점검 유형 필터",
        options=["ALL", "G1", "G2", "G3", "G4", "UNMATCHED"],
        format_func=lambda k: {
            "ALL": "전체 (상위 100건)",
            "G1": "G1 단위 오기재 (100억 원 초과)",
            "G2": "G2 비급식 (학교급코드 25)",
            "G3": "G3 급식비율 > 100%",
            "G4": "G4 인력 0명 직영",
            "UNMATCHED": "UNMATCHED 미매칭 (폐교·구교명)",
        }.get(k, k),
        key="quality_filter_pick",
    )

    q_rows = get_quality_rows(q_filter, limit=100, db_path=DB_PATH)
    q_table = []
    for r in q_rows:
        flags = []
        if int(r.get("unit_error_flag") or 0) == 1:
            flags.append(status_pill("G1", "coral"))
        if str(r.get("school_level_code") or "") == "25" or int(r.get("is_meal_target") or 0) == 0:
            flags.append(status_pill("G2", "gray"))
        if int(r.get("high_meal_ratio_flag") or 0) == 1:
            flags.append(status_pill("G3", "amber"))
        if int(r.get("has_zero_staff_direct_flag") or 0) == 1:
            flags.append(status_pill("G4", "amber"))
        if str(r.get("match_status") or "UNMATCHED") != "MATCHED":
            flags.append(status_pill("UNMATCHED", "coral"))
        q_table.append(
            {
                "schoolinfo_code": r["schoolinfo_code"],
                "school_name": r["school_name"],
                "region": r.get("region_patched") or "-",
                "meal_mode": r.get("meal_mode") or "-",
                "meal_ratio_pct": r.get("meal_ratio_pct"),
                "total_amt": r.get("total_amt"),
                "flag_html": flags[0] if flags else status_pill("OK", "green"),
            }
        )

    render_table_card(
        title="품질 가드레일 · 미매칭 상세 목록",
        subtitle=f"필터: {q_filter} · UNMATCHED {guardrails['unmatched_count']:,}교 · 비용 검토대상(소프트) {guardrails['cost_outlier_review_count']:,}교",
        columns=[
            ("schoolinfo_code", "정보공시 코드", False),
            ("school_name", "학교명", False),
            ("region", "지역", False),
            ("meal_mode", "급식방식", False),
            ("meal_ratio_pct", "급식비율(%)", True),
            ("total_amt", "원본 결산(천원)", True),
            ("flag_html", "대표 플래그", False),
        ],
        rows=q_table,
        right_badge=f"표시 {len(q_table):,}건",
        empty_text="해당 필터에 해당하는 학교가 없습니다.",
    )

    v_col, a_col = st.columns([1.0, 1.15], gap="medium")
    with v_col:
        vendors = get_vendor_norm_rows(limit=100, db_path=DB_PATH)
        render_table_card(
            title="위탁업체 정규화 사전 (ref_vendor_norm)",
            subtitle="중복 표기 통합 매핑 현황",
            columns=[
                ("raw_name", "원본명", False),
                ("canonical_name", "정규화명", False),
                ("business_group", "그룹", False),
            ],
            rows=vendors,
            right_badge=f"{len(vendors):,}건",
        )
    with a_col:
        audits = get_audit_log_rows(limit=30, db_path=DB_PATH)
        audit_table = []
        for a in audits:
            st_txt = str(a.get("status") or "SUCCESS")
            tone = "green" if st_txt == "SUCCESS" else ("amber" if st_txt in {"WARNING", "RATE_LIMITED"} else "coral")
            audit_table.append(
                {
                    "run_at": str(a.get("run_at") or "")[:16],
                    "pipeline_name": a.get("pipeline_name"),
                    "status_pill": status_pill(st_txt, tone),
                    "records_read": a.get("records_read"),
                    "records_written": a.get("records_written"),
                    "warnings_count": a.get("warnings_count"),
                }
            )
        render_table_card(
            title="ETL 감사 로그 (etl_audit_log)",
            subtitle="실행 이력 · 적재 건수 · 경고 수",
            columns=[
                ("run_at", "실행시각", False),
                ("pipeline_name", "파이프라인", False),
                ("status_pill", "상태", False),
                ("records_read", "읽기", True),
                ("records_written", "적재", True),
                ("warnings_count", "경고", True),
            ],
            rows=audit_table,
            right_badge=f"최근 {len(audit_table):,}건",
        )
