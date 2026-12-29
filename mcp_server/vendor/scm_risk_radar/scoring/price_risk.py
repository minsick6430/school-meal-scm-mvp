"""Wholesale ingredient price surge risk scorer (0-100, weighted mean + top-3 blend)."""
from __future__ import annotations

from dataclasses import dataclass

from ..models.schemas import IngredientPriceAlertItem, ItemAlertLevel
from ..normalizers.price_normalizer import NormalizedPriceBasket

WOW_WEIGHT = 0.45
MOM_WEIGHT = 0.35
NORM_WEIGHT = 0.20

BASKET_MEAN_WEIGHT = 0.60
TOP3_MEAN_WEIGHT = 0.40


@dataclass(frozen=True)
class PriceRiskEvaluation:
    price_risk_score: float
    items: list[IngredientPriceAlertItem]
    surge_alert_count: int
    drivers: list[str]


def _piecewise_surge_score(composite_pct: float) -> float:
    """Map composite positive surge percentage into [0, 100]."""
    if composite_pct <= 5.0:
        return 0.0
    if composite_pct <= 15.0:
        return 40.0 * (composite_pct - 5.0) / 10.0
    if composite_pct <= 30.0:
        return 40.0 + 35.0 * (composite_pct - 15.0) / 15.0
    if composite_pct <= 50.0:
        return 75.0 + 25.0 * (composite_pct - 30.0) / 20.0
    return 100.0


def classify_item_alert_level(score: float | None) -> ItemAlertLevel:
    if score is None or score < 25.0:
        return "NORMAL"
    if score < 55.0:
        return "WATCH"
    if score < 80.0:
        return "WARNING"
    return "CRITICAL"


def score_single_item(item: IngredientPriceAlertItem) -> IngredientPriceAlertItem:
    """Compute composite surge percentage, item risk score, and alert level for one item."""
    if item.anomaly_flag or item.price_krw is None:
        return item.model_copy(
            update={
                "composite_surge_pct": None,
                "item_risk_score": None,
                "alert_level": "NORMAL",
            }
        )

    components: list[tuple[float, float]] = []
    if item.wow_pct is not None:
        components.append((WOW_WEIGHT, max(0.0, item.wow_pct)))
    if item.mom_pct is not None:
        components.append((MOM_WEIGHT, max(0.0, item.mom_pct)))
    if item.vs_normal_pct is not None:
        components.append((NORM_WEIGHT, max(0.0, item.vs_normal_pct)))

    if not components:
        return item.model_copy(
            update={
                "composite_surge_pct": 0.0,
                "item_risk_score": 0.0,
                "alert_level": "NORMAL",
            }
        )

    total_w = sum(w for w, _ in components)
    composite = sum((w / total_w) * val for w, val in components)
    score = round(min(100.0, _piecewise_surge_score(composite)), 1)
    level = classify_item_alert_level(score)

    return item.model_copy(
        update={
            "composite_surge_pct": round(composite, 1),
            "item_risk_score": score,
            "alert_level": level,
        }
    )


def score_price_basket(basket: NormalizedPriceBasket) -> PriceRiskEvaluation:
    """Score all basket items and compute overall wholesale price surge risk (0-100)."""
    scored_items = [score_single_item(item) for item in basket.items]

    # Sort descending by risk score (None/anomalies at bottom)
    scored_items.sort(
        key=lambda x: (
            x.item_risk_score is not None and not x.anomaly_flag,
            x.item_risk_score if x.item_risk_score is not None else -1.0,
            x.item_code,
        ),
        reverse=True,
    )

    valid_scored = [
        item for item in scored_items if not item.anomaly_flag and item.item_risk_score is not None
    ]

    if not valid_scored:
        return PriceRiskEvaluation(
            price_risk_score=0.0,
            items=scored_items,
            surge_alert_count=0,
            drivers=[],
        )

    weight_sum = sum(item.basket_weight for item in valid_scored)
    weighted_mean = sum(item.basket_weight * (item.item_risk_score or 0.0) for item in valid_scored) / weight_sum

    top_scores = [item.item_risk_score or 0.0 for item in valid_scored[:3]]
    top3_mean = sum(top_scores) / len(top_scores)

    basket_score = round(
        min(100.0, BASKET_MEAN_WEIGHT * weighted_mean + TOP3_MEAN_WEIGHT * top3_mean),
        1,
    )

    alerted = [item for item in valid_scored if item.alert_level in ("WATCH", "WARNING", "CRITICAL")]
    drivers: list[str] = []
    for item in alerted[:2]:
        parts: list[str] = []
        if item.wow_pct is not None:
            parts.append(f"1주 전 대비 {item.wow_pct:+.1f}%")
        if item.vs_normal_pct is not None:
            parts.append(f"평년 대비 {item.vs_normal_pct:+.1f}%")
        detail = ", ".join(parts) if parts else f"복합 상승률 +{item.composite_surge_pct:.1f}%"
        drivers.append(f"{item.item_name} 도매가 {detail} ({item.alert_level})")

    return PriceRiskEvaluation(
        price_risk_score=basket_score,
        items=scored_items,
        surge_alert_count=len(alerted),
        drivers=drivers,
    )
