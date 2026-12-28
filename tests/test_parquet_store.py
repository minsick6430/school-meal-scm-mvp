"""Unit tests for v2.8.0 monthly zstd Parquet partition architecture."""
from __future__ import annotations

from pathlib import Path
import shutil
import sqlite3

from data_access.parquet_store import (
    load_manifest,
    read_meals_month,
    read_schedules_month,
    rebuild_month_manifest,
    upsert_meals_month,
    upsert_schedules_month,
)
from data_access.queries import list_available_months
from etl.export_db_to_parquet import export_db_to_parquet
from etl.fetch_neis_monthly import month_date_bounds


def test_month_date_bounds():
    assert month_date_bounds("2025-12") == ("20251201", "20251231")
    assert month_date_bounds("2026-02") == ("20260201", "20260228")
    assert month_date_bounds("202402") == ("20240201", "20240229")


def test_parquet_roundtrip_and_idempotent_upsert(tmp_path: Path):
    data_dir = tmp_path / "data"
    meal_rows = [
        {
            "neis_code": "7530123",
            "atpt_code": "J10",
            "meal_date": "20251215",
            "meal_code": "2",
            "mlsv_fgr": 500,
            "menu_raw": "감자국",
            "menu_clean": "감자국",
            "potato_signal": "explicit",
            "orplc_raw": "감자(국내산)",
            "orplc_clean": "감자(국내산)",
            "orplc_quality_flag": "detailed",
            "cal_kcal": 620.5,
            "load_dtm": "2025-12-15 10:00:00",
        },
        {
            "neis_code": "7530123",
            "atpt_code": "J10",
            "meal_date": "20251215",
            "meal_code": "2",
            "mlsv_fgr": 510,  # duplicate PK — newer row wins
            "menu_raw": "감자국(수정)",
            "menu_clean": "감자국",
            "potato_signal": "explicit",
            "orplc_raw": "감자(국내산)",
            "orplc_clean": "감자(국내산)",
            "orplc_quality_flag": "detailed",
            "cal_kcal": 630.0,
            "load_dtm": "2025-12-15 11:00:00",
        },
    ]
    n1 = upsert_meals_month("2025-12", meal_rows, data_dir=data_dir)
    assert n1 == 1
    n2 = upsert_meals_month("2025-12", [meal_rows[1]], data_dir=data_dir)
    assert n2 == 1

    df_m = read_meals_month("2025-12", data_dir=data_dir, office_code="J10")
    assert len(df_m) == 1
    assert int(df_m.iloc[0]["mlsv_fgr"]) == 510
    assert abs(float(df_m.iloc[0]["cal_kcal"]) - 630.0) < 1e-6

    sched_rows = [
        {
            "neis_code": "7530123",
            "atpt_code": "J10",
            "aa_ymd": "20251215",
            "api_result_code": "INFO-000",
            "is_normal_school_day": 1,
            "raw_row_count": 1,
            "event_names_json": "[]",
            "sbtr_types_json": "[]",
            "grade_flags_json": "{}",
            "meal_rule_summary": "정상",
            "breakfast_served": 0,
            "lunch_served": 1,
            "dinner_served": 0,
            "load_dtm": "2025-12-15 10:00:00",
        }
    ]
    assert upsert_schedules_month("2025-12", sched_rows, data_dir=data_dir) == 1
    assert upsert_schedules_month("2025-12", sched_rows, data_dir=data_dir) == 1
    df_s = read_schedules_month("2025-12", data_dir=data_dir)
    assert len(df_s) == 1

    manifest = rebuild_month_manifest("2025-12", data_dir=data_dir)
    assert manifest["months"] == ["2025-12"]
    part = manifest["partitions"]["2025-12"]
    assert part["meal_rows"] == 1 and part["meal_schools"] == 1
    assert part["sched_rows"] == 1 and part["sched_schools"] == 1
    assert part["offices"]["J10"]["meal_rows"] == 1
    assert load_manifest(data_dir)["months"] == ["2025-12"]


def test_export_db_to_parquet_nondestructive_and_list_months(tmp_path: Path):
    src_db = Path("data/scm_mvp.db")
    tmp_db = tmp_path / "test_scm.db"
    shutil.copy2(src_db, tmp_db)
    before_bytes = tmp_db.read_bytes()

    # Check row counts before export
    conn = sqlite3.connect(tmp_db)
    m_before = conn.execute("SELECT COUNT(*) FROM fact_meal_daily").fetchone()[0]
    s_before = conn.execute("SELECT COUNT(*) FROM fact_schedule_daily").fetchone()[0]
    conn.close()

    # Fallback mode (no manifest.json yet)
    empty_data_dir = tmp_path / "parquet_out"
    fb_months = list_available_months(db_path=str(tmp_db), data_dir=empty_data_dir)
    assert isinstance(fb_months, list)
    if m_before > 0 or s_before > 0:
        assert len(fb_months) >= 1

    # Dry run does not write files
    dry = export_db_to_parquet(db_path=tmp_db, data_dir=empty_data_dir, dry_run=True)
    assert dry["status"] == "DRY_RUN"
    assert not (empty_data_dir / "manifest.json").exists()

    # Real export is non-destructive and produces exact counts
    res = export_db_to_parquet(db_path=tmp_db, data_dir=empty_data_dir, dry_run=False)
    assert res["status"] == "SUCCESS"
    assert res["meal_rows_total"] == m_before
    assert res["sched_rows_total"] == s_before
    assert tmp_db.read_bytes() == before_bytes

    if res["months"]:
        m_from_manifest = list_available_months(db_path=str(tmp_db), data_dir=empty_data_dir)
        assert m_from_manifest == res["months"]


def test_nullable_pd_na_coercion_regression(tmp_path: Path):
    """Regression test for v2.8.1: pd.NA / None / NaN in Int64Dtype, float, and string columns."""
    import pandas as pd

    data_dir = tmp_path / "na_data"
    sched_df = pd.DataFrame(
        {
            "neis_code": ["7530123", "7530124"],
            "atpt_code": ["J10", pd.NA],
            "aa_ymd": ["20251220", "20251221"],
            "api_result_code": ["INFO-200", "INFO-000"],
            "is_normal_school_day": pd.Series([0, 1], dtype="Int64"),
            "raw_row_count": pd.Series([0, pd.NA], dtype="Int64"),
            "event_names_json": ["[]", None],
            "sbtr_types_json": ["[]", "[]"],
            "grade_flags_json": ["{}", "{}"],
            "meal_rule_summary": [None, pd.NA],
            "breakfast_served": pd.Series([pd.NA, 0], dtype="Int64"),
            "lunch_served": pd.Series([pd.NA, 1], dtype="Int64"),
            "dinner_served": pd.Series([None, pd.NA], dtype="Int64"),
            "load_dtm": ["2025-12-20 00:00:00", "2025-12-21 00:00:00"],
        }
    )
    assert upsert_schedules_month("2025-12", sched_df, data_dir=data_dir) == 2
    out_s = read_schedules_month("2025-12", data_dir=data_dir)
    assert len(out_s) == 2
    assert pd.isna(out_s.loc[out_s["neis_code"] == "7530123", "breakfast_served"].iloc[0])

    meal_df = pd.DataFrame(
        {
            "neis_code": ["7530123"],
            "atpt_code": ["J10"],
            "meal_date": ["20251220"],
            "meal_code": ["2"],
            "mlsv_fgr": pd.Series([pd.NA], dtype="Int64"),
            "menu_raw": ["밥"],
            "menu_clean": ["밥"],
            "potato_signal": ["none"],
            "orplc_raw": [pd.NA],
            "orplc_clean": [None],
            "orplc_quality_flag": ["detailed"],
            "cal_kcal": [float("nan")],
            "load_dtm": ["2025-12-20 00:00:00"],
        }
    )
    assert upsert_meals_month("2025-12", meal_df, data_dir=data_dir) == 1
    out_m = read_meals_month("2025-12", data_dir=data_dir)
    assert len(out_m) == 1
    assert pd.isna(out_m.iloc[0]["mlsv_fgr"])
    assert pd.isna(out_m.iloc[0]["cal_kcal"])


def test_collect_office_month_uses_real_neis_client(tmp_path: Path, monkeypatch=None):
    """Smoke test for v2.8.2: collect_office_month_to_parquet invokes real NeisReadOnlyClient without TypeError."""
    from unittest.mock import patch
    from etl.fetch_neis_monthly import collect_office_month_to_parquet

    db_path = tmp_path / "smoke.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE dim_school_bridge (
            schoolinfo_code TEXT PRIMARY KEY,
            atpt_code TEXT,
            sd_schul_code TEXT,
            school_level_code TEXT,
            is_meal_target INTEGER,
            match_status TEXT
        )
        """
    )
    conn.execute(
        "INSERT INTO dim_school_bridge VALUES ('S001', 'F10', '7380001', '02', 1, 'MATCHED')"
    )
    conn.commit()
    conn.close()

    class _FakeResp:
        status_code = 200
        def __init__(self, payload):
            self._payload = payload
        def raise_for_status(self):
            return None
        def json(self):
            return self._payload

    def _fake_get(url, params=None, timeout=15):
        if "SchoolSchedule" in url:
            return _FakeResp({
                "SchoolSchedule": [
                    {"head": [{"list_total_count": 1}, {"RESULT": {"CODE": "INFO-000", "MESSAGE": "정상"}}]},
                    {"row": [{"ATPT_OFCDC_SC_CODE": "F10", "SD_SCHUL_CODE": "7380001", "AA_YMD": "20261201", "EVENT_NM": "정상수업", "SBTR_DD_SC_NM": "해당없음"}]},
                ]
            })
        return _FakeResp({
            "mealServiceDietInfo": [
                {"head": [{"list_total_count": 1}, {"RESULT": {"CODE": "INFO-000", "MESSAGE": "정상"}}]},
                {"row": [{"ATPT_OFCDC_SC_CODE": "F10", "SD_SCHUL_CODE": "7380001", "MLSV_YMD": "20261201", "MMEAL_SC_CODE": "2", "MLSV_FGR": "320", "DDISH_NM": "쌀밥<br/>감자국", "ORPLC_INFO": "쌀 : 국내산", "CAL_INFO": "600.0 Kcal"}]},
            ]
        })

    data_dir = tmp_path / "pq"
    with patch("etl.fetch_neis.requests.get", side_effect=_fake_get):
        res = collect_office_month_to_parquet(
            year_month="2026-12",
            office_code="F10",
            db_path=db_path,
            data_dir=data_dir,
            workers=1,
            schedule_key="dummy_sched_key",
            meal_key="dummy_meal_key",
        )
    assert res["status"] == "SUCCESS", res
    assert res["schools_succeeded"] == 1
    assert res["meal_rows_written"] == 1
    assert res["sched_rows_written"] == 31
    assert (data_dir / "meals" / "2026-12.parquet").exists()
    assert (data_dir / "schedules" / "2026-12.parquet").exists()
    assert (data_dir / "manifest.json").exists()


def test_period_selector_meta_manifest_grouping(tmp_path: Path) -> None:
    """v2.9.0: get_period_selector_meta groups manifest months by year and marks 17/17 complete vs partial."""
    import json
    from data_access.queries import get_period_selector_meta

    data_dir = tmp_path / "pq"
    data_dir.mkdir(parents=True, exist_ok=True)
    offices_17 = {
        code: {"meal_rows": 10, "meal_schools": 2, "sched_rows": 20, "sched_schools": 2}
        for code in [
            "B10", "C10", "D10", "E10", "F10", "G10", "H10", "I10", "J10",
            "K10", "M10", "N10", "P10", "Q10", "R10", "S10", "T10",
        ]
    }
    manifest = {
        "schema_version": 1,
        "months": ["2025-11", "2025-12", "2026-12"],
        "partitions": {
            "2025-11": {"meal_rows": 500, "meal_schools": 100, "sched_rows": 800, "sched_schools": 100, "offices": {"B10": {"meal_rows": 500, "sched_rows": 800}}},
            "2025-12": {"meal_rows": 100691, "meal_schools": 11984, "sched_rows": 42019, "sched_schools": 11984, "offices": offices_17},
            "2026-12": {"meal_rows": 1234, "meal_schools": 210, "sched_rows": 2400, "sched_schools": 210, "offices": {"B10": {"meal_rows": 1000, "sched_rows": 1200}, "J10": {"meal_rows": 234, "sched_rows": 1200}}},
        },
    }
    (data_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    meta = get_period_selector_meta(data_dir=data_dir)
    assert meta["source"] == "manifest"
    assert meta["years"] == ["2025", "2026"]
    assert meta["months_by_year"]["2025"] == ["2025-11", "2025-12"]
    assert meta["months_by_year"]["2026"] == ["2026-12"]
    assert meta["default_ym"] == "2025-12"
    assert meta["partitions"]["2025-12"]["offices_count"] == 17
    assert meta["partitions"]["2025-12"]["is_complete"] is True
    assert meta["partitions"]["2026-12"]["offices_count"] == 2
    assert meta["partitions"]["2026-12"]["is_complete"] is False


def test_parquet_backed_tab3_tab4_tab5_queries(tmp_path: Path) -> None:
    """v2.9.0: Tab 3, Tab 4, and Tab 5 read selected_ym Parquet partitions dynamically."""
    from data_access.parquet_store import rebuild_month_manifest, upsert_meals_month, upsert_schedules_month
    from data_access.queries import (
        get_t3_available_periods,
        get_t3_mockup_bundle,
        get_t4_origin_summary,
        get_t5_quality_bundle,
        query_t4_meal_origin_page,
    )

    db_path = Path("data/scm_mvp.db")
    conn = sqlite3.connect(str(db_path))
    row = conn.execute(
        "SELECT sd_schul_code, atpt_code FROM dim_school_bridge "
        "WHERE sd_schul_code IS NOT NULL AND TRIM(sd_schul_code) != '' LIMIT 1"
    ).fetchone()
    conn.close()
    assert row is not None
    neis_code, atpt_code = str(row[0]).strip(), str(row[1]).strip()

    data_dir = tmp_path / "pq"
    upsert_meals_month(
        "2026-12",
        [
            {
                "neis_code": neis_code,
                "atpt_code": atpt_code,
                "meal_date": "20261215",
                "meal_code": "2",
                "mlsv_fgr": 450,
                "menu_raw": "현미밥<br/>김치찌개",
                "menu_clean": "현미밥, 김치찌개",
                "potato_signal": "",
                "orplc_raw": "쌀:국내산<br/>돼지고기:국내산",
                "orplc_clean": "쌀:국내산, 돼지고기:국내산",
                "orplc_quality_flag": "ok",
                "cal_kcal": 620.0,
                "load_dtm": "2026-12-28T00:00:00",
            },
            {
                "neis_code": neis_code,
                "atpt_code": atpt_code,
                "meal_date": "20261216",
                "meal_code": "2",
                "mlsv_fgr": 460,
                "menu_raw": "잡곡밥",
                "menu_clean": "잡곡밥",
                "potato_signal": "",
                "orplc_raw": "",
                "orplc_clean": "",
                "orplc_quality_flag": "missing",
                "cal_kcal": 580.0,
                "load_dtm": "2026-12-28T00:00:00",
            },
        ],
        data_dir=data_dir,
    )
    upsert_schedules_month(
        "2026-12",
        [
            {
                "neis_code": neis_code,
                "atpt_code": atpt_code,
                "aa_ymd": "20261215",
                "api_result_code": "INFO-000",
                "is_normal_school_day": 1,
                "raw_row_count": 1,
                "event_names_json": '["기말고사"]',
                "sbtr_types_json": '["해당없음"]',
                "grade_flags_json": "{}",
                "meal_rule_summary": "정상 급식",
                "breakfast_served": 0,
                "lunch_served": 1,
                "dinner_served": 0,
                "load_dtm": "2026-12-28T00:00:00",
            }
        ],
        data_dir=data_dir,
    )
    rebuild_month_manifest("2026-12", data_dir=data_dir)

    # Tab 3 reads 2026-12 Parquet partition
    t3_p = get_t3_available_periods("ALL", db_path=str(db_path), selected_ym="2026-12", data_dir=data_dir)
    assert t3_p["months"] == ["2026-12"]
    assert t3_p["default_week"].startswith("202612")
    t3_b = get_t3_mockup_bundle("ALL", "week", t3_p["default_week"], db_path=str(db_path), selected_ym="2026-12", data_dir=data_dir)
    assert t3_b["kpis"]["meal_rows_total"] == 2
    assert t3_b["kpis"]["normal_days"] == 1
    assert any(e["event_name"] == "기말고사" for e in t3_b["events"])

    # Tab 4 reads 2026-12 Parquet meal partition
    t4_s = get_t4_origin_summary(db_path=str(db_path), selected_ym="2026-12", data_dir=data_dir)
    assert t4_s["source"] == "parquet"
    assert t4_s["selected_ym"] == "2026-12"
    assert t4_s["total_count"] == 2
    assert t4_s["missing_count"] == 1
    t4_pg = query_t4_meal_origin_page(db_path=str(db_path), selected_ym="2026-12", data_dir=data_dir)
    assert t4_pg["total_filtered"] == 2

    # Tab 5 cards 3 & 4 read 2026-12 Parquet partition
    t5_b = get_t5_quality_bundle(db_path=str(db_path), selected_ym="2026-12", data_dir=data_dir)
    assert t5_b["selected_ym"] == "2026-12"
    assert t5_b["orplc_source"] == "parquet"
    assert t5_b["coverage_source"] == "parquet"
    assert t5_b["kpis"]["meal_total"] == 2
    assert t5_b["kpis"]["meal_with_orplc"] == 1
    assert t5_b["kpis"]["orplc_pct"] == 50.0
    assert t5_b["kpis"]["collected_schools"] == 1


def test_sqlite_fallback_when_parquet_missing_or_corrupt(tmp_path: Path) -> None:
    """v2.9.0: Missing or unreadable Parquet files fall back cleanly to SQLite without crashing."""
    from data_access.queries import (
        _load_meals_rows_for_period,
        _load_schedule_rows_for_period,
        get_t4_origin_summary,
    )

    db_path = Path("data/scm_mvp.db")
    empty_dir = tmp_path / "empty_pq"
    empty_dir.mkdir(parents=True, exist_ok=True)

    # Case 1: missing Parquet file -> falls back to sqlite
    _, m_src = _load_meals_rows_for_period("2025-12", ["neis_code", "meal_date", "meal_code"], db_path=str(db_path), data_dir=empty_dir)
    _, s_src = _load_schedule_rows_for_period("2025-12", ["neis_code", "aa_ymd", "is_normal_school_day"], db_path=str(db_path), data_dir=empty_dir)
    assert m_src == "sqlite"
    assert s_src == "sqlite"

    # Case 2: corrupt Parquet file -> falls back to sqlite
    corrupt_dir = tmp_path / "corrupt_pq"
    (corrupt_dir / "meals").mkdir(parents=True, exist_ok=True)
    (corrupt_dir / "meals" / "2025-12.parquet").write_bytes(b"NOT_A_VALID_PARQUET_FILE")
    t4_s = get_t4_origin_summary(db_path=str(db_path), selected_ym="2025-12", data_dir=corrupt_dir)
    assert t4_s["source"] == "sqlite"


def test_render_period_selector_bar_smoke() -> None:
    """v2.9.1: render_period_selector_bar executes cleanly without NameError (st imported)."""
    from contextlib import nullcontext
    from unittest.mock import MagicMock, patch
    import ui.components as comp

    fake_st = MagicMock()
    fake_st.session_state = {"selected_ym": "2025-12"}
    fake_st.container.return_value = nullcontext()
    fake_st.columns.side_effect = lambda weights, **kw: [nullcontext() for _ in weights]

    meta = {
        "years": ["2025", "2026"],
        "months": ["2025-12", "2026-12"],
        "months_by_year": {"2025": ["2025-12"], "2026": ["2026-12"]},
        "default_ym": "2025-12",
        "partitions": {
            "2025-12": {"offices_count": 17, "meal_rows": 100691, "is_complete": True},
            "2026-12": {"offices_count": 2, "meal_rows": 1234, "is_complete": False},
        },
    }
    with patch.object(comp, "st", fake_st), patch.object(comp, "render_html"):
        picked = comp.render_period_selector_bar(meta, key_prefix="t3")
    assert picked == "2025-12"
