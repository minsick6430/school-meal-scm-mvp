"""Pydantic v2 schemas for scm-risk-radar compatible with school-meal-scm-mcp."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RiskLevel = Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
ItemAlertLevel = Literal["NORMAL", "WATCH", "WARNING", "CRITICAL"]
ReportStatus = Literal["ok", "mock_fallback", "partial", "error"]
SourceBackend = Literal["live_api", "mock", "hybrid", "unavailable"]
SourceMode = Literal["live_api", "mock", "unavailable"]
UnitBasis = Literal["per_kg", "per_unit", "unknown"]


class KmaGrid(BaseModel):
    nx: int = Field(..., ge=1, le=149)
    ny: int = Field(..., ge=1, le=253)


class RadarScope(BaseModel):
    office_code: str
    office_name: str
    region_hub: str
    kma_grid: KmaGrid
    kamis_country_code: str = Field(
        default="",
        description="KAMIS wholesale market code (e.g. 1101 Seoul) or '' for national average.",
    )


class RiskWeights(BaseModel):
    delivery: float = Field(..., ge=0.0, le=1.0)
    price: float = Field(..., ge=0.0, le=1.0)


class DailyRiskSummary(BaseModel):
    daily_risk_score: float | None = Field(default=None, ge=0.0, le=100.0)
    risk_level: RiskLevel | None = None
    delivery_risk_score: float | None = Field(default=None, ge=0.0, le=100.0)
    price_risk_score: float | None = Field(default=None, ge=0.0, le=100.0)
    weights: RiskWeights
    floor_override_applied: bool = False
    primary_drivers: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)


class WeatherMetrics(BaseModel):
    min_temp_c: float | None = None
    max_temp_c: float | None = None
    tmn_imputed_from_tmp: bool = False
    max_hourly_pcp_mm: float = 0.0
    total_pcp_24h_mm: float = 0.0
    max_hourly_sno_cm: float = 0.0
    total_sno_24h_cm: float = 0.0
    max_wind_ms: float | None = None
    max_pop_pct: int = Field(default=0, ge=0, le=100)
    black_ice_risk_flag: bool = False
    peak_black_ice_risk_flag: bool = False
    peak_risk_dominant: bool = False
    has_open_upper_bound: bool = False


class WeatherSubScores(BaseModel):
    cold_wave: float = Field(default=0.0, ge=0.0, le=100.0)
    heavy_snow: float = Field(default=0.0, ge=0.0, le=100.0)
    precipitation: float = Field(default=0.0, ge=0.0, le=100.0)
    wind_and_ice: float = Field(default=0.0, ge=0.0, le=100.0)


class WeatherAlert(BaseModel):
    code: str
    severity: RiskLevel
    message: str


class WeatherDeliveryRiskSection(BaseModel):
    source_mode: SourceMode
    base_date: str | None = None
    base_time: str | None = None
    forecast_window_kst: str | None = None
    delivery_peak_window_kst: str = "04:00-09:00"
    peak_multiplier_applied: float = 1.0
    metrics: WeatherMetrics = Field(default_factory=WeatherMetrics)
    sub_scores: WeatherSubScores = Field(default_factory=WeatherSubScores)
    alerts: list[WeatherAlert] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None


class IngredientPriceAlertItem(BaseModel):
    item_code: str
    item_name: str
    kind_name: str = ""
    category_code: str
    rank: str = "상품"
    raw_unit: str = ""
    unit_basis: UnitBasis = "unknown"
    basket_weight: float = Field(default=1.0, gt=0.0)
    price_krw: float | None = None
    normalized_price_per_kg: float | None = None
    wow_pct: float | None = None
    mom_pct: float | None = None
    vs_normal_pct: float | None = None
    composite_surge_pct: float | None = None
    item_risk_score: float | None = Field(default=None, ge=0.0, le=100.0)
    alert_level: ItemAlertLevel = "NORMAL"
    anomaly_flag: bool = False
    anomaly_reason: str | None = None


class PriceSurgeRiskSection(BaseModel):
    source_mode: SourceMode
    price_as_of_date: str | None = None
    fallback_days_back: int = Field(default=0, ge=0)
    monitored_count: int = Field(default=0, ge=0)
    valid_count: int = Field(default=0, ge=0)
    anomaly_count: int = Field(default=0, ge=0)
    surge_alert_count: int = Field(default=0, ge=0)
    items: list[IngredientPriceAlertItem] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None


class McpJoinKeys(BaseModel):
    office_code: str
    ym: str
    compatible_mcp_server: str = "school-meal-scm-mcp"
    joinable_tools: list[str] = Field(
        default_factory=lambda: [
            "get_school_profile",
            "get_monthly_meal_summary",
            "search_meal_bids",
        ]
    )


class DailyRiskReport(BaseModel):
    """Unified daily risk report complying with school-meal-scm-mcp common envelope."""

    schema_version: str = "1.0.0"
    basis_year: int
    basis_date: str
    generated_at: str
    status: ReportStatus
    source_backend: SourceBackend
    truncated: bool = False
    data_caveats: list[str] = Field(default_factory=list)
    scope: RadarScope
    summary: DailyRiskSummary
    weather_delivery_risk: WeatherDeliveryRiskSection
    price_surge_risk: PriceSurgeRiskSection
    mcp_join_keys: McpJoinKeys


class IngredientPriceAlertsResponse(BaseModel):
    """Filtered price surge alerts response complying with school-meal-scm-mcp envelope."""

    schema_version: str = "1.0.0"
    basis_year: int
    basis_date: str
    generated_at: str
    status: ReportStatus
    source_backend: SourceBackend
    truncated: bool = False
    data_caveats: list[str] = Field(default_factory=list)
    office_code: str
    price_as_of_date: str | None = None
    fallback_days_back: int = 0
    min_alert_level: ItemAlertLevel = "WATCH"
    total_matched: int = 0
    returned_count: int = 0
    items: list[IngredientPriceAlertItem] = Field(default_factory=list)
    mcp_join_keys: McpJoinKeys
