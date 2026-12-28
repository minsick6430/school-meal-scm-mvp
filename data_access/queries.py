"""100% deterministic, read-only SQL query layer for school-meal-scm-mvp v2.1.0.

Key v2.1.0 Fixes & Additions:
  - Bug 1 fix: `serving_place` classroom serving % checks non-null DB coverage
    first and falls back transparently to `ref_benchmark_kpi` (경기 14.0% / 전국 5.9%)
    if `serving_place` is unpopulated or 0-match in the live CSV ingest.
  - Bug 2 fix: Student-per-cook-staff ratio filters strictly to schools with
    `staff_count > 0` (excluding 783 joint-cooking/zero-staff schools from the
    numerator so the ratio is no longer artificially inflated to 93.6 / 80.0).
  - Tab 2: `search_schools` supports `직영`, `위탁`, `공동조리`, `비급식` chip filters.
  - Tab 3: `get_region_calendar_summary` & `get_region_schools_with_neis` group
    17 시도 -> 시·군·구 regions with live NEIS schedule collection counts.
  - Tab 4: `get_regional_per_student_budget` computes 17-office annual per-student
    meal budgets (교육청/지자체/보호자/합계), and `classify_origin_composition`
    tags each meal row as 국내산 / 수입산 / 혼합 / 미표기.
  - Tab 5: `get_g1_excess_summary` computes exact KRW distortion prevented by G1.
"""
from __future__ import annotations

import functools
import gzip
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
from typing import Any, Callable, TypeVar

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "scm_mvp.db"

F = TypeVar("F", bound=Callable[..., Any])

try:
    import streamlit as _st  # type: ignore

    def _cache_data(ttl: int = 300, max_entries: int | None = None) -> Callable[[F], F]:
        kw: dict[str, Any] = {"ttl": ttl, "show_spinner": False}
        if max_entries is not None:
            kw["max_entries"] = max_entries
        return _st.cache_data(**kw)  # type: ignore[return-value]
except Exception:
    def _cache_data(ttl: int = 300, max_entries: int | None = None) -> Callable[[F], F]:
        def _decorator(fn: F) -> F:
            return fn
        return _decorator


def _candidate_db_path(db_path: Path | str | None = None) -> Path:
    if db_path is not None:
        p = Path(db_path)
        return p if p.is_absolute() else (PROJECT_ROOT / p)
    env_path = os.getenv("SCM_DB_PATH", "").strip()
    if env_path:
        p = Path(env_path)
        return p if p.is_absolute() else (PROJECT_ROOT / p)
    return DEFAULT_DB_PATH


def _gzip_pair(logical_path: Path) -> tuple[Path, Path]:
    if logical_path.suffix == ".gz":
        return logical_path.with_suffix(""), logical_path
    return logical_path, Path(f"{logical_path}.gz")


def _should_use_gzip(raw_path: Path, gz_path: Path) -> bool:
    if not gz_path.exists():
        return False
    if not raw_path.exists():
        return True
    try:
        return gz_path.stat().st_mtime_ns > raw_path.stat().st_mtime_ns
    except OSError:
        return False


def _extract_gzip_db_cached(gz_path: Path) -> Path:
    """Decompress .db.gz atomically to a stable tempdir file keyed by (mtime_ns, size)."""
    st = gz_path.stat()
    sig = f"{st.st_mtime_ns}:{st.st_size}"
    digest = hashlib.sha256(str(gz_path.resolve()).encode("utf-8")).hexdigest()[:12]
    tmp_dir = Path(tempfile.gettempdir())
    runtime_path = tmp_dir / f"school_meal_scm_mvp_runtime_{digest}.db"
    marker_path = tmp_dir / f"school_meal_scm_mvp_runtime_{digest}.db.marker"

    try:
        if runtime_path.exists() and marker_path.exists():
            if marker_path.read_text(encoding="utf-8").strip() == sig:
                return runtime_path
    except OSError:
        pass

    tmp_out = tmp_dir / f"school_meal_scm_mvp_runtime_{digest}.{os.getpid()}.tmp"
    try:
        with gzip.open(gz_path, "rb") as src, open(tmp_out, "wb") as dst:
            shutil.copyfileobj(src, dst)
        os.replace(tmp_out, runtime_path)
        marker_tmp = tmp_dir / f"school_meal_scm_mvp_runtime_{digest}.{os.getpid()}.marker.tmp"
        marker_tmp.write_text(sig, encoding="utf-8")
        os.replace(marker_tmp, marker_path)
    finally:
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except OSError:
                pass
    return runtime_path


def get_db_mtime(db_path: Path | str | None = None) -> float:
    """Return active source file mtime (scm_mvp.db.gz when active, else scm_mvp.db)."""
    try:
        raw_path, gz_path = _gzip_pair(_candidate_db_path(db_path))
        source = gz_path if _should_use_gzip(raw_path, gz_path) else raw_path
        return float(os.path.getmtime(source)) if source.exists() else 0.0
    except OSError:
        return 0.0


def _cache_by_db_mtime(ttl: int = 300, max_entries: int | None = 32) -> Callable[[F], F]:
    """Wrap read-only DB queries so db_mtime invalidates @st.cache_data automatically."""
    def _decorator(fn: F) -> F:
        sig = inspect.signature(fn)
        has_db_path = "db_path" in sig.parameters

        def _inner(db_mtime: float, *args: Any, **kwargs: Any) -> Any:
            return fn(*args, **kwargs)

        _inner.__name__ = f"{fn.__name__}_cached_inner"
        _inner.__qualname__ = f"{fn.__qualname__}_cached_inner"
        _inner.__module__ = fn.__module__
        cached_inner = _cache_data(ttl=ttl, max_entries=max_entries)(_inner)

        @functools.wraps(fn)
        def _wrapper(*args: Any, **kwargs: Any) -> Any:
            db_val = None
            if has_db_path:
                bound = sig.bind_partial(*args, **kwargs)
                db_val = bound.arguments.get("db_path")
            return cached_inner(get_db_mtime(db_val), *args, **kwargs)

        return _wrapper  # type: ignore[return-value]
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

_IMPORT_ORIGIN_KEYWORDS = (
    "수입",
    "외국산",
    "미국",
    "호주",
    "중국",
    "브라질",
    "러시아",
    "페루",
    "베트남",
    "태국",
    "인도네시아",
    "뉴질랜드",
    "칠레",
    "스페인",
    "독일",
    "프랑스",
    "캐나다",
    "노르웨이",
    "원양산",
    "일본",
    "아르헨티나",
    "우루과이",
    "폴란드",
    "네덜란드",
    "덴마크",
    "멕시코",
    "대만",
    "필리핀",
)


def resolve_db_path(db_path: Path | str | None = None) -> Path:
    raw_path, gz_path = _gzip_pair(_candidate_db_path(db_path))
    if _should_use_gzip(raw_path, gz_path):
        return _extract_gzip_db_cached(gz_path)
    return raw_path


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


def extract_sigungu_label(region_patched: str | None) -> str:
    """Extract readable 시·군·구 label from region_patched (handles 전남광주통합특별시)."""
    raw = str(region_patched or "").strip()
    if not raw:
        return "미분류"
    cleaned = re.sub(r"^전남광주통합특별시\s*", "", raw)
    tokens = cleaned.split()
    for tok in tokens:
        if tok.endswith(("시", "군", "구")) and not tok.endswith(("특별시", "광역시", "특별자치시")):
            return tok
    if "세종" in raw:
        return "세종시"
    return tokens[-1] if tokens else "미분류"


def classify_origin_composition(orplc_text: str | None) -> str:
    """Classify ORPLC_INFO text into '국내산' / '수입산' / '혼합' / '미표기'."""
    txt = str(orplc_text or "").strip()
    if not txt or txt == "-":
        return "미표기"
    has_domestic = any(k in txt for k in ("국내산", "한우", "육우", "국산"))
    has_import = any(k in txt for k in _IMPORT_ORIGIN_KEYWORDS)
    if has_domestic and has_import:
        return "혼합"
    if has_import:
        return "수입산"
    if has_domestic:
        return "국내산"
    return "미표기"


def _effective_match_expr(bridge_cols: set[str], alias: str = "d") -> str:
    has_sd = f"({alias}.sd_schul_code IS NOT NULL AND TRIM({alias}.sd_schul_code) != '')"
    if "match_status" in bridge_cols:
        return f"COALESCE(NULLIF(TRIM({alias}.match_status), ''), CASE WHEN {has_sd} THEN 'MATCHED' ELSE 'UNMATCHED' END)"
    return f"CASE WHEN {has_sd} THEN 'MATCHED' ELSE 'UNMATCHED' END"


def _load_benchmark_map(conn: sqlite3.Connection) -> dict[str, float]:
    try:
        rows = conn.execute("SELECT kpi_key, value_num FROM ref_benchmark_kpi WHERE value_num IS NOT NULL").fetchall()
        return {str(r[0]): float(r[1]) for r in rows}
    except Exception:
        return {}


@_cache_by_db_mtime(ttl=300)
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
                SUM(CASE WHEN d.is_meal_target = 1 AND d.serving_place IS NOT NULL AND TRIM(d.serving_place) != '' THEN 1 ELSE 0 END) AS serving_populated,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.serving_place LIKE '%교실%' THEN 1 ELSE 0 END) AS classroom_serving_schools,
                -- Bug 2 fix: strictly include only schools with staff_count > 0 in both numerator & denominator
                SUM(CASE WHEN d.is_meal_target = 1 AND d.staff_count IS NOT NULL AND d.staff_count > 0 AND d.student_count IS NOT NULL THEN d.student_count ELSE 0 END) AS nat_students_staff_pos,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.staff_count IS NOT NULL AND d.staff_count > 0 AND d.student_count IS NOT NULL THEN d.staff_count ELSE 0 END) AS nat_staff_pos,
                COUNT(CASE WHEN d.is_meal_target = 1 AND d.staff_count IS NOT NULL AND d.staff_count > 0 AND d.student_count IS NOT NULL THEN 1 ELSE NULL END) AS nat_staff_pos_schools
            FROM dim_school_bridge d
            """
        ).fetchone()

        gg = conn.execute(
            """
            SELECT
                SUM(CASE WHEN d.is_meal_target = 1 AND d.staff_count IS NOT NULL AND d.staff_count > 0 AND d.student_count IS NOT NULL THEN d.student_count ELSE 0 END) AS st_cnt,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.staff_count IS NOT NULL AND d.staff_count > 0 AND d.student_count IS NOT NULL THEN d.staff_count ELSE 0 END) AS sf_cnt,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.serving_place IS NOT NULL AND TRIM(d.serving_place) != '' THEN 1 ELSE 0 END) AS gg_serving_pop,
                SUM(CASE WHEN d.is_meal_target = 1 AND d.serving_place LIKE '%교실%' THEN 1 ELSE 0 END) AS cls_cnt,
                SUM(CASE WHEN d.is_meal_target = 1 THEN 1 ELSE 0 END) AS meal_cnt
            FROM dim_school_bridge d
            WHERE d.atpt_code = 'J10' OR d.ju_org_nm LIKE '%경기%'
            """
        ).fetchone()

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

        nat_serving_pop = int(row["serving_populated"] or 0)
        nat_cls_cnt = int(row["classroom_serving_schools"] or 0)
        gg_serving_pop = int(gg["gg_serving_pop"] or 0) if gg else 0
        gg_cls_cnt = int(gg["cls_cnt"] or 0) if gg else 0

        # Bug 1 fix: If serving_place is unpopulated/0-match in live DB, fall back to verified benchmark constants
        bm = _load_benchmark_map(conn)
        if nat_serving_pop > 0 and nat_cls_cnt > 0:
            nat_cls_pct = round(nat_cls_cnt * 100.0 / nat_serving_pop, 1)
            classroom_source = "live_db"
        else:
            nat_cls_pct = round(bm.get("classroom_serving_nat_pct", 5.9), 1)
            classroom_source = "verified_benchmark"

        if gg_serving_pop > 0 and gg_cls_cnt > 0:
            gg_cls_pct = round(gg_cls_cnt * 100.0 / gg_serving_pop, 1)
        else:
            gg_cls_pct = round(bm.get("classroom_serving_gg_pct", 14.0), 1)

        nat_students = int(row["nat_students_staff_pos"] or 0)
        nat_staff = int(row["nat_staff_pos"] or 0)
        gg_students = int(gg["st_cnt"] or 0) if gg else 0
        gg_staff = int(gg["sf_cnt"] or 0) if gg else 0

        match_pct = round(matched * 100.0 / total_schools, 2) if total_schools > 0 else 0.0
        direct_pct = round(direct_schools * 100.0 / meal_target, 1) if meal_target > 0 else 0.0
        nat_stu_per_staff = round(nat_students / nat_staff, 1) if nat_staff > 0 else 0.0
        gg_stu_per_staff = round(gg_students / gg_staff, 1) if gg_staff > 0 else 0.0

        clean_thousand = int(fin["clean_total_thousand"] or 0)
        clean_jo = round(clean_thousand / 1_000_000_000.0, 2)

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
            "classroom_source": classroom_source,
            "national_stu_per_staff": nat_stu_per_staff,
            "gyeonggi_stu_per_staff": gg_stu_per_staff,
            "staff_pos_schools": int(row["nat_staff_pos_schools"] or 0),
        }
    finally:
        conn.close()


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
def get_regional_per_student_budget(db_path: str | None = None) -> list[dict[str, Any]]:
    """Tab 4: 17 시도별 학생 1인당 연간 급식 예산 (재원별: 교육청/지자체/보호자/기타/합계, 원/명)."""
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                d.atpt_code,
                d.ju_org_nm,
                d.region_patched,
                d.student_count,
                a.edu_office_amt,
                a.local_gov_amt,
                a.parent_amt,
                a.other_amt,
                a.total_amt_clean,
                a.excluded_flag
            FROM dim_school_bridge d
            JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            WHERE d.is_meal_target = 1
              AND a.excluded_flag = 0
              AND a.total_amt_clean IS NOT NULL
              AND a.total_amt_clean <= ?
              AND d.student_count IS NOT NULL
              AND d.student_count > 0
            """,
            (G1_HARD_LIMIT_THOUSAND_KRW,),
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
                    "students": 0,
                    "edu_thousand": 0,
                    "local_thousand": 0,
                    "parent_thousand": 0,
                    "other_thousand": 0,
                    "total_thousand": 0,
                }
            b = buckets[code]
            b["school_count"] += 1
            b["students"] += int(r["student_count"] or 0)
            b["edu_thousand"] += int(r["edu_office_amt"] or 0)
            b["local_thousand"] += int(r["local_gov_amt"] or 0)
            b["parent_thousand"] += int(r["parent_amt"] or 0)
            b["other_thousand"] += int(r["other_amt"] or 0)
            b["total_thousand"] += int(r["total_amt_clean"] or 0)

        out: list[dict[str, Any]] = []
        for b in buckets.values():
            st_cnt = b["students"] or 1
            out.append(
                {
                    "atpt_code": b["atpt_code"],
                    "short_name": b["short_name"],
                    "office_name": b["office_name"],
                    "school_count": b["school_count"],
                    "students": b["students"],
                    "edu_per_student_krw": round(b["edu_thousand"] * 1000.0 / st_cnt),
                    "local_per_student_krw": round(b["local_thousand"] * 1000.0 / st_cnt),
                    "parent_per_student_krw": round(b["parent_thousand"] * 1000.0 / st_cnt),
                    "other_per_student_krw": round(b["other_thousand"] * 1000.0 / st_cnt),
                    "total_per_student_krw": round(b["total_thousand"] * 1000.0 / st_cnt),
                }
            )
        out.sort(key=lambda x: (-x["total_per_student_krw"], x["atpt_code"]))
        return out
    finally:
        conn.close()


@_cache_by_db_mtime(ttl=300)
def get_g1_excess_summary(db_path: str | None = None) -> dict[str, Any]:
    """Compute exact KRW distortion prevented by G1 (> 10,000,000 천원 quarantine)."""
    conn = _open_readonly(db_path)
    try:
        r = conn.execute(
            """
            SELECT
                COUNT(CASE WHEN a.total_amt IS NOT NULL AND a.total_amt > ? THEN 1 ELSE NULL END) AS g1_cnt,
                SUM(CASE WHEN a.total_amt IS NOT NULL AND a.total_amt > ? THEN a.total_amt ELSE 0 END) AS g1_sum_thousand,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN a.total_amt_clean ELSE 0 END) AS clean_sum_thousand
            FROM fact_school_annual a
            """,
            (G1_HARD_LIMIT_THOUSAND_KRW, G1_HARD_LIMIT_THOUSAND_KRW, G1_HARD_LIMIT_THOUSAND_KRW),
        ).fetchone()
        g1_cnt = int(r["g1_cnt"] or 0)
        g1_sum_th = int(r["g1_sum_thousand"] or 0)
        clean_th = int(r["clean_sum_thousand"] or 0)
        excess_eok = round(g1_sum_th / 100_000.0)  # 천원 -> 억 원
        pct_distortion = round(g1_sum_th * 100.0 / clean_th, 1) if clean_th > 0 else 0.0
        return {
            "g1_count": g1_cnt,
            "g1_sum_thousand_krw": g1_sum_th,
            "g1_excess_eok_krw": excess_eok,
            "distortion_pct": pct_distortion,
        }
    finally:
        conn.close()


def _guardrail_sql_predicates(
    bridge_cols: set[str],
    status_expr: str,
) -> dict[str, str]:
    """Single source of truth SQL predicates shared by card counts and drilldown snapshot."""
    has_region_patch_flag = "region_patched_flag" in bridge_cols
    has_src_note = "source_note" in bridge_cols
    rp_parts: list[str] = ["(d.region_patched IS NULL OR TRIM(d.region_patched) = '')"]
    if has_region_patch_flag:
        rp_parts.insert(0, "COALESCE(d.region_patched_flag, 0) = 1")
    if has_src_note:
        rp_parts.append(
            "(d.source_note LIKE '%region_patched%' OR d.source_note LIKE '%보정%' "
            "OR d.source_note LIKE '%patch%' OR d.source_note LIKE '%결측%')"
        )
    return {
        "G1": f"(d.unit_error_flag = 1 OR (a.total_amt IS NOT NULL AND a.total_amt > {int(G1_HARD_LIMIT_THOUSAND_KRW)}))",
        "G2": "(d.school_level_code = '25' OR d.is_meal_target = 0)",
        "G3": "(d.high_meal_ratio_flag = 1 OR d.meal_ratio_pct > 100.0)",
        "G4": "(d.has_zero_staff_direct_flag = 1)",
        "REGION_PATCHED": "(" + " OR ".join(rp_parts) + ")",
        "UNMATCHED": f"({status_expr} != 'MATCHED')",
    }


@_cache_by_db_mtime(ttl=300)
def get_guardrail_counts(db_path: str | None = None) -> dict[str, int]:
    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")
        preds = _guardrail_sql_predicates(cols, status_expr)

        r = conn.execute(
            f"""
            SELECT
                SUM(CASE WHEN {preds['G1']} THEN 1 ELSE 0 END) AS g1_unit_error,
                SUM(CASE WHEN {preds['G2']} THEN 1 ELSE 0 END) AS g2_non_meal_code25,
                SUM(CASE WHEN {preds['G3']} THEN 1 ELSE 0 END) AS g3_high_meal_ratio,
                SUM(CASE WHEN {preds['G4']} THEN 1 ELSE 0 END) AS g4_zero_staff_direct,
                SUM(CASE WHEN a.excluded_flag = 1 THEN 1 ELSE 0 END) AS g5_excluded_null,
                SUM(CASE WHEN {preds['REGION_PATCHED']} THEN 1 ELSE 0 END) AS region_missing_raw,
                SUM(CASE WHEN {preds['UNMATCHED']} THEN 1 ELSE 0 END) AS unmatched_count,
                SUM(CASE WHEN a.per_student_krw IS NOT NULL AND (a.per_student_krw < 500000 OR a.per_student_krw > 3000000) THEN 1 ELSE 0 END) AS cost_outlier_review
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            """
        ).fetchone()

        region_patched = 0
        audit_row = conn.execute(
            """
            SELECT details_json FROM etl_audit_log
            WHERE pipeline_name LIKE '%schoolinfo%'
            ORDER BY audit_id DESC LIMIT 1
            """
        ).fetchone()
        if audit_row and audit_row["details_json"]:
            try:
                details = json.loads(audit_row["details_json"])
                gr = details.get("guardrails", details)
                if "region_patched_count" in gr:
                    region_patched = int(gr["region_patched_count"])
            except Exception:
                region_patched = 0
        if region_patched == 0:
            region_patched = int(r["region_missing_raw"] or 0)

        region_row_count = int(r["region_missing_raw"] or 0)
        return {
            "g1_unit_error_count": int(r["g1_unit_error"] or 0),
            "g2_non_meal_code25_count": int(r["g2_non_meal_code25"] or 0),
            "g3_high_meal_ratio_count": int(r["g3_high_meal_ratio"] or 0),
            "g4_zero_staff_direct_count": int(r["g4_zero_staff_direct"] or 0),
            "g5_excluded_null_count": int(r["g5_excluded_null"] or 0),
            "region_patched_count": region_patched,
            "region_patched_row_count": region_row_count,
            "unmatched_count": int(r["unmatched_count"] or 0),
            "cost_outlier_review_count": int(r["cost_outlier_review"] or 0),
        }
    finally:
        conn.close()


@_cache_by_db_mtime(ttl=300)
def get_office_filter_options(db_path: str | None = None) -> list[tuple[str, str]]:
    summary = get_regional_summary(db_path)
    opts: list[tuple[str, str]] = [("ALL", "전체 (17개 시도)")]
    for row in summary:
        opts.append((row["atpt_code"], f"{row['short_name']} ({row['school_count']:,})"))
    return opts


def compute_budget_bar_scale(amounts: list[int]) -> int:
    """Return 99th-percentile positive budget scale (천원) so outliers don't flatten mini-bars."""
    valid = sorted(int(a) for a in amounts if a is not None and int(a) > 0 and int(a) <= G1_HARD_LIMIT_THOUSAND_KRW)
    if not valid:
        return 1
    idx = min(len(valid) - 1, max(0, int(round((len(valid) - 1) * 0.99))))
    return max(1, valid[idx])


def compute_funding_shares(
    edu_amt: Any,
    local_amt: Any,
    parent_amt: Any,
    other_amt: Any = 0,
    total_amt_clean: Any = None,
) -> dict[str, float]:
    """Compute safe funding mix percentages (%) summing to 100%, deriving 기타 if total exceeds parts."""
    e = max(0.0, float(edu_amt or 0))
    l = max(0.0, float(local_amt or 0))
    p = max(0.0, float(parent_amt or 0))
    o_raw = max(0.0, float(other_amt or 0))
    parts_sum = e + l + p
    tot_clean = max(0.0, float(total_amt_clean)) if total_amt_clean not in (None, "") else 0.0
    o = max(o_raw, tot_clean - parts_sum) if tot_clean > 0 else o_raw
    total = parts_sum + o
    if total <= 0:
        return {
            "edu_amt": 0.0, "local_amt": 0.0, "parent_amt": 0.0, "other_amt": 0.0,
            "edu_pct": 0.0, "local_pct": 0.0, "parent_pct": 0.0, "other_pct": 0.0, "total": 0.0,
        }
    e_pct = round(e * 100.0 / total, 1)
    l_pct = round(l * 100.0 / total, 1)
    p_pct = round(p * 100.0 / total, 1)
    o_pct = max(0.0, round(100.0 - e_pct - l_pct - p_pct, 1)) if o > 0 else 0.0
    return {
        "edu_amt": e,
        "local_amt": l,
        "parent_amt": p,
        "other_amt": o,
        "edu_pct": e_pct,
        "local_pct": l_pct,
        "parent_pct": p_pct,
        "other_pct": o_pct,
        "total": total,
    }


def _format_school_row(raw: dict[str, Any]) -> dict[str, Any]:
    """Attach display-only labels (office_short, sigungu_label, school_level_name) for visible rows."""
    off_code = str(raw["atpt_code"] or "")
    _, short_nm = EDU_OFFICE_NAMES.get(off_code, (str(raw.get("ju_org_nm") or ""), off_code))
    lvl_code = str(raw.get("school_level_code") or "")
    return {
        **raw,
        "office_short": short_nm,
        "school_level_name": raw.get("school_level_name") or LEVEL_LABELS.get(lvl_code, "-"),
        "sigungu_label": extract_sigungu_label(raw.get("region_patched")),
    }



_CHOSEONG_TABLE = [
    "ㄱ", "ㄲ", "ㄴ", "ㄷ", "ㄸ", "ㄹ", "ㅁ", "ㅂ", "ㅃ",
    "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅉ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
]
_DOUBLE_CONSONANT_MAP = {"ㄲ": "ㄱ", "ㄸ": "ㄷ", "ㅃ": "ㅂ", "ㅆ": "ㅅ", "ㅉ": "ㅈ"}


def get_first_choseong(text: str | None) -> str:
    """Return folded Korean initial consonant (ㄱ~ㅎ) for first char, or '' if non-Hangul."""
    s = str(text or "").strip()
    if not s:
        return ""
    ch = s[0]
    code = ord(ch)
    if 0xAC00 <= code <= 0xD7A3:
        cho = _CHOSEONG_TABLE[(code - 0xAC00) // 588]
        return _DOUBLE_CONSONANT_MAP.get(cho, cho)
    if ch in _DOUBLE_CONSONANT_MAP:
        return _DOUBLE_CONSONANT_MAP[ch]
    if ch in _CHOSEONG_TABLE:
        return ch
    return ""


@_cache_data(ttl=600, max_entries=32)
def _load_filtered_schools_cached(
    db_mtime: float,
    office: str = "ALL",
    level_code: str = "ALL",
    meal_mode: str = "ALL",
    match_status: str = "ALL",
    query: str = "",
    db_path: str | None = None,
    choseong: str = "ALL",
) -> tuple[list[dict[str, Any]], int]:
    """Query & filter schools once per (db_mtime, filter); page slicing never hits SQLite."""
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
                d.has_zero_staff_direct_flag,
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
        cho_filter = str(choseong or "ALL").strip()
        cho_filter = _DOUBLE_CONSONANT_MAP.get(cho_filter, cho_filter)
        filtered: list[dict[str, Any]] = []
        amounts: list[int] = []
        for r in rows:
            if cho_filter and cho_filter not in ("ALL", "전체"):
                if get_first_choseong(r["school_name"]) != cho_filter:
                    continue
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
                if meal_mode == "공동조리" and not ("공동" in mm or int(r["has_zero_staff_direct_flag"] or 0) == 1):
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

            amt_clean = r["total_amt_clean"]
            if amt_clean is not None:
                amounts.append(int(amt_clean))

            filtered.append(
                {
                    "schoolinfo_code": r["schoolinfo_code"],
                    "atpt_code": off_code,
                    "sd_schul_code": r["sd_schul_code"],
                    "school_name": r["school_name"],
                    "school_level_code": r["school_level_code"],
                    "school_level_name": r["school_level_name"],
                    "is_meal_target": int(r["is_meal_target"] or 0),
                    "ju_org_nm": r["ju_org_nm"],
                    "region_patched": r["region_patched"],
                    "meal_mode": r["meal_mode"],
                    "student_count": r["student_count"],
                    "staff_count": r["staff_count"],
                    "total_amt_clean": amt_clean,
                    "total_amt": r["total_amt"],
                    "excluded_flag": int(r["excluded_flag"] or 0),
                    "match_status": st_val,
                    "match_method": r["match_method"],
                }
            )

        scale_p99 = compute_budget_bar_scale(amounts)
        return filtered, scale_p99
    finally:
        conn.close()


def get_filtered_schools_all(
    office: str | None = None,
    level_code: str | None = None,
    meal_mode: str | None = None,
    match_status: str | None = None,
    query: str | None = None,
    db_path: str | None = None,
    choseong: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Return all cached filtered raw rows and p99 scale without re-running SQLite."""
    return _load_filtered_schools_cached(
        get_db_mtime(db_path),
        str(office or "ALL"),
        str(level_code or "ALL"),
        str(meal_mode or "ALL"),
        str(match_status or "ALL"),
        str(query or ""),
        db_path,
        str(choseong or "ALL"),
    )


def search_schools(
    office: str | None = None,
    level_code: str | None = None,
    meal_mode: str | None = None,
    match_status: str | None = None,
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db_path: str | None = None,
    choseong: str | None = None,
) -> dict[str, Any]:
    """Multi-filter explorer across all 12,012 rows; formats display labels ONLY for current page."""
    filtered, scale_p99 = get_filtered_schools_all(
        office=office,
        level_code=level_code,
        meal_mode=meal_mode,
        match_status=match_status,
        query=query,
        db_path=db_path,
        choseong=choseong,
    )
    start = max(0, int(offset))
    end = start + max(1, int(limit))
    page_rows = [_format_school_row(r) for r in filtered[start:end]]
    return {
        "total_count": len(filtered),
        "budget_p99": scale_p99,
        "offset": start,
        "limit": max(1, int(limit)),
        "rows": page_rows,
    }


@_cache_by_db_mtime(ttl=300)
def get_region_calendar_summary(office: str = "ALL", db_path: str | None = None) -> list[dict[str, Any]]:
    """Tab 3 default view: Group by 시·군·구 showing school counts, meal mode, and live NEIS schedule stats."""
    conn = _open_readonly(db_path)
    try:
        sched_stats = {
            str(r[0]): (int(r[1] or 0), int(r[2] or 0), int(r[3] or 0))
            for r in conn.execute(
                """
                SELECT
                    neis_code,
                    COUNT(*) AS total_days,
                    SUM(CASE WHEN is_normal_school_day = 1 THEN 1 ELSE 0 END) AS normal_days,
                    SUM(CASE WHEN is_normal_school_day = 0 THEN 1 ELSE 0 END) AS off_days
                FROM fact_schedule_daily
                GROUP BY neis_code
                """
            ).fetchall()
        }

        rows = conn.execute(
            """
            SELECT
                schoolinfo_code,
                atpt_code,
                sd_schul_code,
                ju_org_nm,
                region_patched,
                is_meal_target,
                meal_mode
            FROM dim_school_bridge
            """
        ).fetchall()

        buckets: dict[tuple[str, str], dict[str, Any]] = {}
        for r in rows:
            off_code = resolve_office_code(r["atpt_code"], r["ju_org_nm"], r["region_patched"])
            if office and office != "ALL" and off_code != office:
                continue
            sigungu = extract_sigungu_label(r["region_patched"])
            key = (off_code, sigungu)
            if key not in buckets:
                _, short_nm = EDU_OFFICE_NAMES.get(off_code, (off_code, off_code))
                buckets[key] = {
                    "atpt_code": off_code,
                    "office_short": short_nm,
                    "sigungu": sigungu,
                    "school_count": 0,
                    "direct_count": 0,
                    "consign_count": 0,
                    "neis_synced_schools": 0,
                    "normal_days": 0,
                    "off_days": 0,
                }
            b = buckets[key]
            b["school_count"] += 1
            mm = str(r["meal_mode"] or "")
            if "직영" in mm:
                b["direct_count"] += 1
            elif "위탁" in mm:
                b["consign_count"] += 1

            neis_code = str(r["sd_schul_code"] or "").strip()
            if neis_code and neis_code in sched_stats:
                _, norm_d, off_d = sched_stats[neis_code]
                b["neis_synced_schools"] += 1
                b["normal_days"] += norm_d
                b["off_days"] += off_d

        out = list(buckets.values())
        out.sort(key=lambda x: (-x["neis_synced_schools"], -x["school_count"], x["office_short"], x["sigungu"]))
        return out
    finally:
        conn.close()


@_cache_by_db_mtime(ttl=300)
def get_region_schools_with_neis(
    office: str,
    sigungu: str,
    limit: int = 50,
    db_path: str | None = None,
) -> list[dict[str, Any]]:
    """Return schools inside selected 시도 + 시·군·구 with their NEIS schedule sync status."""
    conn = _open_readonly(db_path)
    try:
        sched_counts = {
            str(r[0]): int(r[1] or 0)
            for r in conn.execute("SELECT neis_code, COUNT(*) FROM fact_schedule_daily GROUP BY neis_code").fetchall()
        }
        rows = conn.execute(
            """
            SELECT schoolinfo_code, atpt_code, sd_schul_code, school_name, ju_org_nm, region_patched, meal_mode
            FROM dim_school_bridge
            ORDER BY school_name
            """
        ).fetchall()
        out = []
        for r in rows:
            off_code = resolve_office_code(r["atpt_code"], r["ju_org_nm"], r["region_patched"])
            if office and office != "ALL" and off_code != office:
                continue
            sg = extract_sigungu_label(r["region_patched"])
            if sigungu and sigungu != "ALL" and sg != sigungu:
                continue
            nc = str(r["sd_schul_code"] or "").strip()
            cnt = sched_counts.get(nc, 0) if nc else 0
            out.append(
                {
                    "schoolinfo_code": r["schoolinfo_code"],
                    "school_name": r["school_name"],
                    "sd_schul_code": nc or "-",
                    "meal_mode": r["meal_mode"] or "-",
                    "sched_days": cnt,
                    "sync_status": "수집 완료" if cnt > 0 else "NEIS 수집 대기",
                }
            )
            if len(out) >= limit:
                break
        return out
    finally:
        conn.close()


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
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
            d["origin_composition"] = classify_origin_composition(d.get("orplc_clean") or d.get("orplc_raw"))
            out.append(d)
        return out
    finally:
        conn.close()


@_cache_by_db_mtime(ttl=300)
def get_unit_price_samples(db_path: str | None = None) -> list[dict[str, Any]]:
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM fact_unit_price_sample ORDER BY total_unit_price_krw, school_name"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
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


@_cache_by_db_mtime(ttl=300)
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


@_cache_data(ttl=600, max_entries=4)
def _load_explorer_compact_cached(
    db_mtime: float,
    db_path: str | None = None,
) -> tuple[str, int, int]:
    """Serialize all schools as compact array-of-arrays JSON once per db_mtime (v2.4.0 Tab 2 SPA)."""
    import json as _json

    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")
        method_expr = "d.match_method" if "match_method" in cols else "NULL AS match_method"
        rdnzc_expr = "d.neis_org_rdnzc" if "neis_org_rdnzc" in cols else "NULL AS neis_org_rdnzc"
        postal_expr = "d.postal_code_clean" if "postal_code_clean" in cols else "NULL AS postal_code_clean"
        serving_expr = "d.serving_place" if "serving_place" in cols else "NULL AS serving_place"
        zero_expr = "d.has_zero_staff_direct_flag" if "has_zero_staff_direct_flag" in cols else "0 AS has_zero_staff_direct_flag"

        sched_map = {
            str(r[0]): int(r[1] or 0)
            for r in conn.execute("SELECT neis_code, COUNT(*) FROM fact_schedule_daily GROUP BY neis_code").fetchall()
            if r[0]
        }
        meal_map = {
            str(r[0]): int(r[1] or 0)
            for r in conn.execute("SELECT neis_code, COUNT(*) FROM fact_meal_daily GROUP BY neis_code").fetchall()
            if r[0]
        }

        raw_rows = conn.execute(
            f"""
            SELECT
                d.schoolinfo_code,
                d.atpt_code,
                d.sd_schul_code,
                d.school_name,
                d.school_level_code,
                d.is_meal_target,
                d.ju_org_nm,
                d.region_patched,
                d.meal_mode,
                d.student_count,
                d.staff_count,
                {zero_expr},
                {status_expr} AS match_status,
                {method_expr},
                {rdnzc_expr},
                {postal_expr},
                {serving_expr},
                a.total_amt_clean,
                a.edu_office_amt,
                a.local_gov_amt,
                a.parent_amt,
                a.other_amt
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            ORDER BY d.school_name, d.schoolinfo_code
            """
        ).fetchall()

        compact_rows: list[list[Any]] = []
        amounts: list[int] = []
        for r in raw_rows:
            off_code = resolve_office_code(r["atpt_code"], r["ju_org_nm"], r["region_patched"])
            _, off_short = EDU_OFFICE_NAMES.get(off_code, (str(r["ju_org_nm"] or "-"), off_code or "-"))
            sg = extract_sigungu_label(r["region_patched"])
            if sg == "미분류":
                sg = ""
            neis_cd = str(r["sd_schul_code"] or "").strip()
            tot_raw = r["total_amt_clean"]
            tot_k: int | None = None
            if tot_raw not in (None, ""):
                try:
                    t_int = int(round(float(tot_raw)))
                    if t_int > 0:
                        tot_k = t_int
                        amounts.append(t_int)
                except (TypeError, ValueError):
                    tot_k = None

            def _to_int(v: Any) -> int:
                if v in (None, ""):
                    return 0
                try:
                    return max(0, int(round(float(v))))
                except (TypeError, ValueError):
                    return 0

            sp_raw = str(r["serving_place"] or "").strip()
            is_tgt = 1 if int(r["is_meal_target"] or 0) == 1 else 0
            if sp_raw in ("O", "o", "○", "ㅇ", "Y", "y", "1"):
                ops_lbl = "실시"
            elif sp_raw in ("X", "x", "×", "N", "n", "0"):
                ops_lbl = "미실시"
            elif sp_raw:
                ops_lbl = sp_raw
            else:
                ops_lbl = "실시" if is_tgt == 1 else "미실시"

            zip_cd = str(r["neis_org_rdnzc"] or r["postal_code_clean"] or "").strip()
            compact_rows.append([
                str(r["schoolinfo_code"] or ""),
                off_code,
                neis_cd,
                str(r["school_name"] or "-"),
                str(r["school_level_code"] or "").strip(),
                off_short,
                sg,
                str(r["meal_mode"] or "").strip(),
                is_tgt,
                _to_int(r["student_count"]),
                _to_int(r["staff_count"]),
                tot_k,
                _to_int(r["edu_office_amt"]),
                _to_int(r["local_gov_amt"]),
                _to_int(r["parent_amt"]),
                _to_int(r["other_amt"]),
                zip_cd,
                str(r["match_status"] or "UNMATCHED"),
                str(r["match_method"] or "").strip(),
                sched_map.get(neis_cd, 0) if neis_cd else 0,
                meal_map.get(neis_cd, 0) if neis_cd else 0,
                1 if int(r["has_zero_staff_direct_flag"] or 0) == 1 else 0,
                ops_lbl,
            ])

        scale_p99 = 1
        if amounts:
            amounts.sort()
            p99_idx = min(len(amounts) - 1, int(len(amounts) * 0.99))
            scale_p99 = max(1, amounts[p99_idx])

        payload_json = _json.dumps(
            {"p99": scale_p99, "total": len(compact_rows), "rows": compact_rows},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return payload_json, len(compact_rows), scale_p99
    finally:
        conn.close()


def get_explorer_compact_payload(db_path: str | None = None) -> tuple[str, int, int]:
    """Return cached (compact_json_str, total_schools, budget_p99) for Tab 2 SPA."""
    return _load_explorer_compact_cached(get_db_mtime(db_path), db_path)


@_cache_data(ttl=600, max_entries=8)
def _load_demand_calendar_overview_cached(
    db_mtime: float,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Cached v2.5.0 Tab 3 overview KPIs, collected schools, and regional coverage."""
    del db_mtime
    conn = _open_readonly(db_path)
    try:
        total_schools = int(conn.execute("SELECT COUNT(*) FROM dim_school_bridge").fetchone()[0] or 0)
        meal_rows = int(conn.execute("SELECT COUNT(*) FROM fact_meal_daily").fetchone()[0] or 0)
        sched_rows = int(conn.execute("SELECT COUNT(*) FROM fact_schedule_daily").fetchone()[0] or 0)
        latest_meal_date = conn.execute("SELECT MAX(meal_date) FROM fact_meal_daily").fetchone()[0]

        meal_by_school = {
            str(r[0]): (int(r[1] or 0), str(r[2] or ""))
            for r in conn.execute(
                "SELECT neis_code, COUNT(*), MAX(meal_date) FROM fact_meal_daily GROUP BY neis_code"
            ).fetchall()
            if r[0]
        }
        sched_by_school = {
            str(r[0]): (int(r[1] or 0), str(r[2] or ""))
            for r in conn.execute(
                "SELECT neis_code, COUNT(*), MAX(aa_ymd) FROM fact_schedule_daily GROUP BY neis_code"
            ).fetchall()
            if r[0]
        }
        all_neis = sorted(set(meal_by_school.keys()) | set(sched_by_school.keys()))

        db_names: dict[str, tuple[str, str]] = {}
        for r in conn.execute(
            "SELECT sd_schul_code, school_name, atpt_code, ju_org_nm, region_patched FROM dim_school_bridge WHERE sd_schul_code IS NOT NULL"
        ).fetchall():
            nc = str(r[0]).strip()
            off_c = resolve_office_code(r[2], r[3], r[4])
            db_names[nc] = (str(r[1] or nc), off_c)

        collected_schools: list[dict[str, Any]] = []
        synced_by_office: dict[str, int] = {}
        for nc in all_neis:
            s_nm, off_c = db_names.get(nc, (VERIFIED_NEIS_NAMES.get(nc, nc), ""))
            _, off_short = EDU_OFFICE_NAMES.get(off_c, (off_c, off_c or "-"))
            m_cnt, m_max = meal_by_school.get(nc, (0, ""))
            sc_cnt, sc_max = sched_by_school.get(nc, (0, ""))
            if off_c:
                synced_by_office[off_c] = synced_by_office.get(off_c, 0) + 1
            collected_schools.append(
                {
                    "neis_code": nc,
                    "school_name": s_nm,
                    "atpt_code": off_c,
                    "office_short": off_short,
                    "meal_rows": m_cnt,
                    "sched_rows": sc_cnt,
                    "latest_date": m_max or sc_max or "",
                }
            )
        collected_schools.sort(key=lambda x: (-x["meal_rows"], -x["sched_rows"], x["school_name"]))

        # Regional coverage bars from dim_school_bridge
        reg_map: dict[str, dict[str, Any]] = {}
        for r in conn.execute(
            "SELECT atpt_code, ju_org_nm, region_patched, meal_mode, is_meal_target, has_zero_staff_direct_flag FROM dim_school_bridge"
        ).fetchall():
            off_c = resolve_office_code(r[0], r[1], r[2])
            if off_c not in reg_map:
                _, off_short = EDU_OFFICE_NAMES.get(off_c, (off_c, off_c))
                reg_map[off_c] = {
                    "atpt_code": off_c,
                    "office_short": off_short,
                    "total": 0,
                    "direct": 0,
                    "consign": 0,
                    "other_mode": 0,
                    "neis_synced": synced_by_office.get(off_c, 0),
                }
            b = reg_map[off_c]
            b["total"] += 1
            mm = str(r[3] or "")
            is_tgt = int(r[4] or 0) == 1
            if not is_tgt:
                b["other_mode"] += 1
            elif "위탁" in mm:
                b["consign"] += 1
            elif "직영" in mm:
                b["direct"] += 1
            else:
                b["other_mode"] += 1

        office_coverage = sorted(reg_map.values(), key=lambda x: (-x["total"], x["office_short"]))
        return {
            "total_schools": total_schools,
            "neis_schools": len(all_neis),
            "meal_rows": meal_rows,
            "sched_rows": sched_rows,
            "latest_meal_date": str(latest_meal_date) if latest_meal_date else "",
            "collected_schools": collected_schools,
            "office_coverage": office_coverage,
        }
    finally:
        conn.close()


def get_demand_calendar_overview(db_path: str | None = None) -> dict[str, Any]:
    return _load_demand_calendar_overview_cached(get_db_mtime(db_path), db_path)


@_cache_data(ttl=600, max_entries=24)
def _load_school_demand_heatmap_cached(
    db_mtime: float,
    neis_code: str = "ALL",
    db_path: str | None = None,
) -> dict[str, Any]:
    """Cached v2.5.0 Tab 3 meal-first heatmap (fact_meal_daily as Source of Truth + DISTINCT schedule events)."""
    del db_mtime
    import json as _json

    conn = _open_readonly(db_path)
    try:
        nc = str(neis_code or "ALL").strip()
        if nc and nc != "ALL":
            m_rows = conn.execute(
                """
                SELECT meal_date, meal_code, mlsv_fgr, menu_clean, cal_kcal, orplc_clean, orplc_quality_flag
                FROM fact_meal_daily
                WHERE neis_code = ?
                ORDER BY meal_date DESC, meal_code ASC
                """,
                (nc,),
            ).fetchall()
            s_rows = conn.execute(
                """
                SELECT aa_ymd, api_result_code, is_normal_school_day, event_names_json
                FROM fact_schedule_daily
                WHERE neis_code = ?
                ORDER BY aa_ymd DESC
                """,
                (nc,),
            ).fetchall()
        else:
            m_rows = conn.execute(
                """
                SELECT meal_date, meal_code, SUM(COALESCE(mlsv_fgr, 0)) AS mlsv_fgr,
                       COUNT(*) AS school_cnt, AVG(cal_kcal) AS cal_kcal
                FROM fact_meal_daily
                GROUP BY meal_date, meal_code
                ORDER BY meal_date DESC, meal_code ASC
                """
            ).fetchall()
            s_rows = conn.execute(
                """
                SELECT aa_ymd, api_result_code, is_normal_school_day, event_names_json
                FROM fact_schedule_daily
                ORDER BY aa_ymd DESC
                """
            ).fetchall()

        days: dict[str, dict[str, Any]] = {}
        max_fgr = 0

        for r in m_rows:
            dt = str(r[0] or "").strip()
            mc = str(r[1] or "").strip()
            if not dt:
                continue
            if dt not in days:
                days[dt] = {"date": dt, "meals": {}, "events": [], "is_normal": None, "api_codes": []}
            fgr = int(r[2] or 0) if r[2] is not None else None
            if fgr is not None and fgr > max_fgr:
                max_fgr = fgr
            if nc and nc != "ALL":
                days[dt]["meals"][mc] = {
                    "mlsv_fgr": fgr,
                    "menu_clean": str(r[3] or "").strip(),
                    "cal_kcal": float(r[4]) if r[4] is not None else None,
                    "orplc_clean": str(r[5] or "").strip(),
                    "orplc_flag": str(r[6] or "detailed"),
                }
            else:
                days[dt]["meals"][mc] = {
                    "mlsv_fgr": fgr,
                    "menu_clean": f"수집 {int(r[3] or 0)}개교 합산",
                    "cal_kcal": float(r[4]) if r[4] is not None else None,
                    "orplc_clean": "",
                    "orplc_flag": "aggregate",
                }

        for r in s_rows:
            dt = str(r[0] or "").strip()
            if not dt:
                continue
            if dt not in days:
                days[dt] = {"date": dt, "meals": {}, "events": [], "is_normal": None, "api_codes": []}
            api_c = str(r[1] or "").strip()
            if api_c and api_c not in days[dt]["api_codes"]:
                days[dt]["api_codes"].append(api_c)
            is_n = int(r[2]) if (r[2] is not None and r[2] == r[2]) else 1
            if days[dt]["is_normal"] is None:
                days[dt]["is_normal"] = is_n
            else:
                days[dt]["is_normal"] = min(days[dt]["is_normal"], is_n)
            try:
                evs = _json.loads(r[3] or "[]")
                for ev in evs:
                    ev_s = str(ev).strip()
                    if ev_s and ev_s not in days[dt]["events"]:
                        days[dt]["events"].append(ev_s)
            except Exception:
                pass

        sorted_dates = sorted(days.keys(), reverse=True)
        return {
            "neis_code": nc,
            "dates": sorted_dates,
            "days": days,
            "max_fgr": max(1, max_fgr),
        }
    finally:
        conn.close()


def get_school_demand_heatmap(neis_code: str = "ALL", db_path: str | None = None) -> dict[str, Any]:
    return _load_school_demand_heatmap_cached(get_db_mtime(db_path), str(neis_code or "ALL"), db_path)


def _iso_week_start(ymd: str) -> str:
    """Return YYYYMMDD of the Monday starting the ISO week containing ymd."""
    from datetime import date, timedelta
    s = str(ymd or "").strip()
    if len(s) != 8 or not s.isdigit():
        return ""
    d = date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    mon = d - timedelta(days=d.weekday())
    return mon.strftime("%Y%m%d")


def _format_week_label(mon_ymd: str) -> str:
    from datetime import date, timedelta
    if len(mon_ymd) != 8 or not mon_ymd.isdigit():
        return mon_ymd
    mon = date(int(mon_ymd[:4]), int(mon_ymd[4:6]), int(mon_ymd[6:8]))
    sun = mon + timedelta(days=6)
    week_of_month = ((mon.day - 1) // 7) + 1
    return f"{mon.year}년 {mon.month}월 · {week_of_month}주차 ({mon.month:02d}.{mon.day:02d} ~ {sun.month:02d}.{sun.day:02d})"


def _format_month_label(ym: str) -> str:
    if len(ym) == 7 and ym[4] == "-":
        return f"{int(ym[:4])}년 {int(ym[5:7])}월"
    return ym


_T3_MEM_CACHE: dict[tuple[str, float], dict[str, Any]] = {}



# ---------------------------------------------------------------------------
# v2.9.0 Global Year × Month Period Selector & Parquet Partition Helpers
# ---------------------------------------------------------------------------

def get_manifest_mtime(data_dir: Path | str | None = None) -> float:
    """Return mtime of data/manifest.json (0.0 if absent)."""
    from data_access.parquet_store import DEFAULT_DATA_DIR, _manifest_path

    mp = _manifest_path(data_dir or DEFAULT_DATA_DIR)
    try:
        return float(mp.stat().st_mtime) if mp.exists() else 0.0
    except OSError:
        return 0.0


def _parquet_pair_mtime(
    selected_ym: str | None,
    data_dir: Path | str | None = None,
) -> tuple[float, float]:
    if not selected_ym:
        return (0.0, 0.0)
    from data_access.parquet_store import (
        DEFAULT_DATA_DIR,
        _meals_path,
        _schedules_path,
        normalize_year_month,
    )

    try:
        ym = normalize_year_month(selected_ym)
    except ValueError:
        return (0.0, 0.0)
    d = data_dir or DEFAULT_DATA_DIR
    m_p = _meals_path(ym, d)
    s_p = _schedules_path(ym, d)
    try:
        m_mt = float(m_p.stat().st_mtime) if m_p.exists() else 0.0
    except OSError:
        m_mt = 0.0
    try:
        s_mt = float(s_p.stat().st_mtime) if s_p.exists() else 0.0
    except OSError:
        s_mt = 0.0
    return (m_mt, s_mt)


def get_period_selector_meta(
    db_path: str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Build year/month selector options & per-month collection stats from manifest.json (with SQLite fallback)."""
    from data_access.parquet_store import DEFAULT_DATA_DIR, load_manifest

    d = data_dir or DEFAULT_DATA_DIR
    manifest = load_manifest(d)
    raw_parts = manifest.get("partitions") or {}
    m_list = sorted({str(m).strip() for m in (manifest.get("months") or []) if m and len(str(m).strip()) == 7})

    partitions: dict[str, dict[str, Any]] = {}
    source = "manifest"
    if m_list:
        for ym in m_list:
            rec = raw_parts.get(ym) or {}
            offices = rec.get("offices") or {}
            # Count unique valid NEIS education offices present in this month
            valid_offices = [
                k for k, v in offices.items()
                if str(k).strip().upper() not in ("", "UNK", "NONE")
                and (int((v or {}).get("meal_rows") or 0) > 0 or int((v or {}).get("sched_rows") or 0) > 0)
            ]
            off_cnt = len(valid_offices)
            partitions[ym] = {
                "meal_rows": int(rec.get("meal_rows") or 0),
                "meal_schools": int(rec.get("meal_schools") or 0),
                "sched_rows": int(rec.get("sched_rows") or 0),
                "sched_schools": int(rec.get("sched_schools") or 0),
                "offices_count": off_cnt,
                "is_complete": off_cnt >= 17,
                "updated_at": str(rec.get("updated_at") or ""),
                "source": "parquet",
            }
    else:
        source = "sqlite"
        conn = _open_readonly(db_path)
        try:
            ym_map: dict[str, dict[str, Any]] = {}
            for (ym, m_rows, m_sc, off_cnt) in conn.execute(
                """
                SELECT SUBSTR(meal_date, 1, 4) || '-' || SUBSTR(meal_date, 5, 2) AS ym,
                       COUNT(*),
                       COUNT(DISTINCT neis_code),
                       COUNT(DISTINCT NULLIF(TRIM(atpt_code), ''))
                FROM fact_meal_daily
                WHERE LENGTH(meal_date) >= 6
                GROUP BY ym
                """
            ).fetchall():
                if ym and len(str(ym)) == 7:
                    ym_map[str(ym)] = {
                        "meal_rows": int(m_rows or 0),
                        "meal_schools": int(m_sc or 0),
                        "sched_rows": 0,
                        "sched_schools": 0,
                        "offices_count": int(off_cnt or 0),
                        "is_complete": int(off_cnt or 0) >= 17,
                        "updated_at": "",
                        "source": "sqlite",
                    }
            for (ym, s_rows, s_sc, off_cnt) in conn.execute(
                """
                SELECT SUBSTR(aa_ymd, 1, 4) || '-' || SUBSTR(aa_ymd, 5, 2) AS ym,
                       COUNT(*),
                       COUNT(DISTINCT neis_code),
                       COUNT(DISTINCT NULLIF(TRIM(atpt_code), ''))
                FROM fact_schedule_daily
                WHERE LENGTH(aa_ymd) >= 6
                GROUP BY ym
                """
            ).fetchall():
                if ym and len(str(ym)) == 7:
                    rec = ym_map.setdefault(
                        str(ym),
                        {
                            "meal_rows": 0,
                            "meal_schools": 0,
                            "sched_rows": 0,
                            "sched_schools": 0,
                            "offices_count": 0,
                            "is_complete": False,
                            "updated_at": "",
                            "source": "sqlite",
                        },
                    )
                    rec["sched_rows"] = int(s_rows or 0)
                    rec["sched_schools"] = int(s_sc or 0)
                    rec["offices_count"] = max(int(rec["offices_count"]), int(off_cnt or 0))
                    rec["is_complete"] = rec["offices_count"] >= 17
            m_list = sorted(ym_map.keys())
            partitions = {k: ym_map[k] for k in m_list}
        finally:
            conn.close()

    months_by_year: dict[str, list[str]] = {}
    for ym in m_list:
        yr = ym[:4]
        months_by_year.setdefault(yr, []).append(ym)
    years = sorted(months_by_year.keys())
    if "2025-12" in m_list:
        default_ym = "2025-12"
    elif m_list:
        default_ym = m_list[-1]
    else:
        default_ym = "2025-12"

    return {
        "months": m_list,
        "years": years,
        "months_by_year": months_by_year,
        "partitions": partitions,
        "default_ym": default_ym,
        "source": source,
    }


def _load_meals_rows_for_period(
    selected_ym: str | None,
    columns: list[str],
    db_path: str | None = None,
    data_dir: Path | str | None = None,
) -> tuple[list[tuple[Any, ...]], str]:
    """Read meal rows from monthly Parquet if available & valid, else fall back to SQLite."""
    from data_access.parquet_store import DEFAULT_DATA_DIR, _meals_path, normalize_year_month, read_meals_month

    ym_norm: str | None = None
    if selected_ym:
        try:
            ym_norm = normalize_year_month(selected_ym)
        except ValueError:
            ym_norm = None

    if ym_norm:
        mp = _meals_path(ym_norm, data_dir or DEFAULT_DATA_DIR)
        if mp.exists():
            try:
                df = read_meals_month(ym_norm, data_dir=data_dir or DEFAULT_DATA_DIR, columns=columns)
                if not df.empty:
                    # Keep deterministic order for Tab 4 pagination when meal_date is requested
                    if "meal_date" in df.columns and "neis_code" in df.columns and "meal_code" in df.columns:
                        df = df.sort_values(
                            by=["meal_date", "neis_code", "meal_code"],
                            ascending=[False, True, True],
                            kind="mergesort",
                        )
                    rows = list(df[columns].itertuples(index=False, name=None))
                    return rows, "parquet"
                return [], "parquet"
            except Exception:
                # Corrupt/unreadable Parquet: seamless fallback to SQLite
                pass

    conn = _open_readonly(db_path)
    try:
        meal_cols = _get_table_columns(conn, "fact_meal_daily")
        exprs = [c if c in meal_cols else f"NULL AS {c}" for c in columns]
        params: tuple[Any, ...] = ()
        where_sql = ""
        if ym_norm:
            ym_prefix = ym_norm.replace("-", "")
            where_sql = "WHERE meal_date LIKE ?"
            params = (f"{ym_prefix}%",)
        order_sql = ""
        if "meal_date" in columns and "neis_code" in columns and "meal_code" in columns:
            order_sql = "ORDER BY meal_date DESC, neis_code ASC, meal_code ASC"
        sql = f"SELECT {', '.join(exprs)} FROM fact_meal_daily {where_sql} {order_sql}"
        rows = [tuple(r) for r in conn.execute(sql, params).fetchall()]
        return rows, "sqlite"
    finally:
        conn.close()


def _load_schedule_rows_for_period(
    selected_ym: str | None,
    columns: list[str],
    db_path: str | None = None,
    data_dir: Path | str | None = None,
) -> tuple[list[tuple[Any, ...]], str]:
    """Read schedule rows from monthly Parquet if available & valid, else fall back to SQLite."""
    from data_access.parquet_store import DEFAULT_DATA_DIR, _schedules_path, normalize_year_month, read_schedules_month

    ym_norm: str | None = None
    if selected_ym:
        try:
            ym_norm = normalize_year_month(selected_ym)
        except ValueError:
            ym_norm = None

    if ym_norm:
        sp = _schedules_path(ym_norm, data_dir or DEFAULT_DATA_DIR)
        if sp.exists():
            try:
                df = read_schedules_month(ym_norm, data_dir=data_dir or DEFAULT_DATA_DIR, columns=columns)
                if not df.empty:
                    rows = list(df[columns].itertuples(index=False, name=None))
                    return rows, "parquet"
                return [], "parquet"
            except Exception:
                # Corrupt/unreadable Parquet: seamless fallback to SQLite
                pass

    conn = _open_readonly(db_path)
    try:
        sched_cols = _get_table_columns(conn, "fact_schedule_daily")
        exprs = [c if c in sched_cols else f"NULL AS {c}" for c in columns]
        params: tuple[Any, ...] = ()
        where_sql = ""
        if ym_norm:
            ym_prefix = ym_norm.replace("-", "")
            where_sql = "WHERE aa_ymd LIKE ?"
            params = (f"{ym_prefix}%",)
        sql = f"SELECT {', '.join(exprs)} FROM fact_schedule_daily {where_sql}"
        rows = [tuple(r) for r in conn.execute(sql, params).fetchall()]
        return rows, "sqlite"
    finally:
        conn.close()


def _get_t3_snapshot(
    db_path: str | None = None,
    selected_ym: str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    manifest_mtime = get_manifest_mtime(data_dir)
    mtime = get_db_mtime(db_path)
    ym_key = str(selected_ym or "").strip()
    dd_key = str(data_dir or "")
    return _load_t3_snapshot_cached(manifest_mtime, mtime, ym_key, db_path, dd_key or None)


@_cache_data(ttl=600, max_entries=8)
def _load_t3_snapshot_cached(
    manifest_mtime: float,
    db_mtime: float,
    selected_ym: str = "",
    db_path: str | None = None,
    data_dir: str | None = None,
) -> dict[str, Any]:
    """Single-pass cached snapshot of all Tab 3 data per (manifest_mtime, db_mtime, selected_ym).

    Switching any of the 18 office chips, weeks/months, or sort options reads
    directly from this in-memory snapshot with ZERO SQL queries.
    """
    import json as _json

    ym_val = str(selected_ym or "").strip() or None
    cache_key = (str(db_path or ""), str(data_dir or ""), float(manifest_mtime), float(db_mtime), ym_val or "")
    cached_mem = _T3_MEM_CACHE.get(cache_key)
    if cached_mem is not None:
        return cached_mem

    conn = _open_readonly(db_path)
    try:
        # 1. Load dim_school_bridge ONCE
        school_rows = conn.execute(
            """
            SELECT schoolinfo_code, atpt_code, ju_org_nm, region_patched, sd_schul_code,
                   school_name, school_level_code, meal_mode, is_meal_target
            FROM dim_school_bridge
            """
        ).fetchall()

        neis_to_school: dict[str, tuple[str, str, str, str]] = {}  # nc -> (off_c, off_short, school_name, level)
        # Per-office school stats accumulator (including "ALL")
        off_stats: dict[str, dict[str, Any]] = {}
        reg_stats: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
        neis_to_sigungu: dict[str, tuple[str, str]] = {}  # nc -> (off_c, sigungu)

        def _ensure_off(code: str) -> dict[str, Any]:
            st = off_stats.get(code)
            if st is None:
                st = {
                    "total_schools": 0,
                    "elem_count": 0,
                    "mid_count": 0,
                    "high_count": 0,
                    "direct_count": 0,
                    "consign_count": 0,
                    "neis_schools": 0,
                    "normal_days": 0,
                    "off_days": 0,
                    "meal_rows_total": 0,
                }
                off_stats[code] = st
                reg_stats[code] = {}
            return st

        _ensure_off("ALL")
        seen_neis_per_office: dict[str, set[str]] = {"ALL": set()}

        for r in school_rows:
            off_c = resolve_office_code(r[1], r[2], r[3])
            nc = str(r[4] or "").strip()
            sg = extract_sigungu_label(r[3])
            _, off_short = EDU_OFFICE_NAMES.get(off_c, (off_c, off_c or "-"))
            s_name = str(r[5] or "")
            lv = str(r[6] or "")
            mm = str(r[7] or "")
            is_target = int(r[8] or 0) == 1
            is_direct = is_target and ("직영" in mm)
            is_consign = is_target and ("위탁" in mm)

            for bucket_key in ("ALL", off_c):
                st = _ensure_off(bucket_key)
                st["total_schools"] += 1
                if lv == "02":
                    st["elem_count"] += 1
                elif lv == "03":
                    st["mid_count"] += 1
                elif lv == "04":
                    st["high_count"] += 1
                if is_direct:
                    st["direct_count"] += 1
                elif is_consign:
                    st["consign_count"] += 1

                rm = reg_stats[bucket_key]
                rk = (off_c, sg)
                rb = rm.get(rk)
                if rb is None:
                    rb = {
                        "atpt_code": off_c,
                        "office_short": off_short,
                        "sigungu": sg,
                        "total": 0,
                        "direct": 0,
                        "consign": 0,
                        "neis_synced": 0,
                        "normal_days": 0,
                        "off_days": 0,
                    }
                    rm[rk] = rb
                rb["total"] += 1
                if is_direct:
                    rb["direct"] += 1
                elif is_consign:
                    rb["consign"] += 1

            if nc:
                neis_to_school[nc] = (off_c, off_short, s_name, lv)
                neis_to_sigungu[nc] = (off_c, sg)
                seen_neis_per_office.setdefault(off_c, set())

        # 2. Single-pass scan of fact_meal_daily
        week_memo: dict[str, str] = {}
        week_stats_by_off: dict[str, dict[str, list[int]]] = {"ALL": {}}
        month_stats_by_off: dict[str, dict[str, list[int]]] = {"ALL": {}}
        meal_count_by_neis: dict[str, int] = {}
        # Temporary school sets for calendar cell distinct counts
        cal_meal_sets: dict[str, dict[tuple[str, str], list[Any]]] = {"ALL": {}}

        t3_meal_rows, t3_meal_src = _load_meals_rows_for_period(
            ym_val, ["neis_code", "meal_date", "meal_code"], db_path=db_path, data_dir=data_dir
        )
        for r in t3_meal_rows:
            nc = str(r[0] or "").strip()
            dt = str(r[1] or "").strip()
            mc = str(r[2] or "").strip()
            meal_count_by_neis[nc] = meal_count_by_neis.get(nc, 0) + 1

            sc_meta = neis_to_school.get(nc)
            off_c = sc_meta[0] if sc_meta else ""
            lv = sc_meta[3] if sc_meta else ""

            valid_dt = (len(dt) == 8 and dt.isdigit())
            wk = ""
            ym = ""
            if valid_dt:
                wk = week_memo.get(dt)
                if wk is None:
                    wk = _iso_week_start(dt)
                    week_memo[dt] = wk
                ym = f"{dt[:4]}-{dt[4:6]}"

            for bk in ("ALL", off_c) if off_c else ("ALL",):
                if valid_dt:
                    ws = week_stats_by_off.setdefault(bk, {})
                    wb = ws.get(wk)
                    if wb is None:
                        ws[wk] = [1, 0]
                    else:
                        wb[0] += 1
                    ms = month_stats_by_off.setdefault(bk, {})
                    mb = ms.get(ym)
                    if mb is None:
                        ms[ym] = [1, 0]
                    else:
                        mb[0] += 1
                if sc_meta and valid_dt:
                    cm = cal_meal_sets.setdefault(bk, {})
                    targets = (lv, "ALL") if lv in ("02", "03", "04") else ("ALL",)
                    for tlv in targets:
                        ck = (dt, tlv)
                        cell = cm.get(ck)
                        if cell is None:
                            cell = [set(), False, False, False]
                            cm[ck] = cell
                        cell[0].add(nc)
                        if mc == "1":
                            cell[1] = True
                        elif mc == "2":
                            cell[2] = True
                        elif mc == "3":
                            cell[3] = True

        # 3. Single-pass scan of fact_schedule_daily
        sched_by_neis: dict[str, list[int]] = {}
        cal_sched_by_off: dict[str, dict[tuple[str, str], list[int]]] = {"ALL": {}}
        events_seen_by_off: dict[str, set[tuple[str, str, str]]] = {"ALL": set()}
        events_by_off_ymd: dict[str, dict[str, list[dict[str, Any]]]] = {"ALL": {}}

        t3_sched_rows, t3_sched_src = _load_schedule_rows_for_period(
            ym_val, ["neis_code", "aa_ymd", "is_normal_school_day", "event_names_json"], db_path=db_path, data_dir=data_dir
        )
        for r in t3_sched_rows:
            nc = str(r[0] or "").strip()
            dt = str(r[1] or "").strip()
            is_n = int(r[2]) if r[2] is not None else 1
            ev_raw = r[3]

            sb = sched_by_neis.get(nc)
            if sb is None:
                sb = [0, 0]
                sched_by_neis[nc] = sb
            if is_n == 1:
                sb[0] += 1
            else:
                sb[1] += 1

            sc_meta = neis_to_school.get(nc)
            off_c = sc_meta[0] if sc_meta else ""
            off_short = sc_meta[1] if sc_meta else ""
            s_name = sc_meta[2] if sc_meta else ""
            lv = sc_meta[3] if sc_meta else ""

            valid_dt = (len(dt) == 8 and dt.isdigit())
            wk = ""
            ym = ""
            if valid_dt:
                wk = week_memo.get(dt)
                if wk is None:
                    wk = _iso_week_start(dt)
                    week_memo[dt] = wk
                ym = f"{dt[:4]}-{dt[4:6]}"

            evs_parsed: list[str] = []
            if ev_raw and isinstance(ev_raw, str) and ev_raw != "[]":
                try:
                    raw_list = _json.loads(ev_raw)
                    for ev in raw_list:
                        ev_s = str(ev).strip()
                        if ev_s:
                            evs_parsed.append(ev_s)
                except Exception:
                    pass

            for bk in ("ALL", off_c) if off_c else ("ALL",):
                if valid_dt:
                    ws = week_stats_by_off.setdefault(bk, {})
                    wb = ws.get(wk)
                    if wb is None:
                        ws[wk] = [0, 1]
                    else:
                        wb[1] += 1
                    ms = month_stats_by_off.setdefault(bk, {})
                    mb = ms.get(ym)
                    if mb is None:
                        ms[ym] = [0, 1]
                    else:
                        mb[1] += 1
                if sc_meta and valid_dt:
                    cs = cal_sched_by_off.setdefault(bk, {})
                    targets = (lv, "ALL") if lv in ("02", "03", "04") else ("ALL",)
                    for tlv in targets:
                        ck = (dt, tlv)
                        cb = cs.get(ck)
                        if cb is None:
                            cb = [0, 0]
                            cs[ck] = cb
                        if is_n == 1:
                            cb[0] += 1
                        else:
                            cb[1] += 1
                    if evs_parsed:
                        eseen = events_seen_by_off.setdefault(bk, set())
                        ebym = events_by_off_ymd.setdefault(bk, {})
                        for ev_s in evs_parsed:
                            sig = (dt, s_name, ev_s)
                            if sig not in eseen:
                                eseen.add(sig)
                                ebym.setdefault(dt, []).append(
                                    {
                                        "date": dt,
                                        "school_name": s_name,
                                        "office_short": off_short,
                                        "event_name": ev_s,
                                        "is_normal": is_n,
                                    }
                                )

        # 4. Roll up synced NEIS school counts & schedule totals into KPI/region dicts
        synced_neis = set(meal_count_by_neis.keys()) | set(sched_by_neis.keys())
        for nc in synced_neis:
            ns_pair = neis_to_sigungu.get(nc)
            if ns_pair is None:
                continue
            off_c, sg = ns_pair
            nd, od = sched_by_neis.get(nc, (0, 0))
            m_cnt = meal_count_by_neis.get(nc, 0)
            for bk in ("ALL", off_c):
                st = off_stats[bk]
                st["neis_schools"] += 1
                st["normal_days"] += nd
                st["off_days"] += od
                st["meal_rows_total"] += m_cnt
                rb = reg_stats[bk].get((off_c, sg))
                if rb is not None:
                    rb["neis_synced"] += 1
                    rb["normal_days"] += nd
                    rb["off_days"] += od

        # Finalize KPIs & region base lists per office
        kpis_by_off: dict[str, dict[str, Any]] = {}
        regions_by_off: dict[str, list[dict[str, Any]]] = {}
        for bk, st in off_stats.items():
            ts = st["total_schools"]
            dc = st["direct_count"]
            cc = st["consign_count"]
            ns = st["neis_schools"]
            kpis_by_off[bk] = {
                "total_schools": ts,
                "elem_count": st["elem_count"],
                "mid_count": st["mid_count"],
                "high_count": st["high_count"],
                "direct_count": dc,
                "consign_count": cc,
                "other_count": max(0, ts - dc - cc),
                "direct_pct": round(dc * 100.0 / ts, 1) if ts > 0 else 0.0,
                "consign_pct": round(cc * 100.0 / ts, 1) if ts > 0 else 0.0,
                "neis_schools": ns,
                "pending_schools": max(0, ts - ns),
                "neis_pct": round(ns * 100.0 / ts, 2) if ts > 0 else 0.0,
                "normal_days": st["normal_days"],
                "off_days": st["off_days"],
                "meal_rows_total": st["meal_rows_total"],
            }
            rlist = []
            for rb in reg_stats[bk].values():
                t = max(1, rb["total"])
                rb["direct_pct"] = round(rb["direct"] * 100.0 / t, 1)
                rb["consign_pct"] = round(rb["consign"] * 100.0 / t, 1)
                rb["collect_rate"] = round(rb["neis_synced"] * 100.0 / t, 2)
                rlist.append(rb)
            regions_by_off[bk] = rlist

        # Finalize compact calendar meal tuples (discard sets to free RAM)
        cal_meals_compact: dict[str, dict[tuple[str, str], tuple[int, bool, bool, bool]]] = {}
        for bk, cm in cal_meal_sets.items():
            cal_meals_compact[bk] = {
                ck: (len(cell[0]), cell[1], cell[2], cell[3])
                for ck, cell in cm.items()
            }

        # Finalize periods per office
        periods_by_off: dict[str, dict[str, Any]] = {}
        for bk in off_stats.keys():
            ws = week_stats_by_off.get(bk, {})
            ms = month_stats_by_off.get(bk, {})
            default_week = (
                max(ws.keys(), key=lambda k: (ws[k][0], ws[k][1], k)) if ws else ""
            )
            default_month = (
                max(ms.keys(), key=lambda k: (ms[k][0], ms[k][1], k)) if ms else ""
            )
            periods_by_off[bk] = {
                "weeks": sorted(ws.keys()),
                "week_stats": ws,
                "default_week": default_week,
                "months": sorted(ms.keys()),
                "month_stats": ms,
                "default_month": default_month,
            }

        snapshot = {
            "kpis_by_off": kpis_by_off,
            "regions_by_off": regions_by_off,
            "periods_by_off": periods_by_off,
            "cal_meals": cal_meals_compact,
            "cal_sched": cal_sched_by_off,
            "events_by_off_ymd": events_by_off_ymd,
            "selected_ym": ym_val or "",
            "meal_source": t3_meal_src,
            "sched_source": t3_sched_src,
        }
        # Keep at most 2 snapshots in fallback memory cache
        if len(_T3_MEM_CACHE) >= 2:
            _T3_MEM_CACHE.clear()
        _T3_MEM_CACHE[cache_key] = snapshot
        return snapshot
    finally:
        conn.close()


def get_t3_available_periods(
    office: str = "ALL",
    db_path: str | None = None,
    selected_ym: str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    snap = _get_t3_snapshot(db_path, selected_ym=selected_ym, data_dir=data_dir)
    off = str(office or "ALL").strip()
    p = snap["periods_by_off"].get(off)
    if p is None:
        return {
            "weeks": [],
            "week_stats": {},
            "default_week": "",
            "months": [],
            "month_stats": {},
            "default_month": "",
        }
    return p


def _build_t3_bundle_from_snapshot(
    snap: dict[str, Any],
    office: str = "ALL",
    period_mode: str = "week",
    anchor_date: str | None = None,
    sort_by: str = "collect_rate",
) -> dict[str, Any]:
    import calendar
    from datetime import date, timedelta

    off = str(office or "ALL").strip()
    pmode = "month" if str(period_mode or "week") == "month" else "week"

    kpis = snap["kpis_by_off"].get(off) or {
        "total_schools": 0,
        "elem_count": 0,
        "mid_count": 0,
        "high_count": 0,
        "direct_count": 0,
        "consign_count": 0,
        "other_count": 0,
        "direct_pct": 0.0,
        "consign_pct": 0.0,
        "neis_schools": 0,
        "pending_schools": 0,
        "neis_pct": 0.0,
        "normal_days": 0,
        "off_days": 0,
        "meal_rows_total": 0,
    }
    regions = list(snap["regions_by_off"].get(off) or [])
    if sort_by == "school_count":
        regions.sort(key=lambda x: (-x["total"], -x["neis_synced"], x["sigungu"]))
    elif sort_by == "direct_pct":
        regions.sort(key=lambda x: (-x["direct_pct"], -x["total"], x["sigungu"]))
    else:
        regions.sort(key=lambda x: (-x["collect_rate"], -x["neis_synced"], -x["total"], x["sigungu"]))

    anc = str(anchor_date or "").strip()
    if pmode == "month":
        if len(anc) == 7 and anc[4] == "-":
            yr, mo = int(anc[:4]), int(anc[5:7])
        elif len(anc) == 8 and anc.isdigit():
            yr, mo = int(anc[:4]), int(anc[4:6])
        else:
            today = date.today()
            yr, mo = today.year, today.month
        last_day = calendar.monthrange(yr, mo)[1]
        start_d = date(yr, mo, 1)
        end_d = date(yr, mo, last_day)
        period_key = f"{yr:04d}-{mo:02d}"
        period_label = _format_month_label(period_key)
    else:
        if len(anc) == 8 and anc.isdigit():
            d0 = date(int(anc[:4]), int(anc[4:6]), int(anc[6:8]))
        else:
            d0 = date.today()
        start_d = d0 - timedelta(days=d0.weekday())
        end_d = start_d + timedelta(days=6)
        period_key = start_d.strftime("%Y%m%d")
        period_label = _format_week_label(period_key)

    cm = snap["cal_meals"].get(off) or {}
    cs = snap["cal_sched"].get(off) or {}
    ev_map = snap["events_by_off_ymd"].get(off) or {}

    def _cell_info(dt: str, lv: str, is_weekend: bool) -> dict[str, Any]:
        m = cm.get((dt, lv))
        sc = cs.get((dt, lv))
        if m and m[0] > 0:
            return {"status": "normal", "school_cnt": m[0], "b": m[1], "l": m[2], "d": m[3]}
        if sc and sc[1] > 0 and sc[0] == 0:
            return {"status": "off", "school_cnt": sc[1], "b": False, "l": False, "d": False}
        if is_weekend:
            return {"status": "weekend", "school_cnt": 0, "b": False, "l": False, "d": False}
        if sc and sc[0] > 0:
            return {"status": "normal_no_meal", "school_cnt": sc[0], "b": False, "l": False, "d": False}
        return {"status": "missing", "school_cnt": 0, "b": False, "l": False, "d": False}

    n_days = (end_d - start_d).days + 1
    calendar_days: list[dict[str, Any]] = []
    events_list: list[dict[str, Any]] = []
    for i in range(n_days):
        d_obj = start_d + timedelta(days=i)
        dt = d_obj.strftime("%Y%m%d")
        is_wk = d_obj.weekday() >= 5
        calendar_days.append(
            {
                "date": dt,
                "month": d_obj.month,
                "day": d_obj.day,
                "weekday": d_obj.weekday(),
                "is_weekend": is_wk,
                "levels": {
                    "02": _cell_info(dt, "02", is_wk),
                    "03": _cell_info(dt, "03", is_wk),
                    "04": _cell_info(dt, "04", is_wk),
                    "ALL": _cell_info(dt, "ALL", is_wk),
                },
            }
        )
        day_evs = ev_map.get(dt)
        if day_evs:
            events_list.extend(day_evs)

    return {
        "office": off,
        "period_mode": pmode,
        "period_key": period_key,
        "period_label": period_label,
        "start_date": start_d.strftime("%Y%m%d"),
        "end_date": end_d.strftime("%Y%m%d"),
        "kpis": dict(kpis),
        "regions": regions,
        "calendar_days": calendar_days,
        "events": events_list,
    }


def get_t3_mockup_bundle(
    office: str = "ALL",
    period_mode: str = "week",
    anchor_date: str | None = None,
    sort_by: str = "collect_rate",
    db_path: str | None = None,
    selected_ym: str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    snap = _get_t3_snapshot(db_path, selected_ym=selected_ym, data_dir=data_dir)
    return _build_t3_bundle_from_snapshot(
        snap,
        office=str(office or "ALL"),
        period_mode=str(period_mode or "week"),
        anchor_date=anchor_date,
        sort_by=str(sort_by or "collect_rate"),
    )


# ---------------------------------------------------------------------------
# v2.6.0 Tab 4 (식단·원가 분석) — 4.webp Exact Real-DB Queries & Fast Origin Cache
# ---------------------------------------------------------------------------

def _pct_share(part: int | float, total: int | float) -> float:
    if not total or total <= 0:
        return 0.0
    return round(float(part) * 100.0 / float(total), 1)


@_cache_by_db_mtime(ttl=300)
def get_t4_settlement_bundle(db_path: str | None = None) -> dict[str, Any]:
    """Tab 4 Top-Left & National Avg: Layer A 2025 refined settlement by level (G1/G5 guarded)."""
    conn = _open_readonly(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                d.school_level_code,
                d.student_count,
                a.edu_office_amt,
                a.local_gov_amt,
                a.parent_amt,
                a.other_amt,
                a.total_amt_clean
            FROM dim_school_bridge d
            JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            WHERE d.is_meal_target = 1
              AND a.excluded_flag = 0
              AND a.total_amt_clean IS NOT NULL
              AND a.total_amt_clean <= ?
            """,
            (G1_HARD_LIMIT_THOUSAND_KRW,),
        ).fetchall()

        target_order = [("02", "초등학교"), ("03", "중학교"), ("04", "고등학교")]
        buckets: dict[str, dict[str, Any]] = {
            code: {
                "level_code": code,
                "level_label": label,
                "school_count": 0,
                "students": 0,
                "students_with_amt_thousand": 0,
                "edu_thousand": 0,
                "local_thousand": 0,
                "parent_thousand": 0,
                "other_thousand": 0,
                "total_thousand": 0,
            }
            for code, label in target_order
        }
        other_schools_bucket: dict[str, Any] = {
            "level_code": "OTHER",
            "level_label": "기타",
            "school_count": 0,
            "students": 0,
            "students_with_amt_thousand": 0,
            "edu_thousand": 0,
            "local_thousand": 0,
            "parent_thousand": 0,
            "other_thousand": 0,
            "total_thousand": 0,
        }

        tot_schools = 0
        tot_students = 0
        tot_students_amt_th = 0
        tot_edu = 0
        tot_local = 0
        tot_parent = 0
        tot_other = 0
        tot_clean = 0

        for r in rows:
            lc = str(r["school_level_code"] or "").strip()
            b = buckets.get(lc, other_schools_bucket)
            st_cnt = int(r["student_count"] or 0)
            edu = int(r["edu_office_amt"] or 0)
            loc = int(r["local_gov_amt"] or 0)
            par = int(r["parent_amt"] or 0)
            oth = int(r["other_amt"] or 0)
            tot = int(r["total_amt_clean"] or 0)

            b["school_count"] += 1
            b["edu_thousand"] += edu
            b["local_thousand"] += loc
            b["parent_thousand"] += par
            b["other_thousand"] += oth
            b["total_thousand"] += tot
            if st_cnt > 0:
                b["students"] += st_cnt
                b["students_with_amt_thousand"] += tot

            tot_schools += 1
            tot_edu += edu
            tot_local += loc
            tot_parent += par
            tot_other += oth
            tot_clean += tot
            if st_cnt > 0:
                tot_students += st_cnt
                tot_students_amt_th += tot

        def _finalize(b: dict[str, Any]) -> dict[str, Any]:
            t_amt = b["total_thousand"]
            fund_sum = b["edu_thousand"] + b["local_thousand"] + b["parent_thousand"] + b["other_thousand"]
            denom = fund_sum if fund_sum > 0 else t_amt
            st_cnt = b["students"]
            return {
                "level_code": b["level_code"],
                "level_label": b["level_label"],
                "school_count": b["school_count"],
                "students": st_cnt,
                "edu_thousand": b["edu_thousand"],
                "local_thousand": b["local_thousand"],
                "parent_thousand": b["parent_thousand"],
                "other_thousand": b["other_thousand"],
                "total_thousand": t_amt,
                "edu_pct": _pct_share(b["edu_thousand"], denom),
                "local_pct": _pct_share(b["local_thousand"], denom),
                "parent_pct": _pct_share(b["parent_thousand"], denom),
                "other_pct": _pct_share(b["other_thousand"], denom),
                "per_student_krw": round(b["students_with_amt_thousand"] * 1000.0 / st_cnt) if st_cnt > 0 else 0,
            }

        levels = [_finalize(buckets[code]) for code, _ in target_order]
        # Only include OTHER bucket if there are genuinely other rows (keeps clean 4-row table when only 초/중/고)
        if other_schools_bucket["school_count"] > 0:
            levels.append(_finalize(other_schools_bucket))

        fund_sum_all = tot_edu + tot_local + tot_parent + tot_other
        denom_all = fund_sum_all if fund_sum_all > 0 else tot_clean
        nat_avg_krw = round(tot_students_amt_th * 1000.0 / tot_students) if tot_students > 0 else 0

        totals = {
            "level_code": "ALL",
            "level_label": "합계 / 평균",
            "school_count": tot_schools,
            "students": tot_students,
            "edu_thousand": tot_edu,
            "local_thousand": tot_local,
            "parent_thousand": tot_parent,
            "other_thousand": tot_other,
            "total_thousand": tot_clean,
            "edu_pct": _pct_share(tot_edu, denom_all),
            "local_pct": _pct_share(tot_local, denom_all),
            "parent_pct": _pct_share(tot_parent, denom_all),
            "other_pct": _pct_share(tot_other, denom_all),
            "per_student_krw": nat_avg_krw,
        }

        return {
            "total_schools": tot_schools,
            "total_students": tot_students,
            "edu_thousand": tot_edu,
            "local_thousand": tot_local,
            "parent_thousand": tot_parent,
            "other_thousand": tot_other,
            "total_thousand": tot_clean,
            "total_trillion": tot_clean / 1_000_000_000.0,
            "edu_pct": totals["edu_pct"],
            "local_pct": totals["local_pct"],
            "parent_pct": totals["parent_pct"],
            "other_pct": totals["other_pct"],
            "levels": levels,
            "totals": totals,
            "national_avg_per_student_krw": nat_avg_krw,
        }
    finally:
        conn.close()


@_cache_data(ttl=300, max_entries=8)
def _load_t4_meal_origin_index_cached(
    manifest_mtime: float,
    db_mtime: float,
    selected_ym: str = "",
    db_path: str | None = None,
    data_dir: str | None = None,
) -> dict[str, Any]:
    """Fast single-pass cached index of meal origin rows per (manifest_mtime, db_mtime, selected_ym)."""
    _ = (manifest_mtime, db_mtime)
    ym_val = str(selected_ym or "").strip() or None
    conn = _open_readonly(db_path)
    try:
        bridge_rows = conn.execute(
            """
            SELECT sd_schul_code, school_name, school_level_code, school_level_name
            FROM dim_school_bridge
            WHERE sd_schul_code IS NOT NULL AND TRIM(sd_schul_code) != ''
            """
        ).fetchall()
        school_meta: dict[str, tuple[str, str, str]] = {}
        for br in bridge_rows:
            code = str(br[0]).strip()
            nm = str(br[1] or code)
            lc = str(br[2] or "").strip()
            ln = LEVEL_LABELS.get(lc, str(br[3] or lc or "기타"))
            school_meta[code] = (nm, lc, ln)
    finally:
        conn.close()

    t4_cols = [
        "neis_code",
        "meal_date",
        "meal_code",
        "menu_clean",
        "orplc_clean",
        "orplc_raw",
        "orplc_quality_flag",
        "cal_kcal",
        "mlsv_fgr",
    ]
    cur, data_src = _load_meals_rows_for_period(ym_val, t4_cols, db_path=db_path, data_dir=data_dir)
    try:

        orplc_memo: dict[str, str] = {}
        counts = {"국내산": 0, "혼합": 0, "수입산": 0, "미표기": 0}
        template_count = 0
        # Store compact tuples for minimal memory & fast filtering:
        # (neis_code, school_name, level_code, level_label, meal_date, meal_code,
        #  menu_clean, orplc_text, origin_comp, orplc_flag, cal_kcal, mlsv_fgr, search_blob)
        items: list[tuple[Any, ...]] = []
        classify = classify_origin_composition

        for row in cur:
            neis_code = str(row[0] or "").strip()
            meal_date = str(row[1] or "").strip()
            meal_code = str(row[2] or "").strip()
            menu_clean = "" if (row[3] is None or row[3] != row[3]) else str(row[3]).strip()
            orplc_clean = "" if (row[4] is None or row[4] != row[4]) else str(row[4]).strip()
            orplc_raw = "" if (row[5] is None or row[5] != row[5]) else str(row[5]).strip()
            orplc_text = orplc_clean or orplc_raw
            orplc_flag = "" if (row[6] is None or row[6] != row[6]) else str(row[6]).strip()
            cal_kcal = None if (row[7] is None or row[7] != row[7]) else row[7]
            mlsv_fgr = None if (row[8] is None or row[8] != row[8]) else row[8]

            comp = orplc_memo.get(orplc_text)
            if comp is None:
                comp = classify(orplc_text)
                orplc_memo[orplc_text] = comp

            counts[comp] = counts.get(comp, 0) + 1
            if orplc_flag == "all_domestic_template":
                template_count += 1

            meta = school_meta.get(neis_code)
            if meta is not None:
                s_name, l_code, l_label = meta
            else:
                s_name = _resolve_neis_display_name(neis_code, {})
                l_code, l_label = "", "기타"

            search_blob = f"{s_name} {neis_code} {menu_clean} {orplc_text}".lower()
            items.append(
                (
                    neis_code,
                    s_name,
                    l_code,
                    l_label,
                    meal_date,
                    meal_code,
                    menu_clean,
                    orplc_text,
                    comp,
                    orplc_flag,
                    cal_kcal,
                    mlsv_fgr,
                    search_blob,
                )
            )

        total = len(items)
        summary = {
            "total_count": total,
            "domestic_count": counts["국내산"],
            "mixed_count": counts["혼합"],
            "import_count": counts["수입산"],
            "missing_count": counts["미표기"],
            "domestic_pct": _pct_share(counts["국내산"], total),
            "mixed_pct": _pct_share(counts["혼합"], total),
            "import_pct": _pct_share(counts["수입산"], total),
            "missing_pct": _pct_share(counts["미표기"], total),
            "all_domestic_template_count": template_count,
            "selected_ym": ym_val or "",
            "source": data_src,
        }
        return {"summary": summary, "items": items}
    finally:
        pass


def get_t4_origin_summary(
    db_path: str | None = None,
    selected_ym: str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Tab 4 Bottom KPI summary: ORPLC_INFO origin composition counts & shares."""
    idx = _load_t4_meal_origin_index_cached(
        get_manifest_mtime(data_dir),
        get_db_mtime(db_path),
        str(selected_ym or "").strip(),
        db_path,
        str(data_dir or "") or None,
    )
    return dict(idx["summary"])


def query_t4_meal_origin_page(
    origin_filter: str = "ALL",
    level_filter: str = "ALL",
    keyword: str = "",
    page: int = 1,
    page_size: int = 15,
    db_path: str | None = None,
    selected_ym: str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Fast filtered & paginated slice from cached meal origin index."""
    idx = _load_t4_meal_origin_index_cached(
        get_manifest_mtime(data_dir),
        get_db_mtime(db_path),
        str(selected_ym or "").strip(),
        db_path,
        str(data_dir or "") or None,
    )
    items: list[tuple[Any, ...]] = idx["items"]
    o_flt = str(origin_filter or "ALL").strip()
    l_flt = str(level_filter or "ALL").strip()
    kw = str(keyword or "").strip().lower()

    if o_flt == "ALL" and l_flt == "ALL" and not kw:
        filtered = items
    else:
        filtered = [
            it
            for it in items
            if (o_flt == "ALL" or it[8] == o_flt)
            and (l_flt == "ALL" or it[2] == l_flt)
            and (not kw or kw in it[12])
        ]

    total_filtered = len(filtered)
    p_size = max(1, int(page_size or 15))
    total_pages = max(1, (total_filtered + p_size - 1) // p_size)
    cur_page = min(max(1, int(page or 1)), total_pages)
    start = (cur_page - 1) * p_size
    end = start + p_size

    page_rows = [
        {
            "neis_code": it[0],
            "school_name": it[1],
            "level_code": it[2],
            "level_label": it[3],
            "meal_date": it[4],
            "meal_code": it[5],
            "menu_clean": it[6],
            "orplc_text": it[7],
            "origin_composition": it[8],
            "orplc_quality_flag": it[9],
            "cal_kcal": it[10],
            "mlsv_fgr": it[11],
        }
        for it in filtered[start:end]
    ]

    return {
        "summary": idx["summary"],
        "total_filtered": total_filtered,
        "page": cur_page,
        "page_size": p_size,
        "total_pages": total_pages,
        "rows": page_rows,
    }


# ---------------------------------------------------------------------------
# v2.7.0 Tab 5 (데이터 품질 점검) — 5.webp Real-DB Snapshot & Drilldown
# ---------------------------------------------------------------------------

def _fmt_ymd_range_short(s: str, e: str) -> str:
    s_c = str(s or "").strip()
    e_c = str(e or "").strip()
    if len(s_c) == 8 and len(e_c) == 8 and s_c.isdigit() and e_c.isdigit():
        if s_c[:6] == e_c[:6]:
            return f"{s_c[:4]}.{s_c[4:6]}.{s_c[6:8]}~{e_c[6:8]}"
        return f"{s_c[:4]}.{s_c[4:6]}.{s_c[6:8]}~{e_c[4:6]}.{e_c[6:8]}"
    return f"{s_c}~{e_c}"


def _summarize_audit_details(
    details_json: str | None,
    pipeline_name: str | None = None,
    records_written: int | None = None,
    status: str | None = None,
) -> str:
    """Extract a concise, readable real-data summary string from etl_audit_log.details_json.

    Never returns raw JSON braces ({ or }) for display text; full raw JSON stays in title tooltip.
    """
    pipe = str(pipeline_name or "").strip().lower()
    st = str(status or "").strip().upper()
    if not details_json:
        if pipe == "build_school_bridge" and records_written is not None:
            return f"학교알리미 브리지 생성 · {int(records_written):,}교 매칭"
        return "-"
    try:
        d = json.loads(details_json)
    except Exception:
        cleaned = str(details_json).replace("{", "").replace("}", "").strip()
        return cleaned[:48] if cleaned else "-"
    if not isinstance(d, dict):
        cleaned = str(d).replace("{", "").replace("}", "").strip()
        return cleaned[:48] if cleaned else "-"

    # Dedicated clean formatter for build_school_bridge
    if pipe == "build_school_bridge" or "db_schools_total" in d or "matched_total" in d:
        if st == "RATE_LIMITED" or str(d.get("status") or "").upper() == "RATE_LIMITED":
            return "학교알리미 브리지 중단 · API 한도 초과"
        matched = d.get("matched_total")
        if matched is None:
            matched = records_written
        if matched is not None:
            return f"학교알리미 브리지 생성 · {int(matched):,}교 매칭"
        if d.get("offices_fetched_count"):
            return f"학교알리미 브리지 생성 · {int(d['offices_fetched_count'])}개 시도"
        return "학교알리미 브리지 생성"

    parts: list[str] = []
    if d.get("office"):
        parts.append(str(d["office"]).strip())
    dr = d.get("date_range")
    if isinstance(dr, dict) and dr.get("from") and dr.get("to"):
        parts.append(_fmt_ymd_range_short(dr["from"], dr["to"]))
    elif d.get("from_date") and d.get("to_date"):
        parts.append(_fmt_ymd_range_short(d["from_date"], d["to_date"]))
    if d.get("schools_attempted") is not None:
        ok = int(d.get("schools_succeeded") or 0)
        att = int(d.get("schools_attempted") or 0)
        if ok == att:
            parts.append(f"{att:,}교")
        else:
            parts.append(f"{ok:,}/{att:,}교")
    elif d.get("matched_target_schools") is not None:
        parts.append(f"{int(d['matched_target_schools']):,}교")
    elif d.get("sd_schul_code"):
        parts.append(f"코드 {d['sd_schul_code']}")
    elif d.get("mode"):
        parts.append(str(d["mode"]))
    if parts:
        return " · ".join(parts).replace("{", "").replace("}", "")

    # Safe non-JSON fallback for any other pipeline
    d_st = str(d.get("status") or st or "").upper()
    if d.get("error"):
        err_txt = str(d["error"]).replace("{", "").replace("}", "").strip()
        return f"오류 · {err_txt[:36]}" if err_txt else "오류 발생"
    if records_written is not None and int(records_written) > 0:
        return f"적재 완료 · {int(records_written):,}건"
    if d_st == "SUCCESS":
        return "정상 실행 완료"
    if d_st:
        return f"실행 상태 · {d_st}"
    return "실행 완료"


def get_t5_quality_bundle(
    db_path: str | None = None,
    selected_ym: str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Cached v2.9.0 Tab 5 snapshot keyed by (manifest_mtime, db_mtime, selected_ym)."""
    return _get_t5_quality_bundle_cached(
        get_manifest_mtime(data_dir),
        get_db_mtime(db_path),
        str(selected_ym or "").strip(),
        db_path,
        str(data_dir or "") or None,
    )


@_cache_data(ttl=300, max_entries=8)
def _get_t5_quality_bundle_cached(
    manifest_mtime: float,
    db_mtime: float,
    selected_ym: str = "",
    db_path: str | None = None,
    data_dir: str | None = None,
) -> dict[str, Any]:
    """Cached Tab 5 snapshot: master bridge/settlement/guardrails + period-aware cards 3 & 4."""
    _ = (manifest_mtime, db_mtime)
    ym_val = str(selected_ym or "").strip() or None
    g_counts = get_guardrail_counts(db_path)
    g1_sum = get_g1_excess_summary(db_path)
    origin_sum = get_t4_origin_summary(db_path=db_path, selected_ym=ym_val, data_dir=data_dir)

    conn = _open_readonly(db_path)
    try:
        bridge_cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(bridge_cols, "d")

        # 1. Total & matched schools (NEIS 정확 매칭률)
        row_sc = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_schools,
                SUM(CASE WHEN {status_expr} = 'MATCHED' THEN 1 ELSE 0 END) AS matched_schools,
                SUM(CASE WHEN d.is_meal_target = 1 THEN 1 ELSE 0 END) AS meal_target_schools
            FROM dim_school_bridge d
            """
        ).fetchone()
        total_schools = int(row_sc["total_schools"] or 0)
        matched_schools = int(row_sc["matched_schools"] or 0)
        neis_match_pct = round(matched_schools * 100.0 / total_schools, 2) if total_schools > 0 else 0.0

        # 2. Refined settlement completion (결산 정제 완료율)
        row_set = conn.execute(
            """
            SELECT
                COUNT(*) AS total_annual_rows,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN 1 ELSE 0 END) AS clean_rows,
                SUM(CASE WHEN a.excluded_flag = 0 AND a.total_amt_clean IS NOT NULL AND a.total_amt_clean <= ? THEN a.total_amt_clean ELSE 0 END) AS clean_sum_th,
                SUM(CASE WHEN a.excluded_flag = 1 THEN 1 ELSE 0 END) AS g5_cnt
            FROM fact_school_annual a
            JOIN dim_school_bridge d ON d.schoolinfo_code = a.schoolinfo_code
            WHERE d.is_meal_target = 1
            """,
            (G1_HARD_LIMIT_THOUSAND_KRW, G1_HARD_LIMIT_THOUSAND_KRW),
        ).fetchone()
        annual_total = int(row_set["total_annual_rows"] or 0)
        clean_rows = int(row_set["clean_rows"] or 0)
        clean_sum_th = int(row_set["clean_sum_th"] or 0)
        g5_cnt = int(row_set["g5_cnt"] or 0)
        settlement_pct = round(clean_rows * 100.0 / annual_total, 2) if annual_total > 0 else 0.0

        # 3. Live ORPLC_INFO detailed rate (원산지 상세 표기율)
        meal_total = int(origin_sum.get("total_count") or 0)
        meal_missing = int(origin_sum.get("missing_count") or 0)
        meal_with_orplc = max(0, meal_total - meal_missing)
        orplc_pct = round(meal_with_orplc * 100.0 / meal_total, 2) if meal_total > 0 else 0.0

        # 4. Live NEIS collected coverage (NEIS 실수집 커버리지 — period-aware in v2.9.0)
        cov_source = "sqlite"
        collected_schools = 0
        if ym_val:
            p_meta = get_period_selector_meta(db_path=db_path, data_dir=data_dir)
            p_rec = (p_meta.get("partitions") or {}).get(ym_val)
            if p_rec is not None:
                m_sc = int(p_rec.get("meal_schools") or 0)
                s_sc = int(p_rec.get("sched_schools") or 0)
                # Prefer union from parquet if both exist, else max of manifest counts
                m_rows_p, m_src_p = _load_meals_rows_for_period(ym_val, ["neis_code"], db_path=db_path, data_dir=data_dir)
                s_rows_p, s_src_p = _load_schedule_rows_for_period(ym_val, ["neis_code"], db_path=db_path, data_dir=data_dir)
                if m_src_p == "parquet" or s_src_p == "parquet":
                    bridge_codes = {
                        str(r[0]).strip()
                        for r in conn.execute(
                            "SELECT sd_schul_code FROM dim_school_bridge WHERE sd_schul_code IS NOT NULL AND TRIM(sd_schul_code) != ''"
                        ).fetchall()
                    }
                    seen_p = {str(r[0]).strip() for r in m_rows_p if r[0]} | {str(r[0]).strip() for r in s_rows_p if r[0]}
                    collected_schools = len(seen_p & bridge_codes)
                    cov_source = "parquet"
                else:
                    collected_schools = max(m_sc, s_sc)
                    cov_source = str(p_rec.get("source") or "manifest")
            else:
                ym_prefix = ym_val.replace("-", "")
                row_cov = conn.execute(
                    """
                    SELECT COUNT(DISTINCT d.sd_schul_code) AS collected
                    FROM dim_school_bridge d
                    WHERE d.sd_schul_code IS NOT NULL AND TRIM(d.sd_schul_code) != ''
                      AND (
                        d.sd_schul_code IN (SELECT DISTINCT neis_code FROM fact_meal_daily WHERE meal_date LIKE ?)
                        OR d.sd_schul_code IN (SELECT DISTINCT neis_code FROM fact_schedule_daily WHERE aa_ymd LIKE ?)
                      )
                    """,
                    (f"{ym_prefix}%", f"{ym_prefix}%"),
                ).fetchone()
                collected_schools = int(row_cov["collected"] or 0)
        else:
            row_cov = conn.execute(
                """
                SELECT COUNT(DISTINCT d.sd_schul_code) AS collected
                FROM dim_school_bridge d
                WHERE d.sd_schul_code IS NOT NULL AND TRIM(d.sd_schul_code) != ''
                  AND (
                    d.sd_schul_code IN (SELECT DISTINCT neis_code FROM fact_meal_daily)
                    OR d.sd_schul_code IN (SELECT DISTINCT neis_code FROM fact_schedule_daily)
                  )
                """
            ).fetchone()
            collected_schools = int(row_cov["collected"] or 0)
        coverage_pct = round(collected_schools * 100.0 / total_schools, 2) if total_schools > 0 else 0.0
        pending_schools = max(0, total_schools - collected_schools)

        # 5. Real etl_audit_log (latest 12 rows — NO fabricated duration column)
        audit_rows_raw = conn.execute(
            """
            SELECT audit_id, run_at, pipeline_name, status, records_read, records_written, warnings_count, details_json
            FROM etl_audit_log
            ORDER BY audit_id DESC
            LIMIT 12
            """
        ).fetchall()
        audit_logs = [
            {
                "audit_id": int(r["audit_id"] or 0),
                "run_at": str(r["run_at"] or "")[:16],
                "pipeline_name": str(r["pipeline_name"] or "-"),
                "status": str(r["status"] or "UNKNOWN"),
                "records_read": int(r["records_read"] or 0),
                "records_written": int(r["records_written"] or 0),
                "warnings_count": int(r["warnings_count"] or 0),
                "summary": _summarize_audit_details(
                    r["details_json"],
                    pipeline_name=r["pipeline_name"],
                    records_written=r["records_written"],
                    status=r["status"],
                ),
                "summary_full": str(r["details_json"] or "")[:300],
            }
            for r in audit_rows_raw
        ]

        # 6. Real ref_vendor_norm (NO fabricated match % column)
        vendor_rows_raw = conn.execute(
            """
            SELECT vendor_norm_id, raw_name, canonical_name, business_group, notes
            FROM ref_vendor_norm
            ORDER BY business_group ASC, canonical_name ASC, raw_name ASC
            """
        ).fetchall()
        vendors = [dict(r) for r in vendor_rows_raw]

        return {
            "kpis": {
                "total_schools": total_schools,
                "matched_schools": matched_schools,
                "unmatched_schools": max(0, total_schools - matched_schools),
                "neis_match_pct": neis_match_pct,
                "annual_total": annual_total,
                "clean_rows": clean_rows,
                "clean_sum_th": clean_sum_th,
                "settlement_pct": settlement_pct,
                "g1_count": int(g_counts.get("g1_unit_error_count") or 0),
                "g5_count": g5_cnt or int(g_counts.get("g5_excluded_count") or 0),
                "meal_total": meal_total,
                "meal_with_orplc": meal_with_orplc,
                "meal_missing": meal_missing,
                "all_domestic_template_count": int(origin_sum.get("all_domestic_template_count") or 0),
                "orplc_pct": orplc_pct,
                "collected_schools": collected_schools,
                "pending_schools": pending_schools,
                "coverage_pct": coverage_pct,
            },
            "guardrails": {
                "g1_count": int(g_counts.get("g1_unit_error_count") or 0),
                "g1_excess_eok": int(g1_sum.get("g1_excess_eok_krw") or 0),
                "g1_distortion_pct": float(g1_sum.get("distortion_pct") or 0.0),
                "g2_count": int(g_counts.get("g2_non_meal_code25_count") or 0),
                "g3_count": int(g_counts.get("g3_high_meal_ratio_count") or 0),
                "g4_count": int(g_counts.get("g4_zero_staff_direct_count") or 0),
                "region_patched_count": int(g_counts.get("region_patched_count") or 0),
                "unmatched_count": int(g_counts.get("unmatched_count") or 0),
                "g5_count": g5_cnt or int(g_counts.get("g5_excluded_count") or 0),
                "cost_outlier_review_count": int(g_counts.get("cost_outlier_review_count") or 0),
            },
            "audit_logs": audit_logs,
            "vendors": vendors,
            "vendor_count": len(vendors),
            "selected_ym": ym_val or "",
            "orplc_source": str(origin_sum.get("source") or "sqlite"),
            "coverage_source": cov_source,
        }
    finally:
        conn.close()


_T5_MEM_CACHE: dict[tuple[str, float], dict[str, list[dict[str, Any]]]] = {}


@_cache_data(ttl=600, max_entries=4)
def _load_t5_drilldown_snapshot_cached(
    db_mtime: float,
    db_path: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Load ALL 6 guardrail school lists in ONE SQL pass per db_mtime (0 SQL on click)."""
    cache_key = (str(db_path or ""), float(db_mtime))
    cached = _T5_MEM_CACHE.get(cache_key)
    if cached is not None:
        return cached

    conn = _open_readonly(db_path)
    try:
        cols = _get_table_columns(conn, "dim_school_bridge")
        status_expr = _effective_match_expr(cols, "d")
        preds = _guardrail_sql_predicates(cols, status_expr)
        has_src_note = "source_note" in cols
        has_rp_reason = "region_patched_reason" in cols
        has_unit_reason = "unit_error_reason" in _get_table_columns(conn, "fact_school_annual")

        reason_col = "a.unit_error_reason" if has_unit_reason else "NULL AS unit_error_reason"
        note_col = "d.source_note" if has_src_note else "NULL AS source_note"
        rp_reason_col = "d.region_patched_reason" if has_rp_reason else "NULL AS region_patched_reason"

        sql = f"""
            SELECT
                d.schoolinfo_code,
                d.school_name,
                d.atpt_code,
                d.ju_org_nm,
                d.region_patched,
                d.school_level_code,
                d.is_meal_target,
                d.meal_mode,
                d.student_count,
                d.staff_count,
                d.meal_ratio_pct,
                CASE WHEN {preds['G1']} THEN 1 ELSE 0 END AS is_g1,
                CASE WHEN {preds['G2']} THEN 1 ELSE 0 END AS is_g2,
                CASE WHEN {preds['G3']} THEN 1 ELSE 0 END AS is_g3,
                CASE WHEN {preds['G4']} THEN 1 ELSE 0 END AS is_g4,
                CASE WHEN {preds['REGION_PATCHED']} THEN 1 ELSE 0 END AS is_rp,
                CASE WHEN {preds['UNMATCHED']} THEN 1 ELSE 0 END AS is_unmatched,
                a.total_amt,
                {reason_col},
                {note_col},
                {rp_reason_col},
                {status_expr} AS match_status
            FROM dim_school_bridge d
            LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code
            WHERE {preds['G1']}
               OR {preds['G2']}
               OR {preds['G3']}
               OR {preds['G4']}
               OR {preds['REGION_PATCHED']}
               OR {preds['UNMATCHED']}
            ORDER BY COALESCE(a.total_amt, 0) DESC, d.school_name ASC
        """
        buckets: dict[str, list[dict[str, Any]]] = {
            "G1": [],
            "G2": [],
            "G3": [],
            "G4": [],
            "REGION_PATCHED": [],
            "UNMATCHED": [],
        }
        for r in conn.execute(sql).fetchall():
            off_c = resolve_office_code(r["atpt_code"], r["ju_org_nm"], r["region_patched"])
            _, off_short = EDU_OFFICE_NAMES.get(off_c, (off_c, off_c or "-"))
            sg = extract_sigungu_label(r["region_patched"])
            lc = str(r["school_level_code"] or "")
            lv_label = LEVEL_LABELS.get(lc, f"코드 {lc}" if lc else "-")
            item = {
                "schoolinfo_code": str(r["schoolinfo_code"] or ""),
                "school_name": str(r["school_name"] or "-"),
                "region_label": f"{off_short} · {sg}" if sg and sg != "-" else off_short,
                "level_label": lv_label,
                "meal_mode": str(r["meal_mode"] or "-"),
                "student_count": r["student_count"],
                "staff_count": r["staff_count"],
                "meal_ratio_pct": r["meal_ratio_pct"],
                "total_amt": r["total_amt"],
                "unit_error_reason": str(r["unit_error_reason"] or ""),
                "source_note": str(r["source_note"] or ""),
                "region_patched_reason": str(r["region_patched_reason"] or ""),
                "match_status": str(r["match_status"] or ""),
            }
            if int(r["is_g1"] or 0) == 1:
                buckets["G1"].append(item)
            if int(r["is_g2"] or 0) == 1:
                buckets["G2"].append(item)
            if int(r["is_g3"] or 0) == 1:
                buckets["G3"].append(item)
            if int(r["is_g4"] or 0) == 1:
                buckets["G4"].append(item)
            if int(r["is_rp"] or 0) == 1:
                buckets["REGION_PATCHED"].append(item)
            if int(r["is_unmatched"] or 0) == 1:
                buckets["UNMATCHED"].append(item)

        if len(_T5_MEM_CACHE) >= 2:
            _T5_MEM_CACHE.clear()
        _T5_MEM_CACHE[cache_key] = buckets
        return buckets
    finally:
        conn.close()


def query_t5_drilldown_page(
    guardrail_key: str,
    page: int = 1,
    page_size: int = 10,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Zero-SQL paginated slice from cached Tab 5 guardrail snapshot (default 10 rows/page)."""
    key = str(guardrail_key or "G1").upper()
    p_size = max(1, min(50, int(page_size or 10)))
    snap = _load_t5_drilldown_snapshot_cached(get_db_mtime(db_path), db_path)
    items = snap.get(key) or []
    total_rows = len(items)
    total_pages = max(1, (total_rows + p_size - 1) // p_size)
    cur_page = min(max(1, int(page or 1)), total_pages)
    start = (cur_page - 1) * p_size
    return {
        "guardrail_key": key,
        "total_rows": total_rows,
        "page": cur_page,
        "page_size": p_size,
        "total_pages": total_pages,
        "rows": items[start : start + p_size],
    }

def list_available_months(
    db_path: str | None = None,
    data_dir: str | Path | None = None,
) -> list[str]:
    """Return sorted YYYY-MM months from data/manifest.json if present, else SQLite fallback."""
    from data_access.parquet_store import DEFAULT_DATA_DIR, load_manifest

    manifest = load_manifest(data_dir or DEFAULT_DATA_DIR)
    m_list = [str(m) for m in (manifest.get("months") or []) if m]
    if m_list:
        return sorted(set(m_list))

    conn = _open_readonly(db_path)
    try:
        months: set[str] = set()
        for sql in (
            "SELECT DISTINCT SUBSTR(meal_date, 1, 4) || '-' || SUBSTR(meal_date, 5, 2) FROM fact_meal_daily WHERE LENGTH(meal_date) >= 6",
            "SELECT DISTINCT SUBSTR(aa_ymd, 1, 4) || '-' || SUBSTR(aa_ymd, 5, 2) FROM fact_schedule_daily WHERE LENGTH(aa_ymd) >= 6",
        ):
            for (ym,) in conn.execute(sql).fetchall():
                if ym and len(str(ym)) == 7:
                    months.add(str(ym))
        return sorted(months)
    finally:
        conn.close()

