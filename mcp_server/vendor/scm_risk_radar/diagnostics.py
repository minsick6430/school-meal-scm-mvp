"""Dry-run & live-API readiness diagnostics (schema keys, required fields, secret masking)."""
from __future__ import annotations

from datetime import date, datetime
import json
from typing import Any, Literal
from urllib.parse import quote

import httpx

from .clients.kamis_client import DATA_GO_KR_PRICE_DATASET_ID, DATA_GO_KR_PRICE_URL
from .config import (
    ALL_SECRET_ENV_VARS,
    KST,
    REDACTED_TOKEN,
    RadarConfig,
    mask_secret,
    mask_secrets,
)
from .models.schemas import DailyRiskReport
from .scoring.daily_radar import DailyRiskRadar

CheckStatus = Literal["PASS", "WARN", "FAIL"]

MANDATORY_TOP_KEYS: tuple[str, ...] = (
    "schema_version",
    "basis_year",
    "basis_date",
    "generated_at",
    "status",
    "source_backend",
    "truncated",
    "data_caveats",
    "scope",
    "summary",
    "weather_delivery_risk",
    "price_surge_risk",
    "mcp_join_keys",
)

MANDATORY_WEATHER_KEYS: tuple[str, ...] = (
    "source_mode",
    "delivery_peak_window_kst",
    "metrics",
    "sub_scores",
    "alerts",
)

MANDATORY_PRICE_KEYS: tuple[str, ...] = (
    "source_mode",
    "monitored_count",
    "valid_count",
    "surge_alert_count",
    "items",
)

MANDATORY_ITEM_KEYS: tuple[str, ...] = (
    "item_code",
    "item_name",
    "category_code",
    "unit_basis",
    "alert_level",
    "anomaly_flag",
)


def _check_secret_masking(config: RadarConfig, report_json: str) -> dict[str, Any]:
    """Verify raw, decoded, and percent-encoded variants of DATA_GO_KR_API_KEY are masked."""
    synthetic_probes = {
        "DATA_GO_KR_API_KEY": "probeDataGoKr+Key/99==",
    }

    failures: list[str] = []
    for env_name, probe in synthetic_probes.items():
        encoded = quote(probe, safe="")
        sample = f"{env_name}={probe}&enc={encoded}"
        masked_single = mask_secret(sample, probe)
        if probe in masked_single or encoded in masked_single or REDACTED_TOKEN not in masked_single:
            failures.append(f"mask_secret failed for {env_name}")

    combined_sample = " ".join(
        f"{k}={v} enc={quote(v, safe='')}" for k, v in synthetic_probes.items()
    )
    masked_all = mask_secrets(combined_sample, synthetic_probes, include_env=False)
    for env_name, probe in synthetic_probes.items():
        if probe in masked_all or quote(probe, safe="") in masked_all:
            failures.append(f"mask_secrets failed for {env_name}")

    # Verify zero leakage of any configured secret in report JSON & config repr
    cfg_repr = repr(config)
    for secret in config.secret_values():
        encoded = quote(secret, safe="")
        if secret in report_json or encoded in report_json:
            failures.append("Configured secret leaked in serialized report JSON")
        if secret in cfg_repr or encoded in cfg_repr:
            failures.append("Configured secret leaked in RadarConfig repr")

    return {
        "status": "FAIL" if failures else "PASS",
        "checked_env_vars": list(ALL_SECRET_ENV_VARS),
        "configured_secret_count": len(config.secret_values()),
        "failures": failures,
    }


def _check_schema_and_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Inspect response envelope keys, section keys, item fields, and Pydantic round-trip."""
    missing_top = [k for k in MANDATORY_TOP_KEYS if k not in payload]
    weather_obj = payload.get("weather_delivery_risk") or {}
    price_obj = payload.get("price_surge_risk") or {}
    missing_weather = [k for k in MANDATORY_WEATHER_KEYS if k not in weather_obj]
    missing_price = [k for k in MANDATORY_PRICE_KEYS if k not in price_obj]

    missing_item_fields: list[str] = []
    missing_comparison_counts = {"price_krw": 0, "wow_pct": 0, "mom_pct": 0, "vs_normal_pct": 0}
    items = price_obj.get("items") or []
    for idx, item in enumerate(items):
        for k in MANDATORY_ITEM_KEYS:
            if k not in item:
                missing_item_fields.append(f"items[{idx}].{k}")
        for comp_key in missing_comparison_counts:
            if item.get(comp_key) is None:
                missing_comparison_counts[comp_key] += 1

    pydantic_error: str | None = None
    try:
        DailyRiskReport.model_validate(payload)
    except Exception as exc:  # pragma: no cover - defensive guard
        pydantic_error = str(exc)

    has_hard_failure = bool(
        missing_top or missing_weather or missing_price or missing_item_fields or pydantic_error
    )
    has_warn = (
        not has_hard_failure
        and len(items) > 0
        and any(cnt > 0 for cnt in missing_comparison_counts.values())
    )

    return {
        "status": "FAIL" if has_hard_failure else ("WARN" if has_warn else "PASS"),
        "missing_top_keys": missing_top,
        "missing_weather_keys": missing_weather,
        "missing_price_keys": missing_price,
        "missing_item_fields": missing_item_fields,
        "pydantic_valid": pydantic_error is None,
        "pydantic_error": pydantic_error,
        "item_count": len(items),
        "missing_comparison_counts": missing_comparison_counts,
    }


def run_diagnostics(
    config: RadarConfig,
    *,
    office_code: str = "B10",
    target_date: date | str | None = None,
    now_kst: datetime | None = None,
    kma_transport: httpx.BaseTransport | None = None,
    kamis_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Run read-only readiness diagnostics covering DATA_GO_KR_API_KEY, sources, schema, and masking."""
    ref_now = (
        now_kst.astimezone(KST)
        if now_kst is not None and now_kst.tzinfo is not None
        else (now_kst.replace(tzinfo=KST) if now_kst is not None else datetime.now(tz=KST))
    )

    radar = DailyRiskRadar(
        config,
        kma_transport=kma_transport,
        kamis_transport=kamis_transport,
    )
    report = radar.generate_report(
        office_code=office_code,
        target_date=target_date,
        now_kst=ref_now,
    )
    payload = report.model_dump(mode="json")
    serialized = config.mask(json.dumps(payload, ensure_ascii=False))

    # 1) Single-key credentials check (DATA_GO_KR_API_KEY only)
    creds_missing: list[str] = []
    if not config.has_data_go_kr_credentials:
        creds_missing.append("DATA_GO_KR_API_KEY")

    if config.mode == "live" and creds_missing:
        creds_status: CheckStatus = "FAIL"
    elif config.mode == "auto" and creds_missing:
        creds_status = "WARN"
    else:
        creds_status = "PASS"

    credentials_check = {
        "status": creds_status,
        "requested_mode": config.mode,
        "data_go_kr_api_key_set": config.has_data_go_kr_credentials,
        "missing_env_vars": creds_missing,
    }

    # 2) Source execution check (KMA & data.go.kr 15156057 price API)
    w_sec = report.weather_delivery_risk
    p_sec = report.price_surge_risk

    def _source_status(source_mode: str, error_code: str | None) -> CheckStatus:
        if source_mode == "unavailable" or error_code is not None:
            return "FAIL"
        if config.mode == "live" and source_mode != "live_api":
            return "FAIL"
        if config.mode == "auto" and source_mode == "mock":
            return "WARN"
        return "PASS"

    kma_check = {
        "status": _source_status(w_sec.source_mode, w_sec.error_code),
        "source_mode": w_sec.source_mode,
        "base_date": w_sec.base_date,
        "base_time": w_sec.base_time,
        "min_temp_c": w_sec.metrics.min_temp_c,
        "total_sno_24h_cm": w_sec.metrics.total_sno_24h_cm,
        "total_pcp_24h_mm": w_sec.metrics.total_pcp_24h_mm,
        "error_code": w_sec.error_code,
        "error_message": w_sec.error_message,
    }

    kamis_check = {
        "status": _source_status(p_sec.source_mode, p_sec.error_code),
        "dataset_id": DATA_GO_KR_PRICE_DATASET_ID,
        "endpoint": DATA_GO_KR_PRICE_URL,
        "source_mode": p_sec.source_mode,
        "price_as_of_date": p_sec.price_as_of_date,
        "fallback_days_back": p_sec.fallback_days_back,
        "monitored_count": p_sec.monitored_count,
        "valid_count": p_sec.valid_count,
        "anomaly_count": p_sec.anomaly_count,
        "error_code": p_sec.error_code,
        "error_message": p_sec.error_message,
    }

    # 3) Schema & required fields check
    schema_check = _check_schema_and_fields(payload)

    # 4) Secret masking check
    masking_check = _check_secret_masking(config, serialized)

    all_statuses = [
        credentials_check["status"],
        kma_check["status"],
        kamis_check["status"],
        schema_check["status"],
        masking_check["status"],
    ]
    if "FAIL" in all_statuses:
        overall: CheckStatus = "FAIL"
    elif "WARN" in all_statuses:
        overall = "WARN"
    else:
        overall = "PASS"

    result = {
        "diagnostic_version": "1.1.0",
        "checked_at": ref_now.isoformat(timespec="seconds"),
        "overall_status": overall,
        "office_code": report.scope.office_code,
        "basis_date": report.basis_date,
        "report_status": report.status,
        "source_backend": report.source_backend,
        "daily_risk_score": report.summary.daily_risk_score,
        "risk_level": report.summary.risk_level,
        "checks": {
            "credentials": credentials_check,
            "kma_source": kma_check,
            "kamis_source": kamis_check,
            "schema_validation": schema_check,
            "secret_masking": masking_check,
        },
        "data_caveats": report.data_caveats,
    }
    return json.loads(config.mask(json.dumps(result, ensure_ascii=False)))


def format_diagnostics_markdown(diag: dict[str, Any]) -> str:
    """Format diagnostics payload into a concise Korean Markdown checklist."""
    checks = diag["checks"]
    lines = [
        f"# `scm-risk-radar` 진단 리포트 (`{diag['overall_status']}`)",
        "",
        f"- **점검 시각(KST)**: `{diag['checked_at']}` | **권역**: `{diag['office_code']}` | **기준일**: `{diag['basis_date']}`",
        f"- **리포트 상태**: `{diag['report_status']}` (`{diag['source_backend']}`) | **종합 점수**: `{diag['daily_risk_score']}` (`{diag['risk_level']}`)",
        "",
        "| 점검 항목 | 판정 | 상세 |",
        "| :--- | :---: | :--- |",
        f"| 환경변수(`.env`) | **{checks['credentials']['status']}** | 누락: {', '.join(checks['credentials']['missing_env_vars']) or '없음'} (mode=`{checks['credentials']['requested_mode']}`) |",
        f"| 기상청(KMA) 소스 | **{checks['kma_source']['status']}** | mode=`{checks['kma_source']['source_mode']}`, base=`{checks['kma_source']['base_date']}/{checks['kma_source']['base_time']}`, err=`{checks['kma_source']['error_code'] or 'none'}` |",
        f"| 도매가격(15156057) 소스 | **{checks['kamis_source']['status']}** | mode=`{checks['kamis_source']['source_mode']}`, as_of=`{checks['kamis_source']['price_as_of_date']}`, valid={checks['kamis_source']['valid_count']}/{checks['kamis_source']['monitored_count']}, err=`{checks['kamis_source']['error_code'] or 'none'}` |",
        f"| 응답 스키마·필수필드 | **{checks['schema_validation']['status']}** | pydantic={checks['schema_validation']['pydantic_valid']}, items={checks['schema_validation']['item_count']}, 누락키={len(checks['schema_validation']['missing_top_keys']) + len(checks['schema_validation']['missing_weather_keys']) + len(checks['schema_validation']['missing_price_keys'])} |",
        f"| 시크릿 마스킹(`DATA_GO_KR_API_KEY`) | **{checks['secret_masking']['status']}** | 검사키: {', '.join(checks['secret_masking']['checked_env_vars'])}, 실패={len(checks['secret_masking']['failures'])} |",
        "",
        "## `data_caveats`",
    ]
    for caveat in diag.get("data_caveats", []):
        lines.append(f"- {caveat}")
    lines.append("")
    return "\n".join(lines)
