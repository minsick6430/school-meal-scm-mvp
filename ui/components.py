"""Reusable inline SVG icons and UI components for school-meal-scm-mvp v2.1.4.

All HTML output routes strictly through ui.styles.render_html().
"""
from __future__ import annotations

import html
from typing import Any, Sequence

from ui.icons_b64 import icon_img
from ui.styles import (
    DOT_AMBER,
    DOT_CORAL,
    DOT_GREEN,
    FOREST_GREEN,
    MUTED_TEXT,
    SAGE_GREEN,
    SLATE_TEXT,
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
            <span class="scm-brand-icon">{icon_img("header_school_meal", 44, "학교급식")}</span>
            <span class="scm-brand-title">{html.escape(title)}</span>
            <span class="scm-version-pill">{html.escape(version_badge)}</span>
          </div>
          <div class="scm-top-right">
            <span class="scm-cream-badge">{icon_img("header_lock", 17, "읽기 전용")}{html.escape(status_badge)}</span>
            <span class="scm-top-sep"></span>
            <span class="scm-top-meta">{html.escape(date_text)}</span>
            <span class="scm-bell-wrap">
              {icon_img("header_bell", 26, "알림")}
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
    render_html(f'<div class="scm-footer"><div>{joined}</div><div><strong>v2.1.4</strong></div></div>')
