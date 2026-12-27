"""100% deterministic, read-only SQL query layer for school-meal-scm-mvp v2.0.0.

Safety & Compatibility:
  - Strictly read-only against SCM_DB_PATH (default data/scm_mvp.db).
  - Safe non-Streamlit importability (unit tests run without streamlit installed).
  - Optional bridge columns (match_status, match_method, neis_school_name,
    neis_org_rdnzc) are probed via PRAGMA table_info(dim_school_bridge).
  - Correctly maps 2026 merged office names:
      전남광주통합특별시교육청(전남) -> Q10
      전남광주통합특별시교육청(광주) -> F10
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import sqlite3
from typing import Any, Callable, TypeVar

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "scm_mvp.db"

F = TypeVar("F", bound=Callable[..., Any])

try:
    import streamlit as _st  # type: ignore

    def _cache_data(ttl: int = 300) -> Callable[[F], F]:
        return _st.cache_data(ttl=ttl, show_spinner=False)  # type: ignore[return-value]
except Exception:
    def _cache_data(ttl: int = 300) -> Callable[[F], F]:
        def _decorator(fn: F) -> F:
            return fn
        return _decorator


EDU_OFFICE_NAMES: dict[str, tuple[str, str]] = {
    "B10": ("서울특별시교육청", "서울"),
    "C10": ("부산광역시교육청", "부산"),
    "D10": ("대구광역시교육청", "대구"),
    "E10": ("인천광역시교육청", "인천"),
    "F10": ("광주광역시교육청", "광주"),
    "G10": ("대전광역시교육청", "대전"),
    "H10": ("울산광역시교육청", "울산"),
    "I10": ("세종특별자치시교육청", "세종"),
    "J10": ("경기도교육청", "경기"),
    "K10": ("강원특별자치도교육청", "강원"),
    "M10": ("충청북도교육청", "충북"),
    "N10": ("충청남도교육청", "충남"),
    "P10": ("전북특별자치도교육청", "전북"),
    "Q10": ("전라남도교육청", "전남"),
    "R10": ("경상북도교육청", "경북"),
    "S10": ("경상남도교육청", "경남"),
    "T10": ("제주특별자치도교육청", "제주"),
}

_OFFICE_SUBSTRINGS: list[tuple[str, str]] = [
    ("전라북도", "P10"),
    ("전북", "P10"),
    ("전라남도", "Q10"),
    ("전남", "Q10"),
    ("서울", "B10"),
    ("부산", "C10"),
    ("대구", "D10"),
    ("인천", "E10"),
    ("광주", "F10"),
    ("대전", "G10"),
    ("울산", "H10"),
    ("세종", "I10"),
    ("경기", "J10"),
    ("강원", "K10"),
    ("충청북도", "M10"),
    ("충북", "M10"),
    ("충청남도", "N10"),
    ("충남", "N10"),
    ("경상북도", "R10"),
    ("경북", "R10"),
    ("경상남도", "S10"),
    ("경남", "S10"),
    ("제주", "T10"),
]

VERIFIED_NEIS_NAMES: dict[str, str] = {
    "7530112": "이천고등학교",
    "7621034": "지도중학교",
    "7631209": "가내초등학교",
    "7530977": "고양국제고등학교",
    "7061086": "서울한남초등학교",
    "8321090": "상산고등학교",
}

LEVEL_LABELS: dict[str, str] = {
    "02": "초등학교",
    "03": "중학교",
    "04": "고등학교",
    "25": "방송통신중(비급식)",
}

# Strict G1 threshold: > 10,000,000 천원 (= > 100억 원)
G1_HARD_LIMIT_THOUSAND_KRW = 10_000_000


def resolve_db_path(db_path: Path | str | None = None) -> Path:
    if db_path is not None:
        p = Path(db_path)
        return p if p.is_absolute() else (PROJECT_ROOT / p)
    env_path = os.getenv("SCM_DB_PATH", "").strip()
    if env_path:
        p = Path(env_path)
        return p if p.is_absolute() else (PROJECT_ROOT / p)
    return DEFAULT_DB_PATH


def _open_readonly(db_path: Path | str | None = None) -> sqlite3.Connection:
    resolved = resolve_db_path(db_path)
    if resolved.exists():
        conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(str(resolved))
    conn.row_factory = sqlite3.Row
    return conn


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {str(r[1]) for r in rows}


def resolve_office_code(
    atpt_code: str | None = None,
    ju_org_nm: str | None = None,
    region_patched: str | None = None,
) -> str:
    """Resolve canonical 17-office code, safely handling 2026 전남광주통합특별시교육청."""
    raw_ju = re.sub(r"\s+", "", str(ju_org_nm or ""))
    if "(전남)" in raw_ju:
        return "Q10"
    if "(광주)" in raw_ju:
        return "F10"
    if "전남광주통합특별시" in raw_ju:
        reg = re.sub(r"\s+", "", str(region_patched or ""))
        if "광주광역시" in reg or reg.startswith("광주"):
            return "F10"
        return "Q10"

    code = str(atpt_code or "").strip().upper()
    if code in EDU_OFFICE_NAMES:
        return code

    if raw_ju:
        for substr, mapped in _OFFICE_SUBSTRINGS:
            if substr in raw_ju:
                return mapped

    reg = re.sub(r"\s+", "", str(region_patched or ""))
    if reg:
        for substr, mapped in _OFFICE_SUBSTRINGS:
            if substr in reg:
                return mapped
    return code or "UNK"


def _effective_match_expr(bridge_cols: set[str], alias: str = "d") -> str:
    has_sd = f"({alias}.sd_schul_code IS NOT NULL AND TRIM({alias}.sd_schul_code) != '')"
    if "match_status" in bridge_cols:
        return f"COALESCE(NULLIF(TRIM({alias}.match_status), ''), CASE WHEN {has_sd} THEN 'MATCHED' ELSE 'UNMATCHED' END)"
    return f"CASE WHEN {has_sd} THEN 'MATCHED' ELSE 'UNMATCHED' END"


@_cache_data(ttl=300)
def get_overview_kpis(db_path: str | None = None) -> dict[str, Any]:
    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")

        row = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_schools,
                SUM(CASE WHEN d.is_meal_target = 1 THEN 1 ELSE 0 END) AS meal_target_schools,
                SUM(CASE WHEN d.school_level_code = '25' OR d.is_meal_target = 0 THEN 1 ELSE 0 END) AS non_meal_code25,
                SUM(CASE WHEN {status_expr} = 'MATCHED' AND d.sd_schul_code IS NOT NULL AND TRIM(d.sd_schul_code) != '' THEN 1 ELSE 0 END) AS matched_schools,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.meal_mode LIKE '%직영%' THEN 1 ELSE 0 END) AS direct_schools,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.serving_place LIKE '%교실%' THEN 1 ELSE 0 END) AS classroom_serving_schools,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.student_count IS NOT NULL THEN d.student_count ELSE 0 END) AS total_students,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.staff_count IS NOT NULL THEN d.staff_count ELSE 0 END) AS total_staff
            FROM dim_school_bridge d
            """
        ).fetchone()

        # Gyeonggi student/staff ratio
        gg = conn.execute(
            """
            SELECT
                SUM(CASE WHEN d.is_meal_target = 1 AND d.student_count IS NOT NULL THEN d.student_count ELSE 0 END) AS st_cnt,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.staff_count IS NOT NULL THEN d.staff_count ELSE 0 END) AS sf_cnt,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.serving_place LIKE '%교실%' THEN 1 ELSE 0 END) AS cls_cnt,
                SUM(CASE WHEN d.is_meal_target = 1 THEN 1 ELSE 0 END) AS meal_cnt
            FROM dim_school_bridge d
            WHERE d.atpt_code = 'J10' OR d.ju_org_nm LIKE '%경기%'
            """
        ).fetchone()

        # Clean 2025 settlement total (strict G1 <= 10,000,000 천원)
        fin = conn.execute(
            """
            SELECT
                SUM(CASE
                    WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ?
                    THEN a.total_amt_clean ELSE 0
                END) AS clean_total_thousand,
                COUNT(CASE
                    WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ?
                    THEN 1 ELSE NULL
                END) AS clean_school_count
            FROM fact_school_annual a
            """,
            (G1_HARD_LIMIT_THOUSAND_KRW, G1_HARD_LIMIT_THOUSAND_KRW),
        ).fetchone()

        total_schools = int(row["total_schools"] or 0)
        meal_target = int(row["meal_target_schools"] or 0)
        non_meal = int(row["non_meal_code25"] or 0)
        matched = int(row["matched_schools"] or 0)
        direct_schools = int(row["direct_schools"] or 0)
        total_students = int(row["total_students"] or 0)
        total_staff = int(row["total_staff"] or 0)

        gg_students = int(gg["st_cnt"] or 0) if gg else 0
        gg_staff = int(gg["sf_cnt"] or 0) if gg else 0
        gg_cls = int(gg["cls_cnt"] or 0) if gg else 0
        gg_meal = int(gg["meal_cnt"] or 0) if gg else 0

        match_pct = round(matched * 100.0 / total_schools, 2) if total_schools > 0 else 0.0
        direct_pct = round(direct_schools * 100.0 / meal_target, 1) if meal_target > 0 else 0.0
        nat_cls_pct = round(int(row["classroom_serving_schools"] or 0) * 100.0 / meal_target, 1) if meal_target > 0 else 0.0
        gg_cls_pct = round(gg_cls * 100.0 / gg_meal, 1) if gg_meal > 0 else 0.0
        nat_stu_per_staff = round(total_students / total_staff, 1) if total_staff > 0 else 0.0
        gg_stu_per_staff = round(gg_students / gg_staff, 1) if gg_staff > 0 else 0.0

        clean_thousand = int(fin["clean_total_thousand"] or 0)
        clean_jo = round(clean_thousand / 1_000_000_000.0, 2)  # 천원 -> 조 원

        return {
            "total_schools": total_schools,
            "meal_target_schools": meal_target,
            "non_meal_code25": non_meal,
            "matched_schools": matched,
            "match_rate_pct": match_pct,
            "clean_total_thousand_krw": clean_thousand,
            "clean_total_jo_krw": clean_jo,
            "clean_school_count": int(fin["clean_school_count"] or 0),
            "direct_pct": direct_pct,
            "national_classroom_pct": nat_cls_pct,
            "gyeonggi_classroom_pct": gg_cls_pct,
            "national_stu_per_staff": nat_stu_per_staff,
            "gyeonggi_stu_per_staff": gg_stu_per_staff,
        }
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_regional_summary(db_path: str | None = None) -> list[dict[str, Any]]:
    """Return 17 시도교육청 grouped summary (fixing 전남광주통합특별시교육청(전남)/(광주))."""
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                d.atpt_code,
                d.ju_org_nm,
                d.region_patched,
                d.is_meal_target,
                d.meal_mode,
                a.excluded_flag,
                a.total_amt_clean
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            """
        ).fetchall()

        buckets: dict[str, dict[str, Any]] = {}
        for r in rows:
            code = resolve_office_code(r["atpt_code"], r["ju_org_nm"], r["region_patched"])
            if code not in buckets:
                full_nm, short_nm = EDU_OFFICE_NAMES.get(code, (str(r["ju_org_nm"] or code), code))
                buckets[code] = {
                    "atpt_code": code,
                    "office_name": full_nm,
                    "short_name": short_nm,
                    "school_count": 0,
                    "meal_target_count": 0,
                    "direct_count": 0,
                    "consign_count": 0,
                    "clean_total_thousand_krw": 0,
                }
            b = buckets[code]
            b["school_count"] += 1
            if int(r["is_meal_target"] or 0) == 1:
                b["meal_target_count"] += 1
                mode = str(r["meal_mode"] or "")
                if "직영" in mode:
                    b["direct_count"] += 1
                elif "위탁" in mode:
                    b["consign_count"] += 1
            amt = r["total_amt_clean"]
            if int(r["excluded_flag"] or 0) == 0 and amt is not None and int(amt) <= G1_HARD_LIMIT_THOUSAND_KRW:
                b["clean_total_thousand_krw"] += int(amt)

        out: list[dict[str, Any]] = []
        for b in buckets.values():
            denom = b["meal_target_count"] or 1
            b["direct_pct"] = round(b["direct_count"] * 100.0 / denom, 1)
            b["consign_pct"] = round(max(0.0, 100.0 - b["direct_pct"]), 1)
            out.append(b)
        out.sort(key=lambda x: (-x["school_count"], x["atpt_code"]))
        return out
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_guardrail_counts(db_path: str | None = None) -> dict[str, int]:
    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")

        r = conn.execute(
            f"""
            SELECT
                SUM(CASE WHEN d.unit_error_flag = 1 OR (a.total_amt IS NOT NULL AND a.total_amt > ?) THEN 1 ELSE 0 END) AS g1_unit_error,
                SUM(CASE WHEN d.school_level_code = '25' OR d.is_meal_target = 0 THEN 1 ELSE 0 END) AS g2_non_meal_code25,
                SUM(CASE WHEN d.high_meal_ratio_flag = 1 OR d.meal_ratio_pct > 100.0 THEN 1 ELSE 0 END) AS g3_high_meal_ratio,
                SUM(CASE WHEN d.has_zero_staff_direct_flag = 1 THEN 1 ELSE 0 END) AS g4_zero_staff_direct,
                SUM(CASE WHEN a.excluded_flag = 1 THEN 1 ELSE 0 END) AS g5_excluded_null,
                SUM(CASE WHEN d.source_note LIKE '%region_patched%' OR d.region_patched IS NULL OR TRIM(d.region_patched) = '' THEN 1 ELSE 0 END) AS region_missing_raw,
                SUM(CASE WHEN {status_expr} != 'MATCHED' THEN 1 ELSE 0 END) AS unmatched_count,
                SUM(CASE WHEN a.per_student_krw IS NOT NULL AND (a.per_student_krw < 500000 OR a.per_student_krw > 3000000) THEN 1 ELSE 0 END) AS cost_outlier_review
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            """,
            (G1_HARD_LIMIT_THOUSAND_KRW,),
        ).fetchone()

        # Prefer exact audit log region_patched_count when available
        region_patched = 0
        audit_row = conn.execute(
            """
            SELECT details_json FROM etl_audit_log
            WHERE pipeline_name LIKE '%schoolinfo%'
            ORDER BY audit_id DESC LIMIT 1
            """
        ).fetchone()
        if audit_row and audit_row["details_json"]:
            import json
            try:
                details = json.loads(audit_row["details_json"])
                gr = details.get("guardrails", details)
                if "region_patched_count" in gr:
                    region_patched = int(gr["region_patched_count"])
            except Exception:
                region_patched = 0
        if region_patched == 0:
            region_patched = int(r["region_missing_raw"] or 0)

        return {
            "g1_unit_error_count": int(r["g1_unit_error"] or 0),
            "g2_non_meal_code25_count": int(r["g2_non_meal_code25"] or 0),
            "g3_high_meal_ratio_count": int(r["g3_high_meal_ratio"] or 0),
            "g4_zero_staff_direct_count": int(r["g4_zero_staff_direct"] or 0),
            "g5_excluded_null_count": int(r["g5_excluded_null"] or 0),
            "region_patched_count": region_patched,
            "unmatched_count": int(r["unmatched_count"] or 0),
            "cost_outlier_review_count": int(r["cost_outlier_review"] or 0),
        }
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_office_filter_options(db_path: str | None = None) -> list[tuple[str, str]]:
    """Return [('ALL', '전체 (17개 시도)') , ('B10', '서울특별시교육청'), ...]."""
    summary = get_regional_summary(db_path)
    opts: list[tuple[str, str]] = [("ALL", "전체 (17개 시도)")]
    for row in summary:
        opts.append((row["atpt_code"], f"{row['short_name']} ({row['office_name']})"))
    return opts


@_cache_data(ttl=300)
def search_schools(
    office: str | None = None,
    level_code: str | None = None,
    meal_mode: str | None = None,
    match_status: str | None = None,
    query: str | None = None,
    limit: int = 100,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Multi-filter explorer across all 12,012 rows."""
    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")
        method_expr = "d.match_method" if "match_method" in cols else "NULL AS match_method"
        neis_nm_expr = "d.neis_school_name" if "neis_school_name" in cols else "NULL AS neis_school_name"

        rows = conn.execute(
            f"""
            SELECT
                d.schoolinfo_code,
                d.atpt_code,
                d.sd_schul_code,
                d.school_name,
                d.school_level_code,
                d.school_level_name,
                d.is_meal_target,
                d.ju_org_nm,
                d.region_patched,
                d.meal_mode,
                d.student_count,
                d.staff_count,
                {status_expr} AS match_status,
                {method_expr},
                {neis_nm_expr},
                a.total_amt,
                a.total_amt_clean,
                a.excluded_flag
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            ORDER BY d.school_name, d.schoolinfo_code
            """
        ).fetchall()

        q_lower = str(query or "").strip().lower()
        filtered: list[dict[str, Any]] = []
        for r in rows:
            off_code = resolve_office_code(r["atpt_code"], r["ju_org_nm"], r["region_patched"])
            if office and office != "ALL" and off_code != office:
                continue
            if level_code and level_code != "ALL" and str(r["school_level_code"] or "") != level_code:
                continue
            if meal_mode and meal_mode != "ALL":
                mm = str(r["meal_mode"] or "")
                if meal_mode == "직영" and "직영" not in mm:
                    continue
                if meal_mode == "위탁" and "위탁" not in mm:
                    continue
                if meal_mode == "비급식" and int(r["is_meal_target"] or 0) != 0:
                    continue
            st_val = str(r["match_status"] or "UNMATCHED")
            if match_status and match_status != "ALL":
                if match_status == "MATCHED" and st_val != "MATCHED":
                    continue
                if match_status == "UNMATCHED" and st_val == "MATCHED":
                    continue
                if match_status == "REVIEW_REQUIRED" and st_val != "REVIEW_REQUIRED":
                    continue
            if q_lower:
                hay = f"{r['school_name'] or ''} {r['region_patched'] or ''} {r['schoolinfo_code'] or ''} {r['sd_schul_code'] or ''}".lower()
                if q_lower not in hay:
                    continue

            _, short_nm = EDU_OFFICE_NAMES.get(off_code, (str(r["ju_org_nm"] or ""), off_code))
            filtered.append(
                {
                    "schoolinfo_code": r["schoolinfo_code"],
                    "atpt_code": off_code,
                    "office_short": short_nm,
                    "sd_schul_code": r["sd_schul_code"],
                    "school_name": r["school_name"],
                    "school_level_code": r["school_level_code"],
                    "school_level_name": r["school_level_name"] or LEVEL_LABELS.get(str(r["school_level_code"] or ""), "-"),
                    "is_meal_target": int(r["is_meal_target"] or 0),
                    "ju_org_nm": r["ju_org_nm"],
                    "region_patched": r["region_patched"],
                    "meal_mode": r["meal_mode"],
                    "student_count": r["student_count"],
                    "staff_count": r["staff_count"],
                    "total_amt_clean": r["total_amt_clean"],
                    "total_amt": r["total_amt"],
                    "excluded_flag": int(r["excluded_flag"] or 0),
                    "match_status": st_val,
                    "match_method": r["match_method"],
                }
            )

        return {"total_count": len(filtered), "rows": filtered[: max(1, int(limit))]}
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_school_detail(schoolinfo_code: str, db_path: str | None = None) -> dict[str, Any] | None:
    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")
        extra_select = []
        for col in ("match_method", "neis_school_name", "neis_org_rdnzc", "neis_matched_at"):
            extra_select.append(f"d.{col}" if col in cols else f"NULL AS {col}")

        row = conn.execute(
            f"""
            SELECT
                d.*,
                {status_expr} AS match_status_eff,
                {", ".join(extra_select)},
                a.disclosure_year,
                a.metric_basis_year,
                a.edu_office_amt,
                a.local_gov_amt,
                a.parent_amt,
                a.other_amt,
                a.total_amt,
                a.total_amt_clean,
                a.excluded_flag,
                a.per_student_krw,
                a.unit_error_reason
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            WHERE d.schoolinfo_code = ?
            """,
            (schoolinfo_code,),
        ).fetchone()
        if not row:
            return None

        detail = dict(row)
        neis_code = str(detail.get("sd_schul_code") or "").strip()
        live_sched_cnt = 0
        live_meal_cnt = 0
        if neis_code:
            live_sched_cnt = int(
                conn.execute("SELECT COUNT(*) FROM fact_schedule_daily WHERE neis_code = ?", (neis_code,)).fetchone()[0]
            )
            live_meal_cnt = int(
                conn.execute("SELECT COUNT(*) FROM fact_meal_daily WHERE neis_code = ?", (neis_code,)).fetchone()[0]
            )
        detail["live_schedule_rows"] = live_sched_cnt
        detail["live_meal_rows"] = live_meal_cnt
        detail["office_code_resolved"] = resolve_office_code(
            detail.get("atpt_code"), detail.get("ju_org_nm"), detail.get("region_patched")
        )
        return detail
    finally:
        conn.close()


def _resolve_neis_display_name(neis_code: str, db_name_map: dict[str, str]) -> str:
    code = str(neis_code or "").strip()
    if code in db_name_map and db_name_map[code]:
        return db_name_map[code]
    return VERIFIED_NEIS_NAMES.get(code, code)


@_cache_data(ttl=300)
def get_schedule_schools(db_path: str | None = None) -> list[tuple[str, str]]:
    conn = _open_readonly(db_path)
    try:
        db_names = {
            str(r[0]): str(r[1])
            for r in conn.execute(
                "SELECT sd_schul_code, school_name FROM dim_school_bridge WHERE sd_schul_code IS NOT NULL"
            ).fetchall()
        }
        codes = [
            str(r[0])
            for r in conn.execute("SELECT DISTINCT neis_code FROM fact_schedule_daily ORDER BY neis_code").fetchall()
        ]
        return [(c, _resolve_neis_display_name(c, db_names)) for c in codes]
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_schedule_rows(neis_code: str | None = None, db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        db_names = {
            str(r[0]): str(r[1])
            for r in conn.execute(
                "SELECT sd_schul_code, school_name FROM dim_school_bridge WHERE sd_schul_code IS NOT NULL"
            ).fetchall()
        }
        if neis_code and neis_code != "ALL":
            rows = conn.execute(
                "SELECT * FROM fact_schedule_daily WHERE neis_code = ? ORDER BY aa_ymd, neis_code",
                (neis_code,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM fact_schedule_daily ORDER BY aa_ymd, neis_code").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["school_name_display"] = _resolve_neis_display_name(d["neis_code"], db_names)
            out.append(d)
        return out
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_meal_rows(neis_code: str | None = None, limit: int = 200, db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        db_names = {
            str(r[0]): str(r[1])
            for r in conn.execute(
                "SELECT sd_schul_code, school_name FROM dim_school_bridge WHERE sd_schul_code IS NOT NULL"
            ).fetchall()
        }
        if neis_code and neis_code != "ALL":
            rows = conn.execute(
                "SELECT * FROM fact_meal_daily WHERE neis_code = ? ORDER BY meal_date, neis_code, meal_code LIMIT ?",
                (neis_code, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM fact_meal_daily ORDER BY meal_date, neis_code, meal_code LIMIT ?",
                (int(limit),),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["school_name_display"] = _resolve_neis_display_name(d["neis_code"], db_names)
            out.append(d)
        return out
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_unit_price_samples(db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM fact_unit_price_sample ORDER BY total_unit_price_krw, school_name"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_settlement_by_level(db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                d.school_level_code,
                COUNT(*) AS school_count,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN a.edu_office_amt ELSE 0 END) AS edu_office_amt,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN a.local_gov_amt ELSE 0 END) AS local_gov_amt,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN a.parent_amt ELSE 0 END) AS parent_amt,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN a.other_amt ELSE 0 END) AS other_amt,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN a.total_amt_clean ELSE 0 END) AS clean_total_amt
            FROM dim_school_bridge d
            JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            WHERE d.is_meal_target = 1
            GROUP BY d.school_level_code
            ORDER BY d.school_level_code
            """,
            (G1_HARD_LIMIT_THOUSAND_KRW,) * 5,
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            lc = str(d["school_level_code"] or "")
            d["level_label"] = LEVEL_LABELS.get(lc, lc or "기타")
            out.append(d)
        return out
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_quality_rows(filter_key: str = "ALL", limit: int = 100, db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")

        where_map = {
            "ALL": (
                f"(d.unit_error_flag = 1 OR d.school_level_code = '25' OR d.is_meal_target = 0 "
                f"OR d.high_meal_ratio_flag = 1 OR d.has_zero_staff_direct_flag = 1 "
                f"OR a.excluded_flag = 1 OR {status_expr} != 'MATCHED')"
            ),
            "G1": f"(d.unit_error_flag = 1 OR (a.total_amt IS NOT NULL AND a.total_amt > {G1_HARD_LIMIT_THOUSAND_KRW}))",
            "G2": "(d.school_level_code = '25' OR d.is_meal_target = 0)",
            "G3": "(d.high_meal_ratio_flag = 1 OR d.meal_ratio_pct > 100.0)",
            "G4": "(d.has_zero_staff_direct_flag = 1)",
            "UNMATCHED": f"({status_expr} != 'MATCHED')",
        }
        where_sql = where_map.get(filter_key, where_map["ALL"])

        rows = conn.execute(
            f"""
            SELECT
                d.schoolinfo_code,
                d.school_name,
                d.ju_org_nm,
                d.region_patched,
                d.school_level_code,
                d.meal_mode,
                d.student_count,
                d.staff_count,
                d.meal_ratio_pct,
                d.unit_error_flag,
                d.high_meal_ratio_flag,
                d.has_zero_staff_direct_flag,
                d.is_meal_target,
                {status_expr} AS match_status,
                a.total_amt,
                a.total_amt_clean,
                a.excluded_flag,
                a.unit_error_reason
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            WHERE {where_sql}
            ORDER BY
                d.unit_error_flag DESC,
                (CASE WHEN {status_expr} != 'MATCHED' THEN 1 ELSE 0 END) DESC,
                d.high_meal_ratio_flag DESC,
                d.has_zero_staff_direct_flag DESC,
                d.school_name
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_vendor_norm_rows(limit: int = 200, db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT vendor_norm_id, raw_name, canonical_name, business_group, notes
            FROM ref_vendor_norm
            ORDER BY canonical_name, raw_name
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_audit_log_rows(limit: int = 50, db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT audit_id, run_at, pipeline_name, status, records_read, records_written, warnings_count, details_json
            FROM etl_audit_log
            ORDER BY audit_id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@_cache_data(ttl=300)
def get_footer_metadata(db_path: str | None = None) -> dict[str, Any]:
    conn = _open_readonly(db_path)
    try:
        last_audit = conn.execute(
            "SELECT pipeline_name, run_at, status FROM etl_audit_log ORDER BY audit_id DESC LIMIT 1"
        ).fetchone()
        return {
            "last_pipeline": str(last_audit["pipeline_name"]) if last_audit else "baseline_snapshot",
            "last_run_at": str(last_audit["run_at"])[:16] if last_audit else "-",
            "last_status": str(last_audit["status"]) if last_audit else "SUCCESS",
        }
    finally:
        conn.close()
