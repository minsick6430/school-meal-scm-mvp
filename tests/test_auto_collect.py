"""Unit tests for v3.0.0 Safe Automated Monthly NEIS Collection."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import pandas as pd
import requests
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _ensure_stub_deps() -> None:
    """Allow running unit tests cleanly even in code-only sandboxes without db/fetch_neis/guardrails."""
    if "db" not in sys.modules:
        try:
            __import__("db")
        except ImportError:
            db_mod = types.ModuleType("db")
            db_mod.DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "scm_mvp.db"
            sys.modules["db"] = db_mod

    if "etl.fetch_neis" not in sys.modules:
        try:
            __import__("etl.fetch_neis")
        except ImportError:
            fn_mod = types.ModuleType("etl.fetch_neis")

            class NeisRateLimitError(RuntimeError):
                pass

            class NeisReadOnlyClient:
                def __init__(self, *args, **kwargs):
                    self.keys = {"SchoolSchedule": "stub", "mealServiceDietInfo": "stub"}
                    self.last_result_message = {}

                def fetch_schedule(self, atpt_code, neis_code, from_ymd, to_ymd):
                    return "INFO-200", []

                def fetch_meals(self, atpt_code, neis_code, from_ymd, to_ymd):
                    return "INFO-200", []

            def _load_office_bridge_sets(conn, atpt_code):
                return set(), 0, 0

            def aggregate_schedule_rows(atpt_code, neis_code, ymd, day_code, day_rows):
                return {
                    "neis_code": neis_code,
                    "atpt_code": atpt_code,
                    "aa_ymd": ymd,
                    "api_result_code": day_code,
                    "is_normal_school_day": 1,
                    "raw_row_count": len(day_rows),
                    "event_names": [],
                    "sbtr_types": [],
                    "grade_flags": {},
                    "meal_rule_summary": "정상" if day_code == "INFO-200" else "행사",
                    "breakfast_served": 0,
                    "lunch_served": 1,
                    "dinner_served": 0,
                }

            def iter_yyyymmdd(from_ymd, to_ymd):
                start = pd.Timestamp(from_ymd)
                end = pd.Timestamp(to_ymd)
                return [d.strftime("%Y%m%d") for d in pd.date_range(start, end, freq="D")]

            fn_mod.NeisRateLimitError = NeisRateLimitError
            fn_mod.NeisReadOnlyClient = NeisReadOnlyClient
            fn_mod._load_office_bridge_sets = _load_office_bridge_sets
            fn_mod.aggregate_schedule_rows = aggregate_schedule_rows
            fn_mod.iter_yyyymmdd = iter_yyyymmdd
            sys.modules["etl.fetch_neis"] = fn_mod

    if "etl.guardrails" not in sys.modules:
        try:
            __import__("etl.guardrails")
        except ImportError:
            gr_mod = types.ModuleType("etl.guardrails")
            gr_mod.classify_potato_signal = lambda x: "explicit" if "감자" in str(x) else "none"
            gr_mod.clean_menu_text = lambda x: str(x or "").strip()
            gr_mod.detect_orplc_quality_flag = lambda x: "detailed" if x else "unknown"
            gr_mod.enforce_meal_code = lambda x: str(x or "2").strip() or "2"
            gr_mod.normalize_origin_text = lambda x: str(x or "").strip()
            gr_mod.parse_nullable_float = lambda x: float(x) if str(x or "").strip() else None
            gr_mod.parse_nullable_int = lambda x: int(float(x)) if str(x or "").strip() else None
            sys.modules["etl.guardrails"] = gr_mod


_ensure_stub_deps()

from data_access import parquet_store as ps
from etl import fetch_neis_monthly as fm
from etl.fetch_neis import NeisRateLimitError


def _make_manifest(partitions: dict) -> dict:
    return {
        "schema_version": 1,
        "months": sorted(partitions.keys()),
        "partitions": partitions,
        "updated_at": "2026-12-28T00:00:00Z",
    }


def _complete_all_offices(status: str = "complete") -> dict:
    return {
        "offices": {
            off: {"meal_rows": 100, "meal_schools": 10, "sched_rows": 200, "sched_schools": 10, "status": status}
            for off in fm.ALL_OFFICES
        }
    }


class TestAutoQueue(unittest.TestCase):
    def test_queue_order_and_skip_baseline_and_completed(self):
        # 1) Verify exact priority months order & 2025-12 exclusion
        expected_months = (
            ["2026-12"]
            + [f"2026-{m:02d}" for m in range(11, 0, -1)]
            + [f"2025-{m:02d}" for m in range(11, 0, -1)]
        )
        self.assertEqual(list(fm.BACKFILL_PRIORITY_MONTHS), expected_months)
        self.assertNotIn("2025-12", fm.BACKFILL_PRIORITY_MONTHS)

        # 2) Legacy manifest for 2026-12 with only F10 & Q10 populated (no explicit status field)
        manifest = _make_manifest(
            {
                "2025-12": _complete_all_offices(),
                "2026-12": {
                    "offices": {
                        "F10": {"meal_rows": 15000, "meal_schools": 310, "sched_rows": 9000, "sched_schools": 310},
                        "Q10": {"meal_rows": 15637, "meal_schools": 820, "sched_rows": 20000, "sched_schools": 820},
                    }
                },
            }
        )
        # First remaining target in 2026-12 should be B10 (solo big office), NOT F10 or Q10
        targets = fm.select_auto_queue_targets(manifest, max_schools_per_run=2500)
        self.assertEqual(targets, [("2026-12", "B10")])

        # Mark remaining 2026-12 offices complete -> queue rolls to 2026-11
        manifest["partitions"]["2026-12"] = _complete_all_offices()
        targets_2026_11 = fm.select_auto_queue_targets(manifest, max_schools_per_run=2500)
        self.assertEqual(targets_2026_11, [("2026-11", "B10")])

        # Complete all of 2026 -> queue jumps straight over protected 2025-12 to 2025-11!
        for ym in ["2026-12"] + [f"2026-{m:02d}" for m in range(11, 0, -1)]:
            manifest["partitions"][ym] = _complete_all_offices()
        # Even if 2025-12 were missing, it must NEVER be queued automatically
        manifest["partitions"].pop("2025-12", None)
        targets_2025_11 = fm.select_auto_queue_targets(manifest, max_schools_per_run=2500)
        self.assertEqual(targets_2025_11, [("2025-11", "B10")])

        # Complete all priority months -> returns empty list (nothing_todo)
        for ym in fm.BACKFILL_PRIORITY_MONTHS:
            manifest["partitions"][ym] = _complete_all_offices()
        self.assertEqual(fm.select_auto_queue_targets(manifest), [])

    def test_remaining_15_offices_in_2026_12(self):
        manifest = _make_manifest(
            {
                "2026-12": {
                    "offices": {
                        "F10": {"meal_rows": 15000, "sched_rows": 9000},
                        "Q10": {"meal_rows": 15637, "sched_rows": 20000},
                    }
                }
            }
        )
        remaining = [off for off in fm.ALL_OFFICES if not fm._is_office_done(manifest["partitions"]["2026-12"]["offices"].get(off))]
        self.assertEqual(len(remaining), 15)
        self.assertNotIn("F10", remaining)
        self.assertNotIn("Q10", remaining)

    def test_big_office_solo_and_small_office_batching(self):
        # J10 alone even when max_schools_per_run is huge
        manifest_j10 = _make_manifest(
            {
                "2026-12": {
                    "offices": {
                        off: {"status": "complete", "meal_rows": 10}
                        for off in fm.ALL_OFFICES
                        if off not in {"J10", "I10", "T10"}
                    }
                }
            }
        )
        # When I10 is first and J10 is second, J10 must NOT be bundled with small offices
        targets_skip = fm.select_auto_queue_targets(manifest_j10, max_schools_per_run=10000)
        self.assertEqual(targets_skip, [("2026-12", "I10"), ("2026-12", "T10")])
        # When J10 is first, J10 MUST run solo even with a huge cap
        manifest_j10["partitions"]["2026-12"]["offices"]["I10"] = {"status": "complete", "meal_rows": 10}
        targets = fm.select_auto_queue_targets(manifest_j10, max_schools_per_run=10000)
        self.assertEqual(targets, [("2026-12", "J10")])

        # B10 alone
        manifest_b10 = _make_manifest({})
        targets_b = fm.select_auto_queue_targets(manifest_b10, max_schools_per_run=10000)
        self.assertEqual(targets_b, [("2026-12", "B10")])

        # Two small offices batch together when under cap
        manifest_small = _make_manifest(
            {
                "2026-12": {
                    "offices": {
                        off: {"status": "complete", "meal_rows": 10}
                        for off in fm.ALL_OFFICES
                        if off not in {"C10", "D10", "E10"}
                    }
                }
            }
        )
        batch = fm.select_auto_queue_targets(
            manifest_small,
            school_counts={"C10": 600, "D10": 450, "E10": 540},
            max_schools_per_run=1200,
        )
        self.assertEqual(batch, [("2026-12", "C10"), ("2026-12", "D10")])

        # Single small office when adding the 2nd would exceed cap
        batch_one = fm.select_auto_queue_targets(
            manifest_small,
            school_counts={"C10": 900, "D10": 450, "E10": 540},
            max_schools_per_run=1200,
        )
        self.assertEqual(batch_one, [("2026-12", "C10")])


class TestResilienceAndGracefulStop(unittest.TestCase):
    def test_error_337_graceful_stop_partial_save_and_exit_0(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            gh_out = Path(td) / "gh_output.txt"
            fake_db = Path(td) / "fake.db"
            fake_db.write_bytes(b"")

            class FakeClient:
                def __init__(self):
                    self.keys = {"SchoolSchedule": "k", "mealServiceDietInfo": "k"}
                    self.last_result_message = {}

                def fetch_schedule(self, atpt, code, fymd, tymd):
                    if code == "7000002":
                        raise NeisRateLimitError("NEIS API ERROR-337: daily limit reached")
                    return "INFO-000", [{"AA_YMD": "20261201", "EVENT_NM": "정상"}]

                def fetch_meals(self, atpt, code, fymd, tymd):
                    return "INFO-000", [
                        {
                            "SD_SCHUL_CODE": code,
                            "ATPT_OFCDC_SC_CODE": atpt,
                            "MLSV_YMD": "20261201",
                            "MMEAL_SC_CODE": "2",
                            "MLSV_FGR": "400",
                            "DDISH_NM": "감자국",
                            "ORPLC_INFO": "감자(국내산)",
                            "CAL_INFO": "600 Kcal",
                        }
                    ]

            with (
                patch.object(fm, "_load_target_codes_ro", return_value=(["7000001", "7000002", "7000003"], 0, 0)),
                patch.object(fm, "NeisReadOnlyClient", FakeClient),
            ):
                exit_code = fm.main(
                    [
                        "--year-month",
                        "2026-12",
                        "--office",
                        "C10",
                        "--db",
                        str(fake_db),
                        "--data-dir",
                        str(data_dir),
                        "--workers",
                        "1",
                        "--chunk-size",
                        "10",
                        "--github-output",
                        str(gh_out),
                    ]
                )

            self.assertEqual(exit_code, 0)
            out_text = gh_out.read_text(encoding="utf-8")
            self.assertIn("status=quota_paused", out_text)
            self.assertIn("last_error_code=ERROR-337", out_text)

            # Verify partial row from 7000001 was saved atomically
            df_m = ps.read_meals_month("2026-12", data_dir=data_dir)
            self.assertEqual(len(df_m), 1)
            self.assertEqual(df_m.iloc[0]["neis_code"], "7000001")

            manifest = ps.load_manifest(data_dir)
            off_meta = manifest["partitions"]["2026-12"]["offices"]["C10"]
            self.assertEqual(off_meta["status"], "quota_paused")
            self.assertEqual(off_meta["last_error_code"], "ERROR-337")
            self.assertIn("last_attempt_at", off_meta)
            self.assertIn("calls_used", off_meta)
            self.assertIn("rows_added", off_meta)
            self.assertEqual(off_meta["completed_codes"], ["7000001"])

    def test_info_200_no_retry_empty_verified(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            calls = {"sched": 0, "meal": 0}

            class EmptyClient:
                def __init__(self):
                    self.keys = {"SchoolSchedule": "k", "mealServiceDietInfo": "k"}
                    self.last_result_message = {}

                def fetch_schedule(self, atpt, code, fymd, tymd):
                    calls["sched"] += 1
                    return "INFO-200", []

                def fetch_meals(self, atpt, code, fymd, tymd):
                    calls["meal"] += 1
                    return "INFO-200", []

            with (
                patch.object(fm, "_load_target_codes_ro", return_value=(["8000001"], 0, 0)),
                patch.object(fm, "NeisReadOnlyClient", EmptyClient),
            ):
                res = fm.collect_office_month_to_parquet(
                    year_month="2026-12",
                    office_code="I10",
                    data_dir=data_dir,
                    workers=1,
                )

            self.assertEqual(res["manifest_status"], "empty_verified")
            self.assertEqual(res["status"], "SUCCESS")
            self.assertEqual(calls, {"sched": 1, "meal": 1})
            manifest = ps.load_manifest(data_dir)
            self.assertEqual(manifest["partitions"]["2026-12"]["offices"]["I10"]["status"], "empty_verified")

    def test_exponential_backoff_on_429_and_5xx(self):
        sleeps: list[float] = []
        attempts = {"n": 0}

        resp_429 = requests.Response()
        resp_429.status_code = 429
        resp_503 = requests.Response()
        resp_503.status_code = 503

        def flaky():
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise requests.HTTPError("HTTP 429", response=resp_429)
            if attempts["n"] == 2:
                raise requests.HTTPError("HTTP 503", response=resp_503)
            if attempts["n"] == 3:
                raise requests.Timeout("timed out")
            return "OK"

        result = fm.call_with_backoff(flaky, sleep_fn=sleeps.append)
        self.assertEqual(result, "OK")
        self.assertEqual(attempts["n"], 4)
        self.assertEqual(sleeps, [2.0, 4.0, 8.0])

        # ERROR-337 must NEVER retry
        rl_attempts = {"n": 0}
        rl_sleeps: list[float] = []

        def rate_limited():
            rl_attempts["n"] += 1
            raise NeisRateLimitError("ERROR-337")

        with self.assertRaises(NeisRateLimitError):
            fm.call_with_backoff(rate_limited, sleep_fn=rl_sleeps.append)
        self.assertEqual(rl_attempts["n"], 1)
        self.assertEqual(rl_sleeps, [])

    def test_atomic_write_rollback_safety_on_error(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            original_row = {
                "neis_code": "7000001",
                "atpt_code": "C10",
                "meal_date": "20261201",
                "meal_code": "2",
                "mlsv_fgr": 500,
                "menu_raw": "쌀밥",
                "menu_clean": "쌀밥",
                "potato_signal": "none",
                "orplc_raw": "쌀(국내산)",
                "orplc_clean": "쌀(국내산)",
                "orplc_quality_flag": "detailed",
                "cal_kcal": 550.0,
                "load_dtm": "2026-12-01 00:00:00",
            }
            ps.upsert_meals_month("2026-12", [original_row], data_dir=data_dir)
            ps.rebuild_month_manifest("2026-12", data_dir=data_dir)

            target_pq = data_dir / "meals" / "2026-12.parquet"
            target_mf = data_dir / "manifest.json"
            pq_before = target_pq.read_bytes()
            mf_before = target_mf.read_bytes()

            # Simulate crash during pq.write_table -> original file preserved, no .tmp left behind
            with patch.object(ps.pq, "write_table", side_effect=RuntimeError("disk full")):
                with self.assertRaises(RuntimeError):
                    ps.upsert_meals_month("2026-12", [{**original_row, "mlsv_fgr": 999}], data_dir=data_dir)
            self.assertEqual(target_pq.read_bytes(), pq_before)
            self.assertEqual(list((data_dir / "meals").glob("*.tmp")), [])

            # Simulate crash during os.replace on manifest -> original manifest preserved, no .tmp left behind
            with patch.object(ps.os, "replace", side_effect=OSError("rename failed")):
                with self.assertRaises(OSError):
                    ps.write_manifest_atomic({"schema_version": 1, "months": [], "partitions": {}}, data_dir=data_dir)
            self.assertEqual(target_mf.read_bytes(), mf_before)
            self.assertEqual(list(data_dir.glob("*.tmp")), [])

    def test_dry_run_zero_writes_zero_api_calls(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            gh_out = Path(td) / "gh_output.txt"
            fake_db = Path(td) / "fake.db"
            fake_db.write_bytes(b"")

            class BoomClient:
                def __init__(self, *args, **kwargs):
                    raise AssertionError("NEIS API client must never be constructed during --dry-run")

            with (
                patch.object(fm, "_load_target_codes_ro", return_value=(["7000001", "7000002"], 0, 0)),
                patch.object(fm, "NeisReadOnlyClient", BoomClient),
            ):
                exit_code = fm.main(
                    [
                        "--auto-queue",
                        "--dry-run",
                        "--db",
                        str(fake_db),
                        "--data-dir",
                        str(data_dir),
                        "--github-output",
                        str(gh_out),
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertFalse(data_dir.exists())
            self.assertIn("status=dry_run", gh_out.read_text(encoding="utf-8"))

    def test_workflow_yaml_chaining_and_safety(self):
        wf_path = PROJECT_ROOT / ".github" / "workflows" / "neis_monthly_collect.yml"
        data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))

        # Handle PyYAML interpreting top-level `on:` as boolean True
        triggers = data.get("on") if "on" in data else data.get(True)
        self.assertIsInstance(triggers, dict)
        self.assertEqual(triggers["schedule"], [{"cron": "30 17 * * *"}])
        self.assertIn("workflow_dispatch", triggers)
        dispatch_inputs = triggers["workflow_dispatch"]["inputs"]
        for key in ("ym", "office_code", "dry_run"):
            self.assertIn(key, dispatch_inputs)

        # Concurrency guard
        self.assertEqual(
            data["concurrency"],
            {"group": "neis-monthly-collect", "cancel-in-progress": False},
        )

        # Chained jobs check
        jobs = data["jobs"]
        self.assertIn("collect_slot_1", jobs)
        self.assertIn("collect_slot_2", jobs)
        self.assertEqual(jobs["collect_slot_1"]["timeout-minutes"], 25)
        self.assertEqual(jobs["collect_slot_2"]["timeout-minutes"], 25)

        slot2 = jobs["collect_slot_2"]
        self.assertEqual(slot2["needs"], "collect_slot_1")
        cond = str(slot2.get("if", ""))
        self.assertIn("success()", cond)
        self.assertIn("needs.collect_slot_1.outputs.status == 'complete'", cond)
        self.assertIn("needs.collect_slot_1.outputs.status == 'empty_verified'", cond)

        # Verify rebase retry loop exists in both jobs
        wf_text = wf_path.read_text(encoding="utf-8")
        self.assertGreaterEqual(wf_text.count("git pull --rebase origin main"), 2)


if __name__ == "__main__":
    unittest.main()
