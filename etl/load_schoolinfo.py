"""학교알리미 2026 원천 CSV 자동 탐색 로더 (v1.0.7) — LEFT JOIN & G1-G6 가드레일.

Usage:
    python3 etl/load_schoolinfo.py --raw-dir data/raw --db data/scm_mvp.db

Supports direct ingestion of the 12 raw 2026 학교알리미 CSVs in data/raw/
(no pre-merged schools_master.csv required):
  - *학생수*.csv            (초·중·고 3종 — LEFT JOIN 기준 마스터)
  - *급식비 집행 실적*.csv  (초·중·고 3종 — 2025 결산 현황, 단위: 천원)
  - *직원 현황*.csv         (초·중·고 3종 — 조리사·조리원 등 인력)
  - *급식 실시 현황*.csv    (초·중·고 3종 — 급식방식·급식인원·배식방법·위탁업체)

Fallback:
  - If none of the 4 raw Korean CSV groups exist, falls back to legacy
    schools_master.csv / meal_status.csv / meal_settlement.csv.

Note: Existing GPT / Apps Script pipelines remain completely untouched.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import DEFAULT_DB_PATH, get_connection, init_schema
from etl.guardrails import (
    check_high_meal_ratio,
    check_unit_error,
    check_zero_staff_direct,
    is_excluded_row,
    is_meal_target_for_level,
    is_per_student_cost_outlier,
    normalize_vendor_name,
    parse_nullable_float,
    parse_nullable_int,
)

DISCLOSURE_YEAR = 2026
METRIC_BASIS_YEAR = 2025
G1_ABS_MAX_THOUSAND_KRW = 10_000_000

GROUP_PATTERNS: dict[str, tuple[str, ...]] = {
    "students": ("학생수",),
    "settlement": ("급식비 집행 실적", "급식비집행실적"),
    "staff": ("직원 현황", "직원현황"),
    "meal_status": ("급식 실시 현황", "급식실시현황"),
}

SCHOOL_LEVEL_FALLBACK_FROM_NAME = (
    ("(초)", "02"),
    ("(중)", "03"),
    ("(고)", "04"),
)

# Canonical vendor aliases for known national/regional contractors
VENDOR_ALIAS_MAP = {
    "LSC푸드": "엘에스씨푸드",
    "LSCFOOD": "엘에스씨푸드",
    "엘에스씨푸드": "엘에스씨푸드",
}


def _read_csv_robust(path: Path) -> pd.DataFrame:
    """Read Korean 학교알리미 CSV with utf-8-sig first, falling back to cp949 / euc-kr."""
    last_err: Exception | None = None
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            df = pd.read_csv(path, encoding=enc, dtype=str, keep_default_na=False)
            df.columns = [re.sub(r"\s+", " ", str(c).replace("\ufeff", "")).strip() for c in df.columns]
            for col in df.columns:
                df[col] = df[col].astype(str).str.strip()
            df["__source_file__"] = path.name
            return df
        except UnicodeDecodeError as exc:
            last_err = exc
    raise UnicodeDecodeError("csv", b"", 0, 1, f"Failed to decode {path.name}: {last_err}")


def _discover_raw_groups(raw_path: Path) -> dict[str, list[Path]]:
    """Auto-discover raw 2026 학교알리미 CSVs in data/raw/."""
    groups: dict[str, list[Path]] = {k: [] for k in GROUP_PATTERNS}
    if not raw_path.exists():
        return groups
    for csv_file in sorted(raw_path.glob("*.csv")):
        name = csv_file.name
        for group_name, keywords in GROUP_PATTERNS.items():
            if any(kw in name for kw in keywords):
                groups[group_name].append(csv_file)
                break
    return groups


def _concat_group(files: list[Path]) -> tuple[pd.DataFrame | None, list[dict[str, Any]]]:
    if not files:
        return None, []
    frames: list[pd.DataFrame] = []
    meta: list[dict[str, Any]] = []
    for f in files:
        df = _read_csv_robust(f)
        frames.append(df)
        meta.append({"file": f.name, "rows": int(len(df)), "columns": list(df.columns[:25])})
    return pd.concat(frames, ignore_index=True, sort=False), meta


def _find_col(
    columns: list[str],
    exact_candidates: tuple[str, ...],
    contains_keywords: tuple[str, ...] = (),
) -> str | None:
    """Find best matching column name using exact normalized match first, then substring match."""
    norm_map = {re.sub(r"\s+", "", c): c for c in columns if c != "__source_file__"}
    for cand in exact_candidates:
        key = re.sub(r"\s+", "", cand)
        if key in norm_map:
            return norm_map[key]
    for kw in contains_keywords:
        kw_norm = re.sub(r"\s+", "", kw)
        for col_norm, orig in norm_map.items():
            if kw_norm in col_norm:
                return orig
    return None


def _log_audit(
    conn: sqlite3.Connection,
    pipeline_name: str,
    status: str,
    records_read: int,
    records_written: int,
    warnings_count: int,
    details: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO etl_audit_log
            (pipeline_name, status, records_read, records_written, warnings_count, details_json)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            pipeline_name,
            status,
            records_read,
            records_written,
            warnings_count,
            json.dumps(details, ensure_ascii=False),
        ),
    )


def _canonicalize_vendor(raw_vendor: str | None) -> tuple[str | None, str | None]:
    """Return (vendor_norm_id, canonical_name) for a non-empty raw vendor name."""
    if not raw_vendor:
        return None, None
    cleaned_raw = str(raw_vendor).strip()
    if not cleaned_raw or cleaned_raw in {"-", "없음", "해당없음"}:
        return None, None
    norm = normalize_vendor_name(cleaned_raw)
    canonical = VENDOR_ALIAS_MAP.get(norm, VENDOR_ALIAS_MAP.get(cleaned_raw, norm))
    vendor_id = f"VND_{re.sub(r'[^0-9A-Za-z가-힣]', '', canonical)[:18]}"
    return vendor_id, canonical


def _infer_level_from_filename(filename: str) -> str | None:
    for token, code in SCHOOL_LEVEL_FALLBACK_FROM_NAME:
        if token in filename:
            return code
    return None


def ensure_region_patch_columns(conn: sqlite3.Connection) -> None:
    """Idempotently add region_patched_flag and region_patched_reason columns if missing."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(dim_school_bridge)").fetchall()}
    if "region_patched_flag" not in cols:
        conn.execute("ALTER TABLE dim_school_bridge ADD COLUMN region_patched_flag INTEGER DEFAULT 0")
    if "region_patched_reason" not in cols:
        conn.execute("ALTER TABLE dim_school_bridge ADD COLUMN region_patched_reason TEXT")


def _patch_region_with_reason(
    raw_region: str | None,
    fallback_regions: list[str | None],
    ju_org_nm: str | None,
) -> tuple[str | None, bool, str | None]:
    if raw_region and str(raw_region).strip() not in {"", "-", "None"}:
        return str(raw_region).strip(), False, None
    for fb in fallback_regions:
        if fb and str(fb).strip() not in {"", "-", "None"}:
            return str(fb).strip(), True, "타 공시 CSV 지역 교차 보정"
    if ju_org_nm and str(ju_org_nm).strip() not in {"", "-", "None"}:
        short = (
            str(ju_org_nm)
            .replace("특별시교육청", "")
            .replace("광역시교육청", "")
            .replace("특별자치시교육청", "")
            .replace("특별자치도교육청", "")
            .replace("도교육청", "")
            .strip()
        )
        if short:
            return short, True, "시도교육청 명칭 기반 보정"
    return None, False, None


def _patch_region(raw_region: str | None, fallback_regions: list[str | None], ju_org_nm: str | None) -> tuple[str | None, bool]:
    if raw_region and str(raw_region).strip() not in {"", "-", "None"}:
        return str(raw_region).strip(), False
    for fb in fallback_regions:
        if fb and str(fb).strip() not in {"", "-", "None"}:
            return str(fb).strip(), True
    if ju_org_nm and str(ju_org_nm).strip() not in {"", "-", "None"}:
        short = (
            str(ju_org_nm)
            .replace("특별시교육청", "")
            .replace("광역시교육청", "")
            .replace("특별자치시교육청", "")
            .replace("특별자치도교육청", "")
            .replace("도교육청", "")
            .strip()
        )
        if short:
            return short, True
    return None, False


def _ensure_edu_office_map(conn: sqlite3.Connection, atpt_code: str | None, ju_org_nm: str | None) -> None:
    if not atpt_code:
        return
    existing = conn.execute("SELECT 1 FROM ref_edu_office_map WHERE atpt_code = ?", (atpt_code,)).fetchone()
    if existing:
        return
    nm = ju_org_nm or atpt_code
    short = nm[:2]
    conn.execute(
        "INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name) VALUES (?, ?, ?, ?)",
        (atpt_code, nm, nm, short),
    )


def _upsert_vendor(conn: sqlite3.Connection, raw_vendor: str | None) -> str | None:
    vendor_id, canonical = _canonicalize_vendor(raw_vendor)
    if not vendor_id or not canonical:
        return None
    raw_clean = str(raw_vendor).strip()
    existing = conn.execute("SELECT vendor_norm_id FROM ref_vendor_norm WHERE raw_name = ?", (raw_clean,)).fetchone()
    if existing:
        return str(existing[0])
    # Ensure unique PK if same canonical name arrives with different raw_name
    pk_candidate = vendor_id
    suffix = 1
    while conn.execute("SELECT 1 FROM ref_vendor_norm WHERE vendor_norm_id = ?", (pk_candidate,)).fetchone():
        suffix += 1
        pk_candidate = f"{vendor_id}_{suffix:02d}"
    conn.execute(
        """
        INSERT INTO ref_vendor_norm (vendor_norm_id, raw_name, canonical_name, business_group, notes)
        VALUES (?, ?, ?, ?, 'load_schoolinfo 자동 정규화')
        """,
        (pk_candidate, raw_clean, canonical, canonical[:6]),
    )
    return pk_candidate


def _extract_group_dict(
    df: pd.DataFrame | None,
    key_col_name: str | None,
) -> dict[str, dict[str, Any]]:
    """Index dataframe rows by trimmed schoolinfo_code (keeping first non-empty record)."""
    if df is None or not key_col_name or key_col_name not in df.columns:
        return {}
    indexed: dict[str, dict[str, Any]] = {}
    for rec in df.to_dict(orient="records"):
        code = str(rec.get(key_col_name, "")).strip()
        if not code:
            continue
        if code not in indexed:
            indexed[code] = rec
    return indexed


def _sum_nullable(values: list[int | None]) -> int | None:
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _ingest_raw_groups(
    raw_path: Path,
    db_path: Path | str,
    groups: dict[str, list[Path]],
) -> dict[str, Any]:
    conn = get_connection(db_path)
    init_schema(conn)

    column_warnings: list[str] = []
    file_summary: dict[str, list[dict[str, Any]]] = {}

    stu_df, file_summary["students"] = _concat_group(groups["students"])
    set_df, file_summary["settlement"] = _concat_group(groups["settlement"])
    stf_df, file_summary["staff"] = _concat_group(groups["staff"])
    ms_df, file_summary["meal_status"] = _concat_group(groups["meal_status"])

    total_rows_read = sum(
        sum(item["rows"] for item in items) for items in file_summary.values()
    )

    if stu_df is None or stu_df.empty:
        msg = "학생수(*학생수*.csv) 파일을 찾을 수 없거나 비어 있어 LEFT JOIN 기준 마스터를 생성할 수 없습니다."
        details = {"message": msg, "matched_files": file_summary}
        _log_audit(conn, "load_schoolinfo", "WARNING", total_rows_read, 0, 1, details)
        conn.commit()
        conn.close()
        return {"status": "WARNING", **details}

    stu_cols = list(stu_df.columns)
    stu_key = _find_col(stu_cols, ("정보공시 학교코드", "학교코드"), ("정보공시학교코드", "학교코드"))
    if not stu_key:
        msg = f"학생수 CSV에서 필수 키 컬럼('정보공시 학교코드')을 찾지 못했습니다. 실제 컬럼: {stu_cols[:20]}"
        details = {"message": msg, "matched_files": file_summary}
        _log_audit(conn, "load_schoolinfo", "FAILED", total_rows_read, 0, 1, details)
        conn.commit()
        conn.close()
        return {"status": "FAILED", **details}

    # Resolve column mappings per group with clear warnings when unmatched
    stu_name_col = _find_col(stu_cols, ("학교명",), ("학교명",))
    stu_level_col = _find_col(stu_cols, ("학교급코드",), ("학교급코드",))
    stu_org_col = _find_col(stu_cols, ("시도교육청명", "시도교육청", "교육청명"), ("시도교육청", "교육청"))
    stu_atpt_col = _find_col(stu_cols, ("시도교육청코드",), ("교육청코드",))
    stu_neis_col = _find_col(stu_cols, ("행정표준코드", "표준학교코드"), ("행정표준코드",))
    stu_region_col = _find_col(stu_cols, ("지역", "시군구"), ("지역", "시군구"))
    stu_estab_col = _find_col(stu_cols, ("설립구분",), ("설립구분",))
    stu_excl_col = _find_col(stu_cols, ("제외여부",), ("제외여부",))
    stu_cnt_col = _find_col(
        stu_cols,
        ("학생수(계)", "전체학생수", "총학생수", "학생수", "합계", "총계"),
        ("학생수(계)", "전체학생수", "총학생수", "학생수"),
    )
    if not stu_cnt_col:
        column_warnings.append(f"[students] 학생수 컬럼 미매칭. 실제 컬럼: {stu_cols[:20]}")

    # Settlement columns
    set_key = _find_col(list(set_df.columns), ("정보공시 학교코드", "학교코드"), ("학교코드",)) if set_df is not None else None
    set_cols = list(set_df.columns) if set_df is not None else []
    set_region_col = _find_col(set_cols, ("지역", "시군구"), ("지역",)) if set_cols else None
    set_excl_col = _find_col(set_cols, ("제외여부",), ("제외여부",)) if set_cols else None
    set_edu_col = _find_col(set_cols, ("교육청금액", "교육청지원금", "교육청"), ("교육청금액", "교육청지원", "교육청")) if set_cols else None
    set_local_col = _find_col(set_cols, ("자치단체금액", "지자체지원금", "자치단체", "지자체"), ("자치단체금액", "지자체금액", "자치단체", "지자체")) if set_cols else None
    set_parent_col = _find_col(set_cols, ("보호자금액", "학부모부담금", "보호자부담금", "보호자", "학부모"), ("보호자금액", "학부모부담", "보호자", "학부모")) if set_cols else None
    set_other_col = _find_col(set_cols, ("기타금액", "기타지원금", "기타"), ("기타금액", "기타지원", "기타")) if set_cols else None
    set_total_col = _find_col(set_cols, ("금액계", "합계", "총계", "총액", "집행액합계"), ("금액계", "합계", "총계", "총액")) if set_cols else None
    if set_df is not None and not set_total_col:
        column_warnings.append(f"[settlement] 합계/총액 컬럼 미매칭. 실제 컬럼: {set_cols[:20]}")

    # Staff columns
    stf_key = _find_col(list(stf_df.columns), ("정보공시 학교코드", "학교코드"), ("학교코드",)) if stf_df is not None else None
    stf_cols = list(stf_df.columns) if stf_df is not None else []
    stf_region_col = _find_col(stf_cols, ("지역", "시군구"), ("지역",)) if stf_cols else None
    stf_excl_col = _find_col(stf_cols, ("제외여부",), ("제외여부",)) if stf_cols else None
    # General/admin staff columns (never confused with cooking staff)
    stf_admin_col = _find_col(stf_cols, ("일반직(계)", "일반직계"), ("일반직(계)",)) if stf_cols else None
    stf_edu_pub_col = _find_col(stf_cols, ("교육공무직(계)", "교육공무직계"), ("교육공무직(계)",)) if stf_cols else None
    # Optional fallback only if a custom [staff] CSV includes cooking staff columns
    stf_cook_chef_col = _find_col(stf_cols, ("조리사", "조리사(계)"), ("조리사",)) if stf_cols else None
    stf_cook_worker_col = _find_col(stf_cols, ("조리원", "조리원(계)", "조리종사원"), ("조리원", "조리종사원")) if stf_cols else None
    stf_cook_total_col = _find_col(stf_cols, ("조리인력수", "급식종사자"), ("조리인력", "급식종사자")) if stf_cols else None

    # Meal status columns (real 2026 학교알리미: 조리사/조리원 live here!)
    ms_key = _find_col(list(ms_df.columns), ("정보공시 학교코드", "학교코드"), ("학교코드",)) if ms_df is not None else None
    ms_cols = list(ms_df.columns) if ms_df is not None else []
    ms_region_col = _find_col(ms_cols, ("지역", "시군구"), ("지역",)) if ms_cols else None
    ms_excl_col = _find_col(ms_cols, ("제외여부",), ("제외여부",)) if ms_cols else None
    ms_mode_col = _find_col(ms_cols, ("급식방식", "운영방식", "급식형태"), ("급식방식", "운영방식", "급식형태")) if ms_cols else None
    ms_fgr_col = _find_col(ms_cols, ("급식학생수", "급식인원", "급식인원수"), ("급식학생", "급식인원")) if ms_cols else None
    ms_ratio_col = _find_col(ms_cols, ("급식비율", "급식실시율"), ("급식비율", "실시율")) if ms_cols else None
    ms_place_col = _find_col(ms_cols, ("배식방법", "배식장소"), ("배식",)) if ms_cols else None
    ms_vendor_col = _find_col(ms_cols, ("위탁업체명", "위탁업체", "업체명"), ("위탁업체", "업체")) if ms_cols else None
    ms_cook_chef_col = _find_col(ms_cols, ("조리사", "조리사(계)", "조리사수"), ("조리사",)) if ms_cols else None
    ms_cook_worker_col = _find_col(ms_cols, ("조리원", "조리원(계)", "조리원수", "조리종사원"), ("조리원", "조리종사원")) if ms_cols else None
    ms_cook_total_col = _find_col(ms_cols, ("조리인력수", "급식종사자", "조리종사자"), ("조리인력", "급식종사자", "조리종사자")) if ms_cols else None
    if ms_df is not None and not ms_mode_col:
        column_warnings.append(f"[meal_status] 급식방식/운영방식 컬럼 미매칭. 실제 컬럼: {ms_cols[:25]}")
    if ms_df is not None and not any((ms_cook_chef_col, ms_cook_worker_col, ms_cook_total_col, stf_cook_chef_col, stf_cook_worker_col, stf_cook_total_col)):
        column_warnings.append(f"[meal_status] 조리사/조리원 컬럼 미매칭. 실제 컬럼: {ms_cols[:30]}")

    set_map = _extract_group_dict(set_df, set_key)
    stf_map = _extract_group_dict(stf_df, stf_key)
    ms_map = _extract_group_dict(ms_df, ms_key)

    ensure_region_patch_columns(conn)

    # Track counts
    written_bridge = 0
    written_annual = 0
    non_meal_count = 0
    region_patched_count = 0
    g1_unit_error_count = 0
    cost_outlier_review_count = 0
    g3_high_ratio_count = 0
    g4_zero_staff_direct_count = 0
    excluded_count = 0
    vendors_normalized = 0
    seen_codes: set[str] = set()

    # Purge synthetic baseline placeholder rows (GR_*, NEIS_*) safely before loading real CSVs
    conn.execute(
        "UPDATE fact_unit_price_sample SET schoolinfo_code = NULL "
        "WHERE schoolinfo_code LIKE 'GR_%' OR schoolinfo_code LIKE 'NEIS_%'"
    )
    conn.execute(
        "DELETE FROM fact_school_annual "
        "WHERE schoolinfo_code LIKE 'GR_%' OR schoolinfo_code LIKE 'NEIS_%'"
    )
    cur_purge = conn.execute(
        "DELETE FROM dim_school_bridge "
        "WHERE schoolinfo_code LIKE 'GR_%' OR schoolinfo_code LIKE 'NEIS_%'"
    )
    purged_seed_rows = cur_purge.rowcount if cur_purge.rowcount is not None and cur_purge.rowcount >= 0 else 0

    # LEFT JOIN starting from 학생수 master
    for stu_row in stu_df.to_dict(orient="records"):
        schoolinfo_code = str(stu_row.get(stu_key, "")).strip()
        if not schoolinfo_code or schoolinfo_code in seen_codes:
            continue
        seen_codes.add(schoolinfo_code)

        ms_row = ms_map.get(schoolinfo_code, {})
        stf_row = stf_map.get(schoolinfo_code, {})
        set_row = set_map.get(schoolinfo_code, {})

        school_name = str(stu_row.get(stu_name_col, "")).strip() if stu_name_col else schoolinfo_code
        if not school_name:
            school_name = schoolinfo_code

        level_code = str(stu_row.get(stu_level_col, "")).strip() if stu_level_col else ""
        if not level_code:
            level_code = _infer_level_from_filename(str(stu_row.get("__source_file__", ""))) or ""

        # G2: Preserve 학교급코드 == '25' (부설방송통신중) with is_meal_target = 0
        is_target = is_meal_target_for_level(level_code)
        if not is_target:
            non_meal_count += 1

        ju_org_nm = str(stu_row.get(stu_org_col, "")).strip() if stu_org_col else None
        atpt_code = str(stu_row.get(stu_atpt_col, "")).strip() if stu_atpt_col else None
        if atpt_code:
            _ensure_edu_office_map(conn, atpt_code, ju_org_nm)
        else:
            atpt_code = None

        sd_schul_code = str(stu_row.get(stu_neis_col, "")).strip() if stu_neis_col else None
        if sd_schul_code == "":
            sd_schul_code = None

        raw_region = str(stu_row.get(stu_region_col, "")).strip() if stu_region_col else None
        fb_regions = [
            str(ms_row.get(ms_region_col, "")).strip() if ms_region_col and ms_row else None,
            str(stf_row.get(stf_region_col, "")).strip() if stf_region_col and stf_row else None,
            str(set_row.get(set_region_col, "")).strip() if set_region_col and set_row else None,
        ]
        region_patched, was_patched, region_patch_reason = _patch_region_with_reason(raw_region, fb_regions, ju_org_nm)
        if was_patched:
            region_patched_count += 1

        excl_raw = (
            (set_row.get(set_excl_col, "") if set_excl_col and set_row else "")
            or (ms_row.get(ms_excl_col, "") if ms_excl_col and ms_row else "")
            or (stf_row.get(stf_excl_col, "") if stf_excl_col and stf_row else "")
            or (stu_row.get(stu_excl_col, "") if stu_excl_col else "")
        )
        excluded = is_excluded_row(excl_raw)  # G5
        if excluded:
            excluded_count += 1

        student_count = parse_nullable_int(stu_row.get(stu_cnt_col)) if stu_cnt_col else None

        meal_mode = str(ms_row.get(ms_mode_col, "")).strip() if ms_mode_col and ms_row else None
        if meal_mode == "":
            meal_mode = None
        serving_place = str(ms_row.get(ms_place_col, "")).strip() if ms_place_col and ms_row else None
        if serving_place == "":
            serving_place = None

        meal_students = parse_nullable_int(ms_row.get(ms_fgr_col), excl_raw) if ms_fgr_col and ms_row else None
        meal_ratio_pct = parse_nullable_float(ms_row.get(ms_ratio_col), excl_raw) if ms_ratio_col and ms_row else None
        if meal_ratio_pct is None and meal_students is not None and student_count and student_count > 0:
            meal_ratio_pct = round((meal_students / student_count) * 100.0, 1)

        high_ratio_flag = check_high_meal_ratio(meal_ratio_pct)  # G3 (preserve, never cap!)
        if high_ratio_flag:
            g3_high_ratio_count += 1

        # Cooking staff calculation: [meal_status] FIRST (real 2026 학교알리미 layout), [staff] fallback only
        if excluded:
            staff_count = None
        elif ms_cook_total_col and ms_row:
            staff_count = parse_nullable_int(ms_row.get(ms_cook_total_col))
        elif ms_row and (ms_cook_chef_col or ms_cook_worker_col):
            chef = parse_nullable_int(ms_row.get(ms_cook_chef_col)) if ms_cook_chef_col else None
            worker = parse_nullable_int(ms_row.get(ms_cook_worker_col)) if ms_cook_worker_col else None
            staff_count = _sum_nullable([chef, worker])
        elif stf_cook_total_col and stf_row:
            staff_count = parse_nullable_int(stf_row.get(stf_cook_total_col))
        elif stf_row and (stf_cook_chef_col or stf_cook_worker_col):
            chef = parse_nullable_int(stf_row.get(stf_cook_chef_col)) if stf_cook_chef_col else None
            worker = parse_nullable_int(stf_row.get(stf_cook_worker_col)) if stf_cook_worker_col else None
            staff_count = _sum_nullable([chef, worker])
        else:
            staff_count = None

        # Strict G4: is_meal_target==1 AND not excluded AND '직영' in meal_mode AND staff_count == 0
        is_direct_mode = bool(meal_mode and "직영" in meal_mode)
        zero_staff_direct_flag = bool(
            is_target and not excluded and is_direct_mode and staff_count is not None and int(staff_count) == 0
        )
        if zero_staff_direct_flag:
            g4_zero_staff_direct_count += 1

        raw_vendor = str(ms_row.get(ms_vendor_col, "")).strip() if ms_vendor_col and ms_row else None
        vendor_norm_id = _upsert_vendor(conn, raw_vendor) if raw_vendor else None
        if vendor_norm_id:
            vendors_normalized += 1

        # Settlement amounts (thousand KRW, G5 NULL preservation)
        edu_amt = parse_nullable_int(set_row.get(set_edu_col), excl_raw) if set_edu_col and set_row else None
        local_amt = parse_nullable_int(set_row.get(set_local_col), excl_raw) if set_local_col and set_row else None
        parent_amt = parse_nullable_int(set_row.get(set_parent_col), excl_raw) if set_parent_col and set_row else None
        other_amt = parse_nullable_int(set_row.get(set_other_col), excl_raw) if set_other_col and set_row else None
        total_amt = parse_nullable_int(set_row.get(set_total_col), excl_raw) if set_total_col and set_row else None

        # G1 (strict): total_amt > 10,000,000 천원 (>100억 원) -> unit_error_flag=1, total_amt_clean=NULL
        # Per-student outside 500k~3M KRW is tracked strictly as a soft review count (never wiped).
        unit_err_flag, per_student_krw, unit_reason = check_unit_error(total_amt, student_count)
        if unit_err_flag:
            g1_unit_error_count += 1
        elif not excluded and is_per_student_cost_outlier(per_student_krw):
            cost_outlier_review_count += 1
        total_amt_clean = None if (excluded or unit_err_flag) else total_amt

        conn.execute(
            """
            INSERT INTO dim_school_bridge (
                schoolinfo_code, atpt_code, sd_schul_code, school_name,
                school_level_code, is_meal_target, ju_org_nm, region_patched,
                meal_mode, vendor_norm_id, serving_place,
                student_count, staff_count, meal_ratio_pct,
                has_zero_staff_direct_flag, high_meal_ratio_flag, unit_error_flag,
                region_patched_flag, region_patched_reason,
                data_source, source_note, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'schoolinfo_csv_2026', ?, datetime('now'))
            ON CONFLICT(schoolinfo_code) DO UPDATE SET
                school_name = excluded.school_name,
                school_level_code = excluded.school_level_code,
                is_meal_target = excluded.is_meal_target,
                ju_org_nm = excluded.ju_org_nm,
                region_patched = excluded.region_patched,
                meal_mode = excluded.meal_mode,
                vendor_norm_id = COALESCE(excluded.vendor_norm_id, dim_school_bridge.vendor_norm_id),
                serving_place = excluded.serving_place,
                student_count = excluded.student_count,
                staff_count = excluded.staff_count,
                meal_ratio_pct = excluded.meal_ratio_pct,
                has_zero_staff_direct_flag = excluded.has_zero_staff_direct_flag,
                high_meal_ratio_flag = excluded.high_meal_ratio_flag,
                unit_error_flag = excluded.unit_error_flag,
                region_patched_flag = excluded.region_patched_flag,
                region_patched_reason = excluded.region_patched_reason,
                data_source = 'schoolinfo_csv_2026',
                source_note = excluded.source_note,
                updated_at = datetime('now')
            """,
            (
                schoolinfo_code,
                atpt_code,
                sd_schul_code,
                school_name,
                level_code or None,
                int(is_target),
                ju_org_nm,
                region_patched,
                meal_mode,
                vendor_norm_id,
                serving_place,
                student_count,
                staff_count,
                meal_ratio_pct,
                int(zero_staff_direct_flag),
                int(high_ratio_flag),
                int(unit_err_flag),
                int(1 if was_patched else 0),
                region_patch_reason,
                unit_reason or ("제외여부=Y" if excluded else "2026 원천 CSV 적재"),
            ),
        )
        written_bridge += 1

        if set_row:
            conn.execute(
                """
                INSERT INTO fact_school_annual (
                    schoolinfo_code, disclosure_year, metric_basis_year,
                    edu_office_amt, local_gov_amt, parent_amt, other_amt,
                    total_amt, total_amt_clean, excluded_flag,
                    per_student_krw, unit_error_reason, source_file, load_dtm
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(schoolinfo_code, disclosure_year) DO UPDATE SET
                    edu_office_amt = excluded.edu_office_amt,
                    local_gov_amt = excluded.local_gov_amt,
                    parent_amt = excluded.parent_amt,
                    other_amt = excluded.other_amt,
                    total_amt = excluded.total_amt,
                    total_amt_clean = excluded.total_amt_clean,
                    excluded_flag = excluded.excluded_flag,
                    per_student_krw = excluded.per_student_krw,
                    unit_error_reason = excluded.unit_error_reason,
                    source_file = excluded.source_file,
                    load_dtm = datetime('now')
                """,
                (
                    schoolinfo_code,
                    DISCLOSURE_YEAR,
                    METRIC_BASIS_YEAR,
                    edu_amt,
                    local_amt,
                    parent_amt,
                    other_amt,
                    total_amt,
                    total_amt_clean,
                    int(excluded),
                    per_student_krw,
                    unit_reason,
                    str(set_row.get("__source_file__", "settlement_csv")),
                ),
            )
            written_annual += 1

    guardrails = {
        "g1_unit_error_count": g1_unit_error_count,
        "cost_outlier_review_count": cost_outlier_review_count,
        "g2_non_meal_code25_count": non_meal_count,
        "g3_high_meal_ratio_count": g3_high_ratio_count,
        "g4_zero_staff_direct_count": g4_zero_staff_direct_count,
        "g5_excluded_null_count": excluded_count,
        "region_patched_count": region_patched_count,
        "vendors_normalized_links": vendors_normalized,
    }
    warnings_count = (
        len(column_warnings)
        + g1_unit_error_count
        + non_meal_count
        + g3_high_ratio_count
        + g4_zero_staff_direct_count
    )
    details = {
        "mode": "raw_korean_csvs_2026",
        "disclosure_year": DISCLOSURE_YEAR,
        "metric_basis_year": METRIC_BASIS_YEAR,
        "matched_files": {
            grp: [{"file": x["file"], "rows": x["rows"]} for x in items]
            for grp, items in file_summary.items()
        },
        "purged_seed_rows": purged_seed_rows,
        "bridge_rows": written_bridge,
        "annual_rows": written_annual,
        "guardrails": guardrails,
        "column_warnings": column_warnings,
    }
    status = "WARNING" if column_warnings else "SUCCESS"
    _log_audit(conn, "load_schoolinfo", status, total_rows_read, written_bridge, warnings_count, details)
    conn.commit()
    conn.close()
    return {"status": status, **details}


def _ingest_legacy_master(raw_path: Path, db_path: Path | str) -> dict[str, Any]:
    """Fallback loader for pre-merged schools_master.csv if no raw Korean CSVs exist."""
    master_path = raw_path / "schools_master.csv"
    conn = get_connection(db_path)
    init_schema(conn)

    if not master_path.exists():
        details = {
            "message": (
                "data/raw/에 2026 학교알리미 원천 CSV(*학생수*.csv 등) 또는 schools_master.csv 파일이 없어 "
                "기준선(baseline snapshot)을 유지합니다."
            ),
            "raw_dir": str(raw_path),
        }
        _log_audit(conn, "load_schoolinfo", "WARNING", 0, 0, 1, details)
        conn.commit()
        conn.close()
        return {"status": "WARNING", **details}

    master_df = _read_csv_robust(master_path)
    status_df = _read_csv_robust(raw_path / "meal_status.csv") if (raw_path / "meal_status.csv").exists() else None
    settle_df = _read_csv_robust(raw_path / "meal_settlement.csv") if (raw_path / "meal_settlement.csv").exists() else None

    join_key = "정보공시 학교코드"
    if join_key not in master_df.columns:
        raise ValueError(f"schools_master.csv에 필수 컬럼 '{join_key}'가 없습니다.")

    merged = master_df.copy()
    if status_df is not None and join_key in status_df.columns:
        merged = merged.merge(status_df, on=join_key, how="left", suffixes=("", "_status"))
    if settle_df is not None and join_key in settle_df.columns:
        merged = merged.merge(settle_df, on=join_key, how="left", suffixes=("", "_settle"))

    written_bridge = 0
    written_annual = 0
    warnings_count = 0

    for _, row in merged.iterrows():
        code = str(row.get(join_key, "")).strip()
        if not code:
            continue
        level_code = str(row.get("학교급코드", "")).strip()
        is_target = is_meal_target_for_level(level_code)
        meal_mode = str(row.get("운영방식", "")).strip() or None
        staff_count = parse_nullable_int(row.get("조리인력수"))
        student_count = parse_nullable_int(row.get("학생수"))
        meal_ratio_pct = parse_nullable_float(row.get("급식비율"))
        high_ratio_flag = check_high_meal_ratio(meal_ratio_pct)
        zero_staff_flag = check_zero_staff_direct(staff_count, meal_mode)
        excl_raw = row.get("제외여부", "")
        excluded = is_excluded_row(excl_raw)
        total_amt = parse_nullable_int(row.get("총액"), excl_raw)
        unit_err_flag, per_student_krw, unit_reason = check_unit_error(total_amt, student_count)
        if total_amt is not None and total_amt > G1_ABS_MAX_THOUSAND_KRW:
            unit_err_flag = True
        total_amt_clean = None if (excluded or unit_err_flag) else total_amt
        if not is_target or high_ratio_flag or zero_staff_flag or unit_err_flag:
            warnings_count += 1

        conn.execute(
            """
            INSERT INTO dim_school_bridge (
                schoolinfo_code, school_name, school_level_code, is_meal_target,
                ju_org_nm, region_patched, meal_mode, student_count, staff_count,
                meal_ratio_pct, has_zero_staff_direct_flag, high_meal_ratio_flag,
                unit_error_flag, data_source, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'schoolinfo_csv_2026', datetime('now'))
            ON CONFLICT(schoolinfo_code) DO UPDATE SET
                school_name = excluded.school_name,
                is_meal_target = excluded.is_meal_target,
                data_source = 'schoolinfo_csv_2026',
                updated_at = datetime('now')
            """,
            (
                code,
                str(row.get("학교명", "")).strip() or code,
                level_code or None,
                int(is_target),
                str(row.get("시도교육청명", "")).strip() or None,
                str(row.get("지역", "")).strip() or None,
                meal_mode,
                student_count,
                staff_count,
                meal_ratio_pct,
                int(zero_staff_flag),
                int(high_ratio_flag),
                int(unit_err_flag),
            ),
        )
        written_bridge += 1
        if settle_df is not None:
            conn.execute(
                """
                INSERT INTO fact_school_annual (
                    schoolinfo_code, disclosure_year, metric_basis_year,
                    total_amt, total_amt_clean, excluded_flag,
                    per_student_krw, unit_error_reason, source_file, load_dtm
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'meal_settlement.csv', datetime('now'))
                ON CONFLICT(schoolinfo_code, disclosure_year) DO UPDATE SET
                    total_amt = excluded.total_amt,
                    total_amt_clean = excluded.total_amt_clean,
                    load_dtm = datetime('now')
                """,
                (code, DISCLOSURE_YEAR, METRIC_BASIS_YEAR, total_amt, total_amt_clean, int(excluded), per_student_krw, unit_reason),
            )
            written_annual += 1

    details = {"mode": "legacy_schools_master", "bridge_rows": written_bridge, "annual_rows": written_annual}
    _log_audit(conn, "load_schoolinfo", "SUCCESS", len(merged), written_bridge, warnings_count, details)
    conn.commit()
    conn.close()
    return {"status": "SUCCESS", **details}


def load_schoolinfo_csvs(
    raw_dir: Path | str = PROJECT_ROOT / "data" / "raw",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    raw_path = Path(raw_dir)
    groups = _discover_raw_groups(raw_path)
    if any(groups.values()):
        return _ingest_raw_groups(raw_path, db_path, groups)
    return _ingest_legacy_master(raw_path, db_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Auto-discover and load 2026 학교알리미 raw CSVs (or legacy schools_master.csv) into SQLite."
    )
    parser.add_argument("--raw-dir", default=str(PROJECT_ROOT / "data" / "raw"))
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH))
    args = parser.parse_args()
    result = load_schoolinfo_csvs(args.raw_dir, args.db)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
