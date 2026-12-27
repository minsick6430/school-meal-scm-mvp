# 전국 학교급식 SCM 컨트롤타워 (Phase 1 MVP)

SQLite Master Bridge 스키마 + Python ETL(G1–G6 가드레일) + Streamlit 대시보드 기반의 **전국 학교급식 SCM 컨트롤타워 Phase 1 MVP**입니다.  
기본 실행 시 검증된 실제 기준선 스냅샷(`etl/seed_baseline.py`)이 `data/scm_mvp.db`에 시딩되어 **외부 API 키나 CSV 없이도 즉시 대시보드를 확인**할 수 있습니다.

## 주요 원칙 및 보안 규칙
- **실제 API 키 미포함**: `.env.example`의 빈 플레이스홀더(`NEIS_SCHOOL_INFO_KEY=`, `NEIS_SCHEDULE_KEY=`, `NEIS_MEAL_KEY=`)만 제공합니다.
- **민감 파일 보호**: `.gitignore`에 `.env`, `*.db`, `data/raw/*.csv`가 등록되어 있습니다.
- **원가 레이어 엄격 분리**: 순수 **식품비(`fact_unit_price_sample`)**와 **연간 결산 총액(`fact_school_annual`)**을 분리 관리합니다.
- **외부 파이프라인 미변경**: 기존 GPT/Apps Script 자동화 파이프라인은 일절 수정하지 않습니다(읽기 전용 커넥터 스텁만 포함).

## 폴더 구조
```text
school-meal-scm-mvp/
├── .env.example
├── .gitignore
├── .streamlit/config.toml      # Warm Ivory(#F7F3EC) · Forest Green(#2C6E49) 테마
├── README.md
├── requirements.txt
├── app.py                      # 4-탭 Streamlit 대시보드
├── db/
│   ├── __init__.py
│   └── schema.sql              # Master Bridge SQLite 스키마
├── etl/
│   ├── __init__.py
│   ├── guardrails.py           # G1–G6 결정론적 데이터 품질 가드레일
│   ├── seed_baseline.py        # 검증 기준선 스냅샷 시딩
│   ├── load_schoolinfo.py      # 2026 학교알리미 CSV 로더 (utf-8-sig, LEFT JOIN)
│   └── fetch_neis.py           # NEIS 읽기 전용 API 수집기 (ERROR-337 안전 중단)
├── data/
│   └── raw/.gitkeep            # 2026 학교알리미 CSV 배치 위치
└── tests/
    └── test_guardrails.py      # 스키마·시딩·G1–G6·문법 검증 pytest 테스트
```

## 빠른 시작 (Quickstart)

### 1) 가상환경 생성 및 패키지 설치
```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2) 환경변수 설정 (NEIS 연동 시에만 필요)
```bash
cp .env.example .env
# .env 파일을 열어 본인의 NEIS API 키를 입력하세요 (절대 git 커밋 금지)
```

### 3) 검증 기준선 DB 시딩
```bash
python3 etl/seed_baseline.py
```

### 4) (선택) 2026 학교알리미 실 CSV 적재
다운로드한 2026 학교알리미 CSV(`utf-8-sig`)를 `data/raw/`에 배치한 뒤 실행합니다.
- `data/raw/schools_master.csv` (`정보공시 학교코드`, `학교명`, `학교급코드`, `시도교육청명`, ...)
- `data/raw/meal_status.csv` (`정보공시 학교코드`, `운영방식`, `조리인력수`, `학생수`, `급식비율`, ...)
- `data/raw/meal_settlement.csv` (`정보공시 학교코드`, `교육청지원금`, `지자체지원금`, `학부모부담금`, `기타지원금`, `총액`, `제외여부`)

```bash
python3 etl/load_schoolinfo.py --raw-dir data/raw --db data/scm_mvp.db
```

### 5) 대시보드 실행
```bash
streamlit run app.py
```

### 6) 테스트 실행
```bash
pytest -q
```

## G1–G6 가드레일 요약
| 코드 | 규칙 | 처리 방식 |
| :--- | :--- | :--- |
| **G1** | 1인당 연간 결산액 `500,000 ~ 3,000,000원` 이탈 | `unit_error_flag=1` 표시 및 `total_amt_clean=NULL` 격리 (예: 대현초·대월중) |
| **G2** | `학교급코드 == '25'` (부설방송통신중) | 삭제 금지, `is_meal_target=0` 분리 보존 |
| **G3** | `급식비율 > 100%` | 삭제 금지, `high_meal_ratio_flag=1` 보존 (예: 서울한남초 `121.5%`) |
| **G4** | `staff == 0 & meal_mode == '직영'` | `has_zero_staff_direct_flag=1` 플래그 |
| **G5** | `제외여부 == 'Y'` 및 빈 문자열 | `0`으로 치환하지 않고 `NULL` 보존 |
| **G6** | `meal_code`(`1`/`2`/`3`) 강제 및 텍스트 정제 | `ORG_RDNZC` 공백 제거, `<br/>`·알레르기·`j*`·`우유 (2)` 정제, `국산→국내산`, 감자 시그널 및 `ORPLC_INFO` 템플릿 탐지 |
