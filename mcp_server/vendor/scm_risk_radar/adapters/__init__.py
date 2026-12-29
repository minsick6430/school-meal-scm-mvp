"""Read-only adapter bridge for future school-meal-scm-mcp Group C integration."""
from __future__ import annotations

from .mcp_bridge import (
    DEFAULT_MAX_ROWS,
    MAX_ROWS_HARD_CAP,
    get_daily_scm_risk,
    get_ingredient_price_alerts,
)

__all__ = [
    "DEFAULT_MAX_ROWS",
    "MAX_ROWS_HARD_CAP",
    "get_daily_scm_risk",
    "get_ingredient_price_alerts",
]
