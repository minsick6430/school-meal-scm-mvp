"""Shared data.go.kr HTTP 200 envelope, resultCode, and XML error parser.

Used by both:
  - KMA Short-Term Forecast (``VilageFcstInfoService_2.0/getVilageFcst``)
  - aT Daily Wholesale/Retail Price (``15156057``, ``B552845/perDay/price``)

Guarantees that HTTP 200 responses with ``resultCode != "00"`` or XML
``<OpenAPI_ServiceResponse>`` envelopes are NEVER silently treated as empty data.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any
import xml.etree.ElementTree as ET

import httpx

from ..config import RadarConfig
from .http_base import RadarAPIError, RadarAuthError, RadarQuotaError

DATA_GO_KR_SUCCESS_CODES: frozenset[str] = frozenset({"0", "00"})
DATA_GO_KR_AUTH_CODES: frozenset[str] = frozenset({"20", "29", "30", "31", "32"})
DATA_GO_KR_QUOTA_CODES: frozenset[str] = frozenset({"22", "23", "ERROR-337"})

DATA_GO_KR_ERROR_MESSAGES: dict[str, str] = {
    "01": "공공데이터포털 어플리케이션 오류 (resultCode=01)",
    "02": "공공데이터포털 DB 오류 (resultCode=02)",
    "03": "조회 결과가 없습니다 (resultCode=03, NO_DATA)",
    "04": "공공데이터포털 HTTP 오류 (resultCode=04)",
    "05": "기관 API 연결 실패 또는 응답시간 초과 (resultCode=05)",
    "10": "잘못된 요청 파라미터 (resultCode=10, INVALID_REQUEST_PARAMETER_ERROR)",
    "11": "필수 요청 파라미터 누락 (resultCode=11)",
    "12": "존재하지 않거나 폐기된 오픈API 서비스 (resultCode=12)",
    "20": "API 인증키 누락 또는 서비스 접근 권한 거부 (resultCode=20)",
    "22": "공공데이터포털 일일 트래픽(호출 한도) 초과 (resultCode=22)",
    "23": "공공데이터포털 초당 호출 한도 초과 (resultCode=23)",
    "29": "차단된 IP 접근 오류 (resultCode=29)",
    "30": "등록되지 않은 공공데이터포털 API 인증키 (resultCode=30)",
    "31": "사용 기한이 만료된 공공데이터포털 API 인증키 (resultCode=31)",
    "32": "등록되지 않은 IP 요청 (resultCode=32)",
}


def parse_data_go_kr_xml_error(
    body_text: str,
    *,
    source: str,
    config: RadarConfig,
) -> RadarAPIError:
    """Parse data.go.kr XML error envelopes returned with HTTP 200."""
    code = "XML_ERROR"
    msg = f"{source} API가 JSON 대신 XML 오류 응답을 반환했습니다."
    try:
        root = ET.fromstring(body_text)
        code_el = root.find(".//returnReasonCode")
        if code_el is None:
            code_el = root.find(".//resultCode")
        auth_el = root.find(".//returnAuthMsg")
        if auth_el is None:
            auth_el = root.find(".//resultMsg")
        err_el = root.find(".//errMsg")
        if code_el is not None and code_el.text:
            code = code_el.text.strip()
        parts = [el.text.strip() for el in (err_el, auth_el) if el is not None and el.text]
        if parts:
            msg = f"{source} API 오류 ({code}): {' / '.join(parts)}"
    except ET.ParseError:
        snippet = re.sub(r"\s+", " ", body_text).strip()[:160]
        msg = f"{source} API 비정상 응답(비-JSON): {snippet}"

    msg_upper = msg.upper()
    if (
        code in DATA_GO_KR_AUTH_CODES
        or "SERVICE_KEY" in msg_upper
        or "ACCESS_DENIED" in msg_upper
        or "PERMISSION_DENIED" in msg_upper
    ):
        return RadarAuthError(msg, source=source, code=code, status_code=200, config=config)
    if code in DATA_GO_KR_QUOTA_CODES or "ERROR-337" in msg_upper or "LIMITED_NUMBER" in msg_upper:
        return RadarQuotaError(msg, source=source, code=code, status_code=200, config=config)
    return RadarAPIError(msg, source=source, code=code, status_code=200, config=config)


def raise_for_data_go_kr_result_code(
    result_code: str,
    result_msg: str,
    *,
    source: str,
    config: RadarConfig,
) -> None:
    """Raise an explicit typed exception whenever data.go.kr resultCode != '00'."""
    code = str(result_code or "").strip()
    msg_upper = str(result_msg or "").upper()
    korean_desc = DATA_GO_KR_ERROR_MESSAGES.get(
        code, f"{source} 비정상 응답코드 (resultCode={code}, resultMsg={result_msg})"
    )
    full_msg = (
        f"{source}: {korean_desc} [{result_msg}]"
        if result_msg and result_msg not in korean_desc
        else f"{source}: {korean_desc}"
    )

    if (
        code in DATA_GO_KR_AUTH_CODES
        or "SERVICE_KEY" in msg_upper
        or "ACCESS_DENIED" in msg_upper
        or "PERMISSION_DENIED" in msg_upper
    ):
        raise RadarAuthError(full_msg, source=source, code=code, status_code=200, config=config)
    if code in DATA_GO_KR_QUOTA_CODES or "ERROR-337" in msg_upper or "LIMITED_NUMBER" in msg_upper:
        raise RadarQuotaError(full_msg, source=source, code=code, status_code=200, config=config)
    raise RadarAPIError(full_msg, source=source, code=code, status_code=200, config=config)


@dataclass(frozen=True)
class DataGoKrPage:
    items: list[dict[str, Any]]
    total_count: int | None = None
    page_no: int | None = None
    num_of_rows: int | None = None


def _parse_optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def extract_data_go_kr_page(
    response: httpx.Response,
    *,
    source: str,
    config: RadarConfig,
    allow_empty_items: bool = False,
) -> DataGoKrPage:
    """Parse a data.go.kr HTTP 200 response with pagination metadata and verify resultCode in {'0', '00'}."""
    text = response.text or ""
    if text.lstrip().startswith("<"):
        raise parse_data_go_kr_xml_error(text, source=source, config=config)

    try:
        payload = response.json()
    except ValueError as exc:
        raise RadarAPIError(
            f"{source} API JSON 파싱 실패: {exc}",
            source=source,
            code="INVALID_JSON",
            status_code=response.status_code,
            config=config,
        ) from None

    if not isinstance(payload, dict):
        raise RadarAPIError(
            f"{source} API 응답이 올바른 JSON 객체가 아닙니다.",
            source=source,
            code="MALFORMED_RESPONSE",
            status_code=response.status_code,
            config=config,
        )

    # Standard data.go.kr wrapper: {"response": {"header": {...}, "body": {"items": ...}}}
    resp_obj = payload.get("response")
    if not isinstance(resp_obj, dict):
        if "resultCode" in payload:
            top_code = str(payload.get("resultCode", "")).strip()
            top_msg = str(payload.get("resultMsg", "")).strip()
            if top_code not in DATA_GO_KR_SUCCESS_CODES:
                raise_for_data_go_kr_result_code(top_code, top_msg, source=source, config=config)
        raise RadarAPIError(
            f"{source} API 응답에 'response' 객체가 없습니다.",
            source=source,
            code="MALFORMED_RESPONSE",
            status_code=response.status_code,
            config=config,
        )

    header = resp_obj.get("header")
    if not isinstance(header, dict) or "resultCode" not in header:
        raise RadarAPIError(
            f"{source} API 응답에 'response.header.resultCode'가 누락되었습니다.",
            source=source,
            code="MISSING_HEADER",
            status_code=response.status_code,
            config=config,
        )

    result_code = str(header.get("resultCode", "")).strip()
    result_msg = str(header.get("resultMsg", "")).strip()
    if result_code not in DATA_GO_KR_SUCCESS_CODES:
        raise_for_data_go_kr_result_code(result_code, result_msg, source=source, config=config)

    body = resp_obj.get("body")
    body_dict = body if isinstance(body, dict) else {}
    total_count = _parse_optional_int(body_dict.get("totalCount"))
    page_no = _parse_optional_int(body_dict.get("pageNo"))
    num_of_rows = _parse_optional_int(body_dict.get("numOfRows"))

    items_container = body_dict.get("items")
    raw_items: Any
    if isinstance(items_container, dict):
        raw_items = items_container.get("item")
    elif isinstance(items_container, list):
        raw_items = items_container
    else:
        raw_items = None

    if isinstance(raw_items, dict):
        items_list = [raw_items]
    elif isinstance(raw_items, list):
        items_list = [row for row in raw_items if isinstance(row, dict)]
    else:
        items_list = []

    if not items_list and not allow_empty_items:
        raise RadarAPIError(
            f"{source} API가 정상 응답({result_code})을 반환했으나 항목(item)이 비어 있습니다.",
            source=source,
            code="EMPTY_ITEMS",
            status_code=response.status_code,
            config=config,
        )

    return DataGoKrPage(
        items=items_list,
        total_count=total_count,
        page_no=page_no,
        num_of_rows=num_of_rows,
    )


def extract_data_go_kr_items(
    response: httpx.Response,
    *,
    source: str,
    config: RadarConfig,
    allow_empty_items: bool = False,
) -> list[dict[str, Any]]:
    """Parse a data.go.kr HTTP 200 response and strictly verify resultCode in {'0', '00'}."""
    return extract_data_go_kr_page(
        response,
        source=source,
        config=config,
        allow_empty_items=allow_empty_items,
    ).items
