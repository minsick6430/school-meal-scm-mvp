"""Reusable inline SVG icons and UI components for school-meal-scm-mvp v2.1.4.

All HTML output routes strictly through ui.styles.render_html().
"""
from __future__ import annotations

import html
from typing import Any, Sequence

try:
    import streamlit as st
except ModuleNotFoundError:  # pragma: no cover - allows headless unit tests
    st = None  # type: ignore[assignment]

from ui.icons_b64 import icon_img
from ui.styles import (
    BRONZE,
    DOT_AMBER,
    DOT_CORAL,
    DOT_GREEN,
    FOREST_GREEN,
    MUTED_TEXT,
    SAGE_GREEN,
    SLATE_TEXT,
    SOFT_AMBER_BG,
    SOFT_CORAL_BG,
    SOFT_GRAY_BG,
    SOFT_GREEN_BG,
    render_html,
)

# Inline SVG Icon Library (crisp 1.65px stroke line art)
_SVG_PATHS: dict[str, str] = {
    # Header left: school building + fork & spoon line-art
    "brand_school_meal": (
        '<path d="M5 10.5V5.5M3.6 5.5v3a1.4 1.4 0 0 0 2.8 0v-3"/>'
        '<path d="M5 10.5V19"/>'
        '<path d="M9 11l5-3.2L19 11"/>'
        '<path d="M14 7.8V5.2M14 5.2h2.2v1.3H14"/>'
        '<path d="M10 11v8h8v-8"/>'
        '<path d="M12.8 19v-3.5h2.4V19"/>'
        '<line x1="11.6" y1="13" x2="12.6" y2="13"/>'
        '<line x1="15.4" y1="13" x2="16.4" y2="13"/>'
        '<path d="M21 19v-6.5"/>'
        '<ellipse cx="21" cy="10.2" rx="1.4" ry="2.2"/>'
        '<line x1="2" y1="19" x2="23" y2="19"/>'
    ),
    # KPI 1: school building outline
    "school": (
        '<path d="M3 20h18"/>'
        '<path d="M5 20v-8.5l7-4.5 7 4.5V20"/>'
        '<path d="M12 7V3.5M12 3.5h3v2h-3"/>'
        '<path d="M10 20v-4.5h4V20"/>'
        '<rect x="7.4" y="12.5" width="2" height="2" rx="0.3"/>'
        '<rect x="14.6" y="12.5" width="2" height="2" rx="0.3"/>'
        '<circle cx="12" cy="10.4" r="1.1"/>'
    ),
    # KPI 2: banknote (₩) + stacked coins
    "won": (
        '<rect x="2.5" y="6.5" width="15" height="10" rx="1.6"/>'
        '<path d="M6.4 9.2l1.2 4.6 1.4-3.4 1.4 3.4 1.2-4.6"/>'
        '<line x1="5.7" y1="11.3" x2="12.3" y2="11.3"/>'
        '<ellipse cx="18.2" cy="14.2" rx="3.2" ry="1.4"/>'
        '<path d="M15 14.2v2.4c0 .8 1.4 1.4 3.2 1.4s3.2-.6 3.2-1.4v-2.4"/>'
        '<path d="M15 16.6v2.1c0 .8 1.4 1.4 3.2 1.4s3.2-.6 3.2-1.4v-2.1"/>'
    ),
    # KPI 3: database cylinder + checkmark badge
    "bridge": (
        '<ellipse cx="10.5" cy="5.8" rx="6.5" ry="2.4"/>'
        '<path d="M4 5.8v5.2c0 1.3 2.9 2.4 6.5 2.4 1.1 0 2.1-.1 3-.3"/>'
        '<path d="M4 11v5.2c0 1.3 2.9 2.4 6.5 2.4.8 0 1.5-.1 2.2-.2"/>'
        '<path d="M17 5.8v4.2"/>'
        '<circle cx="17.2" cy="16.8" r="4.2"/>'
        '<path d="M15.3 16.8l1.3 1.3 2.6-2.7"/>'
    ),
    # KPI 4: cook / chef wearing toque hat
    "users": (
        '<path d="M7.6 9.8a2.3 2.3 0 0 1-.5-4.3 2.8 2.8 0 0 1 5.2-1.2 2.8 2.8 0 0 1 4.6 1.2 2.3 2.3 0 0 1-.5 4.3"/>'
        '<path d="M8 9.8h8v1.9H8z"/>'
        '<path d="M8.8 11.7v1.1a3.2 3.2 0 0 0 6.4 0v-1.1"/>'
        '<path d="M5.2 20.5a6.8 6.8 0 0 1 13.6 0"/>'
    ),
    "alert": '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "percent": '<line x1="19" y1="5" x2="5" y2="19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
    "lock": '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    "bell": '<path d="M18 8.5a6 6 0 0 0-12 0c0 6.8-2.8 8.8-2.8 8.8h17.6S18 15.3 18 8.5"/><path d="M13.7 20.5a2 2 0 0 1-3.4 0"/>',
    "info": '<circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
}

def svg_icon(name: str, color: str = FOREST_GREEN, size: int = 16) -> str:
    inner = _SVG_PATHS.get(name, _SVG_PATHS["info"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'
        f"{inner}</svg>"
    )


def fmt_num(val: Any, default: str = "-") -> str:
    if val is None or val == "":
        return default
    try:
        num = float(val)
    except (ValueError, TypeError):
        return html.escape(str(val))
    if num.is_integer():
        return f"{int(num):,}"
    return f"{num:,.1f}"


def status_pill(text: str, tone: str = "gray") -> str:
    safe_tone = tone if tone in {"green", "amber", "coral", "gray"} else "gray"
    return f'<span class="scm-pill scm-pill-{safe_tone}">{html.escape(str(text))}</span>'


def render_top_bar(
    title: str,
    version_badge: str = "v2.1 · 실데이터",
    status_badge: str = "읽기 전용 · 2026 공시/NEIS",
    date_text: str = "2026.12.27",
    bell_count: int = 6,
) -> None:
    """Flat white top header bar matching approved mockup."""
    render_html(
        f"""
        <div class="scm-topbar">
          <div class="scm-brand">
            <span class="scm-brand-icon">{icon_img("header_school_meal", 58, "학교급식")}</span>
            <span class="scm-brand-title">{html.escape(title)}</span>
            <span class="scm-version-pill">{html.escape(version_badge)}</span>
          </div>
          <div class="scm-top-right">
            <span class="scm-cream-badge">{icon_img("header_lock", 20, "읽기 전용")}{html.escape(status_badge)}</span>
            <span class="scm-top-sep"></span>
            <span class="scm-top-meta">{html.escape(date_text)}</span>
            <span class="scm-bell-wrap">
              {icon_img("header_bell", 34, "알림")}
              <span class="scm-bell-count">{int(bell_count)}</span>
            </span>
          </div>
        </div>
        """
    )


_KPI_PNG_MAP: dict[str, str] = {
    "school": "kpi_school",
    "won": "kpi_won",
    "bridge": "kpi_db_check",
    "users": "kpi_chef",
}

def render_kpi_grid(cards: Sequence[dict[str, str]]) -> None:
    """4-column KPI grid with small inline left outline icon and single-line subtitle."""
    items_html = []
    for c in cards:
        icon_name = c.get("icon", "info")
        icon_color = c.get("icon_color", MUTED_TEXT)
        value_color = c.get("value_color", SLATE_TEXT)
        items_html.append(
            f"""
            <div class="scm-kpi-card">
              <div class="scm-kpi-head">
                {icon_img(_KPI_PNG_MAP[icon_name], 32, c.get("label", "")) if icon_name in _KPI_PNG_MAP else svg_icon(icon_name, icon_color, 20)}
                <div class="scm-kpi-label">{html.escape(c.get("label", ""))}</div>
              </div>
              <div class="scm-kpi-value" style="color:{value_color};">{html.escape(c.get("value", "-"))}</div>
              <div class="scm-kpi-sub">{html.escape(c.get("sub", ""))}</div>
            </div>
            """
        )
    render_html(f'<div class="scm-kpi-grid">{"".join(items_html)}</div>')


def render_callout(title: str, body: str, tone: str = "info") -> None:
    safe_tone = tone if tone in {"info", "warn", "coral"} else "info"
    icon_name = "info" if safe_tone == "info" else "alert"
    icon_color = FOREST_GREEN if safe_tone == "info" else (DOT_AMBER if safe_tone == "warn" else DOT_CORAL)
    render_html(
        f"""
        <div class="scm-callout scm-callout-{safe_tone}">
          <div>{icon_img(_KPI_PNG_MAP[icon_name], 26, c.get("label", "")) if icon_name in _KPI_PNG_MAP else svg_icon(icon_name, icon_color, 20)}</div>
          <div>
            <div class="scm-callout-title">{html.escape(title)}</div>
            <div class="scm-callout-body">{body}</div>
          </div>
        </div>
        """
    )


def render_regional_bars(
    rows: Sequence[dict[str, Any]],
    title: str = "시도교육청 학교 수 · 직영 비중",
    subtitle: str = "",
    max_scale: int | None = None,
    direct_pct_overall: float | None = None,
) -> None:
    """Mockup-style rectangular bars on pure white background with vertical gridlines & inline end labels."""
    if not rows:
        render_callout(title, "표시할 시도교육청 집계 데이터가 없습니다.", "warn")
        return

    raw_max = max_scale if max_scale and max_scale > 0 else (max(int(r.get("school_count", 0)) for r in rows) or 1)
    # Clean axis ceiling rounded up to nearest 500 (e.g., 2577 -> 2600 or 2700, ticks at 0..2500)
    axis_step = 500
    tick_max = ((raw_max // axis_step) * axis_step) if raw_max >= axis_step else axis_step
    axis_max = max(raw_max, tick_max)
    ticks = list(range(0, tick_max + 1, axis_step))
    if ticks[-1] < raw_max and (raw_max - ticks[-1]) > axis_step * 0.6:
        ticks.append(tick_max + axis_step)
        axis_max = ticks[-1]

    gridlines_html = "".join(
        f'<div class="scm-gridline" style="left:{round((t / axis_max) * 100.0, 2)}%;"></div>'
        for t in ticks
    )
    ticks_html = "".join(
        f'<span class="scm-tick" style="left:{round((t / axis_max) * 100.0, 2)}%;">{t:,}</span>'
        for t in ticks
    )

    bar_rows_html = []
    for r in rows:
        sc = int(r.get("school_count", 0))
        direct_pct = float(r.get("direct_pct", 0.0))
        total_w = round((sc / axis_max) * 100.0, 2)
        direct_w = round(total_w * (direct_pct / 100.0), 2)
        consign_w = round(max(0.0, total_w - direct_w), 2)
        has_consign = consign_w >= 0.35
        only_cls = "" if has_consign else " scm-bar-seg-only"
        consign_html = (
            f'<div class="scm-bar-seg-consign" style="width:{consign_w}%;"></div>'
            if has_consign
            else ""
        )
        bar_rows_html.append(
            f"""
            <div class="scm-bar-row">
              <div class="scm-bar-label">{html.escape(str(r.get("short_name", "-")))}</div>
              <div class="scm-bar-canvas">
                <div class="scm-bar-seg-direct{only_cls}" style="width:{direct_w}%;"></div>
                {consign_html}
                <div class="scm-bar-val">{sc:,}교</div>
              </div>
            </div>
            """
        )

    if direct_pct_overall is not None:
        consign_pct_overall = max(0.0, round(100.0 - direct_pct_overall, 1))
        legend_html = (
            f'<div class="scm-legend">'
            f'<span><span class="scm-dot" style="background:{FOREST_GREEN}"></span>직영 {direct_pct_overall:.1f}%</span>'
            f'<span><span class="scm-dot" style="background:{SAGE_GREEN}"></span>위탁 {consign_pct_overall:.1f}%</span>'
            f"</div>"
        )
    else:
        legend_html = (
            f'<div class="scm-legend">'
            f'<span><span class="scm-dot" style="background:{FOREST_GREEN}"></span>직영</span>'
            f'<span><span class="scm-dot" style="background:{SAGE_GREEN}"></span>위탁</span>'
            f"</div>"
        )

    sub_html = f'<div class="scm-card-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    render_html(
        f"""
        <div class="scm-card scm-bento-card">
          <div class="scm-card-head">
            <div>
              <div class="scm-card-title">{html.escape(title)}</div>
              {sub_html}
            </div>
            {legend_html}
          </div>
          <div class="scm-chart-area">
            <div class="scm-bar-grid">
              <div class="scm-gridlines">{gridlines_html}</div>
              <div class="scm-bar-rows">{"".join(bar_rows_html)}</div>
            </div>
            <div class="scm-xaxis">{ticks_html}</div>
          </div>
        </div>
        """
    )


def render_guardrail_card(
    items: Sequence[dict[str, Any]],
    title: str = "데이터 품질 · 브리지 가드레일",
    subtitle: str = "",
    badge_text: str = "6항목 감시",
) -> None:
    """Flat hairline-divided list inside a single white card (no nested boxes)."""
    dot_color_map = {
        "coral": DOT_CORAL,
        "amber": DOT_AMBER,
        "green": DOT_GREEN,
        "gray": "#98A29C",
    }
    rows_html = []
    for it in items:
        dot_tone = str(it.get("dot_tone") or it.get("tone") or "amber")
        chip_tone = str(it.get("tone") or "amber")
        dot_hex = dot_color_map.get(dot_tone, DOT_AMBER)
        rows_html.append(
            f"""
            <div class="scm-gr-row">
              <div class="scm-gr-left">
                <span class="scm-dot" style="background:{dot_hex}; margin-right:0;"></span>
                <span class="scm-gr-chip scm-gr-chip-{chip_tone}">{html.escape(str(it.get("badge", "감시")))}</span>
                <span class="scm-gr-text">{html.escape(str(it.get("label", "")))}</span>
              </div>
              <div class="scm-gr-count">{html.escape(str(it.get("count_text", "-")))}</div>
            </div>
            """
        )

    sub_html = f'<div class="scm-card-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    render_html(
        f"""
        <div class="scm-card scm-bento-card">
          <div class="scm-card-head">
            <div>
              <div class="scm-card-title">{html.escape(title)}</div>
              {sub_html}
            </div>
            {status_pill(badge_text, "green")}
          </div>
          <div class="scm-gr-list">{"".join(rows_html)}</div>
        </div>
        """
    )


def render_impact_cards(items: Sequence[dict[str, str]]) -> None:
    """Render Tab 5 'So What' operational impact cards."""
    cards_html = []
    for it in items:
        tone = it.get("tone", "green")
        accent = f"scm-impact-{tone}" if tone in {"coral", "amber", "gray"} else ""
        pill = status_pill(it.get("badge", "영향"), tone)
        cards_html.append(
            f"""
            <div class="scm-impact-card {accent}">
              <div class="scm-impact-head">
                <div class="scm-impact-title">{html.escape(it.get("title", ""))}</div>
                {pill}
              </div>
              <div class="scm-impact-body">{html.escape(it.get("impact", ""))}</div>
            </div>
            """
        )
    render_html(f'<div class="scm-impact-grid">{"".join(cards_html)}</div>')


def render_table_card(
    title: str,
    subtitle: str,
    columns: Sequence[tuple[str, str, bool]],
    rows: Sequence[dict[str, Any]],
    right_badge: str | None = None,
    empty_text: str = "표시할 데이터가 없습니다.",
) -> None:
    """Render a styled white card table."""
    thead = "".join(
        f'<th class="{"num" if is_num else ""}">{html.escape(label)}</th>'
        for _, label, is_num in columns
    )
    if rows:
        body_rows = []
        for r in rows:
            tds = []
            for key, _, is_num in columns:
                val = r.get(key)
                if val is None or val == "":
                    cell_html = "-"
                elif isinstance(val, str) and val.startswith('<span class="scm-pill'):
                    cell_html = val
                elif is_num:
                    cell_html = fmt_num(val)
                else:
                    cell_html = html.escape(str(val))
                tds.append(f'<td class="{"num" if is_num else ""}">{cell_html}</td>')
            body_rows.append(f"<tr>{''.join(tds)}</tr>")
        body_html = f'<div class="scm-table-wrap"><table class="scm-table"><thead><tr>{thead}</tr></thead><tbody>{"".join(body_rows)}</tbody></table></div>'
    else:
        body_html = f'<div style="font-size:0.8rem;color:{MUTED_TEXT};padding:0.75rem 0;">{html.escape(empty_text)}</div>'

    badge_html = status_pill(right_badge, "gray") if right_badge else ""
    render_html(
        f"""
        <div class="scm-card">
          <div class="scm-card-head">
            <div>
              <div class="scm-card-title">{html.escape(title)}</div>
              <div class="scm-card-sub">{html.escape(subtitle)}</div>
            </div>
            {badge_html}
          </div>
          {body_html}
        </div>
        """
    )


def render_school_detail_card(detail: dict[str, Any]) -> None:
    st_eff = str(detail.get("match_status_eff") or "UNMATCHED")
    pill_tone = "green" if st_eff == "MATCHED" else ("amber" if st_eff == "REVIEW_REQUIRED" else "coral")
    render_html(
        f"""
        <div class="scm-card">
          <div class="scm-card-head">
            <div>
              <div class="scm-card-title">{html.escape(str(detail.get("school_name") or "-"))} 상세 드릴다운</div>
              <div class="scm-card-sub">{html.escape(str(detail.get("ju_org_nm") or "-"))} · {html.escape(str(detail.get("region_patched") or "-"))}</div>
            </div>
            {status_pill(st_eff, pill_tone)}
          </div>
          <div class="scm-detail-grid">
            <div class="scm-detail-box">
              <div class="scm-detail-box-title">마스터 · NEIS 브리지</div>
              <div class="scm-kv"><span class="scm-kv-k">정보공시 코드</span><span class="scm-kv-v">{html.escape(str(detail.get("schoolinfo_code") or "-"))}</span></div>
              <div class="scm-kv"><span class="scm-kv-k">NEIS 교육청/학교코드</span><span class="scm-kv-v">{html.escape(str(detail.get("office_code_resolved") or "-"))} / {html.escape(str(detail.get("sd_schul_code") or "-"))}</span></div>
              <div class="scm-kv"><span class="scm-kv-k">우편번호(정제)</span><span class="scm-kv-v">{html.escape(str(detail.get("neis_org_rdnzc") or detail.get("postal_code_clean") or "-"))}</span></div>
              <div class="scm-kv"><span class="scm-kv-k">매칭 방식</span><span class="scm-kv-v">{html.escape(str(detail.get("match_method") or "-"))}</span></div>
            </div>
            <div class="scm-detail-box">
              <div class="scm-detail-box-title">2025 결산 재원 내역 (천원)</div>
              <div class="scm-kv"><span class="scm-kv-k">교육청 지원</span><span class="scm-kv-v">{fmt_num(detail.get("edu_office_amt"))}</span></div>
              <div class="scm-kv"><span class="scm-kv-k">지자체 지원</span><span class="scm-kv-v">{fmt_num(detail.get("local_gov_amt"))}</span></div>
              <div class="scm-kv"><span class="scm-kv-k">보호자 부담</span><span class="scm-kv-v">{fmt_num(detail.get("parent_amt"))}</span></div>
              <div class="scm-kv"><span class="scm-kv-k">정제 결산 총액</span><span class="scm-kv-v">{fmt_num(detail.get("total_amt_clean"))}</span></div>
            </div>
            <div class="scm-detail-box">
              <div class="scm-detail-box-title">급식 운영 · 실시간 연동</div>
              <div class="scm-kv"><span class="scm-kv-k">급식방식 / 배식</span><span class="scm-kv-v">{html.escape(str(detail.get("meal_mode") or "-"))} / {html.escape(str(detail.get("serving_place") or "-"))}</span></div>
              <div class="scm-kv"><span class="scm-kv-k">학생수 / 조리인력</span><span class="scm-kv-v">{fmt_num(detail.get("student_count"))}명 / {fmt_num(detail.get("staff_count"))}명</span></div>
              <div class="scm-kv"><span class="scm-kv-k">NEIS 학사일정 건수</span><span class="scm-kv-v">{fmt_num(detail.get("live_schedule_rows"))}건</span></div>
              <div class="scm-kv"><span class="scm-kv-k">NEIS 식단·식수 건수</span><span class="scm-kv-v">{fmt_num(detail.get("live_meal_rows"))}건</span></div>
            </div>
          </div>
        </div>
        """
    )


def render_footer_strip(items: Sequence[str]) -> None:
    joined = " &nbsp;·&nbsp; ".join(items)
    render_html(f'<div class="scm-footer"><div>{joined}</div><div><strong>v2.9.2</strong></div></div>')

def render_period_selector_bar(
    period_meta: dict[str, Any],
    key_prefix: str = "t3",
    on_change_cb: Any = None,
) -> str:
    """Slim v2.9.0 global Year × Month period selector bar synced via st.session_state['selected_ym'].

    Matches watermarked_img_2928789076460922813.png:
      Left : '기준 기간' label + segmented year pill toggle + compact month dropdown
      Right: live collection status pill from data/manifest.json
    """
    months_by_year: dict[str, list[str]] = period_meta.get("months_by_year") or {}
    years: list[str] = list(period_meta.get("years") or [])
    partitions: dict[str, dict[str, Any]] = period_meta.get("partitions") or {}
    default_ym = str(period_meta.get("default_ym") or "2025-12")
    all_months: list[str] = list(period_meta.get("months") or [])

    if not years:
        years = ["2025"]
        months_by_year = {"2025": [default_ym]}
        all_months = [default_ym]

    cur_ym = str(st.session_state.get("selected_ym") or "").strip()
    if not cur_ym or (all_months and cur_ym not in all_months):
        cur_ym = default_ym if (not all_months or default_ym in all_months) else all_months[-1]
        st.session_state["selected_ym"] = cur_ym

    cur_year = cur_ym[:4]
    if cur_year not in months_by_year:
        cur_year = years[-1]
        cur_ym = months_by_year[cur_year][-1]
        st.session_state["selected_ym"] = cur_ym

    avail_yms_for_year = sorted(months_by_year.get(cur_year) or [cur_ym])

    def _set_year(yr: str) -> None:
        yr_months = sorted(months_by_year.get(yr) or [])
        if not yr_months:
            return
        # Prefer same month number if available, else latest month in that year
        cur_mo = str(st.session_state.get("selected_ym") or cur_ym)[5:7]
        target = f"{yr}-{cur_mo}"
        next_ym = target if target in yr_months else yr_months[-1]
        st.session_state["selected_ym"] = next_ym
        if callable(on_change_cb):
            on_change_cb(next_ym)

    def _on_month_select() -> None:
        picked = st.session_state.get(f"{key_prefix}_ym_month_sel")
        if picked and str(picked) != str(st.session_state.get("selected_ym") or ""):
            st.session_state["selected_ym"] = str(picked)
            if callable(on_change_cb):
                on_change_cb(str(picked))

    # Sync local selectbox state to shared selected_ym
    sel_key = f"{key_prefix}_ym_month_sel"
    if st.session_state.get(sel_key) not in avail_yms_for_year or st.session_state.get(sel_key) != cur_ym:
        st.session_state[sel_key] = cur_ym

    # Status pill values from manifest.json / partition meta
    p_rec = partitions.get(cur_ym) or {}
    off_cnt = int(p_rec.get("offices_count") or 0)
    meal_rows = int(p_rec.get("meal_rows") or 0)
    is_complete = bool(p_rec.get("is_complete")) or (off_cnt >= 17)
    pill_cls = "complete" if is_complete else "partial"
    if is_complete:
        pill_text = f"17/17 시도 수집 완료 · 식단 {meal_rows:,}행"
    else:
        pill_text = f"{off_cnt}/17 시도 수집 · 식단 {meal_rows:,}행"

    with st.container(key=f"{key_prefix}_ym_bar"):
        # Compute dynamic column weights: label + year pills + month dropdown + flexible spacer + status pill
        n_yrs = max(1, len(years))
        col_weights = [0.68] + [0.64] * n_yrs + [0.85, 1.8, 2.5]
        try:
            cols = st.columns(col_weights, gap="small", vertical_alignment="center")
        except TypeError:
            cols = st.columns(col_weights, gap="small")
        with cols[0]:
            render_html('<div class="ym-bar-lbl">기준 기간</div>')
        for idx, yr in enumerate(years):
            with cols[1 + idx]:
                st.button(
                    f"{yr}년",
                    key=f"{key_prefix}_ym_yr_{yr}",
                    type="primary" if yr == cur_year else "secondary",
                    use_container_width=True,
                    on_click=_set_year,
                    args=(yr,),
                )
        with cols[1 + n_yrs]:
            st.selectbox(
                "월 선택",
                options=avail_yms_for_year,
                format_func=lambda v: f"{int(str(v)[5:7])}월",
                key=sel_key,
                label_visibility="collapsed",
                on_change=_on_month_select,
            )
        with cols[3 + n_yrs]:
            render_html(
                f'<div class="ym-status-wrap">'
                f'<span class="ym-status-pill {pill_cls}">'
                f'<i class="ym-status-dot"></i>{html.escape(pill_text)}'
                f'</span></div>'
            )
    return cur_ym


def level_badge(level_code: Any) -> str:
    """Color-coded school level badge (초/중/고/코드 25)."""
    lc = str(level_code or "").strip()
    if lc == "02":
        return '<span class="scm-lv-pill scm-lv-el">초</span>'
    if lc == "03":
        return '<span class="scm-lv-pill scm-lv-mid">중</span>'
    if lc == "04":
        return '<span class="scm-lv-pill scm-lv-high">고</span>'
    if lc == "25":
        return '<span class="scm-lv-pill scm-lv-etc">코드 25</span>'
    return f'<span class="scm-lv-pill scm-lv-etc">{html.escape(lc or "-")}</span>'



def fmt_krw_korean(thousand_krw: Any) -> str:
    """Format thousand KRW (천원) into readable Korean format: e.g. '1억 8,240만원' or '7,105만원'."""
    if thousand_krw is None or thousand_krw == "":
        return "-"
    try:
        man_won = int(round(float(thousand_krw) / 10.0))  # 천원 -> 만원
    except (ValueError, TypeError):
        return "-"
    if man_won <= 0:
        return "-" if man_won == 0 else f"-{abs(man_won):,}만원"
    eok = man_won // 10_000
    rem_man = man_won % 10_000
    if eok > 0 and rem_man > 0:
        return f"{eok:,}억 {rem_man:,}만원"
    if eok > 0:
        return f"{eok:,}억원"
    return f"{rem_man:,}만원"


def build_page_numbers(current: int, total: int) -> list[int | str]:
    """Return compact pagination tokens matching mockup: [1, 2, 3, 4, 5, '...', N]."""
    tot = max(1, int(total))
    cur = min(max(1, int(current)), tot)
    if tot <= 7:
        return list(range(1, tot + 1))
    if cur <= 4:
        return [1, 2, 3, 4, 5, "...", tot]
    if cur >= tot - 3:
        return [1, "...", tot - 4, tot - 3, tot - 2, tot - 1, tot]
    return [1, "...", cur - 1, cur, cur + 1, "...", tot]


_EXCEL_HEADERS = [
    "NEIS 코드",
    "학교명",
    "학교급코드",
    "시도교육청",
    "급식방식",
    "학생수",
    "조리원",
    "식단가",
    "2025 결산액(천원)",
    "매칭 상태",
]


def _row_to_excel_tuple(r: dict[str, Any]) -> tuple[Any, ...]:
    off_short = r.get("office_short")
    sg_label = r.get("sigungu_label")
    if off_short is None or sg_label is None:
        from data_access.queries import EDU_OFFICE_NAMES, extract_sigungu_label
        off_code = str(r.get("atpt_code") or "")
        if off_short is None:
            _, off_short = EDU_OFFICE_NAMES.get(off_code, (str(r.get("ju_org_nm") or ""), off_code))
        if sg_label is None:
            sg_label = extract_sigungu_label(r.get("region_patched"))
    return (
        r.get("sd_schul_code") or "",
        r.get("school_name") or "",
        r.get("school_level_code") or "",
        f"{off_short or '-'} ({sg_label or '-'})",
        r.get("meal_mode") or ("비급식" if int(r.get("is_meal_target") or 0) == 0 else "-"),
        r.get("student_count"),
        r.get("staff_count"),
        "",
        r.get("total_amt_clean"),
        r.get("match_status") or "",
    )


def build_explorer_excel_bytes(rows: Sequence[dict[str, Any]]) -> tuple[bytes, str, str]:
    """Export filtered rows as .xlsx via openpyxl write_only=True, with safe UTF-8-SIG CSV fallback."""
    import io

    try:
        from openpyxl import Workbook  # type: ignore

        wb = Workbook(write_only=True)
        ws = wb.create_sheet(title="전국학교탐색")
        ws.append(_EXCEL_HEADERS)
        for r in rows:
            ws.append(_row_to_excel_tuple(r))
        buf = io.BytesIO()
        wb.save(buf)
        return (
            buf.getvalue(),
            "school_meal_explorer.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    except Exception:
        import csv

        sbuf = io.StringIO()
        w = csv.writer(sbuf)
        w.writerow(_EXCEL_HEADERS)
        for r in rows:
            w.writerow(_row_to_excel_tuple(r))
        return sbuf.getvalue().encode("utf-8-sig"), "school_meal_explorer.csv", "text/csv"


def _build_explorer_excel_for_filter(
    db_mtime: float,
    sido: str,
    level: str,
    meal_type: str,
    match_status: str,
    query: str,
    db_path: str | None = None,
    choseong: str = "ALL",
) -> tuple[bytes, str, str]:
    from data_access.queries import _load_filtered_schools_cached

    raw_rows, _ = _load_filtered_schools_cached(
        db_mtime, sido, level, meal_type, match_status, query, db_path, choseong
    )
    if not raw_rows:
        return b"", "school_meal_explorer.xlsx", "application/octet-stream"
    return build_explorer_excel_bytes(raw_rows)


try:
    import streamlit as _st_xl  # type: ignore

    get_explorer_excel_cached = _st_xl.cache_data(max_entries=16, show_spinner=False)(
        _build_explorer_excel_for_filter
    )
except Exception:
    get_explorer_excel_cached = _build_explorer_excel_for_filter




_T2_COLGROUP_HTML = (
    "<colgroup>"
            '<col style="width:88px;">'
            '<col style="width:13%;">'
            '<col style="width:60px;">'
            '<col style="width:11%;">'
            '<col style="width:68px;">'
            '<col style="width:66px;">'
            '<col style="width:58px;">'
            '<col style="width:58px;">'
            '<col style="width:118px;">'
            '<col style="width:184px;">'
            '<col style="width:100px;">'
            "</colgroup>"
)

_T2_THEAD_HTML = (
    "<thead><tr>"
    "<th>NEIS 코드</th>"
    "<th>학교명</th>"
    '<th style="text-align:center;">학교급</th>'
    "<th>시도교육청</th>"
    '<th style="text-align:center;">급식방식</th>'
    '<th class="num">학생수</th>'
    '<th class="num">조리원</th>'
    '<th class="num">식단가</th>'
    '<th class="num scm-t2-budget-hdr">2025 결산액</th>'
    '<th class="scm-t2-bar-hdr">예산 규모 (미니 바)</th>'
    '<th style="text-align:center;">매칭 상태</th>'
    "</tr></thead>"
)


def render_explorer_table_header() -> None:
    """Render standalone 11-column header row sharing exact v2.3.3 colgroup widths."""
    render_html(
        f'<div class="scm-table-wrap scm-t2-hdr-wrap">'
        f'<table class="scm-t2-table scm-t2-hdr-only">{_T2_COLGROUP_HTML}{_T2_THEAD_HTML}</table>'
        f'</div>'
    )


def build_explorer_row_html(
    r: dict[str, Any],
    budget_p99: int,
    is_active: bool = False,
) -> str:
    """Render one 11-column clickable row with exact v2.3.3 badges, 186px mini bar & spacing."""
    scale = max(1, int(budget_p99 or 1))
    tr_cls = ' class="scm-t2-row-active"' if is_active else ""
    st_val = str(r.get("match_status") or "UNMATCHED")
    tone = "green" if st_val == "MATCHED" else ("amber" if st_val == "REVIEW_REQUIRED" else "coral")
    badge_txt = "REVIEW" if st_val == "REVIEW_REQUIRED" else st_val

    sg_lbl = str(r.get("sigungu_label") or "").strip()
    off_short = str(r.get("office_short") or "-")
    region_txt = f"{off_short} ({sg_lbl})" if sg_lbl and sg_lbl != "미분류" else off_short

    mode_raw = str(r.get("meal_mode") or "").strip()
    if not mode_raw:
        mode_txt = "비급식" if int(r.get("is_meal_target") or 0) == 0 else "-"
    elif "직영" in mode_raw:
        mode_txt = "직영"
    elif "위탁" in mode_raw:
        mode_txt = "위탁"
    else:
        mode_txt = mode_raw

    stu_raw = r.get("student_count")
    stu_txt = f"{int(stu_raw):,}명" if stu_raw not in (None, "") and int(stu_raw) > 0 else "-"

    stf_raw = r.get("staff_count")
    stf_txt = f"{int(stf_raw):,}명" if stf_raw not in (None, "") and int(stf_raw) > 0 else "-"

    amt = r.get("total_amt_clean")
    amt_korean = fmt_krw_korean(amt)

    if amt is not None and int(amt) > 0:
        pct_val = min(100, max(1, int(round(int(amt) * 100.0 / scale))))
        full_cnt = pct_val // 10
        rem_pct = (pct_val % 10) * 10
        segs = []
        for i in range(10):
            if i < full_cnt:
                segs.append('<span class="scm-seg10-b scm-seg10-on"></span>')
            elif i == full_cnt and rem_pct > 0:
                segs.append(
                    f'<span class="scm-seg10-b scm-seg10-part" '
                    f'style="background:linear-gradient(90deg, #2C6E49 {rem_pct}%, transparent {rem_pct}%);"></span>'
                )
            else:
                segs.append('<span class="scm-seg10-b"></span>')
        blocks = "".join(segs)
        bar_cell = f'<div class="scm-seg10-wrap"><span class="scm-seg10">{blocks}</span><span class="scm-seg10-pct">{pct_val}%</span></div>'
    else:
        bar_cell = '<span style="color:#9BA39D;">-</span>'

    return (
        f'<div class="scm-table-wrap scm-t2-row-wrap">'
        f'<table class="scm-t2-table scm-t2-row-only">{_T2_COLGROUP_HTML}<tbody>'
        f"<tr{tr_cls}>"
        f'<td class="code">{html.escape(str(r.get("sd_schul_code") or "-"))}</td>'
        f'<td class="keepall scm-t2-school-name">{html.escape(str(r.get("school_name") or "-"))}</td>'
        f'<td style="text-align:center;">{level_badge(r.get("school_level_code"))}</td>'
        f'<td class="keepall">{html.escape(region_txt)}</td>'
        f'<td style="text-align:center;">{html.escape(mode_txt)}</td>'
        f'<td class="num">{stu_txt}</td>'
        f'<td class="num">{stf_txt}</td>'
        f'<td class="num" style="color:#8A948D;">-</td>'
        f'<td class="num scm-t2-budget-amt">{html.escape(amt_korean)}</td>'
        f'<td class="scm-t2-bar-cell">{bar_cell}</td>'
        f'<td style="text-align:center;">{status_pill(badge_txt, tone)}</td>'
        f"</tr>"
        f"</tbody></table></div>"
    )


def render_explorer_table_card(
    rows: Sequence[dict[str, Any]],
    total_count: int,
    page: int,
    page_size: int,
    budget_p99: int,
    empty_text: str = "선택한 필터 조건에 일치하는 학교가 없습니다.",
    include_header: bool = True,
    selected_code: str | None = None,
) -> None:
    """Tab 2 v2.3.0 11-column table matching image_5d24c0.jpg 1:1 (real DB values only)."""
    scale = max(1, int(budget_p99 or 1))
    active_code = selected_code or (str(rows[0].get("schoolinfo_code") or "") if rows else "")

    if rows:
        body_rows = []
        for r in rows:
            sc_code = str(r.get("schoolinfo_code") or "")
            tr_cls = ' class="scm-t2-row-active"' if active_code and sc_code == active_code else ""
            st_val = str(r.get("match_status") or "UNMATCHED")
            tone = "green" if st_val == "MATCHED" else ("amber" if st_val == "REVIEW_REQUIRED" else "coral")
            badge_txt = "REVIEW" if st_val == "REVIEW_REQUIRED" else st_val

            sg_lbl = str(r.get("sigungu_label") or "").strip()
            off_short = str(r.get("office_short") or "-")
            region_txt = f"{off_short} ({sg_lbl})" if sg_lbl and sg_lbl != "미분류" else off_short

            mode_raw = str(r.get("meal_mode") or "").strip()
            if not mode_raw:
                mode_txt = "비급식" if int(r.get("is_meal_target") or 0) == 0 else "-"
            elif "직영" in mode_raw:
                mode_txt = "직영"
            elif "위탁" in mode_raw:
                mode_txt = "위탁"
            else:
                mode_txt = mode_raw

            stu_raw = r.get("student_count")
            stu_txt = f"{int(stu_raw):,}명" if stu_raw not in (None, "") and int(stu_raw) > 0 else "-"

            stf_raw = r.get("staff_count")
            stf_txt = f"{int(stf_raw):,}명" if stf_raw not in (None, "") and int(stf_raw) > 0 else "-"

            # Strictly honest: no nationwide per-school unit price exists in DB
            unit_price_txt = "-"

            amt = r.get("total_amt_clean")
            amt_korean = fmt_krw_korean(amt)

            if amt is not None and int(amt) > 0:
                pct_val = min(100, max(1, int(round(int(amt) * 100.0 / scale))))
                full_cnt = pct_val // 10
                rem_pct = (pct_val % 10) * 10
                segs = []
                for i in range(10):
                    if i < full_cnt:
                        segs.append('<span class="scm-seg10-b scm-seg10-on"></span>')
                    elif i == full_cnt and rem_pct > 0:
                        segs.append(
                            f'<span class="scm-seg10-b scm-seg10-part" '
                            f'style="background:linear-gradient(90deg, #2C6E49 {rem_pct}%, transparent {rem_pct}%);"></span>'
                        )
                    else:
                        segs.append('<span class="scm-seg10-b"></span>')
                blocks = "".join(segs)
                bar_cell = f'<div class="scm-seg10-wrap"><span class="scm-seg10">{blocks}</span><span class="scm-seg10-pct">{pct_val}%</span></div>'
            else:
                bar_cell = '<span style="color:#9BA39D;">-</span>'

            body_rows.append(
                f"""
                <tr{tr_cls}>
                  <td class="code">{html.escape(str(r.get("sd_schul_code") or "-"))}</td>
                  <td class="keepall scm-t2-school-name">{html.escape(str(r.get("school_name") or "-"))}</td>
                  <td style="text-align:center;">{level_badge(r.get("school_level_code"))}</td>
                  <td class="keepall">{html.escape(region_txt)}</td>
                  <td style="text-align:center;">{html.escape(mode_txt)}</td>
                  <td class="num">{stu_txt}</td>
                  <td class="num">{stf_txt}</td>
                  <td class="num" style="color:#8A948D;">{unit_price_txt}</td>
                  <td class="num scm-t2-budget-amt">{html.escape(amt_korean)}</td>
                  <td class="scm-t2-bar-cell">{bar_cell}</td>
                  <td style="text-align:center;">{status_pill(badge_txt, tone)}</td>
                </tr>
                """
            )
        table_html = (
            '<div class="scm-table-wrap">'
            '<table class="scm-t2-table">'
            "<colgroup>"
            '<col style="width:88px;">'
            '<col style="width:13%;">'
            '<col style="width:60px;">'
            '<col style="width:11%;">'
            '<col style="width:68px;">'
            '<col style="width:66px;">'
            '<col style="width:58px;">'
            '<col style="width:58px;">'
            '<col style="width:118px;">'
            '<col style="width:184px;">'
            '<col style="width:100px;">'
            "</colgroup>"
            "<thead><tr>"
            "<th>NEIS 코드</th>"
            "<th>학교명</th>"
            '<th style="text-align:center;">학교급</th>'
            "<th>시도교육청</th>"
            '<th style="text-align:center;">급식방식</th>'
            '<th class="num">학생수</th>'
            '<th class="num">조리원</th>'
            '<th class="num">식단가</th>'
            '<th class="num scm-t2-budget-hdr">2025 결산액</th>'
            '<th class="scm-t2-bar-hdr">예산 규모 (미니 바)</th>'
            '<th style="text-align:center;">매칭 상태</th>'
            "</tr></thead>"
            f'<tbody>{"".join(body_rows)}</tbody>'
            "</table></div>"
        )
    else:
        table_html = f'<div style="font-size:13.5px;color:{MUTED_TEXT};padding:1.2rem 0;text-align:center;">{html.escape(empty_text)}</div>'

    if include_header:
        render_html(
            f"""
            <div class="scm-card" style="margin-bottom:0.65rem;">
              <div class="scm-card-head">
                <div><div class="scm-card-title">전국 학교 탐색 목록</div></div>
                {status_pill(f"{total_count:,}개교", "green" if total_count > 0 else "gray")}
              </div>
              {table_html}
            </div>
            """
        )
    else:
        render_html(table_html)


def _humanize_match_method(raw: Any) -> tuple[str, str]:
    """Return (short_korean_label, raw_db_code) for 매칭 방식 chip & tooltip."""
    code = str(raw or "").strip()
    if not code:
        return "-", ""
    u = code.upper()
    if "3KEY" in u:
        return "3키 일치", code
    if "EXACT" in u and "NAME" in u:
        return "명칭·주소 일치", code
    if "NEIS" in u:
        return "NEIS 일치", code
    if "NAME" in u and "ADDR" in u:
        return "명칭·주소 일치", code
    if "POSTAL" in u or "ZIP" in u:
        return "우편번호 일치", code
    if "MANUAL" in u:
        return "수동 일치", code
    if "EXACT" in u:
        return "정확 일치", code
    if "FUZZY" in u:
        return "유사 일치", code
    return code, code


def _short_level_label(detail: dict[str, Any]) -> str:
    lc = str(detail.get("school_level_code") or "").strip()
    if lc == "02":
        return "초"
    if lc == "03":
        return "중"
    if lc == "04":
        return "고"
    if lc == "25":
        return "방송통신중"
    return str(detail.get("school_level_name") or lc or "-")


def _format_meal_ops_label(detail: dict[str, Any]) -> str:
    sp_raw = str(detail.get("serving_place") or "").strip()
    if sp_raw in ("O", "o", "○", "ㅇ", "Y", "y", "1"):
        return "실시"
    if sp_raw in ("X", "x", "×", "N", "n", "0"):
        return "미실시"
    if sp_raw:
        return sp_raw
    return "실시" if int(detail.get("is_meal_target") or 0) == 1 else "미실시"


def build_school_detail_card_v2_html(
    detail: dict[str, Any],
    *,
    hidden: bool = False,
    data_code: str = "",
) -> str:
    """Build Tab 2 v2.3.10 unified-typography 3-col detail card HTML (6+6 real DB chips)."""
    from data_access.queries import EDU_OFFICE_NAMES, extract_sigungu_label

    st_eff = str(detail.get("match_status_eff") or "UNMATCHED")
    pill_tone = "green" if st_eff == "MATCHED" else ("amber" if st_eff == "REVIEW_REQUIRED" else "coral")
    badge_txt = "REVIEW" if st_eff == "REVIEW_REQUIRED" else st_eff

    off_code = str(detail.get("office_code_resolved") or "")
    _, off_short = EDU_OFFICE_NAMES.get(off_code, (str(detail.get("ju_org_nm") or "-"), off_code or "-"))
    sg_label = extract_sigungu_label(detail.get("region_patched"))
    loc_txt = f"{off_short} {sg_label}" if sg_label and sg_label != "미분류" else off_short
    neis_cd = str(detail.get("sd_schul_code") or "-")

    mm_label, mm_raw = _humanize_match_method(detail.get("match_method"))
    mm_title_attr = f' title="{html.escape(mm_raw)}"' if mm_raw else ""

    edu_amt = detail.get("edu_office_amt")
    loc_amt = detail.get("local_gov_amt")
    par_amt = detail.get("parent_amt")
    oth_amt = detail.get("other_amt")
    tot_clean = detail.get("total_amt_clean")

    e_val = max(0.0, float(edu_amt or 0))
    l_val = max(0.0, float(loc_amt or 0))
    p_val = max(0.0, float(par_amt or 0))
    o_raw = max(0.0, float(oth_amt or 0))
    tot_num = max(0.0, float(tot_clean)) if tot_clean not in (None, "") else 0.0
    o_val = max(o_raw, tot_num - (e_val + l_val + p_val)) if tot_num > 0 else o_raw
    fund_sum = e_val + l_val + p_val + o_val

    def _seg_html(cls: str, name: str, amt_k: float, pct: float) -> str:
        if pct <= 0:
            return ""
        if pct >= 30.0:
            lbl = (
                f'<div class="scm-d2-seg-top">{name}</div>'
                f'<div class="scm-d2-seg-sub">{pct:.1f}% · {fmt_krw_korean(amt_k)}</div>'
            )
        elif pct >= 15.0:
            lbl = (
                f'<div class="scm-d2-seg-top">{name}</div>'
                f'<div class="scm-d2-seg-sub">{pct:.1f}%</div>'
            )
        elif pct >= 10.0:
            lbl = f'<div class="scm-d2-seg-sub">{pct:.1f}%</div>'
        else:
            lbl = ""
        return f'<div class="scm-d2-seg {cls}" style="width:{pct}%;">{lbl}</div>'

    if fund_sum > 0:
        e_pct = round(e_val * 100.0 / fund_sum, 1)
        l_pct = round(l_val * 100.0 / fund_sum, 1)
        p_pct = round(p_val * 100.0 / fund_sum, 1)
        o_pct = max(0.0, round(100.0 - e_pct - l_pct - p_pct, 1)) if o_val > 0 else 0.0
        segs = [
            _seg_html("scm-fund-edu", "교육청", e_val, e_pct),
            _seg_html("scm-fund-loc", "지자체", l_val, l_pct),
            _seg_html("scm-fund-par", "보호자", p_val, p_pct),
            _seg_html("scm-fund-oth", "기타", o_val, o_pct),
        ]
        tot_label = fmt_krw_korean(tot_clean if tot_clean not in (None, "") else fund_sum)
        fund_block = (
            f'<div class="scm-d2-bar">{"".join(segs)}</div>'
            '<div class="scm-d2-legend-grid">'
            f'<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:{FOREST_GREEN};"></span>교육청</span><span class="scm-d2-leg-v">{fmt_krw_korean(e_val) if e_val > 0 else "0원"} ({e_pct:.1f}%)</span></div>'
            f'<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:{SAGE_GREEN};"></span>지자체</span><span class="scm-d2-leg-v">{fmt_krw_korean(l_val) if l_val > 0 else "0원"} ({l_pct:.1f}%)</span></div>'
            f'<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:{BRONZE};"></span>보호자</span><span class="scm-d2-leg-v">{fmt_krw_korean(p_val) if p_val > 0 else "0원"} ({p_pct:.1f}%)</span></div>'
            f'<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:#94A3B8;"></span>기타</span><span class="scm-d2-leg-v">{fmt_krw_korean(o_val) if o_val > 0 else "0원"} ({o_pct:.1f}%)</span></div>'
            "</div>"
        )
    else:
        tot_label = "-"
        fund_block = (
            '<div class="scm-d2-bar scm-d2-bar-empty"></div>'
            f'<div style="font-size:14px;color:{MUTED_TEXT};margin-top:10px;">결산 재원 내역 없음 (비급식 · 미제출)</div>'
        )

    meal_mode_raw = str(detail.get("meal_mode") or "").strip()
    is_target = int(detail.get("is_meal_target") or 0) == 1
    if "직영" in meal_mode_raw:
        mode_chip = f'<span class="scm-d2-mode-pill scm-d2-mode-green">{html.escape(meal_mode_raw)}</span>'
    elif "위탁" in meal_mode_raw:
        mode_chip = f'<span class="scm-d2-mode-pill scm-d2-mode-amber">{html.escape(meal_mode_raw)}</span>'
    elif meal_mode_raw:
        mode_chip = f'<span class="scm-d2-mode-pill scm-d2-mode-gray">{html.escape(meal_mode_raw)}</span>'
    else:
        mode_chip = '<span class="scm-d2-mode-pill scm-d2-mode-gray">비급식</span>' if not is_target else "-"

    stu_val = detail.get("student_count")
    stf_val = detail.get("staff_count")
    stu_n = int(stu_val) if stu_val not in (None, "") else 0
    stf_n = int(stf_val) if stf_val not in (None, "") else 0

    stu_txt = f"{stu_n:,}명" if stu_n > 0 else "-"
    if stf_n > 0:
        if stu_n > 0:
            stf_txt = f"{stf_n:,}명 ({stu_n / stf_n:.1f}/인)"
        else:
            stf_txt = f"{stf_n:,}명"
    elif "직영" in meal_mode_raw and is_target:
        stf_txt = "0명 (공동조리)"
    else:
        stf_txt = "-"

    # Derived per-student annual budget (만원 단위 반올림)
    if tot_num > 0 and stu_n > 0:
        per_stu_man = int(round((tot_num * 1000.0 / stu_n) / 10_000.0))
        per_stu_txt = f"{per_stu_man:,}만원"
    else:
        per_stu_txt = "-"

    # Consolidated NEIS sync chip
    sched_n = int(detail.get("live_schedule_rows") or 0)
    meal_n = int(detail.get("live_meal_rows") or 0)
    if sched_n == 0 and meal_n == 0:
        neis_sync_html = '<span class="scm-d2-mode-pill scm-d2-mode-soft-gray">수집 대기</span>'
    else:
        neis_sync_html = f'<span class="scm-d2-mode-pill scm-d2-mode-green">학사 {sched_n:,} · 식단 {meal_n:,}</span>'

    meal_ops_txt = _format_meal_ops_label(detail)
    level_short = _short_level_label(detail)

    _dc_attr = f' data-code="{html.escape(data_code)}"' if data_code else ""
    _st_attr = ' style="display:none;"' if hidden else ""
    return (
        f"""
        <div class="scm-card scm-d2-card"{_dc_attr}{_st_attr}>
          <div class="scm-d2-head">
            <div class="scm-d2-head-l">
              <span class="scm-d2-title">{html.escape(str(detail.get("school_name") or "-"))} 상세 · {html.escape(loc_txt)} (NEIS {html.escape(neis_cd)})</span>
              <span class="scm-d2-soft-tag">선택 상세 데이터</span>
            </div>
            <div class="scm-d2-head-r">{status_pill(badge_txt, pill_tone)}</div>
          </div>
          <div class="scm-d2-grid">
            <div class="scm-d2-col">
              <div class="scm-d2-col-title">마스터 · NEIS 브리지</div>
              <div class="scm-d2-chips">
                <div class="scm-d2-chip"><span class="scm-d2-ck">공시코드:</span><span class="scm-d2-cv">{html.escape(str(detail.get("schoolinfo_code") or "-"))}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">교육청 코드:</span><span class="scm-d2-cv">{html.escape(off_code or "-")}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">우편번호:</span><span class="scm-d2-cv">{html.escape(str(detail.get("neis_org_rdnzc") or detail.get("postal_code_clean") or "-"))}</span></div>
                <div class="scm-d2-chip"{mm_title_attr}><span class="scm-d2-ck">매칭 방식:</span><span class="scm-d2-cv">{html.escape(mm_label)}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">학교급:</span><span class="scm-d2-cv">{html.escape(level_short)}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">데이터 기준:</span><span class="scm-d2-cv">2025 결산</span></div>
              </div>
            </div>
            <div class="scm-d2-col scm-d2-col-mid">
              <div class="scm-d2-col-title">2025 결산 재원 내역 (총 {html.escape(tot_label)})</div>
              {fund_block}
            </div>
            <div class="scm-d2-col">
              <div class="scm-d2-col-title">급식 운영 · 실시간 연동</div>
              <div class="scm-d2-chips">
                <div class="scm-d2-chip"><span class="scm-d2-ck">운영 형태:</span><span class="scm-d2-cv">{mode_chip}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">조리원:</span><span class="scm-d2-cv">{html.escape(stf_txt)}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">학생수:</span><span class="scm-d2-cv">{html.escape(stu_txt)}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">급식 운영:</span><span class="scm-d2-cv">{html.escape(meal_ops_txt)}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">1인당 연 결산:</span><span class="scm-d2-cv">{html.escape(per_stu_txt)}</span></div>
                <div class="scm-d2-chip"><span class="scm-d2-ck">NEIS 연동:</span><span class="scm-d2-cv">{neis_sync_html}</span></div>
              </div>
            </div>
          </div>
        </div>
        """
    )


def render_school_detail_card_v2(detail: dict[str, Any]) -> None:
    """Tab 2 v2.3.10 unified-typography 3-col detail card wrapper."""
    render_html(build_school_detail_card_v2_html(detail))


def build_explorer_tr_html(
    r: dict[str, Any],
    budget_p99: int,
    is_active: bool = False,
) -> str:
    """Build one pure <tr> row for v2.3.10 instant st.components.v1.html table."""
    scale = max(1, int(budget_p99 or 1))
    sc_code = str(r.get("schoolinfo_code") or "")
    tr_cls = "scm-t2-click-row is-selected" if is_active else "scm-t2-click-row"
    st_val = str(r.get("match_status") or "UNMATCHED")
    tone = "green" if st_val == "MATCHED" else ("amber" if st_val == "REVIEW_REQUIRED" else "coral")
    badge_txt = "REVIEW" if st_val == "REVIEW_REQUIRED" else st_val

    sg_lbl = str(r.get("sigungu_label") or "").strip()
    off_short = str(r.get("office_short") or "-")
    region_txt = f"{off_short} ({sg_lbl})" if sg_lbl and sg_lbl != "미분류" else off_short

    mode_raw = str(r.get("meal_mode") or "").strip()
    if not mode_raw:
        mode_txt = "비급식" if int(r.get("is_meal_target") or 0) == 0 else "-"
    elif "직영" in mode_raw:
        mode_txt = "직영"
    elif "위탁" in mode_raw:
        mode_txt = "위탁"
    else:
        mode_txt = mode_raw

    stu_raw = r.get("student_count")
    stu_txt = f"{int(stu_raw):,}명" if stu_raw not in (None, "") and int(stu_raw) > 0 else "-"

    stf_raw = r.get("staff_count")
    stf_txt = f"{int(stf_raw):,}명" if stf_raw not in (None, "") and int(stf_raw) > 0 else "-"

    amt = r.get("total_amt_clean")
    amt_korean = fmt_krw_korean(amt)

    if amt is not None and int(amt) > 0:
        pct_val = min(100, max(1, int(round(int(amt) * 100.0 / scale))))
        full_cnt = pct_val // 10
        rem_pct = (pct_val % 10) * 10
        segs = []
        for i in range(10):
            if i < full_cnt:
                segs.append('<span class="scm-seg10-b scm-seg10-on"></span>')
            elif i == full_cnt and rem_pct > 0:
                segs.append(
                    f'<span class="scm-seg10-b scm-seg10-part" '
                    f'style="background:linear-gradient(90deg, #2C6E49 {rem_pct}%, transparent {rem_pct}%);"></span>'
                )
            else:
                segs.append('<span class="scm-seg10-b"></span>')
        blocks = "".join(segs)
        bar_cell = f'<div class="scm-seg10-wrap"><span class="scm-seg10">{blocks}</span><span class="scm-seg10-pct">{pct_val}%</span></div>'
    else:
        bar_cell = '<span style="color:#9BA39D;">-</span>'

    return (
        f'<tr class="{tr_cls}" data-code="{html.escape(sc_code)}">'
        f'<td class="code">{html.escape(str(r.get("sd_schul_code") or "-"))}</td>'
        f'<td class="keepall scm-t2-school-name">{html.escape(str(r.get("school_name") or "-"))}</td>'
        f'<td style="text-align:center;">{level_badge(r.get("school_level_code"))}</td>'
        f'<td class="keepall">{html.escape(region_txt)}</td>'
        f'<td style="text-align:center;">{html.escape(mode_txt)}</td>'
        f'<td class="num">{stu_txt}</td>'
        f'<td class="num">{stf_txt}</td>'
        f'<td class="num" style="color:#8A948D;">-</td>'
        f'<td class="num scm-t2-budget-amt">{html.escape(amt_korean)}</td>'
        f'<td class="scm-t2-bar-cell">{bar_cell}</td>'
        f'<td style="text-align:center;">{status_pill(badge_txt, tone)}</td>'
        f'</tr>'
    )


def build_explorer_iframe_doc(
    rows: Sequence[dict[str, Any]],
    details_by_code: dict[str, dict[str, Any]],
    budget_p99: int,
    active_code: str,
) -> tuple[str, int]:
    """Build single HTML document (10-row table + 10 pre-rendered detail cards) for 0ms JS switching."""
    tr_html = "".join(
        build_explorer_tr_html(
            r,
            budget_p99=budget_p99,
            is_active=(str(r.get("schoolinfo_code") or "") == active_code),
        )
        for r in rows
    )
    cards_html_list = []
    for r in rows:
        sc_code = str(r.get("schoolinfo_code") or "")
        detail = details_by_code.get(sc_code)
        if detail:
            cards_html_list.append(
                build_school_detail_card_v2_html(
                    detail,
                    hidden=(sc_code != active_code),
                    data_code=sc_code,
                )
            )
    cards_html = "".join(cards_html_list)

    # Initial safe height estimate (ResizeObserver refines to exact scrollHeight + 4)
    extra_lines = 0
    for r in rows:
        nm = str(r.get("school_name") or "")
        if len(nm) > 12:
            extra_lines += 1
        if len(nm) > 24:
            extra_lines += 1
    initial_height = 44 + len(rows) * 52 + extra_lines * 18 + 275 + 35

    iframe_css = f"""
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');
    *, *::before, *::after {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: #F7F3EC;
      font-family: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: {SLATE_TEXT};
      overflow: hidden;
      -webkit-font-smoothing: antialiased;
    }}
    #scm-t2-iframe-root {{
      width: 100%;
      margin: 0;
      padding: 0;
      overflow: hidden;
    }}
    .scm-t2-tbl-card {{
      background: #FFFFFF;
      border: 1px solid #E5E0D5;
      border-top: none;
      border-radius: 0 0 14px 14px;
      padding: 0 21.6px 16px 21.6px;
      box-shadow: 0 4px 12px rgba(40, 36, 28, 0.04);
    }}
    .scm-table-wrap {{
      width: 100%;
      border: 1px solid #E5DFD3;
      border-radius: 10px;
      overflow: hidden;
      background: #FFFFFF;
    }}
    table.scm-t2-table {{
      width: 100%;
      border: none;
      border-collapse: collapse;
      table-layout: fixed;
      background: #FFFFFF;
      margin: 0;
    }}
    table.scm-t2-table thead th {{
      background: #FAF8F4;
      color: #5E5A52;
      font-size: 15px;
      font-weight: 700;
      text-align: left;
      padding: 11px 10px;
      border: none;
      border-right: 1px solid #EFECE5;
      border-bottom: 1px solid #E5DFD3;
      white-space: nowrap;
      line-height: 1.25;
      letter-spacing: -0.015em;
    }}
    table.scm-t2-table thead th:first-child {{ border-top-left-radius: 9px; }}
    table.scm-t2-table thead th:last-child {{ border-right: none; border-top-right-radius: 9px; }}
    table.scm-t2-table tbody tr {{
      background: #FFFFFF;
      cursor: pointer;
      transition: background-color 0.08s ease;
    }}
    table.scm-t2-table tbody tr:hover {{
      background: #FAF6EE;
    }}
    table.scm-t2-table tbody tr.is-selected {{
      background: #F7F1E7;
    }}
    table.scm-t2-table tbody td {{
      font-size: 14px;
      color: {SLATE_TEXT};
      padding: 10px 10px;
      border: none;
      border-right: 1px solid #EFECE5;
      border-bottom: 1px solid #EFECE5;
      vertical-align: middle;
      line-height: 1.32;
    }}
    table.scm-t2-table tbody td:last-child {{ border-right: none; }}
    table.scm-t2-table tbody tr:last-child td {{ border-bottom: none; }}
    table.scm-t2-table tbody tr:last-child td:first-child {{ border-bottom-left-radius: 9px; }}
    table.scm-t2-table tbody tr:last-child td:last-child {{ border-bottom-right-radius: 9px; }}
    table.scm-t2-table td.num,
    table.scm-t2-table th.num {{
      text-align: right;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    table.scm-t2-table td.keepall {{
      word-break: keep-all;
      overflow-wrap: break-word;
    }}
    table.scm-t2-table td.code {{
      font-size: 14px;
      font-variant-numeric: tabular-nums;
      color: #4E5550;
      white-space: nowrap;
    }}
    table.scm-t2-table td.scm-t2-school-name,
    table.scm-t2-table td.scm-t2-budget-amt {{
      font-size: 14px;
      font-weight: 600;
    }}
    table.scm-t2-table th.scm-t2-budget-hdr,
    table.scm-t2-table td.scm-t2-budget-amt {{
      padding-right: 14px;
    }}
    table.scm-t2-table th.scm-t2-bar-hdr,
    table.scm-t2-table td.scm-t2-bar-cell {{
      min-width: 184px;
      padding-left: 14px;
      padding-right: 10px;
      text-align: left;
    }}
    .scm-lv-pill {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 25px;
      height: 25px;
      border-radius: 5px;
      color: #FFFFFF;
      font-size: 13px;
      font-weight: 600;
      line-height: 1;
    }}
    .scm-lv-el   {{ background: #7C9E82; }}
    .scm-lv-mid  {{ background: #6B847A; }}
    .scm-lv-high {{ background: #A47B53; }}
    .scm-lv-etc  {{ background: #8E8A82; width: auto; padding: 0 7px; font-size: 11.5px; }}
    .scm-seg10-wrap {{
      display: flex;
      align-items: center;
      justify-content: flex-start;
      gap: 6px;
      white-space: nowrap;
    }}
    .scm-seg10 {{
      display: inline-flex;
      align-items: center;
      gap: 2.5px;
      flex-shrink: 0;
    }}
    .scm-seg10-b {{
      width: 8px;
      height: 8px;
      border-radius: 2px;
      border: 1px solid #CFD4CE;
      background: #FFFFFF;
      display: inline-block;
    }}
    .scm-seg10-on {{
      background: #2C6E49;
      border-color: #2C6E49;
    }}
    .scm-seg10-part {{
      border-color: #2C6E49;
    }}
    .scm-seg10-pct {{
      font-size: 13px;
      font-weight: 500;
      color: #4E5550;
      min-width: 34px;
      font-variant-numeric: tabular-nums;
      text-align: right;
    }}
    .scm-pill {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border-radius: 999px;
      border: 1px solid transparent;
      font-size: 13px;
      font-weight: 600;
      padding: 0.22rem 0.68rem;
      white-space: nowrap;
      line-height: 1.2;
    }}
    .scm-pill-green {{ background: {SOFT_GREEN_BG}; color: {FOREST_GREEN}; border-color: #C2DEC9; }}
    .scm-pill-amber {{ background: {SOFT_AMBER_BG}; color: #8A5B0A; border-color: #EED8AB; }}
    .scm-pill-coral {{ background: {SOFT_CORAL_BG}; color: #A63C1A; border-color: #ECC5B7; }}
    .scm-pill-gray  {{ background: {SOFT_GRAY_BG}; color: {MUTED_TEXT}; border-color: #DDD6CA; }}

    /* Standalone Detail Card (16px Warm Ivory gap) */
    .scm-d2-card {{
      margin-top: 16px;
      background: #FFFFFF;
      border: 1px solid #E5E0D5;
      border-radius: 14px;
      padding: 1.05rem 1.35rem 1.2rem 1.35rem;
      box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04);
    }}
    .scm-d2-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding-bottom: 0.85rem;
      border-bottom: 1px solid #EFECE5;
      margin-bottom: 0.95rem;
    }}
    .scm-d2-head-l {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .scm-d2-title {{
      font-size: 20px;
      font-weight: 700;
      color: {SLATE_TEXT};
      letter-spacing: -0.02em;
    }}
    .scm-d2-soft-tag {{
      display: inline-flex;
      align-items: center;
      padding: 0.2rem 0.62rem;
      border-radius: 999px;
      background: #F1EFEA;
      color: #6B665D;
      font-size: 13px;
      font-weight: 500;
    }}
    .scm-d2-grid {{
      display: grid;
      grid-template-columns: 1.06fr 1.38fr 1.06fr;
      gap: 0;
    }}
    .scm-d2-col {{
      padding: 0 1.1rem;
      min-width: 0;
    }}
    .scm-d2-col:first-child {{ padding-left: 0; }}
    .scm-d2-col:last-child {{ padding-right: 0; }}
    .scm-d2-col-mid {{
      border-left: 1px solid #EFECE5;
      border-right: 1px solid #EFECE5;
    }}
    .scm-d2-col-title {{
      font-size: 15px;
      font-weight: 700;
      color: {SLATE_TEXT};
      margin-bottom: 0.68rem;
      letter-spacing: -0.015em;
    }}
    .scm-d2-chips {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      column-gap: 7px;
      row-gap: 8px;
    }}
    .scm-d2-chip {{
      display: flex;
      align-items: center;
      justify-content: flex-start;
      gap: 5px;
      background: #F6F3EC;
      border-radius: 6px;
      padding: 8px 9px;
      min-width: 0;
      overflow: hidden;
      flex-wrap: nowrap;
    }}
    .scm-d2-ck {{
      font-size: 13.5px;
      font-weight: 500;
      color: #6E695F;
      white-space: nowrap;
      flex-shrink: 0;
    }}
    .scm-d2-cv {{
      font-size: 13.5px;
      font-weight: 600;
      color: {SLATE_TEXT};
      white-space: nowrap;
      overflow: visible;
      text-overflow: clip;
    }}
    .scm-d2-mode-pill {{
      display: inline-flex;
      align-items: center;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      line-height: 1.2;
    }}
    .scm-d2-mode-green {{ background: #6E9476; color: #FFFFFF; }}
    .scm-d2-mode-amber {{ background: #A47B53; color: #FFFFFF; }}
    .scm-d2-mode-gray  {{ background: #EAE6DE; color: #5C5850; }}
    .scm-d2-mode-soft-gray {{ background: #E8E5DE; color: #5E5A52; padding: 2px 9px; }}
    .scm-d2-bar {{
      display: flex;
      width: 100%;
      height: 48px;
      border-radius: 8px;
      overflow: hidden;
      background: #F1EDE5;
      margin-bottom: 0.78rem;
    }}
    .scm-d2-bar-empty {{
      border: 1px dashed #D8D2C6;
      background: #FAF8F4;
    }}
    .scm-d2-seg {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      color: #FFFFFF;
      text-align: center;
      padding: 0 6px;
      line-height: 1.2;
      overflow: hidden;
    }}
    .scm-fund-edu {{ background: {FOREST_GREEN}; }}
    .scm-fund-loc {{ background: {SAGE_GREEN}; }}
    .scm-fund-par {{ background: {BRONZE}; }}
    .scm-fund-oth {{ background: #94A3B8; }}
    .scm-d2-seg-top {{ font-size: 12.5px; font-weight: 700; white-space: nowrap; }}
    .scm-d2-seg-sub {{ font-size: 11.5px; font-weight: 500; opacity: 0.94; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .scm-d2-legend-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      column-gap: 14px;
      row-gap: 8px;
    }}
    .scm-d2-leg {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      font-size: 13px;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }}
    .scm-d2-leg-k {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      color: #5F5B53;
      font-size: 13px;
      font-weight: 500;
      white-space: nowrap;
    }}
    .scm-d2-leg-v {{
      color: {SLATE_TEXT};
      font-size: 13px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    .scm-fund-dot {{
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      flex-shrink: 0;
    }}
    """

    script = """
    (function() {
      var root = document.getElementById('scm-t2-iframe-root');
      if (!root) return;
      var rows = root.querySelectorAll('tr.scm-t2-click-row');
      var cards = root.querySelectorAll('div.scm-d2-card');
      var curRow = root.querySelector('tr.scm-t2-click-row.is-selected');
      var curCard = null;
      for (var i = 0; i < cards.length; i++) {
        if (cards[i].style.display !== 'none') {
          curCard = cards[i];
          break;
        }
      }
      function syncHeight() {
        var h = Math.ceil(root.scrollHeight + 4);
        try {
          if (window.frameElement && window.frameElement.style) {
            window.frameElement.style.height = h + 'px';
          }
        } catch (e) {}
      }
      for (var r = 0; r < rows.length; r++) {
        rows[r].addEventListener('click', function() {
          var code = this.getAttribute('data-code');
          if (!code) return;
          if (curRow && curRow !== this) {
            curRow.classList.remove('is-selected');
          }
          this.classList.add('is-selected');
          curRow = this;
          if (curCard) {
            curCard.style.display = 'none';
          }
          var nextCard = root.querySelector('div.scm-d2-card[data-code="' + code.replace(/"/g, '\\"') + '"]');
          if (nextCard) {
            nextCard.style.display = 'block';
            curCard = nextCard;
          }
          syncHeight();
        });
      }
      syncHeight();
      if (typeof ResizeObserver !== 'undefined') {
        var ro = new ResizeObserver(function() { syncHeight(); });
        ro.observe(root);
      }
      window.addEventListener('load', syncHeight);
    })();
    """

    doc = (
        "<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>"
        f"<style>{iframe_css}</style></head><body>"
        '<div id="scm-t2-iframe-root">'
        '<div class="scm-t2-tbl-card">'
        '<div class="scm-table-wrap">'
        f'<table class="scm-t2-table">{_T2_COLGROUP_HTML}{_T2_THEAD_HTML}<tbody>{tr_html}</tbody></table>'
        "</div></div>"
        f"{cards_html}"
        "</div>"
        f"<script>{script}</script>"
        "</body></html>"
    )
    return doc, initial_height


def build_explorer_spa_html(
    compact_json: str,
    total_schools: int,
    sido_options: Sequence[tuple[str, str]],
) -> tuple[str, int]:
    """Build v2.4.0 full client-side Tab 2 SPA (search, filter, pagination, row click, Excel export)."""
    import json as _json

    # Prevent closing </script> inside JSON strings
    safe_json = compact_json.replace("</", "<\/")
    sido_json = _json.dumps(list(sido_options), ensure_ascii=False, separators=(",", ":")).replace("</", "<\/")

    # Compact crisp SVG line-art icons
    svg_search = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#8C877E" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><line x1="20" y1="20" x2="16.2" y2="16.2"/></svg>'
    svg_dl = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></svg>'
    svg_filter = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polygon points="3 4 21 4 14 12.5 14 19 10 21 10 12.5 3 4"/></svg>'

    spa_css = f"""
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');
    *, *::before, *::after {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: #F7F3EC;
      font-family: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: {SLATE_TEXT};
      overflow: hidden;
      -webkit-font-smoothing: antialiased;
    }}
    #scm-spa-root {{
      width: 100%;
      margin: 0;
      padding: 0 0 4px 0;
      overflow: hidden;
    }}
    .spa-card {{
      background: #FFFFFF;
      border: 1px solid #E5E0D5;
      border-radius: 14px;
      padding: 1.05rem 1.35rem;
      box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04);
    }}
    .spa-filter-card {{
      margin-bottom: 14px;
    }}
    .spa-hdr-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: nowrap;
    }}
    .spa-title-group {{
      display: flex;
      align-items: baseline;
      gap: 10px;
      min-width: 0;
    }}
    .spa-card-title {{
      font-size: 20px;
      font-weight: 700;
      color: {SLATE_TEXT};
      letter-spacing: -0.025em;
      white-space: nowrap;
    }}
    .spa-count-badge {{
      display: inline-flex;
      align-items: center;
      padding: 2px 9px;
      border-radius: 999px;
      background: #E8F2EB;
      color: #2C6E49;
      font-size: 13px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .spa-card-sub {{
      font-size: 13.5px;
      color: #777268;
      margin-top: 3px;
      white-space: nowrap;
    }}
    .spa-inline-sub {{
      font-size: 14px;
      color: #777268;
      font-weight: 400;
      white-space: nowrap;
    }}
    .spa-search-wrap {{
      position: relative;
      width: 340px;
      max-width: 44%;
      flex-shrink: 0;
    }}
    .spa-search-ico {{
      position: absolute;
      left: 12px;
      top: 50%;
      transform: translateY(-50%);
      display: flex;
      pointer-events: none;
    }}
    .spa-search-input {{
      width: 100%;
      height: 38px;
      padding: 0 12px 0 36px;
      border: 1px solid #DDD6CA;
      border-radius: 8px;
      background: #FAF8F4;
      font-family: inherit;
      font-size: 14px;
      color: {SLATE_TEXT};
      outline: none;
      transition: border-color 0.12s, background-color 0.12s;
    }}
    .spa-search-input:focus {{
      border-color: {FOREST_GREEN};
      background: #FFFFFF;
    }}
    .spa-divider {{
      height: 1px;
      background: #EFECE5;
      margin: 12px 0;
    }}
    .spa-sido-row {{
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 10px;
    }}
    .spa-row-lbl {{
      font-size: 15px;
      font-weight: 700;
      color: {SLATE_TEXT};
      width: 76px;
      flex-shrink: 0;
      white-space: nowrap;
    }}
    .spa-sido-chips {{
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      align-items: center;
    }}
    .spa-chip {{
      height: 29px;
      padding: 0 10px;
      border-radius: 6px;
      border: 1px solid #E3DDD2;
      background: #FFFFFF;
      color: #4B463F;
      font-family: inherit;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.08s ease;
    }}
    .spa-chip:hover {{
      border-color: #B9C7BB;
      background: #F4F7F4;
    }}
    .spa-chip.active {{
      background: {FOREST_GREEN};
      border-color: {FOREST_GREEN};
      color: #FFFFFF;
      font-weight: 600;
    }}
    .spa-seg-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }}
    .spa-seg-group {{
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .spa-seg-lbl {{
      font-size: 15px;
      font-weight: 700;
      color: {SLATE_TEXT};
      white-space: nowrap;
    }}
    .spa-seg-track {{
      display: inline-flex;
      align-items: center;
      background: #F4EFE6;
      border-radius: 8px;
      padding: 3px;
      gap: 2px;
    }}
    .spa-seg-btn {{
      height: 28px;
      padding: 0 11px;
      border: none;
      border-radius: 6px;
      background: transparent;
      color: #5E5A52;
      font-family: inherit;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.08s ease;
    }}
    .spa-seg-btn:hover {{
      color: {SLATE_TEXT};
      background: rgba(255,255,255,0.55);
    }}
    .spa-seg-btn.active {{
      background: {FOREST_GREEN};
      color: #FFFFFF;
      font-weight: 600;
      box-shadow: 0 1px 2px rgba(40,36,28,0.12);
    }}
    .spa-hdr-btns {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }}
    .spa-btn {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      height: 36px;
      padding: 0 13px;
      border-radius: 8px;
      border: 1px solid #DDD6CA;
      background: #FFFFFF;
      color: {SLATE_TEXT};
      font-family: inherit;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.1s ease;
    }}
    .spa-btn:hover:not(:disabled) {{
      background: #FAF6EE;
      border-color: #C7BFB0;
    }}
    .spa-btn:disabled {{
      opacity: 0.45;
      cursor: not-allowed;
    }}

    /* Table */
    .scm-table-wrap {{
      width: 100%;
      border: 1px solid #E5DFD3;
      border-radius: 10px;
      overflow: hidden;
      background: #FFFFFF;
      margin-top: 12px;
    }}
    table.scm-t2-table {{
      width: 100%;
      border-collapse: separate;
      border-spacing: 0;
      table-layout: fixed;
      background: #FFFFFF;
      margin: 0;
    }}
    table.scm-t2-table thead th {{
      background: #FAF8F4;
      color: #5E5A52;
      font-size: 15px;
      font-weight: 700;
      text-align: left;
      padding: 11px 10px;
      border-bottom: 1px solid #E5DFD3;
      white-space: nowrap;
      line-height: 1.25;
      letter-spacing: -0.015em;
    }}
    table.scm-t2-table tbody tr {{
      background: #FFFFFF;
      cursor: pointer;
      transition: background-color 0.06s ease;
    }}
    table.scm-t2-table tbody tr:hover {{
      background: #FAF6EE;
    }}
    table.scm-t2-table tbody tr.is-selected {{
      background: #F7F1E7;
    }}
    table.scm-t2-table tbody td {{
      font-size: 14px;
      color: {SLATE_TEXT};
      padding: 10px 10px;
      border-bottom: 1px solid #EFECE5;
      vertical-align: middle;
      line-height: 1.32;
    }}
    table.scm-t2-table tbody tr:last-child td {{
      border-bottom: none;
    }}
    table.scm-t2-table td.num,
    table.scm-t2-table th.num {{
      text-align: right;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    table.scm-t2-table td.keepall {{
      word-break: keep-all;
      overflow-wrap: break-word;
    }}
    table.scm-t2-table td.code {{
      font-size: 14px;
      font-variant-numeric: tabular-nums;
      color: #4E5550;
      white-space: nowrap;
    }}
    table.scm-t2-table td.scm-t2-school-name,
    table.scm-t2-table td.scm-t2-budget-amt {{
      font-size: 14px;
      font-weight: 600;
    }}
    table.scm-t2-table th.scm-t2-budget-hdr,
    table.scm-t2-table td.scm-t2-budget-amt {{
      padding-right: 14px;
    }}
    table.scm-t2-table th.scm-t2-bar-hdr,
    table.scm-t2-table td.scm-t2-bar-cell {{
      min-width: 184px;
      padding-left: 14px;
      padding-right: 10px;
      text-align: left;
    }}
    .spa-empty {{
      padding: 28px 0;
      text-align: center;
      font-size: 14px;
      color: {MUTED_TEXT};
    }}
    .scm-lv-pill {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 25px;
      height: 25px;
      border-radius: 5px;
      color: #FFFFFF;
      font-size: 13px;
      font-weight: 600;
      line-height: 1;
    }}
    .scm-lv-el   {{ background: #7C9E82; }}
    .scm-lv-mid  {{ background: #6B847A; }}
    .scm-lv-high {{ background: #A47B53; }}
    .scm-lv-etc  {{ background: #8E8A82; width: auto; padding: 0 7px; font-size: 11.5px; }}
    .scm-seg10-wrap {{
      display: flex;
      align-items: center;
      justify-content: flex-start;
      gap: 6px;
      white-space: nowrap;
    }}
    .scm-seg10 {{
      display: inline-flex;
      align-items: center;
      gap: 2.5px;
      flex-shrink: 0;
    }}
    .scm-seg10-b {{
      width: 8px;
      height: 8px;
      border-radius: 2px;
      border: 1px solid #CFD4CE;
      background: #FFFFFF;
      display: inline-block;
    }}
    .scm-seg10-on {{
      background: #2C6E49;
      border-color: #2C6E49;
    }}
    .scm-seg10-part {{
      border-color: #2C6E49;
    }}
    .scm-seg10-pct {{
      font-size: 13px;
      font-weight: 500;
      color: #4E5550;
      min-width: 34px;
      font-variant-numeric: tabular-nums;
      text-align: right;
    }}
    .scm-pill {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border-radius: 999px;
      border: 1px solid transparent;
      font-size: 13px;
      font-weight: 600;
      padding: 0.22rem 0.68rem;
      white-space: nowrap;
      line-height: 1.2;
    }}
    .scm-pill-green {{ background: {SOFT_GREEN_BG}; color: {FOREST_GREEN}; border-color: #C2DEC9; }}
    .scm-pill-amber {{ background: {SOFT_AMBER_BG}; color: #8A5B0A; border-color: #EED8AB; }}
    .scm-pill-coral {{ background: {SOFT_CORAL_BG}; color: #A63C1A; border-color: #ECC5B7; }}
    .scm-pill-gray  {{ background: {SOFT_GRAY_BG}; color: {MUTED_TEXT}; border-color: #DDD6CA; }}

    /* Pagination */
    .spa-pg-bar {{
      display: flex;
      flex-shrink: 0;
      min-height: 44px;
      align-items: center;
      justify-content: space-between;
      margin-top: 12px;
      padding-top: 12px;
      border-top: 1px solid #EFECE5;
      gap: 12px;
    }}
    .spa-pg-spacer {{
      width: 140px;
      flex-shrink: 0;
    }}
    .spa-pg-btns {{
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      flex: 1;
    }}
    .spa-pg-btn {{
      min-width: 32px;
      height: 32px;
      padding: 0 9px;
      border-radius: 7px;
      border: 1px solid #E3DDD2;
      background: #FFFFFF;
      color: #4B463F;
      font-family: inherit;
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      white-space: nowrap;
    }}
    .spa-pg-btn:hover:not(:disabled) {{
      background: #FAF6EE;
    }}
    .spa-pg-btn.active {{
      background: #E8F2EB;
      border-color: #B7D4BF;
      color: {FOREST_GREEN};
      font-weight: 700;
    }}
    .spa-pg-btn:disabled {{
      opacity: 0.4;
      cursor: not-allowed;
    }}
    .spa-pg-dots {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      height: 32px;
      padding: 0 4px;
      font-size: 14px;
      color: #8C877E;
      line-height: 1;
    }}
    .spa-pg-meta {{
      width: 165px;
      text-align: right;
      font-size: 14px;
      color: #5E5A52;
      white-space: nowrap;
      flex-shrink: 0;
      font-variant-numeric: tabular-nums;
    }}

    /* Standalone Detail Card */
    .scm-d2-card {{
      margin-top: 16px;
      background: #FFFFFF;
      border: 1px solid #E5E0D5;
      border-radius: 14px;
      padding: 1.05rem 1.35rem 1.2rem 1.35rem;
      box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04);
    }}
    .scm-d2-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding-bottom: 0.85rem;
      border-bottom: 1px solid #EFECE5;
      margin-bottom: 0.95rem;
    }}
    .scm-d2-head-l {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .scm-d2-title {{
      font-size: 20px;
      font-weight: 700;
      color: {SLATE_TEXT};
      letter-spacing: -0.02em;
    }}
    .scm-d2-soft-tag {{
      display: inline-flex;
      align-items: center;
      padding: 0.2rem 0.62rem;
      border-radius: 999px;
      background: #F1EFEA;
      color: #6B665D;
      font-size: 13px;
      font-weight: 500;
    }}
    .scm-d2-grid {{
      display: grid;
      grid-template-columns: 1.06fr 1.38fr 1.06fr;
      gap: 0;
    }}
    .scm-d2-col {{ padding: 0 1.1rem; min-width: 0; }}
    .scm-d2-col:first-child {{ padding-left: 0; }}
    .scm-d2-col:last-child {{ padding-right: 0; }}
    .scm-d2-col-mid {{
      border-left: 1px solid #EFECE5;
      border-right: 1px solid #EFECE5;
    }}
    .scm-d2-col-title {{
      font-size: 15px;
      font-weight: 700;
      color: {SLATE_TEXT};
      margin-bottom: 0.68rem;
      letter-spacing: -0.015em;
    }}
    .scm-d2-chips {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      column-gap: 7px;
      row-gap: 8px;
    }}
    .scm-d2-chip {{
      display: flex;
      align-items: center;
      justify-content: flex-start;
      gap: 5px;
      background: #F6F3EC;
      border-radius: 6px;
      padding: 8px 9px;
      min-width: 0;
      overflow: hidden;
      flex-wrap: nowrap;
    }}
    .scm-d2-ck {{ font-size: 13.5px; font-weight: 500; color: #6E695F; white-space: nowrap; flex-shrink: 0; }}
    .scm-d2-cv {{ font-size: 13.5px; font-weight: 600; color: {SLATE_TEXT}; white-space: nowrap; overflow: visible; text-overflow: clip; }}
    .scm-d2-mode-pill {{
      display: inline-flex;
      align-items: center;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      line-height: 1.2;
    }}
    .scm-d2-mode-green {{ background: #6E9476; color: #FFFFFF; }}
    .scm-d2-mode-amber {{ background: #A47B53; color: #FFFFFF; }}
    .scm-d2-mode-gray  {{ background: #EAE6DE; color: #5C5850; }}
    .scm-d2-mode-soft-gray {{ background: #E8E5DE; color: #5E5A52; padding: 2px 9px; }}
    .scm-d2-bar {{
      display: flex;
      width: 100%;
      height: 48px;
      border-radius: 8px;
      overflow: hidden;
      background: #F1EDE5;
      margin-bottom: 0.78rem;
    }}
    .scm-d2-bar-empty {{ border: 1px dashed #D8D2C6; background: #FAF8F4; }}
    .scm-d2-seg {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      color: #FFFFFF;
      text-align: center;
      padding: 0 6px;
      line-height: 1.2;
      overflow: hidden;
    }}
    .scm-fund-edu {{ background: {FOREST_GREEN}; }}
    .scm-fund-loc {{ background: {SAGE_GREEN}; }}
    .scm-fund-par {{ background: {BRONZE}; }}
    .scm-fund-oth {{ background: #94A3B8; }}
    .scm-d2-seg-top {{ font-size: 12.5px; font-weight: 700; white-space: nowrap; }}
    .scm-d2-seg-sub {{ font-size: 11.5px; font-weight: 500; opacity: 0.94; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .scm-d2-legend-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      column-gap: 14px;
      row-gap: 8px;
    }}
    .scm-d2-leg {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      font-size: 13px;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }}
    .scm-d2-leg-k {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      color: #5F5B53;
      font-size: 13px;
      font-weight: 500;
      white-space: nowrap;
    }}
    .scm-d2-leg-v {{
      color: {SLATE_TEXT};
      font-size: 13px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    .scm-fund-dot {{
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      flex-shrink: 0;
    }}
    """

    spa_js = f"""
    (function() {{
      var PAYLOAD = {safe_json};
      var SIDO_OPTS = {sido_json};
      var ALL_ROWS = PAYLOAD.rows || [];
      var TOTAL_ALL = PAYLOAD.total || ALL_ROWS.length;
      var P99 = Math.max(1, PAYLOAD.p99 || 1);
      var PAGE_SIZE = 10;

      // Field indices in compact array-of-arrays:
      // 0:schoolinfo_code 1:atpt_code 2:neis_code 3:school_name 4:level
      // 5:sido_short 6:sigungu 7:meal_type 8:is_meal_target 9:student_count
      // 10:staff_count 11:total_amt_k 12:edu_amt_k 13:gov_amt_k 14:parent_amt_k
      // 15:other_amt_k 16:zip_code 17:match_status 18:match_method
      // 19:neis_cal_count 20:neis_meal_count 21:has_zero_flag 22:serving_ops

      var state = {{
        office: 'ALL',
        level: 'ALL',
        mode: 'ALL',
        match: 'ALL',
        query: '',
        page: 1,
        selectedCode: ''
      }};
      var filtered = ALL_ROWS;
      var debounceTimer = null;
      var xlsxLoading = null;

      var root = document.getElementById('scm-spa-root');
      var elBadge = document.getElementById('spa-filter-badge');
      var elSub = document.getElementById('spa-tbl-sub');
      var elSearch = document.getElementById('spa-search');
      var elSidoWrap = document.getElementById('spa-sido-chips');
      var elTbody = document.getElementById('spa-tbody');
      var elTblWrap = document.getElementById('spa-tbl-wrap');
      var elEmpty = document.getElementById('spa-empty');
      var elPgBtns = document.getElementById('spa-pg-btns');
      var elPgMeta = document.getElementById('spa-pg-meta');
      var elDetail = document.getElementById('spa-detail');
      var elBtnDl = document.getElementById('spa-btn-dl');
      var elBtnReset = document.getElementById('spa-btn-reset');

      function esc(s) {{
        return String(s == null ? '' : s)
          .replace(/&/g, '&amp;')
          .replace(/</g, '&lt;')
          .replace(/>/g, '&gt;')
          .replace(/"/g, '&quot;')
          .replace(/'/g, '&#39;');
      }}

      function fmtNum(n) {{
        return Number(n || 0).toLocaleString('ko-KR');
      }}

      function fmtKrw(tk) {{
        if (tk == null || tk === '' || Number(tk) <= 0) return '-';
        var krw = Math.round(Number(tk) * 1000);
        if (krw >= 100000000) {{
          var eok = Math.floor(krw / 100000000);
          var man = Math.round((krw % 100000000) / 10000);
          return man > 0 ? (eok.toLocaleString('ko-KR') + '억 ' + man.toLocaleString('ko-KR') + '만원') : (eok.toLocaleString('ko-KR') + '억원');
        }}
        if (krw >= 10000) {{
          return Math.round(krw / 10000).toLocaleString('ko-KR') + '만원';
        }}
        return krw.toLocaleString('ko-KR') + '원';
      }}

      function levelBadge(lc) {{
        if (lc === '02') return '<span class="scm-lv-pill scm-lv-el">초</span>';
        if (lc === '03') return '<span class="scm-lv-pill scm-lv-mid">중</span>';
        if (lc === '04') return '<span class="scm-lv-pill scm-lv-high">고</span>';
        if (lc === '25') return '<span class="scm-lv-pill scm-lv-etc">코드 25</span>';
        return '<span class="scm-lv-pill scm-lv-etc">' + esc(lc || '-') + '</span>';
      }}

      function shortLevel(lc) {{
        if (lc === '02') return '초';
        if (lc === '03') return '중';
        if (lc === '04') return '고';
        if (lc === '25') return '방송통신중';
        return lc || '-';
      }}

      function humanizeMatch(raw) {{
        var c = String(raw || '').trim();
        if (!c) return ['-', ''];
        var u = c.toUpperCase();
        if (u.indexOf('3KEY') >= 0) return ['3키 일치', c];
        if (u.indexOf('EXACT') >= 0 && u.indexOf('NAME') >= 0) return ['명칭·주소 일치', c];
        if (u.indexOf('NEIS') >= 0) return ['NEIS 일치', c];
        if (u.indexOf('NAME') >= 0 && u.indexOf('ADDR') >= 0) return ['명칭·주소 일치', c];
        if (u.indexOf('POSTAL') >= 0 || u.indexOf('ZIP') >= 0) return ['우편번호 일치', c];
        if (u.indexOf('MANUAL') >= 0) return ['수동 일치', c];
        if (u.indexOf('EXACT') >= 0) return ['정확 일치', c];
        if (u.indexOf('FUZZY') >= 0) return ['유사 일치', c];
        return [c, c];
      }}

      function pillHtml(status) {{
        var st = String(status || 'UNMATCHED');
        var tone = st === 'MATCHED' ? 'green' : (st === 'REVIEW_REQUIRED' ? 'amber' : 'coral');
        var txt = st === 'REVIEW_REQUIRED' ? 'REVIEW' : st;
        return '<span class="scm-pill scm-pill-' + tone + '">' + esc(txt) + '</span>';
      }}

      function miniBarHtml(amt) {{
        if (amt == null || amt <= 0) return '<span style="color:#9BA39D;">-</span>';
        var pct = Math.min(100, Math.max(1, Math.round(amt * 100 / P99)));
        var full = Math.floor(pct / 10);
        var rem = (pct % 10) * 10;
        var s = '';
        for (var i = 0; i < 10; i++) {{
          if (i < full) s += '<span class="scm-seg10-b scm-seg10-on"></span>';
          else if (i === full && rem > 0) s += '<span class="scm-seg10-b scm-seg10-part" style="background:linear-gradient(90deg,#2C6E49 ' + rem + '%,transparent ' + rem + '%);"></span>';
          else s += '<span class="scm-seg10-b"></span>';
        }}
        return '<div class="scm-seg10-wrap"><span class="scm-seg10">' + s + '</span><span class="scm-seg10-pct">' + pct + '%</span></div>';
      }}

      function buildPageNumbers(cur, total) {{
        if (total <= 7) {{
          var a = [];
          for (var i = 1; i <= total; i++) a.push(i);
          return a;
        }}
        var out = [];
        if (cur <= 4) {{
          out = [1, 2, 3, 4, 5, '...', total];
        }} else if (cur >= total - 3) {{
          out = [1, '...', total - 4, total - 3, total - 2, total - 1, total];
        }} else {{
          out = [1, '...', cur - 1, cur, cur + 1, '...', total];
        }}
        return out;
      }}

      function syncHeight() {{
        var h = Math.ceil(root.scrollHeight + 4);
        try {{
          if (window.frameElement && window.frameElement.style) {{
            window.frameElement.style.height = h + 'px';
          }}
        }} catch (e) {{}}
      }}

      function applyFilter() {{
        var off = state.office;
        var lvl = state.level;
        var md = state.mode;
        var mt = state.match;
        var q = state.query.trim().toLowerCase();
        var res = [];
        for (var i = 0; i < ALL_ROWS.length; i++) {{
          var r = ALL_ROWS[i];
          if (off !== 'ALL' && r[1] !== off) continue;
          if (lvl !== 'ALL' && r[4] !== lvl) continue;
          if (md !== 'ALL') {{
            var mm = r[7];
            if (md === '직영' && mm.indexOf('직영') < 0) continue;
            if (md === '위탁' && mm.indexOf('위탁') < 0) continue;
            if (md === '공동조리' && !(mm.indexOf('공동') >= 0 || r[21] === 1)) continue;
            if (md === '비급식' && r[8] !== 0) continue;
          }}
          if (mt !== 'ALL') {{
            if (mt === 'REVIEW' || mt === 'REVIEW_REQUIRED') {{
              if (r[17] !== 'REVIEW_REQUIRED') continue;
            }} else if (r[17] !== mt) continue;
          }}
          if (q) {{
            var hit = (
              r[3].toLowerCase().indexOf(q) >= 0 ||
              r[2].toLowerCase().indexOf(q) >= 0 ||
              r[0].toLowerCase().indexOf(q) >= 0 ||
              r[5].toLowerCase().indexOf(q) >= 0 ||
              r[6].toLowerCase().indexOf(q) >= 0
            );
            if (!hit) continue;
          }}
          res.push(r);
        }}
        filtered = res;
        var totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
        if (state.page > totalPages) state.page = totalPages;
        if (state.page < 1) state.page = 1;
        renderView();
      }}

      function renderDetail(r) {{
        if (!r) {{
          elDetail.style.display = 'none';
          elDetail.innerHTML = '';
          return;
        }}
        var locTxt = r[6] ? (r[5] + ' ' + r[6]) : r[5];
        var mm = humanizeMatch(r[18]);
        var mmTitle = mm[1] ? ' title="' + esc(mm[1]) + '"' : '';

        var eVal = Math.max(0, r[12] || 0);
        var lVal = Math.max(0, r[13] || 0);
        var pVal = Math.max(0, r[14] || 0);
        var oRaw = Math.max(0, r[15] || 0);
        var totNum = Math.max(0, r[11] || 0);
        var oVal = totNum > 0 ? Math.max(oRaw, totNum - (eVal + lVal + pVal)) : oRaw;
        var fundSum = eVal + lVal + pVal + oVal;

        function segHtml(cls, name, amtK, pct) {{
          if (pct <= 0) return '';
          var lbl = '';
          if (pct >= 30) lbl = '<div class="scm-d2-seg-top">' + name + '</div><div class="scm-d2-seg-sub">' + pct.toFixed(1) + '% · ' + fmtKrw(amtK) + '</div>';
          else if (pct >= 15) lbl = '<div class="scm-d2-seg-top">' + name + '</div><div class="scm-d2-seg-sub">' + pct.toFixed(1) + '%</div>';
          else if (pct >= 10) lbl = '<div class="scm-d2-seg-sub">' + pct.toFixed(1) + '%</div>';
          return '<div class="scm-d2-seg ' + cls + '" style="width:' + pct + '%;">' + lbl + '</div>';
        }}

        var totLabel = '-';
        var fundBlock = '';
        if (fundSum > 0) {{
          var ePct = Math.round(eVal * 1000 / fundSum) / 10;
          var lPct = Math.round(lVal * 1000 / fundSum) / 10;
          var pPct = Math.round(pVal * 1000 / fundSum) / 10;
          var oPct = oVal > 0 ? Math.max(0, Math.round((100 - ePct - lPct - pPct) * 10) / 10) : 0;
          totLabel = fmtKrw(totNum > 0 ? totNum : fundSum);
          fundBlock =
            '<div class="scm-d2-bar">' +
            segHtml('scm-fund-edu', '교육청', eVal, ePct) +
            segHtml('scm-fund-loc', '지자체', lVal, lPct) +
            segHtml('scm-fund-par', '보호자', pVal, pPct) +
            segHtml('scm-fund-oth', '기타', oVal, oPct) +
            '</div>' +
            '<div class="scm-d2-legend-grid">' +
            '<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:{FOREST_GREEN};"></span>교육청</span><span class="scm-d2-leg-v">' + (eVal > 0 ? fmtKrw(eVal) : '0원') + ' (' + ePct.toFixed(1) + '%)</span></div>' +
            '<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:{SAGE_GREEN};"></span>지자체</span><span class="scm-d2-leg-v">' + (lVal > 0 ? fmtKrw(lVal) : '0원') + ' (' + lPct.toFixed(1) + '%)</span></div>' +
            '<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:{BRONZE};"></span>보호자</span><span class="scm-d2-leg-v">' + (pVal > 0 ? fmtKrw(pVal) : '0원') + ' (' + pPct.toFixed(1) + '%)</span></div>' +
            '<div class="scm-d2-leg"><span class="scm-d2-leg-k"><span class="scm-fund-dot" style="background:#94A3B8;"></span>기타</span><span class="scm-d2-leg-v">' + (oVal > 0 ? fmtKrw(oVal) : '0원') + ' (' + oPct.toFixed(1) + '%)</span></div>' +
            '</div>';
        }} else {{
          fundBlock = '<div class="scm-d2-bar scm-d2-bar-empty"></div><div style="font-size:14px;color:{MUTED_TEXT};margin-top:10px;">결산 재원 내역 없음 (비급식 · 미제출)</div>';
        }}

        var mmRaw = r[7];
        var isTgt = r[8] === 1;
        var modePill = '-';
        if (mmRaw.indexOf('직영') >= 0) modePill = '<span class="scm-d2-mode-pill scm-d2-mode-green">' + esc(mmRaw) + '</span>';
        else if (mmRaw.indexOf('위탁') >= 0) modePill = '<span class="scm-d2-mode-pill scm-d2-mode-amber">' + esc(mmRaw) + '</span>';
        else if (mmRaw) modePill = '<span class="scm-d2-mode-pill scm-d2-mode-gray">' + esc(mmRaw) + '</span>';
        else modePill = !isTgt ? '<span class="scm-d2-mode-pill scm-d2-mode-gray">비급식</span>' : '-';

        var stuN = r[9] || 0;
        var stfN = r[10] || 0;
        var stuTxt = stuN > 0 ? fmtNum(stuN) + '명' : '-';
        var stfTxt = '-';
        if (stfN > 0) stfTxt = stuN > 0 ? (fmtNum(stfN) + '명 (' + (stuN / stfN).toFixed(1) + '/인)') : (fmtNum(stfN) + '명');
        else if (mmRaw.indexOf('직영') >= 0 && isTgt) stfTxt = '0명 (공동조리)';

        var perStuTxt = (totNum > 0 && stuN > 0) ? (fmtNum(Math.round((totNum * 1000 / stuN) / 10000)) + '만원') : '-';
        var calN = r[19] || 0;
        var mealN = r[20] || 0;
        var neisHtml = (calN === 0 && mealN === 0)
          ? '<span class="scm-d2-mode-pill scm-d2-mode-soft-gray">수집 대기</span>'
          : '<span class="scm-d2-mode-pill scm-d2-mode-green">학사 ' + fmtNum(calN) + ' · 식단 ' + fmtNum(mealN) + '</span>';

        elDetail.style.display = 'block';
        elDetail.innerHTML =
          '<div class="scm-d2-head">' +
            '<div class="scm-d2-head-l">' +
              '<span class="scm-d2-title">' + esc(r[3]) + ' 상세 · ' + esc(locTxt) + ' (NEIS ' + esc(r[2] || '-') + ')</span>' +
              '<span class="scm-d2-soft-tag">선택 상세 데이터</span>' +
            '</div>' +
            '<div class="scm-d2-head-r">' + pillHtml(r[17]) + '</div>' +
          '</div>' +
          '<div class="scm-d2-grid">' +
            '<div class="scm-d2-col">' +
              '<div class="scm-d2-col-title">마스터 · NEIS 브리지</div>' +
              '<div class="scm-d2-chips">' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">공시코드:</span><span class="scm-d2-cv">' + esc(r[0] || '-') + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">교육청 코드:</span><span class="scm-d2-cv">' + esc(r[1] || '-') + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">우편번호:</span><span class="scm-d2-cv">' + esc(r[16] || '-') + '</span></div>' +
                '<div class="scm-d2-chip"' + mmTitle + '><span class="scm-d2-ck">매칭 방식:</span><span class="scm-d2-cv">' + esc(mm[0]) + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">학교급:</span><span class="scm-d2-cv">' + esc(shortLevel(r[4])) + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">데이터 기준:</span><span class="scm-d2-cv">2025 결산</span></div>' +
              '</div>' +
            '</div>' +
            '<div class="scm-d2-col scm-d2-col-mid">' +
              '<div class="scm-d2-col-title">2025 결산 재원 내역 (총 ' + esc(totLabel) + ')</div>' +
              fundBlock +
            '</div>' +
            '<div class="scm-d2-col">' +
              '<div class="scm-d2-col-title">급식 운영 · 실시간 연동</div>' +
              '<div class="scm-d2-chips">' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">운영 형태:</span><span class="scm-d2-cv">' + modePill + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">조리원:</span><span class="scm-d2-cv">' + esc(stfTxt) + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">학생수:</span><span class="scm-d2-cv">' + esc(stuTxt) + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">급식 운영:</span><span class="scm-d2-cv">' + esc(r[22] || '-') + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">1인당 연 결산:</span><span class="scm-d2-cv">' + esc(perStuTxt) + '</span></div>' +
                '<div class="scm-d2-chip"><span class="scm-d2-ck">NEIS 연동:</span><span class="scm-d2-cv">' + neisHtml + '</span></div>' +
              '</div>' +
            '</div>' +
          '</div>';
      }}

      function renderView() {{
        var cnt = filtered.length;
        elBadge.textContent = fmtNum(cnt) + '개교';
        elSub.textContent = '전체 ' + fmtNum(TOTAL_ALL) + '개교 중 필터 검색 ' + fmtNum(cnt) + '개';
        elBtnDl.disabled = (cnt === 0);

        var totalPages = Math.max(1, Math.ceil(cnt / PAGE_SIZE));
        var start = (state.page - 1) * PAGE_SIZE;
        var pageRows = filtered.slice(start, start + PAGE_SIZE);

        if (cnt === 0) {{
          elTblWrap.style.display = 'none';
          elEmpty.style.display = 'block';
          elTbody.innerHTML = '';
          elPgBtns.innerHTML = '';
          elPgMeta.textContent = 'Page 1 of 1 (10개씩)';
          renderDetail(null);
          syncHeight();
          return;
        }}

        elTblWrap.style.display = 'block';
        elEmpty.style.display = 'none';

        // Ensure selected row is on current page
        var selRow = null;
        for (var k = 0; k < pageRows.length; k++) {{
          if (pageRows[k][0] === state.selectedCode) {{ selRow = pageRows[k]; break; }}
        }}
        if (!selRow) {{
          selRow = pageRows[0];
          state.selectedCode = selRow[0];
        }}

        var trs = '';
        for (var i = 0; i < pageRows.length; i++) {{
          var r = pageRows[i];
          var cls = (r[0] === state.selectedCode) ? 'scm-t2-click-row is-selected' : 'scm-t2-click-row';
          var regTxt = r[6] ? (r[5] + ' (' + r[6] + ')') : r[5];
          var modeTxt = !r[7] ? (r[8] === 0 ? '비급식' : '-') : (r[7].indexOf('직영') >= 0 ? '직영' : (r[7].indexOf('위탁') >= 0 ? '위탁' : r[7]));
          var stuTxt = r[9] > 0 ? fmtNum(r[9]) + '명' : '-';
          var stfTxt = r[10] > 0 ? fmtNum(r[10]) + '명' : '-';
          trs += '<tr class="' + cls + '" data-idx="' + i + '">' +
            '<td class="code">' + esc(r[2] || '-') + '</td>' +
            '<td class="keepall scm-t2-school-name">' + esc(r[3]) + '</td>' +
            '<td style="text-align:center;">' + levelBadge(r[4]) + '</td>' +
            '<td class="keepall">' + esc(regTxt) + '</td>' +
            '<td style="text-align:center;">' + esc(modeTxt) + '</td>' +
            '<td class="num">' + stuTxt + '</td>' +
            '<td class="num">' + stfTxt + '</td>' +
            '<td class="num" style="color:#8A948D;">-</td>' +
            '<td class="num scm-t2-budget-amt">' + esc(fmtKrw(r[11])) + '</td>' +
            '<td class="scm-t2-bar-cell">' + miniBarHtml(r[11]) + '</td>' +
            '<td style="text-align:center;">' + pillHtml(r[17]) + '</td>' +
          '</tr>';
        }}
        elTbody.innerHTML = trs;

        // Bind instant row click
        var trEls = elTbody.querySelectorAll('tr.scm-t2-click-row');
        for (var j = 0; j < trEls.length; j++) {{
          trEls[j].addEventListener('click', function() {{
            var idx = Number(this.getAttribute('data-idx'));
            var picked = pageRows[idx];
            if (!picked) return;
            var prev = elTbody.querySelector('tr.is-selected');
            if (prev) prev.classList.remove('is-selected');
            this.classList.add('is-selected');
            state.selectedCode = picked[0];
            renderDetail(picked);
            syncHeight();
          }});
        }}

        // Pagination
        var tokens = buildPageNumbers(state.page, totalPages);
        var ph = '<button class="spa-pg-btn" data-p="' + (state.page - 1) + '"' + (state.page <= 1 ? ' disabled' : '') + '>이전</button>';
        for (var t = 0; t < tokens.length; t++) {{
          if (tokens[t] === '...') {{
            ph += '<span class="spa-pg-dots">…</span>';
          }} else {{
            var pn = tokens[t];
            ph += '<button class="spa-pg-btn' + (pn === state.page ? ' active' : '') + '" data-p="' + pn + '">' + pn + '</button>';
          }}
        }}
        ph += '<button class="spa-pg-btn" data-p="' + (state.page + 1) + '"' + (state.page >= totalPages ? ' disabled' : '') + '>다음</button>';
        elPgBtns.innerHTML = ph;
        var pBtns = elPgBtns.querySelectorAll('button[data-p]');
        for (var b = 0; b < pBtns.length; b++) {{
          pBtns[b].addEventListener('click', function() {{
            if (this.disabled) return;
            state.page = Number(this.getAttribute('data-p'));
            renderView();
          }});
        }}
        elPgMeta.textContent = 'Page ' + fmtNum(state.page) + ' of ' + fmtNum(totalPages) + ' (10개씩)';

        renderDetail(selRow);
        syncHeight();
      }}

      function downloadCsvFallback(headers, dataRows) {{
        var lines = [headers.join(',')];
        for (var i = 0; i < dataRows.length; i++) {{
          var row = dataRows[i];
          var cols = [];
          for (var j = 0; j < row.length; j++) {{
            var val = String(row[j] == null ? '' : row[j]).replace(/"/g, '""');
            cols.push('"' + val + '"');
          }}
          lines.push(cols.join(','));
        }}
        var blob = new Blob(['\uFEFF' + lines.join('\r\n')], {{ type: 'text/csv;charset=utf-8;' }});
        var url = URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.href = url;
        a.download = 'school_meal_explorer.csv';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }}

      function loadSheetJs() {{
        if (window.XLSX) return Promise.resolve(window.XLSX);
        if (xlsxLoading) return xlsxLoading;
        xlsxLoading = new Promise(function(resolve, reject) {{
          var sc = document.createElement('script');
          sc.src = 'https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js';
          sc.async = true;
          sc.onload = function() {{ if (window.XLSX) resolve(window.XLSX); else reject(new Error('XLSX missing')); }};
          sc.onerror = function() {{ reject(new Error('CDN failed')); }};
          document.head.appendChild(sc);
        }});
        return xlsxLoading;
      }}

      function exportFiltered() {{
        if (!filtered.length) return;
        var headers = ['공시코드','교육청코드','NEIS코드','학교명','학교급','시도교육청','시군구','급식방식','학생수','조리원수','2025결산액(천원)','교육청지원(천원)','지자체지원(천원)','보호자부담(천원)','기타지원(천원)','우편번호','매칭상태','매칭방식'];
        var dataRows = filtered.map(function(r) {{
          return [r[0], r[1], r[2], r[3], shortLevel(r[4]), r[5], r[6], r[7], r[9], r[10], r[11] == null ? '' : r[11], r[12], r[13], r[14], r[15], r[16], r[17], r[18]];
        }});
        loadSheetJs().then(function(XLSX) {{
          var ws = XLSX.utils.aoa_to_sheet([headers].concat(dataRows));
          var wb = XLSX.utils.book_new();
          XLSX.utils.book_append_sheet(wb, ws, '전국학교탐색');
          XLSX.writeFile(wb, 'school_meal_explorer.xlsx');
        }}).catch(function() {{
          downloadCsvFallback(headers, dataRows);
        }});
      }}

      function syncChipUI() {{
        var sChips = elSidoWrap.querySelectorAll('button.spa-chip');
        for (var i = 0; i < sChips.length; i++) {{
          sChips[i].classList.toggle('active', sChips[i].getAttribute('data-val') === state.office);
        }}
        var groups = ['level', 'mode', 'match'];
        for (var g = 0; g < groups.length; g++) {{
          var key = groups[g];
          var btns = root.querySelectorAll('button.spa-seg-btn[data-group="' + key + '"]');
          for (var j = 0; j < btns.length; j++) {{
            btns[j].classList.toggle('active', btns[j].getAttribute('data-val') === state[key]);
          }}
        }}
      }}

      // Build sido chips
      var scHtml = '';
      for (var si = 0; si < SIDO_OPTS.length; si++) {{
        var o = SIDO_OPTS[si];
        scHtml += '<button class="spa-chip' + (o[0] === 'ALL' ? ' active' : '') + '" data-val="' + esc(o[0]) + '">' + esc(o[1]) + '</button>';
      }}
      elSidoWrap.innerHTML = scHtml;
      var sBtns = elSidoWrap.querySelectorAll('button.spa-chip');
      for (var sb = 0; sb < sBtns.length; sb++) {{
        sBtns[sb].addEventListener('click', function() {{
          state.office = this.getAttribute('data-val');
          state.page = 1;
          syncChipUI();
          applyFilter();
        }});
      }}

      // Bind segment controls
      var segBtns = root.querySelectorAll('button.spa-seg-btn');
      for (var sg = 0; sg < segBtns.length; sg++) {{
        segBtns[sg].addEventListener('click', function() {{
          var grp = this.getAttribute('data-group');
          state[grp] = this.getAttribute('data-val');
          state.page = 1;
          syncChipUI();
          applyFilter();
        }});
      }}

      // Debounced search (30ms)
      elSearch.addEventListener('input', function() {{
        var v = this.value;
        if (debounceTimer) clearTimeout(debounceTimer);
        debounceTimer = setTimeout(function() {{
          state.query = v;
          state.page = 1;
          applyFilter();
        }}, 30);
      }});

      // Reset & Export
      elBtnReset.addEventListener('click', function() {{
        state.office = 'ALL';
        state.level = 'ALL';
        state.mode = 'ALL';
        state.match = 'ALL';
        state.query = '';
        state.page = 1;
        state.selectedCode = '';
        elSearch.value = '';
        syncChipUI();
        applyFilter();
      }});
      elBtnDl.addEventListener('click', exportFiltered);

      // Initial render + ResizeObserver
      applyFilter();
      if (typeof ResizeObserver !== 'undefined') {{
        var ro = new ResizeObserver(function() {{ syncHeight(); }});
        ro.observe(root);
      }}
      window.addEventListener('load', syncHeight);
    }})();
    """

    doc = (
        "<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>"
        f"<style>{spa_css}</style></head><body>"
        '<div id="scm-spa-root">'
        # Filter Card
        '<div class="spa-card spa-filter-card">'
          '<div class="spa-hdr-row">'
            '<div>'
              '<div class="spa-title-group">'
                '<span class="spa-card-title">탐색 필터</span>'
                f'<span class="spa-count-badge" id="spa-filter-badge">{total_schools:,}개교</span>'
              '</div>'
              '<div class="spa-card-sub">시도 · 학교급 · 급식방식 · 매칭 상태로 즉시 필터링</div>'
            '</div>'
            '<div class="spa-search-wrap">'
              f'<span class="spa-search-ico">{svg_search}</span>'
              '<input type="text" id="spa-search" class="spa-search-input" placeholder="학교명, NEIS 코드, 공시코드, 지역 검색...">'
            '</div>'
          '</div>'
          '<div class="spa-divider"></div>'
          '<div class="spa-sido-row">'
            '<div class="spa-row-lbl">시도교육청</div>'
            '<div class="spa-sido-chips" id="spa-sido-chips"></div>'
          '</div>'
          '<div class="spa-seg-row">'
            '<div class="spa-seg-group"><span class="spa-seg-lbl">학교급</span><div class="spa-seg-track">'
              '<button class="spa-seg-btn active" data-group="level" data-val="ALL">전체</button>'
              '<button class="spa-seg-btn" data-group="level" data-val="02">초</button>'
              '<button class="spa-seg-btn" data-group="level" data-val="03">중</button>'
              '<button class="spa-seg-btn" data-group="level" data-val="04">고</button>'
              '<button class="spa-seg-btn" data-group="level" data-val="25">코드 25</button>'
            '</div></div>'
            '<div class="spa-seg-group"><span class="spa-seg-lbl">급식방식</span><div class="spa-seg-track">'
              '<button class="spa-seg-btn active" data-group="mode" data-val="ALL">전체</button>'
              '<button class="spa-seg-btn" data-group="mode" data-val="직영">직영</button>'
              '<button class="spa-seg-btn" data-group="mode" data-val="위탁">위탁</button>'
              '<button class="spa-seg-btn" data-group="mode" data-val="공동조리">공동조리</button>'
              '<button class="spa-seg-btn" data-group="mode" data-val="비급식">비급식</button>'
            '</div></div>'
            '<div class="spa-seg-group"><span class="spa-seg-lbl">매칭</span><div class="spa-seg-track">'
              '<button class="spa-seg-btn active" data-group="match" data-val="ALL">전체</button>'
              '<button class="spa-seg-btn" data-group="match" data-val="MATCHED">MATCHED</button>'
              '<button class="spa-seg-btn" data-group="match" data-val="UNMATCHED">UNMATCHED</button>'
              '<button class="spa-seg-btn" data-group="match" data-val="REVIEW">REVIEW</button>'
            '</div></div>'
          '</div>'
        '</div>'
        # Table Card
        '<div class="spa-card">'
          '<div class="spa-hdr-row">'
            '<div class="spa-title-group">'
              '<span class="spa-card-title">전국 학교 탐색 목록</span>'
              f'<span class="spa-inline-sub" id="spa-tbl-sub">전체 {total_schools:,}개교 중 필터 검색 {total_schools:,}개</span>'
            '</div>'
            '<div class="spa-hdr-btns">'
              f'<button class="spa-btn" id="spa-btn-dl">{svg_dl}<span>엑셀 다운로드</span></button>'
              f'<button class="spa-btn" id="spa-btn-reset">{svg_filter}<span>필터 초기화</span></button>'
            '</div>'
          '</div>'
          '<div class="scm-table-wrap" id="spa-tbl-wrap">'
            f'<table class="scm-t2-table">{_T2_COLGROUP_HTML}{_T2_THEAD_HTML}<tbody id="spa-tbody"></tbody></table>'
          '</div>'
          '<div class="spa-empty" id="spa-empty" style="display:none;">선택한 필터 조건에 일치하는 학교가 없습니다.</div>'
          '<div class="spa-pg-bar">'
            '<div class="spa-pg-spacer"></div>'
            '<div class="spa-pg-btns" id="spa-pg-btns"></div>'
            '<div class="spa-pg-meta" id="spa-pg-meta">Page 1 of 1 (10개씩)</div>'
          '</div>'
        '</div>'
        # Standalone Detail Card
        '<div class="scm-d2-card" id="spa-detail" style="display:none;"></div>'
        '</div>'
        f'<script>{spa_js}</script>'
        '</body></html>'
    )
    return doc, 1220


def build_fast10_table_iframe_doc(
    rows: Sequence[dict[str, Any]],
    budget_p99: int,
    active_code: str,
    channel_id: str,
) -> tuple[str, int]:
    """Build v2.4.5 Iframe 1: 10-row pure HTML table with v2.4.2 single border & BroadcastChannel emitter."""
    import json as _json

    tr_parts = []
    for idx, r in enumerate(rows):
        sc_code = str(r.get("schoolinfo_code") or "")
        tr_html = build_explorer_tr_html(r, budget_p99=budget_p99, is_active=(sc_code == active_code))
        tr_html = tr_html.replace("<tr ", f'<tr data-idx="{idx}" ', 1)
        tr_parts.append(tr_html)
    tbody_html = "".join(tr_parts)

    extra_lines = 0
    for r in rows:
        nm = str(r.get("school_name") or "")
        if len(nm) > 12:
            extra_lines += 1
        if len(nm) > 24:
            extra_lines += 1
    initial_height = 46 + len(rows) * 52 + extra_lines * 18 + 14
    safe_ch = _json.dumps(str(channel_id))

    css = f"""
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');
    *, *::before, *::after {{ box-sizing: border-box; }}
    html, body {{
      margin: 0; padding: 0; background: #FFFFFF;
      font-family: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: {SLATE_TEXT}; overflow: hidden; -webkit-font-smoothing: antialiased;
    }}
    #scm-t2-tbl-root {{
      width: 100%; margin: 0; padding: 10px 21.6px 4px 21.6px; background: #FFFFFF;
    }}
    .scm-table-wrap {{
      width: 100%; border: 1px solid #E5DFD3; border-radius: 10px; overflow: hidden; background: #FFFFFF;
    }}
    table.scm-t2-table {{
      width: 100%; border: none; border-collapse: collapse; table-layout: fixed; background: #FFFFFF; margin: 0;
    }}
    table.scm-t2-table thead th {{
      background: #FAF8F4; color: #5E5A52; font-size: 15px; font-weight: 700; text-align: left;
      padding: 11px 10px; border: none; border-right: 1px solid #EFECE5; border-bottom: 1px solid #E5DFD3;
      white-space: nowrap; line-height: 1.25; letter-spacing: -0.015em;
    }}
    table.scm-t2-table thead th:first-child {{ border-top-left-radius: 9px; }}
    table.scm-t2-table thead th:last-child {{ border-right: none; border-top-right-radius: 9px; }}
    table.scm-t2-table tbody tr {{ background: #FFFFFF; cursor: pointer; transition: background-color 0.06s ease; }}
    table.scm-t2-table tbody tr:hover {{ background: #FAF6EE; }}
    table.scm-t2-table tbody tr.is-selected {{ background: #F7F1E7; }}
    table.scm-t2-table tbody td {{
      font-size: 14px; color: {SLATE_TEXT}; padding: 10px 10px; border: none;
      border-right: 1px solid #EFECE5; border-bottom: 1px solid #EFECE5; vertical-align: middle; line-height: 1.32;
    }}
    table.scm-t2-table tbody td:last-child {{ border-right: none; }}
    table.scm-t2-table tbody tr:last-child td {{ border-bottom: none; }}
    table.scm-t2-table tbody tr:last-child td:first-child {{ border-bottom-left-radius: 9px; }}
    table.scm-t2-table tbody tr:last-child td:last-child {{ border-bottom-right-radius: 9px; }}
    table.scm-t2-table td.num, table.scm-t2-table th.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    table.scm-t2-table td.keepall {{ word-break: keep-all; overflow-wrap: break-word; }}
    table.scm-t2-table td.code {{ font-size: 14px; font-variant-numeric: tabular-nums; color: #4E5550; white-space: nowrap; }}
    table.scm-t2-table td.scm-t2-school-name, table.scm-t2-table td.scm-t2-budget-amt {{ font-size: 14px; font-weight: 600; }}
    table.scm-t2-table th.scm-t2-budget-hdr, table.scm-t2-table td.scm-t2-budget-amt {{ padding-right: 14px; }}
    table.scm-t2-table th.scm-t2-bar-hdr, table.scm-t2-table td.scm-t2-bar-cell {{ min-width: 184px; padding-left: 14px; padding-right: 10px; text-align: left; }}
    .scm-lv-pill {{ display: inline-flex; align-items: center; justify-content: center; width: 25px; height: 25px; border-radius: 5px; color: #FFFFFF; font-size: 13px; font-weight: 600; line-height: 1; }}
    .scm-lv-el {{ background: #7C9E82; }} .scm-lv-mid {{ background: #6B847A; }} .scm-lv-high {{ background: #A47B53; }} .scm-lv-etc {{ background: #8E8A82; width: auto; padding: 0 7px; font-size: 11.5px; }}
    .scm-seg10-wrap {{ display: flex; align-items: center; justify-content: flex-start; gap: 6px; white-space: nowrap; }}
    .scm-seg10 {{ display: inline-flex; align-items: center; gap: 2.5px; flex-shrink: 0; }}
    .scm-seg10-b {{ width: 8px; height: 8px; border-radius: 2px; border: 1px solid #CFD4CE; background: #FFFFFF; display: inline-block; }}
    .scm-seg10-on {{ background: #2C6E49; border-color: #2C6E49; }}
    .scm-seg10-part {{ border-color: #2C6E49; }}
    .scm-seg10-pct {{ font-size: 13px; font-weight: 500; color: #4E5550; min-width: 34px; font-variant-numeric: tabular-nums; text-align: right; }}
    .scm-pill {{ display: inline-flex; align-items: center; justify-content: center; border-radius: 999px; border: 1px solid transparent; font-size: 13px; font-weight: 600; padding: 0.22rem 0.68rem; white-space: nowrap; line-height: 1.2; }}
    .scm-pill-green {{ background: {SOFT_GREEN_BG}; color: {FOREST_GREEN}; border-color: #C2DEC9; }}
    .scm-pill-amber {{ background: {SOFT_AMBER_BG}; color: #8A5B0A; border-color: #EED8AB; }}
    .scm-pill-coral {{ background: {SOFT_CORAL_BG}; color: #A63C1A; border-color: #ECC5B7; }}
    .scm-pill-gray  {{ background: {SOFT_GRAY_BG}; color: {MUTED_TEXT}; border-color: #DDD6CA; }}
    """

    js = f"""
    (function() {{
      var CH_ID = {safe_ch};
      var root = document.getElementById('scm-t2-tbl-root');
      if (!root) return;
      var bc = null;
      try {{ if (typeof BroadcastChannel !== 'undefined') bc = new BroadcastChannel(CH_ID); }} catch (e) {{}}
      var rows = root.querySelectorAll('tr.scm-t2-click-row');
      var curRow = root.querySelector('tr.scm-t2-click-row.is-selected');
      function syncHeight() {{
        var h = Math.ceil(root.scrollHeight + 2);
        try {{ if (window.frameElement && window.frameElement.style) window.frameElement.style.height = h + 'px'; }} catch (e) {{}}
      }}
      for (var i = 0; i < rows.length; i++) {{
        rows[i].addEventListener('click', function() {{
          var idx = Number(this.getAttribute('data-idx'));
          if (curRow && curRow !== this) curRow.classList.remove('is-selected');
          this.classList.add('is-selected');
          curRow = this;
          try {{ if (bc) bc.postMessage({{ idx: idx }}); }} catch (e) {{}}
          try {{ localStorage.setItem(CH_ID, String(idx)); }} catch (e) {{}}
        }});
      }}
      syncHeight();
      if (typeof ResizeObserver !== 'undefined') {{
        var ro = new ResizeObserver(function() {{ syncHeight(); }});
        ro.observe(root);
      }}
      window.addEventListener('load', syncHeight);
    }})();
    """

    doc = (
        "<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>"
        f"<style>{css}</style></head><body>"
        '<div id="scm-t2-tbl-root">'
        '<div class="scm-table-wrap">'
        f'<table class="scm-t2-table">{_T2_COLGROUP_HTML}{_T2_THEAD_HTML}<tbody>{tbody_html}</tbody></table>'
        "</div></div>"
        f"<script>{js}</script></body></html>"
    )
    return doc, initial_height


def build_fast10_detail_iframe_doc(
    rows: Sequence[dict[str, Any]],
    details_by_code: dict[str, dict[str, Any]],
    active_code: str,
    channel_id: str,
) -> tuple[str, int]:
    """Build v2.4.5 Iframe 2: standalone 10-card detail view synced in <1ms via BroadcastChannel."""
    import json as _json

    cards = []
    for idx, r in enumerate(rows):
        sc_code = str(r.get("schoolinfo_code") or "")
        detail = details_by_code.get(sc_code)
        if detail:
            card_html = build_school_detail_card_v2_html(
                detail,
                hidden=(sc_code != active_code),
                data_code=sc_code,
            )
            card_html = card_html.replace('<div class="scm-card scm-d2-card"', f'<div class="scm-card scm-d2-card" data-idx="{idx}"', 1)
            cards.append(card_html)
    cards_html = "".join(cards)
    safe_ch = _json.dumps(str(channel_id))
    initial_height = 250

    css = f"""
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');
    *, *::before, *::after {{ box-sizing: border-box; }}
    html, body {{
      margin: 0; padding: 0; background: #F7F3EC;
      font-family: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: {SLATE_TEXT}; overflow: hidden; -webkit-font-smoothing: antialiased;
    }}
    #scm-t2-dtl-root {{ width: 100%; margin: 0; padding: 0 0 2px 0; }}
    .scm-d2-card {{
      margin: 0; background: #FFFFFF; border: 1px solid #E5E0D5; border-radius: 14px;
      padding: 1.05rem 1.35rem 1.2rem 1.35rem; box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04);
    }}
    .scm-d2-head {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-bottom: 0.85rem; border-bottom: 1px solid #EFECE5; margin-bottom: 0.95rem; }}
    .scm-d2-head-l {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
    .scm-d2-title {{ font-size: 20px; font-weight: 700; color: {SLATE_TEXT}; letter-spacing: -0.02em; }}
    .scm-d2-soft-tag {{ display: inline-flex; align-items: center; padding: 0.2rem 0.62rem; border-radius: 999px; background: #F1EFEA; color: #6B665D; font-size: 13px; font-weight: 500; }}
    .scm-pill {{ display: inline-flex; align-items: center; justify-content: center; border-radius: 999px; border: 1px solid transparent; font-size: 13px; font-weight: 600; padding: 0.22rem 0.68rem; white-space: nowrap; line-height: 1.2; }}
    .scm-pill-green {{ background: {SOFT_GREEN_BG}; color: {FOREST_GREEN}; border-color: #C2DEC9; }}
    .scm-pill-amber {{ background: {SOFT_AMBER_BG}; color: #8A5B0A; border-color: #EED8AB; }}
    .scm-pill-coral {{ background: {SOFT_CORAL_BG}; color: #A63C1A; border-color: #ECC5B7; }}
    .scm-pill-gray  {{ background: {SOFT_GRAY_BG}; color: {MUTED_TEXT}; border-color: #DDD6CA; }}
    .scm-d2-grid {{ display: grid; grid-template-columns: 1.06fr 1.38fr 1.06fr; gap: 0; }}
    .scm-d2-col {{ padding: 0 1.1rem; min-width: 0; }}
    .scm-d2-col:first-child {{ padding-left: 0; }}
    .scm-d2-col:last-child {{ padding-right: 0; }}
    .scm-d2-col-mid {{ border-left: 1px solid #EFECE5; border-right: 1px solid #EFECE5; }}
    .scm-d2-col-title {{ font-size: 15px; font-weight: 700; color: {SLATE_TEXT}; margin-bottom: 0.68rem; letter-spacing: -0.015em; }}
    .scm-d2-chips {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 7px; row-gap: 8px; }}
    .scm-d2-chip {{ display: flex; align-items: center; justify-content: flex-start; gap: 5px; background: #F6F3EC; border-radius: 6px; padding: 8px 9px; min-width: 0; overflow: hidden; flex-wrap: nowrap; }}
    .scm-d2-ck {{ font-size: 13.5px; font-weight: 500; color: #6E695F; white-space: nowrap; flex-shrink: 0; }}
    .scm-d2-cv {{ font-size: 13.5px; font-weight: 600; color: {SLATE_TEXT}; white-space: nowrap; overflow: visible; text-overflow: clip; }}
    .scm-d2-mode-pill {{ display: inline-flex; align-items: center; padding: 2px 8px; border-radius: 999px; font-size: 13px; font-weight: 600; line-height: 1.2; }}
    .scm-d2-mode-green {{ background: #6E9476; color: #FFFFFF; }}
    .scm-d2-mode-amber {{ background: #A47B53; color: #FFFFFF; }}
    .scm-d2-mode-gray  {{ background: #EAE6DE; color: #5C5850; }}
    .scm-d2-mode-soft-gray {{ background: #E8E5DE; color: #5E5A52; padding: 2px 9px; }}
    .scm-d2-bar {{ display: flex; width: 100%; height: 48px; border-radius: 8px; overflow: hidden; background: #F1EDE5; margin-bottom: 0.78rem; }}
    .scm-d2-bar-empty {{ border: 1px dashed #D8D2C6; background: #FAF8F4; }}
    .scm-d2-seg {{ display: flex; flex-direction: column; align-items: center; justify-content: center; color: #FFFFFF; text-align: center; padding: 0 6px; line-height: 1.2; overflow: hidden; }}
    .scm-fund-edu {{ background: {FOREST_GREEN}; }} .scm-fund-loc {{ background: {SAGE_GREEN}; }} .scm-fund-par {{ background: {BRONZE}; }} .scm-fund-oth {{ background: #94A3B8; }}
    .scm-d2-seg-top {{ font-size: 12.5px; font-weight: 700; white-space: nowrap; }}
    .scm-d2-seg-sub {{ font-size: 11.5px; font-weight: 500; opacity: 0.94; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .scm-d2-legend-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 14px; row-gap: 8px; }}
    .scm-d2-leg {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 13px; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .scm-d2-leg-k {{ display: inline-flex; align-items: center; gap: 5px; color: #5F5B53; font-size: 13px; font-weight: 500; white-space: nowrap; }}
    .scm-d2-leg-v {{ color: {SLATE_TEXT}; font-size: 13px; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .scm-fund-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }}
    """

    js = f"""
    (function() {{
      var CH_ID = {safe_ch};
      var root = document.getElementById('scm-t2-dtl-root');
      if (!root) return;
      var cards = root.querySelectorAll('div.scm-d2-card');
      var curCard = null;
      for (var i = 0; i < cards.length; i++) {{
        if (cards[i].style.display !== 'none') {{ curCard = cards[i]; break; }}
      }}
      function syncHeight() {{
        var h = Math.ceil(root.scrollHeight + 4);
        try {{ if (window.frameElement && window.frameElement.style) window.frameElement.style.height = h + 'px'; }} catch (e) {{}}
      }}
      function showIdx(idx) {{
        var target = root.querySelector('div.scm-d2-card[data-idx="' + String(idx) + '"]');
        if (!target || target === curCard) return;
        if (curCard) curCard.style.display = 'none';
        target.style.display = 'block';
        curCard = target;
        syncHeight();
      }}
      try {{
        if (typeof BroadcastChannel !== 'undefined') {{
          var bc = new BroadcastChannel(CH_ID);
          bc.onmessage = function(ev) {{
            if (ev && ev.data && typeof ev.data.idx !== 'undefined') showIdx(ev.data.idx);
          }};
        }}
      }} catch (e) {{}}
      window.addEventListener('storage', function(ev) {{
        if (ev && ev.key === CH_ID && ev.newValue != null) showIdx(ev.newValue);
      }});
      syncHeight();
      if (typeof ResizeObserver !== 'undefined') {{
        var ro = new ResizeObserver(function() {{ syncHeight(); }});
        ro.observe(root);
      }}
      window.addEventListener('load', syncHeight);
    }})();
    """

    doc = (
        "<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>"
        f"<style>{css}</style></head><body>"
        f'<div id="scm-t2-dtl-root">{cards_html}</div>'
        f"<script>{js}</script></body></html>"
    )
    return doc, initial_height


def _fmt_ymd_dot(ymd: str | None) -> str:
    s = str(ymd or "").strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}.{s[4:6]}.{s[6:8]}"
    return s or "-"


def render_t3_overview_card(overview: dict[str, Any]) -> None:
    """v2.5.0 Tab 3 top white card: title + coverage pills + 4 real-DB mini KPIs."""
    total_sc = int(overview.get("total_schools") or 0)
    neis_sc = int(overview.get("neis_schools") or 0)
    meal_r = int(overview.get("meal_rows") or 0)
    sched_r = int(overview.get("sched_rows") or 0)
    latest_dt = _fmt_ymd_dot(overview.get("latest_meal_date"))

    render_html(
        f"""
        <div class="t3-card t3-overview-card">
          <div class="t3-head-row">
            <div>
              <div class="t3-title-row">
                <span class="t3-card-title">수요 캘린더</span>
                <span class="scm-pill scm-pill-green">NEIS 실수집 {neis_sc:,}교</span>
                <span class="t3-soft-pill">전국 {total_sc:,}교 기준</span>
              </div>
              <div class="t3-card-sub">시도·학교별 학사일정과 끼니별(조·중·석) 실제 식수·급식 유무 현황</div>
            </div>
          </div>
          <div class="t3-kpi-grid">
            <div class="t3-kpi-chip">
              <div class="t3-kpi-lbl">NEIS 수집 학교</div>
              <div class="t3-kpi-val">{neis_sc:,}<span class="t3-kpi-unit">교</span></div>
            </div>
            <div class="t3-kpi-chip">
              <div class="t3-kpi-lbl">집계 식단 행(끼니별)</div>
              <div class="t3-kpi-val">{meal_r:,}<span class="t3-kpi-unit">행</span></div>
            </div>
            <div class="t3-kpi-chip">
              <div class="t3-kpi-lbl">학사일정 행</div>
              <div class="t3-kpi-val">{sched_r:,}<span class="t3-kpi-unit">행</span></div>
            </div>
            <div class="t3-kpi-chip">
              <div class="t3-kpi-lbl">최신 급식일</div>
              <div class="t3-kpi-val t3-kpi-date">{html.escape(latest_dt)}</div>
            </div>
          </div>
        </div>
        """
    )


def render_t3_regional_coverage_card(
    office_coverage: Sequence[dict[str, Any]],
    max_rows: int = 12,
) -> None:
    """v2.5.0 Tab 3 left column: Warm Ivory stacked horizontal bars of regional school counts & mode share."""
    rows = list(office_coverage)[:max_rows]
    max_tot = max((int(r.get("total") or 0) for r in rows), default=1)
    bar_rows = []
    for r in rows:
        tot = max(0, int(r.get("total") or 0))
        d_cnt = max(0, int(r.get("direct") or 0))
        c_cnt = max(0, int(r.get("consign") or 0))
        o_cnt = max(0, int(r.get("other_mode") or 0))
        synced = int(r.get("neis_synced") or 0)

        w_tot = (tot * 100.0 / max_tot) if max_tot > 0 else 0.0
        w_d = (d_cnt * 100.0 / tot) if tot > 0 else 0.0
        w_c = (c_cnt * 100.0 / tot) if tot > 0 else 0.0
        w_o = max(0.0, 100.0 - w_d - w_c) if o_cnt > 0 else 0.0

        sync_badge = f'<span class="t3-sync-dot" title="NEIS 수집 {synced}교">{synced}</span>' if synced > 0 else ""
        bar_rows.append(
            f'<div class="t3-reg-row">'
            f'<div class="t3-reg-lbl">{html.escape(str(r.get("office_short") or "-"))}{sync_badge}</div>'
            f'<div class="t3-reg-track">'
            f'<div class="t3-reg-bar" style="width:{w_tot:.1f}%;">'
            f'<span class="t3-seg-d" style="width:{w_d:.1f}%;"></span>'
            f'<span class="t3-seg-c" style="width:{w_c:.1f}%;"></span>'
            f'<span class="t3-seg-o" style="width:{w_o:.1f}%;"></span>'
            f'</div>'
            f'</div>'
            f'<div class="t3-reg-cnt">{tot:,}교</div>'
            f'</div>'
        )
    empty_html = '<div class="t3-empty">권역 집계 데이터가 없습니다.</div>'
    render_html(
        f"""
        <div class="t3-card t3-panel">
          <div class="t3-panel-head">
            <span class="t3-panel-title">권역별 커버리지 · 운영 현황</span>
            <span class="t3-legend-inline">
              <span class="t3-dot" style="background:{FOREST_GREEN};"></span>직영
              <span class="t3-dot" style="background:{SAGE_GREEN};"></span>위탁
              <span class="t3-dot" style="background:{BRONZE};"></span>기타
            </span>
          </div>
          <div class="t3-reg-list">{"".join(bar_rows) if bar_rows else empty_html}</div>
          <div class="t3-panel-note">숫자 배지는 현재 NEIS 실수집 완료 학교 수를 의미합니다.</div>
        </div>
        """
    )


def _heat_cell_html(meal_info: dict[str, Any] | None, max_fgr: int) -> str:
    if not meal_info:
        return '<td class="t3-hc"><span class="t3-cell-miss">미수집</span></td>'
    fgr = meal_info.get("mlsv_fgr")
    if fgr is None:
        return '<td class="t3-hc"><span class="t3-cell-miss">미수집</span></td>'
    ratio = min(1.0, max(0.0, float(fgr) / max(1.0, float(max_fgr))))
    if fgr == 0:
        bg, fg = "#F6F3EC", "#777268"
    elif ratio < 0.35:
        bg, fg = "#E7F0E9", "#245439"
    elif ratio < 0.70:
        bg, fg = "#BFD8C6", "#1D442D"
    else:
        bg, fg = "#2C6E49", "#FFFFFF"
    kcal = meal_info.get("cal_kcal")
    tip = f"식수 {int(fgr):,}명" + (f" · {kcal:.0f}kcal" if kcal else "")
    return f'<td class="t3-hc"><span class="t3-heat-pill" style="background:{bg};color:{fg};" title="{html.escape(tip)}">{int(fgr):,}명</span></td>'


def render_t3_heatmap_card(
    heatmap_data: dict[str, Any],
    school_label: str,
    max_dates: int = 18,
) -> None:
    """v2.5.0 Tab 3 right column: meal-first heatmap (fact_meal_daily as Source of Truth)."""
    dates = list(heatmap_data.get("dates") or [])[:max_dates]
    days = heatmap_data.get("days") or {}
    max_fgr = int(heatmap_data.get("max_fgr") or 1)

    if not dates:
        body_html = '<div class="t3-empty">아직 수집된 일별 식단·학사일정 데이터가 없습니다.</div>'
    else:
        trs = []
        for dt in dates:
            entry = days.get(dt) or {}
            meals = entry.get("meals") or {}
            evs = entry.get("events") or []
            is_norm = entry.get("is_normal")
            if evs:
                ev_txt = ", ".join(evs[:2]) + (f" 외 {len(evs)-2}" if len(evs) > 2 else "")
                ev_cls = "t3-ev-amber" if is_norm == 0 else "t3-ev-gray"
                ev_html = f'<span class="t3-ev-badge {ev_cls}" title="{html.escape(", ".join(evs))}">{html.escape(ev_txt)}</span>'
            elif is_norm == 1:
                ev_html = '<span class="t3-ev-badge t3-ev-norm">정상수업</span>'
            else:
                ev_html = '<span class="t3-cell-miss">미수집</span>'

            tot_fgr = sum(int(m.get("mlsv_fgr") or 0) for m in meals.values() if m and m.get("mlsv_fgr") is not None)
            has_any_meal = bool(meals)
            tot_html = f"{tot_fgr:,}명" if has_any_meal else "-"

            trs.append(
                f"<tr>"
                f'<td class="t3-dt-cell">{html.escape(_fmt_ymd_dot(dt))}</td>'
                f'<td class="t3-ev-cell">{ev_html}</td>'
                f'{_heat_cell_html(meals.get("1"), max_fgr)}'
                f'{_heat_cell_html(meals.get("2"), max_fgr)}'
                f'{_heat_cell_html(meals.get("3"), max_fgr)}'
                f'<td class="t3-sum-cell">{tot_html}</td>'
                f"</tr>"
            )
        body_html = (
            '<div class="t3-hm-wrap"><table class="t3-hm-table">'
            '<thead><tr>'
            '<th>일자</th>'
            '<th>학사일정</th>'
            '<th class="c">조식</th>'
            '<th class="c">중식</th>'
            '<th class="c">석식</th>'
            '<th class="r">일 합계</th>'
            '</tr></thead>'
            f'<tbody>{"".join(trs)}</tbody>'
            '</table></div>'
        )

    render_html(
        f"""
        <div class="t3-card t3-panel">
          <div class="t3-panel-head">
            <div class="t3-title-row">
              <span class="t3-panel-title">주간·월간 수요 히트맵 캘린더</span>
              <span class="t3-soft-pill">{html.escape(school_label)}</span>
            </div>
            <span class="t3-legend-inline">
              <span class="t3-leg-box" style="background:#F1EFEA;border:1px solid #DDD6CA;"></span>미수집
              <span class="t3-leg-box" style="background:#E7F0E9;"></span>소규모
              <span class="t3-leg-box" style="background:#BFD8C6;"></span>중규모
              <span class="t3-leg-box" style="background:#2C6E49;"></span>대규모
            </span>
          </div>
          {body_html}
          <div class="t3-panel-note">급식 유무 기준: <code>fact_meal_daily</code> · 미수집 기간은 0식과 혼동하지 않도록 별도 표기합니다.</div>
        </div>
        """
    )


def render_t3_day_detail_card(
    date_key: str | None,
    day_entry: dict[str, Any] | None,
    school_label: str,
) -> None:
    """v2.5.0 Tab 3 bottom standalone white card: per-meal menu/kcal/fgr + DISTINCT schedule events."""
    if not date_key or not day_entry:
        render_html(
            """
            <div class="t3-card t3-detail-card">
              <div class="t3-card-title">선택일 끼니별 식단 · 학사일정 상세</div>
              <div class="t3-empty" style="padding:18px 0;">상단에서 NEIS 수집 학교와 날짜를 선택하면 끼니별 식단·식수·학사일정이 표시됩니다.</div>
              <div class="t3-scope-note">수집 범위 안내: 현재 NEIS 일별 데이터는 검증 학교(verified6) 중심 실수집 데이터이며, 추후 경기도(J10) 등 시도별 배치 확장이 가능합니다.</div>
            </div>
            """
        )
        return

    meals = day_entry.get("meals") or {}
    events = day_entry.get("events") or []
    is_norm = day_entry.get("is_normal")
    api_codes = day_entry.get("api_codes") or []

    if events:
        ev_badges = " ".join(
            f'<span class="t3-ev-badge {"t3-ev-amber" if is_norm == 0 else "t3-ev-gray"}">{html.escape(str(e))}</span>'
            for e in events
        )
    elif is_norm == 1:
        ev_badges = '<span class="t3-ev-badge t3-ev-norm">정상수업 (일정 없음)</span>'
    else:
        ev_badges = '<span class="t3-cell-miss">학사일정 미수집</span>'
    api_tag = f'<span class="t3-soft-pill">{html.escape(", ".join(api_codes))}</span>' if api_codes else ""

    meal_cols = []
    for mc, label, accent in [("1", "조식", "#86A789"), ("2", "중식", "#2C6E49"), ("3", "석식", "#A67C52")]:
        m = meals.get(mc)
        if not m:
            meal_cols.append(
                f'<div class="t3-meal-box t3-meal-empty">'
                f'<div class="t3-meal-head"><span class="t3-meal-dot" style="background:{accent};"></span>{label}</div>'
                f'<div class="t3-meal-miss">미수집 · 미제공</div>'
                f'</div>'
            )
            continue
        fgr = m.get("mlsv_fgr")
        kcal = m.get("cal_kcal")
        menu_txt = str(m.get("menu_clean") or "-").strip()
        orplc_txt = str(m.get("orplc_clean") or "").strip()
        fgr_txt = f"{int(fgr):,}명" if fgr is not None else "-"
        kcal_txt = f"{float(kcal):.0f} kcal" if kcal is not None else "-"
        orplc_html = (
            f'<div class="t3-meal-orplc"><span class="t3-orplc-lbl">원산지:</span> {html.escape(orplc_txt[:140])}{"…" if len(orplc_txt) > 140 else ""}</div>'
            if orplc_txt
            else ""
        )
        meal_cols.append(
            f'<div class="t3-meal-box">'
            f'<div class="t3-meal-head">'
            f'<span class="t3-meal-title"><span class="t3-meal-dot" style="background:{accent};"></span>{label}</span>'
            f'<span class="t3-meal-meta">{fgr_txt} · {kcal_txt}</span>'
            f'</div>'
            f'<div class="t3-meal-menu">{html.escape(menu_txt)}</div>'
            f'{orplc_html}'
            f'</div>'
        )

    render_html(
        f"""
        <div class="t3-card t3-detail-card">
          <div class="t3-detail-head">
            <div class="t3-title-row">
              <span class="t3-card-title">{html.escape(_fmt_ymd_dot(date_key))} 끼니별 식단 · 학사일정 상세</span>
              <span class="t3-soft-pill">{html.escape(school_label)}</span>
              {api_tag}
            </div>
            <div class="t3-ev-strip">{ev_badges}</div>
          </div>
          <div class="t3-meal-grid">{"".join(meal_cols)}</div>
          <div class="t3-scope-note">수집 범위 안내: 현재 NEIS 일별 데이터는 검증 학교(verified6) 중심 실수집 데이터이며, 추후 경기도(J10) 등 시도별 배치 확장이 가능합니다.</div>
        </div>
        """
    )


def build_t3_excel_bytes(
    regions: Sequence[dict[str, Any]],
    events: Sequence[dict[str, Any]],
    period_label: str,
    office_label: str,
) -> tuple[bytes, str, str]:
    """Generate on-demand Excel workbook for Tab 3 using openpyxl write_only=True."""
    import io
    try:
        from openpyxl import Workbook
        wb = Workbook(write_only=True)
        ws1 = wb.create_sheet(title="시군구_급식수집현황")
        ws1.append(["시도", "시·군·구", "학교수", "직영(교)", "직영(%)", "위탁(교)", "위탁(%)", "NEIS수집교", "수집률(%)", "정상일수", "휴업일수"])
        for r in regions:
            ws1.append([
                r.get("office_short", "-"),
                r.get("sigungu", "-"),
                int(r.get("total") or 0),
                int(r.get("direct") or 0),
                float(r.get("direct_pct") or 0.0),
                int(r.get("consign") or 0),
                float(r.get("consign_pct") or 0.0),
                int(r.get("neis_synced") or 0),
                float(r.get("collect_rate") or 0.0),
                int(r.get("normal_days") or 0),
                int(r.get("off_days") or 0),
            ])
        ws2 = wb.create_sheet(title="주요_학사일정")
        ws2.append(["기간", "시도필터", "일자", "시도", "학교명", "일정명", "정상수업여부"])
        for ev in events:
            ws2.append([
                period_label,
                office_label,
                _fmt_ymd_dot(ev.get("date")),
                ev.get("office_short", "-"),
                ev.get("school_name", "-"),
                ev.get("event_name", "-"),
                "정상" if int(ev.get("is_normal") or 0) == 1 else "휴업·준비",
            ])
        buf = io.BytesIO()
        wb.save(buf)
        safe_off = office_label.replace(" ", "_")
        return (
            buf.getvalue(),
            f"tab3_demand_calendar_{safe_off}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    except Exception:
        # CSV fallback
        lines = ["시도,시군구,학교수,직영교,직영%,위탁교,위탁%,NEIS수집교,수집률%,정상일수,휴업일수"]
        for r in regions:
            lines.append(
                f"{r.get('office_short','-')},{r.get('sigungu','-')},{int(r.get('total') or 0)},"
                f"{int(r.get('direct') or 0)},{float(r.get('direct_pct') or 0.0)},"
                f"{int(r.get('consign') or 0)},{float(r.get('consign_pct') or 0.0)},"
                f"{int(r.get('neis_synced') or 0)},{float(r.get('collect_rate') or 0.0)},"
                f"{int(r.get('normal_days') or 0)},{int(r.get('off_days') or 0)}"
            )
        return ("\ufeff" + "\n".join(lines)).encode("utf-8"), "tab3_demand_calendar.csv", "text/csv;charset=utf-8"


def render_t3_v251_kpi_row(bundle: dict[str, Any], office_label: str) -> None:
    """v2.5.1 Tab 3 Row 2: 3 equal Warm Ivory KPI cards matching mockup 3.webp."""
    k = bundle.get("kpis") or {}
    tot = int(k.get("total_schools") or 0)
    el_c = int(k.get("elem_count") or 0)
    mid_c = int(k.get("mid_count") or 0)
    hi_c = int(k.get("high_count") or 0)
    d_pct = float(k.get("direct_pct") or 0.0)
    c_pct = float(k.get("consign_pct") or 0.0)
    neis_cnt = int(k.get("neis_schools") or 0)
    pend_cnt = int(k.get("pending_schools") or 0)
    neis_pct = float(k.get("neis_pct") or 0.0)
    norm_d = int(k.get("normal_days") or 0)
    off_d = int(k.get("off_days") or 0)
    meal_r = int(k.get("meal_rows_total") or 0)

    svg_school = (
        '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#8C877E" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M3 21h18"/><path d="M5 21V9l7-4 7 4v12"/>'
        '<path d="M9 21v-5h6v5"/><path d="M9 11h.01"/><path d="M15 11h.01"/></svg>'
    )
    svg_db = (
        '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#8C877E" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<ellipse cx="12" cy="5" rx="8" ry="3"/>'
        '<path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/>'
        '<path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3"/></svg>'
    )
    svg_cal = (
        '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#8C877E" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="4" width="18" height="18" rx="2"/>'
        '<line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/>'
        '<line x1="3" y1="10" x2="21" y2="10"/>'
        '<path d="M9 15l2 2 4-4"/></svg>'
    )

    bar_w_d = min(100.0, max(0.0, d_pct))
    bar_w_c = min(max(0.0, 100.0 - bar_w_d), max(0.0, c_pct))
    neis_bar_w = min(100.0, max(0.0, neis_pct))
    if neis_cnt > 0 and neis_bar_w < 1.5:
        neis_bar_w = 1.5

    render_html(
        f"""
        <div class="t3m-kpi-row">
          <div class="t3m-kpi-card">
            <div class="t3m-kpi-head">{svg_school}<span>선택 시도 학교 수</span></div>
            <div class="t3m-kpi-num">{tot:,}<span class="t3m-kpi-unit">개교</span></div>
            <div class="t3m-kpi-sub">{html.escape(office_label)} 전체 {tot:,}교 · 초 {el_c:,} · 중 {mid_c:,} · 고 {hi_c:,}</div>
            <div class="t3m-kpi-bar"><span class="t3m-seg-d" style="width:{bar_w_d:.1f}%;"></span><span class="t3m-seg-c" style="width:{bar_w_c:.1f}%;"></span></div>
            <div class="t3m-kpi-foot">
              <span class="t3m-leg-item"><i class="t3m-dot" style="background:{FOREST_GREEN};"></i>직영 {d_pct:.1f}%</span>
              <span class="t3m-leg-item"><i class="t3m-dot" style="background:{SAGE_GREEN};"></i>위탁 {c_pct:.1f}%</span>
            </div>
          </div>

          <div class="t3m-kpi-card">
            <div class="t3m-kpi-head">{svg_db}<span>NEIS 연동 완료율</span></div>
            <div class="t3m-kpi-num t3m-kpi-green">{neis_pct:.2f}%</div>
            <div class="t3m-kpi-sub">{neis_cnt:,} / {tot:,}교 수집 완료 (식단 {meal_r:,}행 적재)</div>
            <div class="t3m-kpi-bar t3m-kpi-bar-mt"><span class="t3m-seg-d" style="width:{neis_bar_w:.1f}%;"></span></div>
            <div class="t3m-kpi-foot"><span class="t3m-muted-txt">실시간 NEIS 수집 완료 기준</span></div>
          </div>

          <div class="t3m-kpi-card">
            <div class="t3m-kpi-head">{svg_cal}<span>정상·휴업 일정 요약</span></div>
            <div class="t3m-kpi-num t3m-kpi-num-sm">정상 {norm_d:,}일 · 휴업 {off_d:,}일</div>
            <div class="t3m-kpi-sub">fact_schedule_daily 누적 실집계 (INFO-200 포함)</div>
            <div class="t3m-kpi-foot" style="margin-top:10px;">
              <span class="t3m-amber-pill"><i class="t3m-dot" style="background:#D8A85A;"></i>수집 대기 {pend_cnt:,}교</span>
            </div>
          </div>
        </div>
        """
    )


def render_t3_v251_region_rows(
    regions: Sequence[dict[str, Any]],
    max_rows: int = 12,
) -> None:
    """v2.5.1 Tab 3 Left panel compact list rows matching mockup 3.webp."""
    shown = list(regions)[:max_rows]
    if not shown:
        render_html('<div class="t3m-empty">표시할 시·군·구 데이터가 없습니다.</div>')
        return

    row_htmls = []
    for r in shown:
        sg = str(r.get("sigungu") or "-")
        off_s = str(r.get("office_short") or "")
        tot = int(r.get("total") or 0)
        d_pct = float(r.get("direct_pct") or 0.0)
        c_pct = float(r.get("consign_pct") or 0.0)
        synced = int(r.get("neis_synced") or 0)
        nd = int(r.get("normal_days") or 0)
        od = int(r.get("off_days") or 0)

        w_d = min(100.0, max(0.0, d_pct))
        w_c = min(max(0.0, 100.0 - w_d), max(0.0, c_pct))

        if synced > 0:
            pill = '<span class="t3m-st-pill t3m-st-ok">● 수집 완료</span>'
            sched_txt = f"정상 {nd:,} / 휴업 {od:,}"
        else:
            pill = '<span class="t3m-st-pill t3m-st-wait">● 수집 대기</span>'
            sched_txt = "-"

        sg_title = f"{off_s} {sg}" if off_s and sg != off_s else sg
        row_htmls.append(
            f'<div class="t3m-reg-row">'
            f'<div class="t3m-reg-name" title="{html.escape(sg_title)}">{html.escape(sg)}</div>'
            f'<div class="t3m-reg-tot">{tot:,}개교</div>'
            f'<div class="t3m-reg-mix">'
            f'<span class="t3m-mix-txt">직영 {d_pct:.1f}%</span>'
            f'<span class="t3m-mix-bar"><i class="t3m-seg-d" style="width:{w_d:.1f}%;"></i><i class="t3m-seg-c" style="width:{w_c:.1f}%;"></i></span>'
            f'<span class="t3m-mix-txt t3m-mix-r">위탁 {c_pct:.1f}%</span>'
            f'</div>'
            f'<div class="t3m-reg-neis">NEIS {synced}/{tot}</div>'
            f'<div class="t3m-reg-pill">{pill}</div>'
            f'<div class="t3m-reg-sched">{sched_txt}</div>'
            f'</div>'
        )
    render_html(f'<div class="t3m-reg-list">{"".join(row_htmls)}</div>')


def _t3m_dots_html(b: bool, l: bool, d: bool) -> str:
    def _d(on: bool, title: str) -> str:
        cls = "t3m-mdot on" if on else "t3m-mdot"
        return f'<span class="{cls}" title="{title}"></span>'
    return f'<div class="t3m-mdots">{_d(b, "조식")}{_d(l, "중식")}{_d(d, "석식")}</div>'


def render_t3_v251_calendar_panel(bundle: dict[str, Any], period_mode: str = "week") -> None:
    """v2.5.1 Tab 3 Right panel: weekly 7-day x 3-level matrix OR monthly grid + DISTINCT events."""
    pmode = "month" if period_mode == "month" else "week"
    days = bundle.get("calendar_days") or []
    events = bundle.get("events") or []
    p_label = str(bundle.get("period_label") or "")
    title = "월간 학사·급식 교차 캘린더" if pmode == "month" else "주간 학사·급식 교차 캘린더"
    sub = f"{p_label} 운영 현황 (fact_meal_daily 기준 급식 유무 & 조·중·석식)"
    wk_names = ["월", "화", "수", "목", "금", "토", "일"]

    if pmode == "week":
        ths = ['<th class="t3m-lvl-col">구분 / 대상</th>']
        for d in days[:7]:
            wk_lbl = wk_names[int(d["weekday"])]
            cls = "t3m-th-wk" if d["is_weekend"] else ""
            ths.append(f'<th class="{cls}">{d["day"]} ({wk_lbl})</th>')

        k = bundle.get("kpis") or {}
        lv_defs = [
            ("02", "초등학교", int(k.get("elem_count") or 0)),
            ("03", "중학교", int(k.get("mid_count") or 0)),
            ("04", "고등학교", int(k.get("high_count") or 0)),
        ]
        trs = []
        for lv_code, lv_name, lv_tot in lv_defs:
            tds = [
                f'<td class="t3m-lvl-cell"><div class="t3m-lvl-nm">{lv_name}</div>'
                f'<div class="t3m-lvl-sub">({lv_tot:,}교)</div></td>'
            ]
            for d in days[:7]:
                cell = (d.get("levels") or {}).get(lv_code) or {}
                st = cell.get("status", "missing")
                cnt = int(cell.get("school_cnt") or 0)
                if st == "normal":
                    tds.append(
                        f'<td class="t3m-cal-cell t3m-c-norm" title="{cnt:,}교 정상">'
                        f'<div class="t3m-c-txt">{cnt:,}교</div>'
                        f'<div class="t3m-c-sub">정상</div>'
                        f'{_t3m_dots_html(bool(cell.get("b")), bool(cell.get("l")), bool(cell.get("d")))}'
                        f'</td>'
                    )
                elif st == "off":
                    tds.append(
                        f'<td class="t3m-cal-cell t3m-c-off">'
                        f'<div class="t3m-c-txt">휴업·준비</div>'
                        f'{_t3m_dots_html(False, False, False)}'
                        f'</td>'
                    )
                elif st == "normal_no_meal":
                    tds.append(
                        f'<td class="t3m-cal-cell t3m-c-noml" title="일정만 {cnt:,}교">'
                        f'<div class="t3m-c-txt">{cnt:,}교</div>'
                        f'<div class="t3m-c-sub">일정만</div>'
                        f'{_t3m_dots_html(False, False, False)}'
                        f'</td>'
                    )
                elif st == "weekend":
                    tds.append(
                        '<td class="t3m-cal-cell t3m-c-wk">'
                        '<div class="t3m-c-txt t3m-c-muted">주말 휴무</div>'
                        '</td>'
                    )
                else:
                    tds.append(
                        '<td class="t3m-cal-cell t3m-c-miss">'
                        '<div class="t3m-c-txt t3m-c-muted">미수집</div>'
                        '</td>'
                    )
            trs.append(f"<tr>{''.join(tds)}</tr>")

        matrix_html = (
            '<div class="t3m-cal-wrap"><table class="t3m-cal-table">'
            f'<thead><tr>{"".join(ths)}</tr></thead>'
            f'<tbody>{"".join(trs)}</tbody>'
            '</table></div>'
        )
    else:
        # Monthly Mon-Sun grid
        head_cells = "".join(f'<span>{w}</span>' for w in wk_names)
        grid_cells = []
        if days:
            lead = int(days[0]["weekday"])
            for _ in range(lead):
                grid_cells.append('<div class="t3m-m-cell t3m-m-pad"></div>')
            for d in days:
                cell = (d.get("levels") or {}).get("ALL") or {}
                st = cell.get("status", "missing")
                cnt = int(cell.get("school_cnt") or 0)
                if st == "normal":
                    badge = f'<div class="t3m-m-badge norm" title="{cnt:,}교 정상">{cnt:,}교</div>{_t3m_dots_html(bool(cell.get("b")), bool(cell.get("l")), bool(cell.get("d")))}'
                    c_cls = "t3m-m-cell t3m-c-norm"
                elif st == "off":
                    badge = '<div class="t3m-m-badge off">휴업·준비</div>'
                    c_cls = "t3m-m-cell t3m-c-off"
                elif st == "normal_no_meal":
                    badge = f'<div class="t3m-m-badge miss" title="일정 {cnt:,}교">일정 {cnt:,}</div>'
                    c_cls = "t3m-m-cell t3m-c-noml"
                elif st == "weekend":
                    badge = '<div class="t3m-m-badge wk">주말</div>'
                    c_cls = "t3m-m-cell t3m-c-wk"
                else:
                    badge = '<div class="t3m-m-badge miss">미수집</div>'
                    c_cls = "t3m-m-cell t3m-c-miss"
                grid_cells.append(f'<div class="{c_cls}"><div class="t3m-m-day">{d["day"]}</div>{badge}</div>')
        matrix_html = (
            '<div class="t3m-m-grid-wrap">'
            f'<div class="t3m-m-head">{head_cells}</div>'
            f'<div class="t3m-m-grid">{"".join(grid_cells)}</div>'
            '</div>'
        )

    if events:
        ev_rows = []
        for ev in events[:10]:
            dt_s = _fmt_ymd_dot(ev.get("date"))
            dt_short = dt_s[5:] if len(dt_s) >= 10 else dt_s
            ev_rows.append(
                f'<div class="t3m-ev-row">'
                f'<span class="t3m-ev-sc">{html.escape(str(ev.get("school_name") or "-"))}</span>'
                f'<span class="t3m-ev-desc">{html.escape(dt_short)} · {html.escape(str(ev.get("event_name") or "-"))}</span>'
                f'</div>'
            )
        ev_html = "".join(ev_rows)
    else:
        ev_html = '<div class="t3m-ev-empty">해당 기간에 등록된 NEIS 주요 학사 일정이 없습니다. (미수집 또는 정상수업)</div>'

    render_html(
        f"""
        <div class="t3m-card t3m-cal-card">
          <div class="t3m-panel-head">
            <div>
              <div class="t3m-panel-title">{title}</div>
              <div class="t3m-panel-sub">{html.escape(sub)}</div>
            </div>
            <div class="t3m-cal-legend">
              <span><i class="t3m-dot" style="background:{FOREST_GREEN};"></i>정상급식</span>
              <span><i class="t3m-dot" style="background:#D8A85A;"></i>휴업·준비</span>
              <span><i class="t3m-dot" style="background:#B8B3A9;"></i>미운영</span>
              <span class="t3m-leg-dots">조·중·석 ○ ○ ●</span>
            </div>
          </div>
          {matrix_html}
          <div class="t3m-ev-box">
            <div class="t3m-ev-title">주요 학사 일정 요약 <span class="t3m-ev-cnt">(DISTINCT {len(events):,}건)</span></div>
            {ev_html}
          </div>
        </div>
        """
    )


# ---------------------------------------------------------------------------
# v2.6.0 Tab 4 (식단·원가 분석) — Mockup 4.webp Components (100% Real DB)
# ---------------------------------------------------------------------------

def _fmt_krw_amount_compact(thousand_krw: int) -> str:
    """Format 천원 unit into 조 원 / 억 원 / 천원 cleanly."""
    val = int(thousand_krw or 0)
    if abs(val) >= 1_000_000_000:
        return f"{val / 1_000_000_000.0:.2f}조 원"
    if abs(val) >= 100_000:
        return f"{val / 100_000.0:,.1f}억 원"
    return f"{val:,}천원"


def _fmt_krw_per_student(krw: int) -> str:
    v = int(krw or 0)
    return f"{v:,}원" if v > 0 else "-"


def _build_layera_mini_boxes_html(bundle: dict[str, Any]) -> str:
    """v2.6.5 Layer A bottom 2-col mini boxes (100% live DB, zero hardcoded values)."""
    tot_th = int(bundle.get("total_thousand") or 0)
    tot_schools = int(bundle.get("total_schools") or 0)
    short_map = {"02": "초등", "03": "중등", "04": "고등"}
    color_map = {"02": "#2C6E49", "03": "#86A789", "04": "#A67C52"}

    lv_list = [
        lv for lv in (bundle.get("levels") or [])
        if str(lv.get("level_code") or "") in short_map
    ]
    if not lv_list:
        return ""

    # Left mini box: 학교급별 예산 비중
    share_rows: list[str] = []
    for lv in lv_list:
        lc = str(lv.get("level_code") or "")
        lbl = short_map[lc]
        col = color_map[lc]
        lv_th = int(lv.get("total_thousand") or 0)
        pct = (lv_th * 100.0 / tot_th) if tot_th > 0 else 0.0
        share_rows.append(
            f"""
            <div class="t4m-mini-row">
              <div class="t4m-mini-row-top">
                <span class="t4m-mini-row-lbl">{lbl}</span>
                <span class="t4m-mini-row-val">{pct:.1f}% · {_fmt_krw_amount_compact(lv_th)}</span>
              </div>
              <div class="t4m-mini-track"><span class="t4m-mini-fill" style="width:{min(max(pct, 0.0), 100.0):.1f}%;background:{col};"></span></div>
            </div>
            """
        )

    # Right mini box: 학교당 연평균 예산 (total_krw / school_count)
    avg_vals = []
    for lv in lv_list:
        sc = int(lv.get("school_count") or 0)
        lv_th = int(lv.get("total_thousand") or 0)
        eok = (lv_th / sc / 100_000.0) if sc > 0 else 0.0
        avg_vals.append(eok)
    max_eok = max(avg_vals + [0.001])
    overall_avg_eok = (tot_th / tot_schools / 100_000.0) if tot_schools > 0 else 0.0

    per_school_rows: list[str] = []
    for lv, eok in zip(lv_list, avg_vals):
        lc = str(lv.get("level_code") or "")
        lbl = short_map[lc]
        col = color_map[lc]
        w_pct = (eok * 100.0 / max_eok) if max_eok > 0 else 0.0
        per_school_rows.append(
            f"""
            <div class="t4m-mini-row">
              <div class="t4m-mini-row-top">
                <span class="t4m-mini-row-lbl">{lbl}</span>
                <span class="t4m-mini-row-val">{eok:,.2f}억 원</span>
              </div>
              <div class="t4m-mini-track"><span class="t4m-mini-fill" style="width:{min(max(w_pct, 0.0), 100.0):.1f}%;background:{col};"></span></div>
            </div>
            """
        )

    return f"""
          <div class="t4m-layera-mini-grid">
            <div class="t4m-layera-mini">
              <div class="t4m-layera-mini-head">
                <span class="t4m-layera-mini-title">학교급별 예산 비중</span>
                <span class="t4m-layera-mini-note">결산 합계 기준</span>
              </div>
              {"".join(share_rows)}
            </div>
            <div class="t4m-layera-mini">
              <div class="t4m-layera-mini-head">
                <span class="t4m-layera-mini-title">학교당 연평균 예산</span>
                <span class="t4m-layera-mini-note">전체 평균 {overall_avg_eok:,.2f}억 원</span>
              </div>
              {"".join(per_school_rows)}
            </div>
          </div>"""


def _build_t4_settlement_card_html(bundle: dict[str, Any]) -> str:
    """Build HTML for Tab 4 Top-Left card: Layer A · 학교급별 2025 정제 결산."""
    tot_schools = int(bundle.get("total_schools") or 0)
    tot_th = int(bundle.get("total_thousand") or 0)
    edu_th = int(bundle.get("edu_thousand") or 0)
    loc_th = int(bundle.get("local_thousand") or 0)
    par_th = int(bundle.get("parent_thousand") or 0)
    oth_th = int(bundle.get("other_thousand") or 0)
    edu_pct = float(bundle.get("edu_pct") or 0.0)
    loc_pct = float(bundle.get("local_pct") or 0.0)
    par_pct = float(bundle.get("parent_pct") or 0.0)
    oth_pct = float(bundle.get("other_pct") or 0.0)
    show_other = oth_th > 0

    def _bar_html(ep: float, lp: float, pp: float, op: float, small: bool = False) -> str:
        cls = "t4m-stack-bar sm" if small else "t4m-stack-bar"
        segs = [
            f'<span class="t4m-seg" style="width:{ep:.2f}%;background:{FOREST_GREEN};"></span>',
            f'<span class="t4m-seg" style="width:{lp:.2f}%;background:#86A789;"></span>',
            f'<span class="t4m-seg" style="width:{pp:.2f}%;background:#A67C52;"></span>',
        ]
        if show_other and op > 0:
            segs.append(f'<span class="t4m-seg" style="width:{op:.2f}%;background:#C8C2B6;"></span>')
        return f'<div class="{cls}">{"".join(segs)}</div>'

    legend_items = [
        f'<span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:{FOREST_GREEN};"></i>교육청 <strong>{edu_pct:.1f}%</strong> ({_fmt_krw_amount_compact(edu_th)})</span>',
        f'<span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:#86A789;"></i>지자체 <strong>{loc_pct:.1f}%</strong> ({_fmt_krw_amount_compact(loc_th)})</span>',
        f'<span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:#A67C52;"></i>보호자 <strong>{par_pct:.1f}%</strong> ({_fmt_krw_amount_compact(par_th)})</span>',
    ]
    if show_other:
        legend_items.append(
            f'<span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:#C8C2B6;"></i>기타 <strong>{oth_pct:.1f}%</strong> ({_fmt_krw_amount_compact(oth_th)})</span>'
        )

    rows_html_parts: list[str] = []
    for lv in bundle.get("levels") or []:
        rows_html_parts.append(
            f"""
            <tr>
              <td><strong>{html.escape(str(lv.get("level_label") or "-"))}</strong></td>
              <td class="r">{int(lv.get("school_count") or 0):,}</td>
              <td class="r">{_fmt_krw_amount_compact(int(lv.get("total_thousand") or 0))}</td>
              <td>{_bar_html(float(lv.get("edu_pct") or 0), float(lv.get("local_pct") or 0), float(lv.get("parent_pct") or 0), float(lv.get("other_pct") or 0), small=True)}</td>
              <td class="r">{_fmt_krw_per_student(int(lv.get("per_student_krw") or 0))}</td>
            </tr>
            """
        )

    totals = bundle.get("totals") or {}
    rows_html_parts.append(
        f"""
        <tr class="t4m-total-row">
          <td>{html.escape(str(totals.get("level_label") or "합계 / 평균"))}</td>
          <td class="r">{int(totals.get("school_count") or 0):,}</td>
          <td class="r">{_fmt_krw_amount_compact(int(totals.get("total_thousand") or 0))}</td>
          <td>{_bar_html(float(totals.get("edu_pct") or 0), float(totals.get("local_pct") or 0), float(totals.get("parent_pct") or 0), float(totals.get("other_pct") or 0), small=True)}</td>
          <td class="r">{_fmt_krw_per_student(int(totals.get("per_student_krw") or 0))}</td>
        </tr>
        """
    )

    return f"""
        <div class="t4m-card">
          <div class="t4m-card-head">
            <div>
              <div class="t4m-card-title">Layer A · 학교급별 2025 정제 결산</div>
              <div class="t4m-card-sub">100억 원 초과 단위 오기재(G1) 및 제외여부=Y(G5) 격리 후 집계</div>
            </div>
            <span class="t4m-scope-pill">단위: 원, % · {tot_schools:,}교</span>
          </div>
          <div class="t4m-big-kpi">총 급식 예산 <span class="t4m-kpi-num">{_fmt_krw_amount_compact(tot_th)}</span></div>
          {_bar_html(edu_pct, loc_pct, par_pct, oth_pct, small=False)}
          <div class="t4m-legend-row">{"".join(legend_items)}</div>
          <table class="t4m-tbl">
            <thead>
              <tr>
                <th>학교급</th>
                <th class="r">학교 수</th>
                <th class="r">총 급식 예산(결산)</th>
                <th>재원 구성</th>
                <th class="r">학생 1인당 연평균</th>
              </tr>
            </thead>
            <tbody>
              {"".join(rows_html_parts)}
            </tbody>
          </table>
          {_build_layera_mini_boxes_html(bundle)}
        </div>
        """


def render_t4_settlement_card(bundle: dict[str, Any]) -> None:
    """Tab 4 Top-Left card (backward-compatible standalone renderer)."""
    render_html(_build_t4_settlement_card_html(bundle))


def _build_t4_regional_budget_chart_html(
    reg_rows: list[dict[str, Any]],
    national_avg_krw: int,
) -> str:
    """Build HTML for Tab 4 Top-Right card: 17개 시도별 학생 1인당 연간 급식 예산."""
    rows = list(reg_rows or [])
    has_other = any(int(r.get("other_per_student_krw") or 0) > 0 for r in rows)

    legend_pills = [
        f'<span class="t4m-leg-pill"><i class="t4m-leg-dot" style="background:{FOREST_GREEN};"></i>교육청</span>',
        '<span class="t4m-leg-pill"><i class="t4m-leg-dot" style="background:#86A789;"></i>지자체</span>',
        '<span class="t4m-leg-pill"><i class="t4m-leg-dot" style="background:#A67C52;"></i>보호자</span>',
    ]
    if has_other:
        legend_pills.append('<span class="t4m-leg-pill"><i class="t4m-leg-dot" style="background:#C8C2B6;"></i>기타</span>')

    if not rows:
        return """
            <div class="t4m-card">
              <div class="t4m-card-head">
                <div>
                  <div class="t4m-card-title">17개 시도별 학생 1인당 연간 급식 예산 (결산 기준)</div>
                  <div class="t4m-card-sub">정제 결산 합산 ÷ 학생수 (원/명)</div>
                </div>
              </div>
              <div class="t3m-empty">시도별 예산 집계 데이터가 없습니다.</div>
            </div>
            """

    max_val = max(
        [int(r.get("total_per_student_krw") or 0) for r in rows] + [int(national_avg_krw or 0), 1]
    )
    axis_max = max_val * 1.06
    avg_left_pct = min(max((float(national_avg_krw or 0) / axis_max) * 100.0, 0.0), 100.0)

    bar_rows_html: list[str] = []
    for r in rows:
        sn = html.escape(str(r.get("short_name") or r.get("atpt_code") or "-"))
        tot = int(r.get("total_per_student_krw") or 0)
        edu = max(0, int(r.get("edu_per_student_krw") or 0))
        loc = max(0, int(r.get("local_per_student_krw") or 0))
        par = max(0, int(r.get("parent_per_student_krw") or 0))
        oth = max(0, int(r.get("other_per_student_krw") or 0))

        e_w = (edu / axis_max) * 100.0
        l_w = (loc / axis_max) * 100.0
        p_w = (par / axis_max) * 100.0
        o_w = (oth / axis_max) * 100.0
        segs = [
            f'<span class="t4m-seg" style="width:{e_w:.2f}%;background:{FOREST_GREEN};"></span>',
            f'<span class="t4m-seg" style="width:{l_w:.2f}%;background:#86A789;"></span>',
            f'<span class="t4m-seg" style="width:{p_w:.2f}%;background:#A67C52;"></span>',
        ]
        if has_other and o_w > 0:
            segs.append(f'<span class="t4m-seg" style="width:{o_w:.2f}%;background:#C8C2B6;"></span>')
        val_txt = f"{round(tot / 10000):,}만" if tot >= 10000 else f"{tot:,}원"
        title_attr = html.escape(
            f"{r.get('office_name', sn)} · 합계 {tot:,}원 (교육청 {edu:,} / 지자체 {loc:,} / 보호자 {par:,})"
        )
        bar_rows_html.append(
            f"""
            <div class="t4m-reg-row" title="{title_attr}">
              <div class="t4m-reg-name">{sn}</div>
              <div class="t4m-reg-track">{"".join(segs)}</div>
              <div class="t4m-reg-val">{val_txt}</div>
            </div>
            """
        )

    avg_line_html = ""
    if int(national_avg_krw or 0) > 0:
        avg_label = f"전국 평균 {round(national_avg_krw / 10000):,}만"
        avg_line_html = (
            f'<div class="t4m-reg-avg-wrap">'
            f'<div class="t4m-reg-avg-label" style="left:{avg_left_pct:.2f}%;">{avg_label}</div>'
            f'<div class="t4m-reg-avg-line" style="left:{avg_left_pct:.2f}%;"></div>'
            f'</div>'
        )

    return f"""
        <div class="t4m-card">
          <div class="t4m-card-head">
            <div>
              <div class="t4m-card-title">17개 시도별 학생 1인당 연간 급식 예산 (결산 기준)</div>
              <div class="t4m-card-sub">재원별 적층 · 정제 결산 총액 기준 내림차순</div>
            </div>
            <span class="t4m-scope-pill">{len(rows)}개 시도</span>
          </div>
          <div class="t4m-legend-row" style="margin-bottom:6px;">{"".join(legend_pills)}</div>
          <div class="t4m-reg-chart">
            {avg_line_html}
            {"".join(bar_rows_html)}
          </div>
        </div>
        """


def render_t4_regional_budget_chart(
    reg_rows: list[dict[str, Any]],
    national_avg_krw: int,
) -> None:
    """Tab 4 Top-Right card (backward-compatible standalone renderer)."""
    render_html(_build_t4_regional_budget_chart_html(reg_rows, national_avg_krw))


def render_t4_top_row_grid(
    bundle: dict[str, Any],
    reg_rows: list[dict[str, Any]],
    national_avg_krw: int,
) -> None:
    """v2.6.7 Tab 4 Top Row: single native CSS Grid guarantees 100% pixel-equal card heights."""
    left_html = _build_t4_settlement_card_html(bundle)
    right_html = _build_t4_regional_budget_chart_html(reg_rows, national_avg_krw)
    render_html(f'<div class="t4m-top-grid">{left_html}{right_html}</div>')


def render_t4_origin_kpis_and_bar(summary: dict[str, Any], selected_ym: str | None = None) -> None:
    """Tab 4 Bottom Row: Header badge + 3 equal KPI cards + full-width stacked summary bar."""
    total = int(summary.get("total_count") or 0)
    dom_c = int(summary.get("domestic_count") or 0)
    mix_c = int(summary.get("mixed_count") or 0)
    imp_c = int(summary.get("import_count") or 0)
    mis_c = int(summary.get("missing_count") or 0)
    tpl_c = int(summary.get("all_domestic_template_count") or 0)

    dom_p = float(summary.get("domestic_pct") or 0.0)
    mix_p = float(summary.get("mixed_pct") or 0.0)
    imp_p = float(summary.get("import_pct") or 0.0)
    mis_p = float(summary.get("missing_pct") or 0.0)
    mix_imp_p = round(mix_p + imp_p, 1)
    ym_chip_html = (
        f'<span class="ym-period-chip">{html.escape(str(selected_ym))} 기준</span>'
        if selected_ym
        else ""
    )

    render_html(
        f"""
        <div class="t4m-sec-head">
          <div>
            <div class="t4m-sec-title">식단 정규화 · 원산지(ORPLC_INFO) 품질 점검{ym_chip_html}</div>
            <div class="t4m-sec-sub">fact_meal_daily 원산지 신고내역 텍스트 파싱 기준 (일괄 국내산 템플릿 {tpl_c:,}건 포함)</div>
          </div>
          <span class="t4m-count-badge">전체 {total:,}건 분석</span>
        </div>
        <div class="t4m-kpi-grid">
          <div class="t4m-kpi-box">
            <div class="t4m-kpi-box-label">국내산 식재료 비중</div>
            <div class="t4m-kpi-box-val" style="color:{FOREST_GREEN};">{dom_p:.1f}%</div>
            <div class="t4m-kpi-box-sub">{dom_c:,}건 (국내산 단일)</div>
          </div>
          <div class="t4m-kpi-box">
            <div class="t4m-kpi-box-label">수입산·혼합 식재료</div>
            <div class="t4m-kpi-box-val" style="color:#8A5D19;">{mix_imp_p:.1f}%</div>
            <div class="t4m-kpi-box-sub">수입산 {imp_p:.1f}% ({imp_c:,}건) · 혼합 {mix_p:.1f}% ({mix_c:,}건)</div>
          </div>
          <div class="t4m-kpi-box">
            <div class="t4m-kpi-box-label">원산지 미표기 / 오류</div>
            <div class="t4m-kpi-box-val" style="color:#635E54;">{mis_c:,}건</div>
            <div class="t4m-kpi-box-sub">전체 대비 {mis_p:.1f}%</div>
          </div>
        </div>
        <div class="t4m-stack-bar lg">
          <span class="t4m-seg lg" style="width:{dom_p:.2f}%;background:#2C6E49;">{f"국내산 {dom_p:.1f}%" if dom_p >= 6.0 else ""}</span>
          <span class="t4m-seg lg" style="width:{mix_p:.2f}%;background:#C7933E;">{f"혼합 {mix_p:.1f}%" if mix_p >= 6.0 else ""}</span>
          <span class="t4m-seg lg" style="width:{imp_p:.2f}%;background:#C2594B;">{f"수입산 {imp_p:.1f}%" if imp_p >= 6.0 else ""}</span>
          <span class="t4m-seg lg" style="width:{mis_p:.2f}%;background:#8C857B;">{f"미표기 {mis_p:.1f}%" if mis_p >= 6.0 else ""}</span>
        </div>
        <div class="t4m-legend-row" style="margin-bottom:10px;">
          <span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:#2C6E49;"></i>국내산 {dom_p:.1f}%</span>
          <span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:#C7933E;"></i>혼합 {mix_p:.1f}%</span>
          <span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:#C2594B;"></i>수입산 {imp_p:.1f}%</span>
          <span class="t4m-leg-item"><i class="t4m-leg-dot" style="background:#8C857B;"></i>미표기 {mis_p:.1f}%</span>
        </div>
        """
    )


def render_t4_origin_table(page_data: dict[str, Any]) -> None:
    """Tab 4 Bottom paginated ORPLC_INFO audit table."""
    rows = page_data.get("rows") or []
    if not rows:
        render_html('<div class="t3m-empty">조건에 맞는 식단 데이터가 없습니다.</div>')
        return

    meal_code_label = {"1": "조식", "2": "중식", "3": "석식"}
    comp_cls = {
        "국내산": "t4m-solid-green",
        "혼합": "t4m-solid-amber",
        "수입산": "t4m-solid-terracotta",
        "미표기": "t4m-solid-gray",
    }

    trs: list[str] = []
    for r in rows:
        s_name = html.escape(str(r.get("school_name") or r.get("neis_code") or "-"))
        m_date = str(r.get("meal_date") or "")
        if len(m_date) == 8 and m_date.isdigit():
            m_date = f"{m_date[:4]}.{m_date[4:6]}.{m_date[6:8]}"
        m_label = meal_code_label.get(str(r.get("meal_code") or ""), "-")
        menu_full = html.escape(str(r.get("menu_clean") or "-"))
        orplc_full = html.escape(str(r.get("orplc_text") or "-"))
        menu_txt = menu_full
        orplc_txt = orplc_full
        comp = str(r.get("origin_composition") or "미표기")
        pill_html = f'<span class="t4m-pill {comp_cls.get(comp, "t4m-pill-gray")}">{html.escape(comp)}</span>'

        kcal = r.get("cal_kcal")
        fgr = r.get("mlsv_fgr")
        kcal_txt = f"{float(kcal):,.0f} kcal" if kcal not in (None, "", 0) else "-"
        fgr_txt = f"{int(fgr):,}명" if fgr not in (None, "", 0) else "-"

        lv = html.escape(str(r.get("level_label") or "-"))
        flag = str(r.get("orplc_quality_flag") or "detailed")
        if flag == "all_domestic_template":
            st_html = '<span class="t4m-pill t4m-pill-amber">템플릿 주의</span>'
        elif comp == "미표기":
            st_html = '<span class="t4m-pill t4m-pill-gray">확인 필요</span>'
        else:
            st_html = '<span class="t4m-pill t4m-pill-green">정상 파싱</span>'

        trs.append(
            f"""
            <tr>
              <td>
                <div class="t4m-audit-school">{s_name}</div>
                <div class="t4m-audit-date">{html.escape(m_date)} · {m_label}</div>
              </td>
              <td class="t4m-audit-ellipsis" title="{menu_full}">{menu_txt}</td>
              <td class="t4m-audit-ellipsis t4m-audit-orplc" title="{orplc_full}">{orplc_txt}</td>
              <td class="c">{pill_html}</td>
              <td class="r" style="white-space:nowrap;">
                <div><strong>{kcal_txt}</strong></div>
                <div class="t4m-audit-date">{fgr_txt}</div>
              </td>
              <td class="c" style="white-space:nowrap;">{lv}</td>
              <td class="c">{st_html}</td>
            </tr>
            """
        )

    render_html(
        f"""
        <div class="t4m-audit-wrap">
          <table class="t4m-audit-tbl">
            <colgroup>
              <col style="width:15%;">
              <col style="width:24%;">
              <col style="width:27%;">
              <col style="width:8%;">
              <col style="width:11%;">
              <col style="width:6%;">
              <col style="width:9%;">
            </colgroup>
            <thead>
              <tr>
                <th>학교 / 일자</th>
                <th>식단명 (메뉴 구성)</th>
                <th>원산지 신고내역 (ORPLC_INFO)</th>
                <th class="c">검증 결과</th>
                <th class="r">칼로리 / 급식인원</th>
                <th class="c">학교급</th>
                <th class="c">점검 상태</th>
              </tr>
            </thead>
            <tbody>
              {"".join(trs)}
            </tbody>
          </table>
        </div>
        """
    )


# ---------------------------------------------------------------------------
# v2.7.0 Tab 5 (데이터 품질 점검) — Mockup 5.webp Components (100% Real DB)
# ---------------------------------------------------------------------------

def _svg_donut_ring(pct: float, color: str) -> str:
    """Crisp circular SVG donut ring (58x58) displaying exact percentage."""
    clamped = min(max(float(pct or 0.0), 0.0), 100.0)
    r = 23
    circ = 2.0 * 3.141592653589793 * r
    dash = circ * (clamped / 100.0)
    label_txt = f"{clamped:.2f}%" if (99.90 <= clamped < 100.0) else f"{clamped:.1f}%"
    f_size = "9.8" if len(label_txt) >= 6 else "11.2"
    return (
        f'<svg class="t5m-donut" viewBox="0 0 58 58" aria-label="{clamped:.2f}%">'
        f'<circle cx="29" cy="29" r="{r}" fill="none" stroke="#ECE7DE" stroke-width="5.2"/>'
        f'<circle cx="29" cy="29" r="{r}" fill="none" stroke="{color}" stroke-width="5.2" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.2f} {circ:.2f}" '
        f'transform="rotate(-90 29 29)"/>'
        f'<text x="29" y="32.5" text-anchor="middle" font-size="{f_size}" font-weight="700" '
        f'fill="#2D2A26">{label_txt}</text>'
        f'</svg>'
    )


def render_t5_kpi_row(bundle: dict[str, Any], selected_ym: str | None = None) -> None:
    """Tab 5 Top Row: 4 equal KPI cards (native CSS Grid)."""
    k = bundle.get("kpis") or {}
    tot_sc = int(k.get("total_schools") or 0)
    matched = int(k.get("matched_schools") or 0)
    unmatched = int(k.get("unmatched_schools") or 0)
    match_pct = float(k.get("neis_match_pct") or 0.0)

    clean_rows = int(k.get("clean_rows") or 0)
    clean_th = int(k.get("clean_sum_th") or 0)
    set_pct = float(k.get("settlement_pct") or 0.0)
    g1_c = int(k.get("g1_count") or 0)
    g5_c = int(k.get("g5_count") or 0)

    meal_tot = int(k.get("meal_total") or 0)
    meal_orplc = int(k.get("meal_with_orplc") or 0)
    orplc_pct = float(k.get("orplc_pct") or 0.0)
    tpl_c = int(k.get("all_domestic_template_count") or 0)

    cov_sc = int(k.get("collected_schools") or 0)
    cov_pend = int(k.get("pending_schools") or 0)
    cov_pct = float(k.get("coverage_pct") or 0.0)

    cards = [
        (
            "NEIS 정확 매칭률",
            f"{match_pct:.2f}%",
            match_pct,
            "#2C6E49",
            f"{matched:,} / {tot_sc:,}교 완료",
            f"매핑 예외 {unmatched:,}교 (폐교·구교명 등) 분리",
        ),
        (
            "결산 정제 완료율",
            f"{set_pct:.2f}%",
            set_pct,
            "#2C6E49",
            f"{_fmt_krw_amount_compact(clean_th)} 정제 ({clean_rows:,}건)",
            f"G1 단위 오류 {g1_c:,}교 · G5 제외 {g5_c:,}교 투명 반영",
        ),
        (
            "원산지 상세 표기율",
            f"{orplc_pct:.2f}%",
            orplc_pct,
            "#86A789",
            f"{meal_orplc:,} / {meal_tot:,}건 표기",
            (
                f"{selected_ym} 기준 · 일괄 국내산 템플릿 {tpl_c:,}건 포함"
                if selected_ym
                else f"일괄 국내산 템플릿 {tpl_c:,}건 포함 (실측)"
            ),
        ),
        (
            "NEIS 실수집 커버리지",
            f"{cov_pct:.2f}%",
            cov_pct,
            "#A67C52",
            f"{cov_sc:,} / {tot_sc:,}교 수집",
            (
                f"{selected_ym} 기준 · 미수집/대기 {cov_pend:,}교 모니터링"
                if selected_ym
                else f"미수집/대기 {cov_pend:,}교 모니터링"
            ),
        ),
    ]

    html_cards = []
    for idx_c, (title, val_str, pct, col, sub, foot) in enumerate(cards):
        check_html = '<span class="t5m-kpi-check" title="검증 완료">✓</span>' if idx_c == 0 else ""
        w_pct = min(max(pct, 0.0), 100.0)
        dot_html = (
            f'<span class="t5m-bar-dot" style="left:{w_pct:.2f}%;background:{col};"></span>'
            if idx_c == 3
            else ""
        )
        html_cards.append(
            f"""
            <div class="t5m-kpi-card">
              <div class="t5m-kpi-top">
                <div style="min-width:0;">
                  <div class="t5m-kpi-title">{html.escape(title)}</div>
                  <div class="t5m-kpi-val" style="color:{col};">{html.escape(val_str)}{check_html}</div>
                  <div class="t5m-kpi-sub">{html.escape(sub)}</div>
                </div>
                {_svg_donut_ring(pct, col)}
              </div>
              <div class="t5m-bar-track"><span class="t5m-bar-fill" style="width:{w_pct:.2f}%;background:{col};"></span>{dot_html}</div>
              <div class="t5m-kpi-foot">{html.escape(foot)}</div>
            </div>
            """
        )

    render_html(f'<div class="t5m-kpi-grid">{"".join(html_cards)}</div>')


def render_t5_guardrail_card_preview(item: dict[str, Any], is_active: bool = False) -> None:
    """Single Tab 5 guardrail card HTML (paired flush with clickable footer button)."""
    col = str(item.get("color") or "#2C6E49")
    tint = str(item.get("tint") or "")
    tint_cls = f" tint-{tint}" if tint else ""
    act_cls = " active" if is_active else ""
    render_html(
        f"""
        <div class="t5m-guard-card{tint_cls}{act_cls}">
          <div class="t5m-guard-head">
            <span class="t5m-guard-label" style="color:{col};">
              <i class="t5m-guard-dot" style="background:{col};"></i>
              {html.escape(str(item.get("title") or ""))}
            </span>
            <span class="t5m-guard-cnt" style="color:{col};">{int(item.get("count") or 0):,}교</span>
          </div>
          <div class="t5m-guard-impact">{html.escape(str(item.get("impact") or ""))}</div>
          <div class="t5m-guard-desc">{html.escape(str(item.get("desc") or ""))}</div>
        </div>
        """
    )


def render_t5_drilldown_table(
    page_data: dict[str, Any],
    title_label: str,
    audit_count: int | None = None,
) -> None:
    """Inline drilldown table below the 6 guardrail cards (real DB rows, paginated)."""
    rows = page_data.get("rows") or []
    total = int(page_data.get("total_rows") or 0)
    key = str(page_data.get("guardrail_key") or "")
    audit_n = int(audit_count or 0)
    is_audit_only = (key == "REGION_PATCHED" and total == 0 and audit_n > 0)

    badge_txt = f"ETL 집계 {audit_n:,}교" if is_audit_only else f"총 {total:,}교"
    header_html = (
        f'<div class="t5m-drill-head">'
        f'<div class="t5m-drill-title">{html.escape(title_label)} 상세 목록</div>'
        f'<span class="t5m-drill-badge">{badge_txt}</span>'
        f'</div>'
    )
    if not rows:
        if is_audit_only:
            msg = (
                f"ETL 감사 로그 기준 총 <strong>{audit_n:,}교</strong>의 지역명 결측이 적재 시점에 자동 보정되었습니다. "
                "현재 DB(dim_school_bridge)에는 개별 보정 플래그 컬럼이 없어 학교별 목록을 역추적할 수 없습니다."
            )
            render_html(f'<div class="t5m-drill-card">{header_html}<div class="t3m-empty">{msg}</div></div>')
        else:
            render_html(f'<div class="t5m-drill-card">{header_html}<div class="t3m-empty">해당 조건의 학교가 없습니다.</div></div>')
        return

    trs = []
    for r in rows:
        s_name = html.escape(str(r.get("school_name") or "-"))
        reg = html.escape(str(r.get("region_label") or "-"))
        lv = html.escape(str(r.get("level_label") or "-"))
        mm = html.escape(str(r.get("meal_mode") or "-"))
        if key == "G1":
            amt = r.get("total_amt")
            metric = f"{int(amt):,}천원" if amt not in (None, "") else "-"
            note = html.escape(str(r.get("unit_error_reason") or "100억 원 초과"))
        elif key == "G3":
            mr = r.get("meal_ratio_pct")
            metric = f"{float(mr):.1f}%" if mr not in (None, "") else "-"
            note = f"학생 {r.get('student_count') or 0:,}명"
        elif key == "G4":
            stf = r.get("staff_count")
            metric = f"인력 {int(stf or 0)}명"
            note = f"학생 {r.get('student_count') or 0:,}명 · {mm}"
        elif key == "UNMATCHED":
            metric = html.escape(str(r.get("match_status") or "UNMATCHED"))
            note = html.escape(str(r.get("source_note") or "폐교·구교명 확인"))
        elif key == "REGION_PATCHED":
            metric = "지역 보정"
            rp_r = str(r.get("region_patched_reason") or "").strip()
            rp_note = rp_r if rp_r else str(r.get("source_note") or "시도/도로명 교차 보정")
            note = html.escape(rp_note)
        else:
            metric = mm
            note = html.escape(str(r.get("source_note") or "비급식 대상 분리"))

        trs.append(
            f"""
            <tr>
              <td><strong>{s_name}</strong></td>
              <td>{reg}</td>
              <td class="c">{lv}</td>
              <td class="r">{metric}</td>
              <td class="t5m-ellipsis" title="{note}">{note}</td>
            </tr>
            """
        )

    render_html(
        f"""
        <div class="t5m-drill-card">
          {header_html}
          <div class="t5m-tbl-wrap">
            <table class="t5m-tbl">
              <thead>
                <tr>
                  <th>학교명</th>
                  <th>시도 · 시·군·구</th>
                  <th class="c">학교급</th>
                  <th class="r">점검 지표</th>
                  <th>사유 / 비고</th>
                </tr>
              </thead>
              <tbody>
                {"".join(trs)}
              </tbody>
            </table>
          </div>
        </div>
        """
    )


def _format_vendor_group_pill(raw_group: str | None) -> str:
    """Format vendor group pill cleanly without dangling '(' or mid-word truncation."""
    s = str(raw_group or "-").strip()
    if not s:
        return "-"
    # Strip trailing unclosed opening parenthesis and stray separators from upstream 6-char truncation
    while s.endswith("(") or s.endswith("/") or s.endswith("·") or s.endswith(","):
        s = s[:-1].strip()
    if len(s) > 10:
        cut = s[:9].rstrip(" (/·,-")
        s = f"{cut}…"
    return s or "-"


def render_t5_bottom_grid(bundle: dict[str, Any]) -> None:
    """Tab 5 Bottom Row: single native CSS Grid for pixel-equal bottom edges (real DB columns only)."""
    audits = bundle.get("audit_logs") or []
    vendors = bundle.get("vendors") or []
    last_run = str(audits[0]["run_at"]) if audits else "-"
    ok_cnt = sum(1 for a in audits if str(a.get("status") or "").upper() == "SUCCESS")

    audit_trs = []
    for a in audits:
        st_raw = str(a.get("status") or "UNKNOWN").upper()
        if st_raw == "SUCCESS":
            pill = '<span class="t5m-pill t5m-pill-ok">정상</span>'
        elif st_raw in {"WARNING", "RATE_LIMITED", "NO_TARGETS"}:
            pill = f'<span class="t5m-pill t5m-pill-warn">{html.escape(st_raw)}</span>'
        else:
            pill = f'<span class="t5m-pill t5m-pill-err">{html.escape(st_raw)}</span>'
        sum_txt = html.escape(str(a.get("summary") or "-"))
        sum_tip = html.escape(str(a.get("summary_full") or a.get("summary") or "-"))
        audit_trs.append(
            f"""
            <tr>
              <td style="white-space:nowrap;">{html.escape(str(a.get("run_at") or "-"))}</td>
              <td style="white-space:nowrap;"><strong>{html.escape(str(a.get("pipeline_name") or "-"))}</strong></td>
              <td class="t5m-ellipsis" title="{sum_tip}">{sum_txt}</td>
              <td class="r" style="white-space:nowrap;">{int(a.get("records_read") or 0):,} / {int(a.get("records_written") or 0):,}</td>
              <td class="r">{int(a.get("warnings_count") or 0):,}</td>
              <td class="c">{pill}</td>
            </tr>
            """
        )

    audit_body = (
        "".join(audit_trs)
        if audit_trs
        else '<tr><td colspan="6" style="text-align:center;color:#6B655B;padding:18px 0;">적재된 감사 로그가 없습니다.</td></tr>'
    )

    vendor_trs = []
    for v in vendors[:12]:
        raw_nm = html.escape(str(v.get("raw_name") or "-"))
        can_nm = html.escape(str(v.get("canonical_name") or "-"))
        grp_raw = str(v.get("business_group") or "-")
        grp_disp = html.escape(_format_vendor_group_pill(grp_raw))
        grp_tip = html.escape(grp_raw)
        note = html.escape(str(v.get("notes") or "-"))
        vendor_trs.append(
            f"""
            <tr>
              <td class="t5m-ellipsis" title="{raw_nm}">{raw_nm}</td>
              <td style="white-space:nowrap;">→ <strong>{can_nm}</strong></td>
              <td class="c"><span class="t5m-pill t5m-pill-grp" title="{grp_tip}">{grp_disp}</span></td>
              <td class="t5m-ellipsis" title="{note}">{note}</td>
            </tr>
            """
        )

    vendor_body = (
        "".join(vendor_trs)
        if vendor_trs
        else '<tr><td colspan="4" style="text-align:center;color:#6B655B;padding:18px 0;">등록된 위탁업체 정규화 항목이 없습니다.</td></tr>'
    )
    v_total = int(bundle.get("vendor_count") or len(vendors))
    v_meta = f"총 {v_total:,}건 (상위 {min(len(vendors), 12)}건 표시)" if v_total > 12 else f"총 {v_total:,}건"

    left_html = f"""
      <div class="t5m-panel">
        <div class="t5m-panel-head">
          <div class="t5m-panel-title">ETL 감사 로그 (etl_audit_log · 최근 12건)</div>
          <div class="t5m-panel-meta">최종 실행: {html.escape(last_run)} · 정상 {ok_cnt}/{len(audits)}건</div>
        </div>
        <div class="t5m-tbl-wrap">
          <table class="t5m-tbl">
            <thead>
              <tr>
                <th>실행시각</th>
                <th>파이프라인</th>
                <th>대상 / 요약</th>
                <th class="r">읽기 / 적재</th>
                <th class="r">경고</th>
                <th class="c">상태</th>
              </tr>
            </thead>
            <tbody>{audit_body}</tbody>
          </table>
        </div>
      </div>
    """

    right_html = f"""
      <div class="t5m-panel">
        <div class="t5m-panel-head">
          <div class="t5m-panel-title">위탁업체 정규화 사전</div>
          <div class="t5m-panel-meta">{html.escape(v_meta)}</div>
        </div>
        <div class="t5m-tbl-wrap">
          <table class="t5m-tbl">
            <thead>
              <tr>
                <th>원본명</th>
                <th>정규화 표준명</th>
                <th class="c">그룹</th>
                <th>비고</th>
              </tr>
            </thead>
            <tbody>{vendor_body}</tbody>
          </table>
        </div>
      </div>
    """

    render_html(f'<div class="t5m-bottom-grid">{left_html}{right_html}</div>')
