# `school-meal-scm-mcp` (Group A + B + C · v3.4.0)

`school-meal-scm-mvp` 기존 코드(`app.py`, 루트 `requirements.txt`, `ui/*`, `etl/*`, `.github/workflows/*`, `data/*`)를 전혀 건드리지 않고 독립적으로 동작하는 **읽기 전용 MCP 서버(그룹 A 3종 + 그룹 B 2종 + 그룹 C 2종 = 총 7종)** 입니다. 로컬 `stdio`와 원격 HTTPS `streamable-http`(Cloud Run) 두 가지 전송 모드를 지원합니다.

## 포함된 도구 (쓰기·삭제·실행 도구 0개)

| 그룹 | 도구명 | 역할 | 데이터 소스 |
| --- | --- | --- | --- |
| A | `get_school_profile` | 학교명·코드·교육청·지역 검색, 급식 방식(`직영`/`위탁`), 학생수·인력 비율·교실배식, 2025 결산(G1/G5 분리) | `dim_school_bridge` + `fact_school_annual` (SQLite `?mode=ro`) |
| A | `get_monthly_meal_summary` | 월별 급식(`조식`/`중식`/`석식`), 학사일정(`DISTINCT` 행사명), `ORPLC_INFO` 원산지 품질 비율 | `data/meals/{ym}.parquet` + `data/schedules/{ym}.parquet` |
| A | `get_collection_and_quality_status` | 교육청별 수집 상태 + `G1~G5`, `unmatched`, `region_patched`, `etl_audit_log` | `data/manifest.json` + SQLite (`?mode=ro`) |
| B | `check_business_status` | 국세청 사업자등록 상태조회(`계속사업자`/`휴업자`/`폐업자`/`미등록/기타` 집계) | `POST api.odcloud.kr/api/nts-businessman/v1/status` |
| B | `search_meal_bids` | 조달청 나라장터 물품 입찰공고 검색(`days` `1..7` 포함 일수, 마감임박·예산 요약) | `GET apis.data.go.kr/1230000/ad/BidPublicInfoService02/getBidPblancListInfoThngPPSSrch02` |
| C | `get_daily_scm_risk` | 교육청 권역별 일일 기상 배송 지연(익일 `04:00~09:00` 피크 포함) + 식자재 도매가 급등 종합 리스크 요약 | 기상청 단기예보(`15084084`) + aT 일별 도·소매 가격정보(`15156057`) |
| C | `get_ingredient_price_alerts` | 대표 품종(`vrty_cd`) 고정 단가(`KRW/kg`), 1주·1개월 등락률, 경보 등급 기준 급등 식자재 경보 조회 (`max_items` 상한 50) | `GET apis.data.go.kr/B552845/perDay/price` (`15156057`, 중도매 `se_cd=02`) |

> Group C는 `SCM-RISK-RADAR@6328a60`을 `mcp_server/vendor/scm_risk_radar/`에 벤더링하여 외부 저장소 인증 없이 Cloud Build에서 자체 빌드됩니다.

## 환경 변수

| 변수명 | 기본값 | 설명 |
| --- | --- | --- |
| `MCP_TRANSPORT` | `stdio` | 전송 모드 (`stdio` \| `streamable-http`) |
| `PORT` | `8080` | `streamable-http` 수신 포트 (Cloud Run 표준) |
| `MCP_AUTH_TOKEN` | (원격 모드 필수) | `/mcp` 보호용 토큰 (`Authorization: Bearer <token>` 또는 `?token=<token>`). 미설정 시 fail-closed로 기동 거부 |
| `DATA_GO_KR_API_KEY` | (미설정 허용) | 그룹 B·C 공용 공공데이터포털 통합 인증키 (`15084084`, `15156057` 활용신청 필요) |
| `SCM_RADAR_MODE` | `live` | 그룹 C 실행 모드 (`live` 기본값: 장애/키 누락 시 Mock 폴백 금지, `status="partial"/"error"` 명시 반환) |
| `SCM_DATA_BACKEND` | `local` | 그룹 A 데이터 백엔드 |
| `SCM_DATA_DIR` | `../data` | 저장소 `data/` 디렉터리 경로 (컨테이너 기본값: `/app/data`) |

- `GET /health`는 인증 없이 `{"status": "ok", "version": "3.4.0", "transport": "streamable-http"}`를 반환합니다.
- `/mcp`는 `hmac.compare_digest` 상수 시간 비교로 토큰을 검증하며, 누락/불일치 시 HTTP `401` JSON을 반환합니다.

## 로컬 실행 (`stdio`)

```bash
cd mcp_server
uv sync --extra dev
uv run pytest -q
uv run school-meal-scm-mcp
```

## 원격 HTTPS 배포 (Cloud Run)

저장소 루트에서 `/Dockerfile`(또는 동기화된 `mcp_server/Dockerfile`)을 사용해 배포합니다. `DATA_GO_KR_API_KEY`와 `MCP_AUTH_TOKEN`은 기존 Secret Manager 시크릿을 그대로 재사용합니다(신규 시크릿 없음).

```bash
gcloud run deploy school-meal-scm-mcp \
  --source . \
  --region asia-northeast3 \
  --memory 2Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 2 \
  --allow-unauthenticated \
  --set-env-vars "MCP_TRANSPORT=streamable-http,SCM_DATA_DIR=/app/data,SCM_RADAR_MODE=live" \
  --set-secrets "DATA_GO_KR_API_KEY=DATA_GO_KR_API_KEY:latest,MCP_AUTH_TOKEN=MCP_AUTH_TOKEN:latest"
```

> `--allow-unauthenticated`는 Cloud Run IAM 레이어 개방이며, 실제 `/mcp` 엔드포인트는 애플리케이션의 `MCP_AUTH_TOKEN` 미들웨어가 보호합니다.
