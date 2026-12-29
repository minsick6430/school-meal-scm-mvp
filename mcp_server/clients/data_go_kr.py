"""Read-only HTTP client for data.go.kr Group B endpoints.

Verified endpoints:
  - NTS business status lookup:
    ``POST https://api.odcloud.kr/api/nts-businessman/v1/status``
    (`serviceKey` query param, JSON body ``{"b_no": [...]}``, max 100 per call).
  - JoDalCheong Narajangteo bid notice search (updated 2026-11-10):
    ``GET https://apis.data.go.kr/1230000/ad/BidPublicInfoService02/getBidPblancListInfoThngPPSSrch02``
    (max 7-day query window per call).

Security & reliability guarantees:
  - Single canonical env var: ``DATA_GO_KR_API_KEY``.
  - Never logs, prints, or exposes the raw key in errors or responses.
  - Normalizes ``serviceKey`` with ``urllib.parse.unquote`` exactly once so both
    Encoding and Decoding keys work cleanly with ``httpx`` query params without
    double-encoding.
  - Missing key does NOT crash the server; callers receive a structured Korean
    ``missing_api_key`` status dict so Group A keeps working 100% offline.
  - Exponential backoff (``2s -> 4s -> 8s``, max 3 retries) on HTTP ``429``/``5xx``
    and network timeouts.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import time
from typing import Any, Callable
from urllib.parse import quote, unquote

import httpx

CANONICAL_API_KEY_ENV = "DATA_GO_KR_API_KEY"

NTS_STATUS_URL = "https://api.odcloud.kr/api/nts-businessman/v1/status"
NARANGJANGTEO_BID_URL = (
    "https://apis.data.go.kr/1230000/ad/BidPublicInfoService02/getBidPblancListInfoThngPPSSrch02"
)

DATA_GO_KR_DEFAULT_TIMEOUT = 10.0
DATA_GO_KR_BACKOFF_SCHEDULE: tuple[float, ...] = (2.0, 4.0, 8.0)
DATA_GO_KR_MAX_RETRIES = 3

NTS_MAX_BATCH_SIZE = 100
KST = timezone(timedelta(hours=9))

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})

_DATA_GO_KR_ERROR_MESSAGES: dict[str, str] = {
    "22": "공공데이터포털 일일 트래픽(호출 한도)을 초과했습니다. (resultCode=22)",
    "23": "공공데이터포털 초당 호출 한도를 초과했습니다. 잠시 후 다시 시도해 주세요. (resultCode=23)",
    "30": "등록되지 않은 공공데이터포털 API 인증키입니다. (resultCode=30)",
    "SERVICE_KEY_IS_NOT_REGISTERED_ERROR": (
        "등록되지 않은 공공데이터포털 API 인증키(SERVICE_KEY_IS_NOT_REGISTERED_ERROR)입니다. "
        "활용신청 승인 여부와 DATA_GO_KR_API_KEY 값을 확인해 주세요."
    ),
    "ERROR-337": "일일 데이터 트래픽(ERROR-337)이 초과되어 조회가 중단되었습니다.",
}


class DataGoKrAPIError(RuntimeError):
    """Raised when a data.go.kr API call fails after retries or returns an error code."""

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class DataGoKrQuotaError(DataGoKrAPIError):
    """Raised when data.go.kr reports quota or rate-limit exhaustion."""


def normalize_service_key(raw_key: str) -> str:
    """Decode a percent-encoded ``serviceKey`` exactly once.

    Allows both Encoding (percent-encoded) and Decoding keys from data.go.kr to
    be passed safely into ``httpx`` ``params={"serviceKey": ...}`` without
    double-encoding (e.g. ``%2B`` -> ``+``, then encoded once by httpx).
    """
    return unquote(str(raw_key or "").strip())


def mask_secret(text: str, secret: str | None) -> str:
    """Replace any occurrence of raw, decoded, or encoded secret in ``text``."""
    out = str(text or "")
    if not secret:
        return out
    raw = str(secret).strip()
    if not raw:
        return out
    decoded = unquote(raw)
    encoded = quote(decoded, safe="")
    for candidate in (raw, decoded, encoded):
        if candidate and candidate in out:
            out = out.replace(candidate, "***")
    return out


def _read_dotenv_key(env_path: Path, key_name: str) -> str | None:
    """Minimal read-only .env parser (does not mutate ``os.environ``)."""
    if not env_path.is_file():
        return None
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key_name:
                val = v.strip().strip('"').strip("'")
                return val or None
    except OSError:
        return None
    return None


def resolve_api_key(explicit_key: str | None = None) -> str | None:
    """Resolve ``DATA_GO_KR_API_KEY`` from explicit arg, env var, or ``mcp_server/.env``."""
    if explicit_key is not None:
        cleaned = str(explicit_key).strip()
        return cleaned or None
    env_val = os.getenv(CANONICAL_API_KEY_ENV, "").strip()
    if env_val:
        return env_val
    dotenv_path = Path(__file__).resolve().parent.parent / ".env"
    return _read_dotenv_key(dotenv_path, CANONICAL_API_KEY_ENV)


def missing_api_key_payload() -> dict[str, Any]:
    """Return a clean Korean configuration-required status payload."""
    return {
        "status": "missing_api_key",
        "env_var": CANONICAL_API_KEY_ENV,
        "message": (
            f"공공데이터포털 API 키({CANONICAL_API_KEY_ENV})가 설정되지 않았습니다. "
            "mcp_server/.env 파일(또는 환경 변수)에 DATA_GO_KR_API_KEY를 설정한 뒤 다시 호출해 주세요. "
            "그룹 A(학교 프로필·월별 급식 요약·수집 품질 현황)는 API 키 없이 오프라인으로 정상 동작합니다."
        ),
    }


def _inspect_data_go_kr_error(payload: Any, raw_key: str | None) -> tuple[str | None, str | None]:
    """Extract ``(code, korean_message)`` if payload carries a known data.go.kr error."""
    code: str | None = None
    msg: str | None = None

    if isinstance(payload, dict):
        # Standard data.go.kr response.header format
        resp = payload.get("response")
        if isinstance(resp, dict):
            header = resp.get("header")
            if isinstance(header, dict):
                rc = str(header.get("resultCode") or "").strip()
                rm = str(header.get("resultMsg") or "").strip()
                if rc and rc not in ("00", "0", "INFO-000", "NORMAL_CODE"):
                    code = rc
                    msg = rm or _DATA_GO_KR_ERROR_MESSAGES.get(rc)
        # Narajangteo nkoneps.com.response.ResponseError envelope (returned with HTTP 200)
        if not code:
            nko_err = payload.get("nkoneps.com.response.ResponseError")
            if isinstance(nko_err, dict):
                header = nko_err.get("header")
                if isinstance(header, dict):
                    rc = str(header.get("resultCode") or "").strip()
                    rm = str(header.get("resultMsg") or "").strip()
                    if rc or rm:
                        code = rc or "nkoneps_error"
                        msg = rm or _DATA_GO_KR_ERROR_MESSAGES.get(code)
        # OpenAPI_ServiceResponse XML-converted or flat error payload
        if not code:
            for k in ("resultCode", "returnReasonCode", "code"):
                if payload.get(k) is not None:
                    rc = str(payload.get(k)).strip()
                    if rc and rc not in ("00", "0", "OK"):
                        code = rc
                        msg = str(payload.get("resultMsg") or payload.get("returnAuthMsg") or payload.get("message") or "").strip()
                        break

    if code:
        normalized_msg = msg or ""
        upper_msg = normalized_msg.upper()
        if code in _DATA_GO_KR_ERROR_MESSAGES:
            friendly = _DATA_GO_KR_ERROR_MESSAGES[code]
        elif "SERVICE_KEY_IS_NOT_REGISTERED_ERROR" in upper_msg or "SERVICE KEY IS NOT REGISTERED" in upper_msg:
            friendly = _DATA_GO_KR_ERROR_MESSAGES["SERVICE_KEY_IS_NOT_REGISTERED_ERROR"]
        elif "ERROR-337" in upper_msg or "QUOTA" in upper_msg:
            friendly = _DATA_GO_KR_ERROR_MESSAGES["ERROR-337"]
        else:
            friendly = f"공공데이터포털 오류 (code={code}): {normalized_msg or '상세 메시지 없음'}"
        return code, mask_secret(friendly, raw_key)

    return None, None


class DataGoKrClient:
    """Strictly read-only ``httpx`` client for data.go.kr Group B endpoints."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout: float = DATA_GO_KR_DEFAULT_TIMEOUT,
        max_retries: int = DATA_GO_KR_MAX_RETRIES,
        backoff_schedule: tuple[float, ...] = DATA_GO_KR_BACKOFF_SCHEDULE,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._raw_key = resolve_api_key(api_key)
        self.timeout = float(timeout)
        self.max_retries = max(0, int(max_retries))
        self.backoff_schedule = tuple(float(s) for s in backoff_schedule)
        self._transport = transport
        self._sleep_fn = sleep_fn

    @property
    def has_api_key(self) -> bool:
        return bool(self._raw_key)

    @property
    def normalized_service_key(self) -> str | None:
        return normalize_service_key(self._raw_key) if self._raw_key else None

    def _backoff_delay(self, attempt: int) -> float:
        if attempt < len(self.backoff_schedule):
            return self.backoff_schedule[attempt]
        return self.backoff_schedule[-1] if self.backoff_schedule else 2.0

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any],
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute HTTP request with timeout and exponential backoff (2s -> 4s -> 8s)."""
        if not self._raw_key:
            raise DataGoKrAPIError(missing_api_key_payload()["message"], code="missing_api_key")

        query_params = dict(params)
        query_params["serviceKey"] = self.normalized_service_key

        last_error: DataGoKrAPIError | None = None
        with httpx.Client(timeout=self.timeout, transport=self._transport) as client:
            for attempt in range(self.max_retries + 1):
                try:
                    response = client.request(
                        method,
                        url,
                        params=query_params,
                        json=json_body,
                        headers={"Accept": "application/json"},
                    )
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    safe_err = mask_secret(str(exc), self._raw_key)
                    last_error = DataGoKrAPIError(
                        f"공공데이터포털 연결 지연/오류가 발생했습니다: {safe_err}",
                        code="timeout_or_transport_error",
                    )
                    if attempt < self.max_retries:
                        self._sleep_fn(self._backoff_delay(attempt))
                        continue
                    raise last_error from None

                if response.status_code in _RETRYABLE_STATUS_CODES:
                    safe_body = mask_secret(response.text[:200], self._raw_key)
                    msg = f"공공데이터포털 HTTP {response.status_code} 응답 ({safe_body})"
                    if response.status_code == 429:
                        last_error = DataGoKrQuotaError(msg, code="HTTP-429", status_code=429)
                    else:
                        last_error = DataGoKrAPIError(msg, code=f"HTTP-{response.status_code}", status_code=response.status_code)
                    if attempt < self.max_retries:
                        self._sleep_fn(self._backoff_delay(attempt))
                        continue
                    raise last_error

                raw_text = response.text or ""
                if response.status_code >= 400:
                    safe_body = mask_secret(raw_text[:200], self._raw_key)
                    raise DataGoKrAPIError(
                        f"공공데이터포털 HTTP {response.status_code} 오류: {safe_body}",
                        code=f"HTTP-{response.status_code}",
                        status_code=response.status_code,
                    )

                # Detect non-JSON XML error snippets returned with HTTP 200 by data.go.kr
                upper_text = raw_text.upper()
                for token in ("SERVICE_KEY_IS_NOT_REGISTERED_ERROR", "ERROR-337"):
                    if token in upper_text:
                        raise DataGoKrAPIError(
                            mask_secret(_DATA_GO_KR_ERROR_MESSAGES[token], self._raw_key),
                            code=token,
                            status_code=response.status_code,
                        )

                try:
                    data = response.json()
                except ValueError as exc:
                    safe_snippet = mask_secret(raw_text[:160], self._raw_key)
                    raise DataGoKrAPIError(
                        f"공공데이터포털 JSON 파싱 실패: {mask_secret(str(exc), self._raw_key)} ({safe_snippet})",
                        code="invalid_json",
                        status_code=response.status_code,
                    ) from None

                err_code, err_msg = _inspect_data_go_kr_error(data, self._raw_key)
                if err_code:
                    if err_code in ("22", "23", "ERROR-337"):
                        raise DataGoKrQuotaError(err_msg or err_code, code=err_code, status_code=response.status_code)
                    raise DataGoKrAPIError(err_msg or err_code, code=err_code, status_code=response.status_code)

                if isinstance(data, dict):
                    return data
                return {"data": data}

        raise last_error or DataGoKrAPIError("공공데이터포털 요청에 실패했습니다.", code="unknown_error")

    def check_business_status(self, business_numbers: list[str]) -> list[dict[str, Any]]:
        """Query NTS business status (read-only POST, chunks up to 100 numbers per call)."""
        if not business_numbers:
            return []
        rows: list[dict[str, Any]] = []
        for idx in range(0, len(business_numbers), NTS_MAX_BATCH_SIZE):
            chunk = business_numbers[idx : idx + NTS_MAX_BATCH_SIZE]
            payload = self._request_json(
                "POST",
                NTS_STATUS_URL,
                params={},
                json_body={"b_no": chunk},
            )
            data = payload.get("data")
            if isinstance(data, list):
                rows.extend(item for item in data if isinstance(item, dict))
        return rows

    def search_meal_bids(
        self,
        *,
        keyword: str = "학교급식",
        days: int = 7,
        max_rows: int = 20,
        now: datetime | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Query Narajangteo goods bid notices within a clamped 1..7 day window."""
        clamped_days = max(1, min(int(days), 7))
        ref_now = (now or datetime.now(KST)).astimezone(KST)
        start_dt = ref_now - timedelta(days=clamped_days - 1)

        params: dict[str, Any] = {
            "inqryDiv": "1",
            "inqryBgnDt": start_dt.strftime("%Y%m%d0000"),
            "inqryEndDt": ref_now.strftime("%Y%m%d2359"),
            "pageNo": "1",
            "numOfRows": str(max(1, min(int(max_rows), 100))),
            "type": "json",
        }
        kw = str(keyword or "").strip()
        if kw:
            params["bidNtceNm"] = kw

        payload = self._request_json("GET", NARANGJANGTEO_BID_URL, params=params)
        response = payload.get("response")
        body = response.get("body") if isinstance(response, dict) else payload.get("body")
        if not isinstance(body, dict):
            return [], 0

        total_count = 0
        try:
            total_count = int(body.get("totalCount") or 0)
        except (TypeError, ValueError):
            total_count = 0

        raw_items = body.get("items")
        if isinstance(raw_items, list):
            items = [i for i in raw_items if isinstance(i, dict)]
        elif isinstance(raw_items, dict):
            inner = raw_items.get("item")
            if isinstance(inner, list):
                items = [i for i in inner if isinstance(i, dict)]
            elif isinstance(inner, dict):
                items = [inner]
            else:
                items = []
        else:
            items = []
        return items, total_count
