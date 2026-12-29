"""KMA short-term forecast normalizer: PCP/SNO text parsing, sentinel filtering, 24h+ peak window."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import Any

from ..config import KST
from ..models.schemas import WeatherMetrics

# School-meal morning delivery peak window: 04:00 ~ 09:00 KST (inclusive)
PEAK_START_HOUR = 4
PEAK_END_HOUR = 9
FORWARD_HORIZON_HOURS = 24

_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*~\s*(\d+(?:\.\d+)?)")
_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class NormalizedWeather:
    metrics: WeatherMetrics
    rain_pcp_24h_mm: float
    max_hourly_rain_mm: float
    peak_min_temp_c: float | None
    peak_sno_cm: float
    peak_max_hourly_sno_cm: float
    peak_rain_mm: float
    peak_max_hourly_rain_mm: float
    peak_max_wind_ms: float | None
    forecast_window_kst: str | None
    caveats: list[str]


def parse_kma_pcp(raw_value: Any) -> tuple[float, bool]:
    """Parse KMA 1-hour precipitation string into (mm_per_hour, is_open_upper_bound)."""
    text = str(raw_value or "").strip()
    if not text or text in ("강수없음", "-", "0", "0.0"):
        return 0.0, False
    if "미만" in text:
        match = _NUM_RE.search(text)
        upper = float(match.group(1)) if match else 1.0
        return round(upper * 0.5, 2), False
    range_match = _RANGE_RE.search(text)
    if range_match:
        low, high = float(range_match.group(1)), float(range_match.group(2))
        return round((low + high) * 0.5, 2), False
    if "이상" in text:
        match = _NUM_RE.search(text)
        val = float(match.group(1)) if match else 50.0
        return val, True
    match = _NUM_RE.search(text)
    if match:
        return float(match.group(1)), False
    return 0.0, False


def parse_kma_sno(raw_value: Any) -> tuple[float, bool]:
    """Parse KMA 1-hour snowfall string into (cm_per_hour, is_open_upper_bound)."""
    text = str(raw_value or "").strip()
    if not text or text in ("적설없음", "-", "0", "0.0"):
        return 0.0, False
    if "미만" in text:
        match = _NUM_RE.search(text)
        upper = float(match.group(1)) if match else 1.0
        if abs(upper - 0.5) < 1e-6:
            return 0.3, False
        return round(upper * 0.5, 2), False
    range_match = _RANGE_RE.search(text)
    if range_match:
        low, high = float(range_match.group(1)), float(range_match.group(2))
        return round((low + high) * 0.5, 2), False
    if "이상" in text:
        match = _NUM_RE.search(text)
        val = float(match.group(1)) if match else 5.0
        return val, True
    match = _NUM_RE.search(text)
    if match:
        return float(match.group(1)), False
    return 0.0, False


def _parse_temp(raw_value: Any) -> float | None:
    try:
        val = float(str(raw_value).strip())
    except (TypeError, ValueError):
        return None
    if val <= -90.0 or val >= 90.0:
        return None
    return val


def _parse_wind(raw_value: Any) -> float | None:
    try:
        val = float(str(raw_value).strip())
    except (TypeError, ValueError):
        return None
    if val < 0.0 or val >= 900.0:
        return None
    return val


def _parse_pop(raw_value: Any) -> int | None:
    try:
        val = int(round(float(str(raw_value).strip())))
    except (TypeError, ValueError):
        return None
    if val < 0 or val >= 900:
        return None
    return max(0, min(100, val))


def _parse_kst_slot(fcst_date: str, fcst_time: str) -> datetime | None:
    try:
        return datetime.strptime(f"{fcst_date}{fcst_time}", "%Y%m%d%H%M").replace(tzinfo=KST)
    except ValueError:
        return None


def _resolve_base_datetime(
    items: list[dict[str, Any]],
    *,
    base_date: str | None,
    base_time: str | None,
) -> tuple[str | None, str | None, datetime | None]:
    b_date = str(base_date or "").strip()
    b_time = str(base_time or "").strip().zfill(4) if base_time else ""
    if not b_date or not b_time:
        for row in items:
            cand_date = str(row.get("baseDate", "")).strip()
            cand_time = str(row.get("baseTime", "")).strip().zfill(4) if row.get("baseTime") else ""
            if cand_date and cand_time:
                b_date, b_time = cand_date, cand_time
                break
    if b_date and b_time:
        return b_date, b_time, _parse_kst_slot(b_date, b_time)
    return None, None, None


def _compute_operational_window(base_dt: datetime) -> tuple[datetime, datetime]:
    """Compute forward window [base_dt, end_dt] covering >=24h and the next full 04:00~09:00 peak."""
    horizon_24h = base_dt + timedelta(hours=FORWARD_HORIZON_HOURS)
    if base_dt.hour >= PEAK_START_HOUR:
        next_peak_end = datetime(
            base_dt.year, base_dt.month, base_dt.day, PEAK_END_HOUR, 0, tzinfo=KST
        ) + timedelta(days=1)
    else:
        next_peak_end = datetime(
            base_dt.year, base_dt.month, base_dt.day, PEAK_END_HOUR, 0, tzinfo=KST
        )
    return base_dt, max(horizon_24h, next_peak_end)


def _max_rolling_24h_sum(series: list[tuple[datetime, float]]) -> float:
    """Return the maximum sum over any 24-hour window (equals total sum when span <= 24h)."""
    if not series:
        return 0.0
    if len(series) == 1:
        return series[0][1]
    if (series[-1][0] - series[0][0]) <= timedelta(hours=FORWARD_HORIZON_HOURS):
        return sum(val for _, val in series)

    best = 0.0
    left = 0
    running = 0.0
    for right, (r_dt, r_val) in enumerate(series):
        running += r_val
        while left <= right and (r_dt - series[left][0]) >= timedelta(hours=FORWARD_HORIZON_HOURS):
            running -= series[left][1]
            left += 1
        if running > best:
            best = running
    return best


def normalize_kma_forecast(
    items: list[dict[str, Any]],
    *,
    target_date: date,
    base_date: str | None = None,
    base_time: str | None = None,
) -> NormalizedWeather:
    """Normalize raw KMA forecast rows into structured metrics covering >=24h and next 04:00~09:00 peak."""
    target_ymd = target_date.strftime("%Y%m%d")
    caveats: list[str] = []

    resolved_bdate, resolved_btime, base_dt = _resolve_base_datetime(
        items, base_date=base_date, base_time=base_time
    )

    # Use forward operational window (>=24h + full next 04:00~09:00 peak) when querying
    # for base_dt's day or midnight-rollover day (e.g. base_time=2300 for D+1).
    use_forward_window = False
    if base_dt is not None:
        is_same_day = target_date == base_dt.date()
        is_midnight_rollover = (
            base_dt.hour == 23 and target_date == (base_dt.date() + timedelta(days=1))
        )
        use_forward_window = is_same_day or is_midnight_rollover

    target_rows: list[dict[str, Any]] = []
    if use_forward_window and base_dt is not None:
        win_start, win_end = _compute_operational_window(base_dt)
        for row in items:
            f_date = str(row.get("fcstDate", "")).strip()
            f_time = str(row.get("fcstTime", "")).strip().zfill(4)
            slot_dt = _parse_kst_slot(f_date, f_time)
            if slot_dt is not None and win_start <= slot_dt <= win_end:
                target_rows.append(row)

    if not target_rows:
        target_rows = [row for row in items if str(row.get("fcstDate", "")).strip() == target_ymd]

    if not target_rows:
        target_rows = list(items)
        caveats.append(
            f"기상청 예보에 기준일({target_date.isoformat()}) 슬롯이 없어 가용 예보 구간 전체로 집계했습니다."
        )

    slots: dict[datetime, dict[str, Any]] = {}
    for row in target_rows:
        f_date = str(row.get("fcstDate", "")).strip()
        f_time = str(row.get("fcstTime", "")).strip().zfill(4)
        cat = str(row.get("category", "")).strip().upper()
        slot_dt = _parse_kst_slot(f_date, f_time)
        if slot_dt is None or not cat:
            continue
        slots.setdefault(slot_dt, {})[cat] = row.get("fcstValue")

    ordered_dts = sorted(slots.keys())
    forecast_window_kst: str | None = None
    if ordered_dts:
        start_iso = ordered_dts[0].isoformat(timespec="minutes")
        end_iso = ordered_dts[-1].isoformat(timespec="minutes")
        forecast_window_kst = f"{start_iso}/{end_iso}"
        if (
            use_forward_window
            and resolved_bdate
            and resolved_btime
            and ordered_dts[-1].date() > target_date
        ):
            caveats.append(
                f"기상청 발표시각({resolved_bdate} {resolved_btime}) 기준 익일 새벽 배송 피크(04:00~09:00)를 "
                f"포함해 향후 24시간 이상 예보 구간({forecast_window_kst})으로 집계했습니다."
            )

    tmn_values: list[float] = []
    tmx_values: list[float] = []
    tmp_values: list[float] = []
    wind_values: list[float] = []
    pop_values: list[int] = []

    pcp_series: list[tuple[datetime, float]] = []
    rain_series: list[tuple[datetime, float]] = []
    sno_series: list[tuple[datetime, float]] = []

    max_pcp = 0.0
    max_rain_1h = 0.0
    max_sno = 0.0
    has_open_upper = False

    peak_temps: list[float] = []
    peak_winds: list[float] = []
    peak_sno = 0.0
    peak_max_sno = 0.0
    peak_rain = 0.0
    peak_max_rain = 0.0
    peak_precip_any = False

    for slot_dt in ordered_dts:
        cats = slots[slot_dt]
        is_peak = PEAK_START_HOUR <= slot_dt.hour <= PEAK_END_HOUR

        pty = str(cats.get("PTY", "0")).strip()
        tmp = _parse_temp(cats.get("TMP"))
        tmn = _parse_temp(cats.get("TMN"))
        tmx = _parse_temp(cats.get("TMX"))
        wsd = _parse_wind(cats.get("WSD"))
        pop = _parse_pop(cats.get("POP"))

        if tmp is not None:
            tmp_values.append(tmp)
            if is_peak:
                peak_temps.append(tmp)
        if tmn is not None:
            tmn_values.append(tmn)
        if tmx is not None:
            tmx_values.append(tmx)
        if wsd is not None:
            wind_values.append(wsd)
            if is_peak:
                peak_winds.append(wsd)
        if pop is not None:
            pop_values.append(pop)

        pcp_val, pcp_open = parse_kma_pcp(cats.get("PCP"))
        sno_val, sno_open = parse_kma_sno(cats.get("SNO"))
        has_open_upper = has_open_upper or pcp_open or sno_open

        pcp_series.append((slot_dt, pcp_val))
        sno_series.append((slot_dt, sno_val))
        max_pcp = max(max_pcp, pcp_val)
        max_sno = max(max_sno, sno_val)

        # Exclude pure snow (PTY == 3) from rainfall scoring to prevent double counting
        is_pure_snow = pty == "3"
        if not is_pure_snow:
            rain_series.append((slot_dt, pcp_val))
            max_rain_1h = max(max_rain_1h, pcp_val)

        if is_peak:
            peak_sno += sno_val
            peak_max_sno = max(peak_max_sno, sno_val)
            if not is_pure_snow:
                peak_rain += pcp_val
                peak_max_rain = max(peak_max_rain, pcp_val)
            if pcp_val > 0 or sno_val > 0 or pty in ("1", "2", "3", "4"):
                peak_precip_any = True

    total_pcp = _max_rolling_24h_sum(pcp_series)
    rain_pcp_24h = _max_rolling_24h_sum(rain_series)
    total_sno = _max_rolling_24h_sum(sno_series)

    tmn_imputed = False
    if tmn_values:
        min_temp_c: float | None = min(tmn_values)
    elif tmp_values:
        min_temp_c = min(tmp_values)
        tmn_imputed = True
        caveats.append(
            f"기상청 단기예보에서 TMN이 생략되어 시간별 TMP 최솟값({min_temp_c:.1f}°C)으로 보정했습니다."
        )
    else:
        min_temp_c = None

    if tmx_values:
        max_temp_c: float | None = max(tmx_values)
    elif tmp_values:
        max_temp_c = max(tmp_values)
    else:
        max_temp_c = None

    peak_min_temp = min(peak_temps) if peak_temps else None
    black_ice = bool((total_pcp > 0 or total_sno > 0) and (min_temp_c is not None and min_temp_c <= 0.0))
    peak_black_ice = bool(peak_precip_any and (peak_min_temp is not None and peak_min_temp <= 0.0))

    metrics = WeatherMetrics(
        min_temp_c=round(min_temp_c, 1) if min_temp_c is not None else None,
        max_temp_c=round(max_temp_c, 1) if max_temp_c is not None else None,
        tmn_imputed_from_tmp=tmn_imputed,
        max_hourly_pcp_mm=round(max_pcp, 2),
        total_pcp_24h_mm=round(total_pcp, 2),
        max_hourly_sno_cm=round(max_sno, 2),
        total_sno_24h_cm=round(total_sno, 2),
        max_wind_ms=round(max(wind_values), 1) if wind_values else None,
        max_pop_pct=max(pop_values) if pop_values else 0,
        black_ice_risk_flag=black_ice,
        peak_black_ice_risk_flag=peak_black_ice,
        has_open_upper_bound=has_open_upper,
    )

    return NormalizedWeather(
        metrics=metrics,
        rain_pcp_24h_mm=round(rain_pcp_24h, 2),
        max_hourly_rain_mm=round(max_rain_1h, 2),
        peak_min_temp_c=round(peak_min_temp, 1) if peak_min_temp is not None else None,
        peak_sno_cm=round(peak_sno, 2),
        peak_max_hourly_sno_cm=round(peak_max_sno, 2),
        peak_rain_mm=round(peak_rain, 2),
        peak_max_hourly_rain_mm=round(peak_max_rain, 2),
        peak_max_wind_ms=round(max(peak_winds), 1) if peak_winds else None,
        forecast_window_kst=forecast_window_kst,
        caveats=caveats,
    )
