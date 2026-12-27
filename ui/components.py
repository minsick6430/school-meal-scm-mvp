"""Reusable inline SVG icons and UI components for school-meal-scm-mvp v2.1.0.

All HTML output routes strictly through ui.styles.render_html().
"""
from __future__ import annotations

import html
from typing import Any, Sequence

from ui.styles import (
    BRONZE,
    DOT_AMBER,
    DOT_CORAL,
    FOREST_GREEN,
    MUTED_TEXT,
    SLATE_TEXT,
    SOFT_AMBER_BG,
    SOFT_GREEN_BG,
    render_html,
)

# Inline SVG Icon Library (1.8px stroke line art)
_SVG_PATHS: dict[str, str] = {
    "school": '<path d="M12 3L3 8l9 5 9-5-9-5z"/><path d="M5 10.5V17l7 4 7-4v-6.5"/><path d="M12 13v8"/>',
    "won": '<circle cx="12" cy="12" r="9"/><path d="M8 8l2 8 2-6 2 6 2-8"/><path d="M7.5 11.5h9"/><path d="M7.5 14h9"/>',
    "bridge": '<path d="M4 16V10a8 8 0 0 1 16 0v6"/><path d="M2 16h20"/><path d="M8 16v-4"/><path d="M16 16v-4"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="3.5"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a3.5 3.5 0 0 1 0 6.75"/>',
    "alert": '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "percent": '<line x1="19" y1="5" x2="5" y2="19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "bell": '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    "info": '<circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
}


def svg_icon(name: str, color: str = FOREST_GREEN, size: int = 17) -> str:
    inner = _SVG_PATHS.get(name, _SVG_PATHS["info"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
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


def render_top_bar(title: str, subtitle: str, badges: Sequence[tuple[str, str, str]] = ()) -> None:
    badge_html = "".join(
        f'<span class="scm-badge {"scm-badge-green" if tone == "green" else ""}">'
        f"{svg_icon(icon, FOREST_GREEN if tone == 'green' else MUTED_TEXT, 12)}"
        f"{html.escape(label)}</span>"
        for label, icon, tone in badges
    )
    render_html(
        f"""
        <div class="scm-topbar">
          <div class="scm-brand">
            <div class="scm-brand-icon">{svg_icon("school", FOREST_GREEN, 20)}</div>
            <div>
              <div class="scm-brand-title">{html.escape(title)}</div>
              <div class="scm-brand-sub">{html.escape(subtitle)}</div>
            </div>
          </div>
          <div class="scm-top-badges">{badge_html}</div>
        </div>
        """
    )


def render_kpi_grid(cards: Sequence[dict[str, str]]) -> None:
    items_html = []
    for c in cards:
        icon_name = c.get("icon", "info")
        icon_color = c.get("icon_color", FOREST_GREEN)
        icon_bg = c.get("icon_bg", SOFT_AMBER_BG if icon_color == BRONZE else SOFT_GREEN_BG)
        value_color = c.get("value_color", SLATE_TEXT)
        items_html.append(
            f"""
            <div class="scm-kpi-card">
              <div class="scm-kpi-head">
                <div class="scm-kpi-label">{html.escape(c.get("label", ""))}</div>
                <div class="scm-kpi-icon" style="background:{icon_bg};">{svg_icon(icon_name, icon_color, 16)}</div>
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
          <div>{svg_icon(icon_name, icon_color, 16)}</div>
          <div>
            <div class="scm-callout-title">{html.escape(title)}</div>
            <div class="scm-callout-body">{body}</div>
          </div>
        </div>
        """
    )


def render_regional_bars(
    rows: Sequence[dict[str, Any]],
    title: str = "17개 시도교육청 학교 수 · 직영 비중",
    subtitle: str = "전체 학교 수 기준 정렬 (막대 내 직영 · 위탁 비율)",
    max_scale: int | None = None,
) -> None:
    if not rows:
        render_callout(title, "표시할 시도교육청 집계 데이터가 없습니다.", "warn")
        return

    max_cnt = max_scale if max_scale and max_scale > 0 else (max(int(r.get("school_count", 0)) for r in rows) or 1)
    bar_rows_html = []
    for r in rows:
        sc = int(r.get("school_count", 0))
        direct_pct = float(r.get("direct_pct", 0.0))
        track_pct = max(4.0, (sc / max_cnt) * 100.0)
        direct_w = round(track_pct * (direct_pct / 100.0), 2)
        consign_w = round(max(0.0, track_pct - direct_w), 2)
        consign_html = (
            f'<div class="scm-bar-fill-consign" style="width:{consign_w}%"></div>'
            if consign_w >= 0.4
            else ""
        )
        bar_rows_html.append(
            f"""
            <div class="scm-bar-row">
              <div class="scm-bar-label">{html.escape(str(r.get("short_name", "-")))}</div>
              <div class="scm-bar-track">
                <div class="scm-bar-fill-direct" style="width:{direct_w}%"></div>
                {consign_html}
              </div>
              <div class="scm-bar-metric">{sc:,}교 <span>· 직영 {direct_pct:.1f}%</span></div>
            </div>
            """
        )

    render_html(
        f"""
        <div class="scm-card">
          <div class="scm-card-head">
            <div>
              <div class="scm-card-title">{html.escape(title)}</div>
              <div class="scm-card-sub">{html.escape(subtitle)}</div>
            </div>
            <div class="scm-legend">
              <span><span class="scm-dot" style="background:{FOREST_GREEN}"></span>직영</span>
              <span><span class="scm-dot" style="background:{BRONZE}"></span>위탁·기타</span>
            </div>
          </div>
          <div class="scm-bar-list">{"".join(bar_rows_html)}</div>
        </div>
        """
    )


def render_guardrail_card(
    items: Sequence[dict[str, Any]],
    title: str = "데이터 품질 · 브리지 가드레일",
    subtitle: str = "G1–G6 자동 탐지 및 NEIS 매칭 감시",
    badge_text: str = "6항목 감시",
) -> None:
    rows_html = []
    for it in items:
        pill = status_pill(it.get("badge", "감시"), it.get("tone", "amber"))
        dot_color = DOT_CORAL if it.get("tone") == "coral" else (FOREST_GREEN if it.get("tone") == "green" else DOT_AMBER)
        rows_html.append(
            f"""
            <div class="scm-gr-row">
              <div class="scm-gr-left">
                {pill}
                <span class="scm-gr-text">{html.escape(str(it.get("label", "")))}</span>
              </div>
              <div class="scm-gr-count">
                {html.escape(str(it.get("count_text", "-")))}
                <span class="scm-dot" style="background:{dot_color}; margin-left:6px; margin-right:0;"></span>
              </div>
            </div>
            """
        )

    render_html(
        f"""
        <div class="scm-card">
          <div class="scm-card-head">
            <div>
              <div class="scm-card-title">{html.escape(title)}</div>
              <div class="scm-card-sub">{html.escape(subtitle)}</div>
            </div>
            {status_pill(badge_text, "coral" if any(i.get("tone") == "coral" and i.get("active", False) for i in items) else "green")}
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
    render_html(f'<div class="scm-footer"><div>{joined}</div><div><strong>v2.1.0</strong> · Read-Only Snapshot</div></div>')
