-- ============================================================
--   AI INTELLIGENCE DATA WAREHOUSE
--   Phase 1: DDL — Star Schema
--   Database: ai_intelligence_dw
--   Designed for 7 analytical sections
-- ============================================================

-- ============================================================
-- 0. CREATE DATABASE (run this separately first in pgAdmin)
-- ============================================================
-- CREATE DATABASE ai_intelligence_dw;

-- ============================================================
-- 1. CREATE SCHEMA
-- ============================================================
CREATE SCHEMA IF NOT EXISTS star_schema;
CREATE SCHEMA IF NOT EXISTS staging;
SET search_path TO star_schema;

-- ============================================================
-- DIMENSION TABLES
-- ============================================================

-- ------------------------------------------------------------
-- DIM_DATE
-- ------------------------------------------------------------
CREATE TABLE star_schema.dim_date (
    date_id         SERIAL PRIMARY KEY,
    full_date       DATE NOT NULL UNIQUE,
    day             SMALLINT NOT NULL,
    month           SMALLINT NOT NULL,
    month_name      VARCHAR(15) NOT NULL,
    quarter         SMALLINT NOT NULL,
    quarter_name    VARCHAR(6) NOT NULL,
    year            SMALLINT NOT NULL,
    week_of_year    SMALLINT NOT NULL,
    is_weekend      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Generate dates 2019–2025
INSERT INTO star_schema.dim_date (
    full_date, day, month, month_name, quarter,
    quarter_name, year, week_of_year, is_weekend
)
SELECT
    d::DATE,
    EXTRACT(DAY     FROM d)::SMALLINT,
    EXTRACT(MONTH   FROM d)::SMALLINT,
    TO_CHAR(d, 'Month'),
    EXTRACT(QUARTER FROM d)::SMALLINT,
    'Q' || EXTRACT(QUARTER FROM d)::TEXT,
    EXTRACT(YEAR    FROM d)::SMALLINT,
    EXTRACT(WEEK    FROM d)::SMALLINT,
    EXTRACT(ISODOW  FROM d) IN (6,7)
FROM generate_series(
    '2019-01-01'::DATE,
    '2030-12-31'::DATE,
    '1 day'
) AS gs(d)
ON CONFLICT (full_date) DO NOTHING;

-- ------------------------------------------------------------
-- DIM_MODEL
-- مدل‌های AI از HuggingFace و GitHub
-- ------------------------------------------------------------
CREATE TABLE star_schema.dim_model (
    model_id            SERIAL PRIMARY KEY,
    model_name          VARCHAR(200) NOT NULL,
    model_full_name     VARCHAR(300),           -- org/model_name در HuggingFace
    company_name        VARCHAR(150) NOT NULL,
    model_category      VARCHAR(50) NOT NULL,   -- LLM, Vision, Coding, etc.
    model_type          VARCHAR(50),            -- Chat, Reasoning, Research, etc.
    license_type        VARCHAR(50),            -- Open Source, Proprietary, etc.
    release_date        DATE,
    hf_model_id         VARCHAR(300),           -- HuggingFace model ID
    github_repo         VARCHAR(300),           -- GitHub repo URL
    is_open_source      BOOLEAN DEFAULT FALSE,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ------------------------------------------------------------
-- DIM_COMPANY
-- شرکت‌های AI
-- ------------------------------------------------------------
CREATE TABLE star_schema.dim_company (
    company_id          SERIAL PRIMARY KEY,
    company_name        VARCHAR(150) NOT NULL UNIQUE,
    country             VARCHAR(100),
    founded_year        SMALLINT,
    company_type        VARCHAR(30),            -- Public, Private, Research
    hq_city             VARCHAR(100),
    website             VARCHAR(255),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Seed companies
INSERT INTO star_schema.dim_company
    (company_name, country, founded_year, company_type, hq_city, website)
VALUES
    ('OpenAI',        'USA',    2015, 'Private',  'San Francisco', 'openai.com'),
    ('Anthropic',     'USA',    2021, 'Private',  'San Francisco', 'anthropic.com'),
    ('Google',        'USA',    1998, 'Public',   'Mountain View', 'google.com'),
    ('Meta',          'USA',    2004, 'Public',   'Menlo Park',    'meta.com'),
    ('Mistral AI',    'France', 2023, 'Private',  'Paris',         'mistral.ai'),
    ('Microsoft',     'USA',    1975, 'Public',   'Redmond',       'microsoft.com'),
    ('Cohere',        'Canada', 2019, 'Private',  'Toronto',       'cohere.com'),
    ('01.AI',         'China',  2023, 'Private',  'Beijing',       '01.ai'),
    ('DeepSeek',      'China',  2023, 'Private',  'Hangzhou',      'deepseek.com'),
    ('Nvidia',        'USA',    1993, 'Public',   'Santa Clara',   'nvidia.com'),
    ('Hugging Face',  'USA',    2016, 'Private',  'New York',      'huggingface.co'),
    ('Allen AI',      'USA',    2014, 'Research', 'Seattle',       'allenai.org'),
    ('xAI',           'USA',    2023, 'Private',  'San Francisco', 'x.ai'),
    ('Apple',         'USA',    1976, 'Public',   'Cupertino',     'apple.com'),
    ('Amazon',        'USA',    1994, 'Public',   'Seattle',       'aws.amazon.com');

-- ------------------------------------------------------------
-- DIM_BENCHMARK
-- معیارهای ارزیابی مدل‌ها
-- ------------------------------------------------------------
CREATE TABLE star_schema.dim_benchmark (
    benchmark_id        SERIAL PRIMARY KEY,
    benchmark_name      VARCHAR(100) NOT NULL UNIQUE,
    benchmark_category  VARCHAR(50) NOT NULL,   -- Reasoning, Coding, Math, etc.
    description         TEXT,
    max_score           NUMERIC(8,2),
    higher_is_better    BOOLEAN DEFAULT TRUE,
    source              VARCHAR(100),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Seed benchmarks
INSERT INTO star_schema.dim_benchmark
    (benchmark_name, benchmark_category, description, max_score, source)
VALUES
    ('MMLU',          'Knowledge',  'Massive Multitask Language Understanding', 100.0, 'Papers with Code'),
    ('HumanEval',     'Coding',     'Python coding benchmark',                  100.0, 'OpenAI'),
    ('GSM8K',         'Math',       'Grade school math problems',               100.0, 'OpenAI'),
    ('MATH',          'Math',       'Competition mathematics',                  100.0, 'Papers with Code'),
    ('HellaSwag',     'Reasoning',  'Commonsense reasoning',                    100.0, 'Papers with Code'),
    ('ARC-C',         'Reasoning',  'AI2 Reasoning Challenge',                  100.0, 'Allen AI'),
    ('TruthfulQA',    'Safety',     'Truthfulness evaluation',                  100.0, 'Papers with Code'),
    ('MBPP',          'Coding',     'Mostly Basic Python Problems',             100.0, 'Google'),
    ('BIG-Bench',     'General',    'Beyond the Imitation Game Benchmark',      100.0, 'Google'),
    ('GPQA',          'Science',    'Graduate-Level Google-Proof Q&A',          100.0, 'Papers with Code'),
    ('SWE-bench',     'Coding',     'Software Engineering benchmark',           100.0, 'Papers with Code'),
    ('LMSYS-Arena',   'Preference', 'Human preference Elo rating',             2000.0, 'LMSYS');

-- ------------------------------------------------------------
-- DIM_CATEGORY
-- دسته‌بندی مدل‌ها
-- ------------------------------------------------------------
CREATE TABLE star_schema.dim_category (
    category_id         SERIAL PRIMARY KEY,
    category_name       VARCHAR(50) NOT NULL UNIQUE,
    category_type       VARCHAR(50),
    description         TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO star_schema.dim_category (category_name, category_type, description)
VALUES
    ('Chat',        'Use Case',  'General conversation and assistance'),
    ('Coding',      'Use Case',  'Code generation and debugging'),
    ('Reasoning',   'Use Case',  'Logic and complex problem solving'),
    ('Research',    'Use Case',  'Academic and scientific tasks'),
    ('Vision',      'Modality',  'Image understanding and generation'),
    ('Multimodal',  'Modality',  'Text, image, audio combined'),
    ('Embedding',   'Technical', 'Vector embeddings for search'),
    ('Fine-tuned',  'Technical', 'Task-specific fine-tuned models');


-- ============================================================
-- FACT TABLES
-- ============================================================

-- ------------------------------------------------------------
-- FACT_MODEL_ADOPTION
-- دانلود و محبوبیت مدل‌ها — از HuggingFace و GitHub
-- Grain: یک مدل در یک ماه
-- ------------------------------------------------------------
CREATE TABLE star_schema.fact_model_adoption (
    adoption_id             SERIAL PRIMARY KEY,
    model_id                INT NOT NULL REFERENCES star_schema.dim_model(model_id),
    company_id              INT NOT NULL REFERENCES star_schema.dim_company(company_id),
    date_id                 INT NOT NULL REFERENCES star_schema.dim_date(date_id),
    -- HuggingFace Metrics
    hf_downloads            BIGINT,             -- تعداد دانلود از HuggingFace
    hf_likes                INT,                -- تعداد لایک
    hf_monthly_downloads    BIGINT,             -- دانلود ماهانه
    -- GitHub Metrics
    github_stars            INT,                -- تعداد ستاره
    github_forks            INT,                -- تعداد fork
    github_watchers         INT,
    github_open_issues      INT,
    -- Trend
    is_trending             BOOLEAN DEFAULT FALSE,
    trend_rank              SMALLINT,           -- رتبه در trending
    -- Source
    data_source             VARCHAR(50),        -- 'huggingface' or 'github'
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_adoption UNIQUE (model_id, date_id, data_source)
);

-- ------------------------------------------------------------
-- FACT_USER_USAGE
-- استفاده واقعی کاربران — از OpenRouter
-- Grain: یک مدل در یک ماه
-- ------------------------------------------------------------
CREATE TABLE star_schema.fact_user_usage (
    usage_id                SERIAL PRIMARY KEY,
    model_id                INT NOT NULL REFERENCES star_schema.dim_model(model_id),
    company_id              INT NOT NULL REFERENCES star_schema.dim_company(company_id),
    date_id                 INT NOT NULL REFERENCES star_schema.dim_date(date_id),
    -- Usage Metrics
    total_requests          BIGINT,             -- تعداد درخواست‌ها
    total_tokens            BIGINT,             -- تعداد توکن‌ها
    prompt_tokens           BIGINT,
    completion_tokens       BIGINT,
    unique_users            INT,
    -- Market Share
    usage_share_pct         NUMERIC(7,4),       -- سهم از کل استفاده
    -- Trend
    usage_rank              SMALLINT,           -- رتبه استفاده
    growth_rate_pct         NUMERIC(7,4),       -- رشد نسبت به ماه قبل
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_usage UNIQUE (model_id, date_id)
);

-- ------------------------------------------------------------
-- FACT_HUMAN_PREFERENCE
-- ترجیح کاربران — از LMSYS Arena
-- Grain: یک مدل در یک دوره زمانی
-- ------------------------------------------------------------
CREATE TABLE star_schema.fact_human_preference (
    preference_id           SERIAL PRIMARY KEY,
    model_id                INT NOT NULL REFERENCES star_schema.dim_model(model_id),
    company_id              INT NOT NULL REFERENCES star_schema.dim_company(company_id),
    date_id                 INT NOT NULL REFERENCES star_schema.dim_date(date_id),
    -- LMSYS Arena Metrics
    elo_rating              NUMERIC(8,2),       -- Elo rating
    arena_rank              SMALLINT,           -- رتبه در Arena
    total_votes             INT,                -- تعداد رأی
    win_rate_pct            NUMERIC(7,4),       -- درصد برد
    loss_rate_pct           NUMERIC(7,4),       -- درصد باخت
    tie_rate_pct            NUMERIC(7,4),       -- درصد تساوی
    -- Confidence
    confidence_interval_low  NUMERIC(8,2),
    confidence_interval_high NUMERIC(8,2),
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_preference UNIQUE (model_id, date_id)
);

-- ------------------------------------------------------------
-- FACT_MODEL_PERFORMANCE
-- عملکرد فنی مدل‌ها — از Papers with Code
-- Grain: یک مدل روی یک benchmark
-- ------------------------------------------------------------
CREATE TABLE star_schema.fact_model_performance (
    performance_id          SERIAL PRIMARY KEY,
    model_id                INT NOT NULL REFERENCES star_schema.dim_model(model_id),
    company_id              INT NOT NULL REFERENCES star_schema.dim_company(company_id),
    benchmark_id            INT NOT NULL REFERENCES star_schema.dim_benchmark(benchmark_id),
    date_id                 INT NOT NULL REFERENCES star_schema.dim_date(date_id),
    -- Performance Metrics
    score                   NUMERIC(8,4),       -- نمره در benchmark
    rank_overall            SMALLINT,           -- رتبه کلی
    rank_in_category        SMALLINT,           -- رتبه در دسته
    is_sota                 BOOLEAN DEFAULT FALSE, -- State of the Art
    -- Context
    few_shot                SMALLINT,           -- تعداد مثال‌ها (0-shot, 5-shot)
    paper_url               VARCHAR(500),
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_performance UNIQUE (model_id, benchmark_id, date_id)
);

-- ------------------------------------------------------------
-- FACT_COMPANY_INFLUENCE
-- تأثیر شرکت‌ها — ترکیب چند منبع
-- Grain: یک شرکت در یک ماه
-- ------------------------------------------------------------
CREATE TABLE star_schema.fact_company_influence (
    influence_id            SERIAL PRIMARY KEY,
    company_id              INT NOT NULL REFERENCES star_schema.dim_company(company_id),
    date_id                 INT NOT NULL REFERENCES star_schema.dim_date(date_id),
    -- Market Share (از OpenRouter)
    usage_market_share_pct  NUMERIC(7,4),
    -- Preference Share (از LMSYS)
    preference_share_pct    NUMERIC(7,4),
    -- Adoption Share (از HuggingFace)
    download_market_share_pct NUMERIC(7,4),
    -- Composite Score
    influence_score         NUMERIC(8,2),       -- امتیاز نفوذ کلی
    influence_rank          SMALLINT,
    -- Model Count
    active_models_count     SMALLINT,
    -- Growth
    influence_growth_pct    NUMERIC(7,4),
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_influence UNIQUE (company_id, date_id)
);

-- ------------------------------------------------------------
-- FACT_MODEL_CATEGORY
-- طبقه‌بندی مدل‌ها
-- Grain: یک مدل در یک دسته در یک ماه
-- ------------------------------------------------------------
CREATE TABLE star_schema.fact_model_category (
    category_fact_id        SERIAL PRIMARY KEY,
    model_id                INT NOT NULL REFERENCES star_schema.dim_model(model_id),
    company_id              INT NOT NULL REFERENCES star_schema.dim_company(company_id),
    category_id             INT NOT NULL REFERENCES star_schema.dim_category(category_id),
    date_id                 INT NOT NULL REFERENCES star_schema.dim_date(date_id),
    -- Metrics per category
    category_rank           SMALLINT,
    usage_in_category_pct   NUMERIC(7,4),
    downloads_in_category   BIGINT,
    is_top_in_category      BOOLEAN DEFAULT FALSE,
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_model_category UNIQUE (model_id, category_id, date_id)
);


-- ============================================================
-- INDEXES
-- ============================================================
CREATE INDEX idx_adoption_model    ON star_schema.fact_model_adoption(model_id);
CREATE INDEX idx_adoption_date     ON star_schema.fact_model_adoption(date_id);
CREATE INDEX idx_adoption_company  ON star_schema.fact_model_adoption(company_id);
CREATE INDEX idx_usage_model       ON star_schema.fact_user_usage(model_id);
CREATE INDEX idx_usage_date        ON star_schema.fact_user_usage(date_id);
CREATE INDEX idx_pref_model        ON star_schema.fact_human_preference(model_id);
CREATE INDEX idx_pref_date         ON star_schema.fact_human_preference(date_id);
CREATE INDEX idx_perf_model        ON star_schema.fact_model_performance(model_id);
CREATE INDEX idx_perf_benchmark    ON star_schema.fact_model_performance(benchmark_id);
CREATE INDEX idx_inf_company       ON star_schema.fact_company_influence(company_id);
CREATE INDEX idx_inf_date          ON star_schema.fact_company_influence(date_id);
CREATE INDEX idx_model_company     ON star_schema.dim_model(company_name);
CREATE INDEX idx_model_category    ON star_schema.dim_model(model_category);
CREATE INDEX idx_date_year         ON star_schema.dim_date(year);
CREATE INDEX idx_date_month        ON star_schema.dim_date(year, month);


-- ============================================================
-- VIEWS برای Dashboard
-- ============================================================

-- View: Model Adoption Summary
CREATE OR REPLACE VIEW star_schema.vw_model_adoption AS
SELECT
    dm.model_name, dm.company_name, dm.model_category,
    dm.is_open_source, dc.country,
    dd.year, dd.month, dd.month_name, dd.quarter_name,
    fma.hf_downloads, fma.hf_likes, fma.hf_monthly_downloads,
    fma.github_stars, fma.github_forks,
    fma.is_trending, fma.trend_rank
FROM star_schema.fact_model_adoption fma
JOIN star_schema.dim_model   dm ON fma.model_id   = dm.model_id
JOIN star_schema.dim_company dc ON fma.company_id = dc.company_id
JOIN star_schema.dim_date    dd ON fma.date_id    = dd.date_id;

-- View: Human Preference Summary
CREATE OR REPLACE VIEW star_schema.vw_human_preference AS
SELECT
    dm.model_name, dm.company_name, dm.model_category,
    dc.country,
    dd.year, dd.month, dd.month_name,
    fhp.elo_rating, fhp.arena_rank, fhp.total_votes,
    fhp.win_rate_pct, fhp.loss_rate_pct
FROM star_schema.fact_human_preference fhp
JOIN star_schema.dim_model   dm ON fhp.model_id   = dm.model_id
JOIN star_schema.dim_company dc ON fhp.company_id = dc.company_id
JOIN star_schema.dim_date    dd ON fhp.date_id    = dd.date_id;

-- View: Model Performance Summary
CREATE OR REPLACE VIEW star_schema.vw_model_performance AS
SELECT
    dm.model_name, dm.company_name, dm.model_category,
    db.benchmark_name, db.benchmark_category,
    dd.year, dd.month,
    fmp.score, fmp.rank_overall, fmp.is_sota
FROM star_schema.fact_model_performance fmp
JOIN star_schema.dim_model     dm ON fmp.model_id     = dm.model_id
JOIN star_schema.dim_company   dc ON fmp.company_id   = dc.company_id
JOIN star_schema.dim_benchmark db ON fmp.benchmark_id = db.benchmark_id
JOIN star_schema.dim_date      dd ON fmp.date_id      = dd.date_id;

-- View: Company Influence Summary
CREATE OR REPLACE VIEW star_schema.vw_company_influence AS
SELECT
    dc.company_name, dc.country, dc.company_type,
    dd.year, dd.month, dd.month_name,
    fci.usage_market_share_pct,
    fci.preference_share_pct,
    fci.download_market_share_pct,
    fci.influence_score,
    fci.influence_rank,
    fci.active_models_count,
    fci.influence_growth_pct
FROM star_schema.fact_company_influence fci
JOIN star_schema.dim_company dc ON fci.company_id = dc.company_id
JOIN star_schema.dim_date    dd ON fci.date_id    = dd.date_id;


-- ============================================================
-- VERIFY
-- ============================================================
SELECT
    schemaname,
    tablename,
    'table' AS object_type
FROM pg_tables
WHERE schemaname IN ('star_schema','staging')
UNION ALL
SELECT schemaname, viewname, 'view'
FROM pg_views
WHERE schemaname = 'star_schema'
ORDER BY schemaname, object_type, tablename;

-- ============================================================
-- END OF DDL
-- AI Intelligence Data Warehouse
-- 4 Dimension Tables + 6 Fact Tables + 4 Views
-- ============================================================
