"""FastMCP entrypoint for school-meal-scm-mvp Group A + B + C (strictly 7 read-only tools).

Supports dual transport via ``MCP_TRANSPORT``:
  - ``stdio`` (default): preserves 100% existing local stdio behavior.
  - ``streamable-http``: serves MCP at ``/mcp`` (protected by ``MCP_AUTH_TOKEN``)
    and an unauthenticated ``GET /health`` endpoint on ``0.0.0.0:$PORT`` (default 8080).

Compatible with FastMCP v2–v4 when installed, and exposes a clean pure-Python
fallback registry so headless unit tests can verify registered tools and HTTP
auth middleware without requiring external MCP packages.
"""
from __future__ import annotations

import hmac
import json
import os
from typing import Any, Callable
from urllib.parse import parse_qs

from .clients.data_go_kr import DataGoKrClient, mask_secret
from .group_c import (
    GROUP_C_DEFAULT_MAX_ITEMS,
    get_daily_scm_risk as _get_daily_scm_risk,
    get_ingredient_price_alerts as _get_ingredient_price_alerts,
)
from .loader import DataStoreLoader
from .tools import (
    DEFAULT_BID_DAYS,
    DEFAULT_MAX_ROWS,
    MAX_ROWS_HARD_CAP,
    check_business_status as _check_business_status,
    get_collection_and_quality_status as _get_collection_and_quality_status,
    get_monthly_meal_summary as _get_monthly_meal_summary,
    get_school_profile as _get_school_profile,
    search_meal_bids as _search_meal_bids,
)

SERVER_NAME = "school-meal-scm-mcp"
SERVER_VERSION = "3.4.0"
SUPPORTED_TRANSPORTS: tuple[str, ...] = ("stdio", "streamable-http")

REGISTERED_TOOL_NAMES: tuple[str, ...] = (
    "get_school_profile",
    "get_monthly_meal_summary",
    "get_collection_and_quality_status",
    "check_business_status",
    "search_meal_bids",
    "get_daily_scm_risk",
    "get_ingredient_price_alerts",
)


class _FallbackMCP:
    """Minimal pure-Python stand-in for FastMCP used only when fastmcp is absent."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._tools: dict[str, Callable[..., Any]] = {}

    def tool(self, name: str | None = None, description: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            tool_name = name or fn.__name__
            self._tools[tool_name] = fn
            return fn

        return _decorator

    def run(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError(
            "fastmcp is not installed. Install mcp_server dependencies with "
            "`uv sync` or `pip install ./mcp_server` before starting the MCP server."
        )


try:
    from fastmcp import FastMCP  # type: ignore

    USING_FASTMCP = True
    mcp: Any = FastMCP(SERVER_NAME)
except ImportError:
    USING_FASTMCP = False
    mcp = _FallbackMCP(SERVER_NAME)

_LOCAL_REGISTRY: dict[str, Callable[..., Any]] = {}


def _register_readonly(fn: Callable[..., Any]) -> Callable[..., Any]:
    _LOCAL_REGISTRY[fn.__name__] = fn
    return mcp.tool(name=fn.__name__, description=(fn.__doc__ or "").strip())(fn)


@_register_readonly
def get_school_profile(
    query: str,
    office_code: str | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """학교명·학교코드·교육청·지역으로 학교 마스터 프로필 및 2025 결산(G1/G5 분리) 조회 (읽기 전용)."""
    return _get_school_profile(query=query, office_code=office_code, max_rows=max_rows, loader=DataStoreLoader())


@_register_readonly
def get_monthly_meal_summary(
    ym: str,
    office_code: str | None = None,
    school_code: str | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """월별 급식(조식/중식/석식), 학사일정(DISTINCT), ORPLC_INFO 원산지 품질 요약 조회 (읽기 전용)."""
    return _get_monthly_meal_summary(
        ym=ym, office_code=office_code, school_code=school_code, max_rows=max_rows, loader=DataStoreLoader()
    )


@_register_readonly
def get_collection_and_quality_status(ym: str | None = None) -> dict[str, Any]:
    """manifest.json 수집 현황과 SQLite G1~G5 가드레일·unmatched·region_patched·감사로그 조회 (읽기 전용)."""
    return _get_collection_and_quality_status(ym=ym, loader=DataStoreLoader())


@_register_readonly
def check_business_status(
    business_numbers: list[str],
    max_rows: int = MAX_ROWS_HARD_CAP,
) -> dict[str, Any]:
    """국세청 사업자등록 상태조회(계속/휴업/폐업/미등록 요약) (공공데이터포털 data.go.kr, 읽기 전용)."""
    return _check_business_status(
        business_numbers=business_numbers,
        max_rows=max_rows,
        client=DataGoKrClient(),
    )


@_register_readonly
def search_meal_bids(
    keyword: str = "학교급식",
    days: int = DEFAULT_BID_DAYS,
    region: str | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """조달청 나라장터 물품 입찰공고 검색(최근 1~7일, 마감임박·예산 요약) (공공데이터포털 data.go.kr, 읽기 전용)."""
    return _search_meal_bids(
        keyword=keyword,
        days=days,
        region=region,
        max_rows=max_rows,
        client=DataGoKrClient(),
    )


@_register_readonly
def get_daily_scm_risk(
    office_code: str = "B10",
    date: str | None = None,
) -> dict[str, Any]:
    """교육청 권역별 일일 기상 배송 지연 + 식자재 도매가 급등 종합 리스크 요약 조회 (공공데이터포털 data.go.kr, 읽기 전용)."""
    return _get_daily_scm_risk(office_code=office_code, date=date)


@_register_readonly
def get_ingredient_price_alerts(
    office_code: str = "B10",
    date: str | None = None,
    max_items: int = GROUP_C_DEFAULT_MAX_ITEMS,
) -> dict[str, Any]:
    """대표 품종 고정 단가(KRW/kg), 1주·1개월 등락률, 경보 등급 기반 주요 식자재 도매가 급등 경보 조회 (공공데이터포털 data.go.kr 15156057, 읽기 전용)."""
    return _get_ingredient_price_alerts(
        office_code=office_code,
        date=date,
        max_items=max_items,
    )


def list_registered_tool_names() -> list[str]:
    """Return sorted list of tool names registered on this MCP server."""
    return sorted(_LOCAL_REGISTRY.keys())


def resolve_transport(transport: str | None = None) -> str:
    """Resolve and validate ``MCP_TRANSPORT`` (defaults to ``stdio``)."""
    raw = transport if transport is not None else os.getenv("MCP_TRANSPORT", "stdio")
    norm = str(raw or "stdio").strip().lower()
    if norm not in SUPPORTED_TRANSPORTS:
        raise ValueError(
            f"Unsupported MCP_TRANSPORT={norm!r}. Supported values: {', '.join(SUPPORTED_TRANSPORTS)}."
        )
    return norm


def _is_truthy(val: str | None) -> bool:
    return str(val or "").strip().lower() in ("1", "true", "yes", "on")


def ensure_http_auth_config(auth_token: str | None, *, allow_unauthenticated: bool = False) -> None:
    """Fail closed when ``streamable-http`` starts without ``MCP_AUTH_TOKEN``."""
    if auth_token and str(auth_token).strip():
        return
    if allow_unauthenticated:
        return
    raise RuntimeError(
        "MCP_AUTH_TOKEN is required when MCP_TRANSPORT=streamable-http "
        "(원격 HTTP 모드는 보안상 MCP_AUTH_TOKEN 없이는 기동하지 않습니다). "
        "Set MCP_AUTH_TOKEN or explicitly set MCP_ALLOW_UNAUTHENTICATED=1 for local testing only."
    )


def is_token_valid(provided: str | None, expected: str) -> bool:
    """Constant-time token verification via ``hmac.compare_digest``."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def _extract_token_from_scope(scope: dict[str, Any]) -> str | None:
    """Extract token from ``Authorization: Bearer <token>`` header or ``?token=<token>`` query."""
    headers = scope.get("headers") or []
    for raw_k, raw_v in headers:
        if raw_k.lower() == b"authorization":
            auth_val = raw_v.decode("latin-1").strip()
            if auth_val.lower().startswith("bearer "):
                token = auth_val[7:].strip()
                if token:
                    return token
    raw_qs = scope.get("query_string") or b""
    if raw_qs:
        parsed = parse_qs(raw_qs.decode("latin-1"), keep_blank_values=False)
        vals = parsed.get("token")
        if vals and vals[0].strip():
            return vals[0].strip()
    return None


async def _send_json(send: Callable[..., Any], status_code: int, payload: dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class _MCPAuthASGIApp:
    """Pure ASGI wrapper protecting ``/mcp`` with constant-time token auth while keeping ``/health`` open."""

    def __init__(self, inner_app: Any, *, auth_token: str | None) -> None:
        self._inner = inner_app
        self._auth_token = str(auth_token).strip() if auth_token else None

    async def __call__(self, scope: dict[str, Any], receive: Callable[..., Any], send: Callable[..., Any]) -> None:
        if scope.get("type") != "http":
            await self._inner(scope, receive, send)
            return

        path = str(scope.get("path") or "")
        method = str(scope.get("method") or "GET").upper()

        if path == "/health" and method == "GET":
            await _send_json(
                send,
                200,
                {
                    "status": "ok",
                    "version": SERVER_VERSION,
                    "transport": "streamable-http",
                },
            )
            return

        if (path == "/mcp" or path.startswith("/mcp/")) and self._auth_token:
            provided = _extract_token_from_scope(scope)
            if not is_token_valid(provided, self._auth_token):
                await _send_json(
                    send,
                    401,
                    {
                        "status": "unauthorized",
                        "message": "유효한 인증 토큰(Authorization: Bearer <token> 또는 ?token=<token>)이 필요합니다.",
                    },
                )
                return

        try:
            await self._inner(scope, receive, send)
        except Exception as exc:  # pragma: no cover - defensive secret masking on unexpected errors
            safe_msg = mask_secret(str(exc), self._auth_token)
            safe_msg = mask_secret(safe_msg, os.getenv("DATA_GO_KR_API_KEY"))
            await _send_json(
                send,
                500,
                {"status": "error", "message": safe_msg},
            )


def _create_default_mcp_http_app() -> Any:
    if not USING_FASTMCP:
        raise RuntimeError(
            "fastmcp is not installed. Install mcp_server dependencies with "
            "`uv sync` or `pip install ./mcp_server` before starting streamable-http mode."
        )
    if hasattr(mcp, "http_app"):
        return mcp.http_app(path="/mcp")
    if hasattr(mcp, "streamable_http_app"):
        return mcp.streamable_http_app()
    raise RuntimeError("Installed fastmcp version does not expose http_app() or streamable_http_app().")


def build_http_app(
    mcp_app: Any | None = None,
    *,
    auth_token: str | None = None,
    allow_unauthenticated: bool | None = None,
) -> Any:
    """Build the ASGI application for ``MCP_TRANSPORT=streamable-http``."""
    resolved_token = auth_token if auth_token is not None else os.getenv("MCP_AUTH_TOKEN", "").strip() or None
    resolved_allow = (
        bool(allow_unauthenticated)
        if allow_unauthenticated is not None
        else _is_truthy(os.getenv("MCP_ALLOW_UNAUTHENTICATED"))
    )
    ensure_http_auth_config(resolved_token, allow_unauthenticated=resolved_allow)
    inner = mcp_app if mcp_app is not None else _create_default_mcp_http_app()
    return _MCPAuthASGIApp(inner, auth_token=resolved_token)


def main() -> None:
    transport = resolve_transport()
    if transport == "stdio":
        mcp.run()
        return

    import uvicorn  # type: ignore

    app = build_http_app()
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
