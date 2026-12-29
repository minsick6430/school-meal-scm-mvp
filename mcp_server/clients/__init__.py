"""External read-only public API clients for school-meal-scm-mcp (Group B)."""
from .data_go_kr import (
    CANONICAL_API_KEY_ENV,
    DATA_GO_KR_BACKOFF_SCHEDULE,
    DATA_GO_KR_DEFAULT_TIMEOUT,
    DATA_GO_KR_MAX_RETRIES,
    NARANGJANGTEO_BID_URL,
    NTS_STATUS_URL,
    DataGoKrAPIError,
    DataGoKrClient,
    DataGoKrQuotaError,
    mask_secret,
    normalize_service_key,
)

__all__ = [
    "CANONICAL_API_KEY_ENV",
    "DATA_GO_KR_BACKOFF_SCHEDULE",
    "DATA_GO_KR_DEFAULT_TIMEOUT",
    "DATA_GO_KR_MAX_RETRIES",
    "NARANGJANGTEO_BID_URL",
    "NTS_STATUS_URL",
    "DataGoKrAPIError",
    "DataGoKrClient",
    "DataGoKrQuotaError",
    "mask_secret",
    "normalize_service_key",
]
