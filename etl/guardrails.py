"""Deterministic data-quality guardrails (G1-G6) for 전국 학교급식 SCM 컨트롤타워.

Rules implemented:
  G1: Flag unit errors where per-student annual meal cost falls outside 500,000 ~ 3,000,000 KRW.
  G2: Mark 학교급코드 == '25' (부설방송통신중) as is_meal_target = False (never silently delete).
  G3: Flag 급식비율 > 100% (preserve record, do not drop).
  G4: Flag staff == 0 & meal_mode == '직영'.
  G5: Preserve empty strings / excluded rows (제외여부=Y) as None/NULL (never fill with 0).
  G6: Enforce meal_code granularity ('1','2','3') + text/origin/potato cleaners.
"""
from __future__ import annotations

import re
from typing import Any

# G1 strict hard-error threshold (thousand KRW; > 10,000,000천원 = > 100억 원 unit error)
G1_ABS_MAX_THOUSAND_KRW = 10_000_000

# Soft review thresholds (KRW per student per year — review only, never wipe total_amt_clean)
MIN_PER_STUDENT_ANNUAL_KRW = 500_000
MAX_PER_STUDENT_ANNUAL_KRW = 3_000_000

# G2 non-meal-target school level codes
NON_MEAL_SCHOOL_LEVEL_CODES = frozenset({"25"})

# G6 valid NEIS meal codes (1: 조식, 2: 중식, 3: 석식)
VALID_MEAL_CODES = frozenset({"1", "2", "3"})

_EXPLICIT_POTATO_RE = re.compile(
    r"(감자|포테이토|웨지|해시브라운|매쉬드?포테이토|감자튀김|회오리감자|치즈감자|감자조림|감자국|감자전|알감자)",
    re.IGNORECASE,
)
_HIDDEN_POTATO_RE = re.compile(
    r"(크로켓|고로케|수제비|옹심이|스튜|카레|짜장|하이라이스|부대찌개|닭볶음탕|닭도리탕|떡볶이|사라다|샐러드)",
    re.IGNORECASE,
)
_AMBIGUOUS_POTATO_RE = re.compile(
    r"(전분|감자전분|모둠튀김|모듬튀김|야채튀김|구황작물|고구마감자|감자고구마)",
    re.IGNORECASE,
)

# Regexes for NEIS DDISH_NM cleanup
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_ALLERGEN_PAREN_RE = re.compile(r"\(\s*\d+(?:\.\d+)*\.?\s*\)")
_ALLERGEN_NUM_TAIL_RE = re.compile(r"(?:\s+\d+(?:\.\d+)+\.?)")
_MILK_CODE_RE = re.compile(r"우유\s*\(\s*2\s*\)")
_J_PREFIX_RE = re.compile(r"[jJ]\*+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_LEADING_BULLET_RE = re.compile(r"^[\s*•·\-]+")

# Regexes for ORPLC_INFO parsing
_DOMESTIC_TERMS = ("국산", "국내산", "한우", "국내")


def parse_nullable_int(value: Any, excluded_flag: Any = None) -> int | None:
    """G5: Parse integer preserving empty strings and 제외여부='Y' as None (never 0)."""
    if str(excluded_flag or "").strip().upper() == "Y":
        return None
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    text = str(value).strip().replace(",", "")
    if text == "" or text.lower() in {"nan", "none", "null", "-"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def parse_nullable_float(value: Any, excluded_flag: Any = None) -> float | None:
    """G5: Parse float preserving empty strings and 제외여부='Y' as None (never 0)."""
    if str(excluded_flag or "").strip().upper() == "Y":
        return None
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("%", "")
    if text == "" or text.lower() in {"nan", "none", "null", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def is_excluded_row(excluded_value: Any) -> bool:
    """G5 helper: Return True when 제외여부 indicates excluded ('Y')."""
    return str(excluded_value or "").strip().upper() == "Y"


def is_per_student_cost_outlier(
    per_student_krw: float | None,
    min_krw: float = MIN_PER_STUDENT_ANNUAL_KRW,
    max_krw: float = MAX_PER_STUDENT_ANNUAL_KRW,
) -> bool:
    """Soft review helper: True when per-student annual cost falls outside 500k~3M KRW.

    Does NOT mark unit_error_flag=1 or wipe total_amt_clean (protects rural, 3-meal, and partial-year schools).
    """
    if per_student_krw is None:
        return False
    return float(per_student_krw) < min_krw or float(per_student_krw) > max_krw


def check_unit_error(
    total_amt_thousand_krw: int | float | None,
    student_count: int | float | None,
    abs_max_thousand_krw: int = G1_ABS_MAX_THOUSAND_KRW,
) -> tuple[bool, float | None, str | None]:
    """G1: Flag genuine unit-error outliers strictly when total_amt > 10,000,000 천원 (> 100억 원).

    Args:
        total_amt_thousand_krw: Annual total meal expenditure in 천원 (thousand KRW).
        student_count: Total students for per-student metric calculation.

    Returns:
        (unit_error_flag, per_student_krw, reason)
    """
    if total_amt_thousand_krw is None:
        return (False, None, None)

    per_student_krw: float | None = None
    if student_count is not None and student_count > 0:
        per_student_krw = round((float(total_amt_thousand_krw) * 1000.0) / float(student_count), 1)

    if float(total_amt_thousand_krw) > abs_max_thousand_krw:
        return (
            True,
            per_student_krw,
            f"결산 총액 {float(total_amt_thousand_krw):,.0f}천원 (> {abs_max_thousand_krw:,.0f}천원 상한, 단위 오기재 의심)",
        )
    return (False, per_student_krw, None)


def is_meal_target_for_level(school_level_code: Any) -> bool:
    """G2: Return False for 학교급코드 == '25' (부설방송통신중), keeping row preserved."""
    code = str(school_level_code or "").strip()
    return code not in NON_MEAL_SCHOOL_LEVEL_CODES


def check_high_meal_ratio(meal_ratio_pct: float | None) -> bool:
    """G3: Flag 급식비율 > 100% while preserving the school record."""
    if meal_ratio_pct is None:
        return False
    return float(meal_ratio_pct) > 100.0


def check_zero_staff_direct(staff_count: int | None, meal_mode: str | None) -> bool:
    """G4: Flag staff == 0 & meal_mode == '직영'."""
    if staff_count is None or meal_mode is None:
        return False
    return int(staff_count) == 0 and str(meal_mode).strip() == "직영"


def enforce_meal_code(meal_code: Any) -> str:
    """G6: Enforce strict NEIS meal_code granularity ('1','2','3')."""
    code = str(meal_code or "").strip()
    if code not in VALID_MEAL_CODES:
        raise ValueError(f"Invalid meal_code '{meal_code}'. Expected one of {sorted(VALID_MEAL_CODES)}.")
    return code


def clean_postal_code(org_rdnzc: Any) -> str | None:
    """G6: Trim whitespace and trailing punctuation from NEIS ORG_RDNZC."""
    if org_rdnzc is None:
        return None
    cleaned = str(org_rdnzc).strip()
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned if cleaned else None


def clean_menu_text(menu_raw: str | None) -> str:
    """G6: Clean NEIS DDISH_NM text (<br/>, allergen numbers, j*, 우유 (2))."""
    if not menu_raw:
        return ""
    text = _BR_RE.sub(", ", str(menu_raw))
    text = _HTML_TAG_RE.sub(" ", text)
    text = _MILK_CODE_RE.sub("우유", text)
    text = _ALLERGEN_PAREN_RE.sub("", text)
    text = _J_PREFIX_RE.sub(" ", text)

    cleaned_items: list[str] = []
    for raw_item in text.split(","):
        item = _ALLERGEN_NUM_TAIL_RE.sub("", raw_item)
        item = _LEADING_BULLET_RE.sub("", item)
        item = item.replace("*", "")
        item = _MULTI_SPACE_RE.sub(" ", item).strip()
        if item:
            cleaned_items.append(item)
    return ", ".join(cleaned_items)


def normalize_origin_text(orplc_raw: str | None) -> str:
    """G6: Normalize origin labels ('국산' -> '국내산') and clean <br/> breaks."""
    if not orplc_raw:
        return ""
    text = _BR_RE.sub(" / ", str(orplc_raw))
    text = _HTML_TAG_RE.sub(" ", text)
    # Replace standalone '국산' with '국내산' without doubling '국내산'
    text = re.sub(r"(?<!내)국산", "국내산", text)
    text = _MULTI_SPACE_RE.sub(" ", text).strip(" /")
    return text


def classify_potato_signal(menu_text: str | None) -> str:
    """G6: Classify potato usage signal as 'explicit', 'hidden', 'ambiguous', or 'none'.

    Note: This is a menu/demand signal only — never a potato wholesale price KPI.
    """
    cleaned = clean_menu_text(menu_text)
    if not cleaned:
        return "none"
    if _EXPLICIT_POTATO_RE.search(cleaned):
        return "explicit"
    if _HIDDEN_POTATO_RE.search(cleaned):
        return "hidden"
    if _AMBIGUOUS_POTATO_RE.search(cleaned):
        return "ambiguous"
    return "none"


def detect_orplc_quality_flag(orplc_raw: str | None) -> str:
    """G6: Detect boilerplate all-domestic ORPLC_INFO templates vs detailed origins."""
    normalized = normalize_origin_text(orplc_raw)
    if not normalized:
        return "all_domestic_template"

    parts = [p.strip() for p in normalized.split("/") if p.strip()]
    if not parts:
        return "all_domestic_template"

    origins: list[str] = []
    for part in parts:
        if ":" in part:
            origins.append(part.split(":", 1)[1].strip())
        else:
            origins.append(part)

    # Check if every parsed origin entry contains only domestic boilerplate terms
    all_domestic = all(
        any(term in origin for term in _DOMESTIC_TERMS)
        and not any(
            imported in origin
            for imported in ("수입", "미국", "호주", "중국", "러시아", "캐나다", "브라질", "스페인", "독일", "베트남", "외국")
        )
        for origin in origins
    )
    return "all_domestic_template" if all_domestic else "detailed"


def normalize_vendor_name(raw_name: str | None) -> str:
    """Normalize corporate markers and whitespace for vendor deduplication."""
    if not raw_name:
        return ""
    name = str(raw_name).strip()
    name = re.sub(r"(\(주\)|㈜|주식회사|\(유\)|유한회사)", "", name)
    name = re.sub(r"\s+", "", name)
    return name.upper()
