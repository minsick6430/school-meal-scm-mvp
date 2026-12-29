# `school-meal-scm-mcp` (Group A + B · v3.2.0)

`school-meal-scm-mvp` 기존 코드(`app.py`, 루트 `requirements.txt`, `ui/*`, `etl/*`, `.github/workflows/*`, `data/*`)를 전혀 건드리지 않고 독립적으로 동작하는 **읽기 전용 MCP 서버(그룹 A 3종 + 그룹 B 2종 = 총 5종)** 입니다.

## 포함된 도구 (쓰기·삭제·실행 도구 0개)

| 그룹 | 도구명 | 역할 | 데이터 소스 |
| --- | --- | --- | --- |
| A | `get_school_profile` | 학교명·코드·교육청·지역 검색, 급식 방식(`직영`/`위탁`), 학생수·인력 비율·교실배식, 2025 결산(G1/G5 분리) | `dim_school_bridge` + `fact_school_annual` (SQLite `?mode=ro`) |
| A | `get_monthly_meal_summary` | 월별 급식(`조식`/`중식`/`석식`), 학사일정(`DISTINCT` 행사명 — 문자열/리스트/컬럼 별칭 자동 대응), `ORPLC_INFO` 원산지 품질 비율 | `data/meals/{ym}.parquet` + `data/schedules/{ym}.parquet` |
| A | `get_collection_and_quality_status` | 교육청별 수집 상태(`complete`/`empty_verified`/`partial`/`quota_paused`/`failed`) + `G1~G5`, `unmatched`, `region_patched`, `etl_audit_log` | `data/manifest.json` + SQLite (`?mode=ro`) |
| B | `check_business_status` | 국세청 사업자등록 상태조회(하이픈/공백 제거, 10자리 검증, `계속사업자`/`휴업자`/`폐업자`/`미등록/기타` 집계) | `POST api.odcloud.kr/api/nts-businessman/v1/status` |
| B | `search_meal_bids` | 조달청 나라장터 물품 입찰공고 검색(`days` `1..7`일 제한, `max_rows` `1..50`, 마감임박·예산 요약) | `GET apis.data.go.kr/1230000/ad/BidPublicInfoService02/getBidPblancListInfoThngPPSSrch02` |

모든 응답은 공통 가드레일 엔벨로프(`basis_year`, `source_backend`, `data_caveats`, `truncated`)를 포함합니다.

## 환경 변수 설정 (`DATA_GO_KR_API_KEY`)

| 변수명 | 기본값 | 설명 |
| --- | --- | --- |
| `SCM_DATA_BACKEND` | `local` | 그룹 A 데이터 백엔드 (`local` 지원, `r2` / `release_url` 훅 제공) |
| `SCM_DATA_DIR` | `../data` | 저장소 `data/` 디렉터리 경로 |
| `DATA_GO_KR_API_KEY` | (미설정 허용) | 그룹 B용 공공데이터포털 통합 인증키 (Encoding/Decoding 키 모두 자동 정규화, 이중 인코딩 방지) |

- **API 키 미설정 시**: 서버는 정상 기동하며 그룹 A 3종은 100% 오프라인 동작합니다. 그룹 B 2종은 크래시 대신 `status: "missing_api_key"` 안내 응답을 반환합니다.
- **나중에 키 입력하기**:
  ```bash
  cp mcp_server/.env.example mcp_server/.env
  # mcp_server/.env 에 DATA_GO_KR_API_KEY=발급받은키 입력 (Git 커밋 금지!)
  ```

## 로컬 실행 및 테스트

```bash
cd mcp_server
uv sync --extra dev
uv run pytest -q
uv run school-meal-scm-mcp
```

또는 `pip` 사용:

```bash
python3 -m pip install -e "./mcp_server[dev]"
pytest -q mcp_server/tests/test_mcp_tools.py
python3 -m mcp_server.server
```
