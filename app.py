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
import streamlit.components.v1 as st_components

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_access.queries import (
    get_audit_log_rows,
    get_demand_calendar_overview,
    get_school_demand_heatmap,
    get_t3_available_periods,
    get_t3_mockup_bundle,
    get_footer_metadata,
    get_period_selector_meta,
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
    get_t4_origin_summary,
    get_t4_settlement_bundle,
    get_t5_quality_bundle,
    query_t5_drilldown_page,
    query_t4_meal_origin_page,
    get_vendor_norm_rows,
    get_db_mtime,
    resolve_db_path,
    search_schools,
)
from ui.components import (
    render_callout,
    render_footer_strip,
    render_period_selector_bar,
    render_guardrail_card,
    render_impact_cards,
    render_kpi_grid,
    render_regional_bars,
    get_explorer_excel_cached,
    build_page_numbers,
    build_explorer_row_html,
    render_explorer_table_card,
    render_explorer_table_header,
    render_school_detail_card,
    build_fast10_detail_iframe_doc,
    build_fast10_table_iframe_doc,
    render_school_detail_card_v2,
    render_table_card,
    render_t3_day_detail_card,
    render_t3_heatmap_card,
    render_t3_overview_card,
    build_t3_excel_bytes,
    render_t3_regional_coverage_card,
    render_t3_v251_calendar_panel,
    render_t3_v251_kpi_row,
    render_t3_v251_region_rows,
    render_t4_origin_kpis_and_bar,
    render_t4_origin_table,
    render_t4_regional_budget_chart,
    render_t4_settlement_card,
    render_t4_top_row_grid,
    render_t5_bottom_grid,
    render_t5_drilldown_table,
    render_t5_guardrail_card_preview,
    render_t5_kpi_row,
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



if hasattr(st, "fragment"):
    _st_fragment = st.fragment
else:
    def _st_fragment(fn):  # type: ignore[misc]
        return fn


def _rerun_fragment() -> None:
    try:
        st.rerun(scope="fragment")  # type: ignore[call-arg]
    except TypeError:
        st.rerun()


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
period_meta = get_period_selector_meta(DB_PATH)
if 'selected_ym' not in st.session_state:
    st.session_state['selected_ym'] = period_meta.get('default_ym') or '2025-12'

render_top_bar(
    title="전국 학교급식 SCM 컨트롤타워",
    version_badge="v2.1 · 실데이터",
    status_badge="읽기 전용 · 2026 공시/NEIS",
    date_text="2026.12.27",
    bell_count=6,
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
# Tab 1: 종합 상황판 (1:1 approved mockup visual polish — live DB values)
# ---------------------------------------------------------------------------
with tab1:
    render_kpi_grid(
        [
            {
                "label": "급식 대상 학교",
                "value": f"{kpis['meal_target_schools']:,}개교",
                "sub": f"전체 {kpis['total_schools']:,}교 · 방송통신중 {kpis['non_meal_code25']:,}교 분리",
                "icon": "school",
                "icon_color": "#4E5B53",
            },
            {
                "label": "2025 결산 총액(정제)",
                "value": f"{kpis['clean_total_jo_krw']:.2f}조 원",
                "sub": f"단위 오류 {guardrails['g1_unit_error_count']:,}교 격리",
                "icon": "won",
                "icon_color": "#4E5B53",
            },
            {
                "label": "NEIS 코드 매칭률",
                "value": f"{kpis['match_rate_pct']:.2f}%",
                "value_color": FOREST_GREEN,
                "sub": f"{kpis['matched_schools']:,} / {kpis['total_schools']:,}교 완료",
                "icon": "bridge",
                "icon_color": "#4E5B53",
            },
            {
                "label": "조리원 1인당 학생",
                "value": f"경기 {kpis['gyeonggi_stu_per_staff']:.1f}명",
                "value_color": BRONZE,
                "sub": f"전국 평균 {kpis['national_stu_per_staff']:.1f}명 · 인력>0교",
                "icon": "users",
                "icon_color": "#4E5B53",
            },
        ]
    )

    col_left, col_right = st.columns([1.82, 1.0], gap="medium")
    with col_left:
        max_school_scale = max((int(r["school_count"]) for r in regional_rows), default=1)
        top10 = regional_rows[:10]
        render_regional_bars(
            top10,
            title="17개 시도교육청 학교 수 · 직영 비중",
            subtitle="",
            max_scale=max_school_scale,
            direct_pct_overall=kpis["direct_pct"],
        )
        if len(regional_rows) > 10:
            with st.expander(f"전체 17개 시도교육청 보기 ({len(regional_rows)}개 시도)", expanded=False):
                render_regional_bars(
                    regional_rows,
                    title="전체 17개 시도교육청 학교 수 · 직영 비중",
                    subtitle="",
                    max_scale=max_school_scale,
                    direct_pct_overall=kpis["direct_pct"],
                )

    with col_right:
        gr_items = [
            {
                "badge": "단위 오류",
                "label": "100억 초과",
                "count_text": f"{guardrails['g1_unit_error_count']:,}교",
                "tone": "coral",
                "dot_tone": "coral",
            },
            {
                "badge": "비급식",
                "label": "방송통신중",
                "count_text": f"{guardrails['g2_non_meal_code25_count']:,}교 보존",
                "tone": "amber",
                "dot_tone": "amber",
            },
            {
                "badge": "검증 유지",
                "label": "급식비율 >100%",
                "count_text": f"{guardrails['g3_high_meal_ratio_count']:,}교",
                "tone": "green",
                "dot_tone": "green",
            },
            {
                "badge": "공동조리",
                "label": "직영 인력 0명",
                "count_text": f"{guardrails['g4_zero_staff_direct_count']:,}교",
                "tone": "amber",
                "dot_tone": "amber",
            },
            {
                "badge": "지역 보정",
                "label": "결측 보정",
                "count_text": f"{guardrails['region_patched_count']:,}교",
                "tone": "green",
                "dot_tone": "green",
            },
            {
                "badge": "미매칭",
                "label": "폐교·구교명",
                "count_text": f"{guardrails['unmatched_count']:,}교",
                "tone": "coral",
                "dot_tone": "coral",
            },
        ]
        render_guardrail_card(
            gr_items,
            title="데이터 품질 · 브리지 가드레일",
            subtitle="",
            badge_text="6항목 감시",
        )

    render_footer_strip(
        [
            f"전국 직영 <strong>{kpis['direct_pct']:.1f}%</strong>",
            f"경기 교실배식 <strong>{kpis['gyeonggi_classroom_pct']:.1f}%</strong>",
            "재원 비중: 교육청 / 지자체 / 보호자 / 기타",
            f"기준시점: 2025 결산 / 2026 공시 / 최근 ETL {html.escape(footer_meta['last_run_at'])}",
        ]
    )


# ---------------------------------------------------------------------------
# Tab 2: 전국 학교 탐색 (v2.2.1 .st-key-* fix, inline labels, CSV in header)
# ---------------------------------------------------------------------------
def _render_t2_segmented(
    label: str,
    options: Sequence[tuple[str, str]],
    state_key: str,
    key_prefix: str,
    track_key: str,
    default_value: str = "ALL",
) -> str:
    """Inline-label cream-track segmented control styled via direct .st-key-* selectors."""
    if state_key not in st.session_state:
        st.session_state[state_key] = default_value
    valid_keys = {k for k, _ in options}
    if st.session_state[state_key] not in valid_keys:
        st.session_state[state_key] = default_value

    with st.container(key=f"t2_seg_item_{key_prefix}"):
        lbl_col, trk_col = st.columns([0.16, 0.84], gap="small")
        with lbl_col:
            render_html(f'<div class="scm-t2-seg-inline-lbl">{html.escape(label)}</div>')
        with trk_col:
            current = st.session_state[state_key]
            with st.container(key=track_key):
                cols = st.columns(len(options), gap="small")
                for idx, (val, text) in enumerate(options):
                    is_active = current == val
                    if cols[idx].button(
                        text,
                        key=f"{key_prefix}_{val}",
                        type="primary" if is_active else "secondary",
                        use_container_width=True,
                    ):
                        if st.session_state[state_key] != val:
                            st.session_state[state_key] = val
                            st.session_state["exp_page"] = 1
                            st.rerun()
    return str(st.session_state[state_key])


def _reset_tab2_filters() -> None:
    """Safe on_click callback: resets all Tab 2 filter/widget states before script rerun."""
    st.session_state["exp_office"] = "ALL"
    st.session_state["exp_level"] = "ALL"
    st.session_state["exp_mode"] = "ALL"
    st.session_state["exp_match"] = "ALL"
    st.session_state["exp_choseong"] = "ALL"
    st.session_state["exp_search_query"] = ""
    st.session_state["exp_last_query"] = ""
    st.session_state["exp_page"] = 1
    st.session_state["exp_detail_pick"] = None
    st.session_state["t2_xl_ready_sig"] = None
    st.session_state["t2_xl_payload"] = None


with tab2:
    # v2.4.1: Native Streamlit (0% iframe blank-screen risk) + fixed 10 rows + @st.fragment + lazy Excel
    for _k, _v in [
        ("exp_office", "ALL"),
        ("exp_level", "ALL"),
        ("exp_mode", "ALL"),
        ("exp_match", "ALL"),
        ("exp_choseong", "ALL"),
        ("exp_page", 1),
    ]:
        if _k not in st.session_state:
            st.session_state[_k] = _v

    PAGE_SIZE = 10

    # 1. Single White Filter Card
    with st.container(border=True, key="t2_filter_card"):
        h_left, h_right = st.columns([1.45, 1.0], gap="medium")
        with h_left:
            _badge_slot = st.empty()
        with h_right:
            q_text = st.text_input(
                "학교명 · 지역 · 코드 검색",
                placeholder="학교명, NEIS 코드, 지역 검색...",
                key="exp_search_query",
                label_visibility="collapsed",
            )

        render_html('<div class="scm-t2-divider"></div>')

        _SIDO_ORDER = [
            "B10", "C10", "D10", "E10", "F10", "G10", "H10", "I10",
            "J10", "K10", "M10", "N10", "P10", "Q10", "R10", "S10", "T10",
        ]
        _reg_by_code = {r["atpt_code"]: str(r["short_name"]) for r in regional_rows}
        with st.container(key="t2_sido_row"):
            off_lbl_col, off_grid_col = st.columns([0.07, 0.93], gap="small")
            with off_lbl_col:
                render_html('<div class="scm-t2-row-label">시도교육청</div>')
            with off_grid_col:
                office_chips = [("ALL", "전체")] + [
                    (c, _reg_by_code[c]) for c in _SIDO_ORDER if c in _reg_by_code
                ]
                with st.container(key="t2_sido_wrap"):
                    cur_off = st.session_state["exp_office"]
                    chip_cols = st.columns(len(office_chips), gap="small")
                    for ci, (val, label_txt) in enumerate(office_chips):
                        if chip_cols[ci].button(
                            label_txt,
                            key=f"t2_sido_{val}",
                            type="primary" if cur_off == val else "secondary",
                            use_container_width=False,
                        ):
                            if st.session_state["exp_office"] != val:
                                st.session_state["exp_office"] = val
                                st.session_state["exp_page"] = 1
                                st.rerun()

        with st.container(key="t2_seg_row"):
            seg1, seg2, seg3 = st.columns([1.0, 1.0, 1.0], gap="small")
            with seg1:
                sel_level = _render_t2_segmented(
                    "학교급",
                    [("ALL", "전체"), ("02", "초"), ("03", "중"), ("04", "고"), ("25", "코드 25")],
                    state_key="exp_level",
                    key_prefix="t2_lvl",
                    track_key="t2_track_lvl",
                )
            with seg2:
                sel_mode = _render_t2_segmented(
                    "급식방식",
                    [("ALL", "전체"), ("직영", "직영"), ("위탁", "위탁"), ("공동조리", "공동조리"), ("비급식", "비급식")],
                    state_key="exp_mode",
                    key_prefix="t2_meal",
                    track_key="t2_track_meal",
                )
            with seg3:
                sel_match = _render_t2_segmented(
                    "매칭",
                    [("ALL", "전체"), ("MATCHED", "MATCHED"), ("UNMATCHED", "UNMATCHED"), ("REVIEW_REQUIRED", "REVIEW")],
                    state_key="exp_match",
                    key_prefix="t2_match",
                    track_key="t2_track_match",
                )

    if st.session_state.get("exp_last_query", "") != q_text:
        st.session_state["exp_last_query"] = q_text
        st.session_state["exp_page"] = 1

    sel_office = st.session_state["exp_office"]
    sel_choseong = st.session_state.get("exp_choseong", "ALL")
    _db_mtime = get_db_mtime(DB_PATH)
    _req_page = max(1, int(st.session_state["exp_page"]))
    res = search_schools(
        office=sel_office,
        level_code=sel_level,
        meal_mode=sel_mode,
        match_status=sel_match,
        query=q_text,
        limit=PAGE_SIZE,
        offset=(_req_page - 1) * PAGE_SIZE,
        db_path=DB_PATH,
        choseong=sel_choseong,
    )
    total_found = res["total_count"]
    total_pages = max(1, (total_found + PAGE_SIZE - 1) // PAGE_SIZE)
    cur_page = min(_req_page, total_pages)
    if cur_page != _req_page:
        st.session_state["exp_page"] = cur_page
        res = search_schools(
            office=sel_office,
            level_code=sel_level,
            meal_mode=sel_mode,
            match_status=sel_match,
            query=q_text,
            limit=PAGE_SIZE,
            offset=(cur_page - 1) * PAGE_SIZE,
            db_path=DB_PATH,
            choseong=sel_choseong,
        )
    with _badge_slot.container():
        render_html(
            f"""
            <div style="padding-top:2px;">
              <div class="scm-t2-card-title-row">
                <span class="scm-t2-card-title">탐색 필터</span>
                <span class="scm-t2-count-badge">{total_found:,}개교</span>
              </div>
              <div class="scm-t2-card-sub">시도 · 학교급 · 급식방식 · 매칭 상태로 즉시 필터링</div>
            </div>
            """
        )
    matched_list = res["rows"]
    budget_p99 = int(res.get("budget_p99") or 1)

    # Reset lazy Excel prepared state automatically when filters change
    _xl_sig = (_db_mtime, sel_office, sel_level, sel_mode, sel_match, q_text, sel_choseong)
    if st.session_state.get("t2_xl_ready_sig") != _xl_sig:
        st.session_state["t2_xl_ready_sig"] = None
        st.session_state["t2_xl_payload"] = None

    # 2. White Paginated Table Card (seamless Header + Fragment Body; Detail Card OUTSIDE!)
    with st.container(key="t2_table_card_hdr"):
        th_l, th_r = st.columns([0.62, 0.38], gap="small")
        with th_l:
            render_html(
                f"""
                <div style="padding-top:4px;">
                  <div class="scm-t2-card-title-row">
                    <span class="scm-t2-card-title">전국 학교 탐색 목록</span>
                    <span class="scm-t2-inline-sub">{kpis['total_schools']:,}개교 중 필터 검색 {res['total_count']:,}개</span>
                  </div>
                </div>
                """
            )
        with th_r:
            with st.container(key="t2_hdr_btns"):
                hb_dl, hb_rs = st.columns([1.0, 1.0], gap="small")
                with hb_dl:
                    if st.session_state.get("t2_xl_ready_sig") == _xl_sig and st.session_state.get("t2_xl_payload"):
                        _xl_bytes, _xl_name, _xl_mime = st.session_state["t2_xl_payload"]
                        st.download_button(
                            label="파일 저장 (.xlsx)",
                            data=_xl_bytes,
                            file_name=_xl_name,
                            mime=_xl_mime,
                            disabled=(res["total_count"] == 0),
                            use_container_width=False,
                            key="t2_csv_dl",
                        )
                    else:
                        if st.button(
                            "엑셀 다운로드",
                            key="t2_xl_prepare",
                            disabled=(res["total_count"] == 0),
                            use_container_width=False,
                        ):
                            _xl_payload = get_explorer_excel_cached(
                                _db_mtime,
                                sel_office,
                                sel_level,
                                sel_mode,
                                sel_match,
                                q_text,
                                DB_PATH,
                                sel_choseong,
                            )
                            st.session_state["t2_xl_ready_sig"] = _xl_sig
                            st.session_state["t2_xl_payload"] = _xl_payload
                            st.rerun()
                with hb_rs:
                    st.button(
                        "필터 초기화",
                        key="t2_reset_btn",
                        on_click=_reset_tab2_filters,
                        use_container_width=False,
                    )

        render_html('<div class="scm-t2-divider" style="margin-bottom:8px;"></div>')

        _CHO_LIST = ["전체", "ㄱ", "ㄴ", "ㄷ", "ㄹ", "ㅁ", "ㅂ", "ㅅ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
        with st.container(key="t2_cho_bar"):
            cho_cols = st.columns(len(_CHO_LIST), gap="small")
            for _ci, _ch_lbl in enumerate(_CHO_LIST):
                _ch_val = "ALL" if _ch_lbl == "전체" else _ch_lbl
                if cho_cols[_ci].button(
                    _ch_lbl,
                    key=f"t2_cho_{_ch_val}",
                    type="primary" if sel_choseong == _ch_val else "secondary",
                    use_container_width=False,
                ):
                    if st.session_state.get("exp_choseong", "ALL") != _ch_val:
                        st.session_state["exp_choseong"] = _ch_val
                        st.session_state["exp_page"] = 1
                        st.rerun()

    _page_codes = [str(r["schoolinfo_code"]) for r in matched_list]
    _details_by_code: dict[str, dict] = {}
    _active_code = ""
    _channel_id = ""
    if _page_codes:
        _cur_pick = str(st.session_state.get("exp_detail_pick") or "")
        _active_code = _cur_pick if _cur_pick in _page_codes else _page_codes[0]
        if st.session_state.get("exp_detail_pick") != _active_code:
            st.session_state["exp_detail_pick"] = _active_code
        for _sc in _page_codes:
            _d = get_school_detail(_sc, DB_PATH)
            if _d:
                _details_by_code[_sc] = _d
        import hashlib as _hl
        _sig_raw = f"{sel_office}|{sel_level}|{sel_mode}|{sel_match}|{sel_choseong}|{q_text}|{cur_page}|{_page_codes[0]}|{len(_page_codes)}"
        _channel_id = "scm_t2_" + _hl.md5(_sig_raw.encode("utf-8")).hexdigest()[:12]

    # Iframe 1: 10-row pure HTML table (inside seamless white list card)
    with st.container(key="t2_table_body_box"):
        if _page_codes:
            _tbl_doc, _tbl_h = build_fast10_table_iframe_doc(
                matched_list,
                budget_p99=budget_p99,
                active_code=_active_code,
                channel_id=_channel_id,
            )
            st_components.html(_tbl_doc, height=_tbl_h, scrolling=False)
        else:
            with st.container(key="t2_empty_box"):
                render_explorer_table_card(
                    rows=[],
                    total_count=0,
                    page=cur_page,
                    page_size=PAGE_SIZE,
                    budget_p99=budget_p99,
                    include_header=False,
                    selected_code=None,
                )

    # Native Streamlit pagination (RIGHT BELOW 10-row table, bottom of white list card!)
    with st.container(key="t2_pg_section"):
        pg_sp, pg_mid, pg_jump, pg_meta = st.columns([0.04, 0.54, 0.19, 0.23], gap="small")
        with pg_mid:
            tokens = build_page_numbers(cur_page, total_pages)
            with st.container(key="t2_pg_bar"):
                p_cols = st.columns(len(tokens) + 2, gap="small")
                if p_cols[0].button("이전", key="t2_pg_prev", disabled=(cur_page <= 1), use_container_width=False):
                    st.session_state["exp_page"] = max(1, cur_page - 1)
                    st.rerun()
                for ti, tok in enumerate(tokens, start=1):
                    if tok == "...":
                        with p_cols[ti]:
                            render_html('<div class="scm-t2-pg-dots">…</div>')
                    else:
                        p_num = int(tok)
                        if p_cols[ti].button(
                            str(p_num),
                            key=f"t2_pg_n_{p_num}",
                            type="primary" if p_num == cur_page else "secondary",
                            use_container_width=False,
                        ):
                            if cur_page != p_num:
                                st.session_state["exp_page"] = p_num
                                st.rerun()
                if p_cols[-1].button("다음", key="t2_pg_next", disabled=(cur_page >= total_pages), use_container_width=False):
                    st.session_state["exp_page"] = min(total_pages, cur_page + 1)
                    st.rerun()
        with pg_jump:
            with st.container(key="t2_pg_jump_wrap"):
                jc_in, jc_btn = st.columns([0.60, 0.40], gap="small")
                with jc_in:
                    _jump_val = st.number_input(
                        "페이지 이동",
                        min_value=1,
                        max_value=total_pages,
                        value=cur_page,
                        step=1,
                        label_visibility="collapsed",
                        key="t2_pg_jump_num",
                    )
                with jc_btn:
                    if st.button("이동", key="t2_pg_jump_go", use_container_width=False):
                        _clamped = max(1, min(total_pages, int(_jump_val)))
                        if _clamped != cur_page:
                            st.session_state["exp_page"] = _clamped
                            st.rerun()
        with pg_meta:
            render_html(f'<div class="scm-t2-pg-meta">Page {cur_page:,} of {total_pages:,} (10개씩)</div>')

    # Iframe 2: standalone detail card (16px #F7F3EC gap below white list card, <1ms BroadcastChannel sync)
    if _page_codes:
        with st.container(key="t2_detail_box"):
            _dtl_doc, _dtl_h = build_fast10_detail_iframe_doc(
                matched_list,
                _details_by_code,
                active_code=_active_code,
                channel_id=_channel_id,
            )
            st_components.html(_dtl_doc, height=_dtl_h, scrolling=False)


# ---------------------------------------------------------------------------
# Tab 3: 수요 캘린더 (v2.6.2 Instant Office-Click Snapshot + @st.fragment)
# ---------------------------------------------------------------------------
with tab3:
    _st_frag = getattr(st, 'fragment', None) or getattr(st, 'experimental_fragment', None)
    def _render_tab3_interactive() -> None:
        if "t3m_office" not in st.session_state:
            st.session_state["t3m_office"] = "ALL"
        if "t3m_mode" not in st.session_state:
            st.session_state["t3m_mode"] = "week"
        if "t3m_sort" not in st.session_state:
            st.session_state["t3m_sort"] = "collect_rate"

        # Office chips list (ALL + 17 offices)
        t3m_office_opts = [("ALL", "전체")] + [
            (r["atpt_code"], r["short_name"]) for r in regional_rows
        ]
        t3m_office_label_map = dict(t3m_office_opts)

        def _t3m_set_office(code: str) -> None:
            st.session_state["t3m_office"] = code
            st.session_state.pop("t3m_anchor_week", None)
            st.session_state.pop("t3m_anchor_month", None)
            st.session_state.pop("t3_xl_ready_sig", None)

        def _t3m_step_period(delta: int, avail: list[str], mode_key: str) -> None:
            if not avail:
                return
            cur = st.session_state.get(mode_key)
            if cur in avail:
                idx = max(0, min(len(avail) - 1, avail.index(cur) + delta))
            else:
                idx = len(avail) - 1 if delta >= 0 else 0
            st.session_state[mode_key] = avail[idx]
            st.session_state.pop("t3_xl_ready_sig", None)

        def _t3m_set_mode(new_mode: str) -> None:
            st.session_state["t3m_mode"] = new_mode
            st.session_state.pop("t3_xl_ready_sig", None)

        def _t3m_on_ym_change(_new_ym: str) -> None:
            st.session_state.pop("t3m_anchor_week", None)
            st.session_state.pop("t3m_anchor_month", None)
            st.session_state.pop("t3_xl_ready_sig", None)

        t3m_selected_ym = render_period_selector_bar(
            period_meta,
            key_prefix="t3",
            on_change_cb=_t3m_on_ym_change,
        )

        t3m_cur_off = st.session_state["t3m_office"]
        t3m_cur_mode = st.session_state["t3m_mode"]
        t3m_periods = get_t3_available_periods(
            t3m_cur_off,
            DB_PATH,
            selected_ym=t3m_selected_ym,
        )

        t3m_weeks = t3m_periods.get("weeks") or []
        t3m_months = t3m_periods.get("months") or []
        if not st.session_state.get("t3m_anchor_week") or (t3m_weeks and st.session_state.get("t3m_anchor_week") not in t3m_weeks):
            st.session_state["t3m_anchor_week"] = t3m_periods.get("default_week") or ""
        if not st.session_state.get("t3m_anchor_month") or (t3m_months and st.session_state.get("t3m_anchor_month") not in t3m_months):
            st.session_state["t3m_anchor_month"] = t3m_periods.get("default_month") or ""

        t3m_anchor = (
            st.session_state["t3m_anchor_month"]
            if t3m_cur_mode == "month"
            else st.session_state["t3m_anchor_week"]
        )
        t3m_avail_list = t3m_months if t3m_cur_mode == "month" else t3m_weeks
        t3m_state_key = "t3m_anchor_month" if t3m_cur_mode == "month" else "t3m_anchor_week"

        # Compute bundle before Row 1 so the period label & Excel signature are ready
        t3m_bundle = get_t3_mockup_bundle(
            office=t3m_cur_off,
            period_mode=t3m_cur_mode,
            anchor_date=t3m_anchor or None,
            sort_by=st.session_state.get("t3m_sort", "collect_rate"),
            db_path=DB_PATH,
            selected_ym=t3m_selected_ym,
        )
        t3m_off_label = t3m_office_label_map.get(t3m_cur_off, "전체")
        if t3m_off_label == "전체":
            t3m_off_label = "전국"
        t3m_period_label = str(t3m_bundle.get("period_label") or "")

        # ── Row 1: Single Unified White Filter Bar (3.webp 1:1) ─────────────────
        with st.container(key="t3m_filter_card"):
            fc_left, fc_right = st.columns([1.45, 1.05], gap="small")
            with fc_left:
                # 2 compact rows: label + 9 chips / 9 chips
                row1_chips = t3m_office_opts[:9]
                row2_chips = t3m_office_opts[9:]
                c_r1 = st.columns([1.15] + [1.22 if c[0] == "ALL" else 1.0 for c in row1_chips], gap="small")
                with c_r1[0]:
                    render_html('<div class="t3m-filter-lbl">시도교육청</div>')
                for i, (code, label) in enumerate(row1_chips):
                    active = (code == t3m_cur_off)
                    with c_r1[i + 1]:
                        st.button(
                            f"✓ {label}" if active else label,
                            key=f"t3m_off_{code}",
                            type="primary" if active else "secondary",
                            use_container_width=True,
                            on_click=_t3m_set_office,
                            args=(code,),
                        )
                if row2_chips:
                    c_r2 = st.columns([1.15] + [1.0] * len(row2_chips), gap="small")
                    for i, (code, label) in enumerate(row2_chips):
                        active = (code == t3m_cur_off)
                        with c_r2[i + 1]:
                            st.button(
                                f"✓ {label}" if active else label,
                                key=f"t3m_off_{code}",
                                type="primary" if active else "secondary",
                                use_container_width=True,
                                on_click=_t3m_set_office,
                                args=(code,),
                            )

            with fc_right:
                rc_prev, rc_lbl, rc_next, rc_wk, rc_mo, rc_xl = st.columns(
                    [0.42, 2.15, 0.42, 0.72, 0.72, 1.38], gap="small"
                )
                with rc_prev:
                    st.button(
                        "‹",
                        key="t3m_prev",
                        use_container_width=True,
                        disabled=(len(t3m_avail_list) <= 1 or t3m_anchor == t3m_avail_list[0]) if t3m_avail_list else True,
                        on_click=_t3m_step_period,
                        args=(-1, t3m_avail_list, t3m_state_key),
                    )
                with rc_lbl:
                    short_p_lbl = t3m_period_label if len(t3m_period_label) <= 24 else t3m_period_label.split(" (", 1)[0]
                    render_html(f'<div class="t3m-period-lbl" title="{html.escape(t3m_period_label)}">{html.escape(short_p_lbl)}</div>')
                with rc_next:
                    st.button(
                        "›",
                        key="t3m_next",
                        use_container_width=True,
                        disabled=(len(t3m_avail_list) <= 1 or t3m_anchor == t3m_avail_list[-1]) if t3m_avail_list else True,
                        on_click=_t3m_step_period,
                        args=(1, t3m_avail_list, t3m_state_key),
                    )
                with rc_wk:
                    st.button(
                        "주간",
                        key="t3m_mode_wk",
                        type="primary" if t3m_cur_mode == "week" else "secondary",
                        use_container_width=True,
                        on_click=_t3m_set_mode,
                        args=("week",),
                    )
                with rc_mo:
                    st.button(
                        "월간",
                        key="t3m_mode_mo",
                        type="primary" if t3m_cur_mode == "month" else "secondary",
                        use_container_width=True,
                        on_click=_t3m_set_mode,
                        args=("month",),
                    )
                with rc_xl:
                    _t3_xl_sig = f"{t3m_cur_off}|{t3m_cur_mode}|{t3m_anchor}"
                    if st.session_state.get("t3_xl_ready_sig") == _t3_xl_sig:
                        _t3_bytes, _t3_fname, _t3_mime = build_t3_excel_bytes(
                            t3m_bundle.get("regions") or [],
                            t3m_bundle.get("events") or [],
                            t3m_period_label,
                            t3m_off_label,
                        )
                        st.download_button(
                            "저장",
                            data=_t3_bytes,
                            file_name=_t3_fname,
                            mime=_t3_mime,
                            key="t3_xl_dl",
                            use_container_width=True,
                        )
                    else:
                        if st.button("엑셀 저장", key="t3_xl_prepare", use_container_width=True):
                            st.session_state["t3_xl_ready_sig"] = _t3_xl_sig
                            st.rerun()

        # ── Row 2: 3 Equal KPI Cards (3.webp 1:1) ────────────────────────────────
        render_t3_v251_kpi_row(t3m_bundle, t3m_off_label)

        # ── Row 3: 2-Column Main Grid (1.08fr : 1.0fr) ───────────────────────────
        t3m_regions = t3m_bundle.get("regions") or []
        t3m_tot_schools = int((t3m_bundle.get("kpis") or {}).get("total_schools") or 0)
        col_t3_l, col_t3_r = st.columns([1.08, 1.0], gap="medium")

        with col_t3_l:
            with st.container(key="t3m_left_card"):
                lh_title, lh_badge, lh_sort = st.columns([2.2, 1.0, 1.05], gap="small")
                with lh_title:
                    render_html(
                        f'<div class="t3m-panel-title">시·군·구 지역별 급식·수집 현황</div>'
                        f'<div class="t3m-panel-sub">{html.escape(t3m_off_label)} 시·군·구별 학사·급식 운영 및 NEIS 수집 상태</div>'
                    )
                with lh_badge:
                    render_html(f'<div style="display:flex;justify-content:flex-end;padding-top:4px;"><span class="t3m-cnt-badge">전체 지역 ({len(t3m_regions)}개)</span></div>')
                with lh_sort:
                    t3_sort_labels = {
                        "collect_rate": "수집율 순",
                        "school_count": "학교수 순",
                        "direct_pct": "직영 비중 순",
                    }
                    st.selectbox(
                        "정렬 기준",
                        options=list(t3_sort_labels.keys()),
                        format_func=lambda k: t3_sort_labels[k],
                        key="t3m_sort",
                        label_visibility="collapsed",
                    )

                render_t3_v251_region_rows(t3m_regions, max_rows=12)

                with st.expander(f"전체 {len(t3m_regions)}개 시·군·구 세부 데이터 보기 ({t3m_tot_schools:,}개 학교 대상)", expanded=False):
                    full_rows = [
                        {
                            "office_short": r["office_short"],
                            "sigungu": r["sigungu"],
                            "total": r["total"],
                            "mode_pct": f"직영 {r['direct_pct']:.1f}% · 위탁 {r['consign_pct']:.1f}%",
                            "neis": f"{r['neis_synced']}/{r['total']}",
                            "sched": f"정상 {r['normal_days']} / 휴업 {r['off_days']}" if r["neis_synced"] > 0 else "-",
                            "status": status_pill("수집 완료", "green") if r["neis_synced"] > 0 else status_pill("수집 대기", "gray"),
                        }
                        for r in t3m_regions
                    ]
                    render_table_card(
                        title=f"{t3m_off_label} 전체 시·군·구 집계",
                        subtitle="실제 dim_school_bridge 및 fact_schedule_daily 기준",
                        columns=[
                            ("office_short", "시도", False),
                            ("sigungu", "시·군·구", False),
                            ("total", "학교수", True),
                            ("mode_pct", "직영 · 위탁", False),
                            ("neis", "NEIS", False),
                            ("sched", "정상 / 휴업", False),
                            ("status", "상태", False),
                        ],
                        rows=full_rows,
                        right_badge=f"총 {len(full_rows)}곳",
                    )

        with col_t3_r:
            render_t3_v251_calendar_panel(t3m_bundle, period_mode=t3m_cur_mode)

    if _st_frag is not None:
        _st_frag(_render_tab3_interactive)()
    else:
        _render_tab3_interactive()

# ---------------------------------------------------------------------------
# Tab 4: 식단·원가 분석 (v2.6.0 Mockup 4.webp Layout — 100% Real DB)
# ---------------------------------------------------------------------------
with tab4:
    def _t4_on_ym_change(_new_ym: str) -> None:
        st.session_state["t4_origin_page"] = 1

    t4_selected_ym = render_period_selector_bar(
        period_meta,
        key_prefix="t4",
        on_change_cb=_t4_on_ym_change,
    )
    t4_settlement = get_t4_settlement_bundle(DB_PATH)
    reg_budget_rows = get_regional_per_student_budget(DB_PATH)

    # Top Row — Single Native CSS Grid (v2.6.7: 100% pixel-equal card heights)
    render_t4_top_row_grid(
        t4_settlement,
        reg_budget_rows,
        int(t4_settlement.get("national_avg_per_student_krw") or 0),
    )

    # Bottom Row — Full-Width Single White Card (ORPLC_INFO audit & pagination)
    with st.container(border=True, key="t4m_origin_card"):
        t4_summary = get_t4_origin_summary(DB_PATH, selected_ym=t4_selected_ym)
        render_t4_origin_kpis_and_bar(t4_summary, selected_ym=t4_selected_ym)

        fc1, fc2, fc3, fc4 = st.columns([1.4, 1.0, 1.8, 0.8], gap="small")
        with fc1:
            t4_origin_opt = st.selectbox(
                "원산지 구분",
                options=["ALL", "국내산", "혼합", "수입산", "미표기"],
                format_func=lambda x: "전체 원산지" if x == "ALL" else x,
                key="t4_origin_filter",
                label_visibility="collapsed",
            )
        with fc2:
            t4_level_opt = st.selectbox(
                "학교급",
                options=["ALL", "02", "03", "04"],
                format_func=lambda x: {"ALL": "전체 학교급", "02": "초등학교", "03": "중학교", "04": "고등학교"}.get(x, x),
                key="t4_level_filter",
                label_visibility="collapsed",
            )
        with fc3:
            t4_kw = st.text_input(
                "검색",
                placeholder="학교명 · 메뉴 · 원산지 검색",
                key="t4_origin_keyword",
                label_visibility="collapsed",
            )
        with fc4:
            t4_page_size = st.selectbox(
                "행 수",
                options=[15, 10],
                format_func=lambda x: f"{x}행/쪽",
                key="t4_origin_page_size",
                label_visibility="collapsed",
            )

        # Reset page to 1 when filters change
        t4_filter_sig = f"{t4_selected_ym}|{t4_origin_opt}|{t4_level_opt}|{t4_kw.strip()}|{t4_page_size}"
        if st.session_state.get("t4_last_filter_sig") != t4_filter_sig:
            st.session_state["t4_last_filter_sig"] = t4_filter_sig
            st.session_state["t4_origin_page"] = 1

        t4_cur_page = int(st.session_state.get("t4_origin_page") or 1)
        t4_page_data = query_t4_meal_origin_page(
            origin_filter=t4_origin_opt,
            level_filter=t4_level_opt,
            keyword=t4_kw,
            page=t4_cur_page,
            page_size=int(t4_page_size),
            db_path=DB_PATH,
            selected_ym=t4_selected_ym,
        )
        t4_cur_page = int(t4_page_data["page"])
        t4_total_pages = int(t4_page_data["total_pages"])
        st.session_state["t4_origin_page"] = t4_cur_page

        render_t4_origin_table(t4_page_data)

        pg_l, pg_m, pg_r = st.columns([1, 2, 1], gap="small")
        with pg_l:
            if st.button("← 이전", key="t4_pg_prev", disabled=(t4_cur_page <= 1), use_container_width=True):
                st.session_state["t4_origin_page"] = max(1, t4_cur_page - 1)
                st.rerun()
        with pg_m:
            render_html(
                f'<div style="text-align:center;font-size:13px;color:#5C564C;padding-top:8px;">'
                f'검색 <strong>{t4_page_data["total_filtered"]:,}</strong>건 · '
                f'<strong>{t4_cur_page:,}</strong> / {t4_total_pages:,} 페이지'
                f'</div>'
            )
        with pg_r:
            if st.button("다음 →", key="t4_pg_next", disabled=(t4_cur_page >= t4_total_pages), use_container_width=True):
                st.session_state["t4_origin_page"] = min(t4_total_pages, t4_cur_page + 1)
                st.rerun()


# ---------------------------------------------------------------------------
# Tab 5: 데이터 품질 점검 (v2.7.0 Mockup 5.webp 1:1 Layout — 100% Real DB)
# ---------------------------------------------------------------------------
with tab5:
    _st_frag_t5 = getattr(st, "fragment", None) or getattr(st, "experimental_fragment", None)

    def _render_tab5_interactive() -> None:
        t5_selected_ym = render_period_selector_bar(
            period_meta,
            key_prefix="t5",
        )
        t5_bundle = get_t5_quality_bundle(DB_PATH, selected_ym=t5_selected_ym)
        render_t5_kpi_row(t5_bundle, selected_ym=t5_selected_ym)

        gr = t5_bundle.get("guardrails") or {}
        g1_eok = int(gr.get("g1_excess_eok") or 0)
        g1_pct = float(gr.get("g1_distortion_pct") or 0.0)
        g1_impact = (
            f"+{g1_eok:,}억 원(+{g1_pct:.1f}%) 왜곡 차단"
            if g1_eok > 0
            else "100억 원 초과 단위 오기재 없음"
        )

        guard_items = [
            {
                "key": "G1",
                "title": "G1 단위 오기재",
                "color": "#C2594B",
                "tint": "red",
                "count": int(gr.get("g1_count") or 0),
                "impact": g1_impact,
                "desc": "단위 오류(100억 초과) 자동 격리 및 정제",
            },
            {
                "key": "G2",
                "title": "G2 비급식 코드25",
                "color": "#C7933E",
                "tint": "amber",
                "count": int(gr.get("g2_count") or 0),
                "impact": "평균 예산 분모 보호",
                "desc": "방송통신고·방송통신중 등 비급식 대상 분리",
            },
            {
                "key": "G3",
                "title": "G3 급식비율 >100%",
                "color": "#2C6E49",
                "tint": "sage",
                "count": int(gr.get("g3_count") or 0),
                "impact": "교직원·다식 식수 보존",
                "desc": "재학생 초과 식수 및 복수 배식 보존(절삭 금지)",
            },
            {
                "key": "G4",
                "title": "G4 직영 인력 0명",
                "color": "#A67C52",
                "tint": "amber",
                "count": int(gr.get("g4_count") or 0),
                "impact": "공동조리·운반 거점 식별",
                "desc": "조리인력 미배치 직영 학교 연계 분석",
            },
            {
                "key": "REGION_PATCHED",
                "title": "지역명 결측 보정",
                "color": "#86A789",
                "tint": "sage",
                "count": int(gr.get("region_patched_count") or 0),
                "impact": "행정구역 정합성 보완",
                "desc": "도로명/지번 누락 지역 시도교육청 교차 보정",
            },
            {
                "key": "UNMATCHED",
                "title": "NEIS 미매칭",
                "color": "#C2594B",
                "tint": "red",
                "count": int(gr.get("unmatched_count") or 0),
                "impact": "폐교·구교명 이력 추적",
                "desc": "미매칭 코드 이력 관리 및 API 오류 차단",
            },
        ]
        title_map = {it["key"]: it["title"] for it in guard_items}

        render_html(
            '<div class="t5m-sec-bar">'
            '<div class="t5m-sec-title"><i class="t5m-sec-accent"></i>데이터 품질·실무 임팩트 가드레일 (실시간 모니터링 6 항목)</div>'
            '<div class="t5m-sec-hint">카드를 클릭하면 해당 학교 상세 목록을 펼쳐서 확인합니다.</div>'
            '</div>'
        )

        def _t5_toggle_guardrail(key_name: str) -> None:
            if st.session_state.get("t5_active_guardrail") == key_name:
                st.session_state["t5_active_guardrail"] = None
            else:
                st.session_state["t5_active_guardrail"] = key_name
                st.session_state["t5_drill_page"] = 1

        def _t5_step_page(new_pg: int) -> None:
            st.session_state["t5_drill_page"] = max(1, int(new_pg))

        active_key = st.session_state.get("t5_active_guardrail")
        for row_start in (0, 3):
            cols = st.columns(3, gap="small")
            for idx, it in enumerate(guard_items[row_start : row_start + 3]):
                k = it["key"]
                is_act = (active_key == k)
                with cols[idx]:
                    with st.container(key=f"t5_gwrap_{k}"):
                        render_t5_guardrail_card_preview(it, is_active=is_act)
                        st.button(
                            f"{it['title']} ({it['count']:,}교)",
                            key=f"t5_gr_btn_{k}",
                            use_container_width=True,
                            on_click=_t5_toggle_guardrail,
                            args=(k,),
                        )

        render_html(
            f'<div class="t5m-guard-foot">'
            f'참고 · G5 제외여부=Y <strong>{int(gr.get("g5_count") or 0):,}교</strong> · '
            f'비용 검토대상(소프트) <strong>{int(gr.get("cost_outlier_review_count") or 0):,}교</strong> (실시간 DB 집계)'
            f'</div>'
        )

        active_key = st.session_state.get("t5_active_guardrail")
        if active_key:
            cur_pg = int(st.session_state.get("t5_drill_page") or 1)
            page_data = query_t5_drilldown_page(active_key, page=cur_pg, page_size=10, db_path=DB_PATH)
            cur_pg = int(page_data["page"])
            tot_pg = int(page_data["total_pages"])
            st.session_state["t5_drill_page"] = cur_pg
            def _t5_close_drilldown() -> None:
                st.session_state["t5_active_guardrail"] = None

            render_t5_drilldown_table(
                page_data,
                title_map.get(active_key, active_key),
                audit_count=int(gr.get("region_patched_count") or 0) if active_key == "REGION_PATCHED" else None,
            )
            _cl_l, _cl_r = st.columns([6, 1], gap="small")
            with _cl_r:
                with st.container(key="t5_drill_close_wrap"):
                    st.button("닫기 ×", key="t5_drill_close_btn", use_container_width=True, on_click=_t5_close_drilldown)
            if tot_pg > 1:
                pl, pm, pr = st.columns([1, 2, 1], gap="small")
                with pl:
                    st.button(
                        "← 이전",
                        key="t5_pg_prev",
                        disabled=(cur_pg <= 1),
                        use_container_width=True,
                        on_click=_t5_step_page,
                        args=(max(1, cur_pg - 1),),
                    )
                with pm:
                    render_html(
                        f'<div style="text-align:center;font-size:13px;color:#5C564C;padding-top:6px;">'
                        f'<strong>{cur_pg:,}</strong> / {tot_pg:,} 페이지 (총 {page_data["total_rows"]:,}교 · 10행/쪽)'
                        f'</div>'
                    )
                with pr:
                    st.button(
                        "다음 →",
                        key="t5_pg_next",
                        disabled=(cur_pg >= tot_pg),
                        use_container_width=True,
                        on_click=_t5_step_page,
                        args=(min(tot_pg, cur_pg + 1),),
                    )

        render_t5_bottom_grid(t5_bundle)

    if _st_frag_t5 is not None:
        _st_frag_t5(_render_tab5_interactive)()
    else:
        _render_tab5_interactive()
