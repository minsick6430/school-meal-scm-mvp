# Streamlit Community Cloud 배포 가이드 (`v1.1.2-web`)

**전국 학교급식 SCM 컨트롤타워**를 **Private(비공개) GitHub 저장소 + Streamlit Community Cloud**에 읽기 전용 스냅샷 대시보드로 배포하는 절차입니다.

---

## Step 1. Private GitHub 저장소 생성
1. GitHub에서 새 저장소를 생성합니다.
   - Repository name: **`school-meal-scm-mvp`**
   - Visibility: 반드시 **`Private` (비공개)** 선택

---

## Step 2. 코드 및 로컬 DB 스냅샷 업로드 / 푸시
로컬에서 실제 2026 학교알리미 CSV 적재 및 NEIS 수집이 완료된 **`data/scm_mvp.db`** 스냅샷을 저장소에 함께 포함하세요.

> **절대 업로드(커밋) 금지 목록**
> - `.env` (실제 NEIS API 키 포함)
> - `data/raw/*.csv`, `data/raw/*.xlsx` (원천 대용량 CSV)
> - `__pycache__/`, `.venv/`, `*.bak`

```bash
cd school-meal-scm-mvp
git init
git branch -M main
git add .
git status   # .env 와 data/raw/*.csv 가 포함되지 않았는지 반드시 확인!
git commit -m "chore: deploy v1.1.2-web Streamlit Cloud snapshot"
git remote add origin https://github.com/<your-username>/school-meal-scm-mvp.git
git push -u origin main
```

---

## Step 3. Streamlit Community Cloud 배포
1. [share.streamlit.io](https://share.streamlit.io) 접속 및 GitHub 로그인
2. **Create app** (또는 **New app**) 클릭
3. 다음 항목 선택 후 **Deploy!**:
   - **Repository**: `<your-username>/school-meal-scm-mvp`
   - **Branch**: `main`
   - **Main file path**: `app.py`

배포가 완료되면 `data/scm_mvp.db` 스냅샷 기반으로 4개 탭(`종합 상황판`, `수요 캘린더`, `식단·원가 분석`, `데이터 품질 점검`)이 즉시 표시됩니다.

---

## Step 4. (선택) Streamlit Cloud Secrets TOML 템플릿
현재 대시보드는 **읽기 전용 스냅샷**으로 동작하므로 API 키 없이도 실행됩니다.  
향후 클라우드 환경에서 직접 연동이 필요한 경우에만 **App settings → Secrets**에 아래 빈 템플릿 형식으로 본인 키를 입력하세요.

```toml
NEIS_SCHOOL_INFO_KEY = ""
NEIS_SCHEDULE_KEY = ""
NEIS_MEAL_KEY = ""
SCM_DB_PATH = "data/scm_mvp.db"
```

---

## Step 5. Phase 2 확장 안내
- 현재 Phase 1 MVP는 로컬에서 정제한 **`data/scm_mvp.db` 스냅샷**을 비공개 Git 저장소로 배포하는 경량 구조입니다.
- 향후 **전국 12,000여 개교의 일별 식단·학사일정 데이터**가 누적되어 SQLite 파일이 커지는 경우, Git 저장소를 가볍게 유지하기 위해 DB 백엔드를 **Supabase / PostgreSQL** 등 외부 관리형 DB로 이전하는 것을 권장합니다.
