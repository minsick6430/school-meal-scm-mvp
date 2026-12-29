"""Wholesale price normalizer for data.go.kr 15156057 (B552845/perDay/price) and mock fixtures.

Handles verified 15156057 real-world response traits:
  - Parenthetical unit annotations: ``unit="kg(그물망 3포기)"``, ``unit_sz="10"`` -> ``per_kg``
    with ``KRW/kg = exmn_dd_prc / unit_sz`` (e.g. ``8400 / 10 = 840.0``), instead of blindly
    trusting ``exmn_dd_cnvs_prc`` which can echo box price.
  - Multiple market/variety/grade rows per day:
      1) Prioritize ``grd_cd="04"`` (상품) / ``preferred_rank``
      2) Prioritize rows matching ``sgg_cd`` (e.g. ``"1101"`` Seoul, ``"2100"`` Busan),
         falling back cleanly to national average when unmatched
      3) Aggregate daily representative ``KRW/kg`` and ``price_krw``
  - 35-day range WoW (``-7d ± 2d``) and MoM (``-30d ± 4d``) percentage calculations with
    safe ``None`` handling when historical dates are missing.
  - P-G1 anomaly guardrail and safe key-list-only caveat guard on schema/matching failures.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import Any

from ..models.ingredients import BASKET_BY_CODE, BASKET_BY_NAME, IngredientSpec
from ..models.schemas import IngredientPriceAlertItem, UnitBasis

_PAREN_NOTE_RE = re.compile(r"\([^)]*\)")
_WEIGHT_KG_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*kg\s*$", re.IGNORECASE)
_WEIGHT_G_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*g\s*$", re.IGNORECASE)
_BARE_KG_RE = re.compile(r"^\s*kg\s*$", re.IGNORECASE)
_BARE_G_RE = re.compile(r"^\s*g\s*$", re.IGNORECASE)
_LEADING_NUM_RE = re.compile(r"^\s*\d")

PREFERRED_GRADE_CODE = "04"  # 상품
ANOMALY_PCT_CHANGE_LIMIT = 200.0

ITEM_CODE_KEYS: tuple[str, ...] = ("item_cd", "item_code")
ITEM_NAME_KEYS: tuple[str, ...] = ("item_nm", "item_name")
VARIETY_CODE_KEYS: tuple[str, ...] = ("vrty_cd", "kind_code")
KIND_NAME_KEYS: tuple[str, ...] = ("vrty_nm", "kind_name")
GRADE_CODE_KEYS: tuple[str, ...] = ("grd_cd", "grade_code")
RANK_KEYS: tuple[str, ...] = ("grd_nm", "rank")
REGION_CODE_KEYS: tuple[str, ...] = ("sgg_cd", "country_code")
DATE_KEYS: tuple[str, ...] = ("exmn_ymd", "regday", "survey_date")
UNIT_KEYS: tuple[str, ...] = ("unit", "unit_nm")
UNIT_SIZE_KEYS: tuple[str, ...] = ("unit_sz", "unit_qty")
PRICE_KEYS: tuple[str, ...] = ("exmn_dd_prc", "prc", "dpr1")
KG_PRICE_KEYS: tuple[str, ...] = ("exmn_dd_cnvs_prc", "kg_cnvs_prc")


@dataclass(frozen=True)
class NormalizedPriceBasket:
    items: list[IngredientPriceAlertItem]
    monitored_count: int
    valid_count: int
    anomaly_count: int
    caveats: list[str]


@dataclass(frozen=True)
class _ParsedRow:
    raw: dict[str, Any]
    survey_date: date | None
    variety_code: str
    grade_code: str
    rank: str
    kind_name: str
    sgg_cd: str
    raw_unit: str
    unit_basis: UnitBasis
    kg_qty: float | None
    price_raw: Any
    price_krw: float | None
    price_per_kg: float | None


@dataclass(frozen=True)
class _DailyRepresentative:
    survey_date: date
    price_krw: float
    normalized_price_per_kg: float | None
    unit_basis: UnitBasis
    raw_unit: str
    rank: str
    kind_name: str
    region_matched: bool
    sample_row: dict[str, Any]


def _first_present(row: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in row and row[key] is not None and str(row[key]).strip() != "":
            return row[key]
    return None


def _parse_positive_float(raw_value: Any) -> float | None:
    if raw_value is None or isinstance(raw_value, (list, dict)):
        return None
    if isinstance(raw_value, (int, float)):
        val = float(raw_value)
        return val if val > 0 else None
    cleaned = str(raw_value).replace(",", "").strip()
    if not cleaned or cleaned in ("-", "null", "None"):
        return None
    try:
        val = float(cleaned)
    except ValueError:
        return None
    return val if val > 0 else None


def _parse_survey_date(row: dict[str, Any]) -> date | None:
    raw = _first_present(row, DATE_KEYS)
    if not raw:
        return None
    text = str(raw).strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _compose_raw_unit(unit_val: str, size_val: str) -> str:
    """Combine separate unit size + unit (e.g. '10' + 'kg(그물망 3포기)' -> '10kg(그물망 3포기)')."""
    u = unit_val.strip()
    s = size_val.strip()
    if s and u:
        if _LEADING_NUM_RE.match(u):
            return u
        return f"{s}{u}"
    return u


def parse_kamis_price(raw_value: Any) -> float | None:
    """Clean wholesale price string into float KRW, isolating '-', '', '0', and [] as None."""
    return _parse_positive_float(raw_value)


def parse_kamis_unit_to_kg(
    raw_unit: str | None,
    unit_size: Any = None,
) -> tuple[UnitBasis, float | None]:
    """Classify unit string into ('per_kg', kg_qty) or ('per_unit', None).

    Parenthetical notes such as ``"kg(그물망 3포기)"`` or ``"10kg(상자)"`` are stripped
    before matching weight units, and ``unit_size`` (e.g. ``"10"``) is applied when the
    unit text has no leading quantity. Non-weight units such as ``"1판(30구)"``, ``"20개"``,
    ``"1포기"`` remain strictly ``"per_unit"``.
    """
    text = str(raw_unit or "").strip()
    if not text:
        return "unknown", None

    stripped = _PAREN_NOTE_RE.sub("", text).strip()
    if not stripped:
        return "unknown", None

    m_kg = _WEIGHT_KG_RE.match(stripped)
    if m_kg:
        qty = float(m_kg.group(1))
        return ("per_kg", qty) if qty > 0 else ("unknown", None)

    m_g = _WEIGHT_G_RE.match(stripped)
    if m_g:
        grams = float(m_g.group(1))
        return ("per_kg", grams / 1000.0) if grams > 0 else ("unknown", None)

    size_num = _parse_positive_float(unit_size)
    if _BARE_KG_RE.match(stripped):
        qty = size_num if size_num is not None else 1.0
        return "per_kg", qty

    if _BARE_G_RE.match(stripped):
        grams = size_num if size_num is not None else 1.0
        return "per_kg", grams / 1000.0

    return "per_unit", None


def _pct_change(current: float | None, baseline: float | None) -> float | None:
    if current is None or baseline is None or baseline <= 0:
        return None
    return round(((current - baseline) / baseline) * 100.0, 1)


def _match_ingredient_spec(row: dict[str, Any]) -> IngredientSpec | None:
    code = str(_first_present(row, ITEM_CODE_KEYS) or "").strip()
    if code in BASKET_BY_CODE:
        return BASKET_BY_CODE[code]
    name = str(_first_present(row, ITEM_NAME_KEYS) or "").strip()
    if name in BASKET_BY_NAME:
        return BASKET_BY_NAME[name]
    return None


def _parse_row(row: dict[str, Any], spec: IngredientSpec) -> _ParsedRow:
    unit_val = str(_first_present(row, UNIT_KEYS) or "").strip()
    size_val = str(_first_present(row, UNIT_SIZE_KEYS) or "").strip()
    raw_unit = _compose_raw_unit(unit_val, size_val)
    unit_basis, kg_qty = parse_kamis_unit_to_kg(unit_val, unit_size=size_val or None)

    price_raw = _first_present(row, PRICE_KEYS)
    price_krw = parse_kamis_price(price_raw)
    direct_kg_price = parse_kamis_price(_first_present(row, KG_PRICE_KEYS))

    # Prefer exact price_krw / kg_qty over exmn_dd_cnvs_prc (which in 15156057 can echo box price)
    price_per_kg: float | None = None
    if unit_basis == "per_kg":
        if price_krw is not None and kg_qty and kg_qty > 0:
            price_per_kg = round(price_krw / kg_qty, 2)
        elif direct_kg_price is not None:
            price_per_kg = round(direct_kg_price, 2)

    return _ParsedRow(
        raw=row,
        survey_date=_parse_survey_date(row),
        variety_code=str(_first_present(row, VARIETY_CODE_KEYS) or "").strip(),
        grade_code=str(_first_present(row, GRADE_CODE_KEYS) or "").strip(),
        rank=str(_first_present(row, RANK_KEYS) or spec.preferred_rank).strip(),
        kind_name=str(_first_present(row, KIND_NAME_KEYS) or "").strip(),
        sgg_cd=str(_first_present(row, REGION_CODE_KEYS) or "").strip(),
        raw_unit=raw_unit,
        unit_basis=unit_basis,
        kg_qty=kg_qty,
        price_raw=price_raw,
        price_krw=price_krw,
        price_per_kg=price_per_kg,
    )


def _variety_key(row: _ParsedRow) -> str:
    """Return canonical variety identifier (vrty_cd preferred, falling back to vrty_nm)."""
    return row.variety_code or row.kind_name


def _select_representative_variety(
    dated_rows: list[_ParsedRow],
    *,
    spec: IngredientSpec,
    sgg_cd: str,
) -> str | None:
    """Pick a single representative vrty_cd/vrty_nm active on the latest date.

    Priority order (prevents mixing distinct varieties such as 애호박 vs 쥬키니):
      1. Weight-based unit (``per_kg``, e.g. 10kg box) over non-weight (``per_unit``)
      2. Preferred grade (``grd_cd="04"`` / ``preferred_rank``) present on latest date
      3. Target region (``sgg_cd``) matched on latest date
      4. More distinct survey dates covered across the 35-day window (for WoW/MoM continuity)
      5. Higher row count on the latest date
      6. Deterministic tie-break by variety key ascending
    """
    valid_dated = [r for r in dated_rows if r.price_krw is not None and r.survey_date is not None]
    if not valid_dated:
        return None

    latest_dt = max(r.survey_date for r in valid_dated if r.survey_date is not None)
    latest_rows = [r for r in valid_dated if r.survey_date == latest_dt]

    target_sgg = str(sgg_cd or "").strip()
    by_vkey_latest: dict[str, list[_ParsedRow]] = {}
    for r in latest_rows:
        vk = _variety_key(r)
        if vk:
            by_vkey_latest.setdefault(vk, []).append(r)

    if not by_vkey_latest:
        return None

    date_coverage: dict[str, set[date]] = {}
    for r in valid_dated:
        vk = _variety_key(r)
        if vk and r.survey_date is not None:
            date_coverage.setdefault(vk, set()).add(r.survey_date)

    def _score_variety(vk: str) -> tuple[int, int, int, int, int, str]:
        l_rows = by_vkey_latest[vk]
        has_per_kg = any(r.unit_basis == "per_kg" for r in l_rows)
        has_pref_grade = any(
            (r.grade_code == PREFERRED_GRADE_CODE) or (r.rank == spec.preferred_rank)
            for r in l_rows
        )
        has_region = bool(target_sgg and any(r.sgg_cd == target_sgg for r in l_rows))
        coverage = len(date_coverage.get(vk, ()))
        return (
            0 if has_per_kg else 1,
            0 if has_pref_grade else 1,
            0 if has_region else 1,
            -coverage,
            -len(l_rows),
            vk,
        )

    return min(by_vkey_latest.keys(), key=_score_variety)


def _select_grade_and_region_pool(
    rows: list[_ParsedRow],
    *,
    spec: IngredientSpec,
    sgg_cd: str,
) -> tuple[list[_ParsedRow], bool]:
    """Filter valid-price rows by grd_cd='04'/preferred_rank first, then sgg_cd (or national avg)."""
    valid = [r for r in rows if r.price_krw is not None]
    if not valid:
        return [], False

    # 1) Grade priority: grd_cd == '04' (상품) or preferred_rank match
    preferred_grade = [
        r
        for r in valid
        if (r.grade_code == PREFERRED_GRADE_CODE) or (r.rank == spec.preferred_rank)
    ]
    grade_pool = preferred_grade if preferred_grade else valid

    # 2) Region priority: matching sgg_cd if provided and available, else national average
    target_sgg = str(sgg_cd or "").strip()
    if target_sgg:
        region_rows = [r for r in grade_pool if r.sgg_cd == target_sgg]
        if region_rows:
            return region_rows, True

    return grade_pool, False


def _aggregate_daily_representative(
    survey_date: date,
    rows: list[_ParsedRow],
    *,
    spec: IngredientSpec,
    sgg_cd: str,
) -> _DailyRepresentative | None:
    pool, region_matched = _select_grade_and_region_pool(rows, spec=spec, sgg_cd=sgg_cd)
    if not pool:
        return None

    # Pick dominant raw_unit for consistent display price_krw
    unit_counts = Counter((r.raw_unit, r.unit_basis) for r in pool)
    dominant_unit, dominant_basis = sorted(
        unit_counts.items(), key=lambda kv: (-kv[1], kv[0][0])
    )[0][0]
    dominant_rows = [r for r in pool if r.raw_unit == dominant_unit]

    avg_price_krw = round(
        sum(r.price_krw for r in dominant_rows if r.price_krw is not None) / len(dominant_rows),
        2,
    )

    per_kg_vals = [r.price_per_kg for r in pool if r.price_per_kg is not None]
    avg_per_kg = round(sum(per_kg_vals) / len(per_kg_vals), 2) if per_kg_vals else None

    kind_counts = Counter(r.kind_name for r in dominant_rows if r.kind_name)
    rep_kind = (
        sorted(kind_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        if kind_counts
        else ""
    )
    rank_counts = Counter(r.rank for r in dominant_rows if r.rank)
    rep_rank = (
        sorted(rank_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        if rank_counts
        else spec.preferred_rank
    )

    return _DailyRepresentative(
        survey_date=survey_date,
        price_krw=avg_price_krw,
        normalized_price_per_kg=avg_per_kg,
        unit_basis=dominant_basis,
        raw_unit=dominant_unit,
        rank=rep_rank,
        kind_name=rep_kind,
        region_matched=region_matched,
        sample_row=dominant_rows[0].raw,
    )


def _find_nearest_baseline(
    series: dict[date, _DailyRepresentative],
    *,
    anchor_date: date,
    min_date: date,
    max_date: date,
) -> _DailyRepresentative | None:
    """Find the representative closest to anchor_date within [min_date, max_date]."""
    candidates = [
        (abs((d - anchor_date).days), d, rep)
        for d, rep in series.items()
        if min_date <= d <= max_date
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda t: (t[0], -t[1].toordinal()))
    return candidates[0][2]


def _rep_comparison_value(
    current: _DailyRepresentative,
    baseline: _DailyRepresentative | None,
) -> tuple[float | None, float | None]:
    if baseline is None:
        return None, None
    if (
        current.normalized_price_per_kg is not None
        and baseline.normalized_price_per_kg is not None
    ):
        return current.normalized_price_per_kg, baseline.normalized_price_per_kg
    return current.price_krw, baseline.price_krw


def _check_anomaly(
    *,
    price_krw: float | None,
    price_raw: Any,
    dod_pct: float | None,
    wow_pct: float | None,
) -> tuple[bool, str | None]:
    if price_krw is None:
        raw_str = str(price_raw or "").replace(",", "").strip()
        if raw_str and raw_str not in ("-", "null", "None"):
            try:
                if float(raw_str) <= 0:
                    return True, f"P-G1: 비정상 단가({raw_str})"
            except ValueError:
                pass
        return False, None

    for label, pct in (("전일", dod_pct), ("1주", wow_pct)):
        if pct is not None and abs(pct) > ANOMALY_PCT_CHANGE_LIMIT:
            return True, f"P-G1: {label} 대비 변동률 이상치({pct:+.1f}%)"
    return False, None


def normalize_kamis_prices(
    raw_items: list[dict[str, Any]],
    *,
    category_codes: tuple[str, ...] | None = None,
    target_date: date | None = None,
    sgg_cd: str = "",
) -> NormalizedPriceBasket:
    """Normalize wholesale price items into standardized KRW/kg & guardrail-checked records."""
    cat_filter = set(category_codes) if category_codes else None
    grouped: dict[str, tuple[IngredientSpec, list[_ParsedRow]]] = {}

    for row in raw_items:
        if not isinstance(row, dict):
            continue
        spec = _match_ingredient_spec(row)
        if spec is None:
            continue
        if cat_filter is not None and spec.category_code not in cat_filter:
            continue
        parsed = _parse_row(row, spec)
        if spec.item_code not in grouped:
            grouped[spec.item_code] = (spec, [parsed])
        else:
            grouped[spec.item_code][1].append(parsed)

    items: list[IngredientPriceAlertItem] = []
    caveats: list[str] = []
    valid_count = 0
    anomaly_count = 0
    valid_without_comparisons = 0

    for _, (spec, parsed_rows) in grouped.items():
        dated_rows = [r for r in parsed_rows if r.survey_date is not None]
        if target_date is not None:
            dated_rows = [r for r in dated_rows if r.survey_date is not None and r.survey_date <= target_date]

        if dated_rows:
            # Time-series path (verified data.go.kr 15156057 perDay/price):
            # Pin a single representative variety (vrty_cd) so multiple varieties never mix.
            pinned_vkey = _select_representative_variety(dated_rows, spec=spec, sgg_cd=sgg_cd)
            if pinned_vkey is not None:
                variety_filtered = [r for r in dated_rows if _variety_key(r) == pinned_vkey]
            else:
                variety_filtered = dated_rows

            by_date: dict[date, list[_ParsedRow]] = {}
            for r in variety_filtered:
                assert r.survey_date is not None
                by_date.setdefault(r.survey_date, []).append(r)

            series: dict[date, _DailyRepresentative] = {}
            for d, day_rows in by_date.items():
                rep = _aggregate_daily_representative(d, day_rows, spec=spec, sgg_cd=sgg_cd)
                if rep is not None:
                    series[d] = rep

            if not series:
                # All rows had missing/non-positive prices -> check P-G1 on latest row
                latest_raw_row = max(dated_rows, key=lambda r: r.survey_date or date.min)
                anomaly_flag, anomaly_reason = _check_anomaly(
                    price_krw=None,
                    price_raw=latest_raw_row.price_raw,
                    dod_pct=None,
                    wow_pct=None,
                )
                if anomaly_flag:
                    anomaly_count += 1
                    caveats.append(
                        f"식자재 '{spec.item_name}' 이상치 격리({anomaly_reason})로 종합 가격 점수 산출에서 제외했습니다."
                    )
                items.append(
                    IngredientPriceAlertItem(
                        item_code=spec.item_code,
                        item_name=str(_first_present(latest_raw_row.raw, ITEM_NAME_KEYS) or spec.item_name).strip(),
                        kind_name=latest_raw_row.kind_name,
                        category_code=spec.category_code,
                        rank=latest_raw_row.rank,
                        raw_unit=latest_raw_row.raw_unit,
                        unit_basis=latest_raw_row.unit_basis,
                        basket_weight=spec.basket_weight,
                        price_krw=None,
                        normalized_price_per_kg=None,
                        anomaly_flag=anomaly_flag,
                        anomaly_reason=anomaly_reason,
                    )
                )
                continue

            latest_dt = max(series.keys())
            latest_rep = series[latest_dt]

            dod_base = _find_nearest_baseline(
                series,
                anchor_date=latest_dt - timedelta(days=1),
                min_date=latest_dt - timedelta(days=3),
                max_date=latest_dt - timedelta(days=1),
            )
            wow_base = _find_nearest_baseline(
                series,
                anchor_date=latest_dt - timedelta(days=7),
                min_date=latest_dt - timedelta(days=9),
                max_date=latest_dt - timedelta(days=5),
            )
            mom_base = _find_nearest_baseline(
                series,
                anchor_date=latest_dt - timedelta(days=30),
                min_date=latest_dt - timedelta(days=34),
                max_date=latest_dt - timedelta(days=26),
            )

            dod_pct = _pct_change(*_rep_comparison_value(latest_rep, dod_base))
            wow_pct = _pct_change(*_rep_comparison_value(latest_rep, wow_base))
            mom_pct = _pct_change(*_rep_comparison_value(latest_rep, mom_base))
            vs_normal_pct: float | None = None

            # Fallback to explicit dpr2/dpr3/dpr5/dpr7 if single-day fixture provided them
            if len(series) == 1:
                row = latest_rep.sample_row
                if dod_pct is None:
                    dod_pct = _pct_change(latest_rep.price_krw, parse_kamis_price(row.get("dpr2")))
                if wow_pct is None:
                    wow_pct = _pct_change(latest_rep.price_krw, parse_kamis_price(row.get("dpr3")))
                if mom_pct is None:
                    mom_pct = _pct_change(latest_rep.price_krw, parse_kamis_price(row.get("dpr5")))
                vs_normal_pct = _pct_change(latest_rep.price_krw, parse_kamis_price(row.get("dpr7")))

            anomaly_flag, anomaly_reason = _check_anomaly(
                price_krw=latest_rep.price_krw,
                price_raw=latest_rep.price_krw,
                dod_pct=dod_pct,
                wow_pct=wow_pct,
            )

            if anomaly_flag:
                anomaly_count += 1
                caveats.append(
                    f"식자재 '{spec.item_name}' 이상치 격리({anomaly_reason})로 종합 가격 점수 산출에서 제외했습니다."
                )
            else:
                valid_count += 1
                if wow_pct is None and mom_pct is None and vs_normal_pct is None:
                    valid_without_comparisons += 1

            items.append(
                IngredientPriceAlertItem(
                    item_code=spec.item_code,
                    item_name=str(_first_present(latest_rep.sample_row, ITEM_NAME_KEYS) or spec.item_name).strip(),
                    kind_name=latest_rep.kind_name,
                    category_code=spec.category_code,
                    rank=latest_rep.rank,
                    raw_unit=latest_rep.raw_unit,
                    unit_basis=latest_rep.unit_basis,
                    basket_weight=spec.basket_weight,
                    price_krw=latest_rep.price_krw,
                    normalized_price_per_kg=latest_rep.normalized_price_per_kg,
                    wow_pct=wow_pct,
                    mom_pct=mom_pct,
                    vs_normal_pct=vs_normal_pct,
                    anomaly_flag=anomaly_flag,
                    anomaly_reason=anomaly_reason,
                )
            )
            continue

        # Snapshot / Mock fixture path (no exmn_ymd column; uses dpr1..dpr7)
        def _rank_key(p: _ParsedRow) -> tuple[int, int]:
            has_price = 0 if p.price_krw is not None else 1
            grade_match = 0 if (p.grade_code == PREFERRED_GRADE_CODE or p.rank == spec.preferred_rank) else 1
            return (has_price, grade_match)

        parsed_rows.sort(key=_rank_key)
        chosen = parsed_rows[0]
        row = chosen.raw

        dpr1 = chosen.price_krw
        dpr2 = parse_kamis_price(row.get("dpr2"))
        dpr3 = parse_kamis_price(row.get("dpr3"))
        dpr5 = parse_kamis_price(row.get("dpr5"))
        dpr7 = parse_kamis_price(row.get("dpr7"))

        dod_pct = _pct_change(dpr1, dpr2)
        wow_pct = _pct_change(dpr1, dpr3)
        mom_pct = _pct_change(dpr1, dpr5)
        vs_normal_pct = _pct_change(dpr1, dpr7)

        anomaly_flag, anomaly_reason = _check_anomaly(
            price_krw=dpr1,
            price_raw=chosen.price_raw,
            dod_pct=dod_pct,
            wow_pct=wow_pct,
        )

        if anomaly_flag:
            anomaly_count += 1
            caveats.append(
                f"식자재 '{spec.item_name}' 이상치 격리({anomaly_reason})로 종합 가격 점수 산출에서 제외했습니다."
            )
        elif dpr1 is not None:
            valid_count += 1
            if wow_pct is None and mom_pct is None and vs_normal_pct is None:
                valid_without_comparisons += 1

        items.append(
            IngredientPriceAlertItem(
                item_code=spec.item_code,
                item_name=str(_first_present(row, ITEM_NAME_KEYS) or spec.item_name).strip(),
                kind_name=chosen.kind_name,
                category_code=spec.category_code,
                rank=chosen.rank,
                raw_unit=chosen.raw_unit,
                unit_basis=chosen.unit_basis,
                basket_weight=spec.basket_weight,
                price_krw=dpr1,
                normalized_price_per_kg=chosen.price_per_kg,
                wow_pct=wow_pct,
                mom_pct=mom_pct,
                vs_normal_pct=vs_normal_pct,
                anomaly_flag=anomaly_flag,
                anomaly_reason=anomaly_reason,
            )
        )

    if raw_items and len(items) == 0:
        sample_keys = sorted(str(k) for k in raw_items[0].keys()) if isinstance(raw_items[0], dict) else []
        caveats.append(
            f"수신된 가격 행({len(raw_items)}건) 중 모니터링 바스켓 매칭 품목이 없습니다. "
            f"실제 응답 키 목록(값 제외): {sample_keys}"
        )
    elif raw_items and valid_count == 0 and anomaly_count == 0:
        sample_keys = sorted(str(k) for k in raw_items[0].keys()) if isinstance(raw_items[0], dict) else []
        caveats.append(
            f"모니터링 품목({len(items)}건)에서 유효한 가격 값을 파싱하지 못했습니다. "
            f"실제 응답 키 목록(값 제외): {sample_keys}"
        )
    elif valid_count > 0 and valid_without_comparisons == valid_count:
        caveats.append(
            "data.go.kr 일별 도매가격(15156057) 조회 구간에 1주/1개월 비교 기준일이 없어 등락률 산출이 생략되었습니다."
        )

    return NormalizedPriceBasket(
        items=items,
        monitored_count=len(items),
        valid_count=valid_count,
        anomaly_count=anomaly_count,
        caveats=caveats,
    )
