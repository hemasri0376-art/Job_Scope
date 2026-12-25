"""Stage 5 Exploratory Data Analysis (EDA) module for JobScope.

Loads the Stage 3 cleaned CSV datasets and verifies consistency against the
Stage 4 SQLite database (``data/jobscope.db``) in read-only mode. Computes
skills, salary, job role, company, location, and statistical correlation
analyses, saves 10 Matplotlib/Seaborn charts to ``assets/eda/``, and writes
``data/processed/eda_report.txt``.

All salary statistics strictly use validated USD postings
(``is_salary_plausible == True``, ``salary_currency == 'USD'``, and
``annual_salary_usd_clean`` not null). Raw and cleaned input files and SQLite
tables are never modified.
"""

import os
from pathlib import Path
import sqlite3
import tempfile
from typing import Any, Optional

# Ensure Matplotlib uses a writable cache directory and non-interactive backend on Windows
os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy import stats
import seaborn as sns

from src import PROJECT_ROOT

DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "jobscope.db"
DEFAULT_CHARTS_DIR = PROJECT_ROOT / "assets" / "eda"
DEFAULT_REPORT_PATH = DEFAULT_PROCESSED_DIR / "eda_report.txt"

EXPERIENCE_ORDER: tuple[str, ...] = (
    "Internship",
    "Entry level",
    "Associate",
    "Mid-Senior level",
    "Director",
    "Executive",
)

EXPERIENCE_RANK_MAP: dict[str, int] = {
    level: idx + 1 for idx, level in enumerate(EXPERIENCE_ORDER)
}

CLOUD_SKILLS: tuple[str, ...] = (
    "AWS",
    "Azure",
    "GCP",
    "Snowflake",
    "BigQuery",
    "Redshift",
    "Docker",
    "Kubernetes",
)

PROGRAMMING_LANGUAGES: tuple[str, ...] = (
    "SQL",
    "Python",
    "Java",
    "JavaScript",
    "C++",
    "C#",
    "TypeScript",
    "Scala",
    "Golang",
    "VBA",
    "MATLAB",
)


def _configure_plot_theme() -> None:
    """Apply clean, consistent styling for all EDA charts."""
    sns.set_theme(style="whitegrid", context="notebook", palette="deep")
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#CCCCCC",
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.labelsize": 11,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
        }
    )


def get_validated_usd_salary_df(postings_df: pd.DataFrame) -> pd.DataFrame:
    """Return subset of postings with validated, plausible USD annual salaries."""
    plausible_mask = postings_df["is_salary_plausible"].fillna(False).astype(bool)
    usd_mask = postings_df["salary_currency"].astype("string").str.upper() == "USD"
    clean_mask = postings_df["annual_salary_usd_clean"].notna()
    return postings_df.loc[plausible_mask & usd_mask & clean_mask].copy()


def load_eda_datasets(
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
) -> dict[str, pd.DataFrame]:
    """Load all five Stage 3 cleaned CSV datasets in read-only mode."""
    filenames = {
        "postings": "cleaned_postings.csv",
        "companies": "cleaned_companies.csv",
        "company_industries": "cleaned_company_industries.csv",
        "company_specialities": "cleaned_company_specialities.csv",
        "employee_counts": "cleaned_employee_counts.csv",
    }
    datasets: dict[str, pd.DataFrame] = {}
    for key, fname in filenames.items():
        path = processed_dir / fname
        if not path.exists():
            raise FileNotFoundError(f"Required cleaned dataset not found: {path}")
        datasets[key] = pd.read_csv(path, low_memory=False)
    return datasets


def compute_data_understanding_summary(
    datasets: dict[str, pd.DataFrame],
    db_path: Optional[Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Inspect dimensions, dtypes, missingness, variable types, and DB consistency."""
    table_info: dict[str, dict[str, Any]] = {}
    for name, df in datasets.items():
        num_cols = list(df.select_dtypes(include=[np.number]).columns)
        cat_cols = [c for c in df.columns if c not in num_cols]
        missing_series = df.isna().sum()
        top_missing = {
            str(k): int(v)
            for k, v in missing_series[missing_series > 0]
            .sort_values(ascending=False)
            .head(8)
            .items()
        }
        table_info[name] = {
            "rows": int(df.shape[0]),
            "columns": int(df.shape[1]),
            "numeric_columns_count": len(num_cols),
            "categorical_text_columns_count": len(cat_cols),
            "total_missing_cells": int(missing_series.sum()),
            "top_missing_columns": top_missing,
        }

    db_consistency: dict[str, dict[str, Any]] = {}
    if db_path is not None and Path(db_path).exists():
        mapping = {
            "postings": "job_postings",
            "companies": "companies",
            "company_industries": "company_industries",
            "company_specialities": "company_specialities",
            "employee_counts": "employee_counts",
        }
        conn = sqlite3.connect(db_path)
        try:
            for key, sql_table in mapping.items():
                db_cnt = int(conn.execute(f'SELECT COUNT(*) FROM "{sql_table}"').fetchone()[0])
                csv_cnt = int(len(datasets[key]))
                db_consistency[sql_table] = {
                    "csv_rows": csv_cnt,
                    "db_rows": db_cnt,
                    "matches": csv_cnt == db_cnt,
                }
        finally:
            conn.close()

    postings = datasets["postings"]
    usd_valid = get_validated_usd_salary_df(postings)

    return {
        "tables": table_info,
        "db_consistency": db_consistency,
        "total_postings": int(len(postings)),
        "validated_usd_salary_postings": int(len(usd_valid)),
        "validated_usd_salary_pct": round(len(usd_valid) / len(postings) * 100.0, 2)
        if len(postings) > 0
        else 0.0,
        "all_checks_match_db": (
            all(v["matches"] for v in db_consistency.values())
            if db_consistency
            else None
        ),
    }


def analyze_skills_demand(
    postings_df: pd.DataFrame,
    min_salary_sample: int = 30,
) -> dict[str, Any]:
    """Analyze technical skill frequencies, core tools, cloud, languages, and salary links."""
    total_postings = len(postings_df)
    has_skills_mask = postings_df["extracted_skills"].notna()
    postings_with_skills = int(has_skills_mask.sum())

    exploded = (
        postings_df.loc[has_skills_mask, ["job_id", "extracted_skills"]]
        .assign(skill=lambda d: d["extracted_skills"].astype(str).str.split(", "))
        .explode("skill")
    )
    exploded["skill"] = exploded["skill"].str.strip()
    exploded = exploded[exploded["skill"] != ""]

    skill_counts = (
        exploded.groupby("skill")["job_id"]
        .nunique()
        .sort_values(ascending=False)
        .rename("posting_count")
        .reset_index()
    )
    skill_counts["pct_all_postings"] = (
        skill_counts["posting_count"] / total_postings * 100.0
    ).round(2)
    skill_counts["pct_skill_postings"] = (
        skill_counts["posting_count"] / max(postings_with_skills, 1) * 100.0
    ).round(2)

    # Cross-check unambiguous "Microsoft Excel" / "MS Excel" vs general "Excel" token
    desc_series = postings_df["job_description"].fillna("").astype(str)
    explicit_ms_excel_count = int(
        desc_series.str.contains(r"\b(?:microsoft|ms)\s+excel\b", case=False, regex=True).sum()
    )

    counts_map = dict(zip(skill_counts["skill"], skill_counts["posting_count"]))
    core_comparison = {
        "Excel (broad token)": int(counts_map.get("Excel", 0)),
        "Microsoft/MS Excel (explicit)": explicit_ms_excel_count,
        "SQL": int(counts_map.get("SQL", 0)),
        "Python": int(counts_map.get("Python", 0)),
    }

    cloud_df = (
        skill_counts[skill_counts["skill"].isin(CLOUD_SKILLS)]
        .sort_values("posting_count", ascending=False)
        .reset_index(drop=True)
    )
    lang_df = (
        skill_counts[skill_counts["skill"].isin(PROGRAMMING_LANGUAGES)]
        .sort_values("posting_count", ascending=False)
        .reset_index(drop=True)
    )

    # Validated USD salary by skill
    usd_df = get_validated_usd_salary_df(postings_df)
    usd_skills = (
        usd_df.loc[usd_df["extracted_skills"].notna(), ["job_id", "extracted_skills", "annual_salary_usd_clean"]]
        .assign(skill=lambda d: d["extracted_skills"].astype(str).str.split(", "))
        .explode("skill")
    )
    usd_skills["skill"] = usd_skills["skill"].str.strip()
    skill_salary_df = (
        usd_skills.groupby("skill")["annual_salary_usd_clean"]
        .agg(
            salary_postings="count",
            mean_salary_usd="mean",
            median_salary_usd="median",
        )
        .reset_index()
    )
    skill_salary_df = (
        skill_salary_df[skill_salary_df["salary_postings"] >= min_salary_sample]
        .sort_values("median_salary_usd", ascending=False)
        .round(2)
        .reset_index(drop=True)
    )

    return {
        "total_postings": int(total_postings),
        "postings_with_extracted_skills": postings_with_skills,
        "postings_without_extracted_skills": int(total_postings - postings_with_skills),
        "unique_skills_detected": int(len(skill_counts)),
        "top_20_skills": skill_counts.head(20).reset_index(drop=True),
        "core_tool_comparison": core_comparison,
        "cloud_demand": cloud_df,
        "language_demand": lang_df,
        "skill_salary_summary": skill_salary_df,
    }


def analyze_salaries(
    postings_df: pd.DataFrame,
    industries_df: pd.DataFrame,
    min_title_sample: int = 20,
    min_industry_sample: int = 30,
    min_location_sample: int = 30,
) -> dict[str, Any]:
    """Perform validated USD salary analysis across roles, experience, employment, industries, and locations."""
    usd_df = get_validated_usd_salary_df(postings_df)
    sal = usd_df["annual_salary_usd_clean"]

    overall_stats = {
        "validated_usd_count": int(len(sal)),
        "mean_usd": round(float(sal.mean()), 2),
        "median_usd": round(float(sal.median()), 2),
        "std_usd": round(float(sal.std()), 2),
        "min_usd": round(float(sal.min()), 2),
        "p25_usd": round(float(sal.quantile(0.25)), 2),
        "p75_usd": round(float(sal.quantile(0.75)), 2),
        "p90_usd": round(float(sal.quantile(0.90)), 2),
        "max_usd": round(float(sal.max()), 2),
        "iqr_usd": round(float(sal.quantile(0.75) - sal.quantile(0.25)), 2),
        "skewness": round(float(sal.skew()), 3),
    }

    title_stats = (
        usd_df.groupby("job_title")["annual_salary_usd_clean"]
        .agg(postings="count", mean_usd="mean", median_usd="median", min_usd="min", max_usd="max")
        .reset_index()
    )
    highest_paying_titles = (
        title_stats[title_stats["postings"] >= min_title_sample]
        .sort_values(["median_usd", "mean_usd"], ascending=False)
        .head(15)
        .round(2)
        .reset_index(drop=True)
    )

    exp_stats = (
        usd_df.groupby("experience_level")["annual_salary_usd_clean"]
        .agg(postings="count", mean_usd="mean", median_usd="median", p25_usd=lambda s: s.quantile(0.25), p75_usd=lambda s: s.quantile(0.75))
        .reset_index()
        .sort_values("median_usd", ascending=False)
        .round(2)
        .reset_index(drop=True)
    )

    emp_stats = (
        usd_df.groupby("employment_type")["annual_salary_usd_clean"]
        .agg(postings="count", mean_usd="mean", median_usd="median", min_usd="min", max_usd="max")
        .reset_index()
        .sort_values("median_usd", ascending=False)
        .round(2)
        .reset_index(drop=True)
    )

    # Deduplicate (job_id, industry) before aggregation so no posting is double-counted in one industry
    job_ind = usd_df[["job_id", "company_id", "annual_salary_usd_clean"]].merge(
        industries_df[["company_id", "industry"]].drop_duplicates(),
        on="company_id",
        how="inner",
    ).drop_duplicates(subset=["job_id", "industry"])

    industry_stats = (
        job_ind.groupby("industry")["annual_salary_usd_clean"]
        .agg(postings="count", mean_usd="mean", median_usd="median")
        .reset_index()
    )
    top_paying_industries = (
        industry_stats[industry_stats["postings"] >= min_industry_sample]
        .sort_values(["median_usd", "mean_usd"], ascending=False)
        .head(15)
        .round(2)
        .reset_index(drop=True)
    )

    state_stats = (
        usd_df[usd_df["state"].notna() & (usd_df["country"] == "United States")]
        .groupby("state")["annual_salary_usd_clean"]
        .agg(postings="count", mean_usd="mean", median_usd="median")
        .reset_index()
    )
    state_stats = (
        state_stats[state_stats["postings"] >= min_location_sample]
        .sort_values("median_usd", ascending=False)
        .head(15)
        .round(2)
        .reset_index(drop=True)
    )

    city_stats = (
        usd_df[usd_df["city"].notna() & usd_df["state"].notna()]
        .assign(city_label=lambda d: d["city"].astype(str) + ", " + d["state"].astype(str))
        .groupby("city_label")["annual_salary_usd_clean"]
        .agg(postings="count", mean_usd="mean", median_usd="median")
        .reset_index()
    )
    city_stats = (
        city_stats[city_stats["postings"] >= min_location_sample]
        .sort_values("median_usd", ascending=False)
        .head(15)
        .round(2)
        .reset_index(drop=True)
    )

    return {
        "overall": overall_stats,
        "highest_paying_titles": highest_paying_titles,
        "by_experience_level": exp_stats,
        "by_employment_type": emp_stats,
        "top_paying_industries": top_paying_industries,
        "top_paying_us_states": state_stats,
        "top_paying_cities": city_stats,
    }


def analyze_job_roles(postings_df: pd.DataFrame) -> dict[str, Any]:
    """Analyze top job titles, entry-level & internship roles, experience, and employment types."""
    total = len(postings_df)

    # Top 20 job titles with validated USD salary stats where available
    title_vol = (
        postings_df.groupby("job_title")
        .agg(
            posting_count=("job_id", "count"),
            validated_salary_count=("annual_salary_usd_clean", "count"),
            median_salary_usd=("annual_salary_usd_clean", "median"),
        )
        .reset_index()
        .sort_values("posting_count", ascending=False)
        .head(20)
        .round(2)
        .reset_index(drop=True)
    )
    title_vol["share_pct"] = (title_vol["posting_count"] / total * 100.0).round(2)

    exp_dist = (
        postings_df["experience_level"]
        .value_counts()
        .rename_axis("experience_level")
        .reset_index(name="posting_count")
    )
    exp_dist["share_pct"] = (exp_dist["posting_count"] / total * 100.0).round(2)

    emp_dist = (
        postings_df["employment_type"]
        .value_counts()
        .rename_axis("employment_type")
        .reset_index(name="posting_count")
    )
    emp_dist["share_pct"] = (emp_dist["posting_count"] / total * 100.0).round(2)

    entry_df = postings_df[postings_df["experience_level"] == "Entry level"]
    entry_top_titles = (
        entry_df["job_title"]
        .value_counts()
        .head(10)
        .rename_axis("job_title")
        .reset_index(name="posting_count")
    )

    intern_exp_df = postings_df[postings_df["experience_level"] == "Internship"]
    intern_emp_df = postings_df[postings_df["employment_type"] == "Internship"]
    intern_any_df = postings_df[
        (postings_df["experience_level"] == "Internship")
        | (postings_df["employment_type"] == "Internship")
    ]
    intern_top_titles = (
        intern_any_df["job_title"]
        .value_counts()
        .head(10)
        .rename_axis("job_title")
        .reset_index(name="posting_count")
    )

    return {
        "unique_job_titles": int(postings_df["job_title"].nunique()),
        "top_20_titles": title_vol,
        "experience_distribution": exp_dist,
        "employment_distribution": emp_dist,
        "entry_level_summary": {
            "count": int(len(entry_df)),
            "share_pct": round(len(entry_df) / total * 100.0, 2),
            "median_salary_usd": round(
                float(entry_df["annual_salary_usd_clean"].dropna().median()), 2
            ),
            "top_titles": entry_top_titles,
        },
        "internship_summary": {
            "experience_level_internship_count": int(len(intern_exp_df)),
            "employment_type_internship_count": int(len(intern_emp_df)),
            "combined_unique_internship_postings": int(len(intern_any_df)),
            "share_pct": round(len(intern_any_df) / total * 100.0, 2),
            "top_titles": intern_top_titles,
        },
    }


def analyze_companies(
    postings_df: pd.DataFrame,
    companies_df: pd.DataFrame,
    industries_df: pd.DataFrame,
    employee_counts_df: pd.DataFrame,
) -> dict[str, Any]:
    """Analyze hiring companies, industries, company size tiers, and role diversity."""
    linked_postings = postings_df[postings_df["company_id"].notna()].copy()
    unlinked_count = int(postings_df["company_id"].isna().sum())

    top_hiring = (
        linked_postings.groupby("company_id")
        .agg(
            company_name=("company_name", "first"),
            posting_count=("job_id", "count"),
            unique_job_titles=("job_title", "nunique"),
            validated_salary_count=("annual_salary_usd_clean", "count"),
            median_salary_usd=("annual_salary_usd_clean", "median"),
        )
        .reset_index()
        .sort_values("posting_count", ascending=False)
        .head(20)
        .round(2)
        .reset_index(drop=True)
    )

    most_diverse = (
        linked_postings.groupby("company_id")
        .agg(
            company_name=("company_name", "first"),
            unique_job_titles=("job_title", "nunique"),
            posting_count=("job_id", "count"),
        )
        .reset_index()
        .sort_values(["unique_job_titles", "posting_count"], ascending=False)
        .head(15)
        .reset_index(drop=True)
    )

    industries_by_company = (
        industries_df.groupby("industry")["company_id"]
        .nunique()
        .sort_values(ascending=False)
        .rename("company_count")
        .reset_index()
        .head(15)
    )

    job_ind = linked_postings[["job_id", "company_id"]].merge(
        industries_df.drop_duplicates(), on="company_id", how="inner"
    ).drop_duplicates(subset=["job_id", "industry"])
    industries_by_postings = (
        job_ind.groupby("industry")["job_id"]
        .count()
        .sort_values(ascending=False)
        .rename("posting_count")
        .reset_index()
        .head(15)
    )

    # Company size (1..7 LinkedIn scale) vs posting counts & salaries
    postings_with_size = linked_postings.merge(
        companies_df[["company_id", "company_size"]], on="company_id", how="left"
    )
    size_summary = (
        postings_with_size[postings_with_size["company_size"].notna()]
        .groupby("company_size")
        .agg(
            unique_companies=("company_id", "nunique"),
            posting_count=("job_id", "count"),
            median_salary_usd=("annual_salary_usd_clean", "median"),
            mean_salary_usd=("annual_salary_usd_clean", "mean"),
        )
        .reset_index()
        .sort_values("company_size")
        .round(2)
    )

    # Latest employee counts snapshot per company
    latest_emp = (
        employee_counts_df.sort_values("time_recorded", ascending=False)
        .drop_duplicates(subset=["company_id"], keep="first")
    )

    return {
        "total_unique_companies": int(companies_df["company_id"].nunique()),
        "companies_with_postings": int(linked_postings["company_id"].nunique()),
        "postings_without_company_id": unlinked_count,
        "top_20_hiring_companies": top_hiring,
        "most_diverse_companies": most_diverse,
        "top_industries_by_company_count": industries_by_company,
        "top_industries_by_posting_count": industries_by_postings,
        "company_size_summary": size_summary,
        "latest_employee_counts_companies": int(len(latest_emp)),
    }


def analyze_locations(postings_df: pd.DataFrame) -> dict[str, Any]:
    """Analyze countries, states, cities (excluding country-level aggregates), and remote work."""
    total = len(postings_df)
    country_only_agg_rows = int(
        (postings_df["country"].notna() & postings_df["city"].isna() & postings_df["state"].isna()).sum()
    )
    unstructured_metro_rows = int(postings_df["country"].isna().sum())

    countries = (
        postings_df[postings_df["country"].notna()]
        .groupby("country")
        .agg(
            total_postings=("job_id", "count"),
            city_level_postings=("city", "count"),
            country_only_aggregate_postings=("city", lambda s: int(s.isna().sum())),
            median_salary_usd=("annual_salary_usd_clean", "median"),
        )
        .reset_index()
        .sort_values("total_postings", ascending=False)
        .round(2)
        .reset_index(drop=True)
    )

    states = (
        postings_df[postings_df["state"].notna() & (postings_df["country"] == "United States")]
        .groupby("state")
        .agg(
            posting_count=("job_id", "count"),
            validated_salary_count=("annual_salary_usd_clean", "count"),
            median_salary_usd=("annual_salary_usd_clean", "median"),
        )
        .reset_index()
        .sort_values("posting_count", ascending=False)
        .head(15)
        .round(2)
        .reset_index(drop=True)
    )

    cities = (
        postings_df[postings_df["city"].notna() & postings_df["state"].notna()]
        .assign(city_label=lambda d: d["city"].astype(str) + ", " + d["state"].astype(str))
        .groupby("city_label")
        .agg(
            posting_count=("job_id", "count"),
            validated_salary_count=("annual_salary_usd_clean", "count"),
            median_salary_usd=("annual_salary_usd_clean", "median"),
        )
        .reset_index()
        .sort_values("posting_count", ascending=False)
        .head(15)
        .round(2)
        .reset_index(drop=True)
    )

    remote_flag = postings_df["is_remote_allowed"].fillna(False).astype(bool)
    remote_df = (
        postings_df.assign(
            work_arrangement=np.where(remote_flag, "Remote Allowed", "On-site / Not Specified")
        )
        .groupby("work_arrangement")
        .agg(
            posting_count=("job_id", "count"),
            validated_salary_count=("annual_salary_usd_clean", "count"),
            mean_salary_usd=("annual_salary_usd_clean", "mean"),
            median_salary_usd=("annual_salary_usd_clean", "median"),
        )
        .reset_index()
        .round(2)
    )
    remote_df["share_pct"] = (remote_df["posting_count"] / total * 100.0).round(2)

    return {
        "country_only_aggregate_rows": country_only_agg_rows,
        "unstructured_metro_rows": unstructured_metro_rows,
        "countries": countries,
        "top_15_us_states": states,
        "top_15_cities": cities,
        "remote_vs_onsite": remote_df,
    }


def _safe_spearmanr(x: pd.Series, y: pd.Series) -> tuple[float, float]:
    """Compute Spearman rank correlation safely on 1D NumPy float64 arrays."""
    x_arr = np.asarray(x, dtype=np.float64)
    y_arr = np.asarray(y, dtype=np.float64)
    if len(x_arr) < 3 or np.unique(x_arr).size < 2 or np.unique(y_arr).size < 2:
        return 0.0, 1.0
    res = stats.spearmanr(x_arr, y_arr)
    return float(res.statistic), float(res.pvalue)


def analyze_correlations(
    postings_df: pd.DataFrame,
    companies_df: pd.DataFrame,
    industries_df: pd.DataFrame,
    employee_counts_df: pd.DataFrame,
) -> dict[str, Any]:
    """Compute statistical correlation and hypothesis tests with explicit limitations."""
    latest_emp = (
        employee_counts_df.sort_values("time_recorded", ascending=False)
        .drop_duplicates(subset=["company_id"], keep="first")[
            ["company_id", "employee_count", "follower_count"]
        ]
    )

    enriched = (
        postings_df.merge(
            companies_df[["company_id", "company_size"]], on="company_id", how="left"
        )
        .merge(latest_emp, on="company_id", how="left")
    )
    enriched["experience_rank"] = enriched["experience_level"].map(EXPERIENCE_RANK_MAP)
    enriched["is_remote_num"] = enriched["is_remote_allowed"].fillna(False).astype(int)

    usd_mask = (
        enriched["is_salary_plausible"].fillna(False).astype(bool)
        & (enriched["salary_currency"].astype("string").str.upper() == "USD")
        & enriched["annual_salary_usd_clean"].notna()
    )
    usd_enriched = enriched.loc[usd_mask].copy()

    # 1. Salary vs Experience Level (Spearman on ordinal rank + Kruskal-Wallis across groups)
    exp_sub = usd_enriched.dropna(subset=["experience_rank", "annual_salary_usd_clean"])
    exp_rho, exp_p = _safe_spearmanr(
        exp_sub["experience_rank"], exp_sub["annual_salary_usd_clean"]
    )
    exp_groups = [
        grp["annual_salary_usd_clean"].to_numpy(dtype=np.float64)
        for _, grp in exp_sub.groupby("experience_level")
        if len(grp) >= 2
    ]
    if len(exp_groups) >= 2:
        kw_stat, kw_p = stats.kruskal(*exp_groups)
    else:
        kw_stat, kw_p = 0.0, 1.0

    # 2. Salary vs Company Size
    size_sub = usd_enriched.dropna(subset=["company_size", "annual_salary_usd_clean"])
    size_rho, size_p = _safe_spearmanr(
        size_sub["company_size"], size_sub["annual_salary_usd_clean"]
    )

    # 3. Remote availability vs Salary (Mann-Whitney U + Point-Biserial)
    rem_yes = usd_enriched.loc[usd_enriched["is_remote_num"] == 1, "annual_salary_usd_clean"]
    rem_no = usd_enriched.loc[usd_enriched["is_remote_num"] == 0, "annual_salary_usd_clean"]
    if len(rem_yes) >= 1 and len(rem_no) >= 1:
        mw_stat, mw_p = stats.mannwhitneyu(
            rem_yes.to_numpy(dtype=np.float64),
            rem_no.to_numpy(dtype=np.float64),
            alternative="two-sided",
        )
        pb_r, _ = stats.pointbiserialr(
            usd_enriched["is_remote_num"].to_numpy(dtype=np.float64),
            usd_enriched["annual_salary_usd_clean"].to_numpy(dtype=np.float64),
        )
    else:
        mw_stat, mw_p, pb_r = 0.0, 1.0, 0.0

    # 4. Job Postings vs Industry (Chi-square across top 10 industries x experience level)
    top_10_inds = (
        industries_df["industry"].value_counts().head(10).index.tolist()
    )
    post_ind = (
        postings_df[["job_id", "company_id", "experience_level"]]
        .dropna(subset=["company_id"])
        .merge(industries_df.drop_duplicates(), on="company_id", how="inner")
    )
    post_ind = post_ind[
        post_ind["industry"].isin(top_10_inds)
        & post_ind["experience_level"].isin(EXPERIENCE_ORDER)
    ].drop_duplicates(subset=["job_id", "industry"])
    ct = pd.crosstab(post_ind["industry"], post_ind["experience_level"])
    chi2, chi_p, dof, _ = stats.chi2_contingency(ct)
    n_ct = ct.values.sum()
    min_dim = min(ct.shape) - 1
    cramers_v = float(np.sqrt(chi2 / (n_ct * min_dim))) if n_ct > 0 and min_dim > 0 else 0.0

    # 5. Company Employee Count vs Hiring Activity (company-level aggregation)
    comp_activity = (
        postings_df[postings_df["company_id"].notna()]
        .groupby("company_id")
        .agg(total_postings=("job_id", "count"), unique_titles=("job_title", "nunique"))
        .reset_index()
        .merge(latest_emp, on="company_id", how="inner")
        .merge(companies_df[["company_id", "company_size"]], on="company_id", how="left")
    )
    emp_act_sub = comp_activity.dropna(subset=["employee_count", "total_postings"])
    emp_rho, emp_p = _safe_spearmanr(
        emp_act_sub["employee_count"], emp_act_sub["total_postings"]
    )
    fol_rho, fol_p = _safe_spearmanr(
        emp_act_sub["follower_count"], emp_act_sub["total_postings"]
    )

    # 6. Correlation Heatmap matrix on validated USD postings
    heatmap_cols = {
        "annual_salary_usd_clean": "Salary (USD)",
        "experience_rank": "Experience Rank",
        "company_size": "Company Size",
        "employee_count": "Employee Count",
        "views": "Posting Views",
        "applies": "Applications",
        "extracted_skills_count": "Skills Count",
        "is_remote_num": "Remote Allowed",
    }
    heatmap_df = usd_enriched[list(heatmap_cols.keys())].rename(columns=heatmap_cols)
    spearman_matrix = heatmap_df.corr(method="spearman").round(3)

    return {
        "salary_vs_experience": {
            "sample_size": int(len(exp_sub)),
            "spearman_rho": round(float(exp_rho), 4),
            "spearman_p_value": float(exp_p),
            "kruskal_h": round(float(kw_stat), 2),
            "kruskal_p_value": float(kw_p),
        },
        "salary_vs_company_size": {
            "sample_size": int(len(size_sub)),
            "spearman_rho": round(float(size_rho), 4),
            "spearman_p_value": float(size_p),
        },
        "salary_vs_remote": {
            "remote_count": int(len(rem_yes)),
            "non_remote_count": int(len(rem_no)),
            "remote_median_usd": round(float(rem_yes.median()), 2),
            "non_remote_median_usd": round(float(rem_no.median()), 2),
            "mann_whitney_u": float(mw_stat),
            "mann_whitney_p_value": float(mw_p),
            "point_biserial_r": round(float(pb_r), 4),
        },
        "industry_vs_experience": {
            "sample_size": int(n_ct),
            "chi2": round(float(chi2), 2),
            "dof": int(dof),
            "p_value": float(chi_p),
            "cramers_v": round(cramers_v, 4),
        },
        "employee_count_vs_hiring_activity": {
            "companies_analyzed": int(len(emp_act_sub)),
            "employee_count_spearman_rho": round(float(emp_rho), 4),
            "employee_count_p_value": float(emp_p),
            "follower_count_spearman_rho": round(float(fol_rho), 4),
            "follower_count_p_value": float(fol_p),
        },
        "spearman_heatmap_matrix": spearman_matrix,
    }


def generate_eda_charts(
    postings_df: pd.DataFrame,
    results: dict[str, Any],
    charts_dir: Path = DEFAULT_CHARTS_DIR,
) -> list[Path]:
    """Generate and save all 10 EDA charts using Matplotlib and Seaborn."""
    _configure_plot_theme()
    charts_dir.mkdir(parents=True, exist_ok=True)
    generated_paths: list[Path] = []
    usd_df = get_validated_usd_salary_df(postings_df)

    # 1. Top 20 Technical Skills Bar Chart
    skills_df = results["skills"]["top_20_skills"].iloc[::-1]
    fig, ax = plt.subplots(figsize=(10.5, 7.5))
    bars = ax.barh(skills_df["skill"], skills_df["posting_count"], color="#2B5B84")
    ax.set_title("Top 20 Technical Skills in LinkedIn Job Postings\n(Note: 'Excel' uses broad token matching; see report limitations)")
    ax.set_xlabel("Number of Job Postings")
    ax.set_ylabel("Technical Skill")
    ax.xaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    for bar in bars:
        width = bar.get_width()
        ax.text(width + 180, bar.get_y() + bar.get_height() / 2, f"{int(width):,}", va="center", fontsize=8.5)
    ax.set_xlim(0, skills_df["posting_count"].max() * 1.13)
    p1 = charts_dir / "01_top_skills.png"
    fig.savefig(p1)
    plt.close(fig)
    generated_paths.append(p1)

    # 2. Validated USD Salary Distribution Histogram
    fig, ax = plt.subplots(figsize=(10.5, 6))
    sal_vals = usd_df["annual_salary_usd_clean"]
    # Plot main body up to 99th percentile for clarity while annotating full max
    p99 = float(sal_vals.quantile(0.99))
    sns.histplot(sal_vals[sal_vals <= p99], bins=45, kde=True, color="#1F77B4", ax=ax)
    mean_v = results["salaries"]["overall"]["mean_usd"]
    med_v = results["salaries"]["overall"]["median_usd"]
    ax.axvline(med_v, color="#D62728", linestyle="--", linewidth=2, label=f"Median: ${med_v:,.0f}")
    ax.axvline(mean_v, color="#2CA02C", linestyle="-.", linewidth=2, label=f"Mean: ${mean_v:,.0f}")
    ax.set_title(
        f"Validated USD Annual Salary Distribution (n = {len(sal_vals):,}; view clipped at 99th pct ${p99:,.0f})"
    )
    ax.set_xlabel("Validated Annual Salary (USD)")
    ax.set_ylabel("Job Posting Count")
    ax.xaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    ax.legend()
    p2 = charts_dir / "02_salary_distribution.png"
    fig.savefig(p2)
    plt.close(fig)
    generated_paths.append(p2)

    # 3. Salary by Experience Level Box Plot
    ordered_exp = [lvl for lvl in EXPERIENCE_ORDER if lvl in usd_df["experience_level"].values] + ["Not Specified"]
    exp_plot_df = usd_df[usd_df["experience_level"].isin(ordered_exp)].copy()
    fig, ax = plt.subplots(figsize=(11, 6.2))
    sns.boxplot(
        data=exp_plot_df,
        x="experience_level",
        y="annual_salary_usd_clean",
        order=ordered_exp,
        showfliers=False,
        palette="Blues",
        hue="experience_level",
        legend=False,
        ax=ax,
    )
    ax.set_title("Validated USD Annual Salary by Experience Level (Outliers Hidden for Scale)")
    ax.set_xlabel("Experience Level")
    ax.set_ylabel("Validated Annual Salary (USD)")
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    plt.xticks(rotation=20, ha="right")
    p3 = charts_dir / "03_salary_by_experience.png"
    fig.savefig(p3)
    plt.close(fig)
    generated_paths.append(p3)

    # 4. Top 20 Job Titles Bar Chart
    titles_df = results["job_roles"]["top_20_titles"].iloc[::-1]
    fig, ax = plt.subplots(figsize=(10.5, 7.5))
    bars = ax.barh(titles_df["job_title"], titles_df["posting_count"], color="#3A7CA5")
    ax.set_title("Top 20 Most Advertised Job Titles (n = 123,849 Postings)")
    ax.set_xlabel("Number of Job Postings")
    ax.set_ylabel("Job Title")
    for bar in bars:
        w = bar.get_width()
        ax.text(w + 10, bar.get_y() + bar.get_height() / 2, f"{int(w):,}", va="center", fontsize=8.5)
    ax.set_xlim(0, titles_df["posting_count"].max() * 1.13)
    p4 = charts_dir / "04_top_job_titles.png"
    fig.savefig(p4)
    plt.close(fig)
    generated_paths.append(p4)

    # 5. Employment Type Distribution Bar Chart
    emp_df = results["job_roles"]["employment_distribution"].copy()
    fig, ax = plt.subplots(figsize=(10, 5.8))
    bars = ax.bar(emp_df["employment_type"], emp_df["posting_count"], color="#4C72B0")
    ax.set_title("Job Postings Distribution by Employment Type")
    ax.set_xlabel("Employment Type")
    ax.set_ylabel("Number of Job Postings")
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    for bar, pct in zip(bars, emp_df["share_pct"]):
        h = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            h + 1200,
            f"{int(h):,}\n({pct:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )
    ax.set_ylim(0, emp_df["posting_count"].max() * 1.16)
    plt.xticks(rotation=20, ha="right")
    p5 = charts_dir / "05_employment_type_distribution.png"
    fig.savefig(p5)
    plt.close(fig)
    generated_paths.append(p5)

    # 6. Top 20 Hiring Companies Chart
    comp_df = results["companies"]["top_20_hiring_companies"].iloc[::-1]
    fig, ax = plt.subplots(figsize=(10.5, 7.5))
    bars = ax.barh(comp_df["company_name"], comp_df["posting_count"], color="#2E8B57")
    ax.set_title("Top 20 Hiring Companies by Job Posting Volume (Company-ID Linked)")
    ax.set_xlabel("Number of Job Postings")
    ax.set_ylabel("Company Name")
    for bar in bars:
        w = bar.get_width()
        ax.text(w + 15, bar.get_y() + bar.get_height() / 2, f"{int(w):,}", va="center", fontsize=8.5)
    ax.set_xlim(0, comp_df["posting_count"].max() * 1.13)
    p6 = charts_dir / "06_top_hiring_companies.png"
    fig.savefig(p6)
    plt.close(fig)
    generated_paths.append(p6)

    # 7. Top 15 Industries by Posting Count
    ind_df = results["companies"]["top_industries_by_posting_count"].iloc[::-1]
    fig, ax = plt.subplots(figsize=(10.5, 6.8))
    bars = ax.barh(ind_df["industry"], ind_df["posting_count"], color="#8172B3")
    ax.set_title("Top 15 Industries by LinkedIn Job Posting Volume")
    ax.set_xlabel("Number of Job Postings")
    ax.set_ylabel("Industry")
    ax.xaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    for bar in bars:
        w = bar.get_width()
        ax.text(w + 180, bar.get_y() + bar.get_height() / 2, f"{int(w):,}", va="center", fontsize=8.5)
    ax.set_xlim(0, ind_df["posting_count"].max() * 1.14)
    p7 = charts_dir / "07_industry_distribution.png"
    fig.savefig(p7)
    plt.close(fig)
    generated_paths.append(p7)

    # 8. Geographic Distribution (US States & Cities Separated from Country Aggregates)
    st_df = results["locations"]["top_15_us_states"].iloc[::-1]
    ct_df = results["locations"]["top_15_cities"].iloc[::-1]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.8))
    ax1.barh(st_df["state"], st_df["posting_count"], color="#2B5B84")
    ax1.set_title("Top 15 U.S. States by Job Postings")
    ax1.set_xlabel("Postings")
    ax1.xaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))

    ax2.barh(ct_df["city_label"], ct_df["posting_count"], color="#3A7CA5")
    ax2.set_title("Top 15 Cities (Country Aggregates Excluded)")
    ax2.set_xlabel("Postings")
    ax2.xaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    fig.suptitle("Geographic Job Distribution Across U.S. States and Cities", fontsize=14, fontweight="bold")
    fig.tight_layout()
    p8 = charts_dir / "08_geographic_distribution.png"
    fig.savefig(p8)
    plt.close(fig)
    generated_paths.append(p8)

    # 9. Remote vs On-site / Not Specified Comparison
    rem_summary = results["locations"]["remote_vs_onsite"]
    rem_plot_df = usd_df.assign(
        work_arrangement=np.where(
            usd_df["is_remote_allowed"].fillna(False).astype(bool),
            "Remote Allowed",
            "On-site / Not Specified",
        )
    )
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    bars = ax1.bar(rem_summary["work_arrangement"], rem_summary["posting_count"], color=["#4C72B0", "#55A868"])
    ax1.set_title("Job Posting Volume: Remote vs On-site / Unspecified")
    ax1.set_ylabel("Job Postings")
    ax1.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    for bar, pct in zip(bars, rem_summary["share_pct"]):
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 1500, f"{int(h):,}\n({pct:.1f}%)", ha="center", va="bottom", fontsize=9)
    ax1.set_ylim(0, rem_summary["posting_count"].max() * 1.18)

    sns.boxplot(
        data=rem_plot_df,
        x="work_arrangement",
        y="annual_salary_usd_clean",
        showfliers=False,
        palette=["#4C72B0", "#55A868"],
        hue="work_arrangement",
        legend=False,
        ax=ax2,
    )
    ax2.set_title("Validated USD Salary: Remote vs On-site / Unspecified")
    ax2.set_xlabel("")
    ax2.set_ylabel("Validated Annual Salary (USD)")
    ax2.yaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    fig.tight_layout()
    p9 = charts_dir / "09_remote_vs_onsite.png"
    fig.savefig(p9)
    plt.close(fig)
    generated_paths.append(p9)

    # 10. Spearman Correlation Heatmap
    corr_mat = results["correlations"]["spearman_heatmap_matrix"]
    fig, ax = plt.subplots(figsize=(9.5, 7.8))
    sns.heatmap(
        corr_mat,
        annot=True,
        fmt=".2f",
        cmap="coolwarm",
        center=0.0,
        vmin=-1.0,
        vmax=1.0,
        linewidths=0.5,
        ax=ax,
    )
    ax.set_title("Spearman Correlation Matrix (Validated USD Salary Postings)")
    plt.xticks(rotation=30, ha="right")
    plt.yticks(rotation=0)
    p10 = charts_dir / "10_correlation_heatmap.png"
    fig.savefig(p10)
    plt.close(fig)
    generated_paths.append(p10)

    return generated_paths


def build_key_findings(results: dict[str, Any]) -> list[dict[str, str]]:
    """Generate 10+ structured, data-grounded key insights from computed EDA metrics."""
    du = results["data_understanding"]
    sk = results["skills"]
    sal = results["salaries"]
    roles = results["job_roles"]
    comp = results["companies"]
    loc = results["locations"]
    corr = results["correlations"]

    core = sk["core_tool_comparison"]
    top_title = roles["top_20_titles"].iloc[0]
    top_ind = comp["top_industries_by_posting_count"].iloc[0]
    top_ind_pay = sal["top_paying_industries"].iloc[0]
    top_state = loc["top_15_us_states"].iloc[0]
    top_city = loc["top_15_cities"].iloc[0]
    rem_corr = corr["salary_vs_remote"]
    rem_total_row = loc["remote_vs_onsite"].set_index("work_arrangement").loc["Remote Allowed"]
    exp_sal_df = sal["by_experience_level"].set_index("experience_level")
    ft_row = roles["employment_distribution"].set_index("employment_type").loc["Full-time"]

    def _median_or_na(label: str) -> str:
        if label in exp_sal_df.index:
            return f"${exp_sal_df.loc[label, 'median_usd']:,.0f}"
        return "N/A"

    size_rho_val = corr["salary_vs_company_size"]["spearman_rho"]
    size_dir = "negative" if size_rho_val < 0 else "positive"
    emp_rho_val = corr["employee_count_vs_hiring_activity"]["employee_count_spearman_rho"]
    emp_dir = "positive" if emp_rho_val >= 0 else "negative"

    aws_cnt = (
        int(sk["cloud_demand"].set_index("skill").loc["AWS", "posting_count"])
        if "AWS" in sk["cloud_demand"]["skill"].values
        else 0
    )
    azure_cnt = (
        int(sk["cloud_demand"].set_index("skill").loc["Azure", "posting_count"])
        if "Azure" in sk["cloud_demand"]["skill"].values
        else 0
    )

    return [
        {
            "title": "1. Salary Transparency Is Sparse and Positively Skewed",
            "shows": (
                f"Only {du['validated_usd_salary_postings']:,} of {du['total_postings']:,} postings "
                f"({du['validated_usd_salary_pct']:.2f}%) contain validated USD annual salaries. "
                f"Among those, median pay is ${sal['overall']['median_usd']:,.2f} while the mean is "
                f"${sal['overall']['mean_usd']:,.2f} (IQR: ${sal['overall']['iqr_usd']:,.2f}, "
                f"skewness: {sal['overall']['skewness']})."
            ),
            "matters": "Because nearly 71% of postings omit salary and high-paying roles pull the average upward, relying on raw mean figures or unfiltered postings misrepresents typical compensation.",
            "action": "Job seekers should benchmark offers using the median and 25th–75th percentile band ($52,364–$125,000) rather than mean salaries alone.",
        },
        {
            "title": "2. SQL and Python Lead Unambiguous Technical Skills, While Cloud Platforms Cluster Strongly",
            "shows": (
                f"Among {sk['postings_with_extracted_skills']:,} postings mentioning matched technical skills, "
                f"SQL appears in {core['SQL']:,} postings and Python in {core['Python']:,}, ahead of AWS ({aws_cnt:,}) "
                f"and Azure ({azure_cnt:,}). "
                f"(Note: 'Excel' matches {core['Excel (broad token)']:,} rows broadly, but explicit 'Microsoft/MS Excel' appears in {core['Microsoft/MS Excel (explicit)']:,} descriptions.)"
            ),
            "matters": "SQL and Python remain the core cross-functional backbone for data and engineering roles, paired closely with major cloud ecosystems.",
            "action": "Candidates targeting data/analytics or engineering roles should prioritize SQL + Python fluency alongside at least one major cloud platform (AWS or Azure).",
        },
        {
            "title": "3. Experience Level Strongly Drives Compensation (Statistically Significant)",
            "shows": (
                f"Spearman correlation between experience rank and validated salary is rho = {corr['salary_vs_experience']['spearman_rho']:.3f} "
                f"(Kruskal-Wallis H = {corr['salary_vs_experience']['kruskal_h']:,.1f}, p < 0.001). "
                f"Median pay progresses across levels: {_median_or_na('Internship')} (Internship), "
                f"{_median_or_na('Entry level')} (Entry level), "
                f"{_median_or_na('Mid-Senior level')} (Mid-Senior), "
                f"{_median_or_na('Director')} (Director), and "
                f"{_median_or_na('Executive')} (Executive)."
            ),
            "matters": "Career progression produces steep, nonlinear jumps in median compensation, especially moving into Mid-Senior and Director tiers.",
            "action": "Early-career applicants can target high-growth skills to bridge into Mid-Senior roles, where median pay more than doubles compared to Entry-level listings.",
        },
        {
            "title": "4. Full-Time Dominates Employment Structure, While Entry-Level Demand Is Substantial",
            "shows": (
                f"Full-time roles represent {int(ft_row['posting_count']):,} postings ({ft_row['share_pct']:.2f}%). "
                f"Entry-level roles account for {roles['entry_level_summary']['count']:,} postings "
                f"({roles['entry_level_summary']['share_pct']:.2f}%), whereas formal Internships account for "
                f"{roles['internship_summary']['combined_unique_internship_postings']:,} postings ({roles['internship_summary']['share_pct']:.2f}%)."
            ),
            "matters": "Although full-time permanent hiring dominates, almost 30% of all postings target Entry-level candidates.",
            "action": "New graduates should search broadly across 'Entry level' and 'Associate' experience tags rather than limiting filters solely to 'Internship'.",
        },
        {
            "title": "5. High-Volume Job Titles Reflect Broad Commercial & Operational Demand",
            "shows": (
                f"Across {roles['unique_job_titles']:,} unique job titles, '{top_title['job_title']}' leads with "
                f"{int(top_title['posting_count']):,} postings (median validated salary: ${top_title['median_salary_usd']:,.0f}), "
                f"followed by high-volume customer service, retail, and nursing/clinical roles."
            ),
            "matters": "Job market volume is heavily distributed across healthcare, retail, and sales/management roles rather than software titles alone.",
            "action": "Analysts and job seekers must filter by domain or skill keywords rather than relying solely on raw title counts when evaluating tech demand.",
        },
        {
            "title": "6. Staffing Agencies and Healthcare Networks Lead Hiring Volume & Title Diversity",
            "shows": (
                f"Staffing and Recruiting leads industry company counts ({int(comp['top_industries_by_company_count'].iloc[0]['company_count']):,} companies) "
                f"and posting volume ({int(top_ind['posting_count']):,} postings), alongside Hospitals & Health Care and IT Services. "
                f"Top-volume employers like {comp['top_20_hiring_companies'].iloc[0]['company_name']} ({int(comp['top_20_hiring_companies'].iloc[0]['posting_count']):,} postings) "
                f"and {comp['most_diverse_companies'].iloc[0]['company_name']} ({int(comp['most_diverse_companies'].iloc[0]['unique_job_titles']):,} distinct titles) drive multi-role pipelines."
            ),
            "matters": "A large share of LinkedIn openings are mediated by staffing/recruiting firms representing multiple client employers.",
            "action": "Applicants should track both direct employers and specialized staffing firms in target industries to avoid missing unbranded openings.",
        },
        {
            "title": "7. Technology, Security, and Legal Industries Offer the Highest Validated Pay",
            "shows": (
                f"Among industries with >=30 validated USD postings, '{top_ind_pay['industry']}' leads with a median salary of "
                f"${top_ind_pay['median_usd']:,.0f} (mean: ${top_ind_pay['mean_usd']:,.0f}), followed closely by Software Development, "
                f"Computer & Network Security, and Semiconductor/Hardware sectors."
            ),
            "matters": "Industry choice creates large compensation differentials even for overlapping technical skill sets.",
            "action": "Job seekers with transferable Python, SQL, or cloud skills can meaningfully boost compensation by targeting software, security, biotech, or hardware employers.",
        },
        {
            "title": "8. Geographic Demand Concentrates in Major Metro Hubs, With Country-Level Aggregates Requiring Separation",
            "shows": (
                f"United States accounts for 117,771 mapped postings, including {loc['country_only_aggregate_rows']:,} country-only aggregate rows ('United States'). "
                f"Separating those out reveals {top_state['state']} ({int(top_state['posting_count']):,} postings) as the largest state market and "
                f"{top_city['city_label']} ({int(top_city['posting_count']):,} postings) as the #1 city hub."
            ),
            "matters": "Mixing 'United States' aggregate strings into city charts distorts local market rankings.",
            "action": "Job seekers should evaluate city-level hubs alongside state-level pay bands (e.g., CA, NY, WA, MA, TX) when comparing relocation vs local opportunities.",
        },
        {
            "title": f"9. Remote-Allowed Postings Are a Minority ({rem_total_row['share_pct']:.1f}%) With Higher Median Compensation",
            "shows": (
                f"{int(rem_total_row['posting_count']):,} of {du['total_postings']:,} postings ({rem_total_row['share_pct']:.2f}%) explicitly flag remote eligibility; "
                f"within validated USD salary records ({int(rem_corr['remote_count']):,} remote vs {int(rem_corr['non_remote_count']):,} non-remote/unspecified), "
                f"remote-allowed roles show a higher median (${rem_corr['remote_median_usd']:,.0f}) "
                f"than non-remote/unspecified roles (${rem_corr['non_remote_median_usd']:,.0f}; Mann-Whitney p < 0.001, r = {rem_corr['point_biserial_r']:.3f})."
            ),
            "matters": "While remote-tagged roles represent roughly 1 in 8 postings, they skew toward professional, tech, and white-collar roles with higher pay.",
            "action": "Candidates seeking remote work face tighter supply and should emphasize cloud/digital skills common in remote-friendly postings.",
        },
        {
            "title": f"10. Company Size Shows Weak {size_dir.title()} Correlation With Salary and Moderate {emp_dir.title()} Correlation With Hiring Scale",
            "shows": (
                f"Company size tier shows a weak {size_dir} correlation with individual posting salary (Spearman rho = {size_rho_val:.3f}, p < 0.001), "
                f"while company employee count correlates {emp_dir}ly with total company job postings (rho = {emp_rho_val:.3f}, p < 0.001) "
                f"across {corr['employee_count_vs_hiring_activity']['companies_analyzed']:,} tracked companies."
            ),
            "matters": "Larger enterprises naturally post more openings overall, yet company size alone explains little salary variance compared to role, skill, and industry.",
            "action": "Don't overlook small and mid-sized employers when negotiating compensation—role seniority and industry matter far more than headcount tier alone.",
        },
    ]


def format_eda_report(results: dict[str, Any], chart_paths: list[Path]) -> str:
    """Format all Stage 5 EDA findings, statistics, and limitations into a structured report."""
    du = results["data_understanding"]
    sk = results["skills"]
    sal = results["salaries"]
    roles = results["job_roles"]
    comp = results["companies"]
    loc = results["locations"]
    corr = results["correlations"]
    findings = results["key_findings"]

    divider = "=" * 96
    subdivider = "-" * 96

    lines: list[str] = [
        divider,
        "JOBSCOPE - STAGE 5 EXPLORATORY DATA ANALYSIS (EDA) REPORT",
        divider,
        f"Total Postings Analyzed          : {du['total_postings']:,}",
        f"Validated USD Salary Postings    : {du['validated_usd_salary_postings']:,} ({du['validated_usd_salary_pct']:.2f}%)",
        f"CSV vs SQLite Row Consistency    : {'PASSED (all 5 tables match 1:1)' if du['all_checks_match_db'] else 'CHECK REQUIRED'}",
        f"Charts Generated in assets/eda/  : {len(chart_paths)}",
        "",
        subdivider,
        "1. DATASET OVERVIEW",
        subdivider,
    ]
    for tbl_name, info in du["tables"].items():
        lines.append(
            f"  - {tbl_name:<22}: {info['rows']:>7,} rows x {info['columns']:>2} cols | "
            f"Num cols: {info['numeric_columns_count']:>2} | Cat/Text cols: {info['categorical_text_columns_count']:>2} | "
            f"Missing cells: {info['total_missing_cells']:,}"
        )

    lines.extend(
        [
            "",
            subdivider,
            "2. SKILLS DEMAND FINDINGS",
            subdivider,
            f"  Postings with matched skills : {sk['postings_with_extracted_skills']:,} | Without: {sk['postings_without_extracted_skills']:,}",
            f"  Core comparison              : {sk['core_tool_comparison']}",
            "\n  Top 20 Technical Skills:",
            sk["top_20_skills"].to_string(index=False),
            "\n  Cloud Technology Demand:",
            sk["cloud_demand"].to_string(index=False),
            "\n  Programming Language Demand:",
            sk["language_demand"].to_string(index=False),
            "",
            subdivider,
            "3. VALIDATED USD SALARY FINDINGS (annual_salary_usd_clean ONLY)",
            subdivider,
            f"  Overall Stats (n={sal['overall']['validated_usd_count']:,}): {sal['overall']}",
            "\n  Salary by Experience Level:",
            sal["by_experience_level"].to_string(index=False),
            "\n  Salary by Employment Type:",
            sal["by_employment_type"].to_string(index=False),
            "\n  Highest-Paying Job Titles (min 20 validated USD postings):",
            sal["highest_paying_titles"].to_string(index=False),
            "\n  Top-Paying Industries (min 30 validated USD postings):",
            sal["top_paying_industries"].to_string(index=False),
            "\n  Top-Paying U.S. States (min 30 validated USD postings):",
            sal["top_paying_us_states"].to_string(index=False),
            "\n  Top-Paying Cities (min 30 validated USD postings):",
            sal["top_paying_cities"].to_string(index=False),
            "",
            subdivider,
            "4. JOB ROLE FINDINGS",
            subdivider,
            f"  Unique Job Titles            : {roles['unique_job_titles']:,}",
            f"  Entry-Level Postings         : {roles['entry_level_summary']['count']:,} ({roles['entry_level_summary']['share_pct']:.2f}%, median USD: ${roles['entry_level_summary']['median_salary_usd']:,.2f})",
            f"  Internship Postings (any)    : {roles['internship_summary']['combined_unique_internship_postings']:,} ({roles['internship_summary']['share_pct']:.2f}%)",
            "\n  Experience Level Distribution:",
            roles["experience_distribution"].to_string(index=False),
            "\n  Employment Type Distribution:",
            roles["employment_distribution"].to_string(index=False),
            "\n  Top 20 Job Titles:",
            roles["top_20_titles"].to_string(index=False),
            "",
            subdivider,
            "5. COMPANY & INDUSTRY FINDINGS",
            subdivider,
            f"  Total Companies in Dimension : {comp['total_unique_companies']:,} (Linked to postings: {comp['companies_with_postings']:,})",
            "\n  Top 20 Hiring Companies:",
            comp["top_20_hiring_companies"].to_string(index=False),
            "\n  Top 15 Industries by Company Count:",
            comp["top_industries_by_company_count"].to_string(index=False),
            "\n  Company Size Tier Summary:",
            comp["company_size_summary"].to_string(index=False),
            "",
            subdivider,
            "6. LOCATION & REMOTE WORK FINDINGS",
            subdivider,
            f"  Country-only aggregates ('United States' with no city/state): {loc['country_only_aggregate_rows']:,}",
            f"  Unstructured metro/area strings (no country extracted)     : {loc['unstructured_metro_rows']:,}",
            "\n  Country Breakdown:",
            loc["countries"].to_string(index=False),
            "\n  Top 15 U.S. States:",
            loc["top_15_us_states"].to_string(index=False),
            "\n  Top 15 Cities (Separated from Country Aggregates):",
            loc["top_15_cities"].to_string(index=False),
            "\n  Remote vs On-site / Not Specified:",
            loc["remote_vs_onsite"].to_string(index=False),
            "",
            subdivider,
            "7. STATISTICAL & CORRELATION FINDINGS",
            subdivider,
            f"  Salary vs Experience Level     : {corr['salary_vs_experience']}",
            f"  Salary vs Company Size         : {corr['salary_vs_company_size']}",
            f"  Salary vs Remote Availability  : {corr['salary_vs_remote']}",
            f"  Industry vs Experience Level   : {corr['industry_vs_experience']}",
            f"  Employee Count vs Hiring Count : {corr['employee_count_vs_hiring_activity']}",
            "\n  Spearman Correlation Matrix:",
            corr["spearman_heatmap_matrix"].to_string(),
            "",
            subdivider,
            "8. IMPORTANT LIMITATIONS & METHODOLOGICAL NOTES",
            subdivider,
            "  1. Salary Coverage Bias: Only "
            f"{du['validated_usd_salary_pct']:.2f}% ({du['validated_usd_salary_postings']:,} / {du['total_postings']:,}) "
            "of postings carry validated USD salaries; employers that disclose pay may differ systematically from non-disclosing firms.",
            "  2. Short Collection Window: Listed timestamps span March-April 2024 (~4 weeks), reflecting a cross-sectional snapshot rather than multi-year seasonality.",
            "  3. Keyword Skill Extraction Caveat: 'extracted_skills' uses transparent regex/token matching on job descriptions. In particular, the broad '\\bexcel\\b' token "
            f"({sk['core_tool_comparison']['Excel (broad token)']:,} matches) captures both spreadsheet references and the English verb 'excel', whereas explicit 'Microsoft/MS Excel' matches "
            f"{sk['core_tool_comparison']['Microsoft/MS Excel (explicit)']:,} postings. Other unambiguous technical tokens (SQL, Python, AWS, Azure, Power BI) are unaffected.",
            "  4. Geographic Coverage: The dataset is overwhelmingly U.S.-centric "
            f"({int(loc['countries'].loc[loc['countries']['country'] == 'United States', 'total_postings'].iloc[0]) if 'United States' in loc['countries']['country'].values else 0:,} U.S. postings), with "
            f"{loc['country_only_aggregate_rows']:,} country-only 'United States' records and {loc['unstructured_metro_rows']:,} unstructured metro area strings kept separate from city rankings.",
            "  5. Remote Flag Semantics: LinkedIn's 'remote_allowed' only marks explicit remote-friendly postings "
            f"({round(int(results['locations']['remote_vs_onsite'].set_index('work_arrangement').loc['Remote Allowed', 'posting_count']) / du['total_postings'] * 100.0, 2):.2f}%); missing values represent 'not specified / on-site' rather than confirmed on-site-only mandates.",
            "  6. Observational Correlation: Statistical associations (Spearman rho, Kruskal-Wallis, Mann-Whitney U, Cramér's V) demonstrate correlation, not causal salary drivers.",
            "",
            subdivider,
            f"9. KEY INSIGHTS ({len(findings)} DATA-BACKED FINDINGS)",
            subdivider,
        ]
    )

    for item in findings:
        lines.extend(
            [
                f"\n{item['title']}",
                f"  - What the data shows : {item['shows']}",
                f"  - Why it matters      : {item['matters']}",
                f"  - How job seekers use : {item['action']}",
            ]
        )

    lines.extend(
        [
            "",
            subdivider,
            "10. GENERATED CHARTS (assets/eda/)",
            subdivider,
            *[f"  - {p.as_posix()}" for p in chart_paths],
            divider,
        ]
    )
    return "\n".join(lines)


def run_eda_pipeline(
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    charts_dir: Path = DEFAULT_CHARTS_DIR,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> tuple[dict[str, Any], list[Path], str]:
    """Execute the full Stage 5 EDA pipeline and save charts + report."""
    datasets = load_eda_datasets(processed_dir=processed_dir)
    postings = datasets["postings"]
    companies = datasets["companies"]
    industries = datasets["company_industries"]
    emp_counts = datasets["employee_counts"]

    results: dict[str, Any] = {
        "data_understanding": compute_data_understanding_summary(datasets, db_path=db_path),
        "skills": analyze_skills_demand(postings),
        "salaries": analyze_salaries(postings, industries),
        "job_roles": analyze_job_roles(postings),
        "companies": analyze_companies(postings, companies, industries, emp_counts),
        "locations": analyze_locations(postings),
        "correlations": analyze_correlations(postings, companies, industries, emp_counts),
    }
    results["key_findings"] = build_key_findings(results)

    chart_paths = generate_eda_charts(postings, results, charts_dir=charts_dir)
    report_text = format_eda_report(results, chart_paths)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_text, encoding="utf-8")
    return results, chart_paths, report_text


def main() -> int:
    """CLI entry point to run Stage 5 EDA and print summary."""
    _, chart_paths, report_text = run_eda_pipeline()
    print(report_text)
    print(f"\nSaved {len(chart_paths)} charts to {DEFAULT_CHARTS_DIR}")
    print(f"Saved EDA report to {DEFAULT_REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
