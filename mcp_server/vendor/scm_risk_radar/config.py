"""Environment configuration, secret normalization, and masking utilities.

All live APIs (KMA Short-Term Forecast and data.go.kr 15156057 aT daily wholesale/retail
price API) are authenticated using the single canonical ``DATA_GO_KR_API_KEY`` env var
loaded strictly from `.env` / process environment.

Raw, decoded, and percent-encoded variants of ``DATA_GO_KR_API_KEY`` (plus any legacy
``KAMIS_CERT_KEY`` / ``KAMIS_CERT_ID`` if still present in process env) are masked via
``mask_secret`` and ``mask_secrets`` so secrets never leak into logs, exceptions, or JSON.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta, timezone
import os
from pathlib import Path
from typing import Iterable, Literal, Mapping
from urllib.parse import quote, unquote

from dotenv import load_dotenv

KST = timezone(timedelta(hours=9))

ENV_DATA_GO_KR_API_KEY = "DATA_GO_KR_API_KEY"
ENV_SCM_RADAR_MODE = "SCM_RADAR_MODE"

# Legacy env vars are NOT required or used for API calls; kept only for defensive scrubbing
_LEGACY_SCRUB_ENV_VARS: tuple[str, ...] = ("KAMIS_CERT_KEY", "KAMIS_CERT_ID")

ALL_SECRET_ENV_VARS: tuple[str, ...] = (ENV_DATA_GO_KR_API_KEY,)

REDACTED_TOKEN = "***REDACTED***"

RadarMode = Literal["auto", "live", "mock"]
SUPPORTED_MODES: tuple[str, ...] = ("auto", "live", "mock")

DEFAULT_CONNECT_TIMEOUT = 3.0
DEFAULT_READ_TIMEOUT = 10.0
DEFAULT_WRITE_TIMEOUT = 5.0
DEFAULT_POOL_TIMEOUT = 5.0
DEFAULT_PIPELINE_BUDGET = 30.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_SCHEDULE: tuple[float, ...] = (2.0, 4.0, 8.0)
DEFAULT_JITTER_RATIO = 0.20
MAX_RETRY_AFTER_SEC = 15.0


def normalize_service_key(raw_key: str | None) -> str:
    """Decode a percent-encoded ``serviceKey`` exactly once.

    Supports both Encoding (percent-encoded) and Decoding keys issued by
    data.go.kr without double-encoding when passed into ``httpx`` query params.
    """
    return unquote(str(raw_key or "").strip())


def _secret_variants(secret: str | None) -> list[str]:
    """Return all raw, decoded, and percent-encoded variants of a secret."""
    if not secret:
        return []
    raw = str(secret).strip()
    if not raw:
        return []
    decoded = unquote(raw)
    variants = {
        raw,
        decoded,
        quote(raw, safe=""),
        quote(decoded, safe=""),
    }
    return sorted((v for v in variants if v), key=len, reverse=True)


def mask_secret(text: str, secret: str | None) -> str:
    """Replace any raw, decoded, or encoded occurrence of ``secret`` in ``text``."""
    out = str(text or "")
    if not out or not secret:
        return out
    for variant in _secret_variants(secret):
        if variant in out:
            out = out.replace(variant, REDACTED_TOKEN)
    return out


def mask_secrets(
    text: str,
    secrets: Iterable[str | None] | Mapping[str, str | None] | RadarConfig | None = None,
    *,
    include_env: bool = True,
) -> str:
    """Mask all known secret values (``DATA_GO_KR_API_KEY`` + defensive legacy scrub) in ``text``."""
    out = str(text or "")
    if not out:
        return out

    raw_values: list[str] = []
    if isinstance(secrets, RadarConfig):
        raw_values.extend(secrets.secret_values())
    elif isinstance(secrets, Mapping):
        for val in secrets.values():
            if val and str(val).strip():
                raw_values.append(str(val).strip())
    elif secrets is not None:
        for val in secrets:
            if val and str(val).strip():
                raw_values.append(str(val).strip())

    if include_env:
        for env_name in (*ALL_SECRET_ENV_VARS, *_LEGACY_SCRUB_ENV_VARS):
            env_val = os.environ.get(env_name)
            if env_val and env_val.strip():
                raw_values.append(env_val.strip())

    all_variants: set[str] = set()
    for val in raw_values:
        all_variants.update(_secret_variants(val))

    for variant in sorted(all_variants, key=len, reverse=True):
        if variant in out:
            out = out.replace(variant, REDACTED_TOKEN)
    return out


def _clean_env_value(value: str | None) -> str | None:
    cleaned = str(value or "").strip()
    return cleaned if cleaned else None


@dataclass(frozen=True)
class RadarConfig:
    """Immutable runtime configuration loaded from `.env` / environment."""

    data_go_kr_api_key: str | None = None
    mode: RadarMode = "auto"
    connect_timeout_sec: float = DEFAULT_CONNECT_TIMEOUT
    read_timeout_sec: float = DEFAULT_READ_TIMEOUT
    write_timeout_sec: float = DEFAULT_WRITE_TIMEOUT
    pool_timeout_sec: float = DEFAULT_POOL_TIMEOUT
    pipeline_budget_sec: float = DEFAULT_PIPELINE_BUDGET
    max_retries: int = DEFAULT_MAX_RETRIES
    backoff_schedule_sec: tuple[float, ...] = DEFAULT_BACKOFF_SCHEDULE
    jitter_ratio: float = DEFAULT_JITTER_RATIO

    @property
    def normalized_data_go_kr_key(self) -> str | None:
        if not self.data_go_kr_api_key:
            return None
        norm = normalize_service_key(self.data_go_kr_api_key)
        return norm or None

    @property
    def has_data_go_kr_credentials(self) -> bool:
        return bool(self.normalized_data_go_kr_key)

    @property
    def has_kma_credentials(self) -> bool:
        return self.has_data_go_kr_credentials

    @property
    def has_price_credentials(self) -> bool:
        return self.has_data_go_kr_credentials

    @property
    def has_kamis_credentials(self) -> bool:
        """Backward-compatible alias: price API now uses DATA_GO_KR_API_KEY."""
        return self.has_price_credentials

    def secret_values(self) -> tuple[str, ...]:
        """Return all non-empty secret values managed by this config."""
        if self.data_go_kr_api_key and self.data_go_kr_api_key.strip():
            return (self.data_go_kr_api_key.strip(),)
        return ()

    def mask(self, text: str, *, include_env: bool = True) -> str:
        """Mask all secrets known to this config (plus env secrets) in ``text``."""
        return mask_secrets(text, self, include_env=include_env)

    def __repr__(self) -> str:
        return (
            "RadarConfig("
            f"data_go_kr_api_key={REDACTED_TOKEN if self.data_go_kr_api_key else None!r}, "
            f"mode={self.mode!r})"
        )


def load_config(
    *,
    env_file: str | Path | None = None,
    mode_override: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> RadarConfig:
    """Load configuration strictly from `.env` and process environment.

    When ``environ`` is explicitly supplied (e.g. in unit tests), `.env` auto-loading
    is skipped unless ``env_file`` is explicitly passed.
    """
    if env_file is not None:
        load_dotenv(dotenv_path=Path(env_file), override=False)
    elif environ is None:
        load_dotenv(override=False)

    source = environ if environ is not None else os.environ
    raw_mode = (mode_override or source.get(ENV_SCM_RADAR_MODE) or "auto").strip().lower()
    if raw_mode not in SUPPORTED_MODES:
        raise ValueError(
            f"Unsupported mode {raw_mode!r}. Expected one of: {', '.join(SUPPORTED_MODES)}."
        )

    return RadarConfig(
        data_go_kr_api_key=_clean_env_value(source.get(ENV_DATA_GO_KR_API_KEY)),
        mode=raw_mode,  # type: ignore[arg-type]
    )
