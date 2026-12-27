-- 전국 학교급식 SCM 컨트롤타워 — Master Bridge Schema (SQLite)
-- STRICT RULES:
--   * Keep pure food cost (식품비) separate from total expenditure (결산 총액).
--   * Exclude external wholesale price KPIs in Phase 1 MVP.
--   * Preserve NULL for 제외여부=Y (never impute 0).
--   * Never silently delete 학교급코드='25' (is_meal_target=0).

PRAGMA foreign_keys = ON;

-- 1. 학교 마스터 브릿지 (학교알리미 ↔ NEIS 매핑)
CREATE TABLE IF NOT EXISTS dim_school_bridge (
    schoolinfo_code TEXT PRIMARY KEY,
    atpt_code TEXT,
    sd_schul_code TEXT,
    school_name TEXT NOT NULL,
    school_level_code TEXT,
    school_level_name TEXT,
    is_meal_target INTEGER NOT NULL DEFAULT 1 CHECK (is_meal_target IN (0, 1)),
    ju_org_nm TEXT,
    region_patched TEXT,
    postal_code_clean TEXT,
    meal_mode TEXT,
    vendor_norm_id TEXT,
    serving_place TEXT,
    dorm_meal_type TEXT,
    student_count INTEGER,
    staff_count INTEGER,
    meal_ratio_pct REAL,
    daily_breakfast INTEGER NOT NULL DEFAULT 0,
    daily_lunch INTEGER NOT NULL DEFAULT 0,
    daily_dinner INTEGER NOT NULL DEFAULT 0,
    fgr_behavior_flag TEXT DEFAULT 'normal',
    has_zero_staff_direct_flag INTEGER NOT NULL DEFAULT 0 CHECK (has_zero_staff_direct_flag IN (0, 1)),
    high_meal_ratio_flag INTEGER NOT NULL DEFAULT 0 CHECK (high_meal_ratio_flag IN (0, 1)),
    unit_error_flag INTEGER NOT NULL DEFAULT 0 CHECK (unit_error_flag IN (0, 1)),
    is_featured_sample INTEGER NOT NULL DEFAULT 0 CHECK (is_featured_sample IN (0, 1)),
    data_source TEXT DEFAULT 'baseline_snapshot',
    source_note TEXT,
    updated_at TEXT DEFAULT (datetime('now')),
    UNIQUE (atpt_code, sd_schul_code),
    FOREIGN KEY (vendor_norm_id) REFERENCES ref_vendor_norm(vendor_norm_id),
    FOREIGN KEY (atpt_code) REFERENCES ref_edu_office_map(atpt_code)
);

-- 2. 학교별 연간 결산 팩트 (Grain: schoolinfo_code × disclosure_year)
-- 명시적 분리: disclosure_year=2026 vs metric_basis_year=2025
CREATE TABLE IF NOT EXISTS fact_school_annual (
    schoolinfo_code TEXT NOT NULL,
    disclosure_year INTEGER NOT NULL,
    metric_basis_year INTEGER NOT NULL,
    edu_office_amt INTEGER,        -- 교육청 지원금 (천원, 제외여부=Y 시 NULL)
    local_gov_amt INTEGER,         -- 지자체 지원금 (천원, 제외여부=Y 시 NULL)
    parent_amt INTEGER,            -- 학부모 부담금 (천원, 제외여부=Y 시 NULL)
    other_amt INTEGER,             -- 기타 지원금 (천원, 제외여부=Y 시 NULL)
    total_amt INTEGER,             -- 결산 총액 원본 (천원)
    total_amt_clean INTEGER,       -- 단위 오기재(G1)/제외여부(G5) 정제 결산 총액 (천원, 오류 시 NULL)
    excluded_flag INTEGER NOT NULL DEFAULT 0 CHECK (excluded_flag IN (0, 1)),
    per_student_krw REAL,          -- 학생 1인당 연간 결산액 (원, G1 검증용)
    unit_error_reason TEXT,
    source_file TEXT,
    load_dtm TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (schoolinfo_code, disclosure_year),
    FOREIGN KEY (schoolinfo_code) REFERENCES dim_school_bridge(schoolinfo_code)
);

-- 3. 일별 급식 식단·식수 팩트 (Grain: neis_code × meal_date × meal_code)
CREATE TABLE IF NOT EXISTS fact_meal_daily (
    neis_code TEXT NOT NULL,
    atpt_code TEXT,
    meal_date TEXT NOT NULL,       -- YYYYMMDD
    meal_code TEXT NOT NULL CHECK (meal_code IN ('1', '2', '3')),  -- 1:조식, 2:중식, 3:석식
    mlsv_fgr INTEGER,              -- 급식인원수
    menu_raw TEXT,
    menu_clean TEXT,
    potato_signal TEXT NOT NULL DEFAULT 'none'
        CHECK (potato_signal IN ('explicit', 'hidden', 'ambiguous', 'none')),
    orplc_raw TEXT,
    orplc_clean TEXT,
    orplc_quality_flag TEXT NOT NULL DEFAULT 'detailed'
        CHECK (orplc_quality_flag IN ('detailed', 'all_domestic_template')),
    cal_kcal REAL,
    load_dtm TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (neis_code, meal_date, meal_code)
);

-- 4. 일별 학사일정 팩트 (Grain: neis_code × aa_ymd)
-- INFO-200(데이터 없음)을 정상 등교일로 처리하며 중복행을 JSON 배열로 집계
CREATE TABLE IF NOT EXISTS fact_schedule_daily (
    neis_code TEXT NOT NULL,
    atpt_code TEXT,
    aa_ymd TEXT NOT NULL,          -- YYYYMMDD
    api_result_code TEXT NOT NULL DEFAULT 'INFO-000',
    is_normal_school_day INTEGER NOT NULL DEFAULT 1 CHECK (is_normal_school_day IN (0, 1)),
    raw_row_count INTEGER NOT NULL DEFAULT 1,
    event_names_json TEXT NOT NULL DEFAULT '[]',
    sbtr_types_json TEXT NOT NULL DEFAULT '[]',
    grade_flags_json TEXT NOT NULL DEFAULT '{}',
    meal_rule_summary TEXT,
    breakfast_served INTEGER CHECK (breakfast_served IN (0, 1)),
    lunch_served INTEGER CHECK (lunch_served IN (0, 1)),
    dinner_served INTEGER CHECK (dinner_served IN (0, 1)),
    load_dtm TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (neis_code, aa_ymd)
);

-- 5. 순수 식품비 단가 실측 샘플 (결산 총액 fact_school_annual과 엄격 분리)
CREATE TABLE IF NOT EXISTS fact_unit_price_sample (
    sample_id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_name TEXT NOT NULL,
    schoolinfo_code TEXT,
    atpt_code TEXT,
    region_name TEXT NOT NULL,
    basis_year INTEGER NOT NULL,
    student_count INTEGER,
    pure_food_cost_krw INTEGER NOT NULL,   -- 순수 식품비 (원/식)
    operating_cost_krw INTEGER NOT NULL,   -- 운영비 (원/식)
    labor_cost_krw INTEGER,                -- 인건비 별도 표기 시 (원/식, NULL 허용)
    total_unit_price_krw INTEGER NOT NULL, -- 식품비+운영비(+인건비) 합계 (원/식)
    cost_note TEXT,
    source_note TEXT
);

-- 6. 위탁업체 정규화 참조 테이블
CREATE TABLE IF NOT EXISTS ref_vendor_norm (
    vendor_norm_id TEXT PRIMARY KEY,
    raw_name TEXT NOT NULL UNIQUE,
    canonical_name TEXT NOT NULL,
    business_group TEXT,
    notes TEXT
);

-- 7. 원산지 표기 정규화 참조 테이블
CREATE TABLE IF NOT EXISTS ref_origin_norm (
    raw_origin TEXT PRIMARY KEY,
    normalized_origin TEXT NOT NULL,
    category TEXT,
    notes TEXT
);

-- 8. 시도교육청 코드 매핑 테이블
CREATE TABLE IF NOT EXISTS ref_edu_office_map (
    atpt_code TEXT PRIMARY KEY,
    ju_org_nm TEXT NOT NULL,
    region_name TEXT NOT NULL,
    short_name TEXT NOT NULL
);

-- 9. 검증된 전국/경기 벤치마크 상수 및 가드레일 집계 테이블
CREATE TABLE IF NOT EXISTS ref_benchmark_kpi (
    kpi_key TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    label TEXT NOT NULL,
    value_text TEXT NOT NULL,
    value_num REAL,
    unit TEXT,
    basis_period TEXT,
    note TEXT
);

-- 10. ETL 감사 로그
CREATE TABLE IF NOT EXISTS etl_audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at TEXT NOT NULL DEFAULT (datetime('now')),
    pipeline_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('SUCCESS', 'WARNING', 'FAILED', 'RATE_LIMITED')),
    records_read INTEGER NOT NULL DEFAULT 0,
    records_written INTEGER NOT NULL DEFAULT 0,
    warnings_count INTEGER NOT NULL DEFAULT 0,
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_dim_school_neis ON dim_school_bridge (atpt_code, sd_schul_code);
CREATE INDEX IF NOT EXISTS idx_dim_school_target ON dim_school_bridge (is_meal_target);
CREATE INDEX IF NOT EXISTS idx_fact_meal_date ON fact_meal_daily (meal_date);
CREATE INDEX IF NOT EXISTS idx_fact_sched_date ON fact_schedule_daily (aa_ymd);
