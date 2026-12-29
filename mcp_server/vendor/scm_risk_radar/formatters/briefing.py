"""Daily briefing formatters: Korean Markdown summary, UTF-8-SIG CSV, and batch JSON."""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Any, Sequence

from ..models.schemas import DailyRiskReport, IngredientPriceAlertItem

UTF8_BOM = "\ufeff"

CSV_COLUMNS: tuple[str, ...] = (
    "basis_date",
    "office_code",
    "office_name",
    "region_hub",
    "status",
    "source_backend",
    "daily_risk_score",
    "risk_level",
    "delivery_risk_score",
    "price_risk_score",
    "min_temp_c",
    "total_sno_24h_cm",
    "total_pcp_24h_mm",
    "black_ice_risk_flag",
    "top_surge_item_1",
    "top_surge_item_2",
    "top_surge_item_3",
    "primary_driver",
    "recommended_action",
    "data_caveats_count",
)


def sort_reports_by_risk(reports: Sequence[DailyRiskReport]) -> list[DailyRiskReport]:
    """Sort reports descending by daily_risk_score (None last), tie-breaking by office_code."""
    return sorted(
        reports,
        key=lambda r: (
            r.summary.daily_risk_score is None,
            -(r.summary.daily_risk_score if r.summary.daily_risk_score is not None else -1.0),
            r.scope.office_code,
        ),
    )


def _fmt_score(val: float | None) -> str:
    return f"{val:.1f}" if val is not None else "N/A"


def _fmt_temp(val: float | None) -> str:
    return f"{val:.1f}°C" if val is not None else "N/A"


def _fmt_pct(val: float | None) -> str:
    return f"{val:+.1f}%" if val is not None else "-"


def _fmt_krw(val: float | None) -> str:
    return f"{val:,.0f}원" if val is not None else "-"


def _top_surge_items(report: DailyRiskReport, limit: int = 3) -> list[IngredientPriceAlertItem]:
    valid = [
        item
        for item in report.price_surge_risk.items
        if not item.anomaly_flag and item.price_krw is not None
    ]
    valid.sort(
        key=lambda item: (
            item.item_risk_score if item.item_risk_score is not None else -1.0,
            item.composite_surge_pct if item.composite_surge_pct is not None else -1.0,
        ),
        reverse=True,
    )
    return valid[:limit]


_UNIT_ONLY_KIND_RE = re.compile(r"^\s*\d+(?:\.\d+)?\s*(?:kg|g|개|구|포기|단|판)\s*$", re.IGNORECASE)
_PAREN_UNIT_RE = re.compile(r"\([^)]*\)")


def format_item_display_name(item: IngredientPriceAlertItem) -> str:
    """Format item display label with variety name (e.g. ``호박(쥬키니)``, ``배추(월동)``).

    Avoids redundant labels such as ``양파(양파)`` or pure-unit ``쌀(20kg)``.
    """
    base_name = item.item_name.strip()
    raw_kind = item.kind_name.strip()
    if not raw_kind:
        return base_name

    cleaned_kind = _PAREN_UNIT_RE.sub("", raw_kind).strip()
    if not cleaned_kind or cleaned_kind == base_name or _UNIT_ONLY_KIND_RE.match(cleaned_kind):
        return base_name
    return f"{base_name}({cleaned_kind})"


def _format_surge_cell(item: IngredientPriceAlertItem | None) -> str:
    if item is None:
        return ""
    wow = f"WoW {item.wow_pct:+.1f}%" if item.wow_pct is not None else "WoW -"
    score = f"{item.item_risk_score:.1f}" if item.item_risk_score is not None else "-"
    return f"{item.item_name}({item.alert_level}, {wow}, 점수 {score})"


def _deduplicate_preserve_order(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for text in items:
        if text not in seen:
            seen.add(text)
            out.append(text)
    return out


def format_markdown(reports: Sequence[DailyRiskReport]) -> str:
    """Render single or multi-office DailyRiskReport(s) as a Korean daily briefing."""
    ordered = sort_reports_by_risk(reports)
    if not ordered:
        return "# 식자재·배송 일일 리스크 브리핑\n\n조회된 리포트가 없습니다.\n"

    first = ordered[0]
    is_batch = len(ordered) > 1
    lines: list[str] = []

    if is_batch:
        lines.append(f"# 식자재·배송 일일 리스크 브리핑 ({first.basis_date} · {len(ordered)}개 교육청)")
        lines.append("")
        lines.append(
            f"- **생성 시각(KST)**: `{first.generated_at}` | **소스**: `{first.source_backend}` | **상태**: `{first.status}`"
        )
        lines.append("")
        lines.append("## 1. 권역별 일일 리스크 요약 (위험도 내림차순)")
        lines.append("")
        lines.append(
            "| 순위 | 코드 | 시도교육청 | 종합점수 | 등급 | 배송위험 | 가격위험 | 상태 | 핵심 원인 |"
        )
        lines.append("| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
        for idx, rep in enumerate(ordered, start=1):
            driver = rep.summary.primary_drivers[0] if rep.summary.primary_drivers else "-"
            lines.append(
                f"| {idx} | `{rep.scope.office_code}` | {rep.scope.office_name} "
                f"| {_fmt_score(rep.summary.daily_risk_score)} | **{rep.summary.risk_level or 'N/A'}** "
                f"| {_fmt_score(rep.summary.delivery_risk_score)} | {_fmt_score(rep.summary.price_risk_score)} "
                f"| `{rep.status}` | {driver} |"
            )
        lines.append("")
        lines.append("## 2. 권역별 상세 브리핑")
        lines.append("")
    else:
        lines.append(
            f"# 식자재·배송 일일 리스크 브리핑 — {first.scope.office_name} (`{first.scope.office_code}`)"
        )
        lines.append("")
        lines.append(
            f"- **기준일**: `{first.basis_date}` | **생성 시각(KST)**: `{first.generated_at}` | "
            f"**소스**: `{first.source_backend}` | **상태**: `{first.status}`"
        )
        lines.append(
            f"- **종합 리스크**: **{_fmt_score(first.summary.daily_risk_score)}점 ({first.summary.risk_level or 'N/A'})** "
            f"(배송 {_fmt_score(first.summary.delivery_risk_score)}점 · 가격 {_fmt_score(first.summary.price_risk_score)}점)"
        )
        lines.append("")

    all_caveats: list[str] = []
    for rep in ordered:
        all_caveats.extend(rep.data_caveats)
        heading_prefix = "###" if is_batch else "##"
        if is_batch:
            lines.append(
                f"### {rep.scope.office_name} (`{rep.scope.office_code}`) — "
                f"{_fmt_score(rep.summary.daily_risk_score)}점 ({rep.summary.risk_level or 'N/A'})"
            )
            lines.append("")

        # 1) 새벽 배송 위험
        w = rep.weather_delivery_risk
        wm = w.metrics
        lines.append(f"{heading_prefix} 새벽 배송 위험 (`{w.delivery_peak_window_kst}` KST)")
        if w.source_mode == "unavailable":
            lines.append(
                f"- **조회 불가**: `{w.error_code}` — {w.error_message or '기상청 데이터를 불러오지 못했습니다.'}"
            )
        else:
            ice_label = "위험(새벽 집중)" if wm.peak_black_ice_risk_flag else ("주의" if wm.black_ice_risk_flag else "없음")
            lines.append(
                f"- **배송 리스크 점수**: {_fmt_score(rep.summary.delivery_risk_score)}점 "
                f"(한파 {w.sub_scores.cold_wave:.1f} / 폭설 {w.sub_scores.heavy_snow:.1f} / "
                f"강수 {w.sub_scores.precipitation:.1f} / 결빙·강풍 {w.sub_scores.wind_and_ice:.1f}, "
                f"피크배수 ×{w.peak_multiplier_applied:.2f})"
            )
            lines.append(
                f"- **핵심 기상 지표**: 최저기온 {_fmt_temp(wm.min_temp_c)}, "
                f"24h 적설 {wm.total_sno_24h_cm:.1f}cm(시간최대 {wm.max_hourly_sno_cm:.1f}cm), "
                f"24h 강수 {wm.total_pcp_24h_mm:.1f}mm, 최대풍속 "
                f"{f'{wm.max_wind_ms:.1f}m/s' if wm.max_wind_ms is not None else 'N/A'}, 노면 결빙 {ice_label}"
            )
            if w.alerts:
                for alert in w.alerts:
                    lines.append(f"  - [{alert.severity}] `{alert.code}`: {alert.message}")
            else:
                lines.append("  - 특이 기상 경보 없음")
        lines.append("")

        # 2) 급등 식자재 Top 3
        p = rep.price_surge_risk
        lines.append(f"{heading_prefix} 급등 식자재 Top 3")
        if p.source_mode == "unavailable":
            lines.append(
                f"- **조회 불가**: `{p.error_code}` — {p.error_message or 'KAMIS 도매가격 데이터를 불러오지 못했습니다.'}"
            )
        else:
            top3 = _top_surge_items(rep, limit=3)
            lines.append(
                f"- **가격 리스크 점수**: {_fmt_score(rep.summary.price_risk_score)}점 "
                f"(기준일 `{p.price_as_of_date or 'N/A'}`, 모니터링 {p.monitored_count}품목 중 경보 {p.surge_alert_count}건)"
            )
            if top3:
                lines.append("")
                lines.append("| 순위 | 품목 | 단위(등급) | 도매가 | kg 환산가 | 1주전 대비 | 1개월 대비 | 평년 대비 | 점수(등급) |")
                lines.append("| :---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :---: |")
                for rank_i, item in enumerate(top3, start=1):
                    kg_str = (
                        f"{item.normalized_price_per_kg:,.0f}원/kg"
                        if item.normalized_price_per_kg is not None
                        else "비중량 단위"
                    )
                    lines.append(
                        f"| {rank_i} | {format_item_display_name(item)} | {item.raw_unit}({item.rank}) "
                        f"| {_fmt_krw(item.price_krw)} | {kg_str} "
                        f"| {_fmt_pct(item.wow_pct)} | {_fmt_pct(item.mom_pct)} "
                        f"| {_fmt_pct(item.vs_normal_pct)} "
                        f"| {_fmt_score(item.item_risk_score)} (`{item.alert_level}`) |"
                    )
            else:
                lines.append("  - 유효한 도매가격 품목 없음")
        lines.append("")

        # 3) 권고 액션
        lines.append(f"{heading_prefix} 권고 액션")
        for action in rep.summary.recommended_actions:
            lines.append(f"- {action}")
        lines.append("")

    # 4) data_caveats
    lines.append("## 데이터 유의사항 (`data_caveats`)")
    for caveat in _deduplicate_preserve_order(all_caveats):
        lines.append(f"- {caveat}")
    lines.append("")

    return "\n".join(lines)


def _build_csv_body(reports: Sequence[DailyRiskReport]) -> str:
    ordered = sort_reports_by_risk(reports)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)

    for rep in ordered:
        wm = rep.weather_delivery_risk.metrics
        top3 = _top_surge_items(rep, limit=3)
        padded_top3: list[IngredientPriceAlertItem | None] = list(top3) + [None] * (3 - len(top3))
        writer.writerow(
            [
                rep.basis_date,
                rep.scope.office_code,
                rep.scope.office_name,
                rep.scope.region_hub,
                rep.status,
                rep.source_backend,
                rep.summary.daily_risk_score if rep.summary.daily_risk_score is not None else "",
                rep.summary.risk_level or "",
                rep.summary.delivery_risk_score if rep.summary.delivery_risk_score is not None else "",
                rep.summary.price_risk_score if rep.summary.price_risk_score is not None else "",
                wm.min_temp_c if wm.min_temp_c is not None else "",
                wm.total_sno_24h_cm,
                wm.total_pcp_24h_mm,
                "Y" if wm.black_ice_risk_flag else "N",
                _format_surge_cell(padded_top3[0]),
                _format_surge_cell(padded_top3[1]),
                _format_surge_cell(padded_top3[2]),
                rep.summary.primary_drivers[0] if rep.summary.primary_drivers else "",
                " / ".join(rep.summary.recommended_actions),
                len(rep.data_caveats),
            ]
        )

    return buf.getvalue()


def format_csv(reports: Sequence[DailyRiskReport], *, include_bom: bool = True) -> str:
    """Format reports as CSV string (with leading UTF-8 BOM by default for Excel)."""
    body = _build_csv_body(reports)
    return f"{UTF8_BOM}{body}" if include_bom else body


def encode_csv_utf8_sig(reports: Sequence[DailyRiskReport]) -> bytes:
    """Encode reports as Windows Excel-compatible UTF-8-SIG bytes (guaranteed single BOM)."""
    return _build_csv_body(reports).encode("utf-8-sig")


def format_batch_json(
    reports: Sequence[DailyRiskReport],
    *,
    compact: bool = False,
) -> str:
    """Serialize a multi-office scan sorted by risk score descending into structured JSON."""
    ordered = sort_reports_by_risk(reports)
    if len(ordered) == 1:
        payload: Any = ordered[0].model_dump(mode="json")
    else:
        first = ordered[0]
        payload = {
            "schema_version": first.schema_version,
            "basis_year": first.basis_year,
            "basis_date": first.basis_date,
            "generated_at": first.generated_at,
            "office_count": len(ordered),
            "summary_table": [
                {
                    "rank": idx,
                    "office_code": rep.scope.office_code,
                    "office_name": rep.scope.office_name,
                    "status": rep.status,
                    "source_backend": rep.source_backend,
                    "daily_risk_score": rep.summary.daily_risk_score,
                    "risk_level": rep.summary.risk_level,
                    "delivery_risk_score": rep.summary.delivery_risk_score,
                    "price_risk_score": rep.summary.price_risk_score,
                    "primary_driver": rep.summary.primary_drivers[0] if rep.summary.primary_drivers else None,
                }
                for idx, rep in enumerate(ordered, start=1)
            ],
            "reports": [rep.model_dump(mode="json") for rep in ordered],
        }
    return json.dumps(payload, ensure_ascii=False, indent=None if compact else 2)
