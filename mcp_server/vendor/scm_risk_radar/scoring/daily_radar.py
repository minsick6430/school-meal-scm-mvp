"""Daily SCM Risk Radar orchestrator combining KMA delivery risk and KAMIS price surge risk."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

import httpx

from .. import SCHEMA_VERSION
from ..clients.http_base import RadarAPIError
from ..clients.kamis_client import KamisClient, KamisFetchResult
from ..clients.kma_client import KmaClient, resolve_kma_base_datetime
from ..config import KST, RadarConfig, load_config
from ..mocks.provider import load_mock_kamis_items, load_mock_kma_items
from ..models.ingredients import required_category_codes
from ..models.regions import OFFICE_REGIONS, get_region_profile
from ..models.schemas import (
    DailyRiskReport,
    DailyRiskSummary,
    KmaGrid,
    McpJoinKeys,
    PriceSurgeRiskSection,
    RadarScope,
    ReportStatus,
    RiskLevel,
    RiskWeights,
    SourceBackend,
    WeatherDeliveryRiskSection,
)
from ..normalizers.price_normalizer import normalize_kamis_prices
from ..normalizers.weather_normalizer import normalize_kma_forecast
from .price_risk import score_price_basket
from .weather_risk import score_weather_delivery_risk

DEFAULT_DELIVERY_WEIGHT = 0.55
DEFAULT_PRICE_WEIGHT = 0.45
FLOOR_OVERRIDE_TRIGGER = 85.0
FLOOR_OVERRIDE_MIN_SCORE = 70.0
MAX_ITEMS_HARD_CAP = 50


def classify_risk_level(score: float | None) -> RiskLevel | None:
    if score is None:
        return None
    if score < 30.0:
        return "LOW"
    if score < 55.0:
        return "MODERATE"
    if score < 75.0:
        return "HIGH"
    return "CRITICAL"


def _recommended_actions_for_level(
    level: RiskLevel | None,
    *,
    delivery_score: float | None,
    price_score: float | None,
) -> list[str]:
    if level is None:
        return ["외부 데이터 소스 장애로 종합 점수를 산출할 수 없습니다. API 상태 및 키 설정을 점검하세요."]
    actions: list[str] = []
    if level == "LOW":
        actions.append("표준 발주 및 정기 새벽 배차 일정을 유지하세요.")
    elif level == "MODERATE":
        if (delivery_score or 0.0) >= 30.0:
            actions.append("새벽 배차 여유시간을 15~30분 확보하고 기상 예보 변화를 모니터링하세요.")
        if (price_score or 0.0) >= 30.0:
            actions.append("급등 주의 품목의 계약단가 및 주간 시세 추이를 점검하세요.")
    elif level == "HIGH":
        if (delivery_score or 0.0) >= 30.0:
            actions.append("익일 새벽 배차 30~60분 조기 출발·전일 선입고 및 결빙 구간 우회를 협의하세요.")
        if (price_score or 0.0) >= 30.0:
            actions.append("급등 채소·식자재의 대체 식단 또는 계약단가 조정을 사전 검토하세요.")
    else:  # CRITICAL
        actions.append("긴급 대체식단 전환 및 비상 조달/배송 지연 사전 고지 절차를 발동하세요.")
        if (delivery_score or 0.0) >= 70.0:
            actions.append("폭설·한파 구간 배송 차량 안전 점검 및 납품 시간 재조정을 즉시 시행하세요.")
        if (price_score or 0.0) >= 70.0:
            actions.append("급등 품목 발주량을 조정하고 대체 품목 긴급 수급을 진행하세요.")
    return actions or ["일일 리스크 모니터링을 유지하세요."]


def _resolve_backend_and_status(
    *,
    weather_mode: str,
    price_mode: str,
    requested_mode: str,
    live_fallback_occurred: bool,
) -> tuple[SourceBackend, ReportStatus]:
    modes = {weather_mode, price_mode}
    if modes == {"unavailable"}:
        return "unavailable", "error"
    if "unavailable" in modes:
        if "live_api" in modes:
            return "hybrid", "partial"
        return "mock", "partial"
    if modes == {"live_api"}:
        return "live_api", "ok"
    if modes == {"mock"}:
        if requested_mode == "mock":
            return "mock", "ok"
        return "mock", "mock_fallback"
    # Mixed live_api + mock
    status: ReportStatus = "mock_fallback" if live_fallback_occurred else "partial"
    return "hybrid", status


class DailyRiskRadar:
    """Read-only daily SCM risk radar combining KMA forecasts and KAMIS wholesale prices."""

    def __init__(
        self,
        config: RadarConfig | None = None,
        *,
        kma_client: KmaClient | None = None,
        kamis_client: KamisClient | None = None,
        kma_transport: httpx.BaseTransport | None = None,
        kamis_transport: httpx.BaseTransport | None = None,
        delivery_weight: float = DEFAULT_DELIVERY_WEIGHT,
        price_weight: float = DEFAULT_PRICE_WEIGHT,
        fallback_to_mock_on_live_error: bool = False,
    ) -> None:
        if abs((delivery_weight + price_weight) - 1.0) > 1e-6:
            raise ValueError("delivery_weight + price_weight must equal 1.0")
        self._config = config or load_config()
        self._kma = kma_client or KmaClient(self._config, transport=kma_transport)
        self._kamis = kamis_client or KamisClient(self._config, transport=kamis_transport)
        self._delivery_weight = delivery_weight
        self._price_weight = price_weight
        self._fallback_to_mock_on_live_error = fallback_to_mock_on_live_error

    def _run_weather(
        self,
        *,
        region: Any,
        target_date: date,
        now_kst: datetime,
    ) -> tuple[WeatherDeliveryRiskSection, float | None, list[str], list[str], bool]:
        mode = self._config.mode
        caveats: list[str] = []
        used_fallback = False

        if mode == "mock" or (mode == "auto" and not self._config.has_kma_credentials):
            if mode == "auto":
                used_fallback = True
                caveats.append(
                    "DATA_GO_KR_API_KEY가 .env에 미설정되어 기상청 단기예보를 결정론적 Mock 데이터로 대체했습니다."
                )
            else:
                caveats.append("기상청 단기예보를 명시적 Mock 모드로 실행했습니다.")
            base_date, base_time, raw_items = load_mock_kma_items(
                target_date=target_date, region=region
            )
            norm = normalize_kma_forecast(
                raw_items,
                target_date=target_date,
                base_date=base_date,
                base_time=base_time,
            )
            ev = score_weather_delivery_risk(norm)
            caveats.extend(norm.caveats)
            section = WeatherDeliveryRiskSection(
                source_mode="mock",
                base_date=base_date,
                base_time=base_time,
                forecast_window_kst=norm.forecast_window_kst,
                peak_multiplier_applied=ev.peak_multiplier_applied,
                metrics=ev.metrics,
                sub_scores=ev.sub_scores,
                alerts=ev.alerts,
            )
            return section, ev.delivery_risk_score, ev.drivers, caveats, used_fallback

        # Live KMA fetch
        try:
            base_date, base_time = resolve_kma_base_datetime(now_kst)
            fetched = self._kma.fetch_forecast(
                nx=region.nx,
                ny=region.ny,
                base_date=base_date,
                base_time=base_time,
            )
            norm = normalize_kma_forecast(
                fetched.items,
                target_date=target_date,
                base_date=fetched.base_date,
                base_time=fetched.base_time,
            )
            ev = score_weather_delivery_risk(norm)
            caveats.extend(norm.caveats)
            section = WeatherDeliveryRiskSection(
                source_mode="live_api",
                base_date=fetched.base_date,
                base_time=fetched.base_time,
                forecast_window_kst=norm.forecast_window_kst,
                peak_multiplier_applied=ev.peak_multiplier_applied,
                metrics=ev.metrics,
                sub_scores=ev.sub_scores,
                alerts=ev.alerts,
            )
            return section, ev.delivery_risk_score, ev.drivers, caveats, False
        except RadarAPIError as exc:
            safe_err = self._config.mask(str(exc))
            if mode == "auto" and self._fallback_to_mock_on_live_error:
                used_fallback = True
                caveats.append(
                    f"기상청 단기예보 실시간 조회 실패({exc.code}: {safe_err})로 결정론적 Mock 데이터로 폴백했습니다."
                )
                base_date, base_time, raw_items = load_mock_kma_items(
                    target_date=target_date, region=region
                )
                norm = normalize_kma_forecast(
                    raw_items,
                    target_date=target_date,
                    base_date=base_date,
                    base_time=base_time,
                )
                ev = score_weather_delivery_risk(norm)
                caveats.extend(norm.caveats)
                section = WeatherDeliveryRiskSection(
                    source_mode="mock",
                    base_date=base_date,
                    base_time=base_time,
                    forecast_window_kst=norm.forecast_window_kst,
                    peak_multiplier_applied=ev.peak_multiplier_applied,
                    metrics=ev.metrics,
                    sub_scores=ev.sub_scores,
                    alerts=ev.alerts,
                    error_code=exc.code,
                    error_message=safe_err,
                )
                return section, ev.delivery_risk_score, ev.drivers, caveats, used_fallback

            caveats.append(
                f"기상청 단기예보 조회 실패({exc.code}: {safe_err})로 배송 리스크 점수를 산출하지 못했습니다(부분 결과)."
            )
            section = WeatherDeliveryRiskSection(
                source_mode="unavailable",
                error_code=exc.code,
                error_message=safe_err,
            )
            return section, None, [], caveats, False

    def _run_price(
        self,
        *,
        region: Any,
        target_date: date,
        category_codes: tuple[str, ...],
        max_items: int,
        kamis_cache: dict[tuple[str, tuple[str, ...], str], KamisFetchResult | RadarAPIError] | None = None,
    ) -> tuple[PriceSurgeRiskSection, float | None, list[str], list[str], bool, bool]:
        mode = self._config.mode
        caveats: list[str] = []
        used_fallback = False

        if not region.kamis_country_code:
            caveats.append(
                f"{region.office_name}({region.office_code})은 KAMIS 전용 도매권역 코드가 없어 전국 도매 평균 가격을 적용합니다."
            )

        if mode == "mock" or (mode == "auto" and not self._config.has_price_credentials):
            if mode == "auto":
                used_fallback = True
                caveats.append(
                    "DATA_GO_KR_API_KEY가 .env에 미설정되어 도매가격(data.go.kr 15156057)을 결정론적 Mock 데이터로 대체했습니다."
                )
            else:
                caveats.append("도매가격(data.go.kr 15156057)을 명시적 Mock 모드로 실행했습니다.")
            as_of, days_back, raw_items = load_mock_kamis_items(
                target_date=target_date, category_codes=category_codes
            )
            basket = normalize_kamis_prices(raw_items, category_codes=category_codes)
            ev = score_price_basket(basket)
            caveats.extend(basket.caveats)
            truncated = len(ev.items) > max_items
            section = PriceSurgeRiskSection(
                source_mode="mock",
                price_as_of_date=as_of,
                fallback_days_back=days_back,
                monitored_count=basket.monitored_count,
                valid_count=basket.valid_count,
                anomaly_count=basket.anomaly_count,
                surge_alert_count=ev.surge_alert_count,
                items=ev.items[:max_items],
            )
            return section, ev.price_risk_score, ev.drivers, caveats, used_fallback, truncated

        cache_key = (target_date.isoformat(), category_codes, "")
        try:
            if kamis_cache is not None and cache_key in kamis_cache:
                cached = kamis_cache[cache_key]
                if isinstance(cached, RadarAPIError):
                    raise cached
                fetched = cached
            else:
                try:
                    fetched = self._kamis.fetch_wholesale_prices(
                        target_date=target_date,
                        category_codes=category_codes,
                        country_code=region.kamis_country_code,
                    )
                except RadarAPIError as exc:
                    if kamis_cache is not None:
                        kamis_cache[cache_key] = exc
                    raise
                if kamis_cache is not None:
                    kamis_cache[cache_key] = fetched
            if fetched.fallback_days_back > 0:
                caveats.append(
                    f"요청일({target_date.isoformat()}) 도매시장 휴장/미집계로 직전 영업일({fetched.price_as_of_date}, D-{fetched.fallback_days_back}) 가격을 사용했습니다."
                )
            basket = normalize_kamis_prices(
                fetched.items,
                category_codes=category_codes,
                target_date=target_date,
                sgg_cd=region.kamis_country_code,
            )
            ev = score_price_basket(basket)
            caveats.extend(basket.caveats)
            truncated = len(ev.items) > max_items
            section = PriceSurgeRiskSection(
                source_mode="live_api",
                price_as_of_date=fetched.price_as_of_date,
                fallback_days_back=fetched.fallback_days_back,
                monitored_count=basket.monitored_count,
                valid_count=basket.valid_count,
                anomaly_count=basket.anomaly_count,
                surge_alert_count=ev.surge_alert_count,
                items=ev.items[:max_items],
            )
            return section, ev.price_risk_score, ev.drivers, caveats, False, truncated
        except RadarAPIError as exc:
            safe_err = self._config.mask(str(exc))
            if mode == "auto" and self._fallback_to_mock_on_live_error:
                used_fallback = True
                caveats.append(
                    f"KAMIS 도매가격 실시간 조회 실패({exc.code}: {safe_err})로 결정론적 Mock 데이터로 폴백했습니다."
                )
                as_of, days_back, raw_items = load_mock_kamis_items(
                    target_date=target_date, category_codes=category_codes
                )
                basket = normalize_kamis_prices(raw_items, category_codes=category_codes)
                ev = score_price_basket(basket)
                caveats.extend(basket.caveats)
                truncated = len(ev.items) > max_items
                section = PriceSurgeRiskSection(
                    source_mode="mock",
                    price_as_of_date=as_of,
                    fallback_days_back=days_back,
                    monitored_count=basket.monitored_count,
                    valid_count=basket.valid_count,
                    anomaly_count=basket.anomaly_count,
                    surge_alert_count=ev.surge_alert_count,
                    items=ev.items[:max_items],
                    error_code=exc.code,
                    error_message=safe_err,
                )
                return section, ev.price_risk_score, ev.drivers, caveats, used_fallback, truncated

            caveats.append(
                f"KAMIS 도매가격 조회 실패({exc.code}: {safe_err})로 식자재 가격 리스크 점수를 산출하지 못했습니다(부분 결과)."
            )
            section = PriceSurgeRiskSection(
                source_mode="unavailable",
                error_code=exc.code,
                error_message=safe_err,
            )
            return section, None, [], caveats, False, False

    def generate_report(
        self,
        *,
        office_code: str = "B10",
        target_date: date | str | None = None,
        now_kst: datetime | None = None,
        category_codes: list[str] | None = None,
        max_items: int = 20,
        _kamis_cache: dict[tuple[str, tuple[str, ...], str], KamisFetchResult | RadarAPIError] | None = None,
    ) -> DailyRiskReport:
        """Produce a complete, read-only DailyRiskReport for an education office region."""
        region = get_region_profile(office_code)
        ref_now = (
            now_kst.astimezone(KST)
            if now_kst is not None and now_kst.tzinfo is not None
            else (now_kst.replace(tzinfo=KST) if now_kst is not None else datetime.now(tz=KST))
        )

        if target_date is None:
            resolved_date = ref_now.date()
        elif isinstance(target_date, str):
            resolved_date = date.fromisoformat(target_date.strip())
        else:
            resolved_date = target_date

        capped_max_items = max(1, min(int(max_items), MAX_ITEMS_HARD_CAP))
        req_cats = required_category_codes(category_codes)

        weather_sec, delivery_score, weather_drivers, w_caveats, w_fb = self._run_weather(
            region=region,
            target_date=resolved_date,
            now_kst=ref_now,
        )
        price_sec, price_score, price_drivers, p_caveats, p_fb, truncated = self._run_price(
            region=region,
            target_date=resolved_date,
            category_codes=req_cats,
            max_items=capped_max_items,
            kamis_cache=_kamis_cache,
        )

        # Combine daily score with Floor Override and partial-availability renormalization
        floor_override = False
        if delivery_score is not None and price_score is not None:
            eff_w_delivery, eff_w_price = self._delivery_weight, self._price_weight
            base_score = eff_w_delivery * delivery_score + eff_w_price * price_score
            if max(delivery_score, price_score) >= FLOOR_OVERRIDE_TRIGGER and base_score < FLOOR_OVERRIDE_MIN_SCORE:
                daily_score: float | None = FLOOR_OVERRIDE_MIN_SCORE
                floor_override = True
            else:
                daily_score = round(min(100.0, base_score), 1)
        elif delivery_score is not None:
            eff_w_delivery, eff_w_price = 1.0, 0.0
            daily_score = delivery_score
        elif price_score is not None:
            eff_w_delivery, eff_w_price = 0.0, 1.0
            daily_score = price_score
        else:
            eff_w_delivery, eff_w_price = self._delivery_weight, self._price_weight
            daily_score = None

        risk_level = classify_risk_level(daily_score)
        if weather_drivers and price_drivers:
            drivers = (weather_drivers[:2] + price_drivers[:1])[:3]
        else:
            drivers = (weather_drivers + price_drivers)[:3]
        actions = _recommended_actions_for_level(
            risk_level, delivery_score=delivery_score, price_score=price_score
        )

        source_backend, status = _resolve_backend_and_status(
            weather_mode=weather_sec.source_mode,
            price_mode=price_sec.source_mode,
            requested_mode=self._config.mode,
            live_fallback_occurred=(w_fb or p_fb),
        )

        caveats = [
            *(self._config.mask(c) for c in w_caveats),
            *(self._config.mask(c) for c in p_caveats),
            "외부 공공 API 실시간 읽기 전용 조회 결과이며 school-meal-scm-mvp 로컬 DB를 변경하지 않습니다.",
            "DATA_GO_KR_API_KEY 원문은 로그·오류·응답 어디에도 노출되지 않습니다.",
        ]

        return DailyRiskReport(
            schema_version=SCHEMA_VERSION,
            basis_year=resolved_date.year,
            basis_date=resolved_date.isoformat(),
            generated_at=ref_now.isoformat(timespec="seconds"),
            status=status,
            source_backend=source_backend,
            truncated=truncated,
            data_caveats=caveats,
            scope=RadarScope(
                office_code=region.office_code,
                office_name=region.office_name,
                region_hub=region.region_hub,
                kma_grid=KmaGrid(nx=region.nx, ny=region.ny),
                kamis_country_code=region.kamis_country_code,
            ),
            summary=DailyRiskSummary(
                daily_risk_score=daily_score,
                risk_level=risk_level,
                delivery_risk_score=delivery_score,
                price_risk_score=price_score,
                weights=RiskWeights(delivery=eff_w_delivery, price=eff_w_price),
                floor_override_applied=floor_override,
                primary_drivers=drivers,
                recommended_actions=actions,
            ),
            weather_delivery_risk=weather_sec,
            price_surge_risk=price_sec,
            mcp_join_keys=McpJoinKeys(
                office_code=region.office_code,
                ym=resolved_date.strftime("%Y-%m"),
            ),
        )

    def generate_batch_reports(
        self,
        *,
        office_codes: list[str] | tuple[str, ...] | None = None,
        all_offices: bool = False,
        target_date: date | str | None = None,
        now_kst: datetime | None = None,
        category_codes: list[str] | None = None,
        max_items: int = 20,
    ) -> list[DailyRiskReport]:
        """Scan multiple education offices (or all 17) and sort descending by daily_risk_score."""
        if all_offices:
            codes = list(OFFICE_REGIONS.keys())
        elif office_codes:
            seen: set[str] = set()
            codes = []
            for raw in office_codes:
                normalized = str(raw).strip().upper()
                if normalized and normalized not in seen:
                    seen.add(normalized)
                    codes.append(normalized)
        else:
            codes = ["B10"]

        ref_now = (
            now_kst.astimezone(KST)
            if now_kst is not None and now_kst.tzinfo is not None
            else (now_kst.replace(tzinfo=KST) if now_kst is not None else datetime.now(tz=KST))
        )

        kamis_cache: dict[tuple[str, tuple[str, ...], str], KamisFetchResult | RadarAPIError] = {}
        reports = [
            self.generate_report(
                office_code=code,
                target_date=target_date,
                now_kst=ref_now,
                category_codes=category_codes,
                max_items=max_items,
                _kamis_cache=kamis_cache,
            )
            for code in codes
        ]
        reports.sort(
            key=lambda r: (
                r.summary.daily_risk_score is None,
                -(r.summary.daily_risk_score if r.summary.daily_risk_score is not None else -1.0),
                r.scope.office_code,
            )
        )
        return reports


def generate_daily_risk_report(
    *,
    office_code: str = "B10",
    target_date: date | str | None = None,
    mode: str | None = None,
    config: RadarConfig | None = None,
    now_kst: datetime | None = None,
    max_items: int = 20,
    fallback_to_mock_on_live_error: bool = False,
) -> DailyRiskReport:
    """Convenience function to generate a DailyRiskReport in one call."""
    resolved_cfg = config or load_config(mode_override=mode)
    radar = DailyRiskRadar(
        resolved_cfg,
        fallback_to_mock_on_live_error=fallback_to_mock_on_live_error,
    )
    return radar.generate_report(
        office_code=office_code,
        target_date=target_date,
        now_kst=now_kst,
        max_items=max_items,
    )
