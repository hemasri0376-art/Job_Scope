# JobScope – Power BI Validation & Correction Report

**Validated Workbook:** `powerbi/JobScope.pbix` (`13,649,820` bytes)  
**Authoring Environment Detected:** Power BI Cloud / Skydive (`CreatedFrom: "Cloud"`, `CreatedFromRelease: "2025.10"`)  
**Validation Scope:** Read-only inspection of `JobScope.pbix`, cross-validation of all eight `powerbi/data/*.csv` tables against `data/jobscope.db` and `data/processed/eda_report.txt`, KPI/DAX verification, and manual remediation guide.

---

## 1. Safety & Editability Assessment

| Check | Status | Details |
| :--- | :--- | :--- |
| **Read-Only Inspection** | **Safe & Completed** | `JobScope.pbix` is a ZIP archive using Power BI's PBIR (`Report/definition/...`) JSON layout. All `pages.json`, `page.json`, `visual.json`, `DiagramLayout`, and `Metadata` entries were inspected in read-only mode. |
| **Direct Programmatic Editing** | **Unavailable / Unsafe** | `DataModel` (`13,636,047` bytes) is a binary Analysis Services/VertiPaq backup (`ABF` format), and `SecurityBindings` (`742` bytes) stores integrity bindings. Direct ZIP mutation outside Power BI Desktop risks corrupting `JobScope.pbix` and cannot safely update binary DAX measures, column types, or model relationships. |
| **PBIX File Integrity** | **Preserved** | `JobScope.pbix`, `data/raw/*`, `data/processed/*`, and `data/jobscope.db` were not modified. |

---

## 2. Dataset Cross-Validation (Power BI CSVs vs. SQLite DB vs. EDA)

All eight Power BI CSV files in `powerbi/data/` match `data/jobscope.db` and `data/processed/eda_report.txt` **1:1**:

| Power BI CSV | CSV Rows | SQLite / EDA Equivalent | Expected Count | Status |
| :--- | ---: | :--- | ---: | :--- |
| `job_market_overview.csv` | `123,849` | `job_postings` (`123,849`) | `123,849` | **PASS** |
| `company_analysis.csv` | `24,473` | `companies` (`24,473`) | `24,473` | **PASS** |
| `salary_analysis.csv` | `35,474` | `salary_insights` (`35,474` validated USD) | `35,474` | **PASS** |
| `job_role_analysis.csv` | `72,056` | `COUNT(DISTINCT job_title)` | `72,056` | **PASS** |
| `location_analysis.csv` | `8,526` | `COUNT(DISTINCT location)` | `8,526` | **PASS** |
| `employment_analysis.csv` | `7` | `employment_type` categories | `7` | **PASS** |
| `experience_analysis.csv` | `7` | `experience_level` categories | `7` | **PASS** |
| `skills_demand.csv` | `59` | Detected technical skills (`extracted_skills`) | `59` | **PASS** |

### Key Parity & Integrity Checks
- **Validated Salary Mean (`annual_salary_usd_clean`):** `$96,466.64` in `salary_analysis.csv`, `job_market_overview.csv`, `data/jobscope.db` (`salary_insights`), and `eda_report.txt`.
- **Validated Salary Median (`annual_salary_usd_clean`):** `$82,500.00` across `salary_analysis.csv`, `job_market_overview.csv`, and `eda_report.txt`.
- **Currency Isolation:** `100%` of rows in `salary_analysis.csv` and non-null `annual_salary_usd_clean` in `job_market_overview.csv` have `salary_currency = "USD"` and `is_salary_plausible = 1`.
- **Referential Integrity:** All `company_id`, `job_title`, `location`, `employment_type`, and `experience_level` keys in `job_market_overview.csv` match their parent dimension tables (`0` orphan foreign keys; note `eda_report.txt` reported `24,474` raw `company_id`s in `cleaned_postings.csv` before the 1 orphan `company_id = 23729571` was nullified in SQLite and `job_market_overview.csv` to maintain `24,473` valid dimension links).

---

## 3. Expected Values for the Five KPI Cards (Page 1: Job Market Overview)

| # | KPI Card | PBIX Visual ID | Expected Unfiltered Value | Notes |
| :-: | :--- | :--- | ---: | :--- |
| 1 | **Total Job Postings** | `eb0d6c4198949e17740c` | **`123,849`** | `COUNTROWS(job_market_overview)` |
| 2 | **Total Companies** | `17306fc064a116110008` | **`24,473`** | `DISTINCTCOUNT(job_market_overview[company_id])` (matches `COUNTROWS(company_analysis)`) |
| 3 | **Median Annual Salary** | `4c4ae4e07da150901c43` | **`$82,500`** | `$82,500.00` across `35,474` validated USD postings (`annual_salary_usd_clean`) |
| 4 | **Remote Job Share %** | `726ba7299d4eb824b28c` | **`12.3%`** | `12.31%` (`15,246 / 123,849` remote-allowed postings) |
| 5 | **Entry-Level Jobs** | `bf356065e8e220b30031` | **`36,708`** | `29.64%` of all postings (`experience_level = "Entry level"`) |

---

## 4. Validated DAX Measures (Complete Reference Set)

All posting-level measures should reside on `job_market_overview` (or a dedicated `_Measures` display folder/table) so single-direction `*:1` dimension filters propagate properly.

| Measure | Expected Value | Validated DAX Formula | Format |
| :--- | ---: | :--- | :--- |
| **Total Job Postings** | `123,849` | `COUNTROWS(job_market_overview)` | `#,##0` |
| **Total Companies** | `24,473` | `DISTINCTCOUNT(job_market_overview[company_id])` | `#,##0` |
| **Total Skills** | `59` | `COUNTROWS(skills_demand)` | `#,##0` |
| **Average Annual Salary** | `$96,467` | `CALCULATE(AVERAGE(job_market_overview[annual_salary_usd_clean]), job_market_overview[is_salary_plausible] = 1, job_market_overview[salary_currency] = "USD", NOT(ISBLANK(job_market_overview[annual_salary_usd_clean])))` | `$#,##0` |
| **Median Annual Salary** | `$82,500` | `CALCULATE(MEDIAN(job_market_overview[annual_salary_usd_clean]), job_market_overview[is_salary_plausible] = 1, job_market_overview[salary_currency] = "USD", NOT(ISBLANK(job_market_overview[annual_salary_usd_clean])))` | `$#,##0` |
| **Remote Jobs** | `15,246` | `CALCULATE([Total Job Postings], job_market_overview[is_remote_allowed] = 1)` | `#,##0` |
| **Remote Job Share %** | `12.3%` | `DIVIDE([Remote Jobs], [Total Job Postings], 0)` | `0.0%` |
| **Full-Time Jobs** | `98,814` | `CALCULATE([Total Job Postings], employment_analysis[employment_type] = "Full-time")` | `#,##0` |
| **Entry-Level Jobs** | `36,708` | `CALCULATE([Total Job Postings], experience_analysis[experience_level] = "Entry level")` | `#,##0` |
| **Most Demanded Skill** | `Excel` *(broad)* / `SQL` *(unambiguous)* | `MAXX(TOPN(1, skills_demand, skills_demand[posting_count], DESC, skills_demand[skill], ASC), skills_demand[skill])` | Text |
| **Average Salary by Experience** | `$53,161`–`$201,403` | `CALCULATE([Average Annual Salary], KEEPFILTERS(VALUES(experience_analysis[experience_level])))` | `$#,##0` |

> **Expected `Average Salary by Experience` Breakdown:** Internship (`$53,161`), Entry level (`$65,225`), Associate (`$83,183`), Mid-Senior level (`$114,203`), Director (`$172,986`), Executive (`$201,403`), Not Specified (`$94,655`).

---

## 5. Errors & Gaps Detected in `powerbi/JobScope.pbix`

Direct inspection of `Metadata`, `DiagramLayout`, `pages.json`, and all 9 `visual.json` definitions identified the following issues:

### Critical / High-Priority Errors
1. **Misplaced Measure Bindings on 3 of 5 KPI Cards (`company_analysis` instead of `job_market_overview`):**
   - Visual `4c4ae4e07da150901c43` binds to `company_analysis.Median Annual Salary`.
   - Visual `726ba7299d4eb824b28c` binds to `company_analysis.Remote Job Share` (also missing `%` in name).
   - Visual `bf356065e8e220b30031` binds to `company_analysis.Entry-Level Jobs`.
   - **Impact:** In a Star Schema, single-direction `*:1` filters flow from dimensions (`employment_analysis`, `experience_analysis`, `location_analysis`) **down** into `job_market_overview`, **not sideways/up** into `company_analysis`. Cross-filtering a bar chart on Page 1 will fail to filter these KPIs unless they reference `job_market_overview` (and if someone accidentally used `company_analysis[median_annual_salary_usd]`, it would yield an unweighted company average instead of `$82,500`).
2. **Chart 4 (`e58b3244b3c43240cc43` — Locations) Has Unconfigured Filters & Mixes Country Aggregates Into Cities:**
   - Bound to `location_analysis[location]` vs `[Total Job Postings]`, with empty `filterConfig` stubs (`type: "Advanced"` / `"Categorical"` with no filter condition).
   - **Impact:** Displays all `8,526` locations in a scrollable chart and places the country-only aggregate **`"United States"` (`8,125` postings)** at #1 ahead of `"New York, NY"` (`2,756`), `"Chicago, IL"` (`1,834`), and `"Houston, TX"` (`1,762`).
3. **Chart 3 (`57b729a00c475930031c` — Primary Industry) Has Unconfigured Filters & Includes `(Blank)`:**
   - Bound to `job_market_overview[primary_industry]` vs `[Total Job Postings]`, with empty `filterConfig` stubs.
   - **Impact:** Shows all industries instead of **Top 10** and includes `(Blank)` (`1,875` postings without a linked industry).
4. **Relationship Configuration Requires Verification in Power BI Desktop:**
   - `Metadata` records `"AutoCreatedRelationships": []` and `DiagramLayout` shows all 8 tables laid out sequentially at `y = 0` (`x = 0` to `1988`).
   - **Risk:** Without explicit `*:1` relationships between `job_market_overview` and `employment_analysis`, `experience_analysis`, `location_analysis`, `company_analysis`, and `job_role_analysis`, Charts 1, 2, and 4 (`employment_analysis.employment_type`, `experience_analysis.experience_level`, `location_analysis.location` vs `job_market_overview[Total Job Postings]`) will repeat `123,849` across every bar instead of slicing properly. *(Because `DataModel` is binary ABF, verify/create all 6 relationships manually in Model View.)*

### Medium / Design Gaps
5. **Missing Formatting on KPI Cards 3 & 4:**
   - Cards `eb0d6c41...`, `17306fc0...`, and `bf356065...` set `"labelDisplayUnits": "1D"` (exact integers), whereas `4c4ae4e0...` (`Median Annual Salary`) and `726ba729...` (`Remote Job Share`) have no visual label format overrides (`$#,##0` and `0.0%` must be confirmed on the measures in Model View).
6. **Empty Filter Stub on Card 1 (`eb0d6c4198949e17740c`):**
   - Contains an unused `Advanced` filter entry on `Total Job Postings`.
7. **Incomplete Multi-Page Scope, Slicers, Sort Order & Theme:**
   - `pages.json` contains only 1 page (`Job Market Overview`); **Pages 2, 3, and 4** (*Skills Analysis*, *Salary Insights*, *Company & Location Insights*) and **interactive slicers** are not yet present.
   - Chart 2 (`a586f165cb7db7a948b6`) sorts `experience_level` by volume instead of career seniority (`experience_sort_order`), and the file still uses the default `CY25SU10` theme instead of the JobScope Dark Navy/Blue palette (`#0F172A`, `#1D4ED8`).

---

## 6. Exact Manual Instructions to Fix `JobScope.pbix` in Power BI Desktop

Open `powerbi/JobScope.pbix` in **Power BI Desktop** (Windows) and apply these exact steps:

### Step A — Verify & Create Model Relationships (Model View)
1. Click **Model view** (left sidebar) → **Manage relationships**.
2. Ensure **exactly these 6 active relationships** exist (delete any unintended auto-detected links between `salary_analysis` and the 5 dimension tables):
   - `job_market_overview[company_id]` → `company_analysis[company_id]` (`Many-to-One`, Single)
   - `job_market_overview[job_title]` → `job_role_analysis[job_title]` (`Many-to-One`, Single)
   - `job_market_overview[location]` → `location_analysis[location]` (`Many-to-One`, Single)
   - `job_market_overview[employment_type]` → `employment_analysis[employment_type]` (`Many-to-One`, Single)
   - `job_market_overview[experience_level]` → `experience_analysis[experience_level]` (`Many-to-One`, Single)
   - `salary_analysis[job_id]` → `job_market_overview[job_id]` (`One-to-One`, Both)
3. Leave `skills_demand` standalone (unconnected).

### Step B — Fix Column Data Types, Summarization & Sort Order (Data / Model View)
1. Set **Summarize By = Don't summarize** on: `job_id`, `company_id`, `demand_rank`, `role_rank`, `company_size`, `experience_sort_order`, `is_remote_allowed`, `is_salary_plausible`.
2. Select `experience_analysis[experience_level]` → **Column tools → Sort by column → `experience_sort_order`**.
3. Set `job_market_overview[posting_date]` and `salary_analysis[posting_date]` Data Type = **Date** (`YYYY-MM-DD`).
4. Set `location_analysis[city]` (*City*), `[state]` (*State or Province*), and `[country]` (*Country/Region*) **Data category** for map visuals.

### Step C — Move & Validate DAX Measures
1. Verify all 11 DAX measures from Section 4 are created on **`job_market_overview`** (not `company_analysis`).
2. Delete the duplicate/misplaced `Median Annual Salary`, `Remote Job Share`, and `Entry-Level Jobs` measures from `company_analysis` after rebinding the cards below.
3. Apply format strings: `$#,##0` for salary measures, `0.0%` for `Remote Job Share %`, and `#,##0` for count measures.

### Step D — Fix Page 1 Visuals (`Job Market Overview`)
1. **Card 1 (`Total Job Postings`):** Remove the unused empty filter stub in the **Filters** pane; verify value = `123,849`.
2. **Card 2 (`Total Companies`):** Verify value = `24,473`.
3. **Card 3 (`Median Annual Salary`):** Replace `company_analysis[Median Annual Salary]` with **`job_market_overview[Median Annual Salary]`**; set **Callout value → Display units = None** (or `Auto` with `$#,##0`) so it displays **`$82,500`**.
4. **Card 4 (`Remote Job Share %`):** Replace `company_analysis[Remote Job Share]` with **`job_market_overview[Remote Job Share %]`**; verify it displays **`12.3%`**.
5. **Card 5 (`Entry-Level Jobs`):** Replace `company_analysis[Entry-Level Jobs]` with **`job_market_overview[Entry-Level Jobs]`**; verify it displays **`36,708`**.
6. **Chart 3 (`primary_industry`):** In the **Filters on this visual** pane:
   - Drag `job_market_overview[primary_industry]` → **Basic filtering → Select All → uncheck `(Blank)`** (or Advanced: *is not blank*).
   - Drag `job_market_overview[primary_industry]` (or set existing filter) → **Filter type: Top N → Show items: Top `10` by value `[Total Job Postings]`** → **Apply filter**.
   - Result top bar should be `Staffing and Recruiting` (`18,836`).
7. **Chart 4 (`location`):** In the **Filters on this visual** pane:
   - Drag `location_analysis[location_granularity]` → **Basic filtering → check ONLY `City-Level`** (excludes `United States` country-only aggregate `8,125`).
   - On `location_analysis[location]` → **Filter type: Top N → Show items: Top `10` (or `15`) by value `[Total Job Postings]`** → **Apply filter**.
   - Result top bars should be `New York, NY` (`2,756`), `Chicago, IL` (`1,834`), `Houston, TX` (`1,762`).
8. **Chart 2 (`experience_level`):** Click `...` → **Sort axis → `experience_level` → Sort ascending** (uses `experience_sort_order` once Step B.2 is applied).
9. **Add Slicers & Theme:** Add slicers for `experience_analysis[experience_level]`, `employment_analysis[employment_type]`, `job_market_overview[work_arrangement]`, and `location_analysis[location_granularity]`, and apply the Dark Navy/Blue theme defined in `powerbi/dashboard_design.md`.

### Step E — Build Pages 2, 3, and 4
Follow `powerbi/dashboard_design.md` to create:
- **Page 2: Skills Analysis** (`skills_demand` visuals + `Most Demanded Unambiguous Tech Skill` = `SQL`).
- **Page 3: Salary Insights** (`salary_analysis[salary_band]`, `experience_analysis`, `job_role_analysis` filtered to `validated_usd_salary_postings >= 20`, `employment_analysis`).
- **Page 4: Company & Location Insights** (`company_analysis` top employers/industries, `location_analysis` `City-Level`, `work_arrangement` remote vs on-site comparison).
