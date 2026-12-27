"""전국 학교급식 SCM 컨트롤타워 — Phase 1 MVP (v1.1.1 UI Polish).

Design Palette:
  - Warm Ivory background : #F7F3EC
  - Forest Green primary  : #2C6E49
  - Sage Green (중식)     : #86A789
  - Bronze accent (석식)  : #A67C52
  - Clean white cards     : #FFFFFF

Privacy & Scope Guardrails:
  - Never hardcode or display API keys.
  - Pure food cost (식품비) is strictly separated from total expenditure (결산 총액).
  - External wholesale price KPIs are excluded in Phase 1 MVP.
"""
from __future__ import annotations

import html
import json
import os
from pathlib import Path
import sys

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import DEFAULT_DB_PATH, get_connection
from etl.seed_baseline import seed_database

# Color tokens
BG_IVORY = "#F7F3EC"
FOREST_GREEN = "#2C6E49"
SAGE_GREEN = "#86A789"
BRONZE = "#A67C52"
SLATE_TEXT = "#222B25"
MUTED_TEXT = "#5C6860"
CARD_BORDER = "#E4DED3"
TAB_BORDER = "#E3DDD1"
DOT_CORAL = "#E06D44"
DOT_AMBER = "#E5A93B"

# Inline SVG Icons (clean 1.6px line art)
SVG_SCHOOL = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M12 3L3 8l9 5 9-5-9-5z"/><path d="M5 10.5V17l7 4 7-4v-6.5"/>'
    '<path d="M12 13v8"/></svg>'
)
SVG_LOCK = (
    '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>'
)
SVG_BELL = (
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/>'
    '<path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>'
)
SVG_WON = (
    '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="9"/><path d="M8 8l2 8 2-6 2 6 2-8"/>'
    '<path d="M7.5 11.5h9"/><path d="M7.5 14h9"/></svg>'
)
SVG_COINS = (
    '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<ellipse cx="10" cy="7" rx="6" ry="2.8"/><path d="M4 7v5c0 1.55 2.69 2.8 6 2.8s6-1.25 6-2.8V7"/>'
    '<path d="M4 12v5c0 1.55 2.69 2.8 6 2.8 1.5 0 2.9-.26 4-.7"/>'
    '<ellipse cx="16.5" cy="14.5" rx="4" ry="2"/><path d="M12.5 14.5v3.5c0 1.1 1.79 2 4 2s4-.9 4-2v-3.5"/></svg>'
)
SVG_USERS = (
    '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
    '<circle cx="9" cy="7" r="3.5"/>'
    '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a3.5 3.5 0 0 1 0 6.75"/></svg>'
)


def resolve_db_path() -> Path:
    env_path = os.getenv("SCM_DB_PATH", "").strip()
    if env_path:
        p = Path(env_path)
        return p if p.is_absolute() else PROJECT_ROOT / p
    return DEFAULT_DB_PATH


def ensure_db_ready(db_path: Path) -> None:
    if not db_path.exists():
        seed_database(db_path)


@st.cache_data(ttl=60, show_spinner=False)
def load_dashboard_tables(db_path_str: str) -> dict[str, pd.DataFrame]:
    conn = get_connection(db_path_str)
    try:
        return {
            "schools": pd.read_sql_query("SELECT * FROM dim_school_bridge", conn),
            "annual": pd.read_sql_query("SELECT * FROM fact_school_annual", conn),
            "unit_prices": pd.read_sql_query("SELECT * FROM fact_unit_price_sample ORDER BY total_unit_price_krw", conn),
            "schedules": pd.read_sql_query("SELECT * FROM fact_schedule_daily ORDER BY aa_ymd, neis_code", conn),
            "meals": pd.read_sql_query("SELECT * FROM fact_meal_daily ORDER BY meal_date, neis_code, meal_code", conn),
            "vendors": pd.read_sql_query("SELECT * FROM ref_vendor_norm ORDER BY canonical_name, raw_name", conn),
            "origins": pd.read_sql_query("SELECT * FROM ref_origin_norm", conn),
            "benchmarks": pd.read_sql_query("SELECT * FROM ref_benchmark_kpi", conn),
            "audit": pd.read_sql_query("SELECT * FROM etl_audit_log ORDER BY audit_id DESC", conn),
        }
    finally:
        conn.close()


SVG_ALERT = (
    '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>'
    '<line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>'
)
SVG_SHIELD = (
    '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>'
)
SVG_PERCENT = (
    '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<line x1="19" y1="5" x2="5" y2="19"/><circle cx="6.5" cy="6.5" r="2.5"/>'
    '<circle cx="17.5" cy="17.5" r="2.5"/></svg>'
)
SVG_INFO = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="{color}" '
    'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/>'
    '<line x1="12" y1="8" x2="12.01" y2="8"/></svg>'
)


VERIFIED_NEIS_NAMES: dict[str, str] = {
    "7530112": "이천고등학교",
    "7621034": "지도중학교",
    "7631209": "가내초등학교",
    "7530977": "고양국제고등학교",
    "7061086": "서울한남초등학교",
    "8321090": "상산고등학교",
}

VERIFIED6_BASELINE_MEALS: list[dict[str, object]] = [
    {"sd_schul_code": "8321090", "school_name": "상산고등학교", "daily_breakfast": 994, "daily_lunch": 1004, "daily_dinner": 1004, "meal_ratio_pct": 100.0, "high_meal_ratio_flag": 0},
    {"sd_schul_code": "7530977", "school_name": "고양국제고등학교", "daily_breakfast": 320, "daily_lunch": 680, "daily_dinner": 525, "meal_ratio_pct": 99.5, "high_meal_ratio_flag": 0},
    {"sd_schul_code": "7631209", "school_name": "가내초등학교", "daily_breakfast": 0, "daily_lunch": 1174, "daily_dinner": 0, "meal_ratio_pct": 99.1, "high_meal_ratio_flag": 0},
    {"sd_schul_code": "7530112", "school_name": "이천고등학교", "daily_breakfast": 0, "daily_lunch": 880, "daily_dinner": 0, "meal_ratio_pct": 97.2, "high_meal_ratio_flag": 0},
    {"sd_schul_code": "7621034", "school_name": "지도중학교", "daily_breakfast": 0, "daily_lunch": 510, "daily_dinner": 0, "meal_ratio_pct": 98.4, "high_meal_ratio_flag": 0},
    {"sd_schul_code": "7061086", "school_name": "서울한남초등학교", "daily_breakfast": 0, "daily_lunch": 237, "daily_dinner": 0, "meal_ratio_pct": 121.5, "high_meal_ratio_flag": 1},
]


def _resolve_school_name(db_name: object, neis_code: object) -> str:
    """Prefer dim_school_bridge school_name, falling back to VERIFIED_NEIS_NAMES for unlinked codes."""
    code = str(neis_code).strip() if neis_code is not None and not pd.isna(neis_code) else ""
    if db_name is not None and not pd.isna(db_name):
        name_str = str(db_name).strip()
        if name_str and name_str != code:
            return name_str
    return VERIFIED_NEIS_NAMES.get(code, code)


def _ensure_verified6_featured(featured_df: pd.DataFrame) -> pd.DataFrame:
    """Ensure all 6 empirically verified schools always render in Tab 1 even when unlinked in DB."""
    existing_codes: set[str] = set()
    existing_names: set[str] = set()
    rows: list[dict[str, object]] = []

    if not featured_df.empty:
        for _, r in featured_df.iterrows():
            code = str(r.get("sd_schul_code", "")).strip() if pd.notna(r.get("sd_schul_code")) else ""
            name = _resolve_school_name(r.get("school_name"), code)
            if code:
                existing_codes.add(code)
            existing_names.add(name)
            rows.append(
                {
                    "sd_schul_code": code,
                    "school_name": name,
                    "daily_breakfast": int(r.get("daily_breakfast", 0) or 0),
                    "daily_lunch": int(r.get("daily_lunch", 0) or 0),
                    "daily_dinner": int(r.get("daily_dinner", 0) or 0),
                    "meal_ratio_pct": r.get("meal_ratio_pct"),
                    "high_meal_ratio_flag": int(r.get("high_meal_ratio_flag", 0) or 0),
                }
            )

    for fallback in VERIFIED6_BASELINE_MEALS:
        f_code = str(fallback["sd_schul_code"])
        f_name = str(fallback["school_name"])
        if f_code not in existing_codes and f_name not in existing_names:
            rows.append(dict(fallback))

    return pd.DataFrame(rows)


def _short_school_name(full_name: str) -> str:
    return (
        str(full_name)
        .replace("초등학교", "초")
        .replace("중학교", "중")
        .replace("고등학교", "고")
        .strip()
    )


def _compact_html(raw_html: str) -> str:
    """Strip blank lines and leading whitespace so CommonMark never emits <pre><code> blocks."""
    return "".join(line.strip() for line in raw_html.splitlines() if line.strip())


def render_html(raw_html: str) -> None:
    """Safely render HTML in Streamlit without triggering Markdown indented code blocks."""
    st.markdown(_compact_html(raw_html), unsafe_allow_html=True)


def inject_custom_css() -> None:
    render_html(f"""
        <style>
            /* Hide default Streamlit chrome */
            #MainMenu, footer, header[data-testid="stHeader"] {{
                visibility: hidden;
                height: 0;
            }}
            [data-testid="stToolbar"], [data-testid="stDecoration"] {{
                display: none !important;
            }}

            .stApp {{
                background-color: {BG_IVORY};
                color: {SLATE_TEXT};
                font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", "Segoe UI", sans-serif;
            }}
            .block-container {{
                padding-top: 1.2rem !important;
                padding-bottom: 1.6rem !important;
                padding-left: 1.6rem !important;
                padding-right: 1.6rem !important;
                max-width: 1280px !important;
            }}

            /* Slim Top Navigation Header Bar */
            .scm-topbar {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                flex-wrap: wrap;
                gap: 0.75rem;
                background: #FFFFFF;
                border: 1px solid {CARD_BORDER};
                border-radius: 12px;
                padding: 0.72rem 1.15rem;
                margin-bottom: 0.7rem;
                box-shadow: 0 2px 10px rgba(34, 43, 37, 0.035);
            }}
            .scm-topbar-left {{
                display: flex;
                align-items: center;
                gap: 0.6rem;
            }}
            .scm-brand-icon {{
                display: inline-flex;
                align-items: center;
                justify-content: center;
                width: 30px;
                height: 30px;
                border-radius: 8px;
                background: #EEF4F0;
                border: 1px solid #D5E4DA;
            }}
            .scm-brand-title {{
                font-size: 1.15rem;
                font-weight: 700;
                color: {SLATE_TEXT};
                letter-spacing: -0.025em;
            }}
            .scm-mvp-badge {{
                font-size: 0.72rem;
                font-weight: 600;
                color: {MUTED_TEXT};
                background: #FAF8F4;
                border: 1px solid {CARD_BORDER};
                border-radius: 999px;
                padding: 0.16rem 0.56rem;
            }}
            .scm-topbar-right {{
                display: flex;
                align-items: center;
                gap: 0.65rem;
                font-size: 0.80rem;
                color: {MUTED_TEXT};
            }}
            .scm-lock-pill {{
                display: inline-flex;
                align-items: center;
                gap: 0.32rem;
                background: #EFF6F1;
                color: {FOREST_GREEN};
                border: 1px solid #CBE0D2;
                border-radius: 999px;
                padding: 0.2rem 0.65rem;
                font-size: 0.75rem;
                font-weight: 600;
            }}
            .scm-divider {{
                width: 1px;
                height: 14px;
                background: {CARD_BORDER};
                display: inline-block;
            }}
            .scm-online-wrap {{
                display: inline-flex;
                align-items: center;
                gap: 0.38rem;
                position: relative;
            }}
            .scm-online-dot {{
                width: 7px;
                height: 7px;
                border-radius: 50%;
                background: {FOREST_GREEN};
                box-shadow: 0 0 0 2px #DCEEE3;
                display: inline-block;
            }}

            /* Clean Underline Tab Bar */
            .stTabs [data-baseweb="tab-list"] {{
                gap: 1.4rem !important;
                background-color: transparent !important;
                border-bottom: 1px solid {TAB_BORDER} !important;
                padding-bottom: 0 !important;
                margin-bottom: 1.05rem !important;
            }}
            .stTabs [data-baseweb="tab"] {{
                background-color: transparent !important;
                border: none !important;
                border-bottom: 2px solid transparent !important;
                border-radius: 0 !important;
                padding: 0.55rem 0.2rem 0.62rem 0.2rem !important;
                font-size: 0.90rem !important;
                font-weight: 600 !important;
                color: {MUTED_TEXT} !important;
                transition: color 0.15s ease, border-color 0.15s ease;
                margin-bottom: -1px !important;
            }}
            .stTabs [data-baseweb="tab"]:hover {{
                color: {SLATE_TEXT} !important;
                background-color: transparent !important;
            }}
            .stTabs [aria-selected="true"] {{
                background-color: transparent !important;
                color: {FOREST_GREEN} !important;
                border-bottom: 2px solid {FOREST_GREEN} !important;
                font-weight: 700 !important;
            }}
            .stTabs [data-baseweb="tab-highlight"] {{
                display: none !important;
            }}
            .stTabs [data-baseweb="tab-border"] {{
                display: none !important;
            }}

            /* 4 KPI Grid */
            .kpi-grid {{
                display: grid;
                grid-template-columns: repeat(4, minmax(0, 1fr));
                gap: 14px;
                margin-bottom: 14px;
            }}
            .kpi-card {{
                background: #FFFFFF;
                border: 1px solid {CARD_BORDER};
                border-radius: 13px;
                padding: 0.92rem 1.05rem 0.9rem 1.05rem;
                box-shadow: 0 2px 8px rgba(34, 43, 37, 0.03);
                display: flex;
                flex-direction: column;
                justify-content: space-between;
            }}
            .kpi-head {{
                display: flex;
                align-items: center;
                gap: 0.48rem;
                margin-bottom: 0.48rem;
            }}
            .kpi-icon-chip {{
                width: 28px;
                height: 28px;
                border-radius: 8px;
                background: #F6F4EE;
                border: 1px solid #EAE4D8;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                flex-shrink: 0;
            }}
            .kpi-label {{
                font-size: 0.80rem;
                font-weight: 600;
                color: {MUTED_TEXT};
            }}
            .kpi-value {{
                font-size: 1.38rem;
                font-weight: 700;
                color: {SLATE_TEXT};
                letter-spacing: -0.025em;
                line-height: 1.25;
                margin-bottom: 0.25rem;
            }}
            .kpi-value-bronze {{
                color: {BRONZE};
                font-size: 1.22rem;
            }}
            .kpi-sub {{
                font-size: 0.76rem;
                color: #77827A;
                font-weight: 500;
            }}

            /* Unified Main Bento Row (65% : 35%, strict equal bottom height) */
            .bento-grid {{
                display: grid;
                grid-template-columns: minmax(0, 1.86fr) minmax(0, 1fr);
                gap: 16px;
                align-items: stretch;
                margin-bottom: 14px;
            }}
            .bento-card {{
                background: #FFFFFF;
                border: 1px solid {CARD_BORDER};
                border-radius: 14px;
                padding: 1.15rem 1.25rem;
                box-shadow: 0 2px 10px rgba(34, 43, 37, 0.032);
                height: 100%;
                display: flex;
                flex-direction: column;
                box-sizing: border-box;
            }}
            .bento-header {{
                display: flex;
                align-items: flex-start;
                justify-content: space-between;
                gap: 0.75rem;
                padding-bottom: 0.78rem;
                margin-bottom: 0.88rem;
                border-bottom: 1px solid #EFEAE0;
            }}
            .bento-title {{
                font-size: 0.99rem;
                font-weight: 700;
                color: {SLATE_TEXT};
                letter-spacing: -0.015em;
                margin: 0;
            }}
            .bento-subtitle {{
                font-size: 0.77rem;
                color: #77827A;
                margin-top: 0.18rem;
            }}
            .legend-inline {{
                display: inline-flex;
                align-items: center;
                gap: 0.78rem;
                font-size: 0.77rem;
                font-weight: 600;
                color: {MUTED_TEXT};
                white-space: nowrap;
                padding-top: 0.1rem;
            }}
            .legend-item {{
                display: inline-flex;
                align-items: center;
                gap: 0.3rem;
            }}
            .legend-swatch {{
                width: 9px;
                height: 9px;
                border-radius: 2px;
                display: inline-block;
            }}

            /* Custom HTML/CSS Stacked Horizontal Bars */
            .meal-bars-wrap {{
                display: flex;
                flex-direction: column;
                justify-content: space-between;
                gap: 0.82rem;
                flex: 1;
            }}
            .meal-bar-row {{
                display: grid;
                grid-template-columns: 112px minmax(0, 1fr);
                align-items: center;
                gap: 0.85rem;
            }}
            .meal-school-meta {{
                display: flex;
                align-items: baseline;
                justify-content: space-between;
                gap: 0.4rem;
            }}
            .meal-school-name {{
                font-size: 0.85rem;
                font-weight: 600;
                color: {SLATE_TEXT};
                white-space: nowrap;
            }}
            .meal-school-total {{
                font-size: 0.83rem;
                font-weight: 700;
                color: {FOREST_GREEN};
                font-variant-numeric: tabular-nums;
                white-space: nowrap;
            }}
            .bar-track {{
                width: 100%;
                height: 22px;
                background: #F6F3EC;
                border-radius: 6px;
                overflow: hidden;
                display: flex;
                align-items: center;
            }}
            .bar-fill {{
                height: 100%;
                display: flex;
                align-items: stretch;
                gap: 2px;
            }}
            .bar-seg {{
                height: 100%;
                display: block;
                transition: filter 0.15s ease;
                cursor: default;
            }}
            .bar-seg:hover {{
                filter: brightness(0.94);
            }}
            .bar-seg-first {{
                border-top-left-radius: 6px;
                border-bottom-left-radius: 6px;
            }}
            .bar-seg-last {{
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
            }}
            .bar-axis-row {{
                display: grid;
                grid-template-columns: 112px minmax(0, 1fr);
                gap: 0.85rem;
                margin-top: 0.45rem;
                padding-top: 0.4rem;
                border-top: 1px dashed #EAE4D8;
            }}
            .bar-axis-ticks {{
                display: flex;
                justify-content: space-between;
                font-size: 0.72rem;
                color: #88928B;
                font-variant-numeric: tabular-nums;
            }}

            /* Guardrail Right Card */
            .detect-pill {{
                background: #FCF0EA;
                color: #C4562E;
                border: 1px solid #F3D1C2;
                border-radius: 999px;
                padding: 0.16rem 0.6rem;
                font-size: 0.73rem;
                font-weight: 700;
                white-space: nowrap;
            }}
            .guardrail-list {{
                display: flex;
                flex-direction: column;
                justify-content: space-between;
                gap: 0.56rem;
                flex: 1;
            }}
            .guardrail-row {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 0.6rem;
                padding: 0.62rem 0.76rem;
                background: #FCFBF8;
                border: 1px solid #ECE6DA;
                border-radius: 10px;
            }}
            .guardrail-left {{
                display: flex;
                align-items: center;
                gap: 0.52rem;
                min-width: 0;
            }}
            .gr-pill {{
                font-size: 0.70rem;
                font-weight: 700;
                border-radius: 6px;
                padding: 0.16rem 0.44rem;
                white-space: nowrap;
                flex-shrink: 0;
            }}
            .gr-pill-coral {{
                background: #FDEFE9;
                color: #C4562E;
                border: 1px solid #F4D2C4;
            }}
            .gr-pill-amber {{
                background: #FEF6E4;
                color: #A16207;
                border: 1px solid #F1DFB5;
            }}
            .gr-text {{
                font-size: 0.80rem;
                font-weight: 500;
                color: {SLATE_TEXT};
                line-height: 1.3;
            }}
            .gr-dot {{
                width: 8px;
                height: 8px;
                border-radius: 50%;
                flex-shrink: 0;
            }}

            /* Full-Width Slim Footer Strip */
            .scm-footer-strip {{
                width: 100%;
                background: #FFFFFF;
                border: 1px solid {CARD_BORDER};
                border-radius: 10px;
                padding: 0.62rem 1.15rem;
                text-align: center;
                font-size: 0.80rem;
                font-weight: 500;
                color: {MUTED_TEXT};
                box-shadow: 0 1px 4px rgba(34, 43, 37, 0.025);
            }}

            /* Secondary tabs panel cards (inherits clean styling) */
            .panel-card {{
                background: #FFFFFF;
                border: 1px solid {CARD_BORDER};
                border-radius: 12px;
                padding: 1.0rem 1.15rem;
                box-shadow: 0 2px 6px rgba(34, 43, 37, 0.028);
                margin-bottom: 0.85rem;
            }}
            .panel-title {{
                font-size: 0.96rem;
                font-weight: 700;
                color: {SLATE_TEXT};
                margin-bottom: 0.5rem;
                border-bottom: 1px solid #EFEAE0;
                padding-bottom: 0.4rem;
            }}
            .alert-row {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                padding: 0.48rem 0.65rem;
                margin-bottom: 0.42rem;
                border-radius: 8px;
                background: #FCFBF8;
                border: 1px solid #ECE6DA;
                font-size: 0.84rem;
            }}
            .alert-badge-green {{
                background: {FOREST_GREEN};
                color: #FFFFFF;
                font-weight: 700;
                font-size: 0.76rem;
                padding: 0.16rem 0.55rem;
                border-radius: 999px;
            }}
            div[data-testid="stDataFrame"] {{
                background: #FFFFFF;
                border-radius: 10px;
                border: 1px solid {CARD_BORDER};
            }}

            /* Tabs 2-4 cohesive callouts, tables, and badges (v1.0.3) */
            .scm-callout {{
                display: flex;
                align-items: flex-start;
                gap: 0.62rem;
                background: #FFFFFF;
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {FOREST_GREEN};
                border-radius: 12px;
                padding: 0.82rem 1.05rem;
                margin-bottom: 0.9rem;
                font-size: 0.85rem;
                color: {SLATE_TEXT};
                line-height: 1.5;
                box-shadow: 0 2px 6px rgba(34, 43, 37, 0.025);
            }}
            .scm-callout-bronze {{
                background: #FCF9F4;
                border-color: #E8DEC9;
                border-left-color: {BRONZE};
            }}
            .scm-callout-green {{
                background: #F4F9F5;
                border-color: #CFE0D4;
                border-left-color: {FOREST_GREEN};
            }}
            .scm-callout-icon {{
                display: inline-flex;
                align-items: center;
                margin-top: 0.12rem;
                flex-shrink: 0;
            }}
            .scm-table-card {{
                background: #FFFFFF;
                border: 1px solid {CARD_BORDER};
                border-radius: 14px;
                padding: 1.05rem 1.2rem;
                box-shadow: 0 2px 10px rgba(34, 43, 37, 0.03);
                margin-bottom: 0.95rem;
                overflow-x: auto;
            }}
            .scm-table-title {{
                font-size: 0.96rem;
                font-weight: 700;
                color: {SLATE_TEXT};
                margin: 0 0 0.7rem 0;
                padding-bottom: 0.45rem;
                border-bottom: 1px solid #EFEAE0;
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 0.5rem;
            }}
            .scm-table-sub {{
                font-size: 0.75rem;
                font-weight: 500;
                color: #77827A;
            }}
            .scm-table {{
                width: 100%;
                border-collapse: collapse;
                font-size: 0.82rem;
                color: {SLATE_TEXT};
            }}
            .scm-table thead th {{
                text-align: left;
                padding: 0.54rem 0.65rem;
                background: #FAF8F4;
                color: {MUTED_TEXT};
                font-weight: 700;
                font-size: 0.76rem;
                border-bottom: 1px solid {CARD_BORDER};
                white-space: nowrap;
            }}
            .scm-table tbody td {{
                padding: 0.56rem 0.65rem;
                border-bottom: 1px solid #F0EBE1;
                vertical-align: middle;
                line-height: 1.38;
            }}
            .scm-table tbody tr:last-child td {{
                border-bottom: none;
            }}
            .scm-table tbody tr:hover td {{
                background: #FCFBF8;
            }}
            .num-cell {{
                text-align: right;
                font-variant-numeric: tabular-nums;
                white-space: nowrap;
            }}
            .center-cell {{
                text-align: center;
                white-space: nowrap;
            }}
            .pill-ok {{
                display: inline-block;
                background: #EAF4ED;
                color: {FOREST_GREEN};
                border: 1px solid #CBE0D2;
                border-radius: 999px;
                padding: 0.14rem 0.52rem;
                font-size: 0.73rem;
                font-weight: 700;
                white-space: nowrap;
            }}
            .pill-warn {{
                display: inline-block;
                background: #FBF1E3;
                color: #9A5B13;
                border: 1px solid #EBD3B0;
                border-radius: 999px;
                padding: 0.14rem 0.52rem;
                font-size: 0.73rem;
                font-weight: 700;
                white-space: nowrap;
            }}
            .pill-coral {{
                display: inline-block;
                background: #FDEFE9;
                color: #C4562E;
                border: 1px solid #F4D2C4;
                border-radius: 999px;
                padding: 0.14rem 0.52rem;
                font-size: 0.73rem;
                font-weight: 700;
                white-space: nowrap;
            }}
            .pill-muted {{
                display: inline-block;
                background: #F3F0EA;
                color: {MUTED_TEXT};
                border: 1px solid #E1DBD0;
                border-radius: 999px;
                padding: 0.14rem 0.52rem;
                font-size: 0.73rem;
                font-weight: 600;
                white-space: nowrap;
            }}
            .ox-o {{
                display: inline-flex;
                align-items: center;
                justify-content: center;
                width: 22px;
                height: 22px;
                border-radius: 6px;
                background: #EAF4ED;
                color: {FOREST_GREEN};
                font-weight: 700;
                font-size: 0.76rem;
                border: 1px solid #CBE0D2;
            }}
            .ox-x {{
                display: inline-flex;
                align-items: center;
                justify-content: center;
                width: 22px;
                height: 22px;
                border-radius: 6px;
                background: #F7F1E8;
                color: #8C6D46;
                font-weight: 700;
                font-size: 0.76rem;
                border: 1px solid #E7DBC8;
            }}
            .code-inline {{
                background: #F5F2EB;
                border: 1px solid #E5DED2;
                border-radius: 5px;
                padding: 0.08rem 0.36rem;
                font-size: 0.77rem;
                font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
                color: {SLATE_TEXT};
            }}

            @media (max-width: 960px) {{
                .kpi-grid {{
                    grid-template-columns: repeat(2, minmax(0, 1fr));
                }}
                .bento-grid {{
                    grid-template-columns: 1fr;
                }}
            }}
        </style>
        """)


def render_top_header() -> None:
    render_html(f"""
        <div class="scm-topbar">
            <div class="scm-topbar-left">
                <span class="scm-brand-icon">{SVG_SCHOOL.format(color=FOREST_GREEN)}</span>
                <span class="scm-brand-title">전국 학교급식 SCM 컨트롤타워</span>
                <span class="scm-mvp-badge">Phase 1 MVP</span>
            </div>
            <div class="scm-topbar-right">
                <span class="scm-lock-pill">{SVG_LOCK.format(color=FOREST_GREEN)}읽기 전용 연동 · 정확성 우선</span>
                <span class="scm-divider"></span>
                <span>2026.12.27 | 관리자</span>
                <span class="scm-online-wrap" title="기준선 스냅샷 정상 연결">
                    {SVG_BELL.format(color=MUTED_TEXT)}
                    <span class="scm-online-dot"></span>
                </span>
            </div>
        </div>
        """)


def build_unit_price_chart(unit_df: pd.DataFrame) -> go.Figure:
    """Stacked bar chart separating pure food cost, operating cost, and separate labor cost."""
    fig = go.Figure()
    schools = unit_df["school_name"].tolist()
    labor_vals = [int(v) if pd.notna(v) and int(v) > 0 else None for v in unit_df["labor_cost_krw"]]

    fig.add_trace(
        go.Bar(
            name="순수 식품비",
            x=schools,
            y=unit_df["pure_food_cost_krw"],
            marker=dict(color=FOREST_GREEN, line=dict(width=0)),
            hovertemplate="%{x} 순수 식품비: %{y:,}원/식<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="운영비",
            x=schools,
            y=unit_df["operating_cost_krw"],
            marker=dict(color=BRONZE, line=dict(width=0)),
            hovertemplate="%{x} 운영비: %{y:,}원/식<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="인건비(별도)",
            x=schools,
            y=labor_vals,
            marker=dict(color="#8A9A90", line=dict(width=0)),
            hovertemplate="%{x} 인건비(별도): %{y:,}원/식<extra></extra>",
        )
    )

    annotations = [
        dict(
            x=row["school_name"],
            y=int(row["total_unit_price_krw"]) + 280,
            text=f"<b>{int(row['total_unit_price_krw']):,}원</b>",
            showarrow=False,
            font=dict(size=12, color=SLATE_TEXT),
        )
        for _, row in unit_df.iterrows()
    ]

    fig.update_layout(
        barmode="stack",
        height=330,
        margin=dict(l=20, r=20, t=28, b=36),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        yaxis=dict(title="단가 (원/식)", gridcolor="#EFEAE0", range=[0, 8200]),
        annotations=annotations,
    )
    return fig


def _build_meal_bars_html(featured_df: pd.DataFrame) -> str:
    """Build crisp rounded stacked horizontal bars with ZERO sliver segments for lunch-only schools."""
    df = featured_df.copy()
    df["total_daily"] = df["daily_breakfast"] + df["daily_lunch"] + df["daily_dinner"]
    df = df.sort_values("total_daily", ascending=False)

    max_total = max(int(df["total_daily"].max()), 3000)
    axis_max = 3200 if max_total <= 3200 else ((max_total + 499) // 500) * 500

    rows_html: list[str] = []
    for _, row in df.iterrows():
        short_name = html.escape(_short_school_name(str(row["school_name"])))
        brk = int(row["daily_breakfast"])
        lun = int(row["daily_lunch"])
        din = int(row["daily_dinner"])
        total = brk + lun + din

        # Build ONLY strictly positive segments (no 0-width sliver divs ever)
        segments: list[tuple[str, int, str]] = []
        if brk > 0:
            segments.append(("조식", brk, FOREST_GREEN))
        if lun > 0:
            segments.append(("중식", lun, SAGE_GREEN))
        if din > 0:
            segments.append(("석식", din, BRONZE))

        fill_pct = min((total / axis_max) * 100.0, 100.0) if total > 0 else 0.0
        tooltip_parts = [f"{short_name} (합계 {total:,}식/일)"]
        for lbl, val, _ in segments:
            tooltip_parts.append(f"{lbl} {val:,}식")
        if int(row.get("high_meal_ratio_flag", 0)) == 1:
            tooltip_parts.append(f"급식비율 {row['meal_ratio_pct']}% 보존")
        tooltip = html.escape(" · ".join(tooltip_parts))

        seg_divs: list[str] = []
        for idx, (lbl, val, color) in enumerate(segments):
            share_pct = (val / total) * 100.0
            cls_parts = ["bar-seg"]
            if idx == 0:
                cls_parts.append("bar-seg-first")
            if idx == len(segments) - 1:
                cls_parts.append("bar-seg-last")
            seg_title = html.escape(f"{short_name} {lbl}: {val:,}식/일 ({share_pct:.1f}%)")
            seg_divs.append(
                f'<span class="{" ".join(cls_parts)}" '
                f'style="width:{share_pct:.4f}%;background:{color};" '
                f'title="{seg_title}"></span>'
            )

        rows_html.append(
            f"""
            <div class="meal-bar-row" title="{tooltip}">
                <div class="meal-school-meta">
                    <span class="meal-school-name">{short_name}</span>
                    <span class="meal-school-total">{total:,}식</span>
                </div>
                <div class="bar-track">
                    <div class="bar-fill" style="width:{fill_pct:.3f}%;">
                        {''.join(seg_divs)}
                    </div>
                </div>
            </div>
            """
        )

    axis_html = f"""
    <div class="bar-axis-row">
        <div></div>
        <div class="bar-axis-ticks">
            <span>0</span>
            <span>{axis_max // 4:,}</span>
            <span>{axis_max // 2:,}</span>
            <span>{(axis_max * 3) // 4:,}</span>
            <span>{axis_max:,}식/일</span>
        </div>
    </div>
    """
    return _compact_html(f'<div class="meal-bars-wrap">{"".join(rows_html)}</div>{axis_html}')


def _live_guardrail_counts(schools: pd.DataFrame, audit: pd.DataFrame) -> dict[str, int]:
    """Read live G1/G3/G4/region_patched counts when real 2026 CSVs are loaded; fallback to baseline."""
    has_real_csv = not schools.empty and (schools["data_source"] == "schoolinfo_csv_2026").any()
    if not has_real_csv:
        return {"g1": 2, "g3": 168, "g4": 763, "region_patched": 11}

    g1 = int(schools["unit_error_flag"].sum())
    g3 = int(schools["high_meal_ratio_flag"].sum())
    g4 = int(schools["has_zero_staff_direct_flag"].sum())
    region_patched = 11
    if not audit.empty:
        real_logs = audit[audit["pipeline_name"] == "load_schoolinfo"]
        for _, log_row in real_logs.iterrows():
            try:
                details = json.loads(str(log_row.get("details_json", "{}")))
                gr = details.get("guardrails", {})
                if "region_patched_count" in gr:
                    region_patched = int(gr["region_patched_count"])
                    break
            except (ValueError, TypeError):
                continue
    return {"g1": g1, "g3": g3, "g4": g4, "region_patched": region_patched}


def render_tab_overview(data: dict[str, pd.DataFrame]) -> None:
    schools = data["schools"]
    audit = data["audit"]
    featured = _ensure_verified6_featured(schools[schools["is_featured_sample"] == 1].copy())
    gr_counts = _live_guardrail_counts(schools, audit)

    # 4 KPI Cards with inline SVG line icons
    render_html(f"""
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_SCHOOL.format(color=FOREST_GREEN)}</span>
                    <span class="kpi-label">급식 대상 학교</span>
                </div>
                <div class="kpi-value">11,988개교</div>
                <div class="kpi-sub">방송통신중 24교 분리</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_WON.format(color=FOREST_GREEN)}</span>
                    <span class="kpi-label">2025 총 급식비(정제)</span>
                </div>
                <div class="kpi-value">7.89조 원</div>
                <div class="kpi-sub">단위 오류 2교 제외</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_COINS.format(color=BRONZE)}</span>
                    <span class="kpi-label">2026 경기 평균 식품비</span>
                </div>
                <div class="kpi-value kpi-value-bronze">중 5,047 / 고 5,417원</div>
                <div class="kpi-sub">인건비 분리 기준</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_USERS.format(color=FOREST_GREEN)}</span>
                    <span class="kpi-label">조리원 1인당 학생</span>
                </div>
                <div class="kpi-value">84.2명</div>
                <div class="kpi-sub">경기 vs 전국 67.7명</div>
            </div>
        </div>
        """)

    # Unified Main Bento Row (65% Left : 35% Right, equal height)
    bars_html = _build_meal_bars_html(featured) if not featured.empty else "<p>표시할 학교 데이터가 없습니다.</p>"

    render_html(f"""
        <div class="bento-grid">
            <div class="bento-card">
                <div class="bento-header">
                    <div>
                        <div class="bento-title">실증 6개교 1일 총 식수 구조 (조·중·석식)</div>
                        <div class="bento-subtitle">조식·중식·석식 비중 비교</div>
                    </div>
                    <div class="legend-inline">
                        <span class="legend-item"><span class="legend-swatch" style="background:{FOREST_GREEN};"></span>조식</span>
                        <span class="legend-item"><span class="legend-swatch" style="background:{SAGE_GREEN};"></span>중식</span>
                        <span class="legend-item"><span class="legend-swatch" style="background:{BRONZE};"></span>석식</span>
                    </div>
                </div>
                {bars_html}
            </div>
            <div class="bento-card">
                <div class="bento-header">
                    <div>
                        <div class="bento-title">데이터 품질 가드레일</div>
                        <div class="bento-subtitle">G1–G6 자동 탐지 · 보존 규칙</div>
                    </div>
                    <span class="detect-pill">5건 탐지</span>
                </div>
                <div class="guardrail-list">
                    <div class="guardrail-row">
                        <div class="guardrail-left">
                            <span class="gr-pill gr-pill-coral">단위 오류</span>
                            <span class="gr-text">단위 오기재 {gr_counts["g1"]:,}교 (대현초·대월중)</span>
                        </div>
                        <span class="gr-dot" style="background:{DOT_CORAL};"></span>
                    </div>
                    <div class="guardrail-row">
                        <div class="guardrail-left">
                            <span class="gr-pill gr-pill-amber">검증 유지</span>
                            <span class="gr-text">급식비율 &gt;100% {gr_counts["g3"]:,}교 (검증 유지)</span>
                        </div>
                        <span class="gr-dot" style="background:{DOT_AMBER};"></span>
                    </div>
                    <div class="guardrail-row">
                        <div class="guardrail-left">
                            <span class="gr-pill gr-pill-amber">공동조리</span>
                            <span class="gr-text">인력 0명 직영 {gr_counts["g4"]:,}교 (공동조리 추정)</span>
                        </div>
                        <span class="gr-dot" style="background:{DOT_AMBER};"></span>
                    </div>
                    <div class="guardrail-row">
                        <div class="guardrail-left">
                            <span class="gr-pill gr-pill-coral">보정 필요</span>
                            <span class="gr-text">지역 결측 {gr_counts["region_patched"]:,}교 (보정 필요)</span>
                        </div>
                        <span class="gr-dot" style="background:{DOT_CORAL};"></span>
                    </div>
                    <div class="guardrail-row">
                        <div class="guardrail-left">
                            <span class="gr-pill gr-pill-amber">일정 누락</span>
                            <span class="gr-text">학사일정 누락 감지 (수능 전날 등)</span>
                        </div>
                        <span class="gr-dot" style="background:{DOT_AMBER};"></span>
                    </div>
                </div>
            </div>
        </div>
        <div class="scm-footer-strip">
            전국 직영 비중 97.3% · 경기 교실배식 14.0% · 기준시점: 2025 결산 / 2026 공시
        </div>
        """)


def _fmt_int(val: object, suffix: str = "") -> str:
    if val is None or pd.isna(val):
        return "-"
    try:
        return f"{int(round(float(val))):,}{suffix}"
    except (ValueError, TypeError):
        return "-"


def _fmt_float(val: object, digits: int = 1, suffix: str = "") -> str:
    if val is None or pd.isna(val):
        return "-"
    try:
        return f"{float(val):,.{digits}f}{suffix}"
    except (ValueError, TypeError):
        return "-"


def _fmt_text(val: object) -> str:
    if val is None or pd.isna(val):
        return "-"
    text = str(val).strip()
    if text == "" or text.lower() in {"none", "nan", "null"}:
        return "-"
    return html.escape(text)


def _ox_badge(val: object) -> str:
    if val is None or pd.isna(val):
        return "-"
    if int(val) == 1:
        return '<span class="ox-o">O</span>'
    return '<span class="ox-x">X</span>'


def _signal_badge(signal: str) -> str:
    s = str(signal or "").strip()
    if s == "explicit":
        return '<span class="pill-ok">explicit</span>'
    if s == "hidden":
        return '<span class="pill-warn">hidden</span>'
    if s == "ambiguous":
        return '<span class="pill-muted">ambiguous</span>'
    return '<span class="pill-muted">none</span>'


def _orplc_badge(flag: str) -> str:
    f = str(flag or "").strip()
    if f == "all_domestic_template":
        return '<span class="pill-warn">all_domestic_template</span>'
    return '<span class="pill-ok">detailed</span>'


def render_tab_calendar(data: dict[str, pd.DataFrame]) -> None:
    sched = data["schedules"].copy()
    schools = data["schools"][["sd_schul_code", "school_name", "dorm_meal_type"]].dropna(subset=["sd_schul_code"])
    merged = sched.merge(schools, left_on="neis_code", right_on="sd_schul_code", how="left")
    merged["school_name"] = [_resolve_school_name(n, c) for n, c in zip(merged["school_name"], merged["neis_code"])]

    render_html(
        f"""
        <div class="scm-callout scm-callout-green">
            <span class="scm-callout-icon">{SVG_INFO.format(color=FOREST_GREEN)}</span>
            <div>
                <div style="font-weight:700;margin-bottom:0.2rem;color:{SLATE_TEXT};">
                    학사일정 기반 식수 변동 규칙 (수능 전날 · 수능일 중복행 · INFO-200)
                </div>
                <div>
                    NEIS <span class="code-inline">SchoolSchedule</span> 동일 날짜 중복행은
                    <span class="code-inline">neis_code × aa_ymd</span> 단위로 JSON 배열 집계하며,
                    <span class="code-inline">INFO-200</span>(데이터 없음)은 휴업이 아닌
                    <strong>정상 등교일</strong>로 처리합니다.
                </div>
            </div>
        </div>
        """
    )

    school_options = ["전체 검증교"] + sorted(merged["school_name"].unique().tolist())
    sel_col, _ = st.columns([1.2, 2.8])
    with sel_col:
        selected = st.selectbox("검증 학교 선택", school_options, index=0)

    view_df = merged if selected == "전체 검증교" else merged[merged["school_name"] == selected]

    rows_html: list[str] = []
    for _, row in view_df.iterrows():
        is_normal = int(row["is_normal_school_day"]) == 1
        status_pill = '<span class="pill-ok">정상</span>' if is_normal else '<span class="pill-warn">휴업/준비</span>'
        rows_html.append(
            f"<tr>"
            f'<td class="center-cell"><span class="code-inline">{html.escape(str(row["aa_ymd"]))}</span></td>'
            f'<td style="font-weight:600;white-space:nowrap;">{html.escape(str(row["school_name"]))}</td>'
            f'<td class="center-cell"><span class="pill-muted">{html.escape(str(row["api_result_code"]))}</span></td>'
            f'<td class="num-cell">{_fmt_int(row["raw_row_count"], "건")}</td>'
            f'<td class="center-cell">{status_pill}</td>'
            f'<td class="center-cell">{_ox_badge(row["breakfast_served"])}</td>'
            f'<td class="center-cell">{_ox_badge(row["lunch_served"])}</td>'
            f'<td class="center-cell">{_ox_badge(row["dinner_served"])}</td>'
            f'<td>{_fmt_text(row["meal_rule_summary"])}</td>'
            f"</tr>"
        )

    render_html(
        f"""
        <div class="scm-table-card">
            <div class="scm-table-title">
                <span>학사일정 ↔ 급식 운영 검증 테이블</span>
                <span class="scm-table-sub">표시 건수: {len(view_df)}건</span>
            </div>
            <table class="scm-table">
                <thead>
                    <tr>
                        <th class="center-cell">날짜</th>
                        <th>학교명</th>
                        <th class="center-cell">API 코드</th>
                        <th class="num-cell">원본 행수</th>
                        <th class="center-cell">정상 등교</th>
                        <th class="center-cell">조식</th>
                        <th class="center-cell">중식</th>
                        <th class="center-cell">석식</th>
                        <th>판정 및 집계 규칙</th>
                    </tr>
                </thead>
                <tbody>{"".join(rows_html)}</tbody>
            </table>
        </div>
        """
    )

    with st.expander("JSON 집계 원본 필드 확인 (event_names_json / sbtr_types_json / grade_flags_json)"):
        st.dataframe(
            view_df[["aa_ymd", "school_name", "event_names_json", "sbtr_types_json", "grade_flags_json"]],
            use_container_width=True,
            hide_index=True,
        )


def render_tab_menu_cost(data: dict[str, pd.DataFrame]) -> None:
    unit_df = data["unit_prices"].copy()
    annual_df = data["annual"].copy()
    schools_df = data["schools"][["schoolinfo_code", "school_name", "daily_lunch", "is_featured_sample", "unit_error_flag"]]
    meals_df = data["meals"].copy()

    render_html(
        f"""
        <div class="scm-callout scm-callout-green">
            <span class="scm-callout-icon">{SVG_INFO.format(color=FOREST_GREEN)}</span>
            <div>
                <strong>원가 분리 원칙:</strong> 순수 <strong>식품비 단가(원/식)</strong>와
                <strong>연간 결산 총액(천원)</strong>은 별도 레이어로 분리해 비교합니다.
                외부 도매 단가 KPI는 Phase 1 MVP 범위에서 제외되어 있습니다.
            </div>
        </div>
        """
    )

    c1, c2 = st.columns([1.28, 1.0])
    with c1:
        render_html(
            '<div class="scm-table-card" style="padding:0.85rem 1.05rem;margin-bottom:0.55rem;">'
            '<div class="scm-table-title" style="margin-bottom:0;border-bottom:none;padding-bottom:0;">'
            '<span>2026 경기도 실측 식품비 단가 (4개교)</span>'
            '<span class="scm-table-sub">단위: 원/식</span></div></div>'
        )
        st.plotly_chart(build_unit_price_chart(unit_df), use_container_width=True, config={"displayModeBar": False})

        unit_rows_html: list[str] = []
        for _, row in unit_df.iterrows():
            unit_rows_html.append(
                f"<tr>"
                f'<td style="font-weight:600;white-space:nowrap;">{html.escape(str(row["school_name"]))}</td>'
                f'<td class="num-cell">{_fmt_int(row["student_count"])}</td>'
                f'<td class="num-cell">{_fmt_int(row["pure_food_cost_krw"])}</td>'
                f'<td class="num-cell">{_fmt_int(row["operating_cost_krw"])}</td>'
                f'<td class="num-cell">{_fmt_int(row["labor_cost_krw"])}</td>'
                f'<td class="num-cell" style="font-weight:700;color:{FOREST_GREEN};">{_fmt_int(row["total_unit_price_krw"])}</td>'
                f'<td>{_fmt_text(row["cost_note"])}</td>'
                f"</tr>"
            )
        render_html(
            f"""
            <div class="scm-table-card">
                <table class="scm-table">
                    <thead>
                        <tr>
                            <th>학교명</th>
                            <th class="num-cell">학생수</th>
                            <th class="num-cell">순수 식품비(원)</th>
                            <th class="num-cell">운영비(원)</th>
                            <th class="num-cell">인건비 별도(원)</th>
                            <th class="num-cell">합계(원)</th>
                            <th>구성</th>
                        </tr>
                    </thead>
                    <tbody>{"".join(unit_rows_html)}</tbody>
                </table>
            </div>
            """
        )

    with c2:
        ann_merged = annual_df.merge(schools_df, on="schoolinfo_code", how="left")
        ann_clean = ann_merged[ann_merged["is_featured_sample"] == 1].copy()
        ann_rows_html: list[str] = []
        for _, row in ann_clean.iterrows():
            total_str = _fmt_int(row["total_amt_clean"]) if pd.notna(row["total_amt_clean"]) else '<span class="pill-muted">NULL</span>'
            ann_rows_html.append(
                f"<tr>"
                f'<td style="font-weight:600;white-space:nowrap;">{html.escape(str(row["school_name"]))}</td>'
                f'<td class="center-cell">{int(row["disclosure_year"])} / {int(row["metric_basis_year"])}</td>'
                f'<td class="num-cell" style="font-weight:700;">{total_str}</td>'
                f'<td class="num-cell">{_fmt_int(row["per_student_krw"])}</td>'
                f"</tr>"
            )
        render_html(
            f"""
            <div class="scm-table-card">
                <div class="scm-table-title">
                    <span>2025 결산 총액 (검증 3개교)</span>
                    <span class="scm-table-sub">2026 공시 기준</span>
                </div>
                <table class="scm-table">
                    <thead>
                        <tr>
                            <th>학교명</th>
                            <th class="center-cell">공시/기준연도</th>
                            <th class="num-cell">결산 총액(천원)</th>
                            <th class="num-cell">1인당 연간(원)</th>
                        </tr>
                    </thead>
                    <tbody>{"".join(ann_rows_html)}</tbody>
                </table>
            </div>
            <div class="scm-table-card">
                <div class="scm-table-title">
                    <span>MOE 2026.03 경기도 기준 단가</span>
                    <span class="scm-table-sub">순수 식품비</span>
                </div>
                <div class="alert-row"><span>중학교 기준</span><span class="alert-badge-green">5,047원 / 식</span></div>
                <div class="alert-row" style="margin-bottom:0;"><span>고등학교 기준</span><span class="alert-badge-green">5,417원 / 식</span></div>
            </div>
            """
        )

    if not meals_df.empty:
        meal_names = data["schools"][["sd_schul_code", "school_name"]].dropna(subset=["sd_schul_code"])
        m_view = meals_df.merge(meal_names, left_on="neis_code", right_on="sd_schul_code", how="left")
        m_view["school_name"] = [_resolve_school_name(n, c) for n, c in zip(m_view["school_name"], m_view["neis_code"])]
        template_cnt = int((m_view["orplc_quality_flag"] == "all_domestic_template").sum())

        if template_cnt > 0:
            render_html(
                f"""
                <div class="scm-callout scm-callout-bronze">
                    <span class="scm-callout-icon">{SVG_ALERT.format(color=BRONZE)}</span>
                    <div>
                        <strong>ORPLC_INFO 품질 경고:</strong> 샘플 {len(m_view)}건 중
                        <strong>{template_cnt}건</strong>이 일괄 국내산 템플릿(<span class="code-inline">all_domestic_template</span>)으로 탐지되었습니다.
                    </div>
                </div>
                """
            )

        meal_rows_html: list[str] = []
        for _, row in m_view.iterrows():
            meal_rows_html.append(
                f"<tr>"
                f'<td class="center-cell"><span class="code-inline">{html.escape(str(row["meal_date"]))}</span></td>'
                f'<td style="font-weight:600;white-space:nowrap;">{html.escape(str(row["school_name"]))}</td>'
                f'<td class="center-cell"><span class="pill-muted">{html.escape(str(row["meal_code"]))}</span></td>'
                f'<td>{_fmt_text(row["menu_clean"])}</td>'
                f'<td class="center-cell">{_signal_badge(row["potato_signal"])}</td>'
                f'<td>{_fmt_text(row["orplc_clean"])}</td>'
                f'<td class="center-cell">{_orplc_badge(row["orplc_quality_flag"])}</td>'
                f"</tr>"
            )
        render_html(
            f"""
            <div class="scm-table-card">
                <div class="scm-table-title">
                    <span>식단 정규화 · 감자 사용 시그널 · 원산지(ORPLC_INFO) 품질 점검</span>
                    <span class="scm-table-sub">G6 정제 결과 · {len(m_view)}건</span>
                </div>
                <table class="scm-table">
                    <thead>
                        <tr>
                            <th class="center-cell">일자</th>
                            <th>학교명</th>
                            <th class="center-cell">끼니</th>
                            <th>정제 식단(menu_clean)</th>
                            <th class="center-cell">감자 시그널</th>
                            <th>원산지 정제</th>
                            <th class="center-cell">원산지 품질</th>
                        </tr>
                    </thead>
                    <tbody>{"".join(meal_rows_html)}</tbody>
                </table>
            </div>
            """
        )


def render_tab_quality(data: dict[str, pd.DataFrame], db_path: Path) -> None:
    schools = data["schools"]
    annual = data["annual"]
    vendors = data["vendors"]
    audit = data["audit"]

    latest_source = "baseline_snapshot"
    if not schools.empty and (schools["data_source"] == "schoolinfo_csv_2026").any():
        latest_source = "schoolinfo_csv_2026"

    if latest_source == "baseline_snapshot":
        render_html(
            f"""
            <div class="scm-callout scm-callout-green">
                <span class="scm-callout-icon">{SVG_INFO.format(color=FOREST_GREEN)}</span>
                <div>
                    <strong>현재 DB 상태:</strong> 검증 기준선 스냅샷(<span class="code-inline">baseline snapshot</span>) 활성
                    (<span class="code-inline">{html.escape(db_path.name)}</span>).
                    실제 2026 학교알리미 CSV를 <span class="code-inline">data/raw/</span>에 배치한 뒤
                    <span class="code-inline">python3 etl/load_schoolinfo.py</span>를 실행하면 실데이터로 갱신됩니다.
                </div>
            </div>
            """
        )
    else:
        render_html(
            f"""
            <div class="scm-callout scm-callout-green">
                <span class="scm-callout-icon">{SVG_INFO.format(color=FOREST_GREEN)}</span>
                <div>
                    <strong>현재 DB 상태:</strong> 2026 학교알리미 실 CSV 로드 완료
                    (<span class="code-inline">{html.escape(db_path.name)}</span>).
                </div>
            </div>
            """
        )

    g1_cnt = int(schools["unit_error_flag"].sum())
    g2_cnt = int((schools["is_meal_target"] == 0).sum())
    g3_cnt = int(schools["high_meal_ratio_flag"].sum())
    g4_cnt = int(schools["has_zero_staff_direct_flag"].sum())

    render_html(
        f"""
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_ALERT.format(color=DOT_CORAL)}</span>
                    <span class="kpi-label">G1 단위 오기재 플래그</span>
                </div>
                <div class="kpi-value">{g1_cnt:,}교</div>
                <div class="kpi-sub">100억 원 초과 단위 오기재 격리</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_SHIELD.format(color=FOREST_GREEN)}</span>
                    <span class="kpi-label">G2 비급식(코드 25) 보존</span>
                </div>
                <div class="kpi-value">{g2_cnt:,}교</div>
                <div class="kpi-sub">삭제 금지 · is_meal_target=0</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_PERCENT.format(color=BRONZE)}</span>
                    <span class="kpi-label">G3 급식비율 &gt; 100%</span>
                </div>
                <div class="kpi-value kpi-value-bronze" style="font-size:1.38rem;">{g3_cnt:,}교</div>
                <div class="kpi-sub">예외 보존 · 드롭 방지</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-head">
                    <span class="kpi-icon-chip">{SVG_USERS.format(color=FOREST_GREEN)}</span>
                    <span class="kpi-label">G4 인력 0명 직영</span>
                </div>
                <div class="kpi-value">{g4_cnt:,}교</div>
                <div class="kpi-sub">DB 실측 플래그 집계</div>
            </div>
        </div>
        """
    )

    flagged_all = schools[
        (schools["unit_error_flag"] == 1)
        | (schools["is_meal_target"] == 0)
        | (schools["high_meal_ratio_flag"] == 1)
        | (schools["has_zero_staff_direct_flag"] == 1)
    ].merge(
        annual[["schoolinfo_code", "total_amt", "total_amt_clean", "per_student_krw", "unit_error_reason"]],
        on="schoolinfo_code",
        how="left",
    )

    filter_col, _ = st.columns([1.4, 2.6])
    with filter_col:
        gr_filter = st.selectbox(
            "가드레일 대상 필터",
            [
                "전체 (상위 100건)",
                "G1 단위 오기재",
                "G2 비급식(코드 25)",
                "G3 급식비율 > 100%",
                "G4 인력 0명 직영",
            ],
            index=0,
        )

    if gr_filter == "G1 단위 오기재":
        flagged = flagged_all[flagged_all["unit_error_flag"] == 1]
        table_sub_text = f"{len(flagged):,}건"
    elif gr_filter == "G2 비급식(코드 25)":
        flagged = flagged_all[flagged_all["is_meal_target"] == 0]
        table_sub_text = f"{len(flagged):,}건"
    elif gr_filter == "G3 급식비율 > 100%":
        flagged = flagged_all[flagged_all["high_meal_ratio_flag"] == 1]
        table_sub_text = f"{len(flagged):,}건"
    elif gr_filter == "G4 인력 0명 직영":
        flagged = flagged_all[flagged_all["has_zero_staff_direct_flag"] == 1]
        table_sub_text = f"{len(flagged):,}건"
    else:
        total_flagged = len(flagged_all)
        flagged = flagged_all.head(100)
        table_sub_text = f"전체 {total_flagged:,}건 중 상위 {len(flagged):,}건 표시"

    flagged_rows_html: list[str] = []
    for _, row in flagged.iterrows():
        target_pill = '<span class="pill-ok">1 (대상)</span>' if int(row["is_meal_target"]) == 1 else '<span class="pill-muted">0 (비급식)</span>'
        unit_pill = '<span class="pill-coral">1 (오류)</span>' if int(row["unit_error_flag"]) == 1 else '<span class="pill-muted">0</span>'
        flagged_rows_html.append(
            f"<tr>"
            f'<td><span class="code-inline">{_fmt_text(row["schoolinfo_code"])}</span></td>'
            f'<td style="font-weight:600;white-space:nowrap;">{_fmt_text(row["school_name"])}</td>'
            f'<td class="center-cell">{_fmt_text(row["school_level_code"])}</td>'
            f'<td class="center-cell">{target_pill}</td>'
            f'<td class="num-cell">{_fmt_float(row["meal_ratio_pct"], 1, "%")}</td>'
            f'<td class="num-cell">{_fmt_int(row["total_amt"])}</td>'
            f'<td class="num-cell">{_fmt_int(row["total_amt_clean"])}</td>'
            f'<td class="center-cell">{unit_pill}</td>'
            f'<td>{_fmt_text(row["source_note"])}</td>'
            f"</tr>"
        )

    render_html(
        f"""
        <div class="scm-table-card">
            <div class="scm-table-title">
                <span>G1 / G2 / G3 / G4 격리·보존 대상 상세 (DB 실조회)</span>
                <span class="scm-table-sub">{table_sub_text}</span>
            </div>
            <table class="scm-table">
                <thead>
                    <tr>
                        <th>학교코드</th>
                        <th>학교명</th>
                        <th class="center-cell">급코드</th>
                        <th class="center-cell">급식대상</th>
                        <th class="num-cell">급식비율</th>
                        <th class="num-cell">원본 결산(천원)</th>
                        <th class="num-cell">정제 결산(천원)</th>
                        <th class="center-cell">단위오류</th>
                        <th>비고</th>
                    </tr>
                </thead>
                <tbody>{"".join(flagged_rows_html)}</tbody>
            </table>
        </div>
        """
    )

    col_v, col_a = st.columns(2)
    with col_v:
        v_rows_html: list[str] = []
        for _, row in vendors.iterrows():
            v_rows_html.append(
                f"<tr>"
                f'<td><span class="code-inline">{_fmt_text(row["vendor_norm_id"])}</span></td>'
                f'<td>{_fmt_text(row["raw_name"])}</td>'
                f'<td style="font-weight:700;color:{FOREST_GREEN};">{_fmt_text(row["canonical_name"])}</td>'
                f'<td>{_fmt_text(row["notes"])}</td>'
                f"</tr>"
            )
        render_html(
            f"""
            <div class="scm-table-card">
                <div class="scm-table-title">
                    <span>위탁업체 정규화 (ref_vendor_norm)</span>
                    <span class="scm-table-sub">{len(vendors)}건</span>
                </div>
                <table class="scm-table">
                    <thead>
                        <tr>
                            <th>매핑 ID</th>
                            <th>원본 명칭</th>
                            <th>표준 명칭</th>
                            <th>비고</th>
                        </tr>
                    </thead>
                    <tbody>{"".join(v_rows_html)}</tbody>
                </table>
            </div>
            """
        )

    with col_a:
        a_rows_html: list[str] = []
        for _, row in audit.iterrows():
            status = str(row["status"]).strip().upper()
            st_pill = '<span class="pill-ok">SUCCESS</span>' if status == "SUCCESS" else f'<span class="pill-warn">{html.escape(status)}</span>'
            a_rows_html.append(
                f"<tr>"
                f'<td class="num-cell">{_fmt_int(row["audit_id"])}</td>'
                f'<td><span class="code-inline">{_fmt_text(row["pipeline_name"])}</span></td>'
                f'<td class="center-cell">{st_pill}</td>'
                f'<td class="num-cell">{_fmt_int(row["records_read"])}</td>'
                f'<td class="num-cell">{_fmt_int(row["records_written"])}</td>'
                f'<td class="num-cell">{_fmt_int(row["warnings_count"])}</td>'
                f"</tr>"
            )
        render_html(
            f"""
            <div class="scm-table-card">
                <div class="scm-table-title">
                    <span>ETL 감사 로그 (etl_audit_log)</span>
                    <span class="scm-table-sub">{len(audit)}건</span>
                </div>
                <table class="scm-table">
                    <thead>
                        <tr>
                            <th class="num-cell">ID</th>
                            <th>파이프라인</th>
                            <th class="center-cell">상태</th>
                            <th class="num-cell">읽음</th>
                            <th class="num-cell">저장</th>
                            <th class="num-cell">경고</th>
                        </tr>
                    </thead>
                    <tbody>{"".join(a_rows_html)}</tbody>
                </table>
            </div>
            """
        )


def main() -> None:
    st.set_page_config(
        page_title="전국 학교급식 SCM 컨트롤타워 (v1.1.1)",
        page_icon="🌿",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    inject_custom_css()

    db_path = resolve_db_path()
    ensure_db_ready(db_path)
    data = load_dashboard_tables(str(db_path))

    render_top_header()

    tab1, tab2, tab3, tab4 = st.tabs(
        ["종합 상황판", "수요 캘린더", "식단·원가 분석", "데이터 품질 점검"]
    )
    with tab1:
        render_tab_overview(data)
    with tab2:
        render_tab_calendar(data)
    with tab3:
        render_tab_menu_cost(data)
    with tab4:
        render_tab_quality(data, db_path)


if __name__ == "__main__":
    main()
