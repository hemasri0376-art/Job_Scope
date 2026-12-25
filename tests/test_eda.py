"""Unit and validation tests for Stage 5 JobScope Exploratory Data Analysis."""

from pathlib import Path
import tempfile

import pandas as pd

from src.eda import (
    analyze_companies,
    analyze_correlations,
    analyze_job_roles,
    analyze_locations,
    analyze_salaries,
    analyze_skills_demand,
    build_key_findings,
    compute_data_understanding_summary,
    generate_eda_charts,
    get_validated_usd_salary_df,
)


def _sample_eda_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Create a small in-memory fixture covering edge cases (no disk side effects)."""
    postings = pd.DataFrame(
        [
            {
                "job_id": 1,
                "company_id": 10,
                "company_name": "Alpha Tech",
                "job_title": "Data Analyst",
                "job_description": "Requires SQL, Python, AWS, and Microsoft Excel.",
                "experience_level": "Entry level",
                "employment_type": "Full-time",
                "salary_currency": "USD",
                "is_salary_plausible": True,
                "annual_salary_usd_clean": 75000.0,
                "extracted_skills": "AWS, Excel, Python, SQL",
                "extracted_skills_count": 4,
                "is_remote_allowed": True,
                "location": "Austin, TX",
                "city": "Austin",
                "state": "TX",
                "country": "United States",
                "views": 20,
                "applies": 5,
            },
            {
                "job_id": 2,
                "company_id": 10,
                "company_name": "Alpha Tech",
                "job_title": "Senior Engineer",
                "job_description": "Python and AWS cloud infrastructure.",
                "experience_level": "Mid-Senior level",
                "employment_type": "Full-time",
                "salary_currency": "USD",
                "is_salary_plausible": True,
                "annual_salary_usd_clean": 140000.0,
                "extracted_skills": "AWS, Python",
                "extracted_skills_count": 2,
                "is_remote_allowed": pd.NA,
                "location": "New York, NY",
                "city": "New York",
                "state": "NY",
                "country": "United States",
                "views": 35,
                "applies": 8,
            },
            {
                "job_id": 3,
                "company_id": 20,
                "company_name": "Euro Corp",
                "job_title": "Data Intern",
                "job_description": "Excel skills helpful.",
                "experience_level": "Internship",
                "employment_type": "Internship",
                "salary_currency": "EUR",  # Non-USD must be excluded
                "is_salary_plausible": True,
                "annual_salary_usd_clean": pd.NA,
                "extracted_skills": "Excel",
                "extracted_skills_count": 1,
                "is_remote_allowed": pd.NA,
                "location": "United States",  # Country-only aggregate
                "city": pd.NA,
                "state": pd.NA,
                "country": "United States",
                "views": 12,
                "applies": 2,
            },
            {
                "job_id": 4,
                "company_id": 20,
                "company_name": "Euro Corp",
                "job_title": "Director of Data",
                "job_description": pd.NA,  # Missing description & skills
                "experience_level": "Director",
                "employment_type": "Full-time",
                "salary_currency": "USD",
                "is_salary_plausible": False,  # Implausible must be excluded
                "annual_salary_usd_clean": pd.NA,
                "extracted_skills": pd.NA,
                "extracted_skills_count": 0,
                "is_remote_allowed": True,
                "location": "Austin, TX",
                "city": "Austin",
                "state": "TX",
                "country": "United States",
                "views": 50,
                "applies": 1,
            },
            {
                "job_id": 5,
                "company_id": 30,
                "company_name": "Exec Holdings",
                "job_title": "VP Analytics",
                "job_description": "Executive leadership.",
                "experience_level": "Executive",
                "employment_type": "Full-time",
                "salary_currency": "USD",
                "is_salary_plausible": True,
                "annual_salary_usd_clean": 220000.0,
                "extracted_skills": "SQL",
                "extracted_skills_count": 1,
                "is_remote_allowed": pd.NA,
                "location": "Austin, TX",
                "city": "Austin",
                "state": "TX",
                "country": "United States",
                "views": 40,
                "applies": 3,
            },
            {
                "job_id": 6,
                "company_id": 30,
                "company_name": "Exec Holdings",
                "job_title": "Intern Analyst",
                "job_description": "Microsoft Excel reporting.",
                "experience_level": "Internship",
                "employment_type": "Internship",
                "salary_currency": "USD",
                "is_salary_plausible": True,
                "annual_salary_usd_clean": 45000.0,
                "extracted_skills": "Excel",
                "extracted_skills_count": 1,
                "is_remote_allowed": pd.NA,
                "location": "Chicago, IL",
                "city": "Chicago",
                "state": "IL",
                "country": "United States",
                "views": 15,
                "applies": 4,
            },
        ]
    )
    companies = pd.DataFrame(
        [
            {"company_id": 10, "company_name": "Alpha Tech", "company_size": 4.0},
            {"company_id": 20, "company_name": "Euro Corp", "company_size": 6.0},
            {"company_id": 30, "company_name": "Exec Holdings", "company_size": 7.0},
        ]
    )
    industries = pd.DataFrame(
        [
            {"company_id": 10, "industry": "Software Development"},
            {"company_id": 20, "industry": "IT Services"},
            {"company_id": 30, "industry": "Financial Services"},
        ]
    )
    emp_counts = pd.DataFrame(
        [
            {"company_id": 10, "employee_count": 200, "follower_count": 2000, "time_recorded": 1712346173},
            {"company_id": 20, "employee_count": 1500, "follower_count": 12000, "time_recorded": 1712346173},
            {"company_id": 30, "employee_count": 10000, "follower_count": 80000, "time_recorded": 1712346173},
        ]
    )
    return postings, companies, industries, emp_counts


def test_validated_usd_salary_filtering_excludes_non_usd_and_implausible() -> None:
    """Only plausible USD rows with non-null annual_salary_usd_clean are retained."""
    postings, _, _, _ = _sample_eda_frames()
    valid_df = get_validated_usd_salary_df(postings)
    assert valid_df["job_id"].tolist() == [1, 2, 5, 6]


def test_eda_analytics_calculations_and_location_separation() -> None:
    """Verify skills, salary, role, company, location separation, and correlation calculations."""
    postings, companies, industries, emp_counts = _sample_eda_frames()
    datasets = {
        "postings": postings,
        "companies": companies,
        "company_industries": industries,
        "company_specialities": pd.DataFrame(columns=["company_id", "speciality"]),
        "employee_counts": emp_counts,
    }

    du = compute_data_understanding_summary(datasets, db_path=None)
    assert du["total_postings"] == 6
    assert du["validated_usd_salary_postings"] == 4

    sk = analyze_skills_demand(postings, min_salary_sample=1)
    assert sk["core_tool_comparison"]["Microsoft/MS Excel (explicit)"] == 2
    assert sk["core_tool_comparison"]["Excel (broad token)"] == 3
    assert sk["core_tool_comparison"]["SQL"] == 2
    assert sk["core_tool_comparison"]["Python"] == 2

    sal = analyze_salaries(
        postings, industries, min_title_sample=1, min_industry_sample=1, min_location_sample=1
    )
    assert sal["overall"]["validated_usd_count"] == 4
    assert sal["overall"]["mean_usd"] == 120000.0
    assert sal["overall"]["median_usd"] == 107500.0

    roles = analyze_job_roles(postings)
    assert roles["entry_level_summary"]["count"] == 1
    assert roles["internship_summary"]["combined_unique_internship_postings"] == 2

    comp = analyze_companies(postings, companies, industries, emp_counts)
    assert comp["total_unique_companies"] == 3

    loc = analyze_locations(postings)
    assert loc["country_only_aggregate_rows"] == 1
    assert "United States" not in loc["top_15_cities"]["city_label"].tolist()
    assert loc["top_15_cities"].iloc[0]["city_label"] == "Austin, TX"

    corr = analyze_correlations(postings, companies, industries, emp_counts)
    assert "spearman_heatmap_matrix" in corr
    assert corr["employee_count_vs_hiring_activity"]["companies_analyzed"] == 3

    results = {
        "data_understanding": du,
        "skills": sk,
        "salaries": sal,
        "job_roles": roles,
        "companies": comp,
        "locations": loc,
        "correlations": corr,
    }
    findings = build_key_findings(results)
    assert len(findings) >= 10

    with tempfile.TemporaryDirectory() as tmp:
        chart_paths = generate_eda_charts(postings, results, charts_dir=Path(tmp))
        assert len(chart_paths) == 10
        for p in chart_paths:
            assert p.exists()
            assert p.stat().st_size > 0
            assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
