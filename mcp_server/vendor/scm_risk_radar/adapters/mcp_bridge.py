"""Read-only MCP tool facade compatible with school-meal-scm-mcp Group C.

Returns plain JSON-serializable dicts matching the mandatory common envelope:
  - ``basis_year``
  - ``source_backend``
  - ``data_caveats``
  - ``truncated``
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..config import RadarConfig, load_config
from ..models.schemas import IngredientPriceAlertsResponse, ItemAlertLevel
from ..scoring.daily_radar import DailyRiskRadar, MAX_ITEMS_HARD_CAP

DEFAULT_MAX_ROWS = 20
MAX_ROWS_HARD_CAP = MAX_ITEMS_HARD_CAP

_ALERT_RANK: dict[str, int] = {
    "NORMAL": 0,
    "WATCH": 1,
    "WARNING": 2,
    "CRITICAL": 3,
}


def get_daily_scm_risk(
    office_code: str = "B10",
    target_date: str | None = None,
    max_items: int = DEFAULT_MAX_ROWS,
    *,
    mode: str | None = None,
    config: RadarConfig | None = None,
    now_kst: datetime | None = None,
    radar: DailyRiskRadar | None = None,
) -> dict[str, Any]:
    """교육청 권역별 일일 기상 배송 지연 + 식자재 도매가 급등 리스크 요약 조회 (읽기 전용)."""
    capped_items = max(1, min(int(max_items), MAX_ROWS_HARD_CAP))
    engine = radar or DailyRiskRadar(config or load_config(mode_override=mode))
    report = engine.generate_report(
        office_code=office_code,
        target_date=target_date,
        now_kst=now_kst,
        max_items=capped_items,
    )
    return report.model_dump(mode="json")


def get_ingredient_price_alerts(
    office_code: str = "B10",
    category_codes: list[str] | None = None,
    min_alert_level: ItemAlertLevel = "WATCH",
    max_rows: int = DEFAULT_MAX_ROWS,
    target_date: str | None = None,
    *,
    mode: str | None = None,
    config: RadarConfig | None = None,
    now_kst: datetime | None = None,
    radar: DailyRiskRadar | None = None,
) -> dict[str, Any]:
    """급등 임계치(WATCH 이상)를 초과한 주요 식자재 도매가 경보 목록 조회 (읽기 전용)."""
    normalized_level = str(min_alert_level or "WATCH").strip().upper()
    if normalized_level not in _ALERT_RANK:
        raise ValueError(
            f"Unsupported min_alert_level {min_alert_level!r}. Expected NORMAL, WATCH, WARNING, or CRITICAL."
        )

    capped_rows = max(1, min(int(max_rows), MAX_ROWS_HARD_CAP))
    engine = radar or DailyRiskRadar(config or load_config(mode_override=mode))
    report = engine.generate_report(
        office_code=office_code,
        target_date=target_date,
        now_kst=now_kst,
        category_codes=category_codes,
        max_items=MAX_ROWS_HARD_CAP,
    )

    min_rank = _ALERT_RANK[normalized_level]
    matched = [
        item
        for item in report.price_surge_risk.items
        if not item.anomaly_flag and _ALERT_RANK.get(item.alert_level, 0) >= min_rank
    ]
    truncated = len(matched) > capped_rows
    returned = matched[:capped_rows]

    response = IngredientPriceAlertsResponse(
        schema_version=report.schema_version,
        basis_year=report.basis_year,
        basis_date=report.basis_date,
        generated_at=report.generated_at,
        status=report.status,
        source_backend=report.source_backend,
        truncated=truncated,
        data_caveats=report.data_caveats,
        office_code=report.scope.office_code,
        price_as_of_date=report.price_surge_risk.price_as_of_date,
        fallback_days_back=report.price_surge_risk.fallback_days_back,
        min_alert_level=normalized_level,  # type: ignore[arg-type]
        total_matched=len(matched),
        returned_count=len(returned),
        items=returned,
        mcp_join_keys=report.mcp_join_keys,
    )
    return response.model_dump(mode="json")
