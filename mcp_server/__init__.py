"""Isolated read-only MCP server package (Group A) for school-meal-scm-mvp v3.1.0."""

from .loader import DataStoreLoader, DataStoreConfigError
from .tools import (
    MAX_ROWS_HARD_CAP,
    get_collection_and_quality_status,
    get_monthly_meal_summary,
    get_school_profile,
)

__version__ = "3.1.0"

__all__ = [
    "__version__",
    "MAX_ROWS_HARD_CAP",
    "DataStoreLoader",
    "DataStoreConfigError",
    "get_school_profile",
    "get_monthly_meal_summary",
    "get_collection_and_quality_status",
]
