"""Deterministic mock fixture loaders for keyless and fallback operation."""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from typing import Any

from ..models.regions import RegionProfile

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def load_mock_kma_items(
    *,
    target_date: date,
    region: RegionProfile,
    base_time: str = "0200",
) -> tuple[str, str, list[dict[str, Any]]]:
    """Return deterministic mock KMA forecast items stamped with target_date & grid."""
    fixture_path = _FIXTURES_DIR / "kma_mock_winter.json"
    raw_doc = json.loads(fixture_path.read_text(encoding="utf-8"))
    raw_items = raw_doc["response"]["body"]["items"]["item"]

    base_date_str = target_date.strftime("%Y%m%d")
    stamped_items: list[dict[str, Any]] = []
    for row in raw_items:
        stamped_items.append(
            {
                "baseDate": base_date_str,
                "baseTime": base_time,
                "fcstDate": base_date_str,
                "fcstTime": row["fcstTime"],
                "category": row["category"],
                "fcstValue": row["fcstValue"],
                "nx": region.nx,
                "ny": region.ny,
            }
        )
    return base_date_str, base_time, stamped_items


def load_mock_kamis_items(
    *,
    target_date: date,
    category_codes: tuple[str, ...] | None = None,
) -> tuple[str, int, list[dict[str, Any]]]:
    """Return deterministic mock KAMIS wholesale price items filtered by category."""
    fixture_path = _FIXTURES_DIR / "kamis_mock_wholesale.json"
    raw_doc = json.loads(fixture_path.read_text(encoding="utf-8"))
    raw_items: list[dict[str, Any]] = raw_doc["data"]["item"]

    if category_codes is not None:
        allowed = set(category_codes)
        filtered = [dict(row) for row in raw_items if str(row.get("category_code", "")) in allowed]
    else:
        filtered = [dict(row) for row in raw_items]

    return target_date.isoformat(), 0, filtered
