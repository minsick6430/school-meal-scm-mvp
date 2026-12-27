"""전국 학교급식 SCM 컨트롤타워 — v2.1.0 Full Redesign (Thin 5-Tab Router).

Architecture:
  - ui/styles.py       : Warm Ivory design tokens + CSS + single render_html() gate
  - ui/components.py   : Reusable SVG icons, KPI cards, bars, impact cards, tables
  - data_access/       : Read-only deterministic SQL query layer (Bug 1 & Bug 2 fixed)
  - app.py             : Thin 5-tab UI composition (all HTML routed via render_html())

Strict scope guardrails:
  - Never hardcode or display API keys.
  - Never overwrite or ship data/scm_mvp.db in code-only patches.
  - External wholesale price KPIs are excluded in Phase 1 MVP.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
import sys
from typing import Sequence

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_access.queries import (
    get_audit_log_rows,
    get_footer_metadata,
    get_g1_excess_summary,
    get_guardrail_counts,
    get_meal_rows,
    get_overview_kpis,
    get_quality_rows,
    get_region_calendar_summary,
    get_region_schools_with_neis,
    get_regional_per_student_budget,
    get_regional_summary,
    get_schedule_rows,
    get_schedule_schools,
    get_school_detail,
    get_settlement_by_level,
    get_vendor_norm_rows,
    resolve_db_path,
    search_schools,
)
from ui.components import (
    render_callout,
    render_footer_strip,
    render_guardrail_card,
    render_impact_cards,
    render_kpi_grid,
    render_regional_bars,
    render_school_detail_card,
    render_table_card,
    render_top_bar,
    status_pill,
)
from ui.styles import (
    BRONZE,
    DOT_AMBER,
    DOT_CORAL,
    FOREST_GREEN,
    GLOBAL_CSS,
    SOFT_AMBER_BG,
    SOFT_GREEN_BG,
    render_html,
)

st.set_page_config(
    page_title="전국 학교급식 SCM 컨트롤타워 v2.1",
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


def _render_chip_group(
    label: str,
    options: Sequence[tuple[str, str]],
    state_key: str,
    default_value: str = "ALL",
    cols_per_row: int = 6,
) -> str:
    """Render an interactive button/chip selector backed by st.session_state."""
    if state_key not in st.session_state:
        st.session_state[state_key] = default_value
    valid_keys = {k for k, _ in options}
    if st.session_state[state_key] not in valid_keys:
        st.session_state[state_key] = default_value

    render_html(f'<div class="scm-filter-label">{html.escape(label)}</div>')
    current = st.session_state[state_key]
    for start in range(0, len(options), cols_per_row):
        chunk = options[start : start + cols_per_row]
        cols = st.columns(cols_per_row, gap="small")
        for idx, (val, text) in enumerate(chunk):
            is_active = current == val
            if cols[idx].button(
                text,
                key=f"{state_key}_btn_{val}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                if st.session_state[state_key] != val:
                    st.session_state[state_key] = val
                    st.rerun()
    return str(st.session_state[state_key])


# Load read-only cached summaries
kpis = get_overview_kpis(DB_PATH)
regional_rows = get_regional_summary(DB_PATH)
guardrails = get_guardrail_counts(DB_PATH)
g1_summary = get_g1_excess_summary(DB_PATH)
footer_meta = get_footer_metadata(DB_PATH)

render_top_bar(
    title="전국 학교급식 SCM 컨트롤타워",
    subtitle="2026 공시 · 2025 결산 · NEIS 실증 연동 (Layer A/B 엄격 분리)",
    badges=[
        ("읽기 전용 스냅샷", "lock", "green"),
        ("감시 6항목", "bell", "gray"),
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
# Tab 1: 종합 상황판 (restored mockup contrast + Top 10 / 17 expander + fixed KPIs)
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
                "icon_bg": SOFT_GREEN_BG,
            },
            {
                "label": "2025 결산 총액(정제)",
                "value": f"{kpis['clean_total_jo_krw']:.2f}조 원",
                "sub": f"100억 원 초과 오기재 제외 · {kpis['clean_school_count']:,}개교 합산",
                "icon": "won",
                "icon_color": FOREST_GREEN,
                "icon_bg": SOFT_GREEN_BG,
            },
            {
                "label": "NEIS 코드 매칭률",
                "value": f"{kpis['match_rate_pct']:.2f}%",
                "value_color": FOREST_GREEN,
                "sub": f"{kpis['matched_schools']:,} / {kpis['total_schools']:,}교 브리지 연동",
                "icon": "bridge",
                "icon_color": FOREST_GREEN,
                "icon_bg": SOFT_GREEN_BG,
            },
            {
                "label": "조리원 1인당 학생",
                "value": f"{kpis['gyeonggi_stu_per_staff']:.1f}명",
                "value_color": BRONZE,
                "sub": f"경기 기준 · 전국 {kpis['national_stu_per_staff']:.1f}명 (인력>0교, 전체학생÷조리인력)",
                "icon": "users",
                "icon_color": BRONZE,
                "icon_bg": SOFT_AMBER_BG,
            },
        ]
    )

    col_left, col_right = st.columns([1.85, 1.0], gap="medium")
    with col_left:
        max_school_scale = max((int(r["school_count"]) for r in regional_rows), default=1)
        top10 = regional_rows[:10]
        render_regional_bars(
            top10,
            title="시도교육청 학교 수 · 직영 비중 (상위 10개)",
            subtitle="실제 DB 17개 시도 집계 · 전남(Q10) / 광주(F10) 분리",
            max_scale=max_school_scale,
        )
        if len(regional_rows) > 10:
            with st.expander(f"전체 17개 시도교육청 보기 ({len(regional_rows)}개 시도)", expanded=False):
                render_regional_bars(
                    regional_rows,
                    title="전체 17개 시도교육청 학교 수 · 직영 비중",
                    subtitle="전체 시도 기준 정렬",
                    max_scale=max_school_scale,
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

    cls_tag = "실DB 집계" if kpis["classroom_source"] == "live_db" else "검증 기준선"
    render_footer_strip(
        [
            f"전국 직영 비중 <strong>{kpis['direct_pct']:.1f}%</strong>",
            f"경기 교실배식 <strong>{kpis['gyeonggi_classroom_pct']:.1f}%</strong> (전국 {kpis['national_classroom_pct']:.1f}% · {cls_tag})",
            f"최근 ETL: <strong>{html.escape(footer_meta['last_pipeline'])}</strong> ({html.escape(footer_meta['last_run_at'])})",
            "재원: 교육청·지자체·보호자·기타",
        ]
    )


# ---------------------------------------------------------------------------
# Tab 2: 전국 학교 탐색 (Zero dropdowns — 3-step interactive chip buttons)
# ---------------------------------------------------------------------------
with tab2:
    # Step 1: [전체] + 17 시도교육청 chip grid
    office_chips = [("ALL", f"전체 ({kpis['total_schools']:,})")] + [
        (r["atpt_code"], f"{r['short_name']} ({r['school_count']:,})")
        for r in regional_rows
    ]
    sel_office = _render_chip_group(
        "1단계 · 시도교육청 선택",
        office_chips,
        state_key="exp_office",
        default_value="ALL",
        cols_per_row=6,
    )

    # Step 2: 학교급 chip row
    sel_level = _render_chip_group(
        "2단계 · 학교급 선택",
        [
            ("ALL", "전체"),
            ("02", "초등학교"),
            ("03", "중학교"),
            ("04", "고등학교"),
            ("25", "코드 25(비급식)"),
        ],
        state_key="exp_level",
        default_value="ALL",
        cols_per_row=6,
    )

    # Step 3: 급식방식 & 매칭상태 chip rows
    c_m1, c_m2 = st.columns([1.2, 1.0], gap="medium")
    with c_m1:
        sel_mode = _render_chip_group(
            "3단계 · 급식방식",
            [
                ("ALL", "전체"),
                ("직영", "직영"),
                ("위탁", "위탁(일부·전부)"),
                ("공동조리", "공동조리 추정"),
                ("비급식", "비급식"),
            ],
            state_key="exp_mode",
            default_value="ALL",
            cols_per_row=5,
        )
    with c_m2:
        sel_match = _render_chip_group(
            "3단계 · NEIS 매칭상태",
            [
                ("ALL", "전체"),
                ("MATCHED", "MATCHED"),
                ("UNMATCHED", "UNMATCHED"),
                ("REVIEW_REQUIRED", "REVIEW"),
            ],
            state_key="exp_match",
            default_value="ALL",
            cols_per_row=4,
        )

    q_text = st.text_input(
        "학교명 / 지역 / 코드 검색",
        placeholder="예: 이천고, 목포시, 강진군, 7530112",
        key="exp_search_query",
    )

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
        subtitle="상단 칩 버튼을 눌러 시도·학교급·급식방식·매칭상태를 즉시 조합하세요",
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
            "선택 학교 상세 드릴다운",
            options=pick_options,
            format_func=lambda k: pick_labels.get(k, k),
            key="exp_detail_pick",
        )
        detail = get_school_detail(selected_sc, DB_PATH)
        if detail:
            render_school_detail_card(detail)


# ---------------------------------------------------------------------------
# Tab 3: 수요 캘린더 (Regional 시·군·구 default view -> drilldown on demand)
# ---------------------------------------------------------------------------
with tab3:
    render_callout(
        "지역별 학사일정 · NEIS 수집 현황 요약 (INFO-200 정상등교 규칙)",
        "평상시에는 <strong>17개 시도 → 시·군·구</strong>별 학교 수·급식방식·NEIS 연동 현황을 한눈에 보여줍니다. "
        "아직 NEIS 실데이터가 수집되지 않은 지역은 <code>NEIS 수집 대기</code> 상태로 투명하게 표시합니다.",
        tone="info",
    )

    cal_office_chips = [("ALL", "전체 시도")] + [
        (r["atpt_code"], r["short_name"]) for r in regional_rows
    ]
    sel_cal_office = _render_chip_group(
        "시도교육청 선택 (지역별 집계)",
        cal_office_chips,
        state_key="cal_office",
        default_value="ALL",
        cols_per_row=9,
    )

    reg_cal_rows = get_region_calendar_summary(sel_cal_office, DB_PATH)
    cal_table = []
    for r in reg_cal_rows[:120]:
        synced = int(r["neis_synced_schools"])
        st_pill = status_pill(f"수집 완료 ({synced}교)", "green") if synced > 0 else status_pill("NEIS 수집 대기", "gray")
        sched_txt = f"정상 {r['normal_days']} / 휴업 {r['off_days']}" if synced > 0 else "-"
        cal_table.append(
            {
                "office_short": r["office_short"],
                "sigungu": r["sigungu"],
                "school_count": r["school_count"],
                "mode_summary": f"직영 {r['direct_count']} · 위탁 {r['consign_count']}",
                "neis_synced_schools": synced,
                "sched_summary": sched_txt,
                "status_pill": st_pill,
            }
        )

    render_table_card(
        title="시·군·구 지역별 학교 · NEIS 학사일정 현황",
        subtitle="NEIS 수집 완료 지역 우선 정렬 (시도 선택 시 하위 시·군·구 집중 조회)",
        columns=[
            ("office_short", "시도", False),
            ("sigungu", "시·군·구", False),
            ("school_count", "학교 수", True),
            ("mode_summary", "직영 · 위탁", False),
            ("neis_synced_schools", "NEIS 수집교", True),
            ("sched_summary", "최근 학사일정(일)", False),
            ("status_pill", "수집 상태", False),
        ],
        rows=cal_table,
        right_badge=f"지역 {len(reg_cal_rows):,}곳 (표시 {len(cal_table):,}곳)",
        empty_text="선택한 시도의 지역 집계 데이터가 없습니다.",
    )

    # Drilldown section (on-demand only)
    with st.expander("상세 학사일정 · 급식 교차검증 보기 (지역·학교 드릴다운)", expanded=False):
        if reg_cal_rows:
            sg_opts = [(f"{r['atpt_code']}|{r['sigungu']}", f"{r['office_short']} {r['sigungu']} ({r['school_count']}교)") for r in reg_cal_rows[:100]]
            sg_labels = dict(sg_opts)
            picked_sg = st.selectbox(
                "지역(시·군·구) 학교 목록 조회",
                options=[k for k, _ in sg_opts],
                format_func=lambda k: sg_labels.get(k, k),
                key="cal_sg_pick",
            )
            p_off, p_sg = picked_sg.split("|", 1)
            sg_schools = get_region_schools_with_neis(p_off, p_sg, limit=50, db_path=DB_PATH)
            sg_school_table = [
                {
                    "school_name": s["school_name"],
                    "sd_schul_code": s["sd_schul_code"],
                    "meal_mode": s["meal_mode"],
                    "sched_days": s["sched_days"],
                    "sync_pill": status_pill("수집 완료", "green") if s["sched_days"] > 0 else status_pill("NEIS 수집 대기", "gray"),
                }
                for s in sg_schools
            ]
            render_table_card(
                title=f"{p_sg} 소속 학교 NEIS 연동 현황",
                subtitle="수집 대기 지역은 etl/fetch_neis.py로 추가 수집 가능",
                columns=[
                    ("school_name", "학교명", False),
                    ("sd_schul_code", "NEIS 코드", False),
                    ("meal_mode", "급식방식", False),
                    ("sched_days", "수집 일수", True),
                    ("sync_pill", "상태", False),
                ],
                rows=sg_school_table,
                right_badge=f"{len(sg_school_table)}교",
            )

        sched_schools = get_schedule_schools(DB_PATH)
        sched_opts = ["ALL"] + [code for code, _ in sched_schools]
        sched_labels = {"ALL": "전체 수집 학교"}
        sched_labels.update({code: f"{name} ({code})" for code, name in sched_schools})
        sel_sched_code = st.selectbox(
            "교차검증 학교 선택 (NEIS 수집 완료 학교)",
            options=sched_opts,
            format_func=lambda k: sched_labels.get(k, k),
            key="cal_sched_school_pick",
        )
        sched_rows = get_schedule_rows(sel_sched_code, DB_PATH)
        sched_table = []
        for r in sched_rows:
            day_pill = status_pill("정상", "green") if int(r.get("is_normal_school_day") or 0) == 1 else status_pill("휴업·준비", "amber")
            api_pill = status_pill("INFO-200", "gray") if r.get("api_result_code") == "INFO-200" else status_pill(str(r.get("api_result_code") or "INFO-000"), "green")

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
            st.json(
                [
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
            )


# ---------------------------------------------------------------------------
# Tab 4: 식단·원가 분석 (Layer A + 17개 시도 학생 1인당 예산 + 원산지 구분 배지)
# ---------------------------------------------------------------------------
with tab4:
    render_callout(
        "Layer A (2025 결산 총액) · 전국 17개 시도 학생 1인당 연간 급식 예산 분석",
        "<strong>100억 원 초과 단위 오기재 격리(G1)</strong> 및 <strong>제외여부=Y(G5)</strong> 규칙을 일관 적용한 "
        "전국 DB 기반 재원별(교육청·지자체·보호자·합계) 분석입니다. "
        "심층 식재료 시계열 분석은 Phase 2B에서 별도 확장 예정입니다.",
        tone="warn",
    )

    level_rows = get_settlement_by_level(DB_PATH)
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
        rows=level_rows,
        right_badge="결산 총액",
    )

    reg_budget_rows = get_regional_per_student_budget(DB_PATH)
    render_table_card(
        title="17개 시도별 학생 1인당 연간 급식 예산 (재원별 · 원/명)",
        subtitle="정제 결산 기준 (제외여부=N, 100억 원 이하, 학생수 > 0 학교 합산 ÷ 전체 학생수)",
        columns=[
            ("short_name", "시도", False),
            ("school_count", "학교수", True),
            ("students", "학생수", True),
            ("edu_per_student_krw", "교육청(원)", True),
            ("local_per_student_krw", "지자체(원)", True),
            ("parent_per_student_krw", "보호자(원)", True),
            ("total_per_student_krw", "합계(원/명)", True),
        ],
        rows=reg_budget_rows,
        right_badge=f"{len(reg_budget_rows)}개 시도",
        empty_text="시도별 예산 집계 데이터가 없습니다.",
    )

    # Meal & ORPLC_INFO audit table with 국내산 / 수입산 / 혼합 / 미표기 badge
    meal_rows = get_meal_rows(limit=150, db_path=DB_PATH)
    meal_table = []
    meal_code_label = {"1": "조식", "2": "중식", "3": "석식"}
    origin_tone_map = {
        "국내산": "green",
        "수입산": "coral",
        "혼합": "amber",
        "미표기": "gray",
    }
    for r in meal_rows:
        sig = str(r.get("potato_signal") or "none")
        sig_tone = "coral" if sig == "explicit" else ("amber" if sig in {"hidden", "ambiguous"} else "gray")
        orplc_flag = str(r.get("orplc_quality_flag") or "detailed")
        orplc_tone = "amber" if orplc_flag == "all_domestic_template" else "green"
        comp = str(r.get("origin_composition") or "미표기")
        meal_table.append(
            {
                "meal_date": r.get("meal_date"),
                "school_name": r.get("school_name_display"),
                "meal_label": meal_code_label.get(str(r.get("meal_code") or ""), "-"),
                "menu_clean": (str(r.get("menu_clean") or "-"))[:80],
                "potato_pill": status_pill(sig, sig_tone),
                "origin_comp_pill": status_pill(comp, origin_tone_map.get(comp, "gray")),
                "orplc_clean": (str(r.get("orplc_clean") or "-"))[:95],
                "orplc_pill": status_pill(orplc_flag, orplc_tone),
            }
        )

    render_table_card(
        title="식단 정규화 · 원산지(ORPLC_INFO) 품질 점검",
        subtitle="원산지 구성비(국내산/수입산/혼합/미표기) 배지 및 일괄 국내산 템플릿 탐지",
        columns=[
            ("meal_date", "일자", False),
            ("school_name", "학교명", False),
            ("meal_label", "끼니", False),
            ("menu_clean", "정제 식단", False),
            ("potato_pill", "감자 시그널", False),
            ("origin_comp_pill", "원산지 구분", False),
            ("orplc_clean", "원산지 정제", False),
            ("orplc_pill", "원산지 품질", False),
        ],
        rows=meal_table,
        right_badge=f"샘플 {len(meal_table):,}건",
        empty_text="적재된 식단 데이터가 없습니다.",
    )


# ---------------------------------------------------------------------------
# Tab 5: 데이터 품질 점검 ("So What" operational impact + collapsed Audit Log)
# ---------------------------------------------------------------------------
with tab5:
    g1_eok = g1_summary["g1_excess_eok_krw"]
    g1_pct = g1_summary["distortion_pct"]
    g1_impact_text = (
        f"+{g1_eok:,}억 원(+{g1_pct:.1f}%) 총액 왜곡 차단 — 천원 단위 원/식 오기재 학교 격리"
        if g1_eok > 0
        else "100억 원 초과 단위 오기재 학교 없음 (총액 정상)"
    )

    render_impact_cards(
        [
            {
                "title": f"G1 · 단위 오기재 격리 ({guardrails['g1_unit_error_count']:,}교)",
                "badge": "재정 왜곡 차단",
                "tone": "coral",
                "impact": g1_impact_text,
            },
            {
                "title": f"G2 · 비급식 코드 25 ({guardrails['g2_non_meal_code25_count']:,}교)",
                "badge": "분모 정확도",
                "tone": "gray",
                "impact": "방송통신중 제외로 학교당 평균·예산 분모 정확도 확보 (삭제 없이 보존)",
            },
            {
                "title": f"G3 · 급식비율 > 100% ({guardrails['g3_high_meal_ratio_count']:,}교)",
                "badge": "실수요 보존",
                "tone": "amber",
                "impact": "교직원·다식 포함 학교 보존으로 실제 식수 누락 방지 (100% 절삭 금지)",
            },
            {
                "title": f"G4 · 직영 인력 0명 ({guardrails['g4_zero_staff_direct_count']:,}교)",
                "badge": "영업·물류 타깃",
                "tone": "amber",
                "impact": "공동조리·운반급식 추정 거점 식별 (공급·물류 영업 타깃 발굴)",
            },
            {
                "title": f"지역 결측 자동 보정 ({guardrails['region_patched_count']:,}교)",
                "badge": "지리 정합성",
                "tone": "green",
                "impact": "시도교육청·타 시트 교차 보정으로 17개 시도 통계 누락 방지",
            },
            {
                "title": f"NEIS 미매칭 검토 ({guardrails['unmatched_count']:,}교)",
                "badge": "폐교·구교명",
                "tone": "coral" if guardrails["unmatched_count"] > 0 else "green",
                "impact": "폐교·통합·구교명 잔존 학교를 분리 표기해 실시간 API 오류 방지",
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
            "G4": "G4 인력 0명 직영 (공동조리 추정)",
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

    # Collapsed by default (per v2.1.0 spec)
    with st.expander("ETL 감사 로그 보기 (etl_audit_log)", expanded=False):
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
