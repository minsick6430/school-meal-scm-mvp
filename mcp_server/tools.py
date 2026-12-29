"""Deterministic read-only MCP tools (Group A 3종 + Group B 2종) for school-meal-scm-mvp v3.2.0.

All numeric aggregations and guardrail checks run in pure SQL / Pandas / PyArrow.
Every tool returns the mandatory common envelope:
  - ``basis_year``
  - ``source_backend``
  - ``data_caveats`` (Korean caveats protecting the 2025-12 baseline and G1~G5 flags)
  - ``truncated`` (True when ``max_rows`` caps returned rows)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
import sqlite3
from typing import Any

import pandas as pd

from .clients.data_go_kr import (
    DataGoKrAPIError,
    DataGoKrClient,
    missing_api_key_payload,
)
from .loader import DataStoreLoader, normalize_year_month

MAX_ROWS_HARD_CAP = 50
DEFAULT_MAX_ROWS = 20
DEFAULT_BID_DAYS = 7
MIN_BID_DAYS = 1
MAX_BID_DAYS = 7
G1_HARD_LIMIT_THOUSAND_KRW = 10_000_000
KST = timezone(timedelta(hours=9))

MEAL_CODE_LABELS: dict[str, str] = {
    "1": "조식",
    "2": "중식",
    "3": "석식",
}

KNOWN_MANIFEST_STATUSES = (
    "complete",
    "empty_verified",
    "partial",
    "quota_paused",
    "failed",
)

COMMON_CAVEATS: tuple[str, ...] = (
    "2025-12 기준선(17/17 교육청, 100,691식)은 보호 대상이며 자동 덮어쓰기되지 않습니다.",
    "학교알리미 급식비 결산액(단위: 천원)은 2025년 확정 결산 기준이며 G1 단위 오기재(>100억 원) 행은 순수 합계에서 분리됩니다.",
    "G2(방송통신중 코드 25, 비급식), G3(급식비율>100%), G4(인력 0명 직영), G5(제외여부=Y NULL 유지) 플래그를 삭제 없이 보존합니다.",
)

GROUP_B_CAVEATS: tuple[str, ...] = (
    "외부 공공데이터포털(data.go.kr) 실시간 읽기 전용 조회 결과이며 로컬 DB/Parquet에는 저장되지 않습니다.",
    "DATA_GO_KR_API_KEY 원문은 로그·오류·응답 어디에도 노출되지 않습니다.",
)

_SCHEDULE_EVENT_COL_CANDIDATES: tuple[str, ...] = (
    "event_names_json",
    "event_names",
    "event_name",
    "event_nm",
    "EVENT_NM",
    "aa_evnt_nm",
    "AA_EVNT_NM",
    "evnt_nm",
    "event_title",
)

_IGNORED_EVENT_TOKENS = frozenset({"", "[]", "해당없음", "없음", "-", "None", "none", "null", "NULL"})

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


def _clamp_max_rows(max_rows: int | None) -> int:
    if max_rows is None:
        return DEFAULT_MAX_ROWS
    return max(1, min(int(max_rows), MAX_ROWS_HARD_CAP))


def _clamp_bid_days(days: int | None) -> int:
    if days is None:
        return DEFAULT_BID_DAYS
    return max(MIN_BID_DAYS, min(int(days), MAX_BID_DAYS))


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {str(r[1]) for r in rows}


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _classify_origin_composition(orplc_text: Any) -> str:
    if orplc_text is None or (isinstance(orplc_text, float) and pd.isna(orplc_text)):
        return "미표기"
    txt = str(orplc_text).strip()
    if not txt or txt == "-":
        return "미표기"
    txt_no_foreign = txt.replace("외국산", "")
    has_domestic = any(k in txt_no_foreign for k in ("국내산", "한우", "육우", "국산"))
    has_import = any(k in txt for k in _IMPORT_ORIGIN_KEYWORDS)
    if has_domestic and has_import:
        return "혼합"
    if has_import:
        return "수입산"
    if has_domestic:
        return "국내산"
    return "미표기"


def _col_or_null(cols: set[str], alias: str, col: str, as_name: str | None = None) -> str:
    target = as_name or col
    if col in cols:
        return f"{alias}.{col} AS {target}"
    return f"NULL AS {target}"


def _build_envelope(
    *,
    loader: DataStoreLoader,
    basis_year: str,
    truncated: bool,
    extra_caveats: list[str] | None = None,
) -> dict[str, Any]:
    caveats = list(COMMON_CAVEATS)
    if extra_caveats:
        for c in extra_caveats:
            if c and c not in caveats:
                caveats.append(c)
    return {
        "basis_year": basis_year,
        "source_backend": loader.backend,
        "data_caveats": caveats,
        "truncated": bool(truncated),
    }


def _build_external_envelope(
    *,
    basis_year: str,
    truncated: bool,
    extra_caveats: list[str] | None = None,
) -> dict[str, Any]:
    caveats = list(GROUP_B_CAVEATS)
    if extra_caveats:
        for c in extra_caveats:
            if c and c not in caveats:
                caveats.append(c)
    return {
        "basis_year": basis_year,
        "source_backend": "data_go_kr",
        "data_caveats": caveats,
        "truncated": bool(truncated),
    }


def _safe_float(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> int | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _row_to_clean_profile(r: sqlite3.Row) -> dict[str, Any]:
    student_cnt = _safe_int(r["student_count"])
    staff_cnt = _safe_int(r["staff_count"])
    students_per_staff = (
        round(student_cnt / staff_cnt, 2)
        if (student_cnt is not None and staff_cnt is not None and staff_cnt > 0)
        else None
    )
    serving_place = str(r["serving_place"] or "").strip() or None
    is_classroom_serving = bool(serving_place and "교실" in serving_place)

    excluded_flag = bool(r["excluded_flag"] == 1) if r["excluded_flag"] is not None else False
    unit_error_flag = bool(r["unit_error_flag"] == 1) if r["unit_error_flag"] is not None else False
    raw_total = _safe_int(r["total_amt"])
    if raw_total is not None and raw_total > G1_HARD_LIMIT_THOUSAND_KRW:
        unit_error_flag = True

    region_patched_flag = False
    if r["region_patched_flag"] is not None and int(r["region_patched_flag"] or 0) == 1:
        region_patched_flag = True
    else:
        note = str(r["source_note"] or "")
        if any(k in note for k in ("region_patched", "보정", "patch")):
            region_patched_flag = True

    # Strictly isolate 2025 settlement totals from G1 (unit error) and G5 (excluded=Y)
    total_amt_clean = None if (unit_error_flag or excluded_flag) else _safe_int(r["total_amt_clean"])
    if total_amt_clean is None and not (unit_error_flag or excluded_flag) and raw_total is not None:
        total_amt_clean = raw_total

    return {
        "schoolinfo_code": r["schoolinfo_code"],
        "school_name": r["school_name"],
        "school_level_code": r["school_level_code"],
        "is_meal_target": bool(r["is_meal_target"] == 1) if r["is_meal_target"] is not None else None,
        "atpt_code": r["atpt_code"],
        "sd_schul_code": r["sd_schul_code"],
        "ju_org_nm": r["ju_org_nm"],
        "region_patched": r["region_patched"],
        "match_status": r["match_status"],
        "meal_mode": r["meal_mode"],
        "student_count": student_cnt,
        "meal_student_count": _safe_int(r["meal_student_count"]),
        "meal_ratio_pct": _safe_float(r["meal_ratio_pct"]),
        "staff_count": staff_cnt,
        "students_per_staff": students_per_staff,
        "serving_place": serving_place,
        "is_classroom_serving": is_classroom_serving,
        "settlement_2025_thousand_krw": {
            "disclosure_year": _safe_int(r["disclosure_year"]),
            "metric_basis_year": _safe_int(r["metric_basis_year"]),
            "edu_office_amt": None if (unit_error_flag or excluded_flag) else _safe_int(r["edu_office_amt"]),
            "local_gov_amt": None if (unit_error_flag or excluded_flag) else _safe_int(r["local_gov_amt"]),
            "parent_amt": None if (unit_error_flag or excluded_flag) else _safe_int(r["parent_amt"]),
            "other_amt": None if (unit_error_flag or excluded_flag) else _safe_int(r["other_amt"]),
            "total_amt_clean": total_amt_clean,
            "per_student_krw": None if (unit_error_flag or excluded_flag) else _safe_float(r["per_student_krw"]),
            "isolated_by_g1_or_g5": bool(unit_error_flag or excluded_flag),
            "raw_total_amt_for_audit": raw_total if (unit_error_flag or excluded_flag) else None,
            "unit_error_reason": r["unit_error_reason"],
        },
        "flags": {
            "unit_error_flag": unit_error_flag,
            "g5_excluded_flag": excluded_flag,
            "region_patched_flag": region_patched_flag,
            "high_meal_ratio_flag": bool(r["high_meal_ratio_flag"] == 1)
            if r["high_meal_ratio_flag"] is not None
            else False,
            "has_zero_staff_direct_flag": bool(r["has_zero_staff_direct_flag"] == 1)
            if r["has_zero_staff_direct_flag"] is not None
            else False,
        },
    }


def get_school_profile(
    query: str,
    office_code: str | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
    loader: DataStoreLoader | None = None,
) -> dict[str, Any]:
    """Search ``dim_school_bridge`` + ``fact_school_annual`` deterministically (read-only)."""
    ds = loader or DataStoreLoader()
    limit = _clamp_max_rows(max_rows)
    q = str(query or "").strip()
    off = str(office_code or "").strip().upper() or None

    if not q:
        env = _build_envelope(
            loader=ds,
            basis_year="2025",
            truncated=False,
            extra_caveats=["검색어(query)가 비어 있어 조회를 수행하지 않았습니다."],
        )
        return {**env, "query": q, "office_code": off, "total_matched": 0, "returned_rows": 0, "rows": []}

    conn = ds.open_sqlite_readonly()
    try:
        if not _table_exists(conn, "dim_school_bridge"):
            raise FileNotFoundError("Table 'dim_school_bridge' not found in SQLite database.")

        b_cols = _get_table_columns(conn, "dim_school_bridge")
        has_annual = _table_exists(conn, "fact_school_annual")
        a_cols = _get_table_columns(conn, "fact_school_annual") if has_annual else set()

        select_parts = [
            _col_or_null(b_cols, "d", "schoolinfo_code"),
            _col_or_null(b_cols, "d", "school_name"),
            _col_or_null(b_cols, "d", "school_level_code"),
            _col_or_null(b_cols, "d", "is_meal_target"),
            _col_or_null(b_cols, "d", "atpt_code"),
            _col_or_null(b_cols, "d", "sd_schul_code"),
            _col_or_null(b_cols, "d", "ju_org_nm"),
            _col_or_null(b_cols, "d", "region_patched"),
            _col_or_null(b_cols, "d", "match_status"),
            _col_or_null(b_cols, "d", "meal_mode"),
            _col_or_null(b_cols, "d", "student_count"),
            _col_or_null(b_cols, "d", "meal_student_count"),
            _col_or_null(b_cols, "d", "meal_ratio_pct"),
            _col_or_null(b_cols, "d", "staff_count"),
            _col_or_null(b_cols, "d", "serving_place"),
            _col_or_null(b_cols, "d", "unit_error_flag"),
            _col_or_null(b_cols, "d", "region_patched_flag"),
            _col_or_null(b_cols, "d", "high_meal_ratio_flag"),
            _col_or_null(b_cols, "d", "has_zero_staff_direct_flag"),
            _col_or_null(b_cols, "d", "source_note"),
            _col_or_null(a_cols, "a", "disclosure_year"),
            _col_or_null(a_cols, "a", "metric_basis_year"),
            _col_or_null(a_cols, "a", "edu_office_amt"),
            _col_or_null(a_cols, "a", "local_gov_amt"),
            _col_or_null(a_cols, "a", "parent_amt"),
            _col_or_null(a_cols, "a", "other_amt"),
            _col_or_null(a_cols, "a", "total_amt"),
            _col_or_null(a_cols, "a", "total_amt_clean"),
            _col_or_null(a_cols, "a", "excluded_flag"),
            _col_or_null(a_cols, "a", "per_student_krw"),
            _col_or_null(a_cols, "a", "unit_error_reason"),
        ]

        search_fields = [
            f"COALESCE(d.{c}, '')"
            for c in ("school_name", "schoolinfo_code", "sd_schul_code", "atpt_code", "ju_org_nm", "region_patched")
            if c in b_cols
        ]
        like_pat = f"%{q}%"
        where_clauses = ["(" + " OR ".join(f"{f} LIKE ?" for f in search_fields) + ")"]
        params: list[Any] = [like_pat] * len(search_fields)

        if off and "atpt_code" in b_cols:
            where_clauses.append("UPPER(TRIM(COALESCE(d.atpt_code, ''))) = ?")
            params.append(off)

        join_sql = (
            "LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code"
            if has_annual
            else ""
        )
        where_sql = " AND ".join(where_clauses)

        total_matched = int(
            conn.execute(
                f"SELECT COUNT(*) FROM dim_school_bridge d {join_sql} WHERE {where_sql}",
                params,
            ).fetchone()[0]
        )

        rows = conn.execute(
            f"""
            SELECT {", ".join(select_parts)}
            FROM dim_school_bridge d
            {join_sql}
            WHERE {where_sql}
            ORDER BY d.school_name ASC, d.schoolinfo_code ASC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

        profiles = [_row_to_clean_profile(r) for r in rows]
        basis_years = sorted(
            {
                str(p["settlement_2025_thousand_krw"]["metric_basis_year"])
                for p in profiles
                if p["settlement_2025_thousand_krw"]["metric_basis_year"] is not None
            }
        )
        basis_year = basis_years[0] if len(basis_years) == 1 else ("2025" if not basis_years else ",".join(basis_years))

        extra_caveats: list[str] = []
        if any(p["flags"]["unit_error_flag"] for p in profiles):
            extra_caveats.append("조회 결과에 G1(단위 오기재) 플래그 학교가 포함되어 결산 금액이 분리(NULL 처리)되었습니다.")
        if any(p["flags"]["g5_excluded_flag"] for p in profiles):
            extra_caveats.append("조회 결과에 G5(제외여부=Y) 학교가 포함되어 결산 금액이 NULL로 보존되었습니다.")
        if any(p["flags"]["region_patched_flag"] for p in profiles):
            extra_caveats.append("조회 결과에 지역 결측 보정(region_patched_flag=1) 학교가 포함되었습니다.")
        if any(p["flags"]["has_zero_staff_direct_flag"] for p in profiles):
            extra_caveats.append("조회 결과에 인력 0명 직영(G4, 공동조리·운반교 추정) 학교가 포함되었습니다.")

        env = _build_envelope(
            loader=ds,
            basis_year=basis_year,
            truncated=total_matched > limit,
            extra_caveats=extra_caveats,
        )
        return {
            **env,
            "query": q,
            "office_code": off,
            "max_rows_applied": limit,
            "total_matched": total_matched,
            "returned_rows": len(profiles),
            "rows": profiles,
        }
    finally:
        conn.close()


def _extract_event_tokens(raw: Any) -> list[str]:
    """Safely extract event name strings from list/array, JSON string, or delimited text."""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set)):
        tokens: list[str] = []
        for item in raw:
            tokens.extend(_extract_event_tokens(item))
        return tokens
    # Handle numpy / PyArrow array-like values (avoid scalar pd.isna crash on arrays)
    if hasattr(raw, "tolist") and not isinstance(raw, (str, bytes)):
        return _extract_event_tokens(raw.tolist())
    try:
        if pd.isna(raw):
            return []
    except (TypeError, ValueError):
        pass

    s = str(raw).strip()
    if s in _IGNORED_EVENT_TOKENS:
        return []

    if (s.startswith("[") and s.endswith("]")) or (s.startswith('"') and s.endswith('"')):
        try:
            parsed = json.loads(s)
            return _extract_event_tokens(parsed)
        except json.JSONDecodeError:
            pass

    if "," in s or ";" in s:
        parts = re.split(r"[,;]+", s)
        out: list[str] = []
        for p in parts:
            tok = p.strip()
            if tok and tok not in _IGNORED_EVENT_TOKENS:
                out.append(tok)
        return out

    return [s]


def _find_event_columns(df: pd.DataFrame) -> list[str]:
    """Locate schedule event columns supporting NEIS Parquet schema variants."""
    found: list[str] = []
    lower_map = {str(c).lower(): str(c) for c in df.columns}
    for cand in _SCHEDULE_EVENT_COL_CANDIDATES:
        if cand in df.columns and cand not in found:
            found.append(cand)
        else:
            actual = lower_map.get(cand.lower())
            if actual and actual not in found:
                found.append(actual)
    return found


def _summarize_schedule_events(sched_df: pd.DataFrame) -> dict[str, Any]:
    if sched_df.empty:
        return {
            "total_schedule_rows": 0,
            "distinct_school_days": 0,
            "normal_school_days": 0,
            "non_normal_days": 0,
            "distinct_event_names": [],
            "distinct_event_count": 0,
        }

    distinct_school_days = int(
        sched_df[["neis_code", "aa_ymd"]].drop_duplicates().shape[0]
        if {"neis_code", "aa_ymd"}.issubset(sched_df.columns)
        else len(sched_df)
    )

    normal_days = 0
    if "is_normal_school_day" in sched_df.columns:
        normal_days = int(pd.to_numeric(sched_df["is_normal_school_day"], errors="coerce").fillna(0).eq(1).sum())
    non_normal_days = max(0, len(sched_df) - normal_days)

    events: set[str] = set()
    event_cols = _find_event_columns(sched_df)
    for col in event_cols:
        for raw in sched_df[col]:
            for tok in _extract_event_tokens(raw):
                events.add(tok)

    sorted_events = sorted(events)
    return {
        "total_schedule_rows": int(len(sched_df)),
        "distinct_school_days": distinct_school_days,
        "normal_school_days": normal_days,
        "non_normal_days": non_normal_days,
        "distinct_event_names": sorted_events[:20],
        "distinct_event_count": len(sorted_events),
    }


def get_monthly_meal_summary(
    ym: str,
    office_code: str | None = None,
    school_code: str | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
    loader: DataStoreLoader | None = None,
) -> dict[str, Any]:
    """Aggregate monthly Parquet meals & schedules partitions deterministically (read-only)."""
    ds = loader or DataStoreLoader()
    norm_ym = normalize_year_month(ym)
    limit = _clamp_max_rows(max_rows)
    off = str(office_code or "").strip().upper() or None
    sch = str(school_code or "").strip() or None

    meals_exists = ds.has_meals_partition(norm_ym)
    sched_exists = ds.has_schedules_partition(norm_ym)
    available_months = ds.list_available_months()
    basis_year = norm_ym[:4]

    if not meals_exists and not sched_exists:
        env = _build_envelope(
            loader=ds,
            basis_year=basis_year,
            truncated=False,
            extra_caveats=[
                f"{norm_ym} 월별 Parquet 파티션이 아직 수집되지 않았습니다. 가용 월: {', '.join(available_months) or '없음'}."
            ],
        )
        return {
            **env,
            "ym": norm_ym,
            "office_code": off,
            "school_code": sch,
            "available": False,
            "message": f"{norm_ym} 데이터가 아직 없습니다.",
            "available_months": available_months,
            "total_meal_rows": 0,
            "unique_meal_schools": 0,
            "meal_code_breakdown": {},
            "origin_quality": {"counts": {}, "ratios": {}},
            "schedule_summary": _summarize_schedule_events(pd.DataFrame()),
            "sample_rows": [],
        }

    meals_df = ds.load_meals_parquet(norm_ym, office_code=off, school_code=sch)
    sched_df = ds.load_schedules_parquet(norm_ym, office_code=off, school_code=sch)

    total_meal_rows = int(len(meals_df))
    unique_meal_schools = (
        int(meals_df["neis_code"].astype(str).nunique())
        if (not meals_df.empty and "neis_code" in meals_df.columns)
        else 0
    )

    meal_code_breakdown: dict[str, dict[str, Any]] = {}
    for code, label in MEAL_CODE_LABELS.items():
        if not meals_df.empty and "meal_code" in meals_df.columns:
            sub = meals_df[meals_df["meal_code"].astype(str).str.strip() == code]
            cnt = int(len(sub))
            fgr_sum = int(pd.to_numeric(sub["mlsv_fgr"], errors="coerce").fillna(0).sum()) if "mlsv_fgr" in sub.columns else 0
        else:
            cnt = 0
            fgr_sum = 0
        meal_code_breakdown[label] = {
            "meal_code": code,
            "rows": cnt,
            "ratio": round(cnt / total_meal_rows, 4) if total_meal_rows else 0.0,
            "mlsv_fgr_sum": fgr_sum,
        }

    origin_counts: dict[str, int] = {"국내산": 0, "수입산": 0, "혼합": 0, "미표기": 0}
    quality_flag_counts: dict[str, int] = {}
    if not meals_df.empty:
        orplc_series = meals_df["orplc_clean"] if "orplc_clean" in meals_df.columns else (
            meals_df["orplc_raw"] if "orplc_raw" in meals_df.columns else pd.Series(dtype="object")
        )
        if not orplc_series.empty:
            classified = orplc_series.map(_classify_origin_composition)
            for k, v in classified.value_counts().items():
                origin_counts[str(k)] = int(v)
        if "orplc_quality_flag" in meals_df.columns:
            for k, v in meals_df["orplc_quality_flag"].fillna("unknown").astype(str).value_counts().items():
                quality_flag_counts[str(k)] = int(v)

    origin_ratios = {
        k: round(v / total_meal_rows, 4) if total_meal_rows else 0.0
        for k, v in origin_counts.items()
    }

    sample_cols = [
        c
        for c in ("neis_code", "atpt_code", "meal_date", "meal_code", "mlsv_fgr", "menu_clean", "orplc_quality_flag", "cal_kcal")
        if c in meals_df.columns
    ]
    sample_df = meals_df[sample_cols].head(limit) if not meals_df.empty else pd.DataFrame(columns=sample_cols)
    sample_rows = [
        {k: (None if pd.isna(v) else v) for k, v in rec.items()}
        for rec in sample_df.to_dict(orient="records")
    ]

    extra_caveats: list[str] = []
    if norm_ym == "2025-12":
        extra_caveats.append("조회 월 2025-12는 보호 기준선(Baseline)입니다.")
    if not meals_exists:
        extra_caveats.append(f"{norm_ym} meals Parquet 파일이 없습니다(schedules만 존재).")
    if not sched_exists:
        extra_caveats.append(f"{norm_ym} schedules Parquet 파일이 없습니다(meals만 존재).")

    env = _build_envelope(
        loader=ds,
        basis_year=basis_year,
        truncated=total_meal_rows > limit,
        extra_caveats=extra_caveats,
    )
    return {
        **env,
        "ym": norm_ym,
        "office_code": off,
        "school_code": sch,
        "available": True,
        "max_rows_applied": limit,
        "total_meal_rows": total_meal_rows,
        "unique_meal_schools": unique_meal_schools,
        "meal_code_breakdown": meal_code_breakdown,
        "origin_quality": {
            "counts": origin_counts,
            "ratios": origin_ratios,
            "orplc_quality_flags": quality_flag_counts,
        },
        "schedule_summary": _summarize_schedule_events(sched_df),
        "sample_rows": sample_rows,
    }


def _summarize_manifest_partition(part: dict[str, Any]) -> dict[str, Any]:
    offices = part.get("offices") or {}
    status_counts = {s: 0 for s in KNOWN_MANIFEST_STATUSES}
    other_counts: dict[str, int] = {}
    office_details: dict[str, dict[str, Any]] = {}

    for off_code in sorted(offices):
        meta = offices[off_code] if isinstance(offices[off_code], dict) else {}
        status = str(meta.get("status") or ("complete" if (meta.get("meal_rows") or 0) > 0 else "unknown")).strip().lower()
        if status in status_counts:
            status_counts[status] += 1
        else:
            other_counts[status] = other_counts.get(status, 0) + 1
        office_details[off_code] = {
            "status": status,
            "meal_rows": int(meta.get("meal_rows") or 0),
            "meal_schools": int(meta.get("meal_schools") or 0),
            "sched_rows": int(meta.get("sched_rows") or 0),
            "sched_schools": int(meta.get("sched_schools") or 0),
            "last_error_code": meta.get("last_error_code"),
            "last_attempt_at": meta.get("last_attempt_at"),
            "rows_added": meta.get("rows_added"),
            "calls_used": meta.get("calls_used"),
        }

    result: dict[str, Any] = {
        "meal_rows": int(part.get("meal_rows") or 0),
        "meal_schools": int(part.get("meal_schools") or 0),
        "sched_rows": int(part.get("sched_rows") or 0),
        "sched_schools": int(part.get("sched_schools") or 0),
        "updated_at": part.get("updated_at"),
        "status_counts": status_counts,
        "offices": office_details,
    }
    if other_counts:
        result["other_status_counts"] = other_counts
    return result


def get_collection_and_quality_status(
    ym: str | None = None,
    loader: DataStoreLoader | None = None,
) -> dict[str, Any]:
    """Return ``manifest.json`` collection status + SQLite ``G1~G5`` guardrails + audit log summary."""
    ds = loader or DataStoreLoader()
    norm_ym = normalize_year_month(ym) if ym else None
    manifest = ds.load_manifest()
    partitions = manifest.get("partitions") or {}

    manifest_summary: dict[str, Any] = {
        "exists": bool(manifest.get("exists", False)),
        "updated_at": manifest.get("updated_at"),
        "months": list(manifest.get("months") or []),
        "partitions": {},
    }
    if norm_ym:
        if norm_ym in partitions:
            manifest_summary["partitions"][norm_ym] = _summarize_manifest_partition(partitions[norm_ym])
    else:
        for m in sorted(partitions):
            manifest_summary["partitions"][m] = _summarize_manifest_partition(partitions[m])

    guardrails: dict[str, Any] = {}
    audit_logs: list[dict[str, Any]] = []
    conn = ds.open_sqlite_readonly()
    try:
        if _table_exists(conn, "dim_school_bridge"):
            b_cols = _get_table_columns(conn, "dim_school_bridge")
            has_annual = _table_exists(conn, "fact_school_annual")
            has_sd = "(d.sd_schul_code IS NOT NULL AND TRIM(d.sd_schul_code) != '')"
            status_expr = (
                f"COALESCE(NULLIF(TRIM(d.match_status), ''), CASE WHEN {has_sd} THEN 'MATCHED' ELSE 'UNMATCHED' END)"
                if "match_status" in b_cols
                else f"CASE WHEN {has_sd} THEN 'MATCHED' ELSE 'UNMATCHED' END"
            )

            g1_expr = (
                f"(COALESCE(d.unit_error_flag, 0) = 1 OR (a.total_amt IS NOT NULL AND a.total_amt > {G1_HARD_LIMIT_THOUSAND_KRW}))"
                if (has_annual and "unit_error_flag" in b_cols)
                else ("COALESCE(d.unit_error_flag, 0) = 1" if "unit_error_flag" in b_cols else "0")
            )
            g2_expr = "(d.school_level_code = '25' OR COALESCE(d.is_meal_target, 1) = 0)"
            g3_parts = []
            if "high_meal_ratio_flag" in b_cols:
                g3_parts.append("COALESCE(d.high_meal_ratio_flag, 0) = 1")
            if "meal_ratio_pct" in b_cols:
                g3_parts.append("d.meal_ratio_pct > 100.0")
            g3_expr = "(" + " OR ".join(g3_parts) + ")" if g3_parts else "0"
            g4_expr = "COALESCE(d.has_zero_staff_direct_flag, 0) = 1" if "has_zero_staff_direct_flag" in b_cols else "0"
            g5_expr = "COALESCE(a.excluded_flag, 0) = 1" if has_annual else "0"

            rp_parts = ["(d.region_patched IS NULL OR TRIM(d.region_patched) = '')"]
            if "region_patched_flag" in b_cols:
                rp_parts.insert(0, "COALESCE(d.region_patched_flag, 0) = 1")
            if "source_note" in b_cols:
                rp_parts.append("(d.source_note LIKE '%region_patched%' OR d.source_note LIKE '%보정%' OR d.source_note LIKE '%patch%')")
            rp_expr = "(" + " OR ".join(rp_parts) + ")"

            join_sql = "LEFT JOIN fact_school_annual a ON a.schoolinfo_code = d.schoolinfo_code" if has_annual else ""
            row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_schools,
                    SUM(CASE WHEN {g1_expr} THEN 1 ELSE 0 END) AS g1_unit_error,
                    SUM(CASE WHEN {g2_expr} THEN 1 ELSE 0 END) AS g2_non_meal_code25,
                    SUM(CASE WHEN {g3_expr} THEN 1 ELSE 0 END) AS g3_high_meal_ratio,
                    SUM(CASE WHEN {g4_expr} THEN 1 ELSE 0 END) AS g4_zero_staff_direct,
                    SUM(CASE WHEN {g5_expr} THEN 1 ELSE 0 END) AS g5_excluded_null,
                    SUM(CASE WHEN {rp_expr} THEN 1 ELSE 0 END) AS region_patched,
                    SUM(CASE WHEN {status_expr} != 'MATCHED' THEN 1 ELSE 0 END) AS unmatched
                FROM dim_school_bridge d
                {join_sql}
                """
            ).fetchone()
            guardrails = {
                "total_schools": int(row["total_schools"] or 0),
                "g1_unit_error": int(row["g1_unit_error"] or 0),
                "g2_non_meal_code25": int(row["g2_non_meal_code25"] or 0),
                "g3_high_meal_ratio": int(row["g3_high_meal_ratio"] or 0),
                "g4_zero_staff_direct": int(row["g4_zero_staff_direct"] or 0),
                "g5_excluded_null": int(row["g5_excluded_null"] or 0),
                "region_patched": int(row["region_patched"] or 0),
                "unmatched": int(row["unmatched"] or 0),
            }

        if _table_exists(conn, "etl_audit_log"):
            rows = conn.execute(
                """
                SELECT audit_id, run_at, pipeline_name, status, records_read, records_written, warnings_count, details_json
                FROM etl_audit_log
                ORDER BY audit_id DESC
                LIMIT 10
                """
            ).fetchall()
            for r in rows:
                audit_logs.append(
                    {
                        "audit_id": r["audit_id"],
                        "run_at": r["run_at"],
                        "pipeline_name": r["pipeline_name"],
                        "status": r["status"],
                        "records_read": r["records_read"],
                        "records_written": r["records_written"],
                        "warnings_count": r["warnings_count"],
                    }
                )
    finally:
        conn.close()

    extra_caveats: list[str] = []
    if norm_ym and norm_ym not in partitions:
        extra_caveats.append(f"manifest.json에 {norm_ym} 파티션 기록이 없습니다.")

    env = _build_envelope(
        loader=ds,
        basis_year=norm_ym[:4] if norm_ym else "2025",
        truncated=False,
        extra_caveats=extra_caveats,
    )
    return {
        **env,
        "ym": norm_ym,
        "manifest": manifest_summary,
        "guardrails": guardrails,
        "etl_audit_log_recent": audit_logs,
    }


def _classify_business_status(row: dict[str, Any]) -> str:
    code = str(row.get("b_stt_cd") or "").strip()
    label = str(row.get("b_stt") or "").strip()
    if code == "01" or "계속사업자" in label:
        return "계속사업자"
    if code == "02" or "휴업자" in label:
        return "휴업자"
    if code == "03" or "폐업자" in label:
        return "폐업자"
    return "미등록/기타"


def check_business_status(
    business_numbers: list[str],
    max_rows: int = MAX_ROWS_HARD_CAP,
    client: DataGoKrClient | None = None,
) -> dict[str, Any]:
    """Check NTS business registration status via data.go.kr (strictly read-only)."""
    api_client = client or DataGoKrClient()
    limit = _clamp_max_rows(max_rows)
    basis_year = str(datetime.now(KST).year)

    valid_numbers: list[str] = []
    seen: set[str] = set()
    invalid_numbers: list[dict[str, str]] = []
    for raw in business_numbers or []:
        cleaned = re.sub(r"[\s\-]+", "", str(raw or ""))
        if len(cleaned) == 10 and cleaned.isdigit():
            if cleaned not in seen:
                seen.add(cleaned)
                valid_numbers.append(cleaned)
        else:
            invalid_numbers.append(
                {
                    "input": str(raw or ""),
                    "reason": "사업자등록번호는 하이픈/공백 제거 후 10자리 숫자여야 합니다.",
                }
            )

    summary_counts = {
        "계속사업자": 0,
        "휴업자": 0,
        "폐업자": 0,
        "미등록/기타": 0,
    }

    if not api_client.has_api_key:
        missing = missing_api_key_payload()
        env = _build_external_envelope(
            basis_year=basis_year,
            truncated=False,
            extra_caveats=[missing["message"]],
        )
        return {
            **env,
            **missing,
            "requested_count": len(business_numbers or []),
            "valid_count": len(valid_numbers),
            "invalid_numbers": invalid_numbers,
            "max_rows_applied": limit,
            "summary_counts": summary_counts,
            "rows": [],
        }

    if not valid_numbers:
        env = _build_external_envelope(
            basis_year=basis_year,
            truncated=False,
            extra_caveats=["조회 가능한 유효한 10자리 사업자등록번호가 없습니다."],
        )
        return {
            **env,
            "status": "no_valid_numbers",
            "requested_count": len(business_numbers or []),
            "valid_count": 0,
            "invalid_numbers": invalid_numbers,
            "max_rows_applied": limit,
            "summary_counts": summary_counts,
            "rows": [],
        }

    try:
        raw_rows = api_client.check_business_status(valid_numbers)
    except DataGoKrAPIError as exc:
        env = _build_external_envelope(
            basis_year=basis_year,
            truncated=False,
            extra_caveats=[str(exc)],
        )
        return {
            **env,
            "status": "error",
            "error_code": exc.code,
            "error_message": str(exc),
            "message": str(exc),
            "requested_count": len(business_numbers or []),
            "valid_count": len(valid_numbers),
            "invalid_numbers": invalid_numbers,
            "max_rows_applied": limit,
            "summary_counts": summary_counts,
            "rows": [],
        }

    normalized_rows: list[dict[str, Any]] = []
    for item in raw_rows:
        bucket = _classify_business_status(item)
        summary_counts[bucket] += 1
        normalized_rows.append(
            {
                "b_no": str(item.get("b_no") or "").strip(),
                "status_category": bucket,
                "b_stt": str(item.get("b_stt") or "").strip() or None,
                "b_stt_cd": str(item.get("b_stt_cd") or "").strip() or None,
                "tax_type": str(item.get("tax_type") or "").strip() or None,
                "tax_type_cd": str(item.get("tax_type_cd") or "").strip() or None,
                "end_dt": str(item.get("end_dt") or "").strip() or None,
                "utcc_yn": str(item.get("utcc_yn") or "").strip() or None,
                "tax_type_change_dt": str(item.get("tax_type_change_dt") or "").strip() or None,
            }
        )

    truncated = len(normalized_rows) > limit
    env = _build_external_envelope(
        basis_year=basis_year,
        truncated=truncated,
        extra_caveats=(
            ["형식이 잘못된 사업자등록번호가 제외되었습니다."] if invalid_numbers else None
        ),
    )
    return {
        **env,
        "status": "ok",
        "requested_count": len(business_numbers or []),
        "valid_count": len(valid_numbers),
        "invalid_numbers": invalid_numbers,
        "max_rows_applied": limit,
        "total_returned": len(normalized_rows),
        "summary_counts": summary_counts,
        "rows": normalized_rows[:limit],
    }


def _parse_bid_datetime(raw: Any) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y%m%d%H%M%S", "%Y%m%d%H%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=KST)
        except ValueError:
            continue
    return None


def _parse_bid_amount(raw: Any) -> int | None:
    if raw is None:
        return None
    s = re.sub(r"[^\d.]", "", str(raw).strip())
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def search_meal_bids(
    keyword: str = "학교급식",
    days: int = DEFAULT_BID_DAYS,
    region: str | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
    client: DataGoKrClient | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Search JoDalCheong Narajangteo goods bid notices (read-only, 1..7 day window)."""
    api_client = client or DataGoKrClient()
    ref_now = (now or datetime.now(KST)).astimezone(KST)
    basis_year = str(ref_now.year)
    clamped_days = _clamp_bid_days(days)
    limit = _clamp_max_rows(max_rows)
    kw = str(keyword or "학교급식").strip() or "학교급식"
    reg = str(region or "").strip() or None

    extra_caveats: list[str] = []
    if days is not None and int(days) != clamped_days:
        extra_caveats.append(f"조달청 API 조회 기간 제한(최대 7일)에 따라 days={days}를 {clamped_days}일로 보정했습니다.")

    if not api_client.has_api_key:
        missing = missing_api_key_payload()
        env = _build_external_envelope(
            basis_year=basis_year,
            truncated=False,
            extra_caveats=[*extra_caveats, missing["message"]],
        )
        return {
            **env,
            **missing,
            "keyword": kw,
            "days_applied": clamped_days,
            "region": reg,
            "max_rows_applied": limit,
            "total_matched": 0,
            "returned_rows": 0,
            "closing_soon_count": 0,
            "budget_summary": {"priced_count": 0, "min_krw": None, "max_krw": None, "total_krw": 0},
            "rows": [],
        }

    # Fetch slightly more rows only when region filtering client-side
    fetch_rows = min(100, limit * 2) if reg else limit
    try:
        items, total_count = api_client.search_meal_bids(
            keyword=kw,
            days=clamped_days,
            max_rows=fetch_rows,
            now=ref_now,
        )
    except DataGoKrAPIError as exc:
        env = _build_external_envelope(
            basis_year=basis_year,
            truncated=False,
            extra_caveats=[*extra_caveats, str(exc)],
        )
        return {
            **env,
            "status": "error",
            "error_code": exc.code,
            "error_message": str(exc),
            "message": str(exc),
            "keyword": kw,
            "days_applied": clamped_days,
            "region": reg,
            "max_rows_applied": limit,
            "total_matched": 0,
            "returned_rows": 0,
            "closing_soon_count": 0,
            "budget_summary": {"priced_count": 0, "min_krw": None, "max_krw": None, "total_krw": 0},
            "rows": [],
        }

    filtered: list[dict[str, Any]] = []
    closing_soon_count = 0
    amounts: list[int] = []
    for item in items:
        ntce_nm = str(item.get("bidNtceNm") or "").strip()
        ntce_instt = str(item.get("ntceInsttNm") or "").strip()
        dminstt = str(item.get("dminsttNm") or "").strip()
        rgn_nm = str(item.get("prtcptPsblRgnNm") or "").strip()

        if reg:
            haystack = " ".join((ntce_nm, ntce_instt, dminstt, rgn_nm))
            if reg not in haystack:
                continue

        close_dt = _parse_bid_datetime(item.get("bidClseDt"))
        closing_soon = bool(
            close_dt is not None
            and timedelta(0) <= (close_dt - ref_now) <= timedelta(hours=48)
        )
        if closing_soon:
            closing_soon_count += 1

        budget_amt = _parse_bid_amount(item.get("asignBdgtAmt"))
        presmpt_amt = _parse_bid_amount(item.get("presmptPrce"))
        effective_amt = budget_amt if budget_amt is not None else presmpt_amt
        if effective_amt is not None and effective_amt > 0:
            amounts.append(effective_amt)

        filtered.append(
            {
                "bid_notice_no": str(item.get("bidNtceNo") or "").strip() or None,
                "bid_notice_ord": str(item.get("bidNtceOrd") or "").strip() or None,
                "title": ntce_nm or None,
                "notice_institution": ntce_instt or None,
                "demand_institution": dminstt or None,
                "notice_dt": str(item.get("bidNtceDt") or "").strip() or None,
                "close_dt": str(item.get("bidClseDt") or "").strip() or None,
                "closing_soon": closing_soon,
                "assigned_budget_krw": budget_amt,
                "estimated_price_krw": presmpt_amt,
                "contract_method": str(item.get("cntrctCnclsMthdNm") or "").strip() or None,
                "detail_url": str(item.get("bidNtceDtlUrl") or "").strip() or None,
            }
        )

    truncated = len(filtered) > limit or (total_count > len(items) and len(filtered) >= limit)
    capped_rows = filtered[:limit]

    budget_summary = {
        "priced_count": len(amounts),
        "min_krw": min(amounts) if amounts else None,
        "max_krw": max(amounts) if amounts else None,
        "total_krw": sum(amounts),
    }

    env = _build_external_envelope(
        basis_year=basis_year,
        truncated=truncated,
        extra_caveats=extra_caveats or None,
    )
    return {
        **env,
        "status": "ok",
        "keyword": kw,
        "days_applied": clamped_days,
        "region": reg,
        "max_rows_applied": limit,
        "total_api_count": total_count,
        "total_matched": len(filtered),
        "returned_rows": len(capped_rows),
        "closing_soon_count": closing_soon_count,
        "budget_summary": budget_summary,
        "rows": capped_rows,
    }
