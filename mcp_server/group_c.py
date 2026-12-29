"""Isolated read-only Group C MCP tools (KMA weather delivery + aT 15156057 wholesale prices).

Design invariants:
  - Strictly read-only (GET only); never touches ``DataStoreLoader`` or ``/app/data``.
  - Reuses existing ``DATA_GO_KR_API_KEY`` environment variable (no new secrets).
  - Defaults ``SCM_RADAR_MODE`` to ``"live"`` so production Cloud Run never fabricates
    mock alerts on outage or missing API keys; returns structured ``status="error"``
    or ``status="partial"`` instead.
  - 100% aligned with the mandatory ``school-meal-scm-mcp`` common envelope:
    ``basis_year``, ``source_backend``, ``data_caveats``, ``truncated``.
  - Masks raw, decoded, and percent-encoded ``DATA_GO_KR_API_KEY`` across all outputs.
"""
from __future__ import annotations

from datetime import date as date_cls, datetime
import json
import os
from typing import Any

import httpx

from .vendor.scm_risk_radar import SCHEMA_VERSION
from .vendor.scm_risk_radar.clients.http_base import RadarAPIError
from .vendor.scm_risk_radar.clients.kamis_client import KamisClient
from .vendor.scm_risk_radar.config import (
    ENV_DATA_GO_KR_API_KEY,
    ENV_SCM_RADAR_MODE,
    KST,
    RadarConfig,
    SUPPORTED_MODES,
    load_config,
)
from .vendor.scm_risk_radar.formatters.briefing import format_item_display_name
from .vendor.scm_risk_radar.mocks.provider import load_mock_kamis_items
from .vendor.scm_risk_radar.models.ingredients import required_category_codes
from .vendor.scm_risk_radar.models.regions import get_region_profile
from .vendor.scm_risk_radar.models.schemas import (
    DailyRiskSummary,
    IngredientPriceAlertItem,
    IngredientPriceAlertsResponse,
    ItemAlertLevel,
    McpJoinKeys,
    PriceSurgeRiskSection,
    RiskWeights,
    WeatherDeliveryRiskSection,
)
from .vendor.scm_risk_radar.normalizers.price_normalizer import normalize_kamis_prices
from .vendor.scm_risk_radar.scoring.daily_radar import DailyRiskRadar, MAX_ITEMS_HARD_CAP
from .vendor.scm_risk_radar.scoring.price_risk import score_price_basket

GROUP_C_DEFAULT_MODE = "live"
GROUP_C_DEFAULT_MAX_ITEMS = 20
GROUP_C_MAX_ITEMS_HARD_CAP = MAX_ITEMS_HARD_CAP  # 50

GROUP_C_COMMON_CAVEATS: tuple[str, ...] = (
    "외부 공공 API(기상청 15084084 · aT 일별 도·소매 가격정보 15156057) 실시간 읽기 전용 조회 결과이며 school-meal-scm-mvp 로컬 DB/Parquet을 변경하지 않습니다.",
    "DATA_GO_KR_API_KEY 원문은 로그·오류·응답 어디에도 노출되지 않습니다.",
)

_ALERT_RANK: dict[str, int] = {
    "NORMAL": 0,
    "WATCH": 1,
    "WARNING": 2,
    "CRITICAL": 3,
}


def _resolve_group_c_config(config: RadarConfig | None = None) -> RadarConfig:
    """Load Group C config with production-safe default ``SCM_RADAR_MODE=live``."""
    if config is not None:
        return config
    raw_mode = os.environ.get(ENV_SCM_RADAR_MODE, "").strip().lower()
    effective_mode = raw_mode if raw_mode in SUPPORTED_MODES else GROUP_C_DEFAULT_MODE
    return load_config(mode_override=effective_mode, environ=os.environ)


def _resolve_now_and_date(
    date_str: str | None,
    now_kst: datetime | None,
) -> tuple[datetime, date_cls]:
    ref_now = (
        now_kst.astimezone(KST)
        if now_kst is not None and now_kst.tzinfo is not None
        else (now_kst.replace(tzinfo=KST) if now_kst is not None else datetime.now(tz=KST))
    )
    if date_str is None or not str(date_str).strip():
        return ref_now, ref_now.date()
    return ref_now, date_cls.fromisoformat(str(date_str).strip())


def _mask_payload(payload: dict[str, Any], config: RadarConfig) -> dict[str, Any]:
    """Final defense-in-depth scrubbing of DATA_GO_KR_API_KEY across serialized JSON."""
    dumped = json.dumps(payload, ensure_ascii=False)
    return json.loads(config.mask(dumped))


def _attach_display_names(
    items_dicts: list[dict[str, Any]],
    item_models: list[IngredientPriceAlertItem],
) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for raw_dict, model in zip(items_dicts, item_models):
        row = dict(raw_dict)
        row["display_name"] = format_item_display_name(model)
        enriched.append(row)
    return enriched


def _build_daily_error_payload(
    *,
    office_code: str,
    ref_now: datetime,
    resolved_date: date_cls,
    error_code: str,
    error_message: str,
    config: RadarConfig,
) -> dict[str, Any]:
    safe_msg = config.mask(error_message)
    norm_office = str(office_code or "B10").strip().upper() or "B10"
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "basis_year": resolved_date.year,
        "basis_date": resolved_date.isoformat(),
        "generated_at": ref_now.isoformat(timespec="seconds"),
        "status": "error",
        "source_backend": "unavailable",
        "truncated": False,
        "error_code": error_code,
        "error_message": safe_msg,
        "data_caveats": [
            f"Group C 리스크 레이더 조회 실패({error_code}): {safe_msg}",
            *GROUP_C_COMMON_CAVEATS,
        ],
        "scope": {
            "office_code": norm_office,
            "office_name": None,
            "region_hub": None,
            "kma_grid": None,
            "kamis_country_code": "",
        },
        "summary": DailyRiskSummary(
            daily_risk_score=None,
            risk_level=None,
            delivery_risk_score=None,
            price_risk_score=None,
            weights=RiskWeights(delivery=0.55, price=0.45),
            floor_override_applied=False,
            primary_drivers=[],
            recommended_actions=[
                "Group C 실시간 API 조회 실패로 점수를 산출하지 못했습니다. DATA_GO_KR_API_KEY 및 입력 파라미터를 점검하세요."
            ],
        ).model_dump(mode="json"),
        "weather_delivery_risk": WeatherDeliveryRiskSection(
            source_mode="unavailable",
            error_code=error_code,
            error_message=safe_msg,
        ).model_dump(mode="json"),
        "price_surge_risk": PriceSurgeRiskSection(
            source_mode="unavailable",
            error_code=error_code,
            error_message=safe_msg,
        ).model_dump(mode="json"),
        "mcp_join_keys": McpJoinKeys(
            office_code=norm_office,
            ym=resolved_date.strftime("%Y-%m"),
        ).model_dump(mode="json"),
    }
    return _mask_payload(payload, config)


def _build_alerts_error_payload(
    *,
    office_code: str,
    ref_now: datetime,
    resolved_date: date_cls,
    min_alert_level: str,
    error_code: str,
    error_message: str,
    config: RadarConfig,
) -> dict[str, Any]:
    safe_msg = config.mask(error_message)
    norm_office = str(office_code or "B10").strip().upper() or "B10"
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "basis_year": resolved_date.year,
        "basis_date": resolved_date.isoformat(),
        "generated_at": ref_now.isoformat(timespec="seconds"),
        "status": "error",
        "source_backend": "unavailable",
        "truncated": False,
        "error_code": error_code,
        "error_message": safe_msg,
        "data_caveats": [
            f"Group C 식자재 가격 경보 조회 실패({error_code}): {safe_msg}",
            *GROUP_C_COMMON_CAVEATS,
        ],
        "office_code": norm_office,
        "price_as_of_date": None,
        "fallback_days_back": 0,
        "min_alert_level": min_alert_level,
        "total_matched": 0,
        "returned_count": 0,
        "items": [],
        "mcp_join_keys": McpJoinKeys(
            office_code=norm_office,
            ym=resolved_date.strftime("%Y-%m"),
        ).model_dump(mode="json"),
    }
    return _mask_payload(payload, config)


def get_daily_scm_risk(
    office_code: str = "B10",
    date: str | None = None,
    *,
    config: RadarConfig | None = None,
    now_kst: datetime | None = None,
    kma_transport: httpx.BaseTransport | None = None,
    kamis_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """교육청 권역별 일일 기상 배송 지연 + 식자재 도매가 급등 종합 리스크 조회 (읽기 전용, Group C)."""
    cfg = _resolve_group_c_config(config)
    fallback_now = (
        now_kst.astimezone(KST)
        if now_kst is not None and now_kst.tzinfo is not None
        else (now_kst.replace(tzinfo=KST) if now_kst is not None else datetime.now(tz=KST))
    )

    try:
        ref_now, resolved_date = _resolve_now_and_date(date, now_kst)
    except ValueError:
        return _build_daily_error_payload(
            office_code=office_code,
            ref_now=fallback_now,
            resolved_date=fallback_now.date(),
            error_code="INVALID_DATE",
            error_message=f"잘못된 date 형식입니다({date!r}). YYYY-MM-DD 형식으로 입력하세요.",
            config=cfg,
        )

    try:
        get_region_profile(office_code)
    except ValueError as exc:
        return _build_daily_error_payload(
            office_code=office_code,
            ref_now=ref_now,
            resolved_date=resolved_date,
            error_code="INVALID_OFFICE_CODE",
            error_message=str(exc),
            config=cfg,
        )

    if cfg.mode == "live" and not cfg.has_data_go_kr_credentials:
        return _build_daily_error_payload(
            office_code=office_code,
            ref_now=ref_now,
            resolved_date=resolved_date,
            error_code="MISSING_API_KEY",
            error_message=(
                f"{ENV_DATA_GO_KR_API_KEY}가 설정되지 않았습니다. "
                "운영 live 모드에서는 Mock 폴백을 수행하지 않으며, Group A 오프라인 도구는 정상 동작합니다."
            ),
            config=cfg,
        )

    try:
        radar = DailyRiskRadar(
            cfg,
            kma_transport=kma_transport,
            kamis_transport=kamis_transport,
            fallback_to_mock_on_live_error=False,
        )
        report = radar.generate_report(
            office_code=office_code,
            target_date=resolved_date,
            now_kst=ref_now,
            max_items=GROUP_C_DEFAULT_MAX_ITEMS,
        )
        payload = report.model_dump(mode="json")
        payload["price_surge_risk"]["items"] = _attach_display_names(
            payload["price_surge_risk"]["items"],
            report.price_surge_risk.items,
        )
        return _mask_payload(payload, cfg)
    except Exception as exc:  # pragma: no cover - defensive isolation barrier
        return _build_daily_error_payload(
            office_code=office_code,
            ref_now=ref_now,
            resolved_date=resolved_date,
            error_code="GROUP_C_UNEXPECTED_ERROR",
            error_message=f"Group C 리스크 계산 중 예기치 않은 오류: {exc}",
            config=cfg,
        )


def get_ingredient_price_alerts(
    office_code: str = "B10",
    date: str | None = None,
    max_items: int = GROUP_C_DEFAULT_MAX_ITEMS,
    *,
    min_alert_level: ItemAlertLevel = "WATCH",
    category_codes: list[str] | None = None,
    config: RadarConfig | None = None,
    now_kst: datetime | None = None,
    kamis_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """대표 품종 고정 단가(KRW/kg), 1주·1개월 등락률, 경보 등급 기준 식자재 도매가 급등 경보 조회 (읽기 전용, Group C).

    Calls only the aT 15156057 price client (never invokes KMA), isolating price
    alerts completely from weather API latency or failures.
    """
    cfg = _resolve_group_c_config(config)
    fallback_now = (
        now_kst.astimezone(KST)
        if now_kst is not None and now_kst.tzinfo is not None
        else (now_kst.replace(tzinfo=KST) if now_kst is not None else datetime.now(tz=KST))
    )

    normalized_level = str(min_alert_level or "WATCH").strip().upper()
    if normalized_level not in _ALERT_RANK:
        return _build_alerts_error_payload(
            office_code=office_code,
            ref_now=fallback_now,
            resolved_date=fallback_now.date(),
            min_alert_level="WATCH",
            error_code="INVALID_ALERT_LEVEL",
            error_message=f"지원하지 않는 min_alert_level({min_alert_level!r})입니다. NORMAL/WATCH/WARNING/CRITICAL 중 선택하세요.",
            config=cfg,
        )

    try:
        ref_now, resolved_date = _resolve_now_and_date(date, now_kst)
    except ValueError:
        return _build_alerts_error_payload(
            office_code=office_code,
            ref_now=fallback_now,
            resolved_date=fallback_now.date(),
            min_alert_level=normalized_level,
            error_code="INVALID_DATE",
            error_message=f"잘못된 date 형식입니다({date!r}). YYYY-MM-DD 형식으로 입력하세요.",
            config=cfg,
        )

    try:
        region = get_region_profile(office_code)
    except ValueError as exc:
        return _build_alerts_error_payload(
            office_code=office_code,
            ref_now=ref_now,
            resolved_date=resolved_date,
            min_alert_level=normalized_level,
            error_code="INVALID_OFFICE_CODE",
            error_message=str(exc),
            config=cfg,
        )

    if cfg.mode == "live" and not cfg.has_price_credentials:
        return _build_alerts_error_payload(
            office_code=region.office_code,
            ref_now=ref_now,
            resolved_date=resolved_date,
            min_alert_level=normalized_level,
            error_code="MISSING_API_KEY",
            error_message=(
                f"{ENV_DATA_GO_KR_API_KEY}가 설정되지 않았습니다. "
                "운영 live 모드에서는 Mock 폴백을 수행하지 않으며, Group A 오프라인 도구는 정상 동작합니다."
            ),
            config=cfg,
        )

    capped_items = max(1, min(int(max_items), GROUP_C_MAX_ITEMS_HARD_CAP))
    req_cats = required_category_codes(category_codes)
    caveats: list[str] = []

    if not region.kamis_country_code:
        caveats.append(
            f"{region.office_name}({region.office_code})은 전용 도매권역 코드가 없어 전국 도매 평균 가격을 적용합니다."
        )

    try:
        if cfg.mode == "mock" or (cfg.mode == "auto" and not cfg.has_price_credentials):
            if cfg.mode == "auto":
                caveats.append(
                    "DATA_GO_KR_API_KEY가 미설정되어 도매가격(data.go.kr 15156057)을 결정론적 Mock 데이터로 대체했습니다."
                )
                status = "mock_fallback"
            else:
                caveats.append("도매가격(data.go.kr 15156057)을 명시적 Mock 모드로 실행했습니다.")
                status = "ok"
            source_backend = "mock"
            as_of_date, fallback_days_back, raw_items = load_mock_kamis_items(
                target_date=resolved_date, category_codes=req_cats
            )
        else:
            client = KamisClient(cfg, transport=kamis_transport)
            fetched = client.fetch_wholesale_prices(
                target_date=resolved_date,
                category_codes=req_cats,
                country_code=region.kamis_country_code,
            )
            source_backend = "live_api"
            status = "ok"
            as_of_date = fetched.price_as_of_date
            fallback_days_back = fetched.fallback_days_back
            raw_items = fetched.items
            if fallback_days_back > 0:
                caveats.append(
                    f"요청일({resolved_date.isoformat()}) 도매시장 휴장/미집계로 직전 영업일({as_of_date}, D-{fallback_days_back}) 가격을 사용했습니다."
                )

        basket = normalize_kamis_prices(
            raw_items,
            category_codes=req_cats,
            target_date=resolved_date,
            sgg_cd=region.kamis_country_code,
        )
        ev = score_price_basket(basket)
        caveats.extend(basket.caveats)
        caveats.extend(GROUP_C_COMMON_CAVEATS)

        min_rank = _ALERT_RANK[normalized_level]
        matched = [
            item
            for item in ev.items
            if not item.anomaly_flag and _ALERT_RANK.get(item.alert_level, 0) >= min_rank
        ]
        truncated = len(matched) > capped_items
        returned_models = matched[:capped_items]

        response = IngredientPriceAlertsResponse(
            schema_version=SCHEMA_VERSION,
            basis_year=resolved_date.year,
            basis_date=resolved_date.isoformat(),
            generated_at=ref_now.isoformat(timespec="seconds"),
            status=status,  # type: ignore[arg-type]
            source_backend=source_backend,  # type: ignore[arg-type]
            truncated=truncated,
            data_caveats=[cfg.mask(c) for c in caveats],
            office_code=region.office_code,
            price_as_of_date=as_of_date,
            fallback_days_back=fallback_days_back,
            min_alert_level=normalized_level,  # type: ignore[arg-type]
            total_matched=len(matched),
            returned_count=len(returned_models),
            items=returned_models,
            mcp_join_keys=McpJoinKeys(
                office_code=region.office_code,
                ym=resolved_date.strftime("%Y-%m"),
            ),
        )
        payload = response.model_dump(mode="json")
        payload["items"] = _attach_display_names(payload["items"], returned_models)
        return _mask_payload(payload, cfg)
    except RadarAPIError as exc:
        return _build_alerts_error_payload(
            office_code=region.office_code,
            ref_now=ref_now,
            resolved_date=resolved_date,
            min_alert_level=normalized_level,
            error_code=exc.code or "PRICE_API_ERROR",
            error_message=str(exc),
            config=cfg,
        )
    except Exception as exc:  # pragma: no cover - defensive isolation barrier
        return _build_alerts_error_payload(
            office_code=region.office_code,
            ref_now=ref_now,
            resolved_date=resolved_date,
            min_alert_level=normalized_level,
            error_code="GROUP_C_UNEXPECTED_ERROR",
            error_message=f"Group C 식자재 경보 조회 중 예기치 않은 오류: {exc}",
            config=cfg,
        )
