"""Nationwide School Code Matching Bridge (v1.1.1): schoolinfo_code <-> NEIS (atpt_code, sd_schul_code).

Fetches NEIS schoolInfo in bulk across the 17 시도교육청 (NOT 12,012 individual calls),
safely migrates dim_school_bridge in-place, runs a deterministic 4-stage 1-to-1 matching
pipeline (no silent forced guesses), writes ambiguous/unmatched diagnostics to CSV,
checks verified6 empirical targets, and records an audit entry in etl_audit_log.

Usage examples:
    python etl/build_school_bridge.py --dry-run
    python etl/build_school_bridge.py --office J10
    python etl/build_school_bridge.py
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from typing import Any

from dotenv import load_dotenv
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import DEFAULT_DB_PATH, get_connection, init_schema
from etl.guardrails import clean_postal_code

load_dotenv(PROJECT_ROOT / ".env")

NEIS_SCHOOL_INFO_URL = "https://open.neis.go.kr/hub/schoolInfo"
DEFAULT_PAGE_SIZE = 1000
MAX_PAGES_PER_OFFICE = 20
DEFAULT_PAUSE_SEC = 0.2
DEFAULT_REVIEW_CSV = PROJECT_ROOT / "data" / "bridge_review.csv"

EDU_OFFICES: list[tuple[str, str, str]] = [
    ("B10", "서울특별시교육청", "서울"),
    ("C10", "부산광역시교육청", "부산"),
    ("D10", "대구광역시교육청", "대구"),
    ("E10", "인천광역시교육청", "인천"),
    ("F10", "광주광역시교육청", "광주"),
    ("G10", "대전광역시교육청", "대전"),
    ("H10", "울산광역시교육청", "울산"),
    ("I10", "세종특별자치시교육청", "세종"),
    ("J10", "경기도교육청", "경기"),
    ("K10", "강원특별자치도교육청", "강원"),
    ("M10", "충청북도교육청", "충북"),
    ("N10", "충청남도교육청", "충남"),
    ("P10", "전북특별자치도교육청", "전북"),
    ("Q10", "전라남도교육청", "전남"),
    ("R10", "경상북도교육청", "경북"),
    ("S10", "경상남도교육청", "경남"),
    ("T10", "제주특별자치도교육청", "제주"),
]

# Handle legacy and short 시도교육청 names cleanly
EDU_OFFICE_NAME_TO_CODE: dict[str, str] = {}
for _code, _full, _short in EDU_OFFICES:
    EDU_OFFICE_NAME_TO_CODE[_full] = _code
    EDU_OFFICE_NAME_TO_CODE[_short] = _code
EDU_OFFICE_NAME_TO_CODE.update(
    {
        "전라북도교육청": "P10",
        "전북교육청": "P10",
        "강원도교육청": "K10",
        "강원교육청": "K10",
        "서울교육청": "B10",
        "부산교육청": "C10",
        "대구교육청": "D10",
        "인천교육청": "E10",
        "광주교육청": "F10",
        "대전교육청": "G10",
        "울산교육청": "H10",
        "세종교육청": "I10",
        "세종시교육청": "I10",
        "경기교육청": "J10",
        "충북교육청": "M10",
        "충남교육청": "N10",
        "전남교육청": "Q10",
        "경북교육청": "R10",
        "경남교육청": "S10",
        "제주교육청": "T10",
    }
)

VERIFIED6_EXPECTED: dict[str, tuple[str, str]] = {
    "이천고등학교": ("J10", "7530112"),
    "지도중학교": ("J10", "7621034"),
    "가내초등학교": ("J10", "7631209"),
    "고양국제고등학교": ("J10", "7530977"),
    "서울한남초등학교": ("B10", "7061086"),
    "상산고등학교": ("P10", "8321090"),
}

MIGRATION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("match_status", "TEXT"),
    ("match_method", "TEXT"),
    ("neis_school_name", "TEXT"),
    ("neis_org_rdnzc", "TEXT"),
    ("neis_matched_at", "TEXT"),
)


class NeisRateLimitError(RuntimeError):
    """Raised when NEIS returns ERROR-337 (daily traffic limit exceeded)."""


def _redact_secret(text: str, secret: str) -> str:
    masked = str(text)
    if secret and len(secret) >= 4:
        masked = masked.replace(secret, "***REDACTED***")
    return masked


def resolve_atpt_code(
    ju_org_nm: str | None,
    existing_atpt: str | None = None,
    region_patched: str | None = None,
) -> str | None:
    """Resolve NEIS ATPT_OFCDC_SC_CODE from 교육청명 (handling 2026 전남광주통합특별시교육청 first)."""
    raw = str(ju_org_nm or "").strip()
    compact = re.sub(r"\s+", "", raw)

    if compact:
        # 1. Explicit parenthetical merged-office markers MUST be checked before substring matching
        if "(전남)" in compact:
            return "Q10"
        if "(광주)" in compact:
            return "F10"

        # 2. Merged office without parenthetical: disambiguate using region_patched
        if "전남광주통합특별시" in compact:
            reg_compact = re.sub(r"\s+", "", str(region_patched or ""))
            if "광주광역시" in reg_compact or reg_compact.startswith("광주"):
                return "F10"
            return "Q10"

        # 3. Direct 전남 without explicit (광주) marker
        if "전남" in compact and "(광주)" not in compact:
            return "Q10"

        # 4. Exact lookup
        if raw in EDU_OFFICE_NAME_TO_CODE:
            return EDU_OFFICE_NAME_TO_CODE[raw]
        if compact in EDU_OFFICE_NAME_TO_CODE:
            return EDU_OFFICE_NAME_TO_CODE[compact]

        # 5. Longest-first substring match
        for name, code in sorted(EDU_OFFICE_NAME_TO_CODE.items(), key=lambda kv: len(kv[0]), reverse=True):
            if name in compact:
                return code

    if existing_atpt and str(existing_atpt).strip():
        return str(existing_atpt).strip()
    return None


def normalize_school_level(level_code: str | None, neis_knd_nm: str | None = None, school_name: str | None = None) -> str:
    """Normalize school level to '초' / '중' / '고' / '특수' / '기타'."""
    lc = str(level_code or "").strip()
    if lc == "02":
        return "초"
    if lc in {"03", "25"}:
        return "중"
    if lc == "04":
        return "고"

    knd = str(neis_knd_nm or "").strip()
    if "초등학교" in knd or "초등" in knd:
        return "초"
    if "중학교" in knd:
        return "중"
    if "고등학교" in knd or "고등" in knd:
        return "고"
    if "특수" in knd:
        return "특수"

    nm = str(school_name or "").strip()
    if "초등학교" in nm or nm.endswith("초"):
        return "초"
    if "중학교" in nm or nm.endswith("중"):
        return "중"
    if "고등학교" in nm or nm.endswith("고"):
        return "고"
    return "기타"


def extract_region_token(region_or_addr: str | None) -> str:
    """Extract normalized 시군구 token (e.g., '이천시', '용산구', '고양시') from address or region text."""
    if not region_or_addr:
        return ""
    cleaned_addr = str(region_or_addr).strip()
    cleaned_addr = re.sub(r"^전남광주통합특별시\s*", "", cleaned_addr)
    tokens = cleaned_addr.split()
    for tok in tokens:
        if tok.endswith(("시", "군", "구")) and not tok.endswith(("특별시", "광역시", "특별자치시")):
            return tok
    if "세종" in str(region_or_addr):
        return "세종"
    return tokens[-1] if tokens else ""


def normalize_name_safe(name: str | None) -> str:
    """Normalize school name for Pass 3 while strictly preserving 분교장, 캠퍼스, 부설방송통신 markers."""
    if not name:
        return ""
    cleaned = re.sub(r"\s+", "", str(name).strip())
    # Strip benign punctuation & middle-dot variants only — keep Korean qualifiers (분교장, 캠퍼스, 부설방송통신, etc.)
    cleaned = re.sub(r"[·•ㆍ‧∙・․\.\-\(\)\[\]]", "", cleaned)
    return cleaned.upper()


def ensure_bridge_columns(conn: sqlite3.Connection) -> list[str]:
    """Safely add missing nullable bridge-match columns via PRAGMA table_info (never drops data)."""
    existing = {str(row[1]) for row in conn.execute("PRAGMA table_info(dim_school_bridge)").fetchall()}
    added: list[str] = []
    for col_name, col_type in MIGRATION_COLUMNS:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE dim_school_bridge ADD COLUMN {col_name} {col_type}")
            added.append(col_name)
    if added:
        conn.commit()
    return added


def ensure_edu_offices_seeded(conn: sqlite3.Connection) -> None:
    for code, full_nm, short_nm in EDU_OFFICES:
        region_nm = full_nm.replace("교육청", "")
        conn.execute(
            """
            INSERT OR IGNORE INTO ref_edu_office_map (atpt_code, ju_org_nm, region_name, short_name)
            VALUES (?, ?, ?, ?)
            """,
            (code, full_nm, region_nm, short_nm),
        )
    conn.commit()


def fetch_office_school_info(
    atpt_code: str,
    api_key: str,
    page_size: int = DEFAULT_PAGE_SIZE,
    max_pages: int = MAX_PAGES_PER_OFFICE,
    pause_sec: float = DEFAULT_PAUSE_SEC,
    timeout_sec: int = 15,
) -> list[dict[str, Any]]:
    """Fetch all NEIS schoolInfo rows for one 시도교육청 with pIndex pagination."""
    rows_all: list[dict[str, Any]] = []
    for p_index in range(1, max_pages + 1):
        params = {
            "KEY": api_key,
            "Type": "json",
            "pIndex": p_index,
            "pSize": page_size,
            "ATPT_OFCDC_SC_CODE": atpt_code,
        }
        try:
            resp = requests.get(NEIS_SCHOOL_INFO_URL, params=params, timeout=timeout_sec)
            resp.raise_for_status()
            payload = resp.json()
        except requests.RequestException as exc:
            raise requests.RequestException(_redact_secret(str(exc), api_key)) from None

        if "RESULT" in payload:
            code = payload["RESULT"].get("CODE", "UNKNOWN")
            if code == "ERROR-337":
                raise NeisRateLimitError(f"NEIS ERROR-337: 일일 트래픽 제한 도달 ({atpt_code} pIndex={p_index})")
            if code == "INFO-200":
                break
            raise RuntimeError(f"NEIS API error ({atpt_code}): {code} {payload['RESULT'].get('MESSAGE', '')}")

        blocks = payload.get("schoolInfo", [])
        if not blocks or len(blocks) < 2:
            break

        head = blocks[0].get("head", [])
        result_code = "INFO-000"
        total_count: int | None = None
        for item in head:
            if "RESULT" in item:
                result_code = item["RESULT"].get("CODE", "INFO-000")
            if "list_total_count" in item:
                try:
                    total_count = int(item["list_total_count"])
                except (ValueError, TypeError):
                    total_count = None

        if result_code == "ERROR-337":
            raise NeisRateLimitError(f"NEIS ERROR-337: 일일 트래픽 제한 도달 ({atpt_code} pIndex={p_index})")

        page_rows = blocks[1].get("row", [])
        if not page_rows:
            break

        for r in page_rows:
            r["ORG_RDNZC"] = clean_postal_code(r.get("ORG_RDNZC")) or ""
            rows_all.append(r)

        if len(page_rows) < page_size:
            break
        if total_count is not None and len(rows_all) >= total_count:
            break
        if pause_sec > 0:
            time.sleep(pause_sec)

    return rows_all


def _prepare_neis_record(raw: dict[str, Any]) -> dict[str, Any]:
    atpt = str(raw.get("ATPT_OFCDC_SC_CODE", "")).strip()
    sd_code = str(raw.get("SD_SCHUL_CODE", "")).strip()
    nm = str(raw.get("SCHUL_NM", "")).strip()
    knd = str(raw.get("SCHUL_KND_SC_NM", "")).strip()
    addr = str(raw.get("ORG_RDNMA", "")).strip()
    lctn = str(raw.get("LCTN_SC_NM", "")).strip()
    postal = clean_postal_code(raw.get("ORG_RDNZC"))
    return {
        "atpt_code": atpt,
        "sd_schul_code": sd_code,
        "school_name": nm,
        "school_name_norm": normalize_name_safe(nm),
        "level": normalize_school_level(None, knd, nm),
        "region_token": extract_region_token(addr) or extract_region_token(lctn),
        "addr": addr,
        "postal": postal,
    }


def match_schools_deterministic(
    db_schools: list[dict[str, Any]],
    neis_raw_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    """Run deterministic 4-stage matching pipeline without silent forced guesses.

    Returns:
        (matched_updates, review_rows, stats)
    """
    neis_records = [_prepare_neis_record(r) for r in neis_raw_rows if r.get("ATPT_OFCDC_SC_CODE") and r.get("SD_SCHUL_CODE")]

    unmatched_db: dict[str, dict[str, Any]] = {}
    for row in db_schools:
        sc = str(row["schoolinfo_code"]).strip()
        if not sc:
            continue
        atpt = resolve_atpt_code(row.get("ju_org_nm"), row.get("atpt_code"), row.get("region_patched"))
        nm = str(row.get("school_name") or "").strip()
        unmatched_db[sc] = {
            **row,
            "schoolinfo_code": sc,
            "resolved_atpt": atpt or "",
            "school_name": nm,
            "school_name_norm": normalize_name_safe(nm),
            "level": normalize_school_level(row.get("school_level_code"), None, nm),
            "region_token": extract_region_token(row.get("region_patched")),
        }

    unmatched_neis: dict[tuple[str, str], dict[str, Any]] = {
        (r["atpt_code"], r["sd_schul_code"]): r for r in neis_records
    }
    used_neis: set[tuple[str, str]] = set()
    matched_updates: list[dict[str, Any]] = []
    stats = {
        "MATCH_EXACT_3KEY": 0,
        "MATCH_UNIQUE_2KEY": 0,
        "MATCH_NORMALIZED": 0,
        "REVIEW_REQUIRED": 0,
        "UNMATCHED": 0,
    }

    def _run_unique_pass(method: str, db_key_fn, neis_key_fn) -> None:
        db_buckets: dict[tuple[Any, ...], list[str]] = defaultdict(list)
        neis_buckets: dict[tuple[Any, ...], list[tuple[str, str]]] = defaultdict(list)

        for sc, d in unmatched_db.items():
            k = db_key_fn(d)
            if k is not None:
                db_buckets[k].append(sc)

        for nk, n in unmatched_neis.items():
            if nk in used_neis:
                continue
            k = neis_key_fn(n)
            if k is not None:
                neis_buckets[k].append(nk)

        to_remove_db: list[str] = []
        for k, sc_list in db_buckets.items():
            n_list = neis_buckets.get(k, [])
            if len(sc_list) == 1 and len(n_list) == 1:
                sc = sc_list[0]
                nk = n_list[0]
                n = unmatched_neis[nk]
                matched_updates.append(
                    {
                        "schoolinfo_code": sc,
                        "atpt_code": n["atpt_code"],
                        "sd_schul_code": n["sd_schul_code"],
                        "match_status": "MATCHED",
                        "match_method": method,
                        "neis_school_name": n["school_name"],
                        "neis_org_rdnzc": n["postal"],
                    }
                )
                stats[method] += 1
                used_neis.add(nk)
                to_remove_db.append(sc)

        for sc in to_remove_db:
            unmatched_db.pop(sc, None)

    # Pass 1: exact (atpt_code, region_token, school_name)
    _run_unique_pass(
        "MATCH_EXACT_3KEY",
        lambda d: (d["resolved_atpt"], d["region_token"], d["school_name"])
        if d["resolved_atpt"] and d["region_token"] and d["school_name"]
        else None,
        lambda n: (n["atpt_code"], n["region_token"], n["school_name"])
        if n["atpt_code"] and n["region_token"] and n["school_name"]
        else None,
    )

    # Pass 2: unique (atpt_code, level, school_name) on both remaining unmatched sides
    _run_unique_pass(
        "MATCH_UNIQUE_2KEY",
        lambda d: (d["resolved_atpt"], d["level"], d["school_name"])
        if d["resolved_atpt"] and d["school_name"]
        else None,
        lambda n: (n["atpt_code"], n["level"], n["school_name"])
        if n["atpt_code"] and n["school_name"]
        else None,
    )

    # Pass 3: unique normalized name + atpt_code + level (preserving 분교장/캠퍼스/부설방송통신)
    _run_unique_pass(
        "MATCH_NORMALIZED",
        lambda d: (d["resolved_atpt"], d["level"], d["school_name_norm"])
        if d["resolved_atpt"] and d["school_name_norm"]
        else None,
        lambda n: (n["atpt_code"], n["level"], n["school_name_norm"])
        if n["atpt_code"] and n["school_name_norm"]
        else None,
    )

    # Pass 4: REVIEW_REQUIRED (2+ candidates) vs UNMATCHED (0 candidates)
    cand_index: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for nk, n in unmatched_neis.items():
        if nk not in used_neis:
            cand_index[(n["atpt_code"], n["school_name_norm"])].append(n)

    review_rows: list[dict[str, Any]] = []
    for sc, d in sorted(unmatched_db.items()):
        cands = cand_index.get((d["resolved_atpt"], d["school_name_norm"]), [])
        status = "REVIEW_REQUIRED" if len(cands) >= 1 else "UNMATCHED"
        stats[status] += 1
        review_rows.append(
            {
                "schoolinfo_code": sc,
                "school_name": d["school_name"],
                "ju_org_nm": d.get("ju_org_nm") or "",
                "atpt_code_resolved": d["resolved_atpt"],
                "region_patched": d.get("region_patched") or "",
                "school_level_code": d.get("school_level_code") or "",
                "is_meal_target": d.get("is_meal_target", 1),
                "match_status": status,
                "candidate_count": len(cands),
                "candidate_codes": " | ".join(f"{c['atpt_code']}/{c['sd_schul_code']}" for c in cands[:5]),
                "candidate_names": " | ".join(c["school_name"] for c in cands[:5]),
                "candidate_addrs": " | ".join(c["addr"] for c in cands[:5]),
            }
        )

    return matched_updates, review_rows, stats


def write_review_csv(review_rows: list[dict[str, Any]], review_csv_path: Path) -> None:
    review_csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "schoolinfo_code",
        "school_name",
        "ju_org_nm",
        "atpt_code_resolved",
        "region_patched",
        "school_level_code",
        "is_meal_target",
        "match_status",
        "candidate_count",
        "candidate_codes",
        "candidate_names",
        "candidate_addrs",
    ]
    with review_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(review_rows)


def apply_bridge_updates(
    conn: sqlite3.Connection,
    matched_updates: list[dict[str, Any]],
    review_rows: list[dict[str, Any]],
) -> None:
    """Persist matched NEIS codes and review/unmatched statuses safely (preserving is_meal_target=0)."""
    for m in matched_updates:
        conn.execute(
            """
            UPDATE dim_school_bridge
            SET atpt_code = ?,
                sd_schul_code = ?,
                postal_code_clean = COALESCE(?, postal_code_clean),
                match_status = ?,
                match_method = ?,
                neis_school_name = ?,
                neis_org_rdnzc = ?,
                neis_matched_at = datetime('now'),
                updated_at = datetime('now')
            WHERE schoolinfo_code = ?
            """,
            (
                m["atpt_code"],
                m["sd_schul_code"],
                m["neis_org_rdnzc"],
                m["match_status"],
                m["match_method"],
                m["neis_school_name"],
                m["neis_org_rdnzc"],
                m["schoolinfo_code"],
            ),
        )

    for r in review_rows:
        resolved_atpt = str(r.get("atpt_code_resolved") or "").strip() or None
        conn.execute(
            """
            UPDATE dim_school_bridge
            SET atpt_code = CASE
                    WHEN sd_schul_code IS NULL AND ? IS NOT NULL THEN ?
                    ELSE atpt_code
                END,
                match_status = ?,
                match_method = NULL,
                updated_at = datetime('now')
            WHERE schoolinfo_code = ?
            """,
            (resolved_atpt, resolved_atpt, r["match_status"], r["schoolinfo_code"]),
        )
    conn.commit()


def check_verified6_matches(matched_updates: list[dict[str, Any]]) -> dict[str, Any]:
    by_name: dict[str, tuple[str, str]] = {
        m["neis_school_name"]: (m["atpt_code"], m["sd_schul_code"]) for m in matched_updates
    }
    hits: list[str] = []
    misses: list[dict[str, Any]] = []
    for name, expected in VERIFIED6_EXPECTED.items():
        actual = by_name.get(name)
        if actual == expected:
            hits.append(name)
        else:
            misses.append({"school": name, "expected": f"{expected[0]}/{expected[1]}", "actual": actual})
    return {"matched": len(hits), "total": len(VERIFIED6_EXPECTED), "hits": hits, "misses": misses}


def build_bridge(
    db_path: Path | str = DEFAULT_DB_PATH,
    review_csv_path: Path | str = DEFAULT_REVIEW_CSV,
    office: str | None = None,
    pause_sec: float = DEFAULT_PAUSE_SEC,
    dry_run: bool = False,
) -> dict[str, Any]:
    api_key = os.getenv("NEIS_SCHOOL_INFO_KEY", "").strip()
    offices = (
        [o for o in EDU_OFFICES if o[0] == office.upper()]
        if office
        else list(EDU_OFFICES)
    )
    if office and not offices:
        raise ValueError(f"Unknown ATPT_OFCDC_SC_CODE: {office}")

    if dry_run:
        return {
            "status": "DRY_RUN",
            "env_keys": {"NEIS_SCHOOL_INFO_KEY": "SET" if api_key else "MISSING"},
            "db_path": str(db_path),
            "review_csv": str(review_csv_path),
            "pause_sec": pause_sec,
            "offices_count": len(offices),
            "offices": [{"code": c, "name": n} for c, n, _ in offices],
        }

    if not api_key:
        raise EnvironmentError("NEIS_SCHOOL_INFO_KEY가 .env에 설정되지 않았습니다.")

    conn = get_connection(db_path)
    init_schema(conn)
    added_cols = ensure_bridge_columns(conn)
    ensure_edu_offices_seeded(conn)

    neis_all_rows: list[dict[str, Any]] = []
    offices_fetched: list[dict[str, Any]] = []
    try:
        for idx, (code, name, _) in enumerate(offices):
            rows = fetch_office_school_info(code, api_key, pause_sec=pause_sec)
            neis_all_rows.extend(rows)
            offices_fetched.append({"code": code, "name": name, "rows": len(rows)})
            if pause_sec > 0 and idx < len(offices) - 1:
                time.sleep(pause_sec)
    except NeisRateLimitError as exc:
        err_msg = _redact_secret(str(exc), api_key)
        conn.execute(
            """
            INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
            VALUES ('build_school_bridge', 'RATE_LIMITED', ?, 0, 1, ?)
            """,
            (len(neis_all_rows), json.dumps({"error": err_msg, "offices_fetched": offices_fetched}, ensure_ascii=False)),
        )
        conn.commit()
        conn.close()
        return {"status": "RATE_LIMITED", "error": err_msg, "offices_fetched": offices_fetched}

    db_rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT schoolinfo_code, atpt_code, sd_schul_code, school_name,
                   school_level_code, is_meal_target, ju_org_nm, region_patched
            FROM dim_school_bridge
            """
        ).fetchall()
    ]

    matched_updates, review_rows, stats = match_schools_deterministic(db_rows, neis_all_rows)
    apply_bridge_updates(conn, matched_updates, review_rows)
    write_review_csv(review_rows, Path(review_csv_path))
    verified6 = check_verified6_matches(matched_updates)

    summary = {
        "status": "SUCCESS",
        "db_path": str(db_path),
        "review_csv": str(review_csv_path),
        "migrated_columns_added": added_cols,
        "offices_fetched_count": len(offices_fetched),
        "neis_rows_fetched": len(neis_all_rows),
        "db_schools_total": len(db_rows),
        "matched_total": len(matched_updates),
        "stats": stats,
        "verified6_check": verified6,
    }
    conn.execute(
        """
        INSERT INTO etl_audit_log (pipeline_name, status, records_read, records_written, warnings_count, details_json)
        VALUES ('build_school_bridge', 'SUCCESS', ?, ?, ?, ?)
        """,
        (
            len(neis_all_rows),
            len(matched_updates),
            stats["REVIEW_REQUIRED"] + stats["UNMATCHED"],
            json.dumps(summary, ensure_ascii=False),
        ),
    )
    conn.commit()
    conn.close()
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build nationwide schoolinfo_code <-> NEIS bridge across 17 시도교육청."
    )
    parser.add_argument("--dry-run", action="store_true", help="Check key status (SET/MISSING) and list 17 offices.")
    parser.add_argument("--office", default=None, help="Optional single ATPT_OFCDC_SC_CODE (e.g., J10).")
    parser.add_argument("--pause", type=float, default=DEFAULT_PAUSE_SEC, help="Delay seconds between calls (default: 0.2).")
    parser.add_argument("--review-csv", default=str(DEFAULT_REVIEW_CSV), help="Path for diagnostic review CSV.")
    parser.add_argument("--db-path", default=None, help="SQLite DB path (default: SCM_DB_PATH or data/scm_mvp.db).")
    args = parser.parse_args(argv)

    env_db = os.getenv("SCM_DB_PATH", "").strip()
    db_path = Path(args.db_path) if args.db_path else (Path(env_db) if env_db else DEFAULT_DB_PATH)

    summary = build_bridge(
        db_path=db_path,
        review_csv_path=args.review_csv,
        office=args.office,
        pause_sec=args.pause,
        dry_run=args.dry_run,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
