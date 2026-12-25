-- =============================================================================
-- JobScope – Job Market Insights Analyzer
-- Stage 4: SQLite Relational Schema, Constraints, Indexes, and Views
-- Database Location: data/jobscope.db
-- =============================================================================

PRAGMA foreign_keys = ON;

-- -----------------------------------------------------------------------------
-- 1. COMPANIES DIMENSION TABLE (from cleaned_companies.csv)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS companies (
    company_id      INTEGER PRIMARY KEY,
    company_name    TEXT NOT NULL,
    description     TEXT,
    company_size    INTEGER CHECK (company_size IS NULL OR company_size >= 0),
    state           TEXT,
    country         TEXT,
    city            TEXT,
    zip_code        TEXT,
    address         TEXT,
    url             TEXT
);

-- -----------------------------------------------------------------------------
-- 2. COMPANY INDUSTRIES BRIDGE TABLE (from cleaned_company_industries.csv)
--    Preserves companies with multiple distinct industries via composite PK.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS company_industries (
    company_id      INTEGER NOT NULL,
    industry        TEXT NOT NULL,
    PRIMARY KEY (company_id, industry),
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

-- -----------------------------------------------------------------------------
-- 3. COMPANY SPECIALITIES BRIDGE TABLE (from cleaned_company_specialities.csv)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS company_specialities (
    company_id      INTEGER NOT NULL,
    speciality      TEXT NOT NULL,
    PRIMARY KEY (company_id, speciality),
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

-- -----------------------------------------------------------------------------
-- 4. COMPANY EMPLOYEE COUNTS SNAPSHOTS (from cleaned_employee_counts.csv)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS employee_counts (
    company_id      INTEGER NOT NULL,
    employee_count  INTEGER NOT NULL CHECK (employee_count >= 0),
    follower_count  INTEGER NOT NULL CHECK (follower_count >= 0),
    time_recorded   INTEGER NOT NULL CHECK (time_recorded > 0),
    recorded_at     TEXT NOT NULL,
    PRIMARY KEY (company_id, time_recorded),
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

-- -----------------------------------------------------------------------------
-- 5. JOB POSTINGS FACT TABLE (from cleaned_postings.csv)
--    Contains standardized columns, preserved source columns, and Stage 3
--    validated salary, date, location, and skill features.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS job_postings (
    job_id                      INTEGER PRIMARY KEY,
    company_name                TEXT NOT NULL,
    job_title                   TEXT NOT NULL,
    job_description             TEXT,
    salary_max                  REAL CHECK (salary_max IS NULL OR salary_max >= 0),
    pay_period                  TEXT,
    location                    TEXT NOT NULL,
    company_id                  INTEGER,
    views                       INTEGER CHECK (views IS NULL OR views >= 0),
    med_salary                  REAL CHECK (med_salary IS NULL OR med_salary >= 0),
    salary_min                  REAL CHECK (salary_min IS NULL OR salary_min >= 0),
    employment_type             TEXT NOT NULL,
    applies                     INTEGER CHECK (applies IS NULL OR applies >= 0),
    original_listed_time        INTEGER,
    remote_allowed              INTEGER CHECK (remote_allowed IS NULL OR remote_allowed IN (0, 1)),
    job_posting_url             TEXT,
    application_url             TEXT,
    application_type            TEXT,
    expiry                      INTEGER,
    closed_time                 INTEGER,
    experience_level            TEXT NOT NULL,
    required_skills             TEXT,
    posting_date                TEXT,
    posting_domain              TEXT,
    sponsored                   INTEGER CHECK (sponsored IS NULL OR sponsored IN (0, 1)),
    work_type                   TEXT,
    salary_currency             TEXT,
    compensation_type           TEXT,
    normalized_salary           REAL CHECK (normalized_salary IS NULL OR normalized_salary >= 0),
    zip_code                    TEXT,
    fips                        TEXT,
    has_job_description         INTEGER NOT NULL CHECK (has_job_description IN (0, 1)),
    is_remote_allowed           INTEGER CHECK (is_remote_allowed IS NULL OR is_remote_allowed IN (0, 1)),
    listed_time_ms              INTEGER,
    original_listed_date        TEXT,
    expiry_date                 TEXT,
    closed_date                 TEXT,
    annual_salary_native        REAL CHECK (annual_salary_native IS NULL OR annual_salary_native > 0),
    annual_salary_usd           REAL CHECK (annual_salary_usd IS NULL OR annual_salary_usd > 0),
    annual_salary_min_usd       REAL CHECK (annual_salary_min_usd IS NULL OR annual_salary_min_usd > 0),
    annual_salary_max_usd       REAL CHECK (annual_salary_max_usd IS NULL OR annual_salary_max_usd > 0),
    salary_outlier_flag         INTEGER CHECK (salary_outlier_flag IS NULL OR salary_outlier_flag IN (0, 1)),
    is_salary_plausible         INTEGER CHECK (is_salary_plausible IS NULL OR is_salary_plausible IN (0, 1)),
    salary_validation_reason    TEXT,
    annual_salary_usd_clean     REAL CHECK (annual_salary_usd_clean IS NULL OR annual_salary_usd_clean > 0),
    city                        TEXT,
    state                       TEXT,
    country                     TEXT,
    extracted_skills            TEXT,
    extracted_skills_count      INTEGER NOT NULL DEFAULT 0 CHECK (extracted_skills_count >= 0),
    CHECK (
        salary_min IS NULL
        OR salary_max IS NULL
        OR salary_min <= salary_max
        OR salary_outlier_flag = 1
    ),
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE SET NULL
);

-- -----------------------------------------------------------------------------
-- 6. PERFORMANCE INDEXES
-- -----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_companies_name ON companies(company_name);
CREATE INDEX IF NOT EXISTS idx_companies_country_state ON companies(country, state);

CREATE INDEX IF NOT EXISTS idx_company_industries_industry ON company_industries(industry);
CREATE INDEX IF NOT EXISTS idx_company_specialities_speciality ON company_specialities(speciality);
CREATE INDEX IF NOT EXISTS idx_employee_counts_company_time ON employee_counts(company_id, time_recorded DESC);

CREATE INDEX IF NOT EXISTS idx_postings_company_id ON job_postings(company_id);
CREATE INDEX IF NOT EXISTS idx_postings_job_title ON job_postings(job_title);
CREATE INDEX IF NOT EXISTS idx_postings_employment_type ON job_postings(employment_type);
CREATE INDEX IF NOT EXISTS idx_postings_experience_level ON job_postings(experience_level);
CREATE INDEX IF NOT EXISTS idx_postings_location ON job_postings(location);
CREATE INDEX IF NOT EXISTS idx_postings_country_state_city ON job_postings(country, state, city);
CREATE INDEX IF NOT EXISTS idx_postings_posting_date ON job_postings(posting_date);
CREATE INDEX IF NOT EXISTS idx_postings_plausible_salary ON job_postings(is_salary_plausible, annual_salary_usd_clean);
CREATE INDEX IF NOT EXISTS idx_postings_remote ON job_postings(is_remote_allowed);

-- -----------------------------------------------------------------------------
-- 7. ANALYTICAL SQL VIEWS
-- -----------------------------------------------------------------------------

-- View 1: job_market_overview
-- Enriches postings with company size and deduplicated industry list (no row fan-out)
CREATE VIEW IF NOT EXISTS job_market_overview AS
WITH industry_agg AS (
    SELECT
        company_id,
        GROUP_CONCAT(industry, '; ') AS industries
    FROM company_industries
    GROUP BY company_id
)
SELECT
    jp.job_id,
    jp.job_title,
    jp.company_id,
    jp.company_name,
    c.company_size,
    ia.industries,
    jp.employment_type,
    jp.experience_level,
    jp.location,
    jp.city,
    jp.state,
    jp.country,
    COALESCE(jp.is_remote_allowed, 0) AS is_remote_allowed,
    jp.posting_date,
    jp.pay_period,
    jp.salary_currency,
    jp.is_salary_plausible,
    jp.annual_salary_usd_clean,
    jp.extracted_skills,
    jp.extracted_skills_count,
    jp.views,
    jp.applies
FROM job_postings AS jp
LEFT JOIN companies AS c
    ON jp.company_id = c.company_id
LEFT JOIN industry_agg AS ia
    ON jp.company_id = ia.company_id;

-- View 2: salary_insights
-- Strictly restricts to validated, plausible USD salary records
CREATE VIEW IF NOT EXISTS salary_insights AS
SELECT
    jp.job_id,
    jp.job_title,
    jp.company_id,
    jp.company_name,
    jp.experience_level,
    jp.employment_type,
    jp.location,
    jp.city,
    jp.state,
    jp.country,
    COALESCE(jp.is_remote_allowed, 0) AS is_remote_allowed,
    jp.pay_period,
    jp.salary_currency,
    jp.salary_min,
    jp.salary_max,
    jp.med_salary,
    jp.annual_salary_min_usd,
    jp.annual_salary_max_usd,
    jp.annual_salary_usd_clean
FROM job_postings AS jp
WHERE jp.is_salary_plausible = 1
  AND jp.salary_currency = 'USD'
  AND jp.annual_salary_usd_clean IS NOT NULL;

-- View 3: location_insights
-- Aggregates job volume, remote availability, and validated USD salaries by location
CREATE VIEW IF NOT EXISTS location_insights AS
SELECT
    location,
    city,
    state,
    country,
    COUNT(*) AS total_postings,
    SUM(CASE WHEN is_remote_allowed = 1 THEN 1 ELSE 0 END) AS remote_allowed_postings,
    COUNT(DISTINCT company_id) AS unique_companies,
    COUNT(annual_salary_usd_clean) AS validated_salary_postings,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_annual_salary_usd,
    ROUND(MIN(annual_salary_usd_clean), 2) AS min_annual_salary_usd,
    ROUND(MAX(annual_salary_usd_clean), 2) AS max_annual_salary_usd
FROM job_postings
GROUP BY location, city, state, country;

-- View 4: company_hiring_insights
-- Combines company profile, latest employee snapshot, industries, and hiring/salary KPIs
CREATE VIEW IF NOT EXISTS company_hiring_insights AS
WITH latest_emp AS (
    SELECT
        ec.company_id,
        ec.employee_count,
        ec.follower_count,
        ec.recorded_at
    FROM employee_counts AS ec
    INNER JOIN (
        SELECT company_id, MAX(time_recorded) AS max_ts
        FROM employee_counts
        GROUP BY company_id
    ) AS latest
        ON ec.company_id = latest.company_id
       AND ec.time_recorded = latest.max_ts
),
industry_agg AS (
    SELECT
        company_id,
        GROUP_CONCAT(industry, '; ') AS industries
    FROM company_industries
    GROUP BY company_id
)
SELECT
    c.company_id,
    c.company_name,
    c.company_size,
    c.city AS hq_city,
    c.state AS hq_state,
    c.country AS hq_country,
    ia.industries,
    le.employee_count AS latest_employee_count,
    le.follower_count AS latest_follower_count,
    COUNT(jp.job_id) AS total_postings,
    COUNT(DISTINCT jp.job_title) AS unique_job_titles,
    SUM(CASE WHEN jp.is_remote_allowed = 1 THEN 1 ELSE 0 END) AS remote_postings,
    COUNT(jp.annual_salary_usd_clean) AS validated_salary_postings,
    ROUND(AVG(jp.annual_salary_usd_clean), 2) AS avg_annual_salary_usd
FROM companies AS c
LEFT JOIN job_postings AS jp
    ON c.company_id = jp.company_id
LEFT JOIN latest_emp AS le
    ON c.company_id = le.company_id
LEFT JOIN industry_agg AS ia
    ON c.company_id = ia.company_id
GROUP BY
    c.company_id,
    c.company_name,
    c.company_size,
    c.city,
    c.state,
    c.country,
    ia.industries,
    le.employee_count,
    le.follower_count;
