-- =============================================================================
-- JobScope – Job Market Insights Analyzer
-- Stage 4: Analytical SQL Queries (SQLite)
-- Rules:
--   * All salary metrics strictly use validated USD compensation
--     (`annual_salary_usd_clean` / `salary_insights` view) where
--     `is_salary_plausible = 1` and `salary_currency = 'USD'`.
--   * Different currencies are never mixed.
-- =============================================================================

-- === BASIC ANALYSIS ===

-- 1. Total number of job postings
SELECT
    COUNT(*) AS total_job_postings,
    COUNT(DISTINCT company_id) AS unique_linked_companies,
    COUNT(annual_salary_usd_clean) AS postings_with_validated_usd_salary
FROM job_postings;

-- 2. Total number of companies
SELECT
    COUNT(*) AS total_companies,
    COUNT(DISTINCT country) AS countries_represented
FROM companies;

-- 3. Most popular job titles
SELECT
    job_title,
    COUNT(*) AS posting_count,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_validated_salary_usd
FROM job_postings
GROUP BY job_title
ORDER BY posting_count DESC
LIMIT 20;

-- 4. Jobs by employment type
SELECT
    employment_type,
    COUNT(*) AS posting_count,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM job_postings), 2) AS share_pct
FROM job_postings
GROUP BY employment_type
ORDER BY posting_count DESC;

-- 5. Jobs by experience level
SELECT
    experience_level,
    COUNT(*) AS posting_count,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM job_postings), 2) AS share_pct
FROM job_postings
GROUP BY experience_level
ORDER BY posting_count DESC;

-- === SKILL AND INDUSTRY ANALYSIS ===

-- 6. Most demanded technical skills (extracted from postings text)
WITH RECURSIVE split_skills(job_id, skill, rest) AS (
    SELECT
        job_id,
        TRIM(
            CASE
                WHEN INSTR(extracted_skills, ',') > 0
                THEN SUBSTR(extracted_skills, 1, INSTR(extracted_skills, ',') - 1)
                ELSE extracted_skills
            END
        ) AS skill,
        CASE
            WHEN INSTR(extracted_skills, ',') > 0
            THEN LTRIM(SUBSTR(extracted_skills, INSTR(extracted_skills, ',') + 1))
            ELSE ''
        END AS rest
    FROM job_postings
    WHERE extracted_skills IS NOT NULL
      AND TRIM(extracted_skills) <> ''
    UNION ALL
    SELECT
        job_id,
        TRIM(
            CASE
                WHEN INSTR(rest, ',') > 0
                THEN SUBSTR(rest, 1, INSTR(rest, ',') - 1)
                ELSE rest
            END
        ) AS skill,
        CASE
            WHEN INSTR(rest, ',') > 0
            THEN LTRIM(SUBSTR(rest, INSTR(rest, ',') + 1))
            ELSE ''
        END AS rest
    FROM split_skills
    WHERE rest <> ''
)
SELECT
    skill,
    COUNT(DISTINCT job_id) AS posting_count
FROM split_skills
WHERE skill <> ''
GROUP BY skill
ORDER BY posting_count DESC
LIMIT 25;

-- 7. Job postings by industry
SELECT
    ci.industry,
    COUNT(DISTINCT jp.job_id) AS posting_count,
    COUNT(DISTINCT jp.company_id) AS hiring_companies
FROM company_industries AS ci
INNER JOIN job_postings AS jp
    ON ci.company_id = jp.company_id
GROUP BY ci.industry
ORDER BY posting_count DESC
LIMIT 20;

-- 8. Companies hiring across multiple industries
SELECT
    c.company_id,
    c.company_name,
    COUNT(DISTINCT ci.industry) AS industry_count,
    GROUP_CONCAT(DISTINCT ci.industry) AS industries,
    COUNT(DISTINCT jp.job_id) AS posting_count
FROM companies AS c
INNER JOIN company_industries AS ci
    ON c.company_id = ci.company_id
LEFT JOIN job_postings AS jp
    ON c.company_id = jp.company_id
GROUP BY c.company_id, c.company_name
HAVING COUNT(DISTINCT ci.industry) > 1
ORDER BY posting_count DESC, industry_count DESC;

-- === SALARY ANALYSIS (VALIDATED USD ONLY) ===

-- 9. Average validated annual salary by job title (minimum 10 validated postings)
SELECT
    job_title,
    COUNT(*) AS validated_postings,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd,
    ROUND(MIN(annual_salary_usd_clean), 2) AS min_salary_usd,
    ROUND(MAX(annual_salary_usd_clean), 2) AS max_salary_usd
FROM salary_insights
GROUP BY job_title
HAVING COUNT(*) >= 10
ORDER BY validated_postings DESC
LIMIT 20;

-- 10. Highest-paying job roles (minimum 10 validated USD postings)
SELECT
    job_title,
    COUNT(*) AS validated_postings,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd,
    ROUND(MIN(annual_salary_usd_clean), 2) AS min_salary_usd,
    ROUND(MAX(annual_salary_usd_clean), 2) AS max_salary_usd
FROM salary_insights
GROUP BY job_title
HAVING COUNT(*) >= 10
ORDER BY avg_salary_usd DESC
LIMIT 20;

-- 11. Salary comparison by experience level (validated USD)
SELECT
    experience_level,
    COUNT(*) AS validated_postings,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd,
    ROUND(MIN(annual_salary_usd_clean), 2) AS min_salary_usd,
    ROUND(MAX(annual_salary_usd_clean), 2) AS max_salary_usd
FROM salary_insights
GROUP BY experience_level
ORDER BY avg_salary_usd DESC;

-- 12. Minimum and maximum validated salaries overall and by original pay period
SELECT
    pay_period,
    COUNT(*) AS validated_postings,
    ROUND(MIN(annual_salary_usd_clean), 2) AS min_annual_usd,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_annual_usd,
    ROUND(MAX(annual_salary_usd_clean), 2) AS max_annual_usd
FROM salary_insights
GROUP BY pay_period
ORDER BY validated_postings DESC;

-- 13. Salary distribution by employment type (validated USD)
SELECT
    employment_type,
    COUNT(*) AS validated_postings,
    ROUND(MIN(annual_salary_usd_clean), 2) AS min_salary_usd,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd,
    ROUND(MAX(annual_salary_usd_clean), 2) AS max_salary_usd
FROM salary_insights
GROUP BY employment_type
ORDER BY avg_salary_usd DESC;

-- === LOCATION ANALYSIS ===

-- 14. Top hiring locations (via location_insights view)
SELECT
    location,
    city,
    state,
    country,
    total_postings,
    remote_allowed_postings,
    avg_annual_salary_usd
FROM location_insights
ORDER BY total_postings DESC
LIMIT 20;

-- 15. Job postings by state and country where available
SELECT
    country,
    state,
    COUNT(*) AS posting_count,
    COUNT(annual_salary_usd_clean) AS validated_salary_postings,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd
FROM job_postings
WHERE country IS NOT NULL
  AND state IS NOT NULL
GROUP BY country, state
ORDER BY posting_count DESC
LIMIT 25;

-- 16. Remote versus on-site / unspecified job opportunities
SELECT
    CASE
        WHEN is_remote_allowed = 1 THEN 'Remote Allowed'
        ELSE 'On-site / Not Specified'
    END AS work_arrangement,
    COUNT(*) AS posting_count,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM job_postings), 2) AS share_pct,
    ROUND(AVG(annual_salary_usd_clean), 2) AS avg_validated_salary_usd
FROM job_postings
GROUP BY work_arrangement
ORDER BY posting_count DESC;

-- === COMPANY ANALYSIS ===

-- 17. Top companies by job-posting count
SELECT
    company_id,
    company_name,
    industries,
    total_postings,
    unique_job_titles,
    latest_employee_count,
    avg_annual_salary_usd
FROM company_hiring_insights
WHERE total_postings > 0
ORDER BY total_postings DESC
LIMIT 20;

-- 18. Companies with the highest employee counts (latest snapshot)
SELECT
    company_id,
    company_name,
    industries,
    latest_employee_count,
    latest_follower_count,
    total_postings
FROM company_hiring_insights
WHERE latest_employee_count IS NOT NULL
ORDER BY latest_employee_count DESC
LIMIT 20;

-- 19. Industry-wise company distribution
SELECT
    industry,
    COUNT(DISTINCT company_id) AS company_count
FROM company_industries
GROUP BY industry
ORDER BY company_count DESC
LIMIT 20;

-- 20. Companies with the most diverse job openings
SELECT
    company_id,
    company_name,
    industries,
    unique_job_titles,
    total_postings,
    avg_annual_salary_usd
FROM company_hiring_insights
WHERE total_postings > 0
ORDER BY unique_job_titles DESC, total_postings DESC
LIMIT 20;

-- 21. Top-paying industries by validated USD salary (minimum 20 validated postings)
SELECT
    ci.industry,
    COUNT(DISTINCT si.job_id) AS validated_postings,
    ROUND(AVG(si.annual_salary_usd_clean), 2) AS avg_salary_usd,
    ROUND(MIN(si.annual_salary_usd_clean), 2) AS min_salary_usd,
    ROUND(MAX(si.annual_salary_usd_clean), 2) AS max_salary_usd
FROM salary_insights AS si
INNER JOIN company_industries AS ci
    ON si.company_id = ci.company_id
GROUP BY ci.industry
HAVING COUNT(DISTINCT si.job_id) >= 20
ORDER BY avg_salary_usd DESC
LIMIT 20;
