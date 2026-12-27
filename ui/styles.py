"""Design tokens, global CSS, and centralized HTML rendering gate for v2.1.0."""
from __future__ import annotations

import re

# Warm Ivory / Forest Green palette (v2.1.0 approved mockup contrast restored)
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
SOFT_GREEN_BG = "#EDF4F0"
SOFT_AMBER_BG = "#FBF3E2"
SOFT_CORAL_BG = "#FBECE6"
SOFT_GRAY_BG = "#F2EFE8"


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
  @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');

  html, body, [class*="css"] {{
    font-family: 'Pretendard', -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
    color: {SLATE_TEXT};
  }}

  .stApp {{
    background-color: {BG_IVORY};
  }}

  header[data-testid="stHeader"] {{
    background: transparent !important;
    height: 0.4rem !important;
  }}

  .block-container {{
    max-width: 1240px !important;
    padding-top: 1.05rem !important;
    padding-bottom: 1.8rem !important;
    padding-left: 1.5rem !important;
    padding-right: 1.5rem !important;
  }}

  /* Slim Top Bar */
  .scm-topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: #FFFFFF;
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
    padding: 0.85rem 1.2rem;
    margin-bottom: 0.85rem;
    box-shadow: 0 2px 8px rgba(34, 43, 37, 0.03);
    gap: 1rem;
    flex-wrap: wrap;
  }}
  .scm-brand {{
    display: flex;
    align-items: center;
    gap: 0.72rem;
  }}
  .scm-brand-icon {{
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: {SOFT_GREEN_BG};
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border: 1px solid #C9DFD2;
    flex-shrink: 0;
  }}
  .scm-brand-title {{
    font-size: 1.12rem;
    font-weight: 800;
    color: {SLATE_TEXT};
    letter-spacing: -0.02em;
    line-height: 1.2;
  }}
  .scm-brand-sub {{
    font-size: 0.76rem;
    color: {MUTED_TEXT};
    margin-top: 2px;
  }}
  .scm-top-badges {{
    display: flex;
    align-items: center;
    gap: 0.45rem;
    flex-wrap: wrap;
  }}
  .scm-badge {{
    display: inline-flex;
    align-items: center;
    gap: 0.32rem;
    padding: 0.28rem 0.65rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    border: 1px solid {CARD_BORDER};
    background: {BG_IVORY};
    color: {MUTED_TEXT};
    white-space: nowrap;
  }}
  .scm-badge-green {{
    background: {SOFT_GREEN_BG};
    color: {FOREST_GREEN};
    border-color: #C2DEC9;
  }}

  /* Horizontal underline 5-tab bar */
  .stTabs [data-baseweb="tab-list"] {{
    gap: 0.3rem;
    border-bottom: 1.5px solid {TAB_BORDER};
    padding-bottom: 0;
    margin-bottom: 1rem;
    background: transparent;
  }}
  .stTabs [data-baseweb="tab"] {{
    background: transparent !important;
    border: none !important;
    padding: 0.58rem 0.95rem 0.66rem 0.95rem !important;
    font-size: 0.9rem !important;
    font-weight: 600 !important;
    color: {MUTED_TEXT} !important;
    border-bottom: 2.5px solid transparent !important;
    margin-bottom: -1.5px !important;
    border-radius: 0 !important;
  }}
  .stTabs [aria-selected="true"] {{
    color: {FOREST_GREEN} !important;
    border-bottom: 2.5px solid {FOREST_GREEN} !important;
    font-weight: 700 !important;
  }}
  .stTabs [data-baseweb="tab-highlight"] {{
    display: none !important;
  }}

  /* Interactive Filter Chip Buttons (st.button primary = active Forest Green, secondary = clean white chip) */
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

  /* KPI Grid (4 cards) */
  .scm-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.85rem;
    margin-bottom: 0.95rem;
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
    padding: 0.98rem 1.08rem;
    box-shadow: 0 2px 8px rgba(34, 43, 37, 0.03);
    display: flex;
    flex-direction: column;
    gap: 0.36rem;
    min-height: 116px;
  }}
  .scm-kpi-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
  }}
  .scm-kpi-label {{
    font-size: 0.78rem;
    font-weight: 600;
    color: {MUTED_TEXT};
  }}
  .scm-kpi-icon {{
    width: 31px;
    height: 31px;
    border-radius: 9px;
    background: {SOFT_GREEN_BG};
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .scm-kpi-value {{
    font-size: 1.58rem;
    font-weight: 800;
    color: {SLATE_TEXT};
    letter-spacing: -0.025em;
    line-height: 1.15;
  }}
  .scm-kpi-sub {{
    font-size: 0.72rem;
    color: {MUTED_TEXT};
    line-height: 1.32;
  }}

  /* Generic White Card */
  .scm-card {{
    background: #FFFFFF;
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
    padding: 1.05rem 1.15rem;
    box-shadow: 0 2px 8px rgba(34, 43, 37, 0.03);
    margin-bottom: 0.9rem;
  }}
  .scm-card-head {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 0.75rem;
    margin-bottom: 0.78rem;
    padding-bottom: 0.62rem;
    border-bottom: 1px solid #EFEAE0;
  }}
  .scm-card-title {{
    font-size: 0.98rem;
    font-weight: 700;
    color: {SLATE_TEXT};
    letter-spacing: -0.015em;
  }}
  .scm-card-sub {{
    font-size: 0.74rem;
    color: {MUTED_TEXT};
    margin-top: 2px;
  }}

  /* Regional Horizontal Bar Rows */
  .scm-bar-list {{
    display: flex;
    flex-direction: column;
    gap: 0.54rem;
  }}
  .scm-bar-row {{
    display: grid;
    grid-template-columns: 72px 1fr 124px;
    align-items: center;
    gap: 0.65rem;
  }}
  .scm-bar-label {{
    font-size: 0.82rem;
    font-weight: 700;
    color: {SLATE_TEXT};
    white-space: nowrap;
  }}
  .scm-bar-track {{
    width: 100%;
    height: 16px;
    border-radius: 999px;
    background: #EFE9DD;
    overflow: hidden;
    display: flex;
  }}
  .scm-bar-fill-direct {{
    height: 100%;
    background: {FOREST_GREEN};
    border-radius: 999px 0 0 999px;
  }}
  .scm-bar-fill-consign {{
    height: 100%;
    background: {BRONZE};
  }}
  .scm-bar-metric {{
    text-align: right;
    font-size: 0.76rem;
    color: {SLATE_TEXT};
    font-weight: 700;
    white-space: nowrap;
  }}
  .scm-bar-metric span {{
    color: {MUTED_TEXT};
    font-weight: 500;
  }}
  .scm-legend {{
    display: flex;
    align-items: center;
    gap: 0.8rem;
    font-size: 0.72rem;
    color: {MUTED_TEXT};
    font-weight: 600;
    white-space: nowrap;
  }}
  .scm-dot {{
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 999px;
    margin-right: 4px;
    vertical-align: middle;
  }}

  /* Guardrail Rows — crisp white cards for contrast on Warm Ivory */
  .scm-gr-list {{
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }}
  .scm-gr-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.55rem;
    background: #FFFFFF;
    border: 1px solid #DFD8CA;
    border-radius: 10px;
    padding: 0.58rem 0.76rem;
    box-shadow: 0 1px 3px rgba(34, 43, 37, 0.03);
  }}
  .scm-gr-left {{
    display: flex;
    align-items: center;
    gap: 0.52rem;
    min-width: 0;
  }}
  .scm-gr-text {{
    font-size: 0.79rem;
    font-weight: 600;
    color: {SLATE_TEXT};
    line-height: 1.25;
  }}
  .scm-gr-count {{
    font-size: 0.78rem;
    font-weight: 800;
    color: {SLATE_TEXT};
    white-space: nowrap;
  }}

  /* So What Impact Cards (Tab 5) */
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
    padding: 0.16rem 0.54rem;
    border-radius: 999px;
    font-size: 0.69rem;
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

  /* Footer Strip */
  .scm-footer {{
    margin-top: 0.85rem;
    background: #FFFFFF;
    border: 1px solid {CARD_BORDER};
    border-radius: 12px;
    padding: 0.65rem 1.05rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.8rem;
    flex-wrap: wrap;
    font-size: 0.74rem;
    color: {MUTED_TEXT};
  }}
  .scm-footer strong {{
    color: {SLATE_TEXT};
  }}
</style>
"""
