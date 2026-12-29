"""Unit, isolation, envelope contract, and secret-masking tests for Group C tools."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sys
from urllib.parse import quote

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp_server.group_c import (
    GROUP_C_MAX_ITEMS_HARD_CAP,
    get_daily_scm_risk,
    get_ingredient_price_alerts,
)
from mcp_server.vendor.scm_risk_radar.config import KST, RadarConfig

MANDATORY_ENVELOPE_KEYS = {
    "basis_year",
    "source_backend",
    "data_caveats",
    "truncated",
    "status",
    "mcp_join_keys",
}


def _sample_kma_evening_2000_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "response": {
                "header": {"resultCode": "00", "resultMsg": "NORMAL_SERVICE"},
                "body": {
                    "items": {
                        "item": [
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261229", "fcstTime": "2100", "category": "TMP", "fcstValue": "-2"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261229", "fcstTime": "2100", "category": "PTY", "fcstValue": "0"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261229", "fcstTime": "2100", "category": "PCP", "fcstValue": "강수없음"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261229", "fcstTime": "2100", "category": "SNO", "fcstValue": "적설없음"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0500", "category": "TMP", "fcstValue": "-11"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0500", "category": "TMN", "fcstValue": "-11.0"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0500", "category": "PTY", "fcstValue": "3"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0500", "category": "PCP", "fcstValue": "2.0mm"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0500", "category": "SNO", "fcstValue": "3.5cm"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0900", "category": "TMP", "fcstValue": "-6"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0900", "category": "PTY", "fcstValue": "0"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0900", "category": "PCP", "fcstValue": "강수없음"},
                            {"baseDate": "20261229", "baseTime": "2000", "fcstDate": "20261230", "fcstTime": "0900", "category": "SNO", "fcstValue": "적설없음"},
                        ]
                    }
                },
            }
        },
    )


def _sample_at_15156057_response(request: httpx.Request) -> httpx.Response:
    item_cd = request.url.params.get("cond[item_cd::EQ]", "")
    rows_by_item: dict[str, list[dict[str, str]]] = {
        "224": [
            # 1 week ago & latest: 쥬키니 (10kg) vs 애호박 (20개) -> must pin 쥬키니 (per_kg)
            {
                "exmn_ymd": "20261222", "se_cd": "02", "ctgry_cd": "200",
                "item_cd": "224", "item_nm": "호박", "vrty_cd": "02", "vrty_nm": "쥬키니",
                "grd_cd": "04", "grd_nm": "상품", "sgg_cd": "1101",
                "unit": "kg", "unit_sz": "10", "exmn_dd_prc": "12000", "exmn_dd_cnvs_prc": "12000",
            },
            {
                "exmn_ymd": "20261229", "se_cd": "02", "ctgry_cd": "200",
                "item_cd": "224", "item_nm": "호박", "vrty_cd": "02", "vrty_nm": "쥬키니",
                "grd_cd": "04", "grd_nm": "상품", "sgg_cd": "1101",
                "unit": "kg", "unit_sz": "10", "exmn_dd_prc": "16500", "exmn_dd_cnvs_prc": "16500",
            },
            {
                "exmn_ymd": "20261229", "se_cd": "02", "ctgry_cd": "200",
                "item_cd": "224", "item_nm": "호박", "vrty_cd": "01", "vrty_nm": "애호박",
                "grd_cd": "04", "grd_nm": "상품", "sgg_cd": "1101",
                "unit": "개", "unit_sz": "20", "exmn_dd_prc": "30000", "exmn_dd_cnvs_prc": "30000",
            },
        ],
        "231": [
            {
                "exmn_ymd": "20261222", "se_cd": "02", "ctgry_cd": "200",
                "item_cd": "231", "item_nm": "무", "vrty_cd": "03", "vrty_nm": "월동",
                "grd_cd": "04", "grd_nm": "상품", "sgg_cd": "1101",
                "unit": "kg(그물망)", "unit_sz": "20", "exmn_dd_prc": "16000", "exmn_dd_cnvs_prc": "16000",
            },
            {
                "exmn_ymd": "20261229", "se_cd": "02", "ctgry_cd": "200",
                "item_cd": "231", "item_nm": "무", "vrty_cd": "03", "vrty_nm": "월동",
                "grd_cd": "04", "grd_nm": "상품", "sgg_cd": "1101",
                "unit": "kg(그물망)", "unit_sz": "20", "exmn_dd_prc": "19200", "exmn_dd_cnvs_prc": "19200",
            },
        ],
        "152": [
            {
                "exmn_ymd": "20261222", "se_cd": "02", "ctgry_cd": "100",
                "item_cd": "152", "item_nm": "감자", "vrty_cd": "01", "vrty_nm": "수미",
                "grd_cd": "04", "grd_nm": "상품", "sgg_cd": "1101",
                "unit": "kg", "unit_sz": "20", "exmn_dd_prc": "38000", "exmn_dd_cnvs_prc": "38000",
            },
            {
                "exmn_ymd": "20261229", "se_cd": "02", "ctgry_cd": "100",
                "item_cd": "152", "item_nm": "감자", "vrty_cd": "01", "vrty_nm": "수미",
                "grd_cd": "04", "grd_nm": "상품", "sgg_cd": "1101",
                "unit": "kg", "unit_sz": "20", "exmn_dd_prc": "44000", "exmn_dd_cnvs_prc": "44000",
            },
        ],
    }
    rows = rows_by_item.get(item_cd, [])
    if not rows:
        return httpx.Response(
            200,
            json={"response": {"header": {"resultCode": "03", "resultMsg": "NO_DATA"}}},
        )
    return httpx.Response(
        200,
        json={
            "response": {
                "header": {"resultCode": "0", "resultMsg": "정상"},
                "body": {"totalCount": len(rows), "items": {"item": rows}},
            }
        },
    )


def test_vendor_meta_and_dockerfiles_in_sync() -> None:
    meta_path = REPO_ROOT / "mcp_server" / "vendor" / "VENDOR_META.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["upstream_repo"] == "minsick6430/SCM-RISK-RADAR"
    assert meta["pinned_commit"] == "6328a60"

    root_df = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    mcp_df = (REPO_ROOT / "mcp_server" / "Dockerfile").read_text(encoding="utf-8")
    assert root_df == mcp_df
    assert "SCM_RADAR_MODE=live" in root_df
    assert "python-dotenv" in root_df


def test_group_c_defaults_to_live_and_never_falls_back_to_mock_when_key_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATA_GO_KR_API_KEY", raising=False)
    monkeypatch.delenv("SCM_RADAR_MODE", raising=False)

    daily = get_daily_scm_risk(office_code="B10", date="2026-12-29")
    assert MANDATORY_ENVELOPE_KEYS.issubset(daily.keys())
    assert daily["status"] == "error"
    assert daily["source_backend"] == "unavailable"
    assert daily["error_code"] == "MISSING_API_KEY"
    assert daily["summary"]["daily_risk_score"] is None
    assert daily["truncated"] is False

    alerts = get_ingredient_price_alerts(office_code="B10", date="2026-12-29")
    assert MANDATORY_ENVELOPE_KEYS.issubset(alerts.keys())
    assert alerts["status"] == "error"
    assert alerts["source_backend"] == "unavailable"
    assert alerts["error_code"] == "MISSING_API_KEY"
    assert alerts["items"] == []


def test_group_c_invalid_inputs_return_isolated_error_without_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_GO_KR_API_KEY", "dummy-key")
    monkeypatch.delenv("SCM_RADAR_MODE", raising=False)

    bad_office = get_daily_scm_risk(office_code="Z99", date="2026-12-29")
    assert bad_office["status"] == "error"
    assert bad_office["error_code"] == "INVALID_OFFICE_CODE"
    assert MANDATORY_ENVELOPE_KEYS.issubset(bad_office.keys())

    bad_date = get_ingredient_price_alerts(office_code="B10", date="2026/12/29")
    assert bad_date["status"] == "error"
    assert bad_date["error_code"] == "INVALID_DATE"
    assert MANDATORY_ENVELOPE_KEYS.issubset(bad_date.keys())


def test_group_c_live_happy_path_variety_pinning_display_names_and_max_items_cap() -> None:
    cfg = RadarConfig(data_go_kr_api_key="LIVE_PORTAL_KEY+123==", mode="live")
    now = datetime(2026, 12, 29, 20, 30, tzinfo=KST)

    daily = get_daily_scm_risk(
        office_code="B10",
        date="2026-12-29",
        config=cfg,
        now_kst=now,
        kma_transport=httpx.MockTransport(lambda req: _sample_kma_evening_2000_response()),
        kamis_transport=httpx.MockTransport(_sample_at_15156057_response),
    )
    assert MANDATORY_ENVELOPE_KEYS.issubset(daily.keys())
    assert daily["status"] == "ok"
    assert daily["source_backend"] == "live_api"
    assert daily["basis_year"] == 2026
    assert daily["weather_delivery_risk"]["forecast_window_kst"] == (
        "2026-12-29T21:00+09:00/2026-12-30T09:00+09:00"
    )
    assert daily["summary"]["daily_risk_score"] is not None

    display_names = {item["display_name"] for item in daily["price_surge_risk"]["items"]}
    assert {"호박(쥬키니)", "무(월동)", "감자(수미)"}.issubset(display_names)

    # Price alerts tool: price-only path, max_items truncation, and hard cap <= 50
    alerts_capped = get_ingredient_price_alerts(
        office_code="B10",
        date="2026-12-29",
        max_items=2,
        config=cfg,
        now_kst=now,
        kamis_transport=httpx.MockTransport(_sample_at_15156057_response),
    )
    assert MANDATORY_ENVELOPE_KEYS.issubset(alerts_capped.keys())
    assert alerts_capped["status"] == "ok"
    assert alerts_capped["source_backend"] == "live_api"
    assert alerts_capped["total_matched"] == 3
    assert alerts_capped["returned_count"] == 2
    assert alerts_capped["truncated"] is True
    assert alerts_capped["items"][0]["display_name"] == "호박(쥬키니)"
    assert alerts_capped["items"][0]["normalized_price_per_kg"] == 1650.0
    assert alerts_capped["items"][0]["wow_pct"] == 37.5

    # Hard cap clamp check
    alerts_hard = get_ingredient_price_alerts(
        office_code="B10",
        date="2026-12-29",
        max_items=999,
        config=cfg,
        now_kst=now,
        kamis_transport=httpx.MockTransport(_sample_at_15156057_response),
    )
    assert alerts_hard["returned_count"] <= GROUP_C_MAX_ITEMS_HARD_CAP


def test_group_c_partial_isolation_and_secret_masking() -> None:
    secret_key = "SUPER_SECRET_PORTAL_KEY+999=="
    cfg = RadarConfig(data_go_kr_api_key=secret_key, mode="live", max_retries=0)
    now = datetime(2026, 12, 29, 20, 30, tzinfo=KST)

    # KMA fails with HTTP 200 resultCode=30 echoing secret, while aT price succeeds
    def kma_fail(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "response": {
                    "header": {
                        "resultCode": "30",
                        "resultMsg": f"BAD_KEY:{secret_key}:{quote(secret_key, safe='')}",
                    }
                }
            },
        )

    daily = get_daily_scm_risk(
        office_code="B10",
        date="2026-12-29",
        config=cfg,
        now_kst=now,
        kma_transport=httpx.MockTransport(kma_fail),
        kamis_transport=httpx.MockTransport(_sample_at_15156057_response),
    )
    assert daily["status"] == "partial"
    assert daily["source_backend"] == "hybrid"
    assert daily["weather_delivery_risk"]["source_mode"] == "unavailable"
    assert daily["weather_delivery_risk"]["error_code"] == "30"
    assert daily["summary"]["delivery_risk_score"] is None
    assert daily["summary"]["price_risk_score"] is not None
    assert daily["summary"]["weights"] == {"delivery": 0.0, "price": 1.0}

    dumped_daily = json.dumps(daily, ensure_ascii=False)
    assert secret_key not in dumped_daily
    assert quote(secret_key, safe="") not in dumped_daily

    # Price alerts tool is completely unaffected by KMA outage (does not call KMA at all)
    alerts = get_ingredient_price_alerts(
        office_code="B10",
        date="2026-12-29",
        config=cfg,
        now_kst=now,
        kamis_transport=httpx.MockTransport(_sample_at_15156057_response),
    )
    assert alerts["status"] == "ok"
    assert alerts["source_backend"] == "live_api"
    dumped_alerts = json.dumps(alerts, ensure_ascii=False)
    assert secret_key not in dumped_alerts
    assert quote(secret_key, safe="") not in dumped_alerts
