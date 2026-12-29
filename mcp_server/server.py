"""FastMCP entrypoint for school-meal-scm-mvp Group A (strictly 3 read-only tools).

Compatible with FastMCP v2–v4 when installed, and exposes a clean pure-Python
fallback registry so headless unit tests can verify registered tools without
requiring external MCP packages.
"""
from __future__ import annotations

from typing import Any, Callable

from .loader import DataStoreLoader
from .tools import (
    DEFAULT_MAX_ROWS,
    get_collection_and_quality_status as _get_collection_and_quality_status,
    get_monthly_meal_summary as _get_monthly_meal_summary,
    get_school_profile as _get_school_profile,
)

SERVER_NAME = "school-meal-scm-mcp"
REGISTERED_TOOL_NAMES: tuple[str, ...] = (
    "get_school_profile",
    "get_monthly_meal_summary",
    "get_collection_and_quality_status",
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


def list_registered_tool_names() -> list[str]:
    """Return sorted list of tool names registered on this MCP server."""
    return sorted(_LOCAL_REGISTRY.keys())


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
