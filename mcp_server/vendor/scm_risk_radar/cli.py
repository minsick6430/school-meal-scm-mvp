"""CLI entrypoint for scm-risk-radar (single/multi-office briefing, snapshots, and doctor diagnostics)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from .config import SUPPORTED_MODES, load_config
from .diagnostics import format_diagnostics_markdown, run_diagnostics
from .formatters.briefing import (
    format_batch_json,
    format_csv,
    format_markdown,
)
from .scoring.daily_radar import DailyRiskRadar, MAX_ITEMS_HARD_CAP

SUPPORTED_FORMATS: tuple[str, ...] = ("json", "md", "csv")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scm-risk-radar",
        description="식자재·배송 리스크 레이더(읽기 전용) 일일 리스크 브리핑 · 다중 권역 스캔 · 진단 CLI",
    )
    parser.add_argument(
        "--office-code",
        default="B10",
        help="단일 조회 NEIS 시도교육청 코드 (기본값: B10 서울특별시교육청)",
    )
    parser.add_argument(
        "--offices",
        default=None,
        help="다중 권역 콤마 구분 코드 (예: B10,J10,K10). 지정 시 --office-code보다 우선",
    )
    parser.add_argument(
        "--all-offices",
        action="store_true",
        help="전국 17개 시도교육청 일괄 스캔 (위험도 내림차순 정렬)",
    )
    parser.add_argument(
        "--date",
        dest="target_date",
        default=None,
        help="평가 기준일 YYYY-MM-DD (기본값: KST 오늘)",
    )
    parser.add_argument(
        "--mode",
        choices=SUPPORTED_MODES,
        default=None,
        help="실행 모드: auto (키 미설정 시 mock 폴백) | live | mock",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=SUPPORTED_FORMATS,
        default="json",
        help="출력 포맷: json (기본값) | md (한글 일일 브리핑) | csv (Excel 호환 utf-8-sig)",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        default=20,
        help=f"응답에 포함할 최대 식자재 품목 수 (상한: {MAX_ITEMS_HARD_CAP})",
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="명시적 .env 파일 경로 (미지정 시 기본 .env 자동 탐색)",
    )
    parser.add_argument(
        "--output",
        default="-",
        help="단일 출력 파일 경로 (기본값: '-' 표준출력)",
    )
    parser.add_argument(
        "--out-dir",
        nargs="?",
        const="output",
        default=None,
        help="로컬 스냅샷 저장 디렉터리 (경로 생략 시 기본값: output/)",
    )
    parser.add_argument(
        "--diagnose",
        action="store_true",
        help="실 API 연동 준비/응답 스키마/필수 필드/시크릿 마스킹 일괄 진단 실행 (`doctor`와 동일)",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="압축 JSON(1줄) 출력 (--format json 전용)",
    )
    return parser


def _parse_office_list(offices_arg: str) -> list[str]:
    codes = [token.strip().upper() for token in offices_arg.split(",") if token.strip()]
    if not codes:
        raise ValueError("--offices requires at least one valid NEIS office code (e.g. B10,J10).")
    return codes


def _build_snapshot_filename(
    *,
    basis_date: str,
    office_codes: list[str],
    all_offices: bool,
    output_format: str,
    is_diagnose: bool = False,
) -> str:
    ext = {"json": "json", "md": "md", "csv": "csv"}[output_format]
    if is_diagnose:
        scope_tag = f"doctor_{office_codes[0]}"
    elif all_offices:
        scope_tag = "all17"
    elif len(office_codes) == 1:
        scope_tag = office_codes[0]
    else:
        scope_tag = f"batch{len(office_codes)}_{'_'.join(office_codes[:3])}"
    return f"scm_risk_radar_{basis_date}_{scope_tag}.{ext}"


def _write_output(
    *,
    text_payload: str,
    csv_bytes: bytes | None,
    output_path: str,
    out_dir: str | None,
    snapshot_filename: str,
) -> Path | None:
    saved_path: Path | None = None
    if out_dir is not None:
        target_dir = Path(out_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        saved_path = target_dir / snapshot_filename
        if csv_bytes is not None:
            saved_path.write_bytes(csv_bytes)
        else:
            saved_path.write_text(text_payload + ("\n" if not text_payload.endswith("\n") else ""), encoding="utf-8")

    if output_path == "-":
        sys.stdout.write(text_payload + ("\n" if not text_payload.endswith("\n") else ""))
    else:
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        if csv_bytes is not None:
            out_file.write_bytes(csv_bytes)
        else:
            out_file.write_text(text_payload + ("\n" if not text_payload.endswith("\n") else ""), encoding="utf-8")

    return saved_path


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    is_doctor_subcmd = bool(raw_argv and raw_argv[0] == "doctor")
    if is_doctor_subcmd:
        raw_argv = raw_argv[1:]

    parser = build_parser()
    args = parser.parse_args(raw_argv)
    run_doctor = bool(is_doctor_subcmd or args.diagnose)

    config = load_config(env_file=args.env_file, mode_override=args.mode)

    if run_doctor:
        diag_format = "md" if args.output_format == "md" else "json"
        diag = run_diagnostics(
            config,
            office_code=args.office_code,
            target_date=args.target_date,
        )
        if diag_format == "md":
            rendered = config.mask(format_diagnostics_markdown(diag))
        else:
            rendered = config.mask(
                json.dumps(diag, ensure_ascii=False, indent=None if args.compact else 2)
            )
        filename = _build_snapshot_filename(
            basis_date=diag["basis_date"],
            office_codes=[diag["office_code"]],
            all_offices=False,
            output_format=diag_format,
            is_diagnose=True,
        )
        _write_output(
            text_payload=rendered,
            csv_bytes=None,
            output_path=args.output,
            out_dir=args.out_dir,
            snapshot_filename=filename,
        )
        return 1 if diag["overall_status"] == "FAIL" else 0

    radar = DailyRiskRadar(config)
    if args.all_offices:
        reports = radar.generate_batch_reports(
            all_offices=True,
            target_date=args.target_date,
            max_items=args.max_items,
        )
    elif args.offices:
        codes = _parse_office_list(args.offices)
        reports = radar.generate_batch_reports(
            office_codes=codes,
            target_date=args.target_date,
            max_items=args.max_items,
        )
    else:
        reports = [
            radar.generate_report(
                office_code=args.office_code,
                target_date=args.target_date,
                max_items=args.max_items,
            )
        ]

    basis_date = reports[0].basis_date
    office_codes = [rep.scope.office_code for rep in reports]

    csv_bytes: bytes | None = None
    if args.output_format == "md":
        rendered = config.mask(format_markdown(reports))
    elif args.output_format == "csv":
        rendered = config.mask(format_csv(reports, include_bom=True))
        # Re-encode masked body cleanly as single-BOM UTF-8-SIG bytes for files
        body_no_bom = rendered.lstrip("\ufeff")
        csv_bytes = body_no_bom.encode("utf-8-sig")
    else:
        rendered = config.mask(format_batch_json(reports, compact=args.compact))

    filename = _build_snapshot_filename(
        basis_date=basis_date,
        office_codes=office_codes,
        all_offices=args.all_offices,
        output_format=args.output_format,
    )
    _write_output(
        text_payload=rendered,
        csv_bytes=csv_bytes,
        output_path=args.output,
        out_dir=args.out_dir,
        snapshot_filename=filename,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
