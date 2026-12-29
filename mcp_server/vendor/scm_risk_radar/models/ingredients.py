"""Monitored core school-meal ingredient basket for KAMIS wholesale price tracking."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IngredientSpec:
    item_code: str
    item_name: str
    category_code: str
    category_name: str
    preferred_rank: str = "상품"
    basket_weight: float = 1.0


# MVP 기본 10개 급식 핵심 모니터링 품목 (KAMIS 도매가 기준)
MONITORED_INGREDIENTS: tuple[IngredientSpec, ...] = (
    IngredientSpec("211", "배추", "200", "채소류", "상품", 1.2),
    IngredientSpec("231", "무", "200", "채소류", "상품", 1.2),
    IngredientSpec("245", "양파", "200", "채소류", "상품", 1.2),
    IngredientSpec("246", "대파", "200", "채소류", "상품", 1.2),
    IngredientSpec("258", "깐마늘(국산)", "200", "채소류", "상품", 1.1),
    IngredientSpec("224", "애호박", "200", "채소류", "상품", 1.0),
    IngredientSpec("111", "쌀", "100", "식량작물", "상품", 1.1),
    IngredientSpec("152", "감자", "100", "식량작물", "상품", 1.1),
    IngredientSpec("411", "사과", "400", "과일류", "상품", 0.9),
    IngredientSpec("514", "계란", "500", "축산물", "특란", 1.1),
)

BASKET_BY_CODE: dict[str, IngredientSpec] = {spec.item_code: spec for spec in MONITORED_INGREDIENTS}
BASKET_BY_NAME: dict[str, IngredientSpec] = {spec.item_name: spec for spec in MONITORED_INGREDIENTS}


def required_category_codes(
    category_filter: list[str] | None = None,
) -> tuple[str, ...]:
    """Return deduplicated KAMIS category codes needed for the monitored basket."""
    allowed = {str(c).strip() for c in category_filter} if category_filter else None
    seen: list[str] = []
    for spec in MONITORED_INGREDIENTS:
        if allowed is not None and spec.category_code not in allowed:
            continue
        if spec.category_code not in seen:
            seen.append(spec.category_code)
    return tuple(seen)
