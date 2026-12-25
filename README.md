# JobScope – Job Market Insights Analyzer

An end-to-end data analytics engineering and full-stack web application that transforms **123,849 historical LinkedIn job postings** into validated market insights across technical skill demand, unit-aware USD compensation, job roles, hiring companies, and regional/remote opportunities.

---

## Table of Contents
- [Project Overview](#project-overview)
- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Key Features](#key-features)
- [Technology Stack](#technology-stack)
- [Project Architecture](#project-architecture)
- [Dataset Source & Attribution](#dataset-source--attribution)
- [SQL Database Design](#sql-database-design)
- [EDA Findings](#eda-findings)
- [Power BI Dashboard](#power-bi-dashboard)
- [Website Screenshots](#website-screenshots)
- [Local Installation Instructions](#local-installation-instructions)
- [Vercel Deployment Instructions](#vercel-deployment-instructions)
- [Testing Results](#testing-results)
- [Dataset Limitations & Redistribution Notes](#dataset-limitations--redistribution-notes)
- [Author](#author)

---

## Project Overview

**JobScope** is a multi-stage data engineering, SQL analytics, Business Intelligence, and web analytics project. Starting from five raw LinkedIn job-market CSV files (`>1 GB` combined across raw, cleaned, and SQLite layers), JobScope applies strict non-fabricating data cleaning, unit- and currency-safe salary validation, relational SQL modeling, statistical exploratory analysis, Power BI star-schema modeling, and a Vercel-ready Next.js dashboard powered by sharded static JSON exports (`11.92 MB` total).

---

## Problem Statement

Raw job-posting datasets frequently suffer from schema inconsistencies, duplicate snapshots, unstandardized timestamps, mixed pay periods (hourly vs. monthly vs. yearly), mixed currencies, and ambiguous keyword matches (such as counting ordinary English verb usage like *"ability to excel in"* as Microsoft Excel skill demand). Without rigorous validation, average salary and skill-demand dashboards produce severely distorted metrics.

JobScope solves these challenges by enforcing auditable, reproducible data quality guardrails from raw ingestion through interactive visualization.

---

## Project Objectives

1. **In-Demand Technical Skills:** Quantify programming languages, cloud platforms, databases, and BI tools using transparent, context-aware matching.
2. **Validated Salary Trends:** Normalize compensation by pay period without fabricating missing records, mixing currencies, or allowing unit-mislabeled extremes (`$535.6M/yr`) to skew averages.
3. **Popular Job Roles & Career Pathways:** Track demand across 72,056 titles, entry-level/internship pipelines, and core data roles (`Data Analyst`, `Data Scientist`, `Data Engineer`, `BI Analyst`).
4. **Hiring Companies & Industries:** Connect postings to company profiles, multi-industry classifications, size tiers, and headcount snapshots.
5. **Geographical & Remote Opportunities:** Separate country-only location aggregates from city-level hubs and enable interactive location discovery via dependent `Country → State → City` filtering.

---

## Key Features

- **Data Quality & Salary Audit Pipeline (`clean_dataset.py`):** Maps LinkedIn schemas, deduplicates records by completeness, converts Unix epoch millisecond/second timestamps to UTC, and flags 585 implausible salary rows while keeping raw values intact (`annual_salary_usd_clean` vs. `annual_salary_usd`).
- **Relational SQLite Analytics (`load_database.py` & `sql/`):** 5 normalized tables, foreign-key integrity constraints, performance indexes, 4 analytical views, and 21 SQL queries.
- **Statistical EDA (`src/eda.py` & `notebooks/01_exploratory_data_analysis.ipynb`):** Spearman rank correlations, Kruskal-Wallis, Mann-Whitney U, and Chi-square/Cramér's V tests with 10 publication-grade Matplotlib/Seaborn charts.
- **Power BI Semantic Layer (`powerbi/`):** 8 star-schema datasets, documented relationships, validated DAX measures, and a 4-page dashboard specification.
- **Interactive Next.js Web Application (`web/`):** 9 responsive pages including the **Location-Based Job Explorer** (`/explorer`) with dependent `Country → State → City` filters, full U.S. state names, role/industry/experience/remote filters, sorting, pagination, and formula-injection-protected CSV export (`Download Filtered Jobs`).

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Data Engineering & Testing** | Python 3.10+, Pandas, NumPy, SciPy, pytest |
| **Database & SQL** | SQLite (`data/jobscope.db`), SQL (DDL, Views, CTEs), SQLAlchemy |
| **Exploratory Visualization** | Jupyter Notebook, Matplotlib, Seaborn |
| **Business Intelligence** | Power BI Desktop (`.pbix`), DAX, Star-Schema Modeling |
| **Web Application** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Recharts, Lucide Icons |
| **Deployment Target** | Vercel (static prerendered Next.js + sharded JSON assets in `web/public/data/`) |

---

## Project Architecture

```text
Job_Scope/
├── clean_dataset.py                  # Stage 3 cleaning & preprocessing runner
├── inspect_dataset.py                # Stage 2 read-only dataset profiler
├── load_database.py                  # Stage 4 SQLite schema loader & query runner
├── export_web_data.py                # Stage 7/8 Vercel-ready JSON & shard exporter
├── requirements.txt                  # Python dependencies
├── FINAL_TEST_REPORT.md              # Stage 8 validation & Vercel readiness report
│
├── src/                              # Modular Python packages
│   ├── data_loader.py                # CSV loading & schema mapping
│   ├── data_cleaning.py              # Deduplication, missing values, raw salary audit
│   ├── preprocessing.py              # Dates, unit-aware salary validation, geo, skills
│   ├── database.py                   # SQLite connection, batch import, DB validation
│   ├── eda.py                        # Statistical tests, KPIs, 10 Matplotlib/Seaborn charts
│   └── powerbi_prep.py               # Power BI star-schema CSV generator
│
├── sql/
│   ├── schema.sql                    # 5 tables, indexes, and 4 analytical views
│   └── analysis_queries.sql          # 21 validated SQL analytics queries
│
├── notebooks/
│   └── 01_exploratory_data_analysis.ipynb
│
├── powerbi/
│   ├── JobScope.pbix                 # Power BI Desktop workbook
│   ├── data_model.md                 # Star-schema relationships & column types
│   ├── measures.md                   # Validated DAX measures
│   ├── dashboard_design.md           # 4-page visual & theme specification
│   └── powerbi_validation_report.md  # PBIX audit & correction checklist
│
├── assets/eda/                       # 10 exported EDA visualizations (.png)
├── tests/                            # Automated unit & data-parity test suites
└── web/                              # Next.js TypeScript frontend for Vercel
    ├── vercel.json
    ├── public/data/                  # 8 core JSON files + 57 Location Explorer shards
    └── src/
        ├── app/                      # 9 App Router pages (/, /skills, /salaries, /roles,
        │                             #   /companies, /locations, /explorer, /career, /about)
        ├── components/               # AppShell sidebar/mobile drawer & reusable UI cards
        ├── hooks/                    # Client-side JSON loader hook
        ├── lib/format.ts             # Formatting, full state names, formula-safe CSV export
        └── types/jobscope.ts         # Strict TypeScript interfaces
```

---

## Dataset Source & Attribution

- **Source:** Historical LinkedIn Job Postings multi-table dataset (`postings.csv`, `companies.csv`, `company_industries.csv`, `company_specialities.csv`, `employee_counts.csv`).
- **Collection Window:** `2024-03-24` to `2024-04-20` (UTC) — historical market snapshot, not live vacancies.
- **Scale:** `123,849` job postings, `24,473` companies, `24,375` company-industry mappings, `169,213` cleaned specialities, and `35,665` employee-count snapshots.

---

## SQL Database Design

The local SQLite database (`data/jobscope.db`, excluded from Git) implements a normalized 5-table schema defined in [sql/schema.sql](sql/schema.sql):

| Table | Primary Key | Foreign Key(s) & Cardinality |
| :--- | :--- | :--- |
| `companies` | `company_id` | Dimension parent (`24,473` rows) |
| `company_industries` | `(company_id, industry)` | `company_id → companies(company_id)` (`24,375` rows) |
| `company_specialities` | `(company_id, speciality)` | `company_id → companies(company_id)` (`169,213` rows) |
| `employee_counts` | `(company_id, time_recorded)` | `company_id → companies(company_id)` (`35,665` rows) |
| `job_postings` | `job_id` | `company_id → companies(company_id) ON DELETE SET NULL` (`123,849` rows) |

**Analytical Views:** `job_market_overview`, `salary_insights` (strictly `is_salary_plausible = 1` and `salary_currency = 'USD'`), `location_insights`, and `company_hiring_insights`.

---

## EDA Findings

Key metrics verified across [src/eda.py](src/eda.py), SQLite, and the web exports:

- **Salary Coverage & Skewness:** `35,474` postings (`28.64%`) contain validated USD salaries (`$15,000`–`$875,000`), with a **median of `$82,500`** and **mean of `$96,466.64`** (IQR: `$52,364`–`$125,000`). Excluding 585 pay-period/unit-mislabeled outliers prevented mean inflation (`$205,467.64` unfiltered).
- **Technical Skill Demand (Refined Tool Context):**
  - **Microsoft Excel:** `13,715` verified spreadsheet/Office-suite mentions (`2,490` explicitly stating `Microsoft/MS Excel`), after auditing and excluding `3,985` ordinary English verb/ambiguous uses of `"excel"` from the initial `17,700` broad-token scan.
  - **SQL (`5,020`)** and **Python (`4,532`)** lead unambiguous programming/query skills, followed by **AWS (`3,173`)**, **Azure (`2,852`)**, **Java (`2,621`)**, and **Power BI (`1,467`)**.
- **Experience & Compensation:** Experience rank correlates strongly with validated USD salary (Spearman $\rho = 0.5533$, Kruskal-Wallis $H = 8,515.02$, $p < 0.001$); medians rise from `$48,880` (Internship) and `$52,500` (Entry level) to `$108,243` (Mid-Senior), `$167,500` (Director), and `$193,750` (Executive).
- **Geography & Remote Availability:** `15,246` postings (`12.31%`) explicitly mark remote eligibility and show a higher validated median (`$113,725`) than postings without a remote flag (`$78,000`). Separating `8,125` country-only `"United States"` aggregates reveals `New York, NY` (`2,756` exact / `2,817` city-parsed) and `Chicago, IL` (`1,834` / `1,836`) as top city hubs.

| EDA Visuals | Preview |
| :--- | :--- |
| **Salary Distribution & Experience** | ![Salary Distribution](assets/eda/02_salary_distribution.png) |
| **Geographic Distribution** | ![Geographic Distribution](assets/eda/08_geographic_distribution.png) |
| **Correlation Heatmap** | ![Correlation Heatmap](assets/eda/10_correlation_heatmap.png) |

---

## Power BI Dashboard

Power BI modeling artifacts live in `powerbi/`:
- **Semantic Model:** [powerbi/data_model.md](powerbi/data_model.md) documents the 8-table star schema (`job_market_overview` fact table + `company_analysis`, `job_role_analysis`, `location_analysis`, `employment_analysis`, `experience_analysis`, `1:1 salary_analysis`, and standalone `skills_demand`).
- **DAX & Design:** [powerbi/measures.md](powerbi/measures.md) and [powerbi/dashboard_design.md](powerbi/dashboard_design.md) define 11+ validated DAX measures and a 4-page layout.
- **Validation Audit:** [powerbi/powerbi_validation_report.md](powerbi/powerbi_validation_report.md) documents the inspection of `powerbi/JobScope.pbix` and step-by-step Desktop corrections.

---

## Website Screenshots

> **Screenshot Placeholders:** Capture live screenshots from `http://localhost:3000` (or the deployed Vercel URL) and save them to `assets/web/` to enable the previews below:
> - `assets/web/overview_desktop.png` — Job Market Overview (`/`)
> - `assets/web/skills_insights.png` — Skills Insights (`/skills`)
> - `assets/web/location_explorer.png` — Location-Based Job Explorer (`/explorer`)
> - `assets/web/career_insights.png` — Career Insights (`/career`)

---

## Local Installation Instructions

### 1. Python Data & Analytics Pipeline (Windows PowerShell)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install Python dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. (After placing raw CSVs in data/raw/) Run cleaning, SQLite load, EDA, Power BI prep, and web export
python clean_dataset.py
python load_database.py --rebuild
python -m src.eda
python -m src.powerbi_prep
python export_web_data.py
```

### 2. Next.js Web Application

```powershell
cd web
npm install
npm run typecheck
npm run lint
npm run build
npm run start
```

Open `http://localhost:3000` in your browser.

---

## Vercel Deployment Instructions

The Next.js application inside `web/` is pre-configured for Vercel (`web/vercel.json`) and serves pre-exported JSON assets from `web/public/data/` (`11.92 MB` total) with **zero runtime dependency on the `671 MB` SQLite database**.

1. Push the repository to GitHub.
2. Import the repository in **Vercel** (`Add New → Project`).
3. Set **Root Directory** to `web`.
4. Keep the detected **Next.js** framework settings (`npm install` / `npm run build`).
5. Deploy (no environment variables or database credentials are required).

---

## Testing Results

Full details are documented in [FINAL_TEST_REPORT.md](FINAL_TEST_REPORT.md):

- **Python Unit & Integration Tests:** `23 / 23` tests passing across `tests/test_cleaning.py` (14), `tests/test_database.py` (2), `tests/test_eda.py` (2), `tests/test_powerbi.py` (2), and `tests/test_web_data.py` (3).
- **TypeScript (`tsc --noEmit`):** Passed with 0 errors.
- **ESLint (`eslint .`):** Passed with 0 errors and 0 warnings.
- **Next.js Production Build (`next build`):** Passed (`12/12` static routes built).
- **Live Server & Functional QA:** Verified HTTP `200` on all 9 pages and tested shard filtering, median calculations, and spreadsheet formula-injection sanitization in CSV downloads.

---

## Dataset Limitations & Redistribution Notes

- **Historical Window & Coverage:** Postings span `2024-03-24` to `2024-04-20` (4 weeks) and are predominantly U.S.-based (`117,771` U.S. postings); only `28.64%` disclose validated USD salaries.
- **Remote Flag Semantics:** Only `remote_allowed = 1` (`12.31%`) indicates explicit remote availability; missing values are labeled *Unspecified / Not Marked Remote*.
- **Skill Extraction Scope:** Keyword-based matching captures explicitly stated tools in text descriptions; `Microsoft Excel` uses Office/spreadsheet context filtering to avoid false verb matches.
- **Licensing & Redistribution Check Before Publishing:** Original Kaggle/LinkedIn job-posting datasets may be governed by dataset-specific open licenses (such as CC BY-SA 4.0) alongside LinkedIn's underlying Terms of Service regarding scraped job-level text, company names, and URLs. Before making a public GitHub repository live, verify that redistributing job-level records in `web/public/data/explorer/*.json` and the embedded data model in `powerbi/JobScope.pbix` (`13.02 MB`) complies with the exact license terms of your downloaded dataset source (raw CSVs, cleaned CSVs, Power BI CSVs, and SQLite `.db` files are already excluded via `.gitignore`).

---

## Author

**Gullapudi Hema Sri**
