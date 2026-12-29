"""Read-only data.go.kr aT daily wholesale/retail price client (dataset 15156057).

Verified live endpoint & parameters (한국농수산식품유통공사_일별 도,소매 가격정보 조회, 15156057):
  - Base URL: ``https://apis.data.go.kr/B552845/perDay``
  - Endpoint: ``/price``
  - Auth: ``serviceKey`` (``DATA_GO_KR_API_KEY``)
  - Filters:
      - ``cond[se_cd::EQ]="02"`` (중도매)
      - ``cond[ctgry_cd::EQ]`` (부류코드, e.g. ``"200"``)
      - ``cond[item_cd::EQ]`` (품목코드, e.g. ``"211"``)
      - ``cond[exmn_ymd::GTE]`` / ``cond[exmn_ymd::LTE]`` (직전 35일 범위 조회로 1주/1개월 등락률 실계산)
      - ``numOfRows="1000"`` + ``totalCount > 1000`` 자동 페이지네이션
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import httpx

from ..config import RadarConfig
from ..models.ingredients import MONITORED_INGREDIENTS, IngredientSpec
from .data_go_kr import extract_data_go_kr_page
from .http_base import RadarAPIError, RadarAuthError, RadarQuotaError, ReadOnlyHttpClient

DATA_GO_KR_PRICE_DATASET_ID = "15156057"
DATA_GO_KR_PRICE_BASE_URL = "https://apis.data.go.kr/B552845/perDay"
DATA_GO_KR_PRICE_URL = f"{DATA_GO_KR_PRICE_BASE_URL}/price"

WHOLESALE_PRICE_TYPE_CODE = "02"
PRICE_DEFAULT_NUM_OF_ROWS = 1000
PRICE_DEFAULT_LOOKBACK_DAYS = 35
PRICE_MAX_FALLBACK_DAYS = 3
PRICE_MAX_PAGES = 20

_PRICE_VALUE_KEYS: tuple[str, ...] = (
    "exmn_dd_prc",
    "exmn_dd_cnvs_prc",
    "prc",
    "price",
    "dpr1",
)
_DATE_KEYS: tuple[str, ...] = ("exmn_ymd", "regday", "survey_date")


@dataclass(frozen=True)
class PerDayPriceQuerySpec:
    """Verified query parameter spec for data.go.kr 15156057 (B552845/perDay/price)."""

    page_param: str = "pageNo"
    rows_param: str = "numOfRows"
    num_of_rows: int = PRICE_DEFAULT_NUM_OF_ROWS
    format_param: str = "returnType"
    format_value: str = "json"
    date_gte_param: str = "cond[exmn_ymd::GTE]"
    date_lte_param: str = "cond[exmn_ymd::LTE]"
    date_format: str = "%Y%m%d"
    price_type_param: str = "cond[se_cd::EQ]"
    price_type_value: str = WHOLESALE_PRICE_TYPE_CODE
    category_param: str = "cond[ctgry_cd::EQ]"
    item_param: str = "cond[item_cd::EQ]"
    region_param: str = "cond[sgg_cd::EQ]"
    # Keep region filtering client-side so fallback to national average & 17-office batch caching work cleanly
    send_region_filter: bool = False
    max_pages: int = PRICE_MAX_PAGES


DEFAULT_PRICE_QUERY_SPEC = PerDayPriceQuerySpec()


@dataclass(frozen=True)
class KamisFetchResult:
    price_as_of_date: str
    fallback_days_back: int
    items: list[dict[str, Any]]
    dataset_id: str = DATA_GO_KR_PRICE_DATASET_ID
    endpoint: str = DATA_GO_KR_PRICE_URL
    observed_item_keys: tuple[str, ...] = ()
    pages_fetched: int = 1


def _extract_safe_sample_keys(items: list[dict[str, Any]]) -> tuple[str, ...]:
    """Return sorted key names only from the first item dict (never exposes values/secrets)."""
    for row in items:
        if isinstance(row, dict) and row:
            return tuple(sorted(str(k) for k in row.keys()))
    return ()


def _has_any_known_price_key(items: list[dict[str, Any]]) -> bool:
    return any(any(key in row for key in _PRICE_VALUE_KEYS) for row in items if isinstance(row, dict))


def _row_has_valid_price(row: dict[str, Any]) -> bool:
    for key in _PRICE_VALUE_KEYS:
        raw = row.get(key)
        if isinstance(raw, (int, float)) and raw > 0:
            return True
        if isinstance(raw, str):
            cleaned = raw.replace(",", "").strip()
            if cleaned and cleaned not in ("-", "0"):
                try:
                    if float(cleaned) > 0:
                        return True
                except ValueError:
                    continue
    return False


def _parse_row_date(row: dict[str, Any]) -> date | None:
    for key in _DATE_KEYS:
        raw = row.get(key)
        if not raw:
            continue
        text = str(raw).strip()
        for fmt in ("%Y%m%d", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
    return None


def _resolve_target_specs(
    *,
    category_codes: tuple[str, ...],
    item_codes: tuple[str, ...] | None = None,
) -> list[IngredientSpec]:
    cat_set = set(category_codes)
    item_set = set(item_codes) if item_codes else None
    specs = [
        spec
        for spec in MONITORED_INGREDIENTS
        if spec.category_code in cat_set and (item_set is None or spec.item_code in item_set)
    ]
    return specs


class KamisClient:
    """Read-only client for data.go.kr 15156057 (B552845/perDay/price) using DATA_GO_KR_API_KEY."""

    def __init__(
        self,
        config: RadarConfig,
        *,
        http_client: ReadOnlyHttpClient | None = None,
        transport: httpx.BaseTransport | None = None,
        query_spec: PerDayPriceQuerySpec = DEFAULT_PRICE_QUERY_SPEC,
    ) -> None:
        self._config = config
        self._http = http_client or ReadOnlyHttpClient(config, transport=transport)
        self._spec = query_spec

    def _build_params(
        self,
        *,
        api_key: str,
        start_date: date,
        end_date: date,
        category_code: str,
        item_code: str | None,
        country_code: str,
        page_no: int,
    ) -> dict[str, Any]:
        spec = self._spec
        params: dict[str, Any] = {
            "serviceKey": api_key,
            spec.page_param: page_no,
            spec.rows_param: spec.num_of_rows,
            spec.format_param: spec.format_value,
            spec.price_type_param: spec.price_type_value,
            spec.category_param: category_code,
            spec.date_gte_param: start_date.strftime(spec.date_format),
            spec.date_lte_param: end_date.strftime(spec.date_format),
        }
        if item_code:
            params[spec.item_param] = item_code
        if spec.send_region_filter and country_code:
            params[spec.region_param] = country_code
        return params

    def _fetch_paginated_range(
        self,
        *,
        api_key: str,
        start_date: date,
        end_date: date,
        category_code: str,
        item_code: str | None,
        country_code: str,
    ) -> tuple[list[dict[str, Any]], int, bool]:
        """Fetch all pages for one (category, item) over [start_date, end_date]."""
        collected: list[dict[str, Any]] = []
        pages_fetched = 0
        had_no_data = False
        spec = self._spec

        for page_no in range(1, spec.max_pages + 1):
            params = self._build_params(
                api_key=api_key,
                start_date=start_date,
                end_date=end_date,
                category_code=category_code,
                item_code=item_code,
                country_code=country_code,
                page_no=page_no,
            )
            response = self._http.get(DATA_GO_KR_PRICE_URL, params=params, source="PRICE")
            try:
                page = extract_data_go_kr_page(
                    response,
                    source="PRICE",
                    config=self._config,
                    allow_empty_items=False,
                )
            except (RadarAuthError, RadarQuotaError):
                raise
            except RadarAPIError as exc:
                if exc.code in ("03", "EMPTY_ITEMS"):
                    had_no_data = True
                    break
                raise

            pages_fetched += 1
            for row in page.items:
                enriched = dict(row)
                if "category_code" not in enriched and "ctgry_cd" not in enriched:
                    enriched["category_code"] = category_code
                collected.append(enriched)

            effective_rows = page.num_of_rows or spec.num_of_rows
            if page.total_count is None or len(collected) >= page.total_count:
                break
            if page_no * effective_rows >= page.total_count:
                break
            if not page.items:
                break

        return collected, pages_fetched, had_no_data

    def fetch_wholesale_prices(
        self,
        *,
        target_date: date,
        category_codes: tuple[str, ...],
        country_code: str = "",
        item_codes: tuple[str, ...] | None = None,
        lookback_days: int = PRICE_DEFAULT_LOOKBACK_DAYS,
        max_fallback_days: int = PRICE_MAX_FALLBACK_DAYS,
    ) -> KamisFetchResult:
        """Fetch 35-day wholesale price series from B552845/perDay/price with pagination."""
        api_key = self._config.normalized_data_go_kr_key
        if not api_key:
            raise RadarAuthError(
                "DATA_GO_KR_API_KEY가 설정되지 않았습니다.",
                source="PRICE",
                code="MISSING_API_KEY",
                config=self._config,
            )

        start_date = target_date - timedelta(days=max(0, int(lookback_days)))
        target_specs = _resolve_target_specs(
            category_codes=category_codes,
            item_codes=item_codes,
        )

        # Query per monitored (category_code, item_code) to keep payload compact (~700 rows/35d/item).
        # If category_codes don't match any monitored spec, fall back to category-level query.
        query_targets: list[tuple[str, str | None]] = (
            [(spec.category_code, spec.item_code) for spec in target_specs]
            if target_specs
            else [(cat, None) for cat in category_codes]
        )

        all_items: list[dict[str, Any]] = []
        total_pages = 0
        saw_no_data = False

        for cat_code, item_code in query_targets:
            rows, pages, had_no_data = self._fetch_paginated_range(
                api_key=api_key,
                start_date=start_date,
                end_date=target_date,
                category_code=cat_code,
                item_code=item_code,
                country_code=country_code,
            )
            all_items.extend(rows)
            total_pages += pages
            saw_no_data = saw_no_data or had_no_data

        if not all_items:
            err_code = "03" if (max_fallback_days == 0 and saw_no_data) else "PRICE_NO_DATA"
            raise RadarAPIError(
                f"data.go.kr 일별 도매가격(15156057) 데이터가 {start_date.isoformat()}~{target_date.isoformat()} 구간에 비어 있습니다.",
                source="PRICE",
                code=err_code,
                status_code=200,
                config=self._config,
            )

        sample_keys = _extract_safe_sample_keys(all_items)
        if not _has_any_known_price_key(all_items):
            raise RadarAPIError(
                "data.go.kr 일별 도매가격(15156057) 응답에서 가격 필드를 찾을 수 없습니다. "
                f"기대 키={list(_PRICE_VALUE_KEYS)}, 실제 응답 키={list(sample_keys)}",
                source="PRICE",
                code="PRICE_SCHEMA_MISMATCH",
                status_code=200,
                config=self._config,
            )

        valid_rows = [row for row in all_items if _row_has_valid_price(row)]
        if not valid_rows:
            raise RadarAPIError(
                f"data.go.kr 일별 도매가격(15156057) 응답({len(all_items)}건)에 유효한 양수 가격 행이 없습니다.",
                source="PRICE",
                code="PRICE_NO_DATA",
                status_code=200,
                config=self._config,
            )

        valid_dates = [
            row_dt
            for row in valid_rows
            if (row_dt := _parse_row_date(row)) is not None and row_dt <= target_date
        ]
        if valid_dates:
            latest_date = max(valid_dates)
            fallback_days_back = (target_date - latest_date).days
            if fallback_days_back > max_fallback_days:
                raise RadarAPIError(
                    f"data.go.kr 일별 도매가격(15156057) 최근 조사일({latest_date.isoformat()})이 "
                    f"기준일({target_date.isoformat()}) 대비 {fallback_days_back}일 이전(허용 {max_fallback_days}일 초과)입니다.",
                    source="PRICE",
                    code="PRICE_NO_DATA",
                    status_code=200,
                    config=self._config,
                )
            as_of_str = latest_date.isoformat()
        else:
            as_of_str = target_date.isoformat()
            fallback_days_back = 0

        return KamisFetchResult(
            price_as_of_date=as_of_str,
            fallback_days_back=fallback_days_back,
            items=all_items,
            observed_item_keys=sample_keys,
            pages_fetched=max(1, total_pages),
        )


DataGoKrPriceClient = KamisClient
