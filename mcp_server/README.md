# `school-meal-scm-mcp` (Group A · v3.1.0)

`school-meal-scm-mvp` 기존 코드(`app.py`, 루트 `requirements.txt`, `ui/*`, `etl/*`, `.github/workflows/*`, `data/*`)를 전혀 건드리지 않고 독립적으로 동작하는 **읽기 전용 MCP 서버(그룹 A 3종)** 입니다.

## 포함된 도구 (쓰기·삭제·실행 도구 0개)

| 도구명 | 역할 | 데이터 소스 |
| --- | --- | --- |
| `get_school_profile` | 학교명·코드·교육청·지역 검색, 급식 방식(`직영`/`위탁`), 학생수·인력 비율·교실배식, 2025 결산(G1/G5 분리), `unit_error_flag`, `region_patched_flag` | `dim_school_bridge` + `fact_school_annual` (SQLite `?mode=ro`) |
| `get_monthly_meal_summary` | 월별 급식 행수, 끼니별(`조식`/`중식`/`석식`) 집계, 학사일정(`DISTINCT`), `ORPLC_INFO` 원산지 품질 비율, 샘플 행(`max_rows` 상한) | `data/meals/{ym}.parquet` + `data/schedules/{ym}.parquet` |
| `get_collection_and_quality_status` | 교육청별 수집 상태(`complete`/`empty_verified`/`partial`/`quota_paused`/`failed`), `last_error_code`, `last_attempt_at` + `G1~G5`, `unmatched`, `region_patched`, `etl_audit_log` | `data/manifest.json` + SQLite (`?mode=ro`) |

모든 응답은 공통 가드레일 엔벨로프(`basis_year`, `source_backend`, `data_caveats`, `truncated`)를 포함하며 `max_rows`는 `1..50` 범위로 강제 제한됩니다.

## 환경 변수

| 변수명 | 기본값 | 설명 |
| --- | --- | --- |
| `SCM_DATA_BACKEND` | `local` | 데이터 백엔드 (`local` 지원, `r2` / `release_url` 확장 훅 제공) |
| `SCM_DATA_DIR` | `../data` | 저장소 `data/` 디렉터리 절대/상대 경로 |

## 로컬 실행 방법

### `uv` 사용 (권장)

```bash
cd mcp_server
uv sync --extra dev
uv run pytest -q
uv run school-meal-scm-mcp
```

### `pip` 사용

```bash
python3 -m pip install -e "./mcp_server[dev]"
pytest -q mcp_server/tests/test_mcp_tools.py
python3 -m mcp_server.server
```

## 클라이언트 설정 예시 JSON (Claude Desktop / Gemini / MCP Inspector)

```json
{
  "mcpServers": {
    "school-meal-scm": {
      "command": "uv",
      "args": [
        "--directory",
        "/ABSOLUTE/PATH/TO/school-meal-scm-mvp/mcp_server",
        "run",
        "school-meal-scm-mcp"
      ],
      "env": {
        "SCM_DATA_BACKEND": "local",
        "SCM_DATA_DIR": "/ABSOLUTE/PATH/TO/school-meal-scm-mvp/data"
      }
    }
  }
}
```

## 향후 확장 메모 (Group B & R2 마이그레이션)

- **Group B (Step 3 예정)**: `data.go.kr` API 키가 필요한 외부 조회 도구(`check_business_status`, `search_meal_bids`)는 필요 시 별도 모듈로 확장합니다.
- **스토리지 마이그레이션 (Step 4 예정)**: `.git/` 누적 용량이 약 500MB 임계점에 도달하면 `SCM_DATA_BACKEND=r2` 또는 `release_url` 훅에 원격 fetch/캐시 구현을 연결해 도구 코드 수정 없이 전환합니다.
