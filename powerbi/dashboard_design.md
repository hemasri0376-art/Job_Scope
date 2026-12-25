# JobScope – Power BI Dashboard Design Specification

This specification defines the layout, visual architecture, interactivity, and styling standards for the 4-page **JobScope – Job Market Insights Analyzer** Power BI report built on `powerbi/data/*.csv` and `powerbi/measures.md`.

---

## 1. Visual Theme & Design System

| Element | Specification |
| :--- | :--- |
| **Canvas Size** | 16:9 Widescreen (`1280 x 720` px) |
| **Page Background** | Soft Cool Light Gray (`#F5F7FA`) with crisp white visual cards (`#FFFFFF`, 1px `#E2E8F0` border, 8px corner radius) |
| **Header Banner** | Dark Navy (`#0F172A`) with white title typography and subtle accent divider (`#2563EB`) |
| **Primary Accent Palette** | Deep Navy (`#0F172A`), Cobalt Blue (`#1D4ED8`), Steel Blue (`#3B82F6`), Sky Accent (`#60A5FA`), Emerald Highlight (`#059669`) |
| **Typography** | `Segoe UI` — Page Title: `18 pt Bold`; Card Value: `26 pt Bold`; Card Label: `10 pt Semibold (#64748B)`; Visual Title: `12 pt Bold (#0F172A)` |
| **Data Labels & Clutter Control** | Show direct data labels on top-N bar charts; remove redundant legends on single-series charts; turn off unnecessary axis gridlines |
| **Global Slicers** | Persistent top/left filter rail on relevant pages: `experience_level`, `employment_type`, `work_arrangement`, `location_granularity`, `primary_industry`, `posting_date` |

---

## 2. Page-by-Page Layout Specification

### PAGE 1: JOB MARKET OVERVIEW
**Goal:** Executive snapshot of market demand, hiring structure, top industries, and geographic distribution.

- **Top KPI Row (5 Cards):**
  1. `Total Job Postings` (`123,849`)
  2. `Total Companies` (`24,473` dimension / `24,474` linked IDs -> `24,473` in `company_analysis`)
  3. `Median Annual Salary` (`$82,500`)
  4. `Remote Job Share %` (`12.3%` — `15,246` remote-allowed postings)
  5. `Entry-Level Jobs` (`36,708`)
- **Middle Row (2 Visuals):**
  - **Left (Clustered Bar Chart):** *Job Postings by Employment Type* — Axis: `employment_analysis[employment_type]`, Value: `[Total Job Postings]`, sorted descending with `%` tooltips.
  - **Right (Clustered Column Chart):** *Job Postings by Experience Level* — Axis: `experience_analysis[experience_level]` (sorted by `experience_sort_order`), Value: `[Total Job Postings]`.
- **Bottom Row (2 Visuals):**
  - **Left (Horizontal Bar Chart — Top 10):** *Hiring Trends by Primary Industry* — Axis: `job_market_overview[primary_industry]` (exclude blank), Value: `[Total Job Postings]`.
  - **Right (Filled Map / Horizontal Bar Toggle):** *Job Distribution by Location* — Filter `location_analysis[location_granularity] = "City-Level"` (or State-level map using `state` + `country`) so country-only `"United States"` aggregates do not distort city rankings.

---

### PAGE 2: SKILLS ANALYSIS
**Goal:** Surface technical skill demand, compare core data tools, and separate programming languages from cloud ecosystems.

- **Top KPI Row (4 Cards):**
  1. `Total Skills` (`59` detected technical skills)
  2. `Most Demanded Unambiguous Tech Skill` (`SQL`)
  3. `SQL Demand Count` (`5,020`)
  4. `Python Demand Count` (`4,532`)
- **Left Half (Full-Height Horizontal Bar Chart):**
  - *Top 20 In-Demand Technical Skills* — Axis: `skills_demand[skill]`, Value: `SUM(skills_demand[posting_count])`, Visual-level filter: Top 20 by `posting_count`. Include subtitle callout noting `Excel` broad token (`17,700`) vs explicit `Microsoft/MS Excel` (`2,607`).
- **Right Half (3 Stacked/Split Visuals):**
  - **Top Right (Clustered Column Chart):** *Core Analytics Tools: Python vs SQL vs Excel* — Filter `skills_demand[skill]` IN `{"SQL", "Python", "Excel"}` with tooltip displaying `skills_demand[extraction_note]` and `median_annual_salary_usd`.
  - **Middle Right (Horizontal Bar Chart):** *Programming Language Demand* — Filter `skills_demand[is_programming_language] = 1`, Value: `SUM(skills_demand[posting_count])`.
  - **Bottom Right (Horizontal Bar Chart):** *Cloud Technology Demand* — Filter `skills_demand[is_cloud_technology] = 1`, Value: `SUM(skills_demand[posting_count])`.

---

### PAGE 3: SALARY INSIGHTS
**Goal:** Present validated USD compensation benchmarks without currency mixing or uncleaned extreme outliers.

- **Top Banner Note:** *"All compensation figures reflect 35,474 validated USD postings (`annual_salary_usd_clean`). Implausible unit mismatches and non-USD currencies are excluded."*
- **Top KPI Row (4 Cards):**
  1. `Validated Salary Postings` (`35,474`)
  2. `Average Annual Salary` (`$96,467`)
  3. `Median Annual Salary` (`$82,500`)
  4. `Average Salary by Experience` (interactive with Experience slicer)
- **Middle Row (2 Visuals):**
  - **Left (Clustered Column Chart):** *Validated Salary Distribution by Band* — Axis: `salary_analysis[salary_band]` (`< $40K`, `$40K - $75K`, `$75K - $110K`, `$110K - $150K`, `$150K+`), Value: `COUNTROWS(salary_analysis)`.
  - **Right (Clustered Bar Chart):** *Average & Median Salary by Experience Level* — Axis: `experience_analysis[experience_level]` (sorted by `experience_sort_order`), Values: `[Median Annual Salary]`, `[Average Annual Salary]`.
- **Bottom Row (2 Visuals):**
  - **Left (Horizontal Bar Chart — Top 15):** *Highest-Paying Job Titles (Min 20 Validated Postings)* — Axis: `job_role_analysis[job_title]`, Value: `MAX(job_role_analysis[median_annual_salary_usd])`, Filter: `job_role_analysis[validated_usd_salary_postings] >= 20`.
  - **Right (Clustered Bar Chart):** *Salary by Employment Type* — Axis: `employment_analysis[employment_type]`, Values: `[Median Annual Salary]`, `[Average Annual Salary]`.

---

### PAGE 4: COMPANY & LOCATION INSIGHTS
**Goal:** Identify top hiring employers, leading industries, regional job hubs, and remote-work compensation differences.

- **Top KPI Row (4 Cards):**
  1. `Total Dimension Companies` (`24,473`)
  2. `Full-Time Jobs` (`98,814`)
  3. `Median Salary (Remote)` (`$113,725`)
  4. `Median Salary (On-site / Unspecified)` (`$78,000`)
- **Top Row (2 Visuals):**
  - **Left (Horizontal Bar Chart — Top 15):** *Top Hiring Companies* — Axis: `company_analysis[company_name]`, Value: `SUM(company_analysis[total_postings])`, Filter: `total_postings > 0`, tooltip showing `primary_industry`, `unique_job_titles`, and `latest_employee_count`.
  - **Right (Horizontal Bar Chart — Top 15):** *Top Industries by Job Postings* — Axis: `company_analysis[primary_industry]` (exclude blank), Value: `SUM(company_analysis[total_postings])`.
- **Bottom Row (2 Visuals):**
  - **Left (Horizontal Bar Chart — Top 15 Cities):** *Top Hiring Locations (City-Level Only)* — Axis: `location_analysis[location]`, Value: `SUM(location_analysis[total_postings])`, Filter: `location_analysis[location_granularity] = "City-Level"`.
  - **Right (Clustered Column + Card Combo):** *Remote vs On-site / Unspecified Comparison* — Axis: `job_market_overview[work_arrangement]`, Values: `[Total Job Postings]` & `[Median Annual Salary]`.
