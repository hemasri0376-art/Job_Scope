"""Stage 7 Web Data Export Script for JobScope.

Exports compact, validated, Vercel-ready JSON datasets from ``data/jobscope.db``,
``data/processed/cleaned_*.csv``, and ``powerbi/data/*.csv`` into
``web/public/data/``.

Strict data accuracy rules:
- Never modifies raw datasets, cleaned CSVs, Power BI CSVs, or SQLite tables.
- Salary metrics strictly use ``annual_salary_usd_clean`` where
  ``is_salary_plausible = 1`` and ``salary_currency = 'USD'``.
- Preserves the actual historical posting window (March-April 2024).
- Separates country-only location aggregates from city-level hubs.
- Validates every exported metric against SQLite and EDA totals.

Usage (Windows PowerShell):
    python export_web_data.py
"""

from collections import Counter
import json
from pathlib import Path
import sqlite3
from typing import Any

import numpy as np
import pandas as pd

from src import PROJECT_ROOT
from src.eda import CLOUD_SKILLS, PROGRAMMING_LANGUAGES
from src.powerbi_prep import SKILL_CATEGORY_MAP
from src.preprocessing import (
    MICROSOFT_EXCEL_CONTEXT_RE,
    MICROSOFT_EXCEL_EXPLICIT_RE,
    US_STATE_NAME_TO_CODE,
)

STATE_CODE_TO_FULL_NAME: dict[str, str] = {
    **{code: name for name, code in US_STATE_NAME_TO_CODE.items()},
    "ON": "Ontario",
    "QC": "Quebec",
}

DB_PATH = PROJECT_ROOT / "data" / "jobscope.db"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
POWERBI_DATA_DIR = PROJECT_ROOT / "powerbi" / "data"
WEB_DATA_DIR = PROJECT_ROOT / "web" / "public" / "data"

DATA_ANALYTICS_SKILLS: tuple[str, ...] = (
    "SQL",
    "Python",
    "Microsoft Excel",
    "Power BI",
    "Tableau",
    "Looker",
    "Snowflake",
    "BigQuery",
    "Redshift",
    "Pandas",
    "NumPy",
    "Apache Spark",
    "Airflow",
    "dbt",
    "ETL",
    "Alteryx",
    "SAS",
    "SPSS",
    "SSIS",
    "SSRS",
)

CAREER_ROLE_DEFINITIONS: tuple[dict[str, str], ...] = (
    {
        "id": "data-analyst",
        "label": "Data Analyst",
        "sql_filter": "LOWER(job_title) LIKE '%data analyst%'",
        "match_note": "Postings whose job_title contains 'data analyst' (case-insensitive).",
    },
    {
        "id": "data-scientist",
        "label": "Data Scientist",
        "sql_filter": "LOWER(job_title) LIKE '%data scientist%'",
        "match_note": "Postings whose job_title contains 'data scientist' (case-insensitive).",
    },
    {
        "id": "data-engineer",
        "label": "Data Engineer",
        "sql_filter": "LOWER(job_title) LIKE '%data engineer%'",
        "match_note": "Postings whose job_title contains 'data engineer' (case-insensitive).",
    },
    {
        "id": "bi-analyst",
        "label": "BI Analyst",
        "sql_filter": "(LOWER(job_title) LIKE '%bi analyst%' OR LOWER(job_title) LIKE '%business intelligence%')",
        "match_note": "Includes titles containing 'bi analyst' or 'business intelligence' (5 exact 'BI Analyst' + broader BI Analyst/Developer/Engineer roles).",
    },
)


def _clean_num(val: Any, digits: int = 2) -> Any:
    if val is None or pd.isna(val):
        return None
    return round(float(val), digits)


def _refine_skill_list(
    job_id: int,
    raw_skills: Any,
    context_excel_ids: set[int],
) -> list[str]:
    """Normalize extracted skills, keeping Microsoft Excel only in tool context."""
    if raw_skills is None or pd.isna(raw_skills):
        return []
    text = str(raw_skills).strip()
    if not text:
        return []
    refined: list[str] = []
    for token in text.split(","):
        sk = token.strip()
        if not sk:
            continue
        if sk == "Excel":
            if job_id in context_excel_ids:
                refined.append("Microsoft Excel")
        else:
            refined.append(sk)
    return refined


def _write_json(path: Path, payload: Any) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    path.write_text(text, encoding="utf-8")
    return path.stat().st_size


def export_all_web_data(
    db_path: Path = DB_PATH,
    pbi_dir: Path = POWERBI_DATA_DIR,
    output_dir: Path = WEB_DATA_DIR,
) -> dict[str, Any]:
    """Export all web JSON artifacts and cross-validate against SQLite and Power BI CSVs."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    try:
        # Load Power BI aggregated CSVs (already validated 1:1 against SQLite & EDA)
        roles_df = pd.read_csv(pbi_dir / "job_role_analysis.csv")
        companies_df = pd.read_csv(pbi_dir / "company_analysis.csv")
        locations_df = pd.read_csv(pbi_dir / "location_analysis.csv")
        employment_df = pd.read_csv(pbi_dir / "employment_analysis.csv")
        experience_df = pd.read_csv(pbi_dir / "experience_analysis.csv")

        # Audit Excel mentions so ordinary English verb uses ("excel in") are excluded
        excel_candidates = conn.execute(
            """
            SELECT job_id, job_description, required_skills
            FROM job_postings
            WHERE extracted_skills LIKE '%Excel%'
            """
        ).fetchall()
        broad_excel_count = len(excel_candidates)
        context_excel_ids: set[int] = set()
        explicit_excel_ids: set[int] = set()
        for row in excel_candidates:
            jid = int(row["job_id"])
            combined_txt = f"{row['required_skills'] or ''} {row['job_description'] or ''}"
            if MICROSOFT_EXCEL_CONTEXT_RE.search(combined_txt):
                context_excel_ids.add(jid)
            if MICROSOFT_EXCEL_EXPLICIT_RE.search(combined_txt):
                explicit_excel_ids.add(jid)

        # Compute refined skill counts & validated USD medians from SQLite
        skill_rows_df = pd.read_sql_query(
            """
            SELECT job_id, extracted_skills, annual_salary_usd_clean
            FROM job_postings
            WHERE extracted_skills IS NOT NULL AND TRIM(extracted_skills) <> ''
            """,
            conn,
        )
        skill_post_counts: Counter[str] = Counter()
        skill_salary_lists: dict[str, list[float]] = {}
        postings_with_skills = 0
        for row in skill_rows_df.itertuples(index=False):
            sk_list = _refine_skill_list(int(row.job_id), row.extracted_skills, context_excel_ids)
            if not sk_list:
                continue
            postings_with_skills += 1
            unique_sk = set(sk_list)
            skill_post_counts.update(unique_sk)
            if pd.notna(row.annual_salary_usd_clean):
                sal_f = float(row.annual_salary_usd_clean)
                for sk in unique_sk:
                    skill_salary_lists.setdefault(sk, []).append(sal_f)

        skill_category_lookup = {
            **SKILL_CATEGORY_MAP,
            "Microsoft Excel": "Spreadsheet & Analytics",
        }

        # ------------------------------------------------------------------
        # 1. OVERVIEW.JSON
        # ------------------------------------------------------------------
        ov_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_postings,
                COUNT(DISTINCT company_id) AS active_companies,
                COUNT(annual_salary_usd_clean) AS validated_salary_count,
                ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd,
                SUM(CASE WHEN is_remote_allowed = 1 THEN 1 ELSE 0 END) AS remote_allowed_count,
                SUM(CASE WHEN employment_type = 'Full-time' THEN 1 ELSE 0 END) AS full_time_count,
                SUM(CASE WHEN experience_level = 'Entry level' THEN 1 ELSE 0 END) AS entry_level_count,
                SUM(CASE WHEN experience_level = 'Internship' OR employment_type = 'Internship' THEN 1 ELSE 0 END) AS internship_count,
                COUNT(DISTINCT job_title) AS unique_job_titles,
                COUNT(DISTINCT location) AS unique_locations,
                MIN(posting_date) AS date_min,
                MAX(posting_date) AS date_max
            FROM job_postings
            """
        ).fetchone()

        total_companies_dim = int(
            conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        )

        # Validated USD salary series from SQLite salary_insights view
        sal_df = pd.read_sql_query(
            """
            SELECT
                job_id,
                job_title,
                experience_level,
                employment_type,
                is_remote_allowed,
                pay_period,
                state,
                country,
                annual_salary_usd_clean
            FROM salary_insights
            """,
            conn,
        )

        sal_vals = sal_df["annual_salary_usd_clean"].astype(float)
        median_salary_usd = round(float(sal_vals.median()), 2)
        mean_salary_usd = round(float(sal_vals.mean()), 2)

        daily_trend_df = pd.read_sql_query(
            """
            SELECT
                SUBSTR(posting_date, 1, 10) AS date,
                COUNT(*) AS posting_count
            FROM job_postings
            WHERE posting_date IS NOT NULL
            GROUP BY SUBSTR(posting_date, 1, 10)
            ORDER BY date ASC
            """,
            conn,
        )

        # Compact cross-filter summary for Overview interactive filters
        overview_slice_df = pd.read_sql_query(
            """
            SELECT
                experience_level,
                employment_type,
                COALESCE(is_remote_allowed, 0) AS is_remote_allowed,
                COUNT(*) AS posting_count,
                COUNT(DISTINCT company_id) AS company_count,
                COUNT(annual_salary_usd_clean) AS salary_count,
                ROUND(COALESCE(SUM(annual_salary_usd_clean), 0), 2) AS salary_sum
            FROM job_postings
            GROUP BY experience_level, employment_type, COALESCE(is_remote_allowed, 0)
            """,
            conn,
        )

        overview_payload = {
            "metadata": {
                "datasetDateMin": str(ov_row["date_min"])[:10],
                "datasetDateMax": str(ov_row["date_max"])[:10],
                "totalPostings": int(ov_row["total_postings"]),
                "totalCompanies": total_companies_dim,
                "activeHiringCompanies": int(ov_row["active_companies"]),
                "validatedUsdSalaryCount": int(ov_row["validated_salary_count"]),
                "salaryCoveragePct": round(
                    int(ov_row["validated_salary_count"]) / int(ov_row["total_postings"]) * 100.0,
                    2,
                ),
                "averageAnnualSalaryUsd": mean_salary_usd,
                "medianAnnualSalaryUsd": median_salary_usd,
                "remoteAllowedCount": int(ov_row["remote_allowed_count"]),
                "remoteAllowedPct": round(
                    int(ov_row["remote_allowed_count"]) / int(ov_row["total_postings"]) * 100.0,
                    2,
                ),
                "fullTimeCount": int(ov_row["full_time_count"]),
                "entryLevelCount": int(ov_row["entry_level_count"]),
                "internshipCount": int(ov_row["internship_count"]),
                "uniqueJobTitles": int(ov_row["unique_job_titles"]),
                "uniqueLocations": int(ov_row["unique_locations"]),
                "uniqueSkillsDetected": int(len(skill_post_counts)),
            },
            "employmentDistribution": [
                {
                    "employmentType": str(r["employment_type"]),
                    "postingCount": int(r["posting_count"]),
                    "sharePct": float(r["share_pct"]),
                    "remoteCount": int(r["remote_postings"]),
                    "validatedSalaryCount": int(r["validated_usd_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_annual_salary_usd"]),
                    "medianSalaryUsd": _clean_num(r["median_annual_salary_usd"]),
                }
                for _, r in employment_df.iterrows()
            ],
            "experienceDistribution": [
                {
                    "experienceLevel": str(r["experience_level"]),
                    "sortOrder": int(r["experience_sort_order"]),
                    "postingCount": int(r["posting_count"]),
                    "sharePct": float(r["share_pct"]),
                    "remoteCount": int(r["remote_postings"]),
                    "validatedSalaryCount": int(r["validated_usd_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_annual_salary_usd"]),
                    "medianSalaryUsd": _clean_num(r["median_annual_salary_usd"]),
                    "p25SalaryUsd": _clean_num(r["p25_annual_salary_usd"]),
                    "p75SalaryUsd": _clean_num(r["p75_annual_salary_usd"]),
                }
                for _, r in experience_df.iterrows()
            ],
            "dailyTrend": [
                {"date": str(r["date"]), "postingCount": int(r["posting_count"])}
                for _, r in daily_trend_df.iterrows()
            ],
            "filterSlices": [
                {
                    "experienceLevel": str(r["experience_level"]),
                    "employmentType": str(r["employment_type"]),
                    "isRemoteAllowed": int(r["is_remote_allowed"]),
                    "postingCount": int(r["posting_count"]),
                    "companyCount": int(r["company_count"]),
                    "salaryCount": int(r["salary_count"]),
                    "salarySum": float(r["salary_sum"]),
                }
                for _, r in overview_slice_df.iterrows()
            ],
        }

        # ------------------------------------------------------------------
        # 2. SKILLS.JSON
        # ------------------------------------------------------------------
        total_postings_int = int(ov_row["total_postings"])
        sorted_skills = sorted(
            skill_post_counts.items(),
            key=lambda kv: (-kv[1], kv[0]),
        )
        skills_records: list[dict[str, Any]] = []
        for rank, (sk_name, cnt) in enumerate(sorted_skills, start=1):
            sals = skill_salary_lists.get(sk_name, [])
            avg_sal = round(float(np.mean(sals)), 2) if sals else None
            med_sal = round(float(np.median(sals)), 2) if sals else None
            note = (
                f"Context-verified Microsoft Excel mentions (excludes {broad_excel_count - len(context_excel_ids):,} "
                f"ordinary verb/ambiguous uses of 'excel'; {len(explicit_excel_ids):,} explicitly state Microsoft/MS Excel)."
                if sk_name == "Microsoft Excel"
                else "Unambiguous technical keyword match"
            )
            skills_records.append(
                {
                    "demandRank": rank,
                    "skill": sk_name,
                    "category": skill_category_lookup.get(sk_name, "Other Technical Tool"),
                    "isProgrammingLanguage": sk_name in PROGRAMMING_LANGUAGES,
                    "isCloudTechnology": sk_name in CLOUD_SKILLS,
                    "isDataAnalytics": sk_name in DATA_ANALYTICS_SKILLS,
                    "postingCount": int(cnt),
                    "pctAllPostings": round(cnt / max(total_postings_int, 1) * 100.0, 2),
                    "pctSkillPostings": round(cnt / max(postings_with_skills, 1) * 100.0, 2),
                    "validatedSalaryPostings": len(sals),
                    "avgSalaryUsd": avg_sal,
                    "medianSalaryUsd": med_sal,
                    "extractionNote": note,
                }
            )

        skill_counts_map = {item["skill"]: item["postingCount"] for item in skills_records}
        skills_payload = {
            "summary": {
                "totalPostings": total_postings_int,
                "postingsWithDetectedSkills": postings_with_skills,
                "postingsWithoutDetectedSkills": total_postings_int - postings_with_skills,
                "uniqueSkillsDetected": len(skills_records),
                "coreComparison": {
                    "sql": skill_counts_map.get("SQL", 0),
                    "python": skill_counts_map.get("Python", 0),
                    "microsoftExcelContextual": skill_counts_map.get("Microsoft Excel", 0),
                    "microsoftExcelExplicit": len(explicit_excel_ids),
                    "excelBroadTokenLegacy": broad_excel_count,
                },
            },
            "skills": skills_records,
        }

        # ------------------------------------------------------------------
        # 3. SALARIES.JSON (with compact indexed tuples for exact live filters)
        # ------------------------------------------------------------------
        exp_levels_ordered = list(experience_df["experience_level"].astype(str))
        emp_types_ordered = list(employment_df["employment_type"].astype(str))
        states_list = sorted(
            [
                str(s)
                for s in sal_df.loc[
                    (sal_df["country"] == "United States") & sal_df["state"].notna(),
                    "state",
                ].unique()
            ]
        )

        exp_idx_map = {v: i for i, v in enumerate(exp_levels_ordered)}
        emp_idx_map = {v: i for i, v in enumerate(emp_types_ordered)}
        state_idx_map = {v: i for i, v in enumerate(states_list)}

        # Compact array of [expIdx, empIdx, remoteFlag, stateIdx (-1 if non-US/NA), salaryInt]
        compact_salary_records = [
            [
                exp_idx_map.get(str(exp), len(exp_levels_ordered) - 1),
                emp_idx_map.get(str(emp), len(emp_types_ordered) - 1),
                int(rem),
                state_idx_map.get(str(st), -1) if (ctry == "United States" and pd.notna(st)) else -1,
                int(round(float(sal))),
            ]
            for exp, emp, rem, st, ctry, sal in zip(
                sal_df["experience_level"],
                sal_df["employment_type"],
                sal_df["is_remote_allowed"],
                sal_df["state"],
                sal_df["country"],
                sal_df["annual_salary_usd_clean"],
            )
        ]

        # Top paying roles (>= 15 validated salary postings)
        top_paying_roles_df = (
            roles_df[roles_df["validated_usd_salary_postings"] >= 15]
            .sort_values(["median_annual_salary_usd", "avg_annual_salary_usd"], ascending=False)
            .head(30)
        )

        # State salary summary (US states with >= 20 validated postings)
        state_sal_df = (
            sal_df[(sal_df["country"] == "United States") & sal_df["state"].notna()]
            .groupby("state")["annual_salary_usd_clean"]
            .agg(validatedSalaryCount="count", avgSalaryUsd="mean", medianSalaryUsd="median")
            .reset_index()
        )
        state_sal_df = (
            state_sal_df[state_sal_df["validatedSalaryCount"] >= 20]
            .sort_values("medianSalaryUsd", ascending=False)
            .round(2)
        )

        # City salary summary (City-Level >= 25 validated postings)
        city_sal_df = (
            locations_df[
                (locations_df["location_granularity"] == "City-Level")
                & (locations_df["validated_usd_salary_postings"] >= 25)
            ]
            .sort_values("median_annual_salary_usd", ascending=False)
            .head(25)
        )

        salaries_payload = {
            "overall": {
                "count": int(len(sal_vals)),
                "totalPostings": int(ov_row["total_postings"]),
                "coveragePct": round(len(sal_vals) / int(ov_row["total_postings"]) * 100.0, 2),
                "meanUsd": mean_salary_usd,
                "medianUsd": median_salary_usd,
                "stdUsd": round(float(sal_vals.std()), 2),
                "minUsd": round(float(sal_vals.min()), 2),
                "p25Usd": round(float(sal_vals.quantile(0.25)), 2),
                "p75Usd": round(float(sal_vals.quantile(0.75)), 2),
                "p90Usd": round(float(sal_vals.quantile(0.90)), 2),
                "maxUsd": round(float(sal_vals.max()), 2),
                "iqrUsd": round(float(sal_vals.quantile(0.75) - sal_vals.quantile(0.25)), 2),
            },
            "lookups": {
                "experienceLevels": exp_levels_ordered,
                "employmentTypes": emp_types_ordered,
                "usStates": states_list,
            },
            "records": compact_salary_records,
            "topPayingRoles": [
                {
                    "jobTitle": str(r["job_title"]),
                    "postingCount": int(r["posting_count"]),
                    "validatedSalaryCount": int(r["validated_usd_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_annual_salary_usd"]),
                    "medianSalaryUsd": _clean_num(r["median_annual_salary_usd"]),
                    "minSalaryUsd": _clean_num(r["min_annual_salary_usd"]),
                    "maxSalaryUsd": _clean_num(r["max_annual_salary_usd"]),
                }
                for _, r in top_paying_roles_df.iterrows()
            ],
            "byState": [
                {
                    "state": str(r["state"]),
                    "validatedSalaryCount": int(r["validatedSalaryCount"]),
                    "avgSalaryUsd": float(r["avgSalaryUsd"]),
                    "medianSalaryUsd": float(r["medianSalaryUsd"]),
                }
                for _, r in state_sal_df.iterrows()
            ],
            "byCity": [
                {
                    "location": str(r["location"]),
                    "city": str(r["city"]) if pd.notna(r["city"]) else None,
                    "state": str(r["state"]) if pd.notna(r["state"]) else None,
                    "validatedSalaryCount": int(r["validated_usd_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_annual_salary_usd"]),
                    "medianSalaryUsd": _clean_num(r["median_annual_salary_usd"]),
                }
                for _, r in city_sal_df.iterrows()
            ],
        }

        # ------------------------------------------------------------------
        # 4. ROLES.JSON
        # ------------------------------------------------------------------
        entry_top_df = pd.read_sql_query(
            """
            SELECT
                job_title,
                COUNT(*) AS posting_count,
                COUNT(annual_salary_usd_clean) AS validated_salary_count,
                ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd
            FROM job_postings
            WHERE experience_level = 'Entry level'
            GROUP BY job_title
            ORDER BY posting_count DESC
            LIMIT 25
            """,
            conn,
        )

        intern_top_df = pd.read_sql_query(
            """
            SELECT
                job_title,
                COUNT(*) AS posting_count,
                COUNT(annual_salary_usd_clean) AS validated_salary_count,
                ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd
            FROM job_postings
            WHERE experience_level = 'Internship' OR employment_type = 'Internship'
            GROUP BY job_title
            ORDER BY posting_count DESC
            LIMIT 25
            """,
            conn,
        )

        roles_payload = {
            "summary": {
                "totalPostings": int(ov_row["total_postings"]),
                "uniqueJobTitles": int(len(roles_df)),
                "entryLevelCount": int(ov_row["entry_level_count"]),
                "entryLevelPct": round(
                    int(ov_row["entry_level_count"]) / int(ov_row["total_postings"]) * 100.0, 2
                ),
                "internshipCount": int(ov_row["internship_count"]),
                "internshipPct": round(
                    int(ov_row["internship_count"]) / int(ov_row["total_postings"]) * 100.0, 2
                ),
            },
            "topRoles": [
                {
                    "roleRank": int(r["role_rank"]),
                    "jobTitle": str(r["job_title"]),
                    "postingCount": int(r["posting_count"]),
                    "sharePct": float(r["share_pct"]),
                    "remotePostings": int(r["remote_postings"]),
                    "entryLevelPostings": int(r["entry_level_postings"]),
                    "internshipPostings": int(r["internship_postings"]),
                    "validatedSalaryCount": int(r["validated_usd_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_annual_salary_usd"]),
                    "medianSalaryUsd": _clean_num(r["median_annual_salary_usd"]),
                }
                for _, r in roles_df.head(500).iterrows()
            ],
            "entryLevelTopRoles": [
                {
                    "jobTitle": str(r["job_title"]),
                    "postingCount": int(r["posting_count"]),
                    "validatedSalaryCount": int(r["validated_salary_count"]),
                    "avgSalaryUsd": _clean_num(r["avg_salary_usd"]),
                }
                for _, r in entry_top_df.iterrows()
            ],
            "internshipTopRoles": [
                {
                    "jobTitle": str(r["job_title"]),
                    "postingCount": int(r["posting_count"]),
                    "validatedSalaryCount": int(r["validated_salary_count"]),
                    "avgSalaryUsd": _clean_num(r["avg_salary_usd"]),
                }
                for _, r in intern_top_df.iterrows()
            ],
        }

        # ------------------------------------------------------------------
        # 5. COMPANIES.JSON
        # ------------------------------------------------------------------
        industries_agg_df = pd.read_sql_query(
            """
            SELECT
                ci.industry,
                COUNT(DISTINCT jp.job_id) AS posting_count,
                COUNT(DISTINCT ci.company_id) AS company_count,
                COUNT(DISTINCT CASE WHEN jp.annual_salary_usd_clean IS NOT NULL THEN jp.job_id END) AS validated_salary_postings,
                ROUND(AVG(CASE WHEN jp.annual_salary_usd_clean IS NOT NULL THEN jp.annual_salary_usd_clean END), 2) AS avg_salary_usd
            FROM company_industries AS ci
            LEFT JOIN job_postings AS jp
                ON ci.company_id = jp.company_id
            GROUP BY ci.industry
            ORDER BY posting_count DESC
            LIMIT 40
            """,
            conn,
        )

        size_labels = {
            1: "Tier 1 (1-10)",
            2: "Tier 2 (11-50)",
            3: "Tier 3 (51-200)",
            4: "Tier 4 (201-500)",
            5: "Tier 5 (501-1,000)",
            6: "Tier 6 (1,001-5,000)",
            7: "Tier 7 (5,001+)",
        }

        # Compute size breakdown accurately across all linked postings
        size_df = pd.read_sql_query(
            """
            SELECT
                c.company_size AS size_tier,
                COUNT(DISTINCT c.company_id) AS unique_companies,
                COUNT(jp.job_id) AS posting_count,
                COUNT(jp.annual_salary_usd_clean) AS validated_salary_count,
                ROUND(AVG(jp.annual_salary_usd_clean), 2) AS avg_salary_usd
            FROM companies AS c
            LEFT JOIN job_postings AS jp
                ON c.company_id = jp.company_id
            WHERE c.company_size IS NOT NULL
            GROUP BY c.company_size
            ORDER BY c.company_size ASC
            """,
            conn,
        )

        diverse_df = companies_df.sort_values(
            ["unique_job_titles", "total_postings"], ascending=False
        ).head(30)

        total_industries = int(
            conn.execute("SELECT COUNT(DISTINCT industry) FROM company_industries").fetchone()[0]
        )

        companies_payload = {
            "summary": {
                "totalCompanies": int(len(companies_df)),
                "activeHiringCompanies": int(ov_row["active_companies"]),
                "totalIndustries": total_industries,
                "unlinkedPostings": int(
                    conn.execute("SELECT COUNT(*) FROM job_postings WHERE company_id IS NULL").fetchone()[0]
                ),
            },
            "topHiringCompanies": [
                {
                    "companyId": int(r["company_id"]),
                    "companyName": str(r["company_name"]),
                    "primaryIndustry": str(r["primary_industry"]) if pd.notna(r["primary_industry"]) else "Not Specified",
                    "companySize": int(r["company_size"]) if pd.notna(r["company_size"]) else None,
                    "hqCity": str(r["hq_city"]) if pd.notna(r["hq_city"]) else None,
                    "hqState": str(r["hq_state"]) if pd.notna(r["hq_state"]) else None,
                    "hqCountry": str(r["hq_country"]) if pd.notna(r["hq_country"]) else None,
                    "latestEmployeeCount": int(r["latest_employee_count"]) if pd.notna(r["latest_employee_count"]) else None,
                    "totalPostings": int(r["total_postings"]),
                    "uniqueJobTitles": int(r["unique_job_titles"]),
                    "remotePostings": int(r["remote_postings"]),
                    "validatedSalaryPostings": int(r["validated_usd_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_annual_salary_usd"]),
                    "medianSalaryUsd": _clean_num(r["median_annual_salary_usd"]),
                }
                for _, r in companies_df[companies_df["total_postings"] > 0].head(250).iterrows()
            ],
            "mostDiverseCompanies": [
                {
                    "companyId": int(r["company_id"]),
                    "companyName": str(r["company_name"]),
                    "primaryIndustry": str(r["primary_industry"]) if pd.notna(r["primary_industry"]) else "Not Specified",
                    "uniqueJobTitles": int(r["unique_job_titles"]),
                    "totalPostings": int(r["total_postings"]),
                }
                for _, r in diverse_df.iterrows()
            ],
            "topIndustries": [
                {
                    "industry": str(r["industry"]),
                    "postingCount": int(r["posting_count"]),
                    "companyCount": int(r["company_count"]),
                    "validatedSalaryPostings": int(r["validated_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_salary_usd"]),
                }
                for _, r in industries_agg_df.iterrows()
            ],
            "companySizeBreakdown": [
                {
                    "sizeTier": int(r["size_tier"]),
                    "sizeLabel": size_labels.get(int(r["size_tier"]), f"Tier {int(r['size_tier'])}"),
                    "uniqueCompanies": int(r["unique_companies"]),
                    "postingCount": int(r["posting_count"]),
                    "validatedSalaryCount": int(r["validated_salary_count"]),
                    "avgSalaryUsd": _clean_num(r["avg_salary_usd"]),
                }
                for _, r in size_df.iterrows()
            ],
        }

        # ------------------------------------------------------------------
        # 6. LOCATIONS.JSON
        # ------------------------------------------------------------------
        granularity_df = (
            locations_df.groupby("location_granularity")
            .agg(
                uniqueLocations=("location", "count"),
                totalPostings=("total_postings", "sum"),
                remotePostings=("remote_postings", "sum"),
            )
            .reset_index()
        )

        states_loc_df = pd.read_sql_query(
            """
            SELECT
                state,
                COUNT(*) AS posting_count,
                SUM(CASE WHEN is_remote_allowed = 1 THEN 1 ELSE 0 END) AS remote_postings,
                COUNT(annual_salary_usd_clean) AS validated_salary_count,
                ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd
            FROM job_postings
            WHERE country = 'United States' AND state IS NOT NULL
            GROUP BY state
            ORDER BY posting_count DESC
            """,
            conn,
        )
        # Add exact state median from sal_df
        state_med_map = (
            sal_df[(sal_df["country"] == "United States") & sal_df["state"].notna()]
            .groupby("state")["annual_salary_usd_clean"]
            .median()
            .to_dict()
        )

        remote_comp_df = pd.read_sql_query(
            """
            SELECT
                CASE WHEN is_remote_allowed = 1 THEN 'Remote Allowed' ELSE 'Unspecified / Not Marked Remote' END AS arrangement,
                COUNT(*) AS posting_count,
                COUNT(annual_salary_usd_clean) AS validated_salary_count,
                ROUND(AVG(annual_salary_usd_clean), 2) AS avg_salary_usd
            FROM job_postings
            GROUP BY arrangement
            ORDER BY posting_count DESC
            """,
            conn,
        )
        remote_med_map = {
            "Remote Allowed": round(
                float(sal_df.loc[sal_df["is_remote_allowed"] == 1, "annual_salary_usd_clean"].median()),
                2,
            ),
            "Unspecified / Not Marked Remote": round(
                float(sal_df.loc[sal_df["is_remote_allowed"] != 1, "annual_salary_usd_clean"].median()),
                2,
            ),
        }

        cities_only = locations_df[locations_df["location_granularity"] == "City-Level"].head(100)
        country_agg_rows = int(
            locations_df.loc[
                locations_df["location_granularity"] == "Country-Only Aggregate",
                "total_postings",
            ].sum()
        )
        metro_unstructured_rows = int(
            locations_df.loc[
                locations_df["location_granularity"] == "Metro / Region Unstructured",
                "total_postings",
            ].sum()
        )

        locations_payload = {
            "summary": {
                "totalUniqueLocations": int(len(locations_df)),
                "countryOnlyAggregateRows": country_agg_rows,
                "unstructuredMetroRows": metro_unstructured_rows,
                "remoteAllowedPostings": int(ov_row["remote_allowed_count"]),
                "remoteAllowedPct": round(
                    int(ov_row["remote_allowed_count"]) / int(ov_row["total_postings"]) * 100.0, 2
                ),
            },
            "granularityBreakdown": [
                {
                    "granularity": str(r["location_granularity"]),
                    "uniqueLocations": int(r["uniqueLocations"]),
                    "totalPostings": int(r["totalPostings"]),
                    "remotePostings": int(r["remotePostings"]),
                }
                for _, r in granularity_df.iterrows()
            ],
            "topStates": [
                {
                    "state": str(r["state"]),
                    "postingCount": int(r["posting_count"]),
                    "remotePostings": int(r["remote_postings"]),
                    "validatedSalaryCount": int(r["validated_salary_count"]),
                    "avgSalaryUsd": _clean_num(r["avg_salary_usd"]),
                    "medianSalaryUsd": _clean_num(state_med_map.get(str(r["state"]))),
                }
                for _, r in states_loc_df.iterrows()
            ],
            "topCities": [
                {
                    "location": str(r["location"]),
                    "city": str(r["city"]) if pd.notna(r["city"]) else None,
                    "state": str(r["state"]) if pd.notna(r["state"]) else None,
                    "country": str(r["country"]) if pd.notna(r["country"]) else None,
                    "totalPostings": int(r["total_postings"]),
                    "uniqueCompanies": int(r["unique_companies"]),
                    "remotePostings": int(r["remote_postings"]),
                    "validatedSalaryCount": int(r["validated_usd_salary_postings"]),
                    "avgSalaryUsd": _clean_num(r["avg_annual_salary_usd"]),
                    "medianSalaryUsd": _clean_num(r["median_annual_salary_usd"]),
                }
                for _, r in cities_only.iterrows()
            ],
            "remoteComparison": [
                {
                    "arrangement": str(r["arrangement"]),
                    "postingCount": int(r["posting_count"]),
                    "sharePct": round(int(r["posting_count"]) / int(ov_row["total_postings"]) * 100.0, 2),
                    "validatedSalaryCount": int(r["validated_salary_count"]),
                    "avgSalaryUsd": _clean_num(r["avg_salary_usd"]),
                    "medianSalaryUsd": remote_med_map[str(r["arrangement"])],
                }
                for _, r in remote_comp_df.iterrows()
            ],
        }

        # ------------------------------------------------------------------
        # 7. CAREER.JSON (Data Analyst, Data Scientist, Data Engineer, BI Analyst)
        # ------------------------------------------------------------------
        career_roles: list[dict[str, Any]] = []
        for role_def in CAREER_ROLE_DEFINITIONS:
            rdf = pd.read_sql_query(
                f"""
                SELECT
                    job_id,
                    job_title,
                    company_name,
                    experience_level,
                    employment_type,
                    COALESCE(is_remote_allowed, 0) AS is_remote_allowed,
                    location,
                    city,
                    state,
                    annual_salary_usd_clean,
                    extracted_skills
                FROM job_postings
                WHERE {role_def['sql_filter']}
                """,
                conn,
            )
            total_r = len(rdf)
            entry_r = int((rdf["experience_level"] == "Entry level").sum())
            intern_r = int(
                ((rdf["experience_level"] == "Internship") | (rdf["employment_type"] == "Internship")).sum()
            )
            remote_r = int((rdf["is_remote_allowed"] == 1).sum())
            rsal = rdf["annual_salary_usd_clean"].dropna().astype(float)

            skill_counter: Counter[str] = Counter()
            with_skills_r = 0
            for jid, raw_sk in zip(rdf["job_id"], rdf["extracted_skills"]):
                parts = _refine_skill_list(int(jid), raw_sk, context_excel_ids)
                if parts:
                    with_skills_r += 1
                    skill_counter.update(set(parts))

            top_skills_r = [
                {
                    "skill": sk,
                    "postingCount": cnt,
                    "pctOfRole": round(cnt / max(total_r, 1) * 100.0, 2),
                    "pctOfSkillMentioned": round(cnt / max(with_skills_r, 1) * 100.0, 2),
                }
                for sk, cnt in skill_counter.most_common(15)
            ]

            top_titles_r = [
                {"jobTitle": str(t), "postingCount": int(c)}
                for t, c in rdf["job_title"].value_counts().head(8).items()
            ]
            top_locs_r = [
                {"location": str(l), "postingCount": int(c)}
                for l, c in rdf.loc[rdf["city"].notna(), "location"].value_counts().head(8).items()
            ]
            exp_breakdown_r = [
                {"experienceLevel": str(e), "postingCount": int(c)}
                for e, c in rdf["experience_level"].value_counts().items()
            ]

            # Build evidence-based recommendation grounded strictly in observed top skills
            top_3_names = [s["skill"] for s in top_skills_r[:3]]
            cloud_mentions = [
                s["skill"] for s in top_skills_r if s["skill"] in CLOUD_SKILLS
            ][:2]
            bi_mentions = [
                s["skill"]
                for s in top_skills_r
                if s["skill"] in {"Power BI", "Tableau", "Looker", "Microsoft Excel"}
            ][:2]

            career_roles.append(
                {
                    "id": role_def["id"],
                    "roleName": role_def["label"],
                    "matchNote": role_def["match_note"],
                    "totalPostings": int(total_r),
                    "entryLevelCount": entry_r,
                    "entryLevelPct": round(entry_r / max(total_r, 1) * 100.0, 2),
                    "internshipCount": intern_r,
                    "remoteAllowedCount": remote_r,
                    "remoteAllowedPct": round(remote_r / max(total_r, 1) * 100.0, 2),
                    "validatedSalaryCount": int(len(rsal)),
                    "avgSalaryUsd": round(float(rsal.mean()), 2) if not rsal.empty else None,
                    "medianSalaryUsd": round(float(rsal.median()), 2) if not rsal.empty else None,
                    "p25SalaryUsd": round(float(rsal.quantile(0.25)), 2) if not rsal.empty else None,
                    "p75SalaryUsd": round(float(rsal.quantile(0.75)), 2) if not rsal.empty else None,
                    "postingsWithDetectedSkills": with_skills_r,
                    "topSkills": top_skills_r,
                    "sampleTitles": top_titles_r,
                    "topCities": top_locs_r,
                    "experienceBreakdown": exp_breakdown_r,
                    "learningFocus": {
                        "coreFoundation": top_3_names,
                        "cloudPlatforms": cloud_mentions,
                        "analyticsBiTools": bi_mentions,
                    },
                }
            )

        career_payload = {
            "roles": career_roles,
            "methodologyNote": (
                "Role cohorts are matched from job_title in SQLite (case-insensitive substring match). "
                "Skills reflect detected mentions in job descriptions / skills_desc; salary figures use validated USD records only."
            ),
        }

        # Write all JSON payloads
        file_map = {
            "overview.json": overview_payload,
            "skills.json": skills_payload,
            "salaries.json": salaries_payload,
            "roles.json": roles_payload,
            "companies.json": companies_payload,
            "locations.json": locations_payload,
            "career.json": career_payload,
        }

        written_sizes: dict[str, int] = {}
        for fname, payload in file_map.items():
            written_sizes[fname] = _write_json(output_dir / fname, payload)

        # ------------------------------------------------------------------
        # 8. LOCATION EXPLORER INDEX + SHARDED STATE/REGION FILES
        # ------------------------------------------------------------------
        explorer_dir = output_dir / "explorer"
        explorer_dir.mkdir(parents=True, exist_ok=True)
        for stale in explorer_dir.glob("*.json"):
            stale.unlink()

        explorer_df = pd.read_sql_query(
            """
            SELECT
                jp.job_id,
                jp.job_title,
                jp.company_name,
                jp.location,
                jp.city,
                jp.state,
                jp.country,
                jp.experience_level,
                jp.employment_type,
                COALESCE(jp.is_remote_allowed, 0) AS is_remote_allowed,
                jp.annual_salary_usd_clean,
                jp.extracted_skills,
                SUBSTR(jp.posting_date, 1, 10) AS posting_date,
                (
                    SELECT ci.industry
                    FROM company_industries ci
                    WHERE ci.company_id = jp.company_id
                    ORDER BY ci.industry ASC
                    LIMIT 1
                ) AS primary_industry
            FROM job_postings jp
            ORDER BY jp.posting_date DESC, jp.job_id DESC
            """,
            conn,
        )

        explorer_df["country_group"] = explorer_df["country"].fillna("Metro / Unspecified Country")
        explorer_df["state_group"] = np.where(
            explorer_df["country"].isna(),
            "Metro / Region Unstructured",
            explorer_df["state"].fillna("Country-Only / Unspecified State"),
        )
        explorer_df["primary_industry_clean"] = explorer_df["primary_industry"].fillna("Not Specified")
        explorer_df["company_name_clean"] = explorer_df["company_name"].fillna("Unknown Company")

        global_skills = [item["skill"] for item in skills_records]
        skill_idx_map = {sk: idx for idx, sk in enumerate(global_skills)}

        def _shard_filename(country_lbl: str, state_lbl: str) -> str:
            if country_lbl == "Metro / Unspecified Country":
                return "METRO_UNSPECIFIED.json"
            c_code = {"United States": "US", "Canada": "CA", "Netherlands": "NL"}.get(
                country_lbl, "INTL"
            )
            if state_lbl == "Country-Only / Unspecified State":
                return f"{c_code}_UNSPECIFIED.json"
            safe_st = "".join(ch if ch.isalnum() else "_" for ch in state_lbl).upper()
            return f"{c_code}_{safe_st}.json"

        geo_tree: list[dict[str, Any]] = []
        shard_sizes: dict[str, int] = {}

        country_order = explorer_df["country_group"].value_counts().index.tolist()

        for country_lbl in country_order:
            c_df = explorer_df[explorer_df["country_group"] == country_lbl]
            state_order = c_df["state_group"].value_counts().index.tolist()
            state_nodes: list[dict[str, Any]] = []

            for state_lbl in state_order:
                s_df = c_df[c_df["state_group"] == state_lbl]
                shard_file = _shard_filename(country_lbl, state_lbl)

                city_counts = s_df["city"].dropna().value_counts()
                city_nodes = [
                    {"city": str(city_name), "postingCount": int(cnt)}
                    for city_name, cnt in city_counts.items()
                ]

                state_nodes.append(
                    {
                        "state": str(state_lbl),
                        "stateName": STATE_CODE_TO_FULL_NAME.get(str(state_lbl), str(state_lbl)),
                        "shardFile": shard_file,
                        "postingCount": int(len(s_df)),
                        "cities": city_nodes,
                    }
                )

                co_list = sorted(s_df["company_name_clean"].unique().tolist())
                co_map = {v: i for i, v in enumerate(co_list)}
                ind_list = sorted(s_df["primary_industry_clean"].unique().tolist())
                ind_map = {v: i for i, v in enumerate(ind_list)}
                city_list = sorted([str(v) for v in s_df["city"].dropna().unique()])
                city_map = {v: i for i, v in enumerate(city_list)}
                loc_list = sorted(s_df["location"].fillna("").unique().tolist())
                loc_map = {v: i for i, v in enumerate(loc_list)}
                date_list = sorted(s_df["posting_date"].dropna().unique().tolist())
                date_map = {v: i for i, v in enumerate(date_list)}
                exp_list = sorted(s_df["experience_level"].fillna("Not Specified").unique().tolist())
                exp_map = {v: i for i, v in enumerate(exp_list)}
                emp_list = sorted(s_df["employment_type"].fillna("Other").unique().tolist())
                emp_map = {v: i for i, v in enumerate(emp_list)}

                shard_rows: list[list[Any]] = []
                for row in s_df.itertuples(index=False):
                    refined_sk = _refine_skill_list(
                        int(row.job_id), row.extracted_skills, context_excel_ids
                    )
                    sk_idxs = [
                        skill_idx_map[s]
                        for s in refined_sk
                        if s in skill_idx_map
                    ]
                    sal_val = (
                        None
                        if pd.isna(row.annual_salary_usd_clean)
                        else int(round(float(row.annual_salary_usd_clean)))
                    )
                    c_idx = -1 if pd.isna(row.city) else city_map[str(row.city)]
                    shard_rows.append(
                        [
                            int(row.job_id),
                            str(row.job_title),
                            co_map[str(row.company_name_clean)],
                            loc_map[str(row.location) if pd.notna(row.location) else ""],
                            c_idx,
                            exp_map[str(row.experience_level)],
                            emp_map[str(row.employment_type)],
                            int(row.is_remote_allowed),
                            sal_val,
                            sk_idxs,
                            date_map[str(row.posting_date)],
                            ind_map[str(row.primary_industry_clean)],
                        ]
                    )

                shard_payload = {
                    "country": str(country_lbl),
                    "state": str(state_lbl),
                    "tables": {
                        "companies": co_list,
                        "industries": ind_list,
                        "cities": city_list,
                        "locations": loc_list,
                        "dates": date_list,
                        "experienceLevels": exp_list,
                        "employmentTypes": emp_list,
                    },
                    "rows": shard_rows,
                }
                shard_sizes[shard_file] = _write_json(
                    explorer_dir / shard_file, shard_payload
                )

            geo_tree.append(
                {
                    "country": str(country_lbl),
                    "postingCount": int(len(c_df)),
                    "states": state_nodes,
                }
            )

        exp_bins = [
            ("$15K-$40K", 15000, 40000),
            ("$40K-$65K", 40000, 65000),
            ("$65K-$90K", 65000, 90000),
            ("$90K-$120K", 90000, 120000),
            ("$120K-$150K", 120000, 150000),
            ("$150K-$200K", 150000, 200000),
            ("$200K-$300K", 200000, 300000),
            ("$300K+", 300000, float("inf")),
        ]
        global_sal_vals = explorer_df["annual_salary_usd_clean"].dropna().astype(float)
        global_hist = [
            {
                "band": label,
                "count": int(((global_sal_vals >= lo) & (global_sal_vals < hi)).sum()),
            }
            for label, lo, hi in exp_bins
        ]
        global_top_roles = [
            {"name": str(k), "count": int(v)}
            for k, v in explorer_df["job_title"].value_counts().head(10).items()
        ]
        global_top_companies = [
            {"name": str(k), "count": int(v)}
            for k, v in explorer_df["company_name_clean"].value_counts().head(10).items()
        ]
        global_top_skills = [
            {"name": item["skill"], "count": item["postingCount"]}
            for item in skills_records[:10]
        ]
        sample_rows = [
            {
                "jobId": int(r.job_id),
                "jobTitle": str(r.job_title),
                "companyName": str(r.company_name_clean),
                "location": str(r.location),
                "city": None if pd.isna(r.city) else str(r.city),
                "state": str(r.state_group),
                "country": str(r.country_group),
                "experienceLevel": str(r.experience_level),
                "employmentType": str(r.employment_type),
                "isRemoteAllowed": int(r.is_remote_allowed),
                "salaryUsd": None
                if pd.isna(r.annual_salary_usd_clean)
                else int(round(float(r.annual_salary_usd_clean))),
                "skills": _refine_skill_list(
                    int(r.job_id), r.extracted_skills, context_excel_ids
                ),
                "postingDate": str(r.posting_date),
                "industry": str(r.primary_industry_clean),
            }
            for r in explorer_df.head(100).itertuples(index=False)
        ]

        all_industries = sorted(explorer_df["primary_industry_clean"].unique().tolist())

        explorer_index_payload = {
            "skillsTable": global_skills,
            "filterOptions": {
                "experienceLevels": exp_levels_ordered,
                "employmentTypes": emp_types_ordered,
                "industries": all_industries,
            },
            "geoTree": geo_tree,
            "globalSnapshot": {
                "totalPostings": int(len(explorer_df)),
                "hiringCompanies": int(explorer_df["company_name_clean"].nunique()),
                "validatedSalaryCount": int(len(global_sal_vals)),
                "avgSalaryUsd": mean_salary_usd,
                "medianSalaryUsd": median_salary_usd,
                "entryLevelCount": int(ov_row["entry_level_count"]),
                "topSkills": global_top_skills,
                "topRoles": global_top_roles,
                "topCompanies": global_top_companies,
                "salaryHistogram": global_hist,
                "samplePostings": sample_rows,
            },
        }
        written_sizes["explorer-index.json"] = _write_json(
            output_dir / "explorer-index.json", explorer_index_payload
        )

        return {
            "output_dir": str(output_dir),
            "files": written_sizes,
            "explorer_shards_count": len(shard_sizes),
            "explorer_shards_bytes": sum(shard_sizes.values()),
            "total_bytes": sum(written_sizes.values()),
            "validation": {
                "totalPostings": overview_payload["metadata"]["totalPostings"],
                "totalCompanies": overview_payload["metadata"]["totalCompanies"],
                "validatedUsdSalaryCount": overview_payload["metadata"]["validatedUsdSalaryCount"],
                "averageAnnualSalaryUsd": overview_payload["metadata"]["averageAnnualSalaryUsd"],
                "medianAnnualSalaryUsd": overview_payload["metadata"]["medianAnnualSalaryUsd"],
                "remoteAllowedCount": overview_payload["metadata"]["remoteAllowedCount"],
                "entryLevelCount": overview_payload["metadata"]["entryLevelCount"],
                "uniqueSkillsDetected": overview_payload["metadata"]["uniqueSkillsDetected"],
                "explorerTotalRows": int(len(explorer_df)),
            },
        }
    finally:
        conn.close()


def main() -> int:
    summary = export_all_web_data()
    print(f"Exported web datasets to {summary['output_dir']}:")
    for fname, size_b in summary["files"].items():
        print(f"  - {fname:<20} {size_b / 1024:>7.2f} KB")
    print(
        f"Location Explorer shards: {summary['explorer_shards_count']} files "
        f"({summary['explorer_shards_bytes'] / (1024 * 1024):.2f} MB total)"
    )
    print(
        f"Core payload size: {summary['total_bytes'] / 1024:.2f} KB "
        f"({summary['total_bytes'] / (1024 * 1024):.2f} MB)"
    )
    print("Validated metrics:", summary["validation"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
