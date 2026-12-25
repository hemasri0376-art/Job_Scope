# JobScope – Power BI DAX Measures Guide

All DAX measures below align directly with the tables and column names defined in `powerbi/data_model.md` and the eight CSV datasets in `powerbi/data/`. Salary measures strictly enforce validated USD records (`is_salary_plausible = 1`, `salary_currency = "USD"`, and `annual_salary_usd_clean` non-blank).

---

## 1. Core Market & Volume Measures

```dax
Total Job Postings =
COUNTROWS(job_market_overview)
```

```dax
Total Companies =
DISTINCTCOUNT(job_market_overview[company_id])
```

```dax
Total Dimension Companies =
COUNTROWS(company_analysis)
```

```dax
Total Skills =
COUNTROWS(skills_demand)
```

```dax
Remote Jobs =
CALCULATE(
    [Total Job Postings],
    job_market_overview[is_remote_allowed] = 1
)
```

```dax
Remote Job Share % =
DIVIDE([Remote Jobs], [Total Job Postings], 0)
```

```dax
Full-Time Jobs =
CALCULATE(
    [Total Job Postings],
    employment_analysis[employment_type] = "Full-time"
)
```

```dax
Entry-Level Jobs =
CALCULATE(
    [Total Job Postings],
    experience_analysis[experience_level] = "Entry level"
)
```

---

## 2. Validated USD Salary Measures

```dax
Validated Salary Postings =
CALCULATE(
    COUNTROWS(job_market_overview),
    job_market_overview[is_salary_plausible] = 1,
    job_market_overview[salary_currency] = "USD",
    NOT(ISBLANK(job_market_overview[annual_salary_usd_clean]))
)
```

```dax
Average Annual Salary =
CALCULATE(
    AVERAGE(job_market_overview[annual_salary_usd_clean]),
    job_market_overview[is_salary_plausible] = 1,
    job_market_overview[salary_currency] = "USD",
    NOT(ISBLANK(job_market_overview[annual_salary_usd_clean]))
)
```

```dax
Median Annual Salary =
CALCULATE(
    MEDIAN(job_market_overview[annual_salary_usd_clean]),
    job_market_overview[is_salary_plausible] = 1,
    job_market_overview[salary_currency] = "USD",
    NOT(ISBLANK(job_market_overview[annual_salary_usd_clean]))
)
```

```dax
Average Salary by Experience =
CALCULATE(
    [Average Annual Salary],
    KEEPFILTERS(VALUES(experience_analysis[experience_level]))
)
```

> **Usage Note for `Average Salary by Experience`:** Place `experience_analysis[experience_level]` on the axis or rows of a visual alongside `[Average Salary by Experience]` (or `[Median Annual Salary]`) to evaluate compensation per seniority tier. For a standalone KPI card showing the Executive-level average, filter the card to `experience_analysis[experience_level] = "Executive"`.

```dax
Median Salary (Remote) =
CALCULATE(
    [Median Annual Salary],
    job_market_overview[is_remote_allowed] = 1
)
```

```dax
Median Salary (On-site / Unspecified) =
CALCULATE(
    [Median Annual Salary],
    job_market_overview[is_remote_allowed] = 0
)
```

---

## 3. Skills Demand Measures (`skills_demand`)

```dax
Most Demanded Skill =
MAXX(
    TOPN(1, skills_demand, skills_demand[posting_count], DESC, skills_demand[skill], ASC),
    skills_demand[skill]
)
```

```dax
Most Demanded Unambiguous Tech Skill =
VAR FilteredSkills =
    FILTER(skills_demand, skills_demand[skill] <> "Excel")
RETURN
MAXX(
    TOPN(1, FilteredSkills, skills_demand[posting_count], DESC, skills_demand[skill], ASC),
    skills_demand[skill]
)
```

```dax
Python Demand Count =
CALCULATE(
    SUM(skills_demand[posting_count]),
    skills_demand[skill] = "Python"
)
```

```dax
SQL Demand Count =
CALCULATE(
    SUM(skills_demand[posting_count]),
    skills_demand[skill] = "SQL"
)
```

```dax
Excel Broad Demand Count =
CALCULATE(
    SUM(skills_demand[posting_count]),
    skills_demand[skill] = "Excel"
)
```

```dax
Cloud Skill Postings Sum =
CALCULATE(
    SUM(skills_demand[posting_count]),
    skills_demand[is_cloud_technology] = 1
)
```

---

## 4. Recommended Number Formatting

| Measure | Format String |
| :--- | :--- |
| `Total Job Postings`, `Total Companies`, `Total Skills`, `Remote Jobs`, `Full-Time Jobs`, `Entry-Level Jobs`, `Validated Salary Postings` | `#,##0` |
| `Remote Job Share %` | `0.0%` |
| `Average Annual Salary`, `Median Annual Salary`, `Average Salary by Experience`, `Median Salary (Remote)`, `Median Salary (On-site / Unspecified)` | `$#,##0` |
| `Most Demanded Skill`, `Most Demanded Unambiguous Tech Skill` | Text |
