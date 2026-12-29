"""Weather-based delivery delay risk scorer (0-100, Max-Dominant Blend + peak multiplier)."""
from __future__ import annotations

from dataclasses import dataclass

from ..models.schemas import RiskLevel, WeatherAlert, WeatherMetrics, WeatherSubScores
from ..normalizers.weather_normalizer import NormalizedWeather

PEAK_MULTIPLIER = 1.10


@dataclass(frozen=True)
class WeatherRiskEvaluation:
    delivery_risk_score: float
    sub_scores: WeatherSubScores
    metrics: WeatherMetrics
    peak_multiplier_applied: float
    alerts: list[WeatherAlert]
    drivers: list[str]


def _score_cold_wave(min_temp_c: float | None) -> float:
    if min_temp_c is None or min_temp_c > -5.0:
        return 0.0
    if min_temp_c <= -15.0:
        return 100.0
    if min_temp_c <= -12.0:
        return 80.0
    if min_temp_c <= -8.0:
        return 50.0
    return 25.0


def _score_heavy_snow(total_sno_24h_cm: float, max_hourly_sno_cm: float) -> float:
    if total_sno_24h_cm <= 0.0 and max_hourly_sno_cm <= 0.0:
        return 0.0
    if total_sno_24h_cm >= 5.0 or max_hourly_sno_cm >= 3.0:
        return 100.0
    if total_sno_24h_cm >= 3.0 or max_hourly_sno_cm >= 2.0:
        return 80.0
    if total_sno_24h_cm >= 1.0 or max_hourly_sno_cm >= 1.0:
        return 55.0
    return 25.0


def _score_precipitation(
    rain_pcp_24h_mm: float,
    max_hourly_rain_mm: float,
    max_pop_pct: int,
    total_sno_24h_cm: float,
) -> float:
    if max_hourly_rain_mm >= 30.0:
        return 100.0
    if rain_pcp_24h_mm >= 50.0 or max_hourly_rain_mm >= 20.0:
        return 90.0
    if rain_pcp_24h_mm >= 20.0 or max_hourly_rain_mm >= 10.0:
        return 65.0
    if rain_pcp_24h_mm >= 5.0 or max_hourly_rain_mm >= 3.0:
        return 35.0
    if rain_pcp_24h_mm > 0.0 or (max_pop_pct >= 60 and total_sno_24h_cm <= 0.0):
        return 15.0
    return 0.0


def _score_wind_and_ice(
    *,
    black_ice: bool,
    peak_black_ice: bool,
    max_wind_ms: float | None,
) -> float:
    ice_score = 70.0 if peak_black_ice else (50.0 if black_ice else 0.0)
    if max_wind_ms is None or max_wind_ms < 9.0:
        wind_score = 0.0
    elif max_wind_ms >= 14.0:
        wind_score = 60.0
    else:
        wind_score = 25.0

    if ice_score > 0.0 and wind_score >= 60.0:
        return 90.0
    return max(ice_score, wind_score)


def _severity_from_subscore(score: float) -> RiskLevel:
    if score >= 80.0:
        return "CRITICAL" if score >= 95.0 else "HIGH"
    if score >= 50.0:
        return "MODERATE"
    return "LOW"


def score_weather_delivery_risk(normalized: NormalizedWeather) -> WeatherRiskEvaluation:
    """Calculate delivery delay risk score (0-100) from normalized KMA weather metrics."""
    m = normalized.metrics

    cold = _score_cold_wave(m.min_temp_c)
    snow = _score_heavy_snow(m.total_sno_24h_cm, m.max_hourly_sno_cm)
    rain = _score_precipitation(
        normalized.rain_pcp_24h_mm,
        normalized.max_hourly_rain_mm,
        m.max_pop_pct,
        m.total_sno_24h_cm,
    )
    ice_wind = _score_wind_and_ice(
        black_ice=m.black_ice_risk_flag,
        peak_black_ice=m.peak_black_ice_risk_flag,
        max_wind_ms=m.max_wind_ms,
    )

    factor_map = {
        "heavy_snow": snow,
        "cold_wave": cold,
        "wind_and_ice": ice_wind,
        "precipitation": rain,
    }
    ordered = sorted(factor_map.items(), key=lambda kv: kv[1], reverse=True)
    dominant_name, w1 = ordered[0]
    other_avg = sum(val for _, val in ordered[1:]) / 3.0
    raw_score = 0.70 * w1 + 0.30 * other_avg

    # Determine if dominant weather risk hits the morning delivery window (04:00-09:00 KST)
    peak_dominant = False
    if w1 >= 25.0:
        if dominant_name == "heavy_snow":
            peak_dominant = normalized.peak_sno_cm > 0.0
        elif dominant_name == "cold_wave":
            peak_dominant = (
                normalized.peak_min_temp_c is not None and normalized.peak_min_temp_c <= -5.0
            )
        elif dominant_name == "precipitation":
            peak_dominant = normalized.peak_rain_mm > 0.0
        elif dominant_name == "wind_and_ice":
            peak_dominant = m.peak_black_ice_risk_flag or (
                normalized.peak_max_wind_ms is not None and normalized.peak_max_wind_ms >= 9.0
            )

    multiplier = PEAK_MULTIPLIER if peak_dominant else 1.0
    final_score = round(min(100.0, raw_score * multiplier), 1)

    alerts: list[WeatherAlert] = []
    drivers: list[str] = []

    if snow >= 25.0:
        peak_note = " (새벽 배송 시간대 집중)" if normalized.peak_sno_cm > 0 else ""
        msg = f"24시간 예상 적설 {m.total_sno_24h_cm:.1f}cm{peak_note}"
        alerts.append(WeatherAlert(code="SNOW_DELIVERY_DELAY", severity=_severity_from_subscore(snow), message=msg))
        drivers.append(msg)

    if cold >= 50.0 and m.min_temp_c is not None:
        msg = f"최저기온 {m.min_temp_c:.1f}°C 한파로 식자재 동해·배송 지연 주의"
        alerts.append(WeatherAlert(code="COLD_WAVE_RISK", severity=_severity_from_subscore(cold), message=msg))
        drivers.append(msg)

    if m.black_ice_risk_flag and m.min_temp_c is not None:
        peak_label = "새벽(04~09시) " if m.peak_black_ice_risk_flag else ""
        msg = f"영하권({m.min_temp_c:.1f}°C)과 강수/적설 동반으로 {peak_label}노면 결빙 위험"
        alerts.append(WeatherAlert(code="BLACK_ICE_RISK", severity=_severity_from_subscore(ice_wind), message=msg))
        drivers.append(msg)

    if rain >= 35.0:
        msg = f"강수량 24h {normalized.rain_pcp_24h_mm:.1f}mm (시간당 최대 {normalized.max_hourly_rain_mm:.1f}mm)"
        alerts.append(WeatherAlert(code="HEAVY_RAIN_RISK", severity=_severity_from_subscore(rain), message=msg))
        drivers.append(msg)

    if m.max_wind_ms is not None and m.max_wind_ms >= 14.0:
        msg = f"최대 풍속 {m.max_wind_ms:.1f}m/s 강풍 주의"
        alerts.append(WeatherAlert(code="STRONG_WIND_RISK", severity="HIGH", message=msg))
        drivers.append(msg)

    updated_metrics = m.model_copy(update={"peak_risk_dominant": peak_dominant})
    sub_scores = WeatherSubScores(
        cold_wave=round(cold, 1),
        heavy_snow=round(snow, 1),
        precipitation=round(rain, 1),
        wind_and_ice=round(ice_wind, 1),
    )

    return WeatherRiskEvaluation(
        delivery_risk_score=final_score,
        sub_scores=sub_scores,
        metrics=updated_metrics,
        peak_multiplier_applied=multiplier,
        alerts=alerts,
        drivers=drivers,
    )
