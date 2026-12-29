"""Read-only KMA Short-Term Forecast (VilageFcstInfoService_2.0) client.

Enforces:
  - KST release schedule (`0200..2300` every 3h) with a +15m API availability buffer
    and midnight rollover (`00:00~02:14` -> D-1 `2300`).
  - Strict validation of `response.header.resultCode`: even on HTTP 200, any
    `resultCode != "00"` or XML `OpenAPI_ServiceResponse` error raises an explicit
    error instead of silently returning empty data.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import httpx

from ..config import KST, RadarConfig
from ..models.regions import validate_kma_grid
from .data_go_kr import extract_data_go_kr_items
from .http_base import RadarAuthError, ReadOnlyHttpClient

KMA_VILAGE_FCST_URL = (
    "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"
)
KMA_RELEASE_HOURS: tuple[int, ...] = (2, 5, 8, 11, 14, 17, 20, 23)
KMA_BUFFER_MINUTES = 15
# ~12 categories/hour * 28h ~= 336 rows; 1000 safely covers >72h (including D+1 04:00~09:00 peak)
KMA_DEFAULT_NUM_OF_ROWS = 1000


@dataclass(frozen=True)
class KmaFetchResult:
    base_date: str
    base_time: str
    nx: int
    ny: int
    items: list[dict[str, Any]]


def resolve_kma_base_datetime(now_kst: datetime) -> tuple[str, str]:
    """Compute the latest safely published KMA (base_date, base_time) in KST.

    KMA publishes at 02, 05, 08, 11, 14, 17, 20, 23 KST and makes data available
    around +10m; we apply a +15m safety buffer. Between 00:00 and 02:14 KST,
    this rolls back to yesterday's 2300 release.
    """
    kst_dt = now_kst.astimezone(KST) if now_kst.tzinfo is not None else now_kst.replace(tzinfo=KST)
    current_minutes = kst_dt.hour * 60 + kst_dt.minute

    chosen_hour: int | None = None
    for hour in KMA_RELEASE_HOURS:
        available_at = hour * 60 + KMA_BUFFER_MINUTES
        if current_minutes >= available_at:
            chosen_hour = hour

    if chosen_hour is None:
        prev_day = kst_dt.date() - timedelta(days=1)
        return prev_day.strftime("%Y%m%d"), "2300"

    return kst_dt.strftime("%Y%m%d"), f"{chosen_hour:02d}00"


class KmaClient:
    """Read-only client for KMA VilageFcstInfoService_2.0/getVilageFcst."""

    def __init__(
        self,
        config: RadarConfig,
        *,
        http_client: ReadOnlyHttpClient | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._config = config
        self._http = http_client or ReadOnlyHttpClient(config, transport=transport)

    def fetch_forecast(
        self,
        *,
        nx: int,
        ny: int,
        now_kst: datetime | None = None,
        base_date: str | None = None,
        base_time: str | None = None,
        num_of_rows: int = KMA_DEFAULT_NUM_OF_ROWS,
    ) -> KmaFetchResult:
        """Fetch KMA short-term forecast items and strictly verify resultCode == '00'."""
        validate_kma_grid(nx, ny)
        api_key = self._config.normalized_data_go_kr_key
        if not api_key:
            raise RadarAuthError(
                "DATA_GO_KR_API_KEY가 설정되지 않았습니다.",
                source="KMA",
                code="MISSING_API_KEY",
                config=self._config,
            )

        if base_date and base_time:
            resolved_date, resolved_time = base_date, base_time
        else:
            ref_dt = now_kst or datetime.now(tz=KST)
            resolved_date, resolved_time = resolve_kma_base_datetime(ref_dt)

        params = {
            "serviceKey": api_key,
            "pageNo": 1,
            "numOfRows": num_of_rows,
            "dataType": "JSON",
            "base_date": resolved_date,
            "base_time": resolved_time,
            "nx": nx,
            "ny": ny,
        }

        response = self._http.get(KMA_VILAGE_FCST_URL, params=params, source="KMA")
        items_list = extract_data_go_kr_items(
            response,
            source="KMA",
            config=self._config,
            allow_empty_items=False,
        )

        return KmaFetchResult(
            base_date=resolved_date,
            base_time=resolved_time,
            nx=nx,
            ny=ny,
            items=items_list,
        )
