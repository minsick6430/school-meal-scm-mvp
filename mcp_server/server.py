"""FastMCP entrypoint for school-meal-scm-mvp Group A + B (strictly 5 read-only tools).

Compatible with FastMCP v2–v4 when installed, and exposes a clean pure-Python
fallback registry so headless unit tests can verify registered tools without
requiring external MCP packages.
"""
from __future__ import annotations

from typing import Any, Callable

from .clients.data_go_kr import DataGoKrClient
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
REGISTERED_TOOL_NAMES: tuple[str, ...] = (
    "get_school_profile",
    "get_monthly_meal_summary",
    "get_collection_and_quality_status",
    "check_business_status",
    "search_meal_bids",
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


def list_registered_tool_names() -> list[str]:
    """Return sorted list of tool names registered on this MCP server."""
    return sorted(_LOCAL_REGISTRY.keys())


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
