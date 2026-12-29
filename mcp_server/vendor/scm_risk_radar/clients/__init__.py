"""Read-only HTTP clients for KMA short-term forecast and data.go.kr 15156057 wholesale prices."""
from __future__ import annotations

from .data_go_kr import (
    DataGoKrPage,
    extract_data_go_kr_items,
    extract_data_go_kr_page,
    parse_data_go_kr_xml_error,
    raise_for_data_go_kr_result_code,
)
from .http_base import RadarAPIError, RadarAuthError, RadarQuotaError, ReadOnlyHttpClient
from .kamis_client import (
    DATA_GO_KR_PRICE_BASE_URL,
    DATA_GO_KR_PRICE_DATASET_ID,
    DATA_GO_KR_PRICE_URL,
    DataGoKrPriceClient,
    KamisClient,
    KamisFetchResult,
    PerDayPriceQuerySpec,
)
from .kma_client import KmaClient, KmaFetchResult, resolve_kma_base_datetime

__all__ = [
    "DATA_GO_KR_PRICE_BASE_URL",
    "DATA_GO_KR_PRICE_DATASET_ID",
    "DATA_GO_KR_PRICE_URL",
    "DataGoKrPriceClient",
    "KamisClient",
    "KamisFetchResult",
    "KmaClient",
    "KmaFetchResult",
    "PerDayPriceQuerySpec",
    "RadarAPIError",
    "RadarAuthError",
    "RadarQuotaError",
    "ReadOnlyHttpClient",
    "extract_data_go_kr_items",
    "parse_data_go_kr_xml_error",
    "raise_for_data_go_kr_result_code",
    "resolve_kma_base_datetime",
]
