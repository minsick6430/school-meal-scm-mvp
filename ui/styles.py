"""Design tokens, global CSS, and centralized HTML rendering gate for v2.1.4 UI scale-up."""
from __future__ import annotations

import re

# Warm Ivory / Forest Green palette (1:1 matched to approved mockup)
BG_IVORY = "#F7F3EC"
FOREST_GREEN = "#2C6E49"
SAGE_GREEN = "#86A789"
BRONZE = "#A67C52"
SLATE_TEXT = "#1F2A22"
MUTED_TEXT = "#5C6860"
CARD_BORDER = "#E5E0D5"
TAB_BORDER = "#E3DDD1"
DOT_CORAL = "#D96B52"
DOT_AMBER = "#DDA04B"
DOT_GREEN = "#4F9A65"
SOFT_GREEN_BG = "#E8F1EC"
SOFT_AMBER_BG = "#FBF3E2"
SOFT_CORAL_BG = "#FBECE8"
SOFT_GRAY_BG = "#F2EFE8"
CREAM_PILL_BG = "#F5EFE3"


def compact_html(raw: str) -> str:
    """Strip leading indentation per line so CommonMark never emits <pre><code> blocks."""
    lines = [line.strip() for line in str(raw).splitlines()]
    return "".join(line for line in lines if line)


def render_html(raw: str) -> None:
    """Single centralized Streamlit HTML rendering gate (unsafe_allow_html=True lives ONLY here)."""
    import streamlit as st

    cleaned = compact_html(raw)
    cleaned = re.sub(r">\s+<", "><", cleaned)
    st.markdown(cleaned, unsafe_allow_html=True)


GLOBAL_CSS = f"""
<style>
  @import url("https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css");

  html, body, .scm-topbar, .scm-kpi-card, .scm-card, .scm-bento-card, .scm-footer, .scm-callout, .scm-impact-card,
  .stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp button, .stApp label, .stApp input, .stApp table {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif;
  }}
  /* Explicitly restore Streamlit built-in Material Symbols icon font (fixes _arrow_right expander overlap) */
  [data-testid="stIconMaterial"],
  .material-symbols-rounded,
  [data-testid="stExpanderToggleIcon"],
  [data-testid="stExpander"] summary span[data-testid="stIconMaterial"] {{
    font-family: "Material Symbols Rounded", "Material Icons" !important;
    font-weight: normal !important;
  }}
  html, body, [class*="css"] {{
    color: {SLATE_TEXT};
  }}

  .stApp {{
    background-color: {BG_IVORY};
  }}

  header[data-testid="stHeader"] {{
    background: transparent !important;
  }}

  .block-container {{
    max-width: 1500px !important;
    padding-top: 3.2rem !important;
    padding-bottom: 1.8rem !important;
    padding-left: 1.6rem !important;
    padding-right: 1.6rem !important;
  }}

  /* 1. Flat White Top Header Bar cleanly below Streamlit toolbar */
  .scm-topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: #FFFFFF;
    border: 1px solid {TAB_BORDER};
    border-radius: 12px;
    padding: 0.85rem 1.5rem;
    margin: 0 0 0.45rem 0;
    gap: 1.2rem;
    flex-wrap: wrap;
  }}
  .scm-brand {{
    display: flex;
    align-items: center;
    gap: 0.78rem;
  }}
  .scm-brand-icon {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .scm-brand-title {{
    font-size: 26px;
    font-weight: 800;
    color: {SLATE_TEXT};
    letter-spacing: -0.025em;
    line-height: 1.2;
    white-space: nowrap;
  }}
  .scm-version-pill {{
    display: inline-flex;
    align-items: center;
    padding: 0.24rem 0.72rem;
    border-radius: 999px;
    font-size: 13.5px;
    font-weight: 700;
    background: {SOFT_GREEN_BG};
    color: {FOREST_GREEN};
    border: 1px solid #C8DDD0;
    white-space: nowrap;
  }}
  .scm-top-right {{
    display: flex;
    align-items: center;
    gap: 0.85rem;
    flex-wrap: nowrap;
    white-space: nowrap;
  }}
  .scm-cream-badge {{
    display: inline-flex;
    align-items: center;
    gap: 0.44rem;
    padding: 0.34rem 0.86rem;
    border-radius: 999px;
    font-size: 14px;
    font-weight: 600;
    background: {CREAM_PILL_BG};
    color: #5E503F;
    border: 1px solid #E5DAC8;
    white-space: nowrap;
  }}
  .scm-top-sep {{
    width: 1px;
    height: 17px;
    background: #DED7CA;
    display: inline-block;
  }}
  .scm-top-meta {{
    font-size: 14px;
    font-weight: 500;
    color: {MUTED_TEXT};
    white-space: nowrap;
  }}
  .scm-bell-wrap {{
    position: relative;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 2px;
  }}
  .scm-bell-count {{
    position: absolute;
    top: -5px;
    right: -7px;
    background: {DOT_CORAL};
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    line-height: 1;
    padding: 2.5px 5.5px;
    border-radius: 999px;
    border: 1.5px solid #FFFFFF;
  }}

  /* 2. Horizontal underline 5-tab bar */
  .stTabs [data-baseweb="tab-list"] {{
    gap: 0.6rem;
    border-bottom: 1px solid {TAB_BORDER};
    padding-bottom: 0;
    margin-bottom: 1.15rem;
    background: transparent;
  }}
  .stTabs [data-baseweb="tab"] {{
    background: transparent !important;
    border: none !important;
    padding: 0.68rem 1.18rem 0.76rem 1.18rem !important;
    font-size: 16px !important;
    font-weight: 600 !important;
    color: {MUTED_TEXT} !important;
    border-bottom: 3px solid transparent !important;
    margin-bottom: -1px !important;
    border-radius: 0 !important;
  }}
  .stTabs [aria-selected="true"] {{
    color: {FOREST_GREEN} !important;
    border-bottom: 3px solid {FOREST_GREEN} !important;
    font-weight: 700 !important;
  }}
  .stTabs [data-baseweb="tab-highlight"] {{
    display: none !important;
  }}

  /* Interactive Filter Chip Buttons (Tabs 2 & 3 preserved) */
  div.stButton > button {{
    border-radius: 999px !important;
    padding: 0.28rem 0.68rem !important;
    font-size: 0.76rem !important;
    font-weight: 600 !important;
    line-height: 1.25 !important;
    min-height: 2.05rem !important;
    border: 1px solid {CARD_BORDER} !important;
    background-color: #FFFFFF !important;
    color: {SLATE_TEXT} !important;
    box-shadow: 0 1px 2px rgba(34, 43, 37, 0.03) !important;
    transition: all 0.14s ease !important;
    width: 100%;
    white-space: nowrap;
  }}
  div.stButton > button:hover {{
    border-color: {FOREST_GREEN} !important;
    color: {FOREST_GREEN} !important;
    background-color: {SOFT_GREEN_BG} !important;
  }}
  div.stButton > button[kind="primary"] {{
    background-color: {FOREST_GREEN} !important;
    border-color: {FOREST_GREEN} !important;
    color: #FFFFFF !important;
    box-shadow: 0 2px 6px rgba(44, 110, 73, 0.2) !important;
  }}
  div.stButton > button[kind="primary"]:hover {{
    background-color: #245B3C !important;
    border-color: #245B3C !important;
    color: #FFFFFF !important;
  }}

  .scm-filter-label {{
    font-size: 0.76rem;
    font-weight: 700;
    color: {MUTED_TEXT};
    margin: 0.35rem 0 0.25rem 0.05rem;
    letter-spacing: -0.01em;
  }}

  /* 3. KPI Grid — inline left icon, crisp white card, single-line subtitle */
  .scm-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 1.05rem;
    margin-bottom: 1.15rem;
  }}
  @media (max-width: 960px) {{
    .scm-kpi-grid {{
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }}
  }}
  .scm-kpi-card {{
    background: #FFFFFF;
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
    padding: 20px 22px 19px 22px;
    box-shadow: 0 1px 4px rgba(31, 42, 34, 0.03);
    display: flex;
    flex-direction: column;
    gap: 0.44rem;
  }}
  .scm-kpi-head {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }}
  .scm-kpi-label {{
    font-size: 15.5px;
    font-weight: 600;
    color: #3E4A42;
    white-space: nowrap;
  }}
  .scm-kpi-value {{
    font-size: 36px;
    font-weight: 800;
    color: {SLATE_TEXT};
    letter-spacing: -0.025em;
    line-height: 1.16;
    margin-top: 0.08rem;
    white-space: nowrap;
  }}
  .scm-kpi-sub {{
    font-size: 13.5px;
    color: {MUTED_TEXT};
    line-height: 1.3;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}

  /* Generic White Card */
  .scm-card {{
    background: #FFFFFF;
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
    padding: 21px 25px;
    box-shadow: 0 1px 4px rgba(31, 42, 34, 0.03);
    margin-bottom: 0.95rem;
  }}
  .scm-card-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.9rem;
    margin-bottom: 0.9rem;
    padding-bottom: 0.7rem;
    border-bottom: 1px solid #EFECE5;
  }}
  .scm-card-title {{
    font-size: 18.5px;
    font-weight: 700;
    color: {SLATE_TEXT};
    letter-spacing: -0.015em;
  }}
  .scm-card-sub {{
    font-size: 0.73rem;
    color: {MUTED_TEXT};
    margin-top: 2px;
  }}

  /* 4. Regional Rectangular Bars with vertical gridlines & X-axis ticks (no background track) */
  .scm-chart-area {{
    position: relative;
    padding-top: 0.2rem;
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .scm-bar-grid {{
    position: relative;
  }}
  .scm-gridlines {{
    position: absolute;
    top: 0;
    bottom: 0;
    left: 62px;
    right: 84px;
    pointer-events: none;
    z-index: 0;
  }}
  .scm-gridline {{
    position: absolute;
    top: 0;
    bottom: 0;
    width: 1px;
    background: #EFECE5;
  }}
  .scm-bar-rows {{
    position: relative;
    z-index: 1;
    display: flex;
    flex-direction: column;
    gap: 10.5px;
  }}
  .scm-bar-row {{
    display: flex;
    align-items: center;
    height: 25px;
  }}
  .scm-bar-label {{
    width: 62px;
    flex-shrink: 0;
    font-size: 15px;
    font-weight: 600;
    color: #313D35;
    padding-right: 10px;
    text-align: left;
    white-space: nowrap;
  }}
  .scm-bar-canvas {{
    position: relative;
    flex: 1;
    height: 22px;
    margin-right: 84px;
    display: flex;
    align-items: center;
  }}
  .scm-bar-seg-direct {{
    height: 22px;
    background: {FOREST_GREEN};
    border-radius: 2px 0 0 2px;
    flex-shrink: 0;
  }}
  .scm-bar-seg-only {{
    border-radius: 2px;
  }}
  .scm-bar-seg-consign {{
    height: 22px;
    background: {SAGE_GREEN};
    border-radius: 0 2px 2px 0;
    flex-shrink: 0;
  }}
  .scm-bar-val {{
    margin-left: 10px;
    font-size: 14.5px;
    font-weight: 700;
    color: {SLATE_TEXT};
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .scm-xaxis {{
    position: relative;
    height: 24px;
    margin-top: 0.6rem;
    margin-left: 62px;
    margin-right: 84px;
    border-top: 1px solid #DFDAD0;
  }}
  .scm-tick {{
    position: absolute;
    top: 6px;
    transform: translateX(-50%);
    font-size: 13px;
    color: {MUTED_TEXT};
    white-space: nowrap;
  }}
  .scm-legend {{
    display: flex;
    align-items: center;
    gap: 1.05rem;
    font-size: 13.5px;
    color: #3E4A42;
    font-weight: 600;
    white-space: nowrap;
  }}
  .scm-dot {{
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 999px;
    margin-right: 6px;
    vertical-align: middle;
    flex-shrink: 0;
  }}

  /* Equal-height Bento cards (left chart & right guardrail align bottom edges) */
  [data-testid="stHorizontalBlock"] {{
    align-items: stretch !important;
  }}
  .scm-bento-card {{
    height: 100%;
    min-height: 446px;
    display: flex;
    flex-direction: column;
  }}

  /* 5. Guardrail Rows — flat hairline-divided list inside single white card */
  .scm-gr-list {{
    display: flex;
    flex-direction: column;
    flex: 1;
    justify-content: space-between;
  }}
  .scm-gr-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.7rem;
    padding: 0.84rem 0.15rem;
    border-bottom: 1px solid #EFECE5;
  }}
  .scm-gr-row:last-child {{
    border-bottom: none;
    padding-bottom: 0.28rem;
  }}
  .scm-gr-row:first-child {{
    padding-top: 0.34rem;
  }}
  .scm-gr-left {{
    display: flex;
    align-items: center;
    gap: 0.6rem;
    min-width: 0;
  }}
  .scm-gr-chip {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.2rem 0.6rem;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 700;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .scm-gr-chip-coral {{ background: {SOFT_CORAL_BG}; color: #B44830; }}
  .scm-gr-chip-amber {{ background: {SOFT_AMBER_BG}; color: #9A6612; }}
  .scm-gr-chip-green {{ background: {SOFT_GREEN_BG}; color: {FOREST_GREEN}; }}
  .scm-gr-chip-gray  {{ background: {SOFT_GRAY_BG}; color: {MUTED_TEXT}; }}
  .scm-gr-text {{
    font-size: 15px;
    font-weight: 500;
    color: {SLATE_TEXT};
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .scm-gr-count {{
    font-size: 15.5px;
    font-weight: 800;
    color: {SLATE_TEXT};
    white-space: nowrap;
    flex-shrink: 0;
  }}

  /* So What Impact Cards (Tab 5 preserved) */
  .scm-impact-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.7rem;
    margin-bottom: 0.9rem;
  }}
  @media (max-width: 820px) {{
    .scm-impact-grid {{
      grid-template-columns: 1fr;
    }}
  }}
  .scm-impact-card {{
    background: #FFFFFF;
    border: 1px solid {CARD_BORDER};
    border-left: 4px solid {FOREST_GREEN};
    border-radius: 11px;
    padding: 0.75rem 0.9rem;
    box-shadow: 0 1px 4px rgba(34, 43, 37, 0.025);
  }}
  .scm-impact-coral {{ border-left-color: {DOT_CORAL}; }}
  .scm-impact-amber {{ border-left-color: {BRONZE}; }}
  .scm-impact-gray  {{ border-left-color: {MUTED_TEXT}; }}
  .scm-impact-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.25rem;
  }}
  .scm-impact-title {{
    font-size: 0.82rem;
    font-weight: 700;
    color: {SLATE_TEXT};
  }}
  .scm-impact-body {{
    font-size: 0.76rem;
    color: #3E4A42;
    line-height: 1.4;
  }}

  /* Status Pills */
  .scm-pill {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.24rem 0.72rem;
    border-radius: 999px;
    font-size: 13.5px;
    font-weight: 700;
    white-space: nowrap;
    border: 1px solid transparent;
  }}
  .scm-pill-green {{ background: {SOFT_GREEN_BG}; color: {FOREST_GREEN}; border-color: #C2DEC9; }}
  .scm-pill-amber {{ background: {SOFT_AMBER_BG}; color: #8A5B0A; border-color: #EED8AB; }}
  .scm-pill-coral {{ background: {SOFT_CORAL_BG}; color: #A63C1A; border-color: #ECC5B7; }}
  .scm-pill-gray  {{ background: {SOFT_GRAY_BG}; color: {MUTED_TEXT}; border-color: #DDD6CA; }}

  /* Callout Card */
  .scm-callout {{
    display: flex;
    align-items: flex-start;
    gap: 0.62rem;
    border-radius: 12px;
    padding: 0.78rem 0.95rem;
    margin-bottom: 0.85rem;
    border: 1px solid {CARD_BORDER};
    background: #FFFFFF;
  }}
  .scm-callout-info  {{ background: {SOFT_GREEN_BG}; border-color: #C9DFD2; }}
  .scm-callout-warn  {{ background: {SOFT_AMBER_BG}; border-color: #EED8AB; }}
  .scm-callout-coral {{ background: {SOFT_CORAL_BG}; border-color: #ECC5B7; }}
  .scm-callout-title {{
    font-size: 0.82rem;
    font-weight: 700;
    color: {SLATE_TEXT};
    margin-bottom: 2px;
  }}
  .scm-callout-body {{
    font-size: 0.77rem;
    color: #3E4A42;
    line-height: 1.45;
  }}

  /* Styled HTML Table */
  .scm-table-wrap {{
    width: 100%;
    overflow-x: auto;
  }}
  table.scm-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.77rem;
  }}
  table.scm-table thead th {{
    text-align: left;
    font-weight: 700;
    color: {MUTED_TEXT};
    background: #FAF8F3;
    border-bottom: 1.5px solid {CARD_BORDER};
    padding: 0.52rem 0.6rem;
    white-space: nowrap;
  }}
  table.scm-table tbody td {{
    padding: 0.48rem 0.6rem;
    border-bottom: 1px solid #EFEAE0;
    color: {SLATE_TEXT};
    vertical-align: top;
    line-height: 1.38;
  }}
  table.scm-table tbody tr:hover {{
    background: #FBF9F5;
  }}
  table.scm-table td.num, table.scm-table th.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  /* School Detail Drilldown */
  .scm-detail-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.75rem;
  }}
  @media (max-width: 900px) {{
    .scm-detail-grid {{
      grid-template-columns: 1fr;
    }}
  }}
  .scm-detail-box {{
    background: #FAF8F4;
    border: 1px solid #EAE4D9;
    border-radius: 10px;
    padding: 0.75rem 0.85rem;
  }}
  .scm-detail-box-title {{
    font-size: 0.76rem;
    font-weight: 700;
    color: {FOREST_GREEN};
    margin-bottom: 0.45rem;
  }}
  .scm-kv {{
    display: flex;
    justify-content: space-between;
    gap: 0.5rem;
    font-size: 0.75rem;
    padding: 0.2rem 0;
    border-bottom: 1px dashed #E7E0D3;
  }}
  .scm-kv:last-child {{ border-bottom: none; }}
  .scm-kv-k {{ color: {MUTED_TEXT}; font-weight: 500; }}
  .scm-kv-v {{ color: {SLATE_TEXT}; font-weight: 700; text-align: right; }}

  /* Expander scale-up while preserving Material icon font */
  [data-testid="stExpander"] summary p {{
    font-size: 13.5px !important;
    font-weight: 600 !important;
  }}

  /* 6. Subtle Full-Width Single-Line Footer Strip */
  .scm-footer {{
    margin-top: 0.95rem;
    background: #FAF8F3;
    border: 1px solid {CARD_BORDER};
    border-radius: 12px;
    padding: 0.78rem 1.3rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    flex-wrap: wrap;
    font-size: 13.5px;
    color: #4B5750;
  }}
  .scm-footer strong {{
    color: {SLATE_TEXT};
  }}

  /* ======================================================================= */
  /* Tab 2 (v2.2.1) Direct .st-key-* Scoped Styles (Tab 1 / Tabs 3-5 intact) */
  /* ======================================================================= */
  .scm-t2-card-title-row {{
    display: flex;
    align-items: center;
    gap: 0.55rem;
    flex-wrap: nowrap;
  }}
  .scm-t2-card-title {{
    font-size: 18px;
    font-weight: 800;
    color: {SLATE_TEXT};
    letter-spacing: -0.02em;
    white-space: nowrap;
  }}
  .scm-t2-card-sub {{
    font-size: 13px;
    color: {MUTED_TEXT};
    margin-top: 2px;
    white-space: nowrap;
  }}
  .scm-t2-divider {{
    height: 1px;
    background: #EFECE5;
    margin: 0.55rem 0 0.62rem 0;
  }}
  .scm-t2-row-label {{
    font-size: 13px;
    font-weight: 700;
    color: #3E4A42;
    padding-top: 0.44rem;
    white-space: nowrap;
  }}
  .scm-t2-seg-inline-lbl {{
    font-size: 13px;
    font-weight: 700;
    color: {MUTED_TEXT};
    padding-top: 0.46rem;
    white-space: nowrap;
    text-align: left;
  }}

  /* Filter Card white bordered wrapper (clean single outer border) */
  div[data-testid="stVerticalBlockBorderWrapper"] {{
    background: #FFFFFF !important;
    border: 1px solid {CARD_BORDER} !important;
    border-radius: 14px !important;
    box-shadow: 0 1px 4px rgba(31, 42, 34, 0.03) !important;
    padding: 0.35rem 0.55rem 0.45rem 0.55rem !important;
  }}

  /* 1. 시도교육청 chips — high-specificity override (rounded rect 8px, compact rows) */
  div[class*="st-key-t2_sido_"] div.stButton > button,
  div[class*="st-key-t2_sido_"] > div.stButton > button {{
    border-radius: 7px !important;
    padding: 0.24rem 0.48rem !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    min-height: 2.0rem !important;
    border: 1px solid #DDD7CB !important;
    background-color: #FFFFFF !important;
    color: #3F3E38 !important;
    box-shadow: none !important;
    white-space: nowrap !important;
    overflow: visible !important;
    text-overflow: clip !important;
    transition: all 0.12s ease !important;
  }}
  div[class*="st-key-t2_sido_"] div.stButton > button:hover,
  div[class*="st-key-t2_sido_"] > div.stButton > button:hover {{
    border-color: {FOREST_GREEN} !important;
    color: {FOREST_GREEN} !important;
    background-color: {SOFT_GREEN_BG} !important;
  }}
  div[class*="st-key-t2_sido_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_sido_"] > div.stButton > button[kind="primary"] {{
    background-color: {FOREST_GREEN} !important;
    border-color: {FOREST_GREEN} !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
    box-shadow: 0 1px 3px rgba(44, 110, 73, 0.24) !important;
  }}
  div[class*="st-key-t2_sido_"] div.stButton > button[kind="primary"]:hover,
  div[class*="st-key-t2_sido_"] > div.stButton > button[kind="primary"]:hover {{
    background-color: #245B3C !important;
    border-color: #245B3C !important;
    color: #FFFFFF !important;
  }}
  div[class*="st-key-t2_sido_wrap"] [data-testid="stVerticalBlock"] {{
    gap: 0.35rem !important;
  }}

  /* 2. Cream-track segmented controls — high-specificity white active pill + zero ellipsis */
  div[class*="st-key-t2_track_"] {{
    background: #F4F0E8 !important;
    border: 1px solid #E9E2D5 !important;
    border-radius: 10px !important;
    padding: 3px 4px !important;
    gap: 0 !important;
  }}
  div[class*="st-key-t2_track_"] [data-testid="stHorizontalBlock"] {{
    gap: 3px !important;
  }}
  div[class*="st-key-t2_lvl_"] div.stButton > button,
  div[class*="st-key-t2_meal_"] div.stButton > button,
  div[class*="st-key-t2_match_"] div.stButton > button,
  div[class*="st-key-t2_lvl_"] > div.stButton > button,
  div[class*="st-key-t2_meal_"] > div.stButton > button,
  div[class*="st-key-t2_match_"] > div.stButton > button {{
    border-radius: 7px !important;
    border: 1px solid transparent !important;
    background-color: transparent !important;
    color: {MUTED_TEXT} !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    padding: 0.28rem 0.65rem !important;
    min-height: 1.98rem !important;
    min-width: max-content !important;
    box-shadow: none !important;
    white-space: nowrap !important;
    overflow: visible !important;
    text-overflow: clip !important;
  }}
  div[class*="st-key-t2_lvl_"] div.stButton > button:hover,
  div[class*="st-key-t2_meal_"] div.stButton > button:hover,
  div[class*="st-key-t2_match_"] div.stButton > button:hover,
  div[class*="st-key-t2_lvl_"] > div.stButton > button:hover,
  div[class*="st-key-t2_meal_"] > div.stButton > button:hover,
  div[class*="st-key-t2_match_"] > div.stButton > button:hover {{
    background-color: rgba(255, 255, 255, 0.7) !important;
    color: {SLATE_TEXT} !important;
    border-color: transparent !important;
  }}
  div[class*="st-key-t2_lvl_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_meal_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_match_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_lvl_"] > div.stButton > button[kind="primary"],
  div[class*="st-key-t2_meal_"] > div.stButton > button[kind="primary"],
  div[class*="st-key-t2_match_"] > div.stButton > button[kind="primary"] {{
    background-color: #FFFFFF !important;
    border: 1px solid #E2DBD0 !important;
    color: {FOREST_GREEN} !important;
    font-weight: 700 !important;
    box-shadow: 0 1px 3px rgba(31, 42, 34, 0.1) !important;
  }}
  div[class*="st-key-t2_lvl_"] div.stButton > button[kind="primary"]:hover,
  div[class*="st-key-t2_meal_"] div.stButton > button[kind="primary"]:hover,
  div[class*="st-key-t2_match_"] div.stButton > button[kind="primary"]:hover,
  div[class*="st-key-t2_lvl_"] > div.stButton > button[kind="primary"]:hover,
  div[class*="st-key-t2_meal_"] > div.stButton > button[kind="primary"]:hover,
  div[class*="st-key-t2_match_"] > div.stButton > button[kind="primary"]:hover {{
    background-color: #FFFFFF !important;
    border-color: #D7CEBE !important;
    color: {FOREST_GREEN} !important;
  }}

  /* Pagination & CSV button compact styles */
  [class*="st-key-t2_pg_"] button {{
    border-radius: 8px !important;
    border: 1px solid #DDD7CB !important;
    background: #FFFFFF !important;
    color: {SLATE_TEXT} !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    min-height: 2.05rem !important;
    padding: 0.24rem 0.6rem !important;
    white-space: nowrap !important;
    box-shadow: none !important;
  }}
  [class*="st-key-t2_csv_dl"] button {{
    border-radius: 8px !important;
    border: 1px solid #C8DDD0 !important;
    background: #F4F9F6 !important;
    color: {FOREST_GREEN} !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    min-height: 2.05rem !important;
    padding: 0.24rem 0.75rem !important;
    white-space: nowrap !important;
    box-shadow: none !important;
  }}
  [class*="st-key-t2_csv_dl"] button:hover {{
    background: {SOFT_GREEN_BG} !important;
    border-color: {FOREST_GREEN} !important;
  }}

  /* Level Badges (초 / 중 / 고 / 코드 25) */
  .scm-lv-pill {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 700;
    white-space: nowrap;
  }}
  .scm-lv-el   {{ background: #E9F2EB; color: #2C6E49; border: 1px solid #CBE0CF; }}
  .scm-lv-mid  {{ background: #EAF0EE; color: #3D5E57; border: 1px solid #CEDAD6; }}
  .scm-lv-high {{ background: #F6EFE6; color: #8A6238; border: 1px solid #E6D4BE; }}
  .scm-lv-etc  {{ background: #F2EFE8; color: #5C6860; border: 1px solid #DDD6CA; }}

  /* Tab 2 Paginated Table with keep-all & wider 학교명 */
  table.scm-t2-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13.5px;
    table-layout: fixed;
  }}
  table.scm-t2-table thead th {{
    text-align: left;
    font-weight: 700;
    font-size: 12.5px;
    color: {MUTED_TEXT};
    background: #FAF8F3;
    border-bottom: 1.5px solid {CARD_BORDER};
    padding: 10px 9px;
    white-space: nowrap;
  }}
  table.scm-t2-table tbody td {{
    padding: 8px 10px;
    border-bottom: 1px solid #EFEAE0;
    color: {SLATE_TEXT};
    vertical-align: middle;
    line-height: 1.35;
  }}
  table.scm-t2-table tbody tr:last-child td {{
    border-bottom: none;
  }}
  table.scm-t2-table tbody tr:hover {{
    background: #FBF9F5;
  }}
  table.scm-t2-table td.num, table.scm-t2-table th.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  table.scm-t2-table td.keepall {{
    white-space: normal;
    word-break: keep-all;
    overflow-wrap: break-word;
  }}
  table.scm-t2-table td.code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12.5px;
    color: #3E4A42;
    white-space: nowrap;
  }}
  .scm-mini-amt-wrap {{
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    gap: 5px;
  }}
  .scm-mini-amt-val {{
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    font-size: 13px;
    color: {SLATE_TEXT};
  }}
  .scm-mini-bar-track {{
    width: 100%;
    max-width: 132px;
    height: 6px;
    background: #EAE6DC;
    border-radius: 3px;
    overflow: hidden;
  }}
  .scm-mini-bar-fill {{
    height: 100%;
    background: {FOREST_GREEN};
    border-radius: 3px;
  }}

  /* Compact centered pagination info */
  .scm-t2-page-info {{
    text-align: center;
    font-size: 13.5px;
    font-weight: 600;
    color: {MUTED_TEXT};
    padding-top: 0.42rem;
    white-space: nowrap;
  }}
  .scm-t2-page-info strong {{
    color: {SLATE_TEXT};
  }}

  /* Stacked Funding Bar in Detail Card Column 2 (with muted slate 기타 #94A3B8) */
  .scm-fund-bar {{
    display: flex;
    width: 100%;
    height: 22px;
    border-radius: 6px;
    overflow: hidden;
    background: #EFECE5;
    margin: 2px 0 8px 0;
  }}
  .scm-fund-seg {{
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    font-size: 11px;
    font-weight: 700;
    color: #FFFFFF;
    white-space: nowrap;
    overflow: hidden;
  }}
  .scm-fund-edu {{ background: {FOREST_GREEN}; }}
  .scm-fund-loc {{ background: {SAGE_GREEN}; }}
  .scm-fund-par {{ background: {BRONZE}; }}
  .scm-fund-oth {{ background: #94A3B8; }}
  .scm-fund-legend {{
    display: flex;
    flex-wrap: wrap;
    gap: 9px;
    font-size: 11.5px;
    font-weight: 600;
    color: {MUTED_TEXT};
    margin-bottom: 8px;
  }}
  .scm-fund-dot {{
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 999px;
    margin-right: 4px;
    vertical-align: middle;
  }}
  .scm-detail-box-title {{
    font-size: 14px;
  }}
  .scm-kv {{
    font-size: 13px;
    padding: 0.28rem 0;
  }}

  /* 10-block segmented budget mini-bar (matches 02829d60.png mockup 1:1) */
  .scm-seg10-wrap {{
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
    white-space: nowrap;
  }}
  .scm-seg10-val {{
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    font-size: 13px;
    color: {SLATE_TEXT};
  }}
  .scm-seg10 {{
    display: inline-flex;
    align-items: center;
    gap: 2px;
    flex-shrink: 0;
  }}
  .scm-seg10-b {{
    width: 6px;
    height: 11px;
    border-radius: 2px;
    background: #E8E3D9;
    display: inline-block;
  }}
  .scm-seg10-on {{
    background: {FOREST_GREEN};
  }}
  /* Taller mockup-style stacked funding bar */
  .scm-fund-bar {{
    height: 28px !important;
    border-radius: 8px !important;
  }}
  .scm-fund-seg {{
    font-size: 12px !important;
  }}
  /* Natural width wrapping for filter tracks so buttons never truncate */
  div[class*="st-key-t2_track_"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 2px !important;
  }}
  div[class*="st-key-t2_track_"] [data-testid="column"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_sido_wrap"] [data-testid="column"] {{
    min-width: 0 !important;
  }}


  /* ======================================================================= */
  /* Tab 2 (v2.2.3) Exact 1-Line Flexbox Overrides (both column & stColumn)  */
  /* ======================================================================= */
  /* 1. 시도교육청 18 chips — single tight horizontal row */
  div[class*="st-key-t2_sido_wrap"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 6px !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_sido_wrap"] [data-testid="column"],
  div[class*="st-key-t2_sido_wrap"] [data-testid="stColumn"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_sido_"] div.stButton > button,
  div[class*="st-key-t2_sido_"] > div.stButton > button {{
    width: auto !important;
    min-width: max-content !important;
    padding: 0.24rem 0.62rem !important;
    font-size: 13px !important;
    border-radius: 7px !important;
    min-height: 1.96rem !important;
  }}

  /* 2. Row 3: 학교급 · 급식방식 · 매칭 all on ONE single horizontal line */
  div[class*="st-key-t2_seg_row"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 18px !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_seg_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"],
  div[class*="st-key-t2_seg_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_seg_item_"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 8px !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_seg_item_"] [data-testid="column"],
  div[class*="st-key-t2_seg_item_"] [data-testid="stColumn"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_track_"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 2px !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_track_"] [data-testid="column"],
  div[class*="st-key-t2_track_"] [data-testid="stColumn"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_lvl_"] div.stButton > button,
  div[class*="st-key-t2_meal_"] div.stButton > button,
  div[class*="st-key-t2_match_"] div.stButton > button,
  div[class*="st-key-t2_lvl_"] > div.stButton > button,
  div[class*="st-key-t2_meal_"] > div.stButton > button,
  div[class*="st-key-t2_match_"] > div.stButton > button {{
    width: auto !important;
    min-width: max-content !important;
    padding: 0.22rem 0.58rem !important;
    font-size: 12.5px !important;
    min-height: 1.88rem !important;
    white-space: nowrap !important;
    overflow: visible !important;
    text-overflow: clip !important;
  }}
  .scm-t2-seg-inline-lbl {{
    padding-top: 0 !important;
    line-height: 1.9rem !important;
  }}
  div[class*="st-key-t2_sido_wrap"] div.stButton {{
    width: auto !important;
  }}
  div[class*="st-key-t2_track_"] div.stButton {{
    width: auto !important;
  }}


  /* Tab 2 (v2.2.4): Pure White Card Backgrounds on Filter & Table cards */
  div[class*="st-key-t2_filter_card"],
  div[class*="st-key-t2_table_card"] {{
    background-color: #FFFFFF !important;
    border: 1px solid {CARD_BORDER} !important;
    border-radius: 14px !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04) !important;
    padding: 18px 22px 16px 22px !important;
  }}
  div[class*="st-key-t2_table_card"] .scm-table-wrap,
  div[class*="st-key-t2_table_card"] table.scm-t2-table,
  div[class*="st-key-t2_table_card"] table.scm-t2-table tbody tr {{
    background-color: #FFFFFF !important;
  }}
  div[class*="st-key-t2_table_card"] table.scm-t2-table tbody tr:hover {{
    background-color: #FBF9F5 !important;
  }}
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] div.stButton > button,
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] > div.stButton > button {{
    background-color: #FAF8F4 !important;
    border: 1px solid #DDD7CB !important;
  }}
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] > div.stButton > button[kind="primary"] {{
    background-color: {FOREST_GREEN} !important;
    border-color: {FOREST_GREEN} !important;
    color: #FFFFFF !important;
  }}
  /* Prevent inner border wrapper from double-bordering inside keyed card */
  div[class*="st-key-t2_filter_card"] [data-testid="stVerticalBlockBorderWrapper"],
  div[class*="st-key-t2_table_card"] [data-testid="stVerticalBlockBorderWrapper"] {{
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
    background-color: transparent !important;
  }}


  /* ======================================================================= */
  /* Tab 2 (v2.2.5) Filter 2-Row Polish (matches image_57722d.png 1:1)       */
  /* ======================================================================= */
  /* Tighten vertical spacing between Row 2 (시도교육청) & Row 3 (세그먼트) */
  div[class*="st-key-t2_filter_card"] [data-testid="stVerticalBlock"] {{
    gap: 10px !important;
  }}
  /* Align left edge of 시도교육청 label & 학교급 label to exact 72px width */
  div[class*="st-key-t2_sido_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
  div[class*="st-key-t2_sido_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {{
    flex: 0 0 72px !important;
    width: 72px !important;
    min-width: 72px !important;
  }}
  div[class*="st-key-t2_sido_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child,
  div[class*="st-key-t2_sido_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {{
    flex: 1 1 auto !important;
    width: auto !important;
    min-width: 0 !important;
  }}
  div[class*="st-key-t2_seg_item_t2_lvl"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
  div[class*="st-key-t2_seg_item_t2_lvl"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {{
    flex: 0 0 72px !important;
    width: 72px !important;
    min-width: 72px !important;
  }}
  div[class*="st-key-t2_seg_item_t2_meal"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
  div[class*="st-key-t2_seg_item_t2_meal"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
    padding-left: 8px !important;
  }}
  div[class*="st-key-t2_seg_item_t2_match"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
  div[class*="st-key-t2_seg_item_t2_match"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
    padding-left: 8px !important;
  }}
  div[class*="st-key-t2_sido_row"] [data-testid="stHorizontalBlock"],
  div[class*="st-key-t2_seg_item_"] > div > [data-testid="stHorizontalBlock"] {{
    gap: 8px !important;
    align-items: center !important;
  }}
  .scm-t2-row-label,
  .scm-t2-seg-inline-lbl {{
    padding-top: 0 !important;
    line-height: 1.98rem !important;
  }}

  /* Soft warm beige inactive 시도교육청 chips (#F6F2EB + #ECE7DC 1px) */
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] div.stButton > button,
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] > div.stButton > button {{
    background-color: #F6F2EB !important;
    border: 1px solid #ECE7DC !important;
    border-radius: 7px !important;
    color: #4A463E !important;
    font-weight: 600 !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] div.stButton > button:hover,
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] > div.stButton > button:hover {{
    background-color: #EFEAE0 !important;
    border-color: #DFD8CA !important;
    color: {SLATE_TEXT} !important;
  }}
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] > div.stButton > button[kind="primary"] {{
    background-color: {FOREST_GREEN} !important;
    border: 1px solid {FOREST_GREEN} !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
  }}

  /* Full-width balanced Row 3: 3 borderless cream tracks filling the row */
  div[class*="st-key-t2_seg_row"] > div > [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 14px !important;
    width: 100% !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_seg_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"],
  div[class*="st-key-t2_seg_row"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
    flex: 1 1 0 !important;
    width: auto !important;
    min-width: 0 !important;
  }}
  div[class*="st-key-t2_seg_item_"] > div > [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child,
  div[class*="st-key-t2_seg_item_"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {{
    flex: 1 1 auto !important;
    width: auto !important;
    min-width: 0 !important;
  }}
  div[class*="st-key-t2_track_"] {{
    background-color: #F5F2EB !important;
    border: none !important;
    border-radius: 10px !important;
    padding: 3px !important;
    width: 100% !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_track_"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 2px !important;
    width: 100% !important;
  }}
  div[class*="st-key-t2_track_"] [data-testid="column"],
  div[class*="st-key-t2_track_"] [data-testid="stColumn"] {{
    flex: 1 1 0 !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_track_"] div.stButton {{
    width: 100% !important;
  }}
  div[class*="st-key-t2_lvl_"] div.stButton > button,
  div[class*="st-key-t2_meal_"] div.stButton > button,
  div[class*="st-key-t2_match_"] div.stButton > button,
  div[class*="st-key-t2_lvl_"] > div.stButton > button,
  div[class*="st-key-t2_meal_"] > div.stButton > button,
  div[class*="st-key-t2_match_"] > div.stButton > button {{
    width: 100% !important;
    background-color: transparent !important;
    border: none !important;
    color: #5A554C !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    padding: 0.28rem 0.5rem !important;
    min-height: 2.0rem !important;
    border-radius: 8px !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_lvl_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_meal_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_match_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_lvl_"] > div.stButton > button[kind="primary"],
  div[class*="st-key-t2_meal_"] > div.stButton > button[kind="primary"],
  div[class*="st-key-t2_match_"] > div.stButton > button[kind="primary"] {{
    background-color: #FFFFFF !important;
    border: none !important;
    color: {FOREST_GREEN} !important;
    font-weight: 700 !important;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08) !important;
  }}


  /* ======================================================================= */
  /* Tab 2 (v2.2.5) Top Header, Search Icon & Unified Tab 1 Typography Scale */
  /* ======================================================================= */
  .scm-t2-count-badge {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.2rem 0.68rem;
    border-radius: 999px;
    background: #E9F2EC;
    color: {FOREST_GREEN};
    border: none;
    font-size: 13.5px;
    font-weight: 700;
    letter-spacing: -0.01em;
    white-space: nowrap;
  }}

  /* Search box with warm #E2DDD3 border + left magnifying glass SVG */
  div[class*="st-key-exp_search_query"] div[data-baseweb="input"] {{
    background-color: #FFFFFF !important;
    border: 1px solid #E2DDD3 !important;
    border-radius: 10px !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-exp_search_query"] div[data-baseweb="input"]:focus-within {{
    border-color: {FOREST_GREEN} !important;
    box-shadow: 0 0 0 2px rgba(44, 110, 73, 0.12) !important;
  }}
  div[class*="st-key-exp_search_query"] input {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 13.5px !important;
    font-weight: 500 !important;
    color: {SLATE_TEXT} !important;
    padding-left: 36px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='15' height='15' viewBox='0 0 24 24' fill='none' stroke='%238A948D' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cline x1='20' y1='20' x2='16.2' y2='16.2'/%3E%3C/svg%3E") !important;
    background-repeat: no-repeat !important;
    background-position: 12px center !important;
    background-size: 15px 15px !important;
  }}
  div[class*="st-key-exp_search_query"] input::placeholder {{
    color: #8A948D !important;
    font-weight: 500 !important;
  }}

  /* Unified Tab 1 (v2.1.4) Typography Scale across ALL Tab 2 elements */
  div[class*="st-key-t2_filter_card"] .scm-t2-card-title,
  div[class*="st-key-t2_table_card"] .scm-t2-card-title {{
    font-size: 18.5px !important;
    font-weight: 700 !important;
    letter-spacing: -0.015em !important;
  }}
  div[class*="st-key-t2_filter_card"] .scm-t2-card-sub,
  div[class*="st-key-t2_table_card"] .scm-t2-card-sub {{
    font-size: 13.5px !important;
    font-weight: 500 !important;
    color: {MUTED_TEXT} !important;
  }}
  .scm-t2-row-label,
  .scm-t2-seg-inline-lbl {{
    font-size: 13.5px !important;
    font-weight: 700 !important;
    letter-spacing: -0.01em !important;
  }}
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] button,
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_track_"] button {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 13px !important;
    letter-spacing: -0.01em !important;
  }}
  table.scm-t2-table thead th {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    letter-spacing: -0.01em !important;
  }}
  table.scm-t2-table tbody td {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 14px !important;
    letter-spacing: -0.01em !important;
  }}
  table.scm-t2-table td.code {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-variant-numeric: tabular-nums !important;
    font-size: 13px !important;
    font-weight: 500 !important;
  }}
  .scm-seg10-val {{
    font-size: 13.5px !important;
    font-weight: 700 !important;
  }}
  .scm-t2-page-info,
  div[class*="st-key-t2_pg_"] button,
  div[class*="st-key-t2_csv_dl"] button {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 13.5px !important;
  }}
  .scm-detail-box-title {{
    font-size: 14.5px !important;
    font-weight: 700 !important;
    letter-spacing: -0.01em !important;
  }}
  .scm-kv {{
    font-size: 13.5px !important;
    letter-spacing: -0.01em !important;
  }}


  /* ======================================================================= */
  /* Tab 2 (v2.3.0) Table Card Polish (matches image_5d24c0.jpg 1:1)         */
  /* ======================================================================= */
  .scm-t2-inline-sub {{
    font-size: 13.5px;
    font-weight: 500;
    color: {MUTED_TEXT};
    margin-left: 4px;
    white-space: nowrap;
  }}
  table.scm-t2-table tbody tr.scm-t2-row-active,
  div[class*="st-key-t2_table_card"] table.scm-t2-table tbody tr.scm-t2-row-active {{
    background-color: #F8F4EC !important;
  }}
  .scm-seg10-pct {{
    font-size: 12px;
    font-weight: 600;
    color: {MUTED_TEXT};
    font-variant-numeric: tabular-nums;
    min-width: 28px;
    text-align: right;
  }}
  /* Header right buttons: 엑셀 다운로드 & 필터 초기화 */
  div[class*="st-key-t2_hdr_btns"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 8px !important;
    justify-content: flex-end !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_hdr_btns"] [data-testid="column"],
  div[class*="st-key-t2_hdr_btns"] [data-testid="stColumn"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_csv_dl"] button,
  div[class*="st-key-t2_reset_btn"] button {{
    background-color: #FFFFFF !important;
    border: 1px solid #DDD7CB !important;
    border-radius: 8px !important;
    color: {SLATE_TEXT} !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    padding: 0.28rem 0.72rem !important;
    min-height: 2.05rem !important;
    white-space: nowrap !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_csv_dl"] button:hover,
  div[class*="st-key-t2_reset_btn"] button:hover {{
    border-color: {FOREST_GREEN} !important;
    color: {FOREST_GREEN} !important;
    background-color: {SOFT_GREEN_BG} !important;
  }}
  /* Numeric pagination pills */
  div[class*="st-key-t2_pg_bar"] [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-wrap: nowrap !important;
    gap: 4px !important;
    justify-content: center !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_pg_bar"] [data-testid="column"],
  div[class*="st-key-t2_pg_bar"] [data-testid="stColumn"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: max-content !important;
  }}
  div[class*="st-key-t2_pg_"] div.stButton > button,
  div[class*="st-key-t2_pg_"] > div.stButton > button {{
    border: 1px solid transparent !important;
    background-color: transparent !important;
    color: {MUTED_TEXT} !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    min-height: 1.95rem !important;
    min-width: 1.95rem !important;
    padding: 0.15rem 0.48rem !important;
    border-radius: 7px !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_pg_"] div.stButton > button:hover,
  div[class*="st-key-t2_pg_"] > div.stButton > button:hover {{
    background-color: #F4F0E8 !important;
    color: {SLATE_TEXT} !important;
  }}
  div[class*="st-key-t2_pg_"] div.stButton > button[kind="primary"],
  div[class*="st-key-t2_pg_"] > div.stButton > button[kind="primary"] {{
    background-color: #E9F2EC !important;
    color: {FOREST_GREEN} !important;
    border: none !important;
    font-weight: 700 !important;
  }}
  .scm-t2-pg-dots {{
    color: #9BA39D;
    font-size: 13px;
    padding: 0 4px;
    line-height: 1.95rem;
  }}
  .scm-t2-pg-meta {{
    font-size: 12.5px;
    color: {MUTED_TEXT};
    text-align: right;
    white-space: nowrap;
    padding-top: 0.42rem;
  }}
  div[class*="st-key-t2_page_size"] div[data-baseweb="select"] > div {{
    background-color: #FFFFFF !important;
    border: 1px solid #DDD7CB !important;
    border-radius: 8px !important;
    min-height: 2.05rem !important;
    font-size: 13px !important;
  }}


  /* ===== v2.3.2 Tab 2 Micro-Details (1:1 Mockup Match) ===== */

  /* 1. 엑셀 다운로드 / 필터 초기화 버튼 좌측 라인아트 SVG 아이콘 */
  div[class*="st-key-t2_csv_dl"] button,
  div[class*="st-key-t2_reset_btn"] button {{
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 5px !important;
  }}
  div[class*="st-key-t2_csv_dl"] button::before {{
    content: "" !important;
    display: inline-block !important;
    width: 15px !important;
    height: 15px !important;
    margin-right: 2px !important;
    flex-shrink: 0 !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    background-size: 15px 15px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='15' height='15' viewBox='0 0 24 24' fill='none' stroke='%234A463E' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 3v12'/%3E%3Cpath d='m7 10 5 5 5-5'/%3E%3Cpath d='M5 20h14'/%3E%3C/svg%3E") !important;
  }}
  div[class*="st-key-t2_reset_btn"] button::before {{
    content: "" !important;
    display: inline-block !important;
    width: 15px !important;
    height: 15px !important;
    margin-right: 2px !important;
    flex-shrink: 0 !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    background-size: 15px 15px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='15' height='15' viewBox='0 0 24 24' fill='none' stroke='%234A463E' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolygon points='22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3'/%3E%3C/svg%3E") !important;
  }}

  /* 2. 초 / 중 / 고 / 코드 25 솔리드 정사각형 배지 (25x25px) */
  table.scm-t2-table .scm-lv-pill {{
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    min-width: 25px !important;
    height: 25px !important;
    padding: 0 4px !important;
    border-radius: 6px !important;
    border: none !important;
    color: #FFFFFF !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    line-height: 1 !important;
    letter-spacing: -0.01em !important;
  }}
  table.scm-t2-table .scm-lv-el   {{ background: #7C9E82 !important; }}
  table.scm-t2-table .scm-lv-mid  {{ background: #6B847A !important; }}
  table.scm-t2-table .scm-lv-high {{ background: #A47B53 !important; }}
  table.scm-t2-table .scm-lv-etc  {{ background: #8E8A82 !important; width: auto !important; padding: 0 7px !important; font-size: 11px !important; }}

  /* 3. 예산 규모 (미니 바) 10개 정사각형 아웃라인 바 (9x9px) */
  table.scm-t2-table .scm-seg10 {{
    display: inline-flex !important;
    align-items: center !important;
    gap: 3px !important;
    flex-shrink: 0 !important;
  }}
  table.scm-t2-table .scm-seg10-b {{
    box-sizing: border-box !important;
    width: 9px !important;
    height: 9px !important;
    border-radius: 2px !important;
    background: transparent !important;
    border: 1px solid #C8C2B6 !important;
  }}
  table.scm-t2-table .scm-seg10-on {{
    background: #2C6E49 !important;
    border: 1px solid #2C6E49 !important;
  }}
  table.scm-t2-table .scm-seg10-part {{
    border: 1px solid #2C6E49 !important;
  }}
  table.scm-t2-table .scm-seg10-pct {{
    font-size: 12px !important;
    font-weight: 500 !important;
    color: #6A655B !important;
    font-variant-numeric: tabular-nums !important;
    min-width: 30px !important;
    text-align: right !important;
  }}

  /* 4. 테이블·필터 타이포그래피 무게·크기 시안 미세 보정 (Pretendard Variable, 아이콘 보호 유지) */
  table.scm-t2-table thead th {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    letter-spacing: -0.015em !important;
  }}
  table.scm-t2-table tbody td {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 13px !important;
    font-weight: 400 !important;
    letter-spacing: -0.015em !important;
  }}
  table.scm-t2-table td.scm-t2-school-name {{
    font-weight: 600 !important;
    font-size: 13px !important;
    color: {SLATE_TEXT} !important;
  }}
  table.scm-t2-table td.scm-t2-budget-amt {{
    font-weight: 500 !important;
    font-size: 13px !important;
    color: {SLATE_TEXT} !important;
  }}
  table.scm-t2-table td.code {{
    font-size: 12.5px !important;
    font-weight: 400 !important;
    letter-spacing: -0.01em !important;
  }}
  table.scm-t2-table .scm-pill {{
    font-weight: 500 !important;
    font-size: 11.5px !important;
    letter-spacing: -0.01em !important;
    padding: 0.2rem 0.62rem !important;
  }}
  div[class*="st-key-t2_filter_card"] .scm-t2-row-label {{
    font-weight: 500 !important;
    font-size: 13px !important;
    letter-spacing: -0.015em !important;
  }}
  div[class*="st-key-t2_csv_dl"] button,
  div[class*="st-key-t2_reset_btn"] button {{
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    letter-spacing: -0.015em !important;
  }}


  /* ===== v2.3.3 Topbar lock + Tab 2 mini-bar spacing + Pagination dots align ===== */

  /* 1. 상단 글로벌 헤더 v2.1.4 원본 스케일 명시 고정 (타 섹션 CSS 간섭 방지) */
  .scm-topbar .scm-brand-title {{
    font-size: 26px !important;
    font-weight: 800 !important;
    line-height: 1.2 !important;
    letter-spacing: -0.025em !important;
  }}
  .scm-topbar .scm-version-pill {{
    font-size: 13.5px !important;
    font-weight: 700 !important;
  }}
  .scm-topbar .scm-cream-badge {{
    font-size: 14px !important;
    font-weight: 600 !important;
  }}
  .scm-topbar .scm-top-meta {{
    font-size: 14px !important;
    font-weight: 500 !important;
  }}

  /* 2. 예산 규모 (미니 바) 좌측 넘침 방지 & 2025 결산액과 넉넉한 여백 확보 */
  table.scm-t2-table th.scm-t2-budget-hdr,
  table.scm-t2-table td.scm-t2-budget-amt {{
    padding-right: 14px !important;
    white-space: nowrap !important;
  }}
  table.scm-t2-table th.scm-t2-bar-hdr,
  table.scm-t2-table td.scm-t2-bar-cell {{
    padding-left: 14px !important;
    padding-right: 10px !important;
    min-width: 186px !important;
    text-align: left !important;
    white-space: nowrap !important;
    overflow: hidden !important;
  }}
  table.scm-t2-table td.scm-t2-bar-cell .scm-seg10-wrap {{
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    gap: 7px !important;
    width: 100% !important;
    margin: 0 !important;
    white-space: nowrap !important;
  }}
  table.scm-t2-table td.scm-t2-bar-cell .scm-seg10-pct {{
    margin-left: 0 !important;
    text-align: right !important;
    min-width: 30px !important;
  }}

  /* 3. 하단 페이지네이션 '...' 수직 중앙 정렬 보정 */
  div[class*="st-key-t2_pg_bar"] [data-testid="stMarkdownContainer"],
  div[class*="st-key-t2_pg_bar"] [data-testid="stMarkdownContainer"] p {{
    margin: 0 !important;
    padding: 0 !important;
    line-height: 1 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
  }}
  .scm-t2-pg-dots {{
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    width: 100% !important;
    height: 1.95rem !important;
    line-height: 1 !important;
    padding: 0 4px !important;
    margin: 0 !important;
    transform: translateY(-2px);
  }}


  /* ===== v2.3.4 36px Topbar Title + Full-Row Clickable Tab 2 Table ===== */

  /* 1. 상단 글로벌 헤더 타이틀 -> KPI 숫자(36px)와 동일 크기 + 비례 균형 */
  .scm-topbar {{
    padding: 0.95rem 1.6rem !important;
    flex-wrap: nowrap !important;
  }}
  .scm-topbar .scm-brand {{
    gap: 0.9rem !important;
    flex-wrap: nowrap !important;
    min-width: 0 !important;
  }}
  .scm-topbar .scm-brand-title {{
    font-size: 36px !important;
    font-weight: 800 !important;
    line-height: 1.15 !important;
    letter-spacing: -0.028em !important;
    white-space: nowrap !important;
  }}
  .scm-topbar .scm-version-pill {{
    font-size: 14px !important;
    font-weight: 700 !important;
    padding: 0.28rem 0.82rem !important;
    white-space: nowrap !important;
  }}
  .scm-topbar .scm-cream-badge {{
    font-size: 14.5px !important;
    font-weight: 600 !important;
    padding: 0.36rem 0.92rem !important;
    white-space: nowrap !important;
  }}
  .scm-topbar .scm-top-meta {{
    font-size: 14.5px !important;
    font-weight: 500 !important;
    white-space: nowrap !important;
  }}

  /* 2. 탭 2 행 전체 클릭 오버레이 (11컬럼 v2.3.3 스타일 100% 보존) */
  div[class*="st-key-t2_rows_wrap"] [data-testid="stVerticalBlock"],
  div[class*="st-key-t2_rows_wrap"] > div {{
    gap: 0 !important;
  }}
  .scm-t2-hdr-wrap,
  .scm-t2-row-wrap {{
    margin: 0 !important;
    padding: 0 !important;
    border: none !important;
    border-radius: 0 !important;
    box-shadow: none !important;
    background: transparent !important;
  }}
  table.scm-t2-hdr-only {{
    margin: 0 !important;
    border-bottom: 1px solid #E5E0D5 !important;
  }}
  table.scm-t2-row-only {{
    margin: 0 !important;
  }}
  table.scm-t2-row-only tbody td {{
    border-bottom: 1px solid #EFEAE0 !important;
  }}
  div[class*="st-key-t2_row_"] {{
    position: relative !important;
    margin: 0 !important;
    padding: 0 !important;
    gap: 0 !important;
  }}
  div[class*="st-key-t2_row_"] [data-testid="stMarkdownContainer"],
  div[class*="st-key-t2_row_"] [data-testid="stMarkdownContainer"] > div {{
    margin: 0 !important;
    padding: 0 !important;
  }}
  div[class*="st-key-t2_row_"] [data-testid="stVerticalBlock"] {{
    gap: 0 !important;
    position: relative !important;
  }}
  div[class*="st-key-t2_row_"] [data-testid="element-container"]:has(button) {{
    position: absolute !important;
    inset: 0 !important;
    width: 100% !important;
    height: 100% !important;
    margin: 0 !important;
    padding: 0 !important;
    z-index: 5 !important;
  }}
  div[class*="st-key-t2_row_btn_"],
  div[class*="st-key-t2_row_btn_"] div.stButton,
  div[class*="st-key-t2_row_btn_"] div.stButton > button {{
    position: absolute !important;
    inset: 0 !important;
    width: 100% !important;
    height: 100% !important;
    min-height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    opacity: 0 !important;
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
    cursor: pointer !important;
    z-index: 5 !important;
  }}
  div[class*="st-key-t2_row_"]:hover table.scm-t2-row-only tbody tr {{
    background-color: #FBF6EE !important;
    cursor: pointer !important;
  }}
  table.scm-t2-row-only tbody tr.scm-t2-row-active,
  div[class*="st-key-t2_row_"] table.scm-t2-row-only tbody tr.scm-t2-row-active {{
    background-color: #F7F1E7 !important;
  }}
  div[class*="st-key-t2_rows_wrap"] > [data-testid="stVerticalBlock"] > [data-testid="stVerticalBlockBorderWrapper"]:last-child table.scm-t2-row-only tbody td {{
    border-bottom: none !important;
  }}


  /* ===== v2.3.5 Zero-Gap Table Rows + 1:1 Single-Card Detail Drilldown ===== */

  /* 1. 탐색 목록 행 사이 Streamlit 기본 gap 완전 제거 (1px 헤어라인만 유지) */
  div[class*="st-key-t2_table_card"] [data-testid="stVerticalBlock"],
  div[class*="st-key-t2_rows_wrap"],
  div[class*="st-key-t2_rows_wrap"] [data-testid="stVerticalBlock"],
  div[class*="st-key-t2_rows_wrap"] [data-testid="stVerticalBlockBorderWrapper"],
  div[class*="st-key-t2_rows_wrap"] [data-testid="stElementContainer"],
  div[class*="st-key-t2_rows_wrap"] [data-testid="element-container"],
  div[class*="st-key-t2_row_"],
  div[class*="st-key-t2_row_"] [data-testid="stVerticalBlock"],
  div[class*="st-key-t2_row_"] [data-testid="stElementContainer"],
  div[class*="st-key-t2_row_"] [data-testid="element-container"],
  div[class*="st-key-t2_row_"] [data-testid="stMarkdownContainer"] {{
    gap: 0 !important;
    row-gap: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
  }}
  div[class*="st-key-t2_rows_wrap"] {{
    margin-top: -1px !important;
  }}
  div[class*="st-key-t2_row_"] [data-testid="stElementContainer"]:has(button),
  div[class*="st-key-t2_row_"] [data-testid="element-container"]:has(button) {{
    position: absolute !important;
    inset: 0 !important;
    height: 100% !important;
    min-height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    z-index: 5 !important;
  }}
  div[class*="st-key-t2_row_btn_"] {{
    position: absolute !important;
    inset: 0 !important;
    height: 100% !important;
    min-height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
  }}
  table.scm-t2-hdr-only {{
    display: table !important;
    margin-bottom: 0 !important;
  }}
  table.scm-t2-row-only {{
    display: table !important;
    margin: 0 !important;
  }}
  div[class*="st-key-t2_row_"] table.scm-t2-row-only tbody td {{
    padding-top: 8px !important;
    padding-bottom: 8px !important;
    border-bottom: 1px solid #EFECE5 !important;
  }}
  div[class*="st-key-t2_rows_wrap"] > div > div:last-child table.scm-t2-row-only tbody td {{
    border-bottom: none !important;
  }}

  /* 2. 하단 상세 드릴다운 단일 화이트 카드 (시안 image_7974c4.jpg 1:1) */
  .scm-d2-card {{
    background: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-radius: 14px !important;
    padding: 1.05rem 1.35rem 1.2rem 1.35rem !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04) !important;
    margin-top: 0.75rem !important;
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
    font-size: 16.5px;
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
    font-size: 11.5px;
    font-weight: 500;
  }}
  .scm-d2-grid {{
    display: grid;
    grid-template-columns: 1fr 1.15fr 1fr;
    gap: 0;
  }}
  .scm-d2-col {{
    padding: 0 1.1rem;
  }}
  .scm-d2-col:first-child {{
    padding-left: 0;
  }}
  .scm-d2-col:last-child {{
    padding-right: 0;
  }}
  .scm-d2-col-mid {{
    border-left: 1px solid #EFECE5;
    border-right: 1px solid #EFECE5;
  }}
  .scm-d2-col-title {{
    font-size: 13.5px;
    font-weight: 700;
    color: {SLATE_TEXT};
    margin-bottom: 0.68rem;
    letter-spacing: -0.015em;
  }}
  .scm-d2-chips {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }}
  .scm-d2-chip {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    background: #F6F3EC;
    border-radius: 6px;
    padding: 8px 10px;
    min-width: 0;
  }}
  .scm-d2-ck {{
    font-size: 11.5px;
    font-weight: 500;
    color: #777268;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .scm-d2-cv {{
    font-size: 12px;
    font-weight: 600;
    color: {SLATE_TEXT};
    text-align: right;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .scm-d2-mode-pill {{
    display: inline-flex;
    align-items: center;
    padding: 1px 7px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
  }}
  .scm-d2-mode-green {{ background: #E3F0E6; color: #2C6E49; }}
  .scm-d2-mode-amber {{ background: #F5ECD9; color: #8A5B0A; }}
  .scm-d2-mode-gray  {{ background: #EAE6DE; color: #5C5850; }}

  /* 중앙 스택 바 (높이 48px, 2줄 라벨) */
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
  .scm-d2-seg-top {{
    font-size: 12px;
    font-weight: 700;
    white-space: nowrap;
  }}
  .scm-d2-seg-sub {{
    font-size: 10.5px;
    font-weight: 500;
    opacity: 0.94;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }}
  .scm-d2-legend-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 14px;
  }}
  .scm-d2-leg {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    font-size: 12px;
  }}
  .scm-d2-leg-k {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    color: #5F5B53;
    font-weight: 500;
    white-space: nowrap;
  }}
  .scm-d2-leg-v {{
    color: {SLATE_TEXT};
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}


  /* ===== v2.3.6 Detail Card Polish + Balanced 36px Header Icons ===== */

  /* 1. 상단 헤더 36px 타이틀 대비 아이콘 균형 보정 */
  .scm-topbar .scm-brand-icon img {{
    width: 58px !important;
    height: 58px !important;
  }}
  .scm-topbar .scm-bell-wrap img {{
    width: 34px !important;
    height: 34px !important;
  }}
  .scm-topbar .scm-cream-badge img {{
    width: 20px !important;
    height: 20px !important;
  }}

  /* 2. 3컬럼 비율 확장: 중앙 2025 결산 재원 내역 1.4fr 확보 */
  .scm-d2-grid {{
    grid-template-columns: 1fr 1.4fr 1fr !important;
  }}

  /* 3. 좌/우측 #F6F3EC 칩 내부 좌측 정렬 흐름 (항목명: 값) */
  .scm-d2-chip {{
    justify-content: flex-start !important;
    gap: 5px !important;
    padding: 8px 10px !important;
  }}
  .scm-d2-ck {{
    color: #6E695F !important;
    font-size: 12px !important;
    font-weight: 500 !important;
    white-space: nowrap !important;
    flex-shrink: 0 !important;
  }}
  .scm-d2-cv {{
    color: #1F2420 !important;
    font-size: 12px !important;
    font-weight: 600 !important;
    text-align: left !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
  }}

  /* 4. 운영 형태 직영/위탁 솔리드 필 배지 (시안 1:1) */
  .scm-d2-mode-green {{
    background: #6E9476 !important;
    color: #FFFFFF !important;
    padding: 2px 8px !important;
    font-weight: 600 !important;
  }}
  .scm-d2-mode-amber {{
    background: #A47B53 !important;
    color: #FFFFFF !important;
    padding: 2px 8px !important;
    font-weight: 600 !important;
  }}

  /* 5. 중앙 스택 바 잘림 0% + 2x2 범례 충돌 0% */
  .scm-d2-seg {{
    overflow: hidden !important;
    white-space: nowrap !important;
    text-overflow: clip !important;
  }}
  .scm-d2-legend-grid {{
    column-gap: 18px !important;
    row-gap: 8px !important;
  }}
  .scm-d2-leg {{
    font-size: 12px !important;
    flex-wrap: nowrap !important;
    min-width: 0 !important;
  }}
  .scm-d2-leg-k,
  .scm-d2-leg-v {{
    font-size: 12px !important;
    white-space: nowrap !important;
    font-variant-numeric: tabular-nums !important;
  }}


  /* ===== v2.3.7 Tab 2 Typography 4-Tier Unification (20 / 15 / 14 / 13px) ===== */

  /* 1단계 · 카드 제목 (20px / 700) */
  div[class*="st-key-t2_filter_card"] .scm-t2-card-title,
  div[class*="st-key-t2_table_card"] .scm-t2-card-title,
  .scm-d2-title {{
    font-size: 20px !important;
    font-weight: 700 !important;
    letter-spacing: -0.02em !important;
  }}

  /* 2단계 · 소제목 · 라벨 · 테이블 헤더 (15px / 700) */
  .scm-d2-col-title,
  div[class*="st-key-t2_filter_card"] .scm-t2-row-label,
  div[class*="st-key-t2_filter_card"] .scm-t2-seg-inline-lbl,
  table.scm-t2-table thead th {{
    font-size: 15px !important;
    font-weight: 700 !important;
    letter-spacing: -0.015em !important;
    white-space: nowrap !important;
  }}

  /* 3단계 · 본문 · 칩 · 버튼 · 범례 (14px) */
  .scm-t2-count-badge {{
    font-size: 14px !important;
    font-weight: 700 !important;
  }}
  div[class*="st-key-t2_filter_card"] .scm-t2-card-sub,
  div[class*="st-key-t2_table_card"] .scm-t2-inline-sub {{
    font-size: 14px !important;
    font-weight: 500 !important;
  }}
  div[class*="st-key-exp_search_query"] input,
  div[class*="st-key-exp_search_query"] input::placeholder {{
    font-size: 14px !important;
  }}
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] div.stButton > button,
  div[class*="st-key-t2_filter_card"] div[class*="st-key-t2_sido_"] > div.stButton > button,
  div[class*="st-key-t2_lvl_"] div.stButton > button,
  div[class*="st-key-t2_meal_"] div.stButton > button,
  div[class*="st-key-t2_match_"] div.stButton > button {{
    font-size: 14px !important;
  }}
  div[class*="st-key-t2_csv_dl"] button,
  div[class*="st-key-t2_reset_btn"] button {{
    font-size: 14px !important;
    font-weight: 500 !important;
  }}
  table.scm-t2-table tbody td,
  table.scm-t2-table td.code {{
    font-size: 14px !important;
  }}
  table.scm-t2-table td.scm-t2-school-name,
  table.scm-t2-table td.scm-t2-budget-amt {{
    font-size: 14px !important;
    font-weight: 600 !important;
  }}
  div[class*="st-key-t2_pg_"] div.stButton > button,
  div[class*="st-key-t2_pg_"] > div.stButton > button,
  .scm-t2-pg-dots,
  .scm-t2-pg-meta,
  div[class*="st-key-t2_page_size"] div[data-baseweb="select"] > div {{
    font-size: 14px !important;
  }}
  .scm-d2-ck {{
    font-size: 14px !important;
    font-weight: 500 !important;
  }}
  .scm-d2-cv {{
    font-size: 14px !important;
    font-weight: 600 !important;
    overflow: visible !important;
    text-overflow: clip !important;
  }}
  .scm-d2-leg,
  .scm-d2-leg-k,
  .scm-d2-leg-v {{
    font-size: 14px !important;
  }}
  .scm-d2-leg-k {{
    font-weight: 500 !important;
  }}
  .scm-d2-leg-v {{
    font-weight: 600 !important;
  }}

  /* 4단계 · 작은 배지 · 보조 수치 (13px) */
  table.scm-t2-table .scm-lv-pill {{
    font-size: 13px !important;
    font-weight: 600 !important;
  }}
  table.scm-t2-table .scm-lv-etc {{
    font-size: 11.5px !important;
    font-weight: 600 !important;
  }}
  table.scm-t2-table .scm-pill,
  .scm-d2-head-r .scm-pill {{
    font-size: 13px !important;
    font-weight: 600 !important;
    padding: 0.22rem 0.68rem !important;
  }}
  .scm-d2-soft-tag {{
    font-size: 13px !important;
    font-weight: 500 !important;
  }}
  .scm-d2-mode-pill {{
    font-size: 13px !important;
    font-weight: 600 !important;
  }}
  .scm-d2-mode-soft-gray {{
    background: #E8E5DE !important;
    color: #5E5A52 !important;
    padding: 2px 9px !important;
  }}
  table.scm-t2-table .scm-seg10-pct {{
    font-size: 13px !important;
    font-weight: 500 !important;
    min-width: 34px !important;
  }}
  /* 스택 바 내부 텍스트 (넘침 방지 전용) */
  .scm-d2-seg-top {{
    font-size: 12.5px !important;
    font-weight: 700 !important;
  }}
  .scm-d2-seg-sub {{
    font-size: 11.5px !important;
    font-weight: 500 !important;
  }}

  /* 14px/15px 확대 대응: 미니 바(8x8px, gap 2.5px) + 184px 컬럼 폭 여유 확보 */
  table.scm-t2-table th.scm-t2-bar-hdr,
  table.scm-t2-table td.scm-t2-bar-cell {{
    min-width: 184px !important;
    padding-left: 14px !important;
    padding-right: 10px !important;
  }}
  table.scm-t2-table .scm-seg10 {{
    gap: 2.5px !important;
  }}
  table.scm-t2-table .scm-seg10-b {{
    width: 8px !important;
    height: 8px !important;
  }}
  table.scm-t2-table td.scm-t2-bar-cell .scm-seg10-wrap {{
    gap: 6px !important;
  }}

  /* 상세 카드 6+6 칩 14px 여유 폭 확보 */
  .scm-d2-grid {{
    grid-template-columns: 1fr 1.32fr 1.08fr !important;
  }}
  .scm-d2-chip {{
    padding: 7px 10px !important;
    gap: 5px !important;
    flex-wrap: nowrap !important;
    overflow: hidden !important;
  }}
  .scm-d2-legend-grid {{
    column-gap: 16px !important;
    row-gap: 8px !important;
  }}


  /* ===== v2.3.8 Overflow Fixes (Legend + 조리원 Chip) & Fragment Layout ===== */

  /* 1. 중앙 결산 재원 내역 3컬럼 비율 0.94fr 1.48fr 1.12fr + 1줄 축약 범례 여유 폭 확보 */
  .scm-d2-grid {{
    grid-template-columns: 0.94fr 1.48fr 1.12fr !important;
  }}
  .scm-d2-legend-grid {{
    column-gap: 16px !important;
    row-gap: 8px !important;
  }}
  .scm-d2-leg,
  .scm-d2-leg-k,
  .scm-d2-leg-v {{
    font-size: 13.5px !important;
    white-space: nowrap !important;
    font-variant-numeric: tabular-nums !important;
  }}
  .scm-d2-chip {{
    min-width: 0 !important;
  }}
  .scm-d2-ck,
  .scm-d2-cv {{
    font-size: 14px !important;
    white-space: nowrap !important;
  }}

  /* 2. @st.fragment 내부 상세 카드가 테이블 카드 안에서 시각적으로 분리된 흰색 카드처럼 보이도록 정리 */
  div[class*="st-key-t2_table_card"] .scm-d2-card {{
    margin-top: 0.95rem !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04) !important;
    border: 1px solid #E5E0D5 !important;
    border-radius: 14px !important;
  }}


  /* ===== v2.3.9 Layout Recovery: Separate Detail Card, Balanced 1.06/1.38/1.06 Grid, PG Spacing ===== */

  /* 1. 목록 카드 헤더(프래그먼트 밖) + 본문/페이지네이션(프래그먼트 안) 이음새 없는 단일 화이트 카드 */
  div[class*="st-key-t2_table_card_hdr"] {{
    background-color: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-bottom: none !important;
    border-radius: 14px 14px 0 0 !important;
    padding: 1.05rem 1.35rem 0 1.35rem !important;
    margin: 0 !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.03) !important;
  }}
  div[class*="st-key-t2_table_body_box"] {{
    background-color: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-top: none !important;
    border-radius: 0 0 14px 14px !important;
    padding: 0 1.35rem 1.0rem 1.35rem !important;
    margin: -1rem 0 0 0 !important;
    box-shadow: 0 4px 12px rgba(40, 36, 28, 0.04) !important;
  }}
  div[class*="st-key-t2_table_body_box"] [data-testid="stVerticalBlock"],
  div[class*="st-key-t2_table_body_box"] [data-testid="stVerticalBlockBorderWrapper"] {{
    gap: 0 !important;
    row-gap: 0 !important;
  }}
  div[class*="st-key-t2_table_body_box"] .scm-table-wrap,
  div[class*="st-key-t2_table_body_box"] table.scm-t2-table,
  div[class*="st-key-t2_table_body_box"] table.scm-t2-table tbody tr {{
    background-color: #FFFFFF !important;
  }}
  div[class*="st-key-t2_table_body_box"] .scm-d2-card {{
    /* safety: detail card is rendered outside body_box */
  }}

  /* 하단 상세 카드는 목록 카드 바깥에 독립된 화이트 카드로 표시 */
  .scm-d2-card {{
    margin-top: 16px !important;
    background-color: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-radius: 14px !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04) !important;
  }}

  /* 2. 페이지네이션 바 상단 여백 및 1px 구분선 복구 */
  div[class*="st-key-t2_pg_section"] {{
    margin-top: 10px !important;
    padding-top: 12px !important;
    border-top: 1px solid #EFECE5 !important;
  }}

  /* 3. 좌측 공시코드/데이터 기준 잘림 제거: 1.06fr 1.38fr 1.06fr 균형 비율 */
  .scm-d2-grid {{
    grid-template-columns: 1.06fr 1.38fr 1.06fr !important;
  }}
  .scm-d2-chips {{
    column-gap: 7px !important;
    row-gap: 8px !important;
  }}
  .scm-d2-chip {{
    padding: 8px 9px !important;
    gap: 5px !important;
    min-width: 0 !important;
  }}
  .scm-d2-ck,
  .scm-d2-cv {{
    font-size: 13.5px !important;
    white-space: nowrap !important;
  }}
  .scm-d2-legend-grid {{
    column-gap: 14px !important;
    row-gap: 8px !important;
  }}
  .scm-d2-leg,
  .scm-d2-leg-k,
  .scm-d2-leg-v {{
    font-size: 13px !important;
    white-space: nowrap !important;
    font-variant-numeric: tabular-nums !important;
  }}

  /* ===== v2.3.10 Instant Iframe Table + Detail Card + Fixed 10 Rows ===== */

  /* t2_table_body_box becomes a transparent zero-padding host so the iframe paints
     the table card bottom (seamless with t2_table_card_hdr) + 16px #F7F3EC gap + standalone scm-d2-card */
  div[class*="st-key-t2_table_body_box"] {{
    background: transparent !important;
    border: none !important;
    border-radius: 0 !important;
    padding: 0 !important;
    margin: -1rem 0 0 0 !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_table_body_box"] iframe {{
    display: block !important;
    width: 100% !important;
    border: none !important;
    margin: 0 !important;
  }}
  div[class*="st-key-t2_table_body_box"] [data-testid="stVerticalBlock"] {{
    gap: 0 !important;
    row-gap: 0 !important;
  }}
  div[class*="st-key-t2_empty_box"] {{
    background: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-top: none !important;
    border-radius: 0 0 14px 14px !important;
    padding: 1rem 1.35rem 1.2rem 1.35rem !important;
    box-shadow: 0 4px 12px rgba(40, 36, 28, 0.04) !important;
  }}

  /* Pagination bar as a clean standalone white strip right below detail card */
  div[class*="st-key-t2_pg_section"] {{
    margin-top: 12px !important;
    padding: 10px 18px !important;
    background: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 8px rgba(40, 36, 28, 0.03) !important;
  }}
  div[class*="st-key-t2_pg_section"] .scm-t2-pg-meta {{
    display: flex !important;
    align-items: center !important;
    justify-content: flex-end !important;
    height: 100% !important;
    min-height: 36px !important;
    white-space: nowrap !important;
    font-size: 14px !important;
    color: #5E5A52 !important;
  }}
  div[class*="st-key-t2_pg_section"] .scm-t2-pg-dots {{
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    min-height: 36px !important;
    line-height: 1 !important;
    font-size: 14px !important;
  }}

  /* ===== v2.4.0 Full Client-Side Tab 2 SPA Host ===== */
  div[class*="st-key-t2_spa_host"] {{
    background: transparent !important;
    border: none !important;
    padding: 0 !important;
    margin: 0 !important;
  }}
  div[class*="st-key-t2_spa_host"] iframe {{
    display: block !important;
    width: 100% !important;
    border: none !important;
    margin: 0 !important;
  }}

  /* ===== v2.4.1 Safe Native Streamlit Recovery + Crisp Table Border + Fixed 10 Rows ===== */

  /* Restore seamless white table card bottom (v2.3.9 layout) */
  div[class*="st-key-t2_table_body_box"] {{
    background-color: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-top: none !important;
    border-radius: 0 0 14px 14px !important;
    padding: 0 1.35rem 1.0rem 1.35rem !important;
    margin: -1rem 0 0 0 !important;
    box-shadow: 0 4px 12px rgba(40, 36, 28, 0.04) !important;
  }}

  /* 4-sided rounded outer border wrapping header + rows (fixes clipped bottom border) */
  div[class*="st-key-t2_table_border_box"] {{
    margin-top: 12px !important;
    border: 1px solid #E5DFD3 !important;
    border-radius: 10px !important;
    overflow: hidden !important;
    background: #FFFFFF !important;
    box-sizing: border-box !important;
  }}
  div[class*="st-key-t2_table_border_box"] .scm-table-wrap {{
    border: none !important;
    border-radius: 0 !important;
    margin: 0 !important;
  }}
  div[class*="st-key-t2_table_border_box"] div[class*="st-key-t2_row_"]:last-child table.scm-t2-table tbody td {{
    border-bottom: none !important;
  }}

  /* Pagination bar inside white card with top spacing & divider */
  div[class*="st-key-t2_pg_section"] {{
    margin-top: 10px !important;
    padding-top: 12px !important;
    padding-left: 0 !important;
    padding-right: 0 !important;
    padding-bottom: 0 !important;
    border: none !important;
    border-top: 1px solid #EFECE5 !important;
    border-radius: 0 !important;
    background: transparent !important;
    box-shadow: none !important;
  }}

  /* Lazy Excel prepare button matches t2_csv_dl button styling */
  div[class*="st-key-t2_xl_prepare"] button {{
    background: #FFFFFF !important;
    border: 1px solid #DDD6CA !important;
    border-radius: 8px !important;
    color: {SLATE_TEXT} !important;
    font-size: 14px !important;
    font-weight: 500 !important;
    padding: 0 13px !important;
    height: 36px !important;
    min-height: 36px !important;
    white-space: nowrap !important;
  }}
  div[class*="st-key-t2_xl_prepare"] button:hover {{
    background: #FAF6EE !important;
    border-color: #C7BFB0 !important;
  }}

  /* ===== v2.4.2 Crisp Single 4-Sided Outer Table Border (Zero Corner Poke / Double Line) ===== */
  div[class*="st-key-t2_table_border_box"] {{
    border: 1px solid #E5DFD3 !important;
    border-radius: 10px !important;
    overflow: hidden !important;
    background: #FFFFFF !important;
    box-sizing: border-box !important;
    padding: 0 !important;
    margin-top: 12px !important;
  }}
  div[class*="st-key-t2_table_border_box"] .scm-table-wrap,
  div[class*="st-key-t2_table_border_box"] .scm-t2-hdr-wrap,
  div[class*="st-key-t2_table_border_box"] .scm-t2-row-wrap {{
    border: none !important;
    border-radius: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_table_border_box"] table.scm-t2-table {{
    width: 100% !important;
    margin: 0 !important;
    border: none !important;
    border-top: none !important;
    border-left: none !important;
    border-right: none !important;
    border-bottom: none !important;
    border-collapse: collapse !important;
    table-layout: fixed !important;
    box-sizing: border-box !important;
  }}
  div[class*="st-key-t2_table_border_box"] table.scm-t2-table thead th {{
    border-top: none !important;
    border-left: none !important;
    border-right: 1px solid #EFECE5 !important;
    border-bottom: 1px solid #E5DFD3 !important;
  }}
  div[class*="st-key-t2_table_border_box"] table.scm-t2-table thead th:first-child {{
    border-top-left-radius: 9px !important;
  }}
  div[class*="st-key-t2_table_border_box"] table.scm-t2-table thead th:last-child {{
    border-right: none !important;
    border-top-right-radius: 9px !important;
  }}
  div[class*="st-key-t2_table_border_box"] table.scm-t2-table tbody td {{
    border-top: none !important;
    border-left: none !important;
    border-right: 1px solid #EFECE5 !important;
    border-bottom: 1px solid #EFECE5 !important;
  }}
  div[class*="st-key-t2_table_border_box"] table.scm-t2-table tbody td:last-child {{
    border-right: none !important;
  }}
  div[class*="st-key-t2_table_border_box"] div[class*="st-key-t2_row_"]:last-child table.scm-t2-table tbody td {{
    border-bottom: none !important;
  }}
  div[class*="st-key-t2_table_border_box"] div[class*="st-key-t2_row_"]:last-child table.scm-t2-table tbody td:first-child {{
    border-bottom-left-radius: 9px !important;
  }}
  div[class*="st-key-t2_table_border_box"] div[class*="st-key-t2_row_"]:last-child table.scm-t2-table tbody td:last-child {{
    border-bottom-right-radius: 9px !important;
  }}

  /* ===== v2.4.3 Fast-10 Lightweight Iframe Host + Crisp Standalone Pagination Bar ===== */
  div[class*="st-key-t2_table_body_box"] {{
    background: transparent !important;
    border: none !important;
    border-radius: 0 !important;
    padding: 0 !important;
    margin: -1rem 0 0 0 !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_table_body_box"] iframe {{
    display: block !important;
    width: 100% !important;
    border: none !important;
    margin: 0 !important;
  }}
  div[class*="st-key-t2_pg_section"] {{
    margin-top: 10px !important;
    padding: 12px 18px !important;
    background: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-top: 1px solid #EFECE5 !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 8px rgba(40, 36, 28, 0.03) !important;
  }}
  div[class*="st-key-t2_pg_section"] .scm-t2-pg-meta {{
    display: flex !important;
    align-items: center !important;
    justify-content: flex-end !important;
    min-height: 36px !important;
    white-space: nowrap !important;
  }}

  /* ===== v2.4.4 Unclippable Pagination Visibility Fix (Zero Height/Overflow Clip) ===== */
  div[class*="st-key-t2_table_card_hdr"],
  div[class*="st-key-t2_table_body_box"],
  div[class*="st-key-t2_pg_section"] {{
    height: auto !important;
    max-height: none !important;
    overflow: visible !important;
  }}
  div[class*="st-key-t2_table_body_box"] [data-testid="stVerticalBlock"],
  div[class*="st-key-t2_table_body_box"] [data-testid="stCustomComponentV1"] {{
    height: auto !important;
    max-height: none !important;
    overflow: visible !important;
  }}
  div[class*="st-key-t2_pg_section"] {{
    display: block !important;
    opacity: 1 !important;
    position: relative !important;
    z-index: 2 !important;
    margin-top: 8px !important;
    margin-bottom: 10px !important;
    padding: 12px 18px !important;
    background: #FFFFFF !important;
    border: 1px solid #E5DFD3 !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 8px rgba(40, 36, 28, 0.03) !important;
  }}
  div[class*="st-key-t2_pg_section"] .scm-t2-pg-dots {{
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    min-height: 36px !important;
    line-height: 1 !important;
  }}
  div[class*="st-key-t2_pg_section"] .scm-t2-pg-meta {{
    display: flex !important;
    align-items: center !important;
    justify-content: flex-end !important;
    min-height: 36px !important;
    white-space: nowrap !important;
  }}

  /* ===== v2.4.5 Seamless White List Card (Header -> Table Iframe -> Pagination) + Standalone Detail Iframe ===== */
  div[class*="st-key-t2_table_body_box"] {{
    background: #FFFFFF !important;
    border-left: 1px solid #E5E0D5 !important;
    border-right: 1px solid #E5E0D5 !important;
    border-top: none !important;
    border-bottom: none !important;
    border-radius: 0 !important;
    padding: 0 !important;
    margin: -1rem 0 0 0 !important;
    box-shadow: none !important;
  }}
  div[class*="st-key-t2_table_body_box"] iframe {{
    display: block !important;
    width: 100% !important;
    border: none !important;
    margin: 0 !important;
  }}
  div[class*="st-key-t2_pg_section"] {{
    display: block !important;
    opacity: 1 !important;
    position: relative !important;
    z-index: 2 !important;
    margin: -1rem 0 0 0 !important;
    padding: 12px 1.35rem 14px 1.35rem !important;
    background: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-top: 1px solid #EFECE5 !important;
    border-radius: 0 0 14px 14px !important;
    box-shadow: 0 4px 12px rgba(40, 36, 28, 0.04) !important;
  }}
  div[class*="st-key-t2_detail_box"] {{
    background: transparent !important;
    border: none !important;
    padding: 0 !important;
    margin: 16px 0 0 0 !important;
    height: auto !important;
    max-height: none !important;
    overflow: visible !important;
  }}
  div[class*="st-key-t2_detail_box"] iframe {{
    display: block !important;
    width: 100% !important;
    border: none !important;
    margin: 0 !important;
  }}

  /* Choseong quick-jump compact chip bar (전체 · ㄱ~ㅎ) */
  div[class*="st-key-t2_cho_bar"] {{
    margin: 0 0 2px 0 !important;
    padding: 0 !important;
  }}
  div[class*="st-key-t2_cho_bar"] [data-testid="stHorizontalBlock"] {{
    gap: 4px !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_cho_bar"] [data-testid="column"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
  }}
  div[class*="st-key-t2_cho_"] button {{
    min-height: 27px !important;
    height: 27px !important;
    padding: 0 9px !important;
    border-radius: 6px !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    background: #F6F2EB !important;
    border: 1px solid #E5DFD3 !important;
    color: #4B463F !important;
    white-space: nowrap !important;
  }}
  div[class*="st-key-t2_cho_"] button:hover {{
    background: #ECE7DC !important;
    border-color: #C7C0B3 !important;
  }}
  div[class*="st-key-t2_cho_"] button[kind="primary"] {{
    background: #2C6E49 !important;
    border-color: #2C6E49 !important;
    color: #FFFFFF !important;
    font-weight: 600 !important;
  }}

  /* Direct page jump numeric input + 이동 button */
  div[class*="st-key-t2_pg_jump_wrap"] [data-testid="stHorizontalBlock"] {{
    gap: 4px !important;
    align-items: center !important;
  }}
  div[class*="st-key-t2_pg_jump_num"] input {{
    height: 32px !important;
    min-height: 32px !important;
    padding: 0 6px !important;
    text-align: center !important;
    font-size: 13.5px !important;
    font-variant-numeric: tabular-nums !important;
  }}
  div[class*="st-key-t2_pg_jump_go"] button {{
    height: 32px !important;
    min-height: 32px !important;
    padding: 0 10px !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    border-radius: 7px !important;
    border: 1px solid #DDD6CA !important;
    background: #FAF8F4 !important;
    color: #3B3730 !important;
    white-space: nowrap !important;
  }}

  /* ===== v2.5.0 Tab 3 (수요 캘린더) Warm Ivory Unified Design (20/15/14/13px) ===== */
  .t3-card {{
    background: #FFFFFF !important;
    border: 1px solid #E5E0D5 !important;
    border-radius: 14px !important;
    padding: 1.05rem 1.35rem !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04) !important;
    margin-bottom: 14px !important;
  }}
  .t3-overview-card {{
    padding-bottom: 1.05rem !important;
  }}
  .t3-panel {{
    height: 100% !important;
    margin-bottom: 0 !important;
  }}
  .t3-detail-card {{
    margin-top: 16px !important;
    margin-bottom: 6px !important;
  }}
  .t3-title-row {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}
  .t3-card-title {{
    font-size: 20px !important;
    font-weight: 700 !important;
    color: {SLATE_TEXT};
    letter-spacing: -0.02em;
  }}
  .t3-card-sub {{
    font-size: 13.5px !important;
    color: #777268;
    margin-top: 3px;
  }}
  .t3-soft-pill {{
    display: inline-flex;
    align-items: center;
    padding: 2px 9px;
    border-radius: 999px;
    background: #F1EFEA;
    color: #5E5A52;
    font-size: 13px !important;
    font-weight: 500;
    white-space: nowrap;
  }}
  .t3-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
    margin-top: 14px;
  }}
  .t3-kpi-chip {{
    background: #F6F3EC;
    border-radius: 10px;
    padding: 11px 14px;
  }}
  .t3-kpi-lbl {{
    font-size: 13px !important;
    font-weight: 500;
    color: #6E695F;
    margin-bottom: 4px;
  }}
  .t3-kpi-val {{
    font-size: 20px !important;
    font-weight: 800 !important;
    color: {SLATE_TEXT};
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.02em;
  }}
  .t3-kpi-unit {{
    font-size: 14px !important;
    font-weight: 600;
    color: #5E5A52;
    margin-left: 2px;
  }}
  .t3-kpi-date {{
    font-size: 18px !important;
  }}
  .t3-panel-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 12px;
    padding-bottom: 9px;
    border-bottom: 1px solid #EFECE5;
  }}
  .t3-panel-title {{
    font-size: 15px !important;
    font-weight: 700 !important;
    color: {SLATE_TEXT};
  }}
  .t3-legend-inline {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 13px !important;
    color: #5E5A52;
    white-space: nowrap;
  }}
  .t3-dot {{
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: -3px;
  }}
  .t3-leg-box {{
    display: inline-block;
    width: 11px;
    height: 11px;
    border-radius: 3px;
    margin-right: -3px;
  }}
  .t3-reg-list {{
    display: flex;
    flex-direction: column;
    gap: 9px;
  }}
  .t3-reg-row {{
    display: grid;
    grid-template-columns: 74px minmax(0, 1fr) 62px;
    align-items: center;
    gap: 8px;
  }}
  .t3-reg-lbl {{
    font-size: 14px !important;
    font-weight: 600;
    color: {SLATE_TEXT};
    display: flex;
    align-items: center;
    gap: 5px;
    white-space: nowrap;
  }}
  .t3-sync-dot {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 17px;
    height: 17px;
    padding: 0 4px;
    border-radius: 999px;
    background: #2C6E49;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    line-height: 1;
  }}
  .t3-reg-track {{
    width: 100%;
    height: 18px;
    background: #F6F3EC;
    border-radius: 5px;
    overflow: hidden;
  }}
  .t3-reg-bar {{
    display: flex;
    height: 100%;
    border-radius: 5px;
    overflow: hidden;
  }}
  .t3-seg-d {{ background: {FOREST_GREEN}; height: 100%; }}
  .t3-seg-c {{ background: {SAGE_GREEN}; height: 100%; }}
  .t3-seg-o {{ background: {BRONZE}; height: 100%; }}
  .t3-reg-cnt {{
    font-size: 13px !important;
    font-weight: 600;
    color: #4E5550;
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .t3-hm-wrap {{
    border: 1px solid #E5DFD3;
    border-radius: 10px;
    overflow: hidden;
    background: #FFFFFF;
  }}
  table.t3-hm-table {{
    width: 100%;
    border-collapse: collapse;
    margin: 0;
  }}
  table.t3-hm-table thead th {{
    background: #FAF8F4;
    color: #5E5A52;
    font-size: 14px !important;
    font-weight: 700;
    padding: 9px 10px;
    border-bottom: 1px solid #E5DFD3;
    text-align: left;
    white-space: nowrap;
  }}
  table.t3-hm-table thead th.c {{ text-align: center; }}
  table.t3-hm-table thead th.r {{ text-align: right; }}
  table.t3-hm-table tbody td {{
    padding: 8px 10px;
    border-bottom: 1px solid #EFECE5;
    font-size: 14px !important;
    vertical-align: middle;
  }}
  table.t3-hm-table tbody tr:last-child td {{ border-bottom: none; }}
  .t3-dt-cell {{
    font-variant-numeric: tabular-nums;
    font-weight: 600;
    color: {SLATE_TEXT};
    white-space: nowrap;
  }}
  .t3-ev-cell {{ max-width: 170px; }}
  .t3-hc {{ text-align: center; white-space: nowrap; }}
  .t3-sum-cell {{
    text-align: right;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    color: {SLATE_TEXT};
    white-space: nowrap;
  }}
  .t3-heat-pill {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 68px;
    padding: 3px 8px;
    border-radius: 6px;
    font-size: 13px !important;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }}
  .t3-cell-miss {{
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 6px;
    background: #F1EFEA;
    color: #8A857B;
    font-size: 13px !important;
    font-weight: 500;
  }}
  .t3-ev-badge {{
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 13px !important;
    font-weight: 600;
    white-space: nowrap;
  }}
  .t3-ev-norm {{ background: #E8F2EB; color: #2C6E49; }}
  .t3-ev-amber {{ background: #F5ECD9; color: #8A5B0A; }}
  .t3-ev-gray {{ background: #EFECE5; color: #5E5A52; }}
  .t3-panel-note {{
    margin-top: 10px;
    font-size: 13px !important;
    color: #777268;
  }}
  .t3-detail-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding-bottom: 10px;
    margin-bottom: 12px;
    border-bottom: 1px solid #EFECE5;
  }}
  .t3-ev-strip {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .t3-meal-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }}
  .t3-meal-box {{
    background: #F6F3EC;
    border-radius: 10px;
    padding: 12px 14px;
    min-width: 0;
  }}
  .t3-meal-empty {{
    background: #FAF8F4;
    border: 1px dashed #DDD6CA;
  }}
  .t3-meal-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
  }}
  .t3-meal-title {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 15px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
  }}
  .t3-meal-dot {{
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
  }}
  .t3-meal-meta {{
    font-size: 13px !important;
    font-weight: 600;
    color: #4E5550;
    font-variant-numeric: tabular-nums;
  }}
  .t3-meal-menu {{
    font-size: 14px !important;
    color: {SLATE_TEXT};
    line-height: 1.5;
    word-break: keep-all;
  }}
  .t3-meal-orplc {{
    margin-top: 8px;
    padding-top: 7px;
    border-top: 1px solid #E5DFD3;
    font-size: 13px !important;
    color: #6E695F;
    line-height: 1.4;
  }}
  .t3-orplc-lbl {{ font-weight: 600; color: #5E5A52; }}
  .t3-meal-miss {{
    font-size: 14px !important;
    color: #8A857B;
    padding: 10px 0;
  }}
  .t3-empty {{
    text-align: center;
    font-size: 14px !important;
    color: {MUTED_TEXT};
    padding: 20px 0;
  }}
  .t3-scope-note {{
    margin-top: 12px;
    padding-top: 9px;
    border-top: 1px solid #EFECE5;
    font-size: 13px !important;
    color: #777268;
  }}


  /* =========================================================================
     v2.5.1 Tab 3 (수요 캘린더) Mockup 3.webp 1:1 Layout (20/15/14/13px)
     ========================================================================= */
  .st-key-t3m_filter_card {{
    background: #FFFFFF !important;
    border: 1px solid #E5DFD3 !important;
    border-radius: 14px !important;
    padding: 0.7rem 1.05rem !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04) !important;
    margin-bottom: 12px !important;
  }}
  .st-key-t3m_filter_card [data-testid="stButton"] button {{
    height: 30px !important;
    min-height: 30px !important;
    padding: 0 9px !important;
    border-radius: 7px !important;
    border: 1px solid #E3DDD2 !important;
    background: #FFFFFF !important;
    color: #4B463F !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    white-space: nowrap !important;
    box-shadow: none !important;
  }}
  .st-key-t3m_filter_card [data-testid="stButton"] button[kind="primary"] {{
    background: {FOREST_GREEN} !important;
    border-color: {FOREST_GREEN} !important;
    color: #FFFFFF !important;
    font-weight: 600 !important;
  }}
  .t3m-filter-lbl {{
    font-size: 14px !important;
    font-weight: 700 !important;
    color: {SLATE_TEXT};
    white-space: nowrap;
    padding-top: 4px;
  }}
  .t3m-period-lbl {{
    font-size: 13.5px !important;
    font-weight: 600 !important;
    color: {SLATE_TEXT};
    text-align: center;
    white-space: nowrap;
    padding: 4px 4px 0 4px;
    font-variant-numeric: tabular-nums;
  }}

  /* Row 2: 3 equal KPI cards */
  .t3m-kpi-row {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 14px;
  }}
  .t3m-kpi-card {{
    background: #FFFFFF;
    border: 1px solid #E5DFD3;
    border-radius: 14px;
    padding: 1rem 1.25rem;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-width: 0;
  }}
  .t3m-kpi-head {{
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 15px !important;
    font-weight: 700 !important;
    color: {SLATE_TEXT};
    margin-bottom: 6px;
  }}
  .t3m-kpi-num {{
    font-size: 28px !important;
    font-weight: 700 !important;
    color: {SLATE_TEXT};
    letter-spacing: -0.03em;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
  }}
  .t3m-kpi-num-sm {{
    font-size: 24px !important;
  }}
  .t3m-kpi-green {{
    color: {FOREST_GREEN} !important;
  }}
  .t3m-kpi-unit {{
    font-size: 16px !important;
    font-weight: 600 !important;
    color: #4E4A42;
    margin-left: 3px;
  }}
  .t3m-kpi-sub {{
    font-size: 13px !important;
    color: #6E695F;
    margin-top: 4px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .t3m-kpi-bar {{
    width: 100%;
    height: 7px;
    border-radius: 999px;
    background: #EFECE5;
    overflow: hidden;
    display: flex;
    margin-top: 10px;
  }}
  .t3m-kpi-bar-mt {{ margin-top: 12px; }}
  .t3m-seg-d {{ background: {FOREST_GREEN}; display: block; height: 100%; }}
  .t3m-seg-c {{ background: {SAGE_GREEN}; display: block; height: 100%; }}
  .t3m-kpi-foot {{
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 8px;
    font-size: 13px !important;
    color: #4E4A42;
  }}
  .t3m-leg-item {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    white-space: nowrap;
  }}
  .t3m-dot {{
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
  }}
  .t3m-muted-txt {{
    font-size: 13px !important;
    color: #777268;
  }}
  .t3m-amber-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: #FDF4E3;
    border: 1px solid #F0DCB4;
    color: #8A5B0A;
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 13px !important;
    font-weight: 600;
  }}

  /* Row 3: Left & Right white cards */
  .st-key-t3m_left_card, .t3m-card {{
    background: #FFFFFF !important;
    border: 1px solid #E5DFD3 !important;
    border-radius: 14px !important;
    padding: 1rem 1.2rem !important;
    box-shadow: 0 2px 10px rgba(40, 36, 28, 0.04) !important;
  }}
  .t3m-panel-head {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }}
  .t3m-panel-title {{
    font-size: 20px !important;
    font-weight: 700 !important;
    color: {SLATE_TEXT};
    letter-spacing: -0.02em;
    line-height: 1.2;
  }}
  .t3m-panel-sub {{
    font-size: 13px !important;
    color: #777268;
    margin-top: 3px;
  }}
  .t3m-cnt-badge {{
    display: inline-flex;
    align-items: center;
    height: 30px;
    padding: 0 11px;
    border-radius: 999px;
    background: #F4F1EA;
    border: 1px solid #E5DFD3;
    font-size: 13px !important;
    font-weight: 600;
    color: #4E4A42;
    white-space: nowrap;
  }}

  /* Left Panel Compact Region Rows */
  .t3m-reg-list {{
    display: flex;
    flex-direction: column;
    border-top: 1px solid #EFECE5;
  }}
  .t3m-reg-row {{
    display: grid;
    grid-template-columns: 74px 52px minmax(128px, 1fr) 70px 76px 110px;
    align-items: center;
    gap: 5px;
    padding: 7px 6px 7px 2px;
    border-bottom: 1px solid #F3F0E9;
    font-size: 13px !important;
  }}
  .t3m-reg-name {{
    font-size: 14px !important;
    font-weight: 600;
    color: {SLATE_TEXT};
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .t3m-reg-tot {{
    text-align: right;
    color: #4E4A42;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .t3m-reg-mix {{
    display: flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
  }}
  .t3m-mix-txt {{
    font-size: 12px !important;
    color: #5E5A52;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
    flex-shrink: 0;
  }}
  .t3m-mix-bar {{
    flex: 1;
    height: 7px;
    border-radius: 999px;
    background: #EFECE5;
    overflow: hidden;
    display: flex;
    min-width: 30px;
  }}
  .t3m-mix-bar i {{ display: block; height: 100%; }}
  .t3m-reg-neis {{
    text-align: center;
    font-size: 12.5px !important;
    color: #5E5A52;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .t3m-reg-pill {{ display: flex; justify-content: center; }}
  .t3m-st-pill {{
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 12px !important;
    font-weight: 600;
    white-space: nowrap;
  }}
  .t3m-st-ok {{ background: #E7F0E9; color: {FOREST_GREEN}; border: 1px solid #C2DEC9; }}
  .t3m-st-wait {{ background: #F5F2EC; color: #777268; border: 1px solid #DDD6CA; }}
  .t3m-reg-sched {{
    text-align: right;
    font-size: 11.5px !important;
    color: #5E5A52;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  /* Right Panel Calendar Matrix */
  .t3m-cal-legend {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    font-size: 13px !important;
    color: #5E5A52;
    background: #FAF8F4;
    border: 1px solid #EFECE5;
    border-radius: 8px;
    padding: 4px 10px;
  }}
  .t3m-cal-legend > span {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    white-space: nowrap;
  }}
  .t3m-leg-dots {{
    padding-left: 6px;
    border-left: 1px solid #E3DDD2;
    color: #6E695F;
  }}
  .t3m-cal-wrap {{
    width: 100%;
    border: 1px solid #E5DFD3;
    border-radius: 10px;
    overflow-x: auto;
    background: #FFFFFF;
  }}
  table.t3m-cal-table {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    margin: 0;
  }}
  table.t3m-cal-table thead th {{
    background: #FAF8F4;
    color: #5E5A52;
    font-size: 13px !important;
    font-weight: 700 !important;
    text-align: center;
    padding: 9px 4px;
    border-bottom: 1px solid #E5DFD3;
    border-right: 1px solid #EFECE5;
    white-space: nowrap;
  }}
  table.t3m-cal-table thead th:last-child {{ border-right: none; }}
  table.t3m-cal-table thead th.t3m-th-wk {{ color: #8A857B; }}
  table.t3m-cal-table thead th.t3m-lvl-col {{ width: 82px; }}
  table.t3m-cal-table tbody td {{
    border-bottom: 1px solid #EFECE5;
    border-right: 1px solid #EFECE5;
    vertical-align: middle;
    text-align: center;
    padding: 8px 3px;
    min-width: 0;
    overflow: hidden;
  }}
  table.t3m-cal-table tbody td:last-child {{ border-right: none; }}
  table.t3m-cal-table tbody tr:last-child td {{ border-bottom: none; }}
  .t3m-lvl-cell {{ background: #FAF8F4; }}
  .t3m-lvl-nm {{ font-size: 13.5px !important; font-weight: 700; color: {SLATE_TEXT}; }}
  .t3m-lvl-sub {{ font-size: 12px !important; color: #777268; margin-top: 2px; }}
  .t3m-c-norm {{ background: #EAF3EC; }}
  .t3m-c-off {{ background: #FBF1DF; }}
  .t3m-c-noml {{ background: #F6F4EF; }}
  .t3m-c-wk {{ background: #F7F5F1; }}
  .t3m-c-miss {{ background: #FAFAFA; }}
  .t3m-c-txt {{
    font-size: 12.5px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    font-variant-numeric: tabular-nums;
    line-height: 1.15;
  }}
  .t3m-c-sub {{
    font-size: 11px !important;
    font-weight: 500;
    color: #5E6A60;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    line-height: 1.1;
    margin-top: 1px;
  }}
  .t3m-c-muted {{ color: #908B82; font-weight: 500; }}
  .t3m-mdots {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    margin-top: 5px;
  }}
  .t3m-mdot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    border: 1.5px solid #B6B1A8;
    background: transparent;
    display: inline-block;
  }}
  .t3m-mdot.on {{
    background: {FOREST_GREEN};
    border-color: {FOREST_GREEN};
  }}

  /* Monthly grid */
  .t3m-m-grid-wrap {{
    border: 1px solid #E5DFD3;
    border-radius: 10px;
    overflow: hidden;
  }}
  .t3m-m-head {{
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
    background: #FAF8F4;
    border-bottom: 1px solid #E5DFD3;
  }}
  .t3m-m-head span {{
    padding: 7px 4px;
    font-size: 13px !important;
    font-weight: 700;
    color: #5E5A52;
    text-align: center;
    list-style: none;
  }}
  .t3m-m-grid {{
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
    gap: 1px;
    background: #EFECE5;
  }}
  .t3m-m-cell {{
    min-width: 0;
    overflow: hidden;
    min-height: 60px;
    padding: 5px 3px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-start;
    gap: 3px;
  }}
  .t3m-m-pad {{ background: #FAF9F6; }}
  .t3m-m-day {{ font-size: 12.5px !important; font-weight: 700; color: {SLATE_TEXT}; }}
  .t3m-m-badge {{
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-variant-numeric: tabular-nums; font-size: 11px !important; font-weight: 600; color: #5E5A52; white-space: nowrap; }}
  .t3m-m-badge.norm {{ color: {FOREST_GREEN}; }}
  .t3m-m-badge.off {{ color: #8A5B0A; }}
  .t3m-m-badge.wk, .t3m-m-badge.miss {{ color: #9A958C; font-weight: 500; }}

  /* Event summary below calendar */
  .t3m-ev-box {{
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid #EFECE5;
  }}
  .t3m-ev-title {{
    font-size: 14px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
    margin-bottom: 6px;
  }}
  .t3m-ev-cnt {{
    font-size: 13px !important;
    font-weight: 500;
    color: #777268;
  }}
  .t3m-ev-row {{
    display: grid;
    grid-template-columns: 115px minmax(0, 1fr);
    gap: 10px;
    padding: 5px 0;
    border-bottom: 1px solid #F5F2EC;
    font-size: 13.5px !important;
  }}
  .t3m-ev-row:last-child {{ border-bottom: none; }}
  .t3m-ev-sc {{ font-weight: 600; color: {SLATE_TEXT}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .t3m-ev-desc {{ color: #4E4A42; }}
  .t3m-ev-empty {{ font-size: 13px !important; color: #777268; padding: 6px 0; }}
  .t3m-empty {{ text-align: center; font-size: 14px !important; color: {MUTED_TEXT}; padding: 18px 0; }}


  /* =========================================================================
     v2.6.0 Tab 4 (식단·원가 분석) Mockup 4.webp Layout (20/15/14/13px)
     ========================================================================= */
  .t4m-card {{
    background: #FFFFFF;
    border: 1px solid #E6E0D4;
    border-radius: 12px;
    padding: 18px 20px;
    box-shadow: 0 1px 2px rgba(45, 42, 38, 0.04);
    margin-bottom: 12px;
    font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif;
  }}
  .t4m-card-head {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 10px;
    margin-bottom: 12px;
  }}
  .t4m-card-title {{
    font-size: 15px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
    line-height: 1.3;
  }}
  .t4m-card-sub {{
    font-size: 13px !important;
    color: #6B655B;
    margin-top: 2px;
  }}
  .t4m-scope-pill {{
    display: inline-flex;
    align-items: center;
    padding: 3px 9px;
    border-radius: 999px;
    background: #F4EFE6;
    border: 1px solid #E4DDD0;
    font-size: 13px !important;
    font-weight: 500;
    color: #5C564C;
    white-space: nowrap;
  }}
  .t4m-big-kpi {{
    font-size: 20px !important;
    font-weight: 800;
    color: {SLATE_TEXT};
    letter-spacing: -0.02em;
    line-height: 1.2;
    font-variant-numeric: tabular-nums;
    margin: 2px 0 10px 0;
  }}
  .t4m-big-kpi .t4m-kpi-num {{
    font-size: 20px !important;
    font-weight: 800;
    color: {FOREST_GREEN};
  }}
  .t4m-stack-bar {{
    display: flex;
    width: 100%;
    height: 14px;
    border-radius: 999px;
    overflow: hidden;
    background: #EEEAE2;
    margin-bottom: 8px;
  }}
  .t4m-stack-bar.sm {{
    height: 10px;
    margin-bottom: 0;
    min-width: 96px;
  }}
  .t4m-seg {{
    height: 100%;
    display: block;
  }}
  .t4m-legend-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px 14px;
    align-items: center;
    margin-bottom: 12px;
    font-size: 13px !important;
    color: #4E4A42;
  }}
  .t4m-leg-item {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    white-space: nowrap;
    font-size: 13px !important;
  }}
  .t4m-leg-dot {{
    width: 9px;
    height: 9px;
    border-radius: 3px;
    display: inline-block;
    flex: 0 0 9px;
  }}
  .t4m-leg-pill {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 2px 8px;
    border-radius: 999px;
    background: #F7F3EC;
    border: 1px solid #E6E0D4;
    font-size: 13px !important;
    color: #4E4A42;
    white-space: nowrap;
  }}
  .t4m-tbl {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px !important;
    font-variant-numeric: tabular-nums;
  }}
  .t4m-tbl th {{
    text-align: left;
    font-weight: 600;
    color: #6B655B;
    font-size: 13px !important;
    padding: 7px 6px;
    border-bottom: 1px solid #E6E0D4;
    background: #FAF7F2;
    white-space: nowrap;
  }}
  .t4m-tbl th.r, .t4m-tbl td.r {{ text-align: right; }}
  .t4m-tbl th.c, .t4m-tbl td.c {{ text-align: center; }}
  .t4m-tbl td {{
    padding: 8px 6px;
    border-bottom: 1px solid #F1ECE3;
    color: {SLATE_TEXT};
    vertical-align: middle;
    font-size: 13px !important;
  }}
  .t4m-tbl tr.t4m-total-row td {{
    font-weight: 700;
    background: #FAF7F2;
    border-top: 1px solid #E2DBD0;
    border-bottom: none;
  }}

  /* Right card: 17개 시도 stacked horizontal bar chart */
  .t4m-reg-chart {{
    position: relative;
    padding-top: 18px;
    padding-bottom: 4px;
  }}
  .t4m-reg-avg-wrap {{
    position: absolute;
    top: 0;
    bottom: 0;
    left: 48px;
    right: 76px;
    pointer-events: none;
    z-index: 2;
  }}
  .t4m-reg-avg-line {{
    position: absolute;
    top: 16px;
    bottom: 2px;
    width: 0;
    border-left: 1.5px dashed #5C564C;
  }}
  .t4m-reg-avg-label {{
    position: absolute;
    top: 0;
    transform: translateX(-50%);
    font-size: 12px !important;
    font-weight: 700;
    color: #4E4A42;
    background: rgba(255, 255, 255, 0.94);
    padding: 0 4px;
    border-radius: 3px;
    white-space: nowrap;
  }}
  .t4m-reg-row {{
    display: grid;
    grid-template-columns: 44px minmax(0, 1fr) 72px;
    gap: 6px;
    align-items: center;
    height: 19px;
    margin-bottom: 3px;
    position: relative;
    z-index: 1;
  }}
  .t4m-reg-name {{
    font-size: 13px !important;
    font-weight: 600;
    color: {SLATE_TEXT};
    text-align: right;
    white-space: nowrap;
  }}
  .t4m-reg-track {{
    position: relative;
    width: 100%;
    height: 12px;
    background: #F3EFE8;
    border-radius: 4px;
    overflow: hidden;
    display: flex;
  }}
  .t4m-reg-val {{
    font-size: 13px !important;
    font-weight: 600;
    color: #4E4A42;
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  /* Bottom row: Origin KPI cards & summary bar */
  .t4m-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 12px;
  }}
  .t4m-kpi-box {{
    background: #FAF7F2;
    border: 1px solid #EAE4D8;
    border-radius: 10px;
    padding: 12px 14px;
  }}
  .t4m-kpi-box-label {{
    font-size: 13px !important;
    font-weight: 600;
    color: #5C564C;
    margin-bottom: 4px;
  }}
  .t4m-kpi-box-val {{
    font-size: 20px !important;
    font-weight: 800;
    color: {SLATE_TEXT};
    font-variant-numeric: tabular-nums;
    line-height: 1.2;
  }}
  .t4m-kpi-box-sub {{
    font-size: 13px !important;
    color: #6B655B;
    margin-top: 3px;
  }}

  /* v2.6.3 Thick stacked summary bar with inline labels */
  .t4m-stack-bar.lg {{
    height: 26px;
    border-radius: 10px;
    background: #EEEAE2;
    margin-bottom: 8px;
  }}
  .t4m-seg.lg {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 13px !important;
    font-weight: 700;
    color: #FFFFFF;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: clip;
    letter-spacing: -0.01em;
  }}

  /* Origin audit table (v2.6.3 horizontal-only borders + 1-line ellipsis) */
  .t4m-audit-wrap {{
    overflow-x: auto;
    border: 1px solid #EAE4D8;
    border-radius: 10px;
    background: #FFFFFF;
  }}
  .t4m-audit-tbl {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    font-size: 13px !important;
  }}
  .t4m-audit-tbl th {{
    text-align: left;
    padding: 9px 10px;
    background: #F4EFE6;
    border-top: none;
    border-left: none;
    border-right: none;
    border-bottom: 1px solid #E2DBD0;
    font-weight: 600;
    color: #5C564C;
    white-space: nowrap;
    font-size: 13px !important;
  }}
  .t4m-audit-tbl th.r, .t4m-audit-tbl td.r {{ text-align: right; }}
  .t4m-audit-tbl th.c, .t4m-audit-tbl td.c {{ text-align: center; }}
  .t4m-audit-tbl td {{
    padding: 7px 10px;
    border-top: none;
    border-left: none;
    border-right: none;
    border-bottom: 1px solid #EFEAE0;
    color: {SLATE_TEXT};
    vertical-align: middle;
    line-height: 1.32;
    font-size: 13px !important;
  }}
  .t4m-audit-tbl tr:last-child td {{ border-bottom: none; }}
  .t4m-audit-school {{
    font-weight: 600;
    color: {SLATE_TEXT};
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .t4m-audit-date {{ font-size: 12.5px !important; color: #777268; white-space: nowrap; font-variant-numeric: tabular-nums; }}
  .t4m-audit-ellipsis {{
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    color: {SLATE_TEXT};
  }}
  .t4m-audit-orplc {{
    color: #524D45;
  }}
  /* v2.6.3 Solid 검증 결과 pills with white text */
  .t4m-solid-green {{ background: #2C6E49; color: #FFFFFF; border-color: #2C6E49; }}
  .t4m-solid-amber {{ background: #C7933E; color: #FFFFFF; border-color: #C7933E; }}
  .t4m-solid-terracotta {{ background: #C2594B; color: #FFFFFF; border-color: #C2594B; }}
  .t4m-solid-gray {{ background: #8C857B; color: #FFFFFF; border-color: #8C857B; }}
  .t4m-pill {{
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 13px !important;
    font-weight: 600;
    white-space: nowrap;
    border: 1px solid transparent;
  }}
  .t4m-pill-green {{ background: #EDF5F0; color: #245B3C; border-color: #CFE2D6; }}
  .t4m-pill-amber {{ background: #FAF3E6; color: #8A5D19; border-color: #EAD8B5; }}
  .t4m-pill-terracotta {{ background: #FDF2EE; color: #A0462B; border-color: #EDCBC0; }}
  .t4m-pill-gray {{ background: #F2EFE9; color: #635E54; border-color: #DFD9CE; }}
  .t4m-sec-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 10px;
  }}
  .t4m-sec-title {{
    font-size: 15px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
  }}
  .t4m-sec-sub {{
    font-size: 13px !important;
    color: #6B655B;
    margin-top: 2px;
  }}
  .t4m-count-badge {{
    display: inline-flex;
    align-items: center;
    padding: 4px 10px;
    border-radius: 999px;
    background: #EDF5F0;
    border: 1px solid #CFE2D6;
    color: #245B3C;
    font-size: 13px !important;
    font-weight: 700;
    white-space: nowrap;
  }}


  /* =========================================================================
     v2.6.4 Tab 4 Bottom Card — Option A 3-Layer Background Hierarchy (Scoped)
     ========================================================================= */
  .st-key-t4m_origin_card {{
    background: #FFFFFF !important;
    border: 1px solid #E5DFD3 !important;
    border-radius: 14px !important;
    padding: 18px 20px !important;
    box-shadow: 0 2px 10px rgba(44, 41, 35, 0.04) !important;
    margin-bottom: 12px !important;
  }}
  .st-key-t4m_origin_card .t4m-kpi-box {{
    background: #F9F7F3 !important;
    border: 1px solid #EDE8DF !important;
  }}
  .st-key-t4m_origin_card div[data-baseweb="select"] > div,
  .st-key-t4m_origin_card div[data-baseweb="input"] > div {{
    background: #FFFFFF !important;
    border: 1px solid #E2DCD0 !important;
    border-radius: 8px !important;
  }}
  .st-key-t4m_origin_card input {{
    background: #FFFFFF !important;
  }}


  /* =========================================================================
     v2.6.5 Tab 4 Top Row Equal-Height Flush Align + Layer A 2-Col Mini Boxes
     ========================================================================= */
  .st-key-t4m_top_row [data-testid="stHorizontalBlock"] {{
    align-items: stretch !important;
  }}
  .st-key-t4m_top_row [data-testid="stColumn"] {{
    display: flex !important;
    flex-direction: column !important;
    min-height: 0 !important;
  }}
  .st-key-t4m_top_row [data-testid="stColumn"] > div,
  .st-key-t4m_top_row [data-testid="stVerticalBlock"],
  .st-key-t4m_top_row [data-testid="stVerticalBlockBorderWrapper"],
  .st-key-t4m_top_row [data-testid="stVerticalBlockBorderWrapper"] > div,
  .st-key-t4m_top_row [data-testid="stLayoutWrapper"],
  .st-key-t4m_top_row [data-testid="stElementContainer"],
  .st-key-t4m_top_row [data-testid="stMarkdown"],
  .st-key-t4m_top_row [data-testid="stMarkdownContainer"] {{
    display: flex !important;
    flex-direction: column !important;
    flex: 1 1 auto !important;
    height: 100% !important;
    min-height: 0 !important;
  }}
  .st-key-t4m_top_row .t4m-card {{
    display: flex !important;
    flex-direction: column !important;
    flex: 1 1 auto !important;
    height: 100% !important;
    box-sizing: border-box !important;
    margin-bottom: 12px !important;
  }}
  .st-key-t4m_top_row .t4m-legend-row {{
    gap: 5px 10px !important;
    margin-bottom: 8px !important;
  }}
  .st-key-t4m_top_row .t4m-reg-chart {{
    flex: 1 1 auto !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: space-between !important;
    padding-top: 18px !important;
    padding-bottom: 2px !important;
    min-height: 0 !important;
  }}
  .st-key-t4m_top_row .t4m-reg-row {{
    margin-bottom: 0 !important;
  }}
  .t4m-layera-mini-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    margin-top: auto;
    padding-top: 12px;
  }}
  .t4m-layera-mini {{
    background: #F9F7F3;
    border: 1px solid #EDE8DF;
    border-radius: 10px;
    padding: 10px 12px;
  }}
  .t4m-layera-mini-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 6px;
    margin-bottom: 8px;
  }}
  .t4m-layera-mini-title {{
    font-size: 13px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
  }}
  .t4m-layera-mini-note {{
    font-size: 12px !important;
    color: #6B655B;
    white-space: nowrap;
  }}
  .t4m-mini-row {{
    margin-bottom: 7px;
  }}
  .t4m-mini-row:last-child {{
    margin-bottom: 0;
  }}
  .t4m-mini-row-top {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 6px;
    font-size: 12.5px !important;
    color: {SLATE_TEXT};
    margin-bottom: 3px;
    font-variant-numeric: tabular-nums;
  }}
  .t4m-mini-row-lbl {{
    font-weight: 600;
    color: #4E4A42;
  }}
  .t4m-mini-row-val {{
    font-weight: 700;
    color: {SLATE_TEXT};
    white-space: nowrap;
  }}
  .t4m-mini-track {{
    width: 100%;
    height: 7px;
    border-radius: 999px;
    background: #EAE4D8;
    overflow: hidden;
  }}
  .t4m-mini-fill {{
    height: 100%;
    border-radius: 999px;
    display: block;
  }}


  /* =========================================================================
     v2.6.7 Tab 4 Top Row — Single Native CSS Grid (100% Pixel-Equal Height)
     ========================================================================= */
  .t4m-top-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
    align-items: stretch;
    margin-bottom: 12px;
  }}
  @media (max-width: 1024px) {{
    .t4m-top-grid {{
      grid-template-columns: 1fr;
    }}
  }}
  .t4m-top-grid > .t4m-card {{
    display: flex;
    flex-direction: column;
    height: 100%;
    margin-bottom: 0 !important;
    box-sizing: border-box;
  }}
  .t4m-top-grid .t4m-legend-row {{
    gap: 5px 10px;
    margin-bottom: 8px;
  }}
  .t4m-top-grid .t4m-reg-chart {{
    flex: 1 1 auto;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding-top: 18px;
    padding-bottom: 2px;
    min-height: 0;
  }}
  .t4m-top-grid .t4m-reg-row {{
    margin-bottom: 0;
  }}


  /* =========================================================================
     v2.7.0 Tab 5 (데이터 품질 점검) Mockup 5.webp 1:1 Layout (20/15/14/13px)
     ========================================================================= */
  .t5m-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 16px;
  }}
  @media (max-width: 1024px) {{
    .t5m-kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 640px) {{
    .t5m-kpi-grid {{ grid-template-columns: 1fr; }}
  }}
  .t5m-kpi-card {{
    background: #FFFFFF;
    border: 1px solid #E6DFD3;
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 1px 3px rgba(42, 38, 32, 0.04);
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .t5m-kpi-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }}
  .t5m-kpi-title {{
    font-size: 14px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
    margin-bottom: 4px;
  }}
  .t5m-kpi-val {{
    font-size: 20px !important;
    font-weight: 800;
    letter-spacing: -0.02em;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
  }}
  .t5m-kpi-sub {{
    font-size: 13px !important;
    color: #4E4A42;
    margin-top: 2px;
    font-variant-numeric: tabular-nums;
  }}
  .t5m-donut {{
    width: 58px;
    height: 58px;
    flex: 0 0 58px;
  }}
  .t5m-bar-track {{
    width: 100%;
    height: 7px;
    border-radius: 999px;
    background: #ECE7DE;
    overflow: hidden;
  }}
  .t5m-bar-fill {{
    height: 100%;
    border-radius: 999px;
    display: block;
  }}
  .t5m-kpi-foot {{
    font-size: 13px !important;
    color: #6B655B;
    line-height: 1.3;
  }}

  /* Section header bar */
  .t5m-sec-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin: 4px 0 10px 0;
  }}
  .t5m-sec-title {{
    font-size: 15px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }}
  .t5m-sec-accent {{
    width: 4px;
    height: 15px;
    border-radius: 2px;
    background: #A7B9AA;
    display: inline-block;
  }}
  .t5m-sec-hint {{
    font-size: 13px !important;
    color: #6B655B;
  }}

  /* Interactive 3x2 Guardrail Cards (styled buttons container) */
  .t5m-guard-card {{
    background: #FFFFFF;
    border: 1px solid #E5DFD3;
    border-radius: 12px;
    padding: 13px 15px 11px 15px;
    box-shadow: 0 1px 2px rgba(45, 42, 38, 0.04);
    margin-bottom: 6px;
  }}
  .t5m-guard-card.active {{
    background: #F9F7F3;
    border-color: #2C6E49;
    box-shadow: 0 0 0 1px #2C6E49 inset;
  }}
  .t5m-guard-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
    margin-bottom: 4px;
  }}
  .t5m-guard-label {{
    font-size: 14px !important;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }}
  .t5m-guard-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
    flex: 0 0 8px;
  }}
  .t5m-guard-cnt {{
    font-size: 15px !important;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .t5m-guard-impact {{
    font-size: 13px !important;
    font-weight: 600;
    color: {SLATE_TEXT};
    margin-bottom: 2px;
  }}
  .t5m-guard-desc {{
    font-size: 13px !important;
    color: #6B655B;
    line-height: 1.3;
  }}
  .t5m-guard-foot {{
    font-size: 13px !important;
    color: #6B655B;
    margin: 14px 0 18px 2px !important;
    padding: 2px 0 !important;
    line-height: 1.5 !important;
  }}

  /* Drilldown card */
  .t5m-drill-card {{
    background: #FFFFFF;
    border: 1px solid #DFD8CA;
    border-radius: 12px;
    padding: 14px 16px;
    margin: 8px 0 14px 0;
  }}
  .t5m-drill-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    margin-bottom: 10px;
  }}
  .t5m-drill-title {{
    font-size: 15px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
  }}
  .t5m-drill-badge {{
    padding: 3px 10px;
    border-radius: 999px;
    background: #F4EFE6;
    border: 1px solid #E2DBD0;
    font-size: 13px !important;
    font-weight: 600;
    color: #4E4A42;
    white-space: nowrap;
  }}

  /* Bottom row — single native CSS Grid (pixel-equal card heights) */
  .t5m-bottom-grid {{
    display: grid;
    grid-template-columns: 1.32fr 1fr;
    gap: 16px;
    align-items: stretch;
    margin-top: 4px;
    margin-bottom: 12px;
  }}
  @media (max-width: 1024px) {{
    .t5m-bottom-grid {{ grid-template-columns: 1fr; }}
  }}
  .t5m-panel {{
    background: #FFFFFF;
    border: 1px solid #E5DFD3;
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 1px 2px rgba(45, 42, 38, 0.04);
    display: flex;
    flex-direction: column;
    height: 100%;
    box-sizing: border-box;
  }}
  .t5m-panel-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 10px;
    margin-bottom: 10px;
  }}
  .t5m-panel-title {{
    font-size: 15px !important;
    font-weight: 700;
    color: {SLATE_TEXT};
  }}
  .t5m-panel-meta {{
    font-size: 13px !important;
    color: #6B655B;
    white-space: nowrap;
  }}
  .t5m-tbl-wrap {{
    overflow-x: auto;
    border: 1px solid #EAE4D8;
    border-radius: 10px;
    background: #FFFFFF;
    flex: 1 1 auto;
  }}
  .t5m-tbl {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px !important;
    font-variant-numeric: tabular-nums;
  }}
  .t5m-tbl th {{
    text-align: left;
    padding: 8px 9px;
    background: #F4EFE6;
    border-top: none;
    border-left: none;
    border-right: none;
    border-bottom: 1px solid #E2DBD0;
    font-weight: 600;
    color: #5C564C;
    white-space: nowrap;
    font-size: 13px !important;
  }}
  .t5m-tbl th.r, .t5m-tbl td.r {{ text-align: right; }}
  .t5m-tbl th.c, .t5m-tbl td.c {{ text-align: center; }}
  .t5m-tbl td {{
    padding: 7px 9px;
    border-top: none;
    border-left: none;
    border-right: none;
    border-bottom: 1px solid #EFEAE0;
    color: {SLATE_TEXT};
    vertical-align: middle;
    font-size: 13px !important;
  }}
  .t5m-tbl tr:last-child td {{ border-bottom: none; }}
  .t5m-ellipsis {{
    max-width: 240px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .t5m-pill {{
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 12.5px !important;
    font-weight: 700;
    white-space: nowrap;
  }}
  .t5m-pill-ok {{ background: #2C6E49; color: #FFFFFF; }}
  .t5m-pill-warn {{ background: #C7933E; color: #FFFFFF; }}
  .t5m-pill-err {{ background: #C2594B; color: #FFFFFF; }}
  .t5m-pill-grp {{ background: #F4EFE6; color: #4E4A42; border: 1px solid #E2DBD0; font-weight: 600; white-space: nowrap; padding: 2px 7px; }}


  /* =========================================================================
     v2.7.1 Tab 5 Polish: Flush Pastel Guardrail Cards + KPI Dot/Checkmark
     ========================================================================= */
  .t5m-kpi-check {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: #2C6E49;
    color: #FFFFFF;
    font-size: 11px !important;
    font-weight: 800;
    vertical-align: middle;
    margin-left: 4px;
    transform: translateY(-1px);
  }}
  .t5m-bar-track {{
    position: relative;
    overflow: visible !important;
  }}
  .t5m-bar-dot {{
    position: absolute;
    top: 50%;
    width: 12px;
    height: 12px;
    border-radius: 50%;
    border: 2px solid #FFFFFF;
    transform: translate(-50%, -50%);
    box-shadow: 0 1px 2px rgba(45, 42, 38, 0.2);
  }}
  /* v2.7.5 White guardrail cards with 4px left accent bar + transparent full-card click overlay */
  [class*="st-key-t5_gwrap_"] {{
    position: relative !important;
    gap: 0 !important;
    margin-bottom: 12px !important;
    background: transparent !important;
    border: none !important;
    overflow: visible !important;
  }}
  [class*="st-key-t5_gwrap_"] [data-testid="stVerticalBlock"],
  [class*="st-key-t5_gwrap_"] [data-testid="stElementContainer"],
  [class*="st-key-t5_gwrap_"] [data-testid="stButton"],
  [class*="st-key-t5_gwrap_"] .stButton {{
    position: static !important;
    gap: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
  }}
  [class*="st-key-t5_gwrap_"] .t5m-guard-card {{
    display: block !important;
    height: auto !important;
    overflow: visible !important;
    background: #FFFFFF !important;
    border: 1px solid #E6DFD3 !important;
    border-left: 4px solid #E6DFD3 !important;
    border-radius: 12px !important;
    box-shadow: 0 1px 3px rgba(42, 38, 32, 0.04) !important;
    margin: 0 !important;
    padding: 14px 16px 14px 15px !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
  }}
  .st-key-t5_gwrap_G1 .t5m-guard-card,
  .st-key-t5_gwrap_UNMATCHED .t5m-guard-card {{
    border-left: 4px solid #C95B48 !important;
  }}
  .st-key-t5_gwrap_G2 .t5m-guard-card {{
    border-left: 4px solid #D19A44 !important;
  }}
  .st-key-t5_gwrap_G4 .t5m-guard-card {{
    border-left: 4px solid #A67C52 !important;
  }}
  .st-key-t5_gwrap_G3 .t5m-guard-card {{
    border-left: 4px solid #2C6E49 !important;
  }}
  .st-key-t5_gwrap_REGION_PATCHED .t5m-guard-card {{
    border-left: 4px solid #7FA185 !important;
  }}
  [class*="st-key-t5_gwrap_"]:hover .t5m-guard-card,
  [class*="st-key-t5_gwrap_"]:has(button:hover) .t5m-guard-card {{
    border-color: #CFC6B6 !important;
    box-shadow: 0 3px 9px rgba(42, 38, 32, 0.08) !important;
    transform: translateY(-1px);
  }}
  .st-key-t5_gwrap_G1 .t5m-guard-card.active,
  .st-key-t5_gwrap_UNMATCHED .t5m-guard-card.active {{
    border-color: #C95B48 !important;
    box-shadow: 0 0 0 1px #C95B48 inset, 0 3px 9px rgba(201, 91, 72, 0.12) !important;
  }}
  .st-key-t5_gwrap_G2 .t5m-guard-card.active {{
    border-color: #D19A44 !important;
    box-shadow: 0 0 0 1px #D19A44 inset, 0 3px 9px rgba(209, 154, 68, 0.14) !important;
  }}
  .st-key-t5_gwrap_G4 .t5m-guard-card.active {{
    border-color: #A67C52 !important;
    box-shadow: 0 0 0 1px #A67C52 inset, 0 3px 9px rgba(166, 124, 82, 0.14) !important;
  }}
  .st-key-t5_gwrap_G3 .t5m-guard-card.active {{
    border-color: #2C6E49 !important;
    box-shadow: 0 0 0 1px #2C6E49 inset, 0 3px 9px rgba(44, 110, 73, 0.14) !important;
  }}
  .st-key-t5_gwrap_REGION_PATCHED .t5m-guard-card.active {{
    border-color: #7FA185 !important;
    box-shadow: 0 0 0 1px #7FA185 inset, 0 3px 9px rgba(127, 161, 133, 0.16) !important;
  }}
  /* Full-card invisible click overlay (zero visible button bar) */
  [class*="st-key-t5_gwrap_"] button {{
    position: absolute !important;
    inset: 0 !important;
    width: 100% !important;
    height: 100% !important;
    min-height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    opacity: 0 !important;
    z-index: 5 !important;
    cursor: pointer !important;
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
  }}
  .st-key-t5_drill_close_wrap button {{
    border: 1px solid #E6DFD3 !important;
    background: #FAF8F4 !important;
    color: #5C564C !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    border-radius: 999px !important;
    padding: 4px 14px !important;
    min-height: 30px !important;
    height: auto !important;
    box-shadow: none !important;
  }}
  .st-key-t5_drill_close_wrap button:hover {{
    background: #F1ECE3 !important;
    color: #2D2A26 !important;
    border-color: #CFC6B6 !important;
  }}

  /* ======================================================================
   * v2.9.4 Global Year × Month Period Selector (기준 기간) — Exact Midline (+Scale)
   * ====================================================================== */
  .st-key-t3_ym_bar,
  .st-key-t4_ym_bar,
  .st-key-t5_ym_bar {{
    background: #FFFFFF !important;
    border: 1px solid #E6DFD3 !important;
    border-radius: 12px !important;
    padding: 7px 16px !important;
    box-shadow: 0 1px 4px rgba(42, 38, 32, 0.04) !important;
    margin: 0 0 10px 0 !important;
    display: flex !important;
    align-items: center !important;
  }}
  .st-key-t3_ym_bar [data-testid="stHorizontalBlock"],
  .st-key-t4_ym_bar [data-testid="stHorizontalBlock"],
  .st-key-t5_ym_bar [data-testid="stHorizontalBlock"] {{
    display: flex !important;
    align-items: center !important;
    gap: 6px !important;
    min-height: 39px !important;
    height: 39px !important;
    margin: 0 !important;
    padding: 0 !important;
    width: 100% !important;
  }}
  .st-key-t3_ym_bar [data-testid="stHorizontalBlock"] > div,
  .st-key-t4_ym_bar [data-testid="stHorizontalBlock"] > div,
  .st-key-t5_ym_bar [data-testid="stHorizontalBlock"] > div,
  .st-key-t3_ym_bar [data-testid="stColumn"],
  .st-key-t4_ym_bar [data-testid="stColumn"],
  .st-key-t5_ym_bar [data-testid="stColumn"] {{
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    align-self: center !important;
    height: 39px !important;
    min-height: 39px !important;
    padding: 0 !important;
    margin: 0 !important;
  }}
  .st-key-t3_ym_bar [data-testid="stVerticalBlock"],
  .st-key-t4_ym_bar [data-testid="stVerticalBlock"],
  .st-key-t5_ym_bar [data-testid="stVerticalBlock"],
  .st-key-t3_ym_bar [data-testid="stElementContainer"],
  .st-key-t4_ym_bar [data-testid="stElementContainer"],
  .st-key-t5_ym_bar [data-testid="stElementContainer"],
  .st-key-t3_ym_bar [data-testid="stMarkdown"],
  .st-key-t4_ym_bar [data-testid="stMarkdown"],
  .st-key-t5_ym_bar [data-testid="stMarkdown"],
  .st-key-t3_ym_bar [data-testid="stMarkdownContainer"],
  .st-key-t4_ym_bar [data-testid="stMarkdownContainer"],
  .st-key-t5_ym_bar [data-testid="stMarkdownContainer"] {{
    margin: 0 !important;
    padding: 0 !important;
    min-height: 0 !important;
    height: 39px !important;
    gap: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    width: 100% !important;
    line-height: 1 !important;
  }}
  .st-key-t3_ym_bar [data-testid="stMarkdownContainer"] p,
  .st-key-t4_ym_bar [data-testid="stMarkdownContainer"] p,
  .st-key-t5_ym_bar [data-testid="stMarkdownContainer"] p {{
    margin: 0 !important;
    padding: 0 !important;
    line-height: 1 !important;
    width: 100% !important;
    display: flex !important;
    align-items: center !important;
  }}
  .st-key-t3_ym_bar [data-testid="stButton"],
  .st-key-t4_ym_bar [data-testid="stButton"],
  .st-key-t5_ym_bar [data-testid="stButton"],
  .st-key-t3_ym_bar [data-testid="stSelectbox"],
  .st-key-t4_ym_bar [data-testid="stSelectbox"],
  .st-key-t5_ym_bar [data-testid="stSelectbox"] {{
    margin: 0 !important;
    padding: 0 !important;
    height: 39px !important;
    min-height: 39px !important;
    display: flex !important;
    align-items: center !important;
    width: 100% !important;
  }}
  .ym-bar-lbl {{
    font-size: 14.5px !important;
    font-weight: 600 !important;
    color: #6D665B !important;
    white-space: nowrap !important;
    height: 39px !important;
    line-height: 1 !important;
    display: flex !important;
    align-items: center !important;
    margin: 0 !important;
    padding: 0 !important;
    width: 100% !important;
    letter-spacing: -0.01em !important;
  }}
  .st-key-t3_ym_bar [data-testid="stButton"] button,
  .st-key-t4_ym_bar [data-testid="stButton"] button,
  .st-key-t5_ym_bar [data-testid="stButton"] button {{
    height: 37px !important;
    min-height: 37px !important;
    margin: 0 !important;
    padding: 0 16px !important;
    border-radius: 999px !important;
    border: 1px solid #E3DDD2 !important;
    background: #F4F0E8 !important;
    color: #5C564C !important;
    font-size: 14.5px !important;
    font-weight: 600 !important;
    line-height: 1 !important;
    white-space: nowrap !important;
    box-shadow: none !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
  }}
  .st-key-t3_ym_bar [data-testid="stButton"] button:hover,
  .st-key-t4_ym_bar [data-testid="stButton"] button:hover,
  .st-key-t5_ym_bar [data-testid="stButton"] button:hover {{
    border-color: #CFC6B6 !important;
    color: #2D2A26 !important;
  }}
  .st-key-t3_ym_bar [data-testid="stButton"] button[kind="primary"],
  .st-key-t4_ym_bar [data-testid="stButton"] button[kind="primary"],
  .st-key-t5_ym_bar [data-testid="stButton"] button[kind="primary"] {{
    background: #2C6E49 !important;
    border-color: #2C6E49 !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
  }}
  .st-key-t3_ym_bar [data-testid="stSelectbox"] > div,
  .st-key-t4_ym_bar [data-testid="stSelectbox"] > div,
  .st-key-t5_ym_bar [data-testid="stSelectbox"] > div {{
    margin: 0 !important;
    padding: 0 !important;
    width: 100% !important;
  }}
  .st-key-t3_ym_bar [data-testid="stSelectbox"] > div > div,
  .st-key-t4_ym_bar [data-testid="stSelectbox"] > div > div,
  .st-key-t5_ym_bar [data-testid="stSelectbox"] > div > div {{
    min-height: 37px !important;
    height: 37px !important;
    margin: 0 !important;
    border-radius: 8px !important;
    border: 1px solid #E3DDD2 !important;
    background: #FAF8F4 !important;
    font-size: 14.5px !important;
    color: #2D2A26 !important;
    display: flex !important;
    align-items: center !important;
  }}
  .ym-status-wrap {{
    display: flex !important;
    justify-content: flex-end !important;
    align-items: center !important;
    height: 39px !important;
    min-height: 39px !important;
    margin: 0 !important;
    padding: 0 !important;
    width: 100% !important;
  }}
  .ym-status-pill {{
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 6px !important;
    height: 33px !important;
    line-height: 1 !important;
    margin: 0 !important;
    padding: 0 14px !important;
    border-radius: 999px !important;
    font-size: 14px !important;
    font-weight: 600 !important;
    white-space: nowrap !important;
    font-variant-numeric: tabular-nums !important;
    letter-spacing: -0.01em !important;
    vertical-align: middle !important;
    box-sizing: border-box !important;
  }}
  .ym-status-pill.complete {{
    background: #EEF5EF !important;
    color: #2C6E49 !important;
    border: 1px solid #CFE2D2 !important;
  }}
  .ym-status-pill.partial {{
    background: #FBF4E6 !important;
    color: #9A6B20 !important;
    border: 1px solid #EAD6B0 !important;
  }}
  .ym-status-dot {{
    width: 8px !important;
    height: 8px !important;
    border-radius: 50% !important;
    display: block !important;
    flex-shrink: 0 !important;
    margin: 0 !important;
  }}
  .ym-status-pill.complete .ym-status-dot {{
    background: #2C6E49 !important;
  }}
  .ym-status-pill.partial .ym-status-dot {{
    background: #C7933E !important;
  }}
  .ym-period-chip {{
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: 999px;
    background: #F4F0E8;
    border: 1px solid #E6DFD3;
    color: #5C564C;
    font-size: 11.5px;
    font-weight: 600;
    margin-left: 8px;
    vertical-align: middle;
    font-variant-numeric: tabular-nums;
  }}
  /* v2.9.2: Crisp non-clipped week prev/next arrows */
  .st-key-t3m_prev button,
  .st-key-t3m_next button {{
    min-width: 32px !important;
    width: 32px !important;
    height: 32px !important;
    min-height: 32px !important;
    padding: 0 !important;
    flex-shrink: 0 !important;
    font-size: 16px !important;
    line-height: 1 !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    margin: 0 auto !important;
  }}
  @media (max-width: 900px) {{
    .ym-status-wrap {{
      justify-content: flex-start !important;
      margin-top: 2px !important;
    }}
  }}

</style>
"""
