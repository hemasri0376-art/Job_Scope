"""Validation and unit tests for Stage 6 Power BI datasets and documentation."""

from pathlib import Path

import pandas as pd

POWERBI_DIR = Path("powerbi")
POWERBI_DATA_DIR = POWERBI_DIR / "data"

EXPECTED_CSVS: dict[str, str] = {
    "job_market_overview.csv": "job_id",
    "skills_demand.csv": "skill",
    "salary_analysis.csv": "job_id",
    "job_role_analysis.csv": "job_title",
    "company_analysis.csv": "company_id",
    "location_analysis.csv": "location",
    "employment_analysis.csv": "employment_type",
    "experience_analysis.csv": "experience_level",
}


def test_powerbi_docs_and_csvs_exist() -> None:
    """All 8 Power BI CSVs and 3 design/model markdown documents must exist."""
    for doc_name in ("data_model.md", "measures.md", "dashboard_design.md"):
        doc_path = POWERBI_DIR / doc_name
        assert doc_path.exists(), f"Missing documentation file: {doc_path}"
        assert doc_path.stat().st_size > 0

    for fname in EXPECTED_CSVS:
        csv_path = POWERBI_DATA_DIR / fname
        assert csv_path.exists(), f"Missing Power BI CSV: {csv_path}"
        assert csv_path.stat().st_size > 0


def test_powerbi_primary_keys_relationships_and_salary_invariants() -> None:
    """Verify PK uniqueness, 1:N referential integrity, numeric dtypes, and EDA salary parity."""
    dfs: dict[str, pd.DataFrame] = {}
    for fname, pk in EXPECTED_CSVS.items():
        df = pd.read_csv(POWERBI_DATA_DIR / fname, low_memory=False)
        dfs[fname] = df
        assert df[pk].notna().all(), f"Null PK found in {fname}.{pk}"
        assert int(df[pk].duplicated().sum()) == 0, f"Duplicate PK found in {fname}.{pk}"

    jmo = dfs["job_market_overview.csv"]
    sal = dfs["salary_analysis.csv"]
    roles = dfs["job_role_analysis.csv"]
    comp = dfs["company_analysis.csv"]
    loc = dfs["location_analysis.csv"]
    emp = dfs["employment_analysis.csv"]
    exp = dfs["experience_analysis.csv"]
    sk = dfs["skills_demand.csv"]

    # Exact row counts
    assert len(jmo) == 123849
    assert len(sal) == 35474
    assert len(comp) == 24473
    assert len(emp) == 7
    assert len(exp) == 7

    # Referential integrity (Star-Schema 1:N & 1:1)
    assert set(jmo["company_id"].dropna().astype("int64")).issubset(set(comp["company_id"].astype("int64")))
    assert set(jmo["job_title"]).issubset(set(roles["job_title"]))
    assert set(jmo["location"]).issubset(set(loc["location"]))
    assert set(jmo["employment_type"]).issubset(set(emp["employment_type"]))
    assert set(jmo["experience_level"]).issubset(set(exp["experience_level"]))
    assert set(sal["job_id"]).issubset(set(jmo["job_id"]))

    # Numeric column types & validated USD salary parity with EDA report
    assert pd.api.types.is_numeric_dtype(sal["annual_salary_usd_clean"])
    assert pd.api.types.is_numeric_dtype(sk["posting_count"])
    assert set(sal["salary_currency"].unique()) == {"USD"}
    assert round(float(sal["annual_salary_usd_clean"].mean()), 2) == 96466.64
    assert round(float(sal["annual_salary_usd_clean"].median()), 2) == 82500.0
    assert round(float(jmo["annual_salary_usd_clean"].dropna().mean()), 2) == 96466.64
    assert round(float(jmo["annual_salary_usd_clean"].dropna().median()), 2) == 82500.0
