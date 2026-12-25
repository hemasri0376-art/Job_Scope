# JobScope – Power BI Data Model Documentation

This document defines the Power BI semantic data model built from the eight clean, validated CSV datasets in `powerbi/data/`. All files are derived directly from the Stage 3 cleaned datasets (`data/processed/cleaned_*.csv`) with no fabricated records and no mixing of currencies.

---

## 1. Source CSV Overview & Filtering Rules

| # | File | Grain | Primary Key | Filtering & Missing-Value Rules |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `job_market_overview.csv` | 1 row per job posting | `job_id` | All 123,849 postings preserved. 1 orphan `company_id` (`23729571`) not in `company_analysis` is set to `NULL` for Power BI referential integrity. Non-USD or implausible salary rows keep `annual_salary_usd_clean` as `NULL`. |
| 2 | `salary_analysis.csv` | 1 row per validated USD posting | `job_id` | Strictly filtered to `is_salary_plausible == 1`, `salary_currency == "USD"`, and `annual_salary_usd_clean IS NOT NULL` (`35,474` rows). Raw `salary_min`, `salary_max`, and `med_salary` preserved as `NULL` when missing. |
| 3 | `skills_demand.csv` | 1 row per technical skill | `skill` | Aggregated from `extracted_skills` (`31,468` postings with matched skills). Salary columns use validated USD postings only. Includes `extraction_note` documenting the broad `\bexcel\b` token vs explicit `Microsoft/MS Excel` (`2,607`). |
| 4 | `job_role_analysis.csv` | 1 row per unique job title | `job_title` | Aggregated across all unique titles (`72,056` rows). Salary statistics use validated USD rows only (`NULL` when `validated_usd_salary_postings == 0`). |
| 5 | `company_analysis.csv` | 1 row per company | `company_id` | Derived from `cleaned_companies.csv` (`24,473` rows), enriched with deduplicated `primary_industry`, latest `employee_counts` snapshot, and hiring/validated-salary rollups. |
| 6 | `location_analysis.csv` | 1 row per raw location string | `location` | Aggregated across unique location strings (`8,526` rows). `location_granularity` separates `City-Level`, `State-Level`, `Country-Only Aggregate` (`United States`), and `Metro / Region Unstructured`. |
| 7 | `employment_analysis.csv` | 1 row per employment type | `employment_type` | Summary across all 7 employment categories (`Full-time`, `Contract`, `Part-time`, `Temporary`, `Internship`, `Volunteer`, `Other`). |
| 8 | `experience_analysis.csv` | 1 row per experience level | `experience_level` | Summary across all 7 experience tiers with `experience_sort_order` (`1`–`7`) for chronological/seniority sorting in Power BI visuals. |

---

## 2. Star-Schema Relationship Architecture

`job_market_overview` serves as the **central fact table**. Dimension/summary tables connect in `1:N` (One-to-Many, Single cross-filter direction) relationships into `job_market_overview`, and `salary_analysis` links `1:1` to `job_market_overview`:

```text
   company_analysis (1) ──────────< (N) job_market_overview (1) ────── (1) salary_analysis
   [company_id]                         [job_id]                           [job_id]
                                              │
   job_role_analysis (1) ─────────< (N) ──────┤
   [job_title]                                │
                                              │
   location_analysis (1) ─────────< (N) ──────┤
   [location]                                 │
                                              │
   employment_analysis (1) ───────< (N) ──────┤
   [employment_type]                          │
                                              │
   experience_analysis (1) ───────< (N) ──────┘
   [experience_level]

   skills_demand (Standalone Aggregated Skills Table — [skill])
```

### Recommended Relationship Configuration in Power BI Desktop

| From (Many / Child) | Column | To (One / Parent) | Column | Cardinality | Cross-Filter Direction | Active |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `job_market_overview` | `company_id` | `company_analysis` | `company_id` | Many-to-One (`*:1`) | Single | Yes |
| `job_market_overview` | `job_title` | `job_role_analysis` | `job_title` | Many-to-One (`*:1`) | Single | Yes |
| `job_market_overview` | `location` | `location_analysis` | `location` | Many-to-One (`*:1`) | Single | Yes |
| `job_market_overview` | `employment_type` | `employment_analysis` | `employment_type` | Many-to-One (`*:1`) | Single | Yes |
| `job_market_overview` | `experience_level` | `experience_analysis` | `experience_level` | Many-to-One (`*:1`) | Single | Yes |
| `salary_analysis` | `job_id` | `job_market_overview` | `job_id` | One-to-One (`1:1`) | Both (or Single from `job_market_overview` -> `salary_analysis`) | Yes |

> **Why `salary_analysis` should NOT also have active links to all 5 dimensions:** Connecting both `job_market_overview` and `salary_analysis` simultaneously to `company_analysis`, `location_analysis`, etc., creates ambiguous filter paths in Power BI. Keeping active relationships from the five dimensions into `job_market_overview` plus a single `1:1` link to `salary_analysis` ensures deterministic DAX filtering across all four report pages.

---

## 3. Recommended Power BI Data Types & Modeling Settings

### Date & Time Columns
- `job_market_overview[posting_date]` → **Date** (`YYYY-MM-DD`, ISO format; mark or link to a Power BI Calendar table if extending across multi-month refreshes).
- `salary_analysis[posting_date]` → **Date** (`YYYY-MM-DD`).
- `job_market_overview[posting_year_month]` → **Text** (`YYYY-MM`, for clean monthly grouping).

### Whole Number (`Int64`) Columns
- Keys & counts: `job_id`, `company_id`, `demand_rank`, `role_rank`, `experience_sort_order`, `posting_count`, `total_postings`, `unique_companies`, `unique_job_titles`, `remote_postings`, `entry_level_postings`, `internship_postings`, `validated_usd_salary_postings`, `extracted_skills_count`, `views`, `applies`, `company_size`, `industry_count`, `latest_employee_count`, `latest_follower_count`.
- Binary flags (`0`/`1`): `is_remote_allowed`, `is_salary_plausible`, `is_programming_language`, `is_cloud_technology`. *(Summarize By: **Don't summarize** on IDs, ranks, sort orders, and binary flags.)*

### Decimal Number (`Currency / Fixed Decimal`) Columns
- Monetary fields (format as `$#,##0`): `annual_salary_usd_clean`, `annual_salary_min_usd`, `annual_salary_max_usd`, `avg_annual_salary_usd`, `median_annual_salary_usd`, `p25_annual_salary_usd`, `p75_annual_salary_usd`, `min_annual_salary_usd`, `max_annual_salary_usd`.
- Percentage fields (format as `0.00` or divide by 100 as `%`): `share_pct`, `pct_all_postings`, `pct_skill_postings`.

### Power BI Column Properties Checklist
1. Select `experience_analysis[experience_level]` → **Sort by column** → `experience_sort_order`.
2. Set `location_analysis[city]`, `location_analysis[state]`, and `location_analysis[country]` **Data category** to *City*, *State or Province*, and *Country/Region* for map visuals.
3. Set **Summarize By = None** on `job_id`, `company_id`, `demand_rank`, `role_rank`, `company_size`, and `experience_sort_order`.
