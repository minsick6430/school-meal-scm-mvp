"""Shared read-only HTTP client with timeouts, exponential backoff, and secret masking."""
from __future__ import annotations

import random
import time
from typing import Any, Callable

import httpx

from ..config import MAX_RETRY_AFTER_SEC, RadarConfig, mask_secrets

RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
NON_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({400, 401, 403, 404})


class RadarAPIError(RuntimeError):
    """Base error raised for external API failures with masked messages."""

    def __init__(
        self,
        message: str,
        *,
        source: str,
        code: str | None = None,
        status_code: int | None = None,
        retryable: bool = False,
        config: RadarConfig | None = None,
    ) -> None:
        safe_message = mask_secrets(message, config, include_env=True)
        super().__init__(safe_message)
        self.source = source
        self.code = code
        self.status_code = status_code
        self.retryable = retryable


class RadarAuthError(RadarAPIError):
    """Raised on authentication/key registration errors (never retried)."""


class RadarQuotaError(RadarAPIError):
    """Raised on daily quota or rate-limit exhaustion errors (never retried)."""


class ReadOnlyHttpClient:
    """Strictly read-only (GET) HTTP wrapper with timeout and jittered backoff."""

    def __init__(
        self,
        config: RadarConfig,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        rng_fn: Callable[[float, float], float] = random.uniform,
    ) -> None:
        self._config = config
        self._transport = transport
        self._sleep_fn = sleep_fn
        self._rng_fn = rng_fn
        self._timeout = httpx.Timeout(
            connect=config.connect_timeout_sec,
            read=config.read_timeout_sec,
            write=config.write_timeout_sec,
            pool=config.pool_timeout_sec,
        )

    def _compute_backoff(self, attempt_index: int, retry_after_header: str | None = None) -> float:
        if retry_after_header:
            try:
                header_sec = float(retry_after_header.strip())
                if header_sec > 0:
                    return min(header_sec, MAX_RETRY_AFTER_SEC)
            except ValueError:
                pass

        schedule = self._config.backoff_schedule_sec
        base = schedule[min(attempt_index, len(schedule) - 1)]
        jitter = self._config.jitter_ratio
        factor = self._rng_fn(1.0 - jitter, 1.0 + jitter)
        return max(0.0, base * factor)

    def get(
        self,
        url: str,
        *,
        params: dict[str, Any],
        source: str,
    ) -> httpx.Response:
        """Perform a read-only GET request with retry/backoff on transient failures."""
        max_retries = self._config.max_retries
        last_error: RadarAPIError | None = None

        with httpx.Client(
            timeout=self._timeout,
            transport=self._transport,
            follow_redirects=True,
        ) as client:
            for attempt in range(max_retries + 1):
                try:
                    response = client.get(url, params=params)
                except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as exc:
                    last_error = RadarAPIError(
                        f"{source} 네트워크/타임아웃 오류: {exc}",
                        source=source,
                        code="NETWORK_TIMEOUT" if isinstance(exc, httpx.TimeoutException) else "NETWORK_ERROR",
                        retryable=True,
                        config=self._config,
                    )
                    if attempt < max_retries:
                        self._sleep_fn(self._compute_backoff(attempt))
                        continue
                    raise last_error from None
                except httpx.HTTPError as exc:
                    raise RadarAPIError(
                        f"{source} HTTP 클라이언트 오류: {exc}",
                        source=source,
                        code="HTTP_CLIENT_ERROR",
                        retryable=False,
                        config=self._config,
                    ) from None

                status = response.status_code
                if status == 200:
                    return response

                if status in RETRYABLE_STATUS_CODES:
                    last_error = RadarAPIError(
                        f"{source} 일시적 HTTP {status} 오류",
                        source=source,
                        code=f"HTTP_{status}",
                        status_code=status,
                        retryable=True,
                        config=self._config,
                    )
                    if attempt < max_retries:
                        retry_after = response.headers.get("Retry-After")
                        self._sleep_fn(self._compute_backoff(attempt, retry_after))
                        continue
                    raise last_error

                if status in (401, 403):
                    raise RadarAuthError(
                        f"{source} 인증 실패 (HTTP {status})",
                        source=source,
                        code=f"HTTP_{status}",
                        status_code=status,
                        retryable=False,
                        config=self._config,
                    )

                raise RadarAPIError(
                    f"{source} 비재시도 HTTP {status} 오류",
                    source=source,
                    code=f"HTTP_{status}",
                    status_code=status,
                    retryable=False,
                    config=self._config,
                )

        assert last_error is not None
        raise last_error
