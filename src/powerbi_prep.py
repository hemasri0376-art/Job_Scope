"""Stage 6 Power BI Dataset Preparation Module for JobScope.

Builds eight clean, Power BI-ready CSV datasets inside ``powerbi/data/``
from the Stage 3 cleaned CSVs in ``data/processed/`` without modifying any
raw, cleaned, or SQLite files.

Strict data rules:
- Salary metrics use only validated USD postings (``is_salary_plausible == True``,
  ``salary_currency == 'USD'``, and ``annual_salary_usd_clean`` non-null).
- Different currencies are never mixed.
- Country-level location aggregates are explicitly tagged via
  ``location_granularity`` so they are never confused with city hubs.
"""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src import PROJECT_ROOT
from src.eda import CLOUD_SKILLS, PROGRAMMING_LANGUAGES, get_validated_usd_salary_df

DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DEFAULT_POWERBI_DATA_DIR = PROJECT_ROOT / "powerbi" / "data"

EXPERIENCE_SORT_ORDER: dict[str, int] = {
    "Internship": 1,
    "Entry level": 2,
    "Associate": 3,
    "Mid-Senior level": 4,
    "Director": 5,
    "Executive": 6,
    "Not Specified": 7,
}

SKILL_CATEGORY_MAP: dict[str, str] = {
    **{lang: "Programming Language" for lang in PROGRAMMING_LANGUAGES},
    **{cloud: "Cloud & DevOps" for cloud in CLOUD_SKILLS},
    "Power BI": "BI & Visualization",
    "Tableau": "BI & Visualization",
    "Looker": "BI & Visualization",
    "Excel": "Spreadsheet & Analytics",
    "RStudio": "Spreadsheet & Analytics",
    "SAS": "Spreadsheet & Analytics",
    "SPSS": "Spreadsheet & Analytics",
    "Pandas": "Python Data Stack",
    "NumPy": "Python Data Stack",
    "Scikit-learn": "ML & AI Frameworks",
    "TensorFlow": "ML & AI Frameworks",
    "PyTorch": "ML & AI Frameworks",
    "PostgreSQL": "Database",
    "MySQL": "Database",
    "SQLite": "Database",
    "SQL Server": "Database",
    "Oracle": "Database",
    "MongoDB": "Database",
    "Hadoop": "Data Engineering",
    "Apache Spark": "Data Engineering",
    "Kafka": "Data Engineering",
    "Airflow": "Data Engineering",
    "dbt": "Data Engineering",
    "Alteryx": "Data Engineering",
    "SSIS": "Data Engineering",
    "SSRS": "BI & Visualization",
    "ETL": "Data Engineering",
    "Git": "Developer Tools",
    "Linux": "Infrastructure & OS",
    "Jira": "Project & Collaboration",
    "REST API": "Web & API",
    "GraphQL": "Web & API",
    "React": "Web & API",
    "Node.js": "Web & API",
    "Django": "Web & API",
    "Flask": "Web & API",
    "FastAPI": "Web & API",
    ".NET": "Web & API",
    "Streamlit": "BI & Visualization",
    "Plotly": "BI & Visualization",
}


def _assign_salary_band(series: pd.Series) -> pd.Series:
    """Bucket validated USD annual salaries into readable Power BI bands."""
    bins = [0.0, 40000.0, 75000.0, 110000.0, 150000.0, float("inf")]
    labels = ["< $40K", "$40K - $75K", "$75K - $110K", "$110K - $150K", "$150K+"]
    return pd.cut(series, bins=bins, labels=labels, right=False).astype("string")


def _classify_location_granularity(df: pd.DataFrame) -> pd.Series:
    """Classify each location row by structural granularity."""
    has_city = df["city"].notna()
    has_state = df["state"].notna()
    has_country = df["country"].notna()
    return pd.Series(
        np.select(
            [
                has_city,
                (~has_city) & has_state,
                (~has_city) & (~has_state) & has_country,
            ],
            [
                "City-Level",
                "State-Level",
                "Country-Only Aggregate",
            ],
            default="Metro / Region Unstructured",
        ),
        index=df.index,
        dtype="string",
    )


def build_powerbi_datasets(
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    output_dir: Path = DEFAULT_POWERBI_DATA_DIR,
) -> dict[str, dict[str, Any]]:
    """Generate all 8 Power BI-ready CSV files and return metadata summary."""
    output_dir.mkdir(parents=True, exist_ok=True)

    postings = pd.read_csv(processed_dir / "cleaned_postings.csv", low_memory=False)
    companies = pd.read_csv(processed_dir / "cleaned_companies.csv", low_memory=False)
    industries = pd.read_csv(
        processed_dir / "cleaned_company_industries.csv", low_memory=False
    )
    emp_counts = pd.read_csv(
        processed_dir / "cleaned_employee_counts.csv", low_memory=False
    )

    valid_company_ids = set(companies["company_id"].dropna().astype("int64"))

    # Deduplicated company industry rollup (prevents many-to-many row fan-out)
    ind_sorted = industries.drop_duplicates(subset=["company_id", "industry"]).sort_values(
        ["company_id", "industry"]
    )
    ind_agg = (
        ind_sorted.groupby("company_id")["industry"]
        .agg(
            primary_industry="first",
            industries=lambda s: "; ".join(s),
            industry_count="count",
        )
        .reset_index()
    )

    # Latest employee snapshot per company
    latest_emp = (
        emp_counts.sort_values("time_recorded", ascending=False)
        .drop_duplicates(subset=["company_id"], keep="first")[
            ["company_id", "employee_count", "follower_count"]
        ]
        .rename(
            columns={
                "employee_count": "latest_employee_count",
                "follower_count": "latest_follower_count",
            }
        )
    )

    # Nullify the single orphan company_id not present in companies dimension
    # so Power BI 1:N relationships remain 100% referentially intact.
    postings_work = postings.copy()
    postings_work["company_id"] = pd.to_numeric(
        postings_work["company_id"], errors="coerce"
    ).astype("Int64")
    orphan_mask = postings_work["company_id"].notna() & (
        ~postings_work["company_id"].isin(valid_company_ids)
    )
    orphan_count = int(orphan_mask.sum())
    postings_work.loc[orphan_mask, "company_id"] = pd.NA

    postings_work = postings_work.merge(
        ind_agg[["company_id", "primary_industry"]],
        on="company_id",
        how="left",
    )

    postings_work["is_remote_flag"] = (
        postings_work["is_remote_allowed"].fillna(False).astype(bool).astype("int64")
    )
    postings_work["work_arrangement"] = np.where(
        postings_work["is_remote_flag"] == 1,
        "Remote Allowed",
        "On-site / Not Specified",
    )
    postings_work["is_salary_plausible_flag"] = pd.Series(
        np.where(
            postings_work["is_salary_plausible"].isna(),
            pd.NA,
            postings_work["is_salary_plausible"].fillna(False).astype(bool).astype(int),
        ),
        index=postings_work.index,
        dtype="Int64",
    )

    posting_dt = pd.to_datetime(postings_work["posting_date"], utc=True, errors="coerce")
    postings_work["posting_date_clean"] = posting_dt.dt.strftime("%Y-%m-%d")
    postings_work["posting_year_month"] = posting_dt.dt.strftime("%Y-%m")
    postings_work["views_int"] = pd.to_numeric(
        postings_work["views"], errors="coerce"
    ).astype("Int64")
    postings_work["applies_int"] = pd.to_numeric(
        postings_work["applies"], errors="coerce"
    ).astype("Int64")

    # Ensure strictly validated USD column
    valid_usd_mask = (
        postings_work["is_salary_plausible"].fillna(False).astype(bool)
        & (postings_work["salary_currency"].astype("string").str.upper() == "USD")
        & postings_work["annual_salary_usd_clean"].notna()
    )
    postings_work["validated_salary_usd"] = postings_work[
        "annual_salary_usd_clean"
    ].where(valid_usd_mask)

    # 1. job_market_overview.csv (123,849 rows)
    job_market_overview = pd.DataFrame(
        {
            "job_id": postings_work["job_id"].astype("int64"),
            "job_title": postings_work["job_title"],
            "company_id": postings_work["company_id"],
            "company_name": postings_work["company_name"],
            "primary_industry": postings_work["primary_industry"],
            "employment_type": postings_work["employment_type"],
            "experience_level": postings_work["experience_level"],
            "location": postings_work["location"],
            "city": postings_work["city"],
            "state": postings_work["state"],
            "country": postings_work["country"],
            "location_granularity": _classify_location_granularity(postings_work),
            "is_remote_allowed": postings_work["is_remote_flag"],
            "work_arrangement": postings_work["work_arrangement"],
            "posting_date": postings_work["posting_date_clean"],
            "posting_year_month": postings_work["posting_year_month"],
            "pay_period": postings_work["pay_period"],
            "salary_currency": postings_work["salary_currency"],
            "is_salary_plausible": postings_work["is_salary_plausible_flag"],
            "annual_salary_usd_clean": postings_work["validated_salary_usd"].round(2),
            "extracted_skills": postings_work["extracted_skills"],
            "extracted_skills_count": postings_work["extracted_skills_count"].astype(
                "int64"
            ),
            "views": postings_work["views_int"],
            "applies": postings_work["applies_int"],
        }
    )

    # 2. skills_demand.csv
    total_postings = len(postings_work)
    has_skills = postings_work["extracted_skills"].notna()
    postings_with_skills = int(has_skills.sum())
    exploded_skills = (
        postings_work.loc[
            has_skills,
            ["job_id", "extracted_skills", "validated_salary_usd"],
        ]
        .assign(skill=lambda d: d["extracted_skills"].astype(str).str.split(", "))
        .explode("skill")
    )
    exploded_skills["skill"] = exploded_skills["skill"].str.strip()
    exploded_skills = exploded_skills[exploded_skills["skill"] != ""]
    exploded_skills = exploded_skills.drop_duplicates(subset=["job_id", "skill"])

    skills_demand = (
        exploded_skills.groupby("skill")
        .agg(
            posting_count=("job_id", "count"),
            validated_usd_salary_postings=("validated_salary_usd", "count"),
            avg_annual_salary_usd=("validated_salary_usd", "mean"),
            median_annual_salary_usd=("validated_salary_usd", "median"),
        )
        .reset_index()
        .sort_values(["posting_count", "skill"], ascending=[False, True])
        .reset_index(drop=True)
    )
    skills_demand["demand_rank"] = range(1, len(skills_demand) + 1)
    skills_demand["skill_category"] = (
        skills_demand["skill"].map(SKILL_CATEGORY_MAP).fillna("Other Technical Tool")
    )
    skills_demand["is_programming_language"] = (
        skills_demand["skill"].isin(PROGRAMMING_LANGUAGES).astype("int64")
    )
    skills_demand["is_cloud_technology"] = (
        skills_demand["skill"].isin(CLOUD_SKILLS).astype("int64")
    )
    skills_demand["pct_all_postings"] = (
        skills_demand["posting_count"] / total_postings * 100.0
    ).round(2)
    skills_demand["pct_skill_postings"] = (
        skills_demand["posting_count"] / max(postings_with_skills, 1) * 100.0
    ).round(2)
    skills_demand["avg_annual_salary_usd"] = skills_demand[
        "avg_annual_salary_usd"
    ].round(2)
    skills_demand["median_annual_salary_usd"] = skills_demand[
        "median_annual_salary_usd"
    ].round(2)
    skills_demand["extraction_note"] = np.where(
        skills_demand["skill"] == "Excel",
        "Broad token match (\\bexcel\\b); explicit Microsoft/MS Excel count is 2,607",
        "Unambiguous technical keyword match",
    )
    skills_demand = skills_demand[
        [
            "demand_rank",
            "skill",
            "skill_category",
            "is_programming_language",
            "is_cloud_technology",
            "posting_count",
            "pct_all_postings",
            "pct_skill_postings",
            "validated_usd_salary_postings",
            "avg_annual_salary_usd",
            "median_annual_salary_usd",
            "extraction_note",
        ]
    ]

    # 3. salary_analysis.csv (35,474 validated USD rows)
    usd_rows = postings_work.loc[valid_usd_mask].copy()
    salary_analysis = pd.DataFrame(
        {
            "job_id": usd_rows["job_id"].astype("int64"),
            "company_id": usd_rows["company_id"],
            "job_title": usd_rows["job_title"],
            "company_name": usd_rows["company_name"],
            "primary_industry": usd_rows["primary_industry"],
            "experience_level": usd_rows["experience_level"],
            "employment_type": usd_rows["employment_type"],
            "location": usd_rows["location"],
            "city": usd_rows["city"],
            "state": usd_rows["state"],
            "country": usd_rows["country"],
            "location_granularity": _classify_location_granularity(usd_rows),
            "is_remote_allowed": usd_rows["is_remote_flag"],
            "work_arrangement": usd_rows["work_arrangement"],
            "pay_period": usd_rows["pay_period"],
            "salary_currency": "USD",
            "salary_min": usd_rows["salary_min"].round(2),
            "salary_max": usd_rows["salary_max"].round(2),
            "med_salary": usd_rows["med_salary"].round(2),
            "annual_salary_min_usd": usd_rows["annual_salary_min_usd"].round(2),
            "annual_salary_max_usd": usd_rows["annual_salary_max_usd"].round(2),
            "annual_salary_usd_clean": usd_rows["validated_salary_usd"].round(2),
            "salary_band": _assign_salary_band(usd_rows["validated_salary_usd"]),
            "posting_date": usd_rows["posting_date_clean"],
        }
    )

    # 4. job_role_analysis.csv (unique PK: job_title)
    job_role_analysis = (
        postings_work.assign(
            is_entry=lambda d: (d["experience_level"] == "Entry level").astype(int),
            is_intern=lambda d: (
                (d["experience_level"] == "Internship")
                | (d["employment_type"] == "Internship")
            ).astype(int),
        )
        .groupby("job_title")
        .agg(
            posting_count=("job_id", "count"),
            remote_postings=("is_remote_flag", "sum"),
            entry_level_postings=("is_entry", "sum"),
            internship_postings=("is_intern", "sum"),
            validated_usd_salary_postings=("validated_salary_usd", "count"),
            avg_annual_salary_usd=("validated_salary_usd", "mean"),
            median_annual_salary_usd=("validated_salary_usd", "median"),
            min_annual_salary_usd=("validated_salary_usd", "min"),
            max_annual_salary_usd=("validated_salary_usd", "max"),
        )
        .reset_index()
        .sort_values(["posting_count", "job_title"], ascending=[False, True])
        .reset_index(drop=True)
    )
    job_role_analysis["role_rank"] = range(1, len(job_role_analysis) + 1)
    job_role_analysis["share_pct"] = (
        job_role_analysis["posting_count"] / total_postings * 100.0
    ).round(4)
    for col in (
        "avg_annual_salary_usd",
        "median_annual_salary_usd",
        "min_annual_salary_usd",
        "max_annual_salary_usd",
    ):
        job_role_analysis[col] = job_role_analysis[col].round(2)

    # 5. company_analysis.csv (unique PK: company_id, 24,473 rows)
    comp_postings_agg = (
        postings_work[postings_work["company_id"].notna()]
        .groupby("company_id")
        .agg(
            total_postings=("job_id", "count"),
            unique_job_titles=("job_title", "nunique"),
            remote_postings=("is_remote_flag", "sum"),
            validated_usd_salary_postings=("validated_salary_usd", "count"),
            avg_annual_salary_usd=("validated_salary_usd", "mean"),
            median_annual_salary_usd=("validated_salary_usd", "median"),
        )
        .reset_index()
    )
    company_analysis = (
        companies[
            ["company_id", "company_name", "company_size", "city", "state", "country"]
        ]
        .rename(columns={"city": "hq_city", "state": "hq_state", "country": "hq_country"})
        .merge(ind_agg, on="company_id", how="left")
        .merge(latest_emp, on="company_id", how="left")
        .merge(comp_postings_agg, on="company_id", how="left")
    )
    company_analysis["company_id"] = company_analysis["company_id"].astype("int64")
    company_analysis["company_size"] = pd.to_numeric(
        company_analysis["company_size"], errors="coerce"
    ).astype("Int64")
    company_analysis["latest_employee_count"] = pd.to_numeric(
        company_analysis["latest_employee_count"], errors="coerce"
    ).astype("Int64")
    company_analysis["latest_follower_count"] = pd.to_numeric(
        company_analysis["latest_follower_count"], errors="coerce"
    ).astype("Int64")
    for cnt_col in (
        "industry_count",
        "total_postings",
        "unique_job_titles",
        "remote_postings",
        "validated_usd_salary_postings",
    ):
        company_analysis[cnt_col] = (
            company_analysis[cnt_col].fillna(0).astype("int64")
        )
    company_analysis["avg_annual_salary_usd"] = company_analysis[
        "avg_annual_salary_usd"
    ].round(2)
    company_analysis["median_annual_salary_usd"] = company_analysis[
        "median_annual_salary_usd"
    ].round(2)
    company_analysis = company_analysis.sort_values(
        ["total_postings", "company_id"], ascending=[False, True]
    ).reset_index(drop=True)

    # 6. location_analysis.csv (unique PK: location)
    location_analysis = (
        postings_work.assign(
            location_granularity=_classify_location_granularity(postings_work)
        )
        .groupby("location")
        .agg(
            city=("city", "first"),
            state=("state", "first"),
            country=("country", "first"),
            location_granularity=("location_granularity", "first"),
            total_postings=("job_id", "count"),
            unique_companies=("company_id", "nunique"),
            remote_postings=("is_remote_flag", "sum"),
            validated_usd_salary_postings=("validated_salary_usd", "count"),
            avg_annual_salary_usd=("validated_salary_usd", "mean"),
            median_annual_salary_usd=("validated_salary_usd", "median"),
            min_annual_salary_usd=("validated_salary_usd", "min"),
            max_annual_salary_usd=("validated_salary_usd", "max"),
        )
        .reset_index()
        .sort_values(["total_postings", "location"], ascending=[False, True])
        .reset_index(drop=True)
    )
    for col in (
        "avg_annual_salary_usd",
        "median_annual_salary_usd",
        "min_annual_salary_usd",
        "max_annual_salary_usd",
    ):
        location_analysis[col] = location_analysis[col].round(2)

    # 7. employment_analysis.csv (unique PK: employment_type)
    employment_analysis = (
        postings_work.groupby("employment_type")
        .agg(
            posting_count=("job_id", "count"),
            remote_postings=("is_remote_flag", "sum"),
            validated_usd_salary_postings=("validated_salary_usd", "count"),
            avg_annual_salary_usd=("validated_salary_usd", "mean"),
            median_annual_salary_usd=("validated_salary_usd", "median"),
            min_annual_salary_usd=("validated_salary_usd", "min"),
            max_annual_salary_usd=("validated_salary_usd", "max"),
        )
        .reset_index()
        .sort_values("posting_count", ascending=False)
        .reset_index(drop=True)
    )
    employment_analysis["share_pct"] = (
        employment_analysis["posting_count"] / total_postings * 100.0
    ).round(2)
    for col in (
        "avg_annual_salary_usd",
        "median_annual_salary_usd",
        "min_annual_salary_usd",
        "max_annual_salary_usd",
    ):
        employment_analysis[col] = employment_analysis[col].round(2)

    # 8. experience_analysis.csv (unique PK: experience_level)
    experience_analysis = (
        postings_work.groupby("experience_level")
        .agg(
            posting_count=("job_id", "count"),
            remote_postings=("is_remote_flag", "sum"),
            validated_usd_salary_postings=("validated_salary_usd", "count"),
            avg_annual_salary_usd=("validated_salary_usd", "mean"),
            median_annual_salary_usd=("validated_salary_usd", "median"),
            p25_annual_salary_usd=("validated_salary_usd", lambda s: s.quantile(0.25)),
            p75_annual_salary_usd=("validated_salary_usd", lambda s: s.quantile(0.75)),
            min_annual_salary_usd=("validated_salary_usd", "min"),
            max_annual_salary_usd=("validated_salary_usd", "max"),
        )
        .reset_index()
    )
    experience_analysis["experience_sort_order"] = (
        experience_analysis["experience_level"].map(EXPERIENCE_SORT_ORDER).fillna(99).astype("int64")
    )
    experience_analysis["share_pct"] = (
        experience_analysis["posting_count"] / total_postings * 100.0
    ).round(2)
    for col in (
        "avg_annual_salary_usd",
        "median_annual_salary_usd",
        "p25_annual_salary_usd",
        "p75_annual_salary_usd",
        "min_annual_salary_usd",
        "max_annual_salary_usd",
    ):
        experience_analysis[col] = experience_analysis[col].round(2)
    experience_analysis = experience_analysis.sort_values(
        "experience_sort_order"
    ).reset_index(drop=True)

    tables: dict[str, pd.DataFrame] = {
        "job_market_overview.csv": job_market_overview,
        "skills_demand.csv": skills_demand,
        "salary_analysis.csv": salary_analysis,
        "job_role_analysis.csv": job_role_analysis,
        "company_analysis.csv": company_analysis,
        "location_analysis.csv": location_analysis,
        "employment_analysis.csv": employment_analysis,
        "experience_analysis.csv": experience_analysis,
    }

    summary: dict[str, dict[str, Any]] = {}
    for fname, df in tables.items():
        out_path = output_dir / fname
        df.to_csv(out_path, index=False, encoding="utf-8")
        summary[fname] = {
            "rows": int(len(df)),
            "columns": int(len(df.columns)),
            "column_names": list(df.columns),
            "size_bytes": int(out_path.stat().st_size),
            "orphan_company_ids_nullified": orphan_count if fname == "job_market_overview.csv" else 0,
        }
    return summary


def main() -> int:
    """CLI entry point to generate Power BI datasets in ``powerbi/data/``."""
    summary = build_powerbi_datasets()
    for fname, info in summary.items():
        print(
            f"{fname:<28} | {info['rows']:>7,} rows x {info['columns']:>2} cols | "
            f"{info['size_bytes'] / (1024 * 1024):>5.2f} MB"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
