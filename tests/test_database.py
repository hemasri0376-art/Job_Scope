"""Integration tests for Stage 4 JobScope SQLite database schema, import, and views."""

from pathlib import Path
import sqlite3
import tempfile

import pandas as pd

from src.database import (
    DEFAULT_SCHEMA_PATH,
    create_tables_from_schema,
    execute_query,
    get_sqlite_connection,
    import_csv_to_table,
    parse_named_sql_queries,
    validate_database,
)


def test_schema_creation_import_duplicate_skip_and_views() -> None:
    """Verify schema creation, NULL handling, FK safety, duplicate skip, and views."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        db_path = tmp_dir / "test_jobscope.db"

        companies_csv = tmp_dir / "companies.csv"
        pd.DataFrame(
            [
                {
                    "company_id": 100,
                    "company_name": "Acme Analytics",
                    "description": None,
                    "company_size": 5.0,
                    "state": "TX",
                    "country": "US",
                    "city": "Austin",
                    "zip_code": "78701",
                    "address": None,
                    "url": "https://example.com/acme",
                }
            ]
        ).to_csv(companies_csv, index=False)

        industries_csv = tmp_dir / "company_industries.csv"
        pd.DataFrame(
            [{"company_id": 100, "industry": "Data & Analytics"}]
        ).to_csv(industries_csv, index=False)

        postings_csv = tmp_dir / "postings.csv"
        pd.DataFrame(
            [
                {
                    "job_id": 1,
                    "company_name": "Acme Analytics",
                    "job_title": "Data Engineer",
                    "job_description": "Python and SQL required",
                    "salary_max": 130000.0,
                    "pay_period": "YEARLY",
                    "location": "Austin, TX",
                    "company_id": 100.0,
                    "views": 10.0,
                    "med_salary": None,
                    "salary_min": 110000.0,
                    "employment_type": "Full-time",
                    "applies": 2.0,
                    "original_listed_time": 1713398400000,
                    "remote_allowed": 1.0,
                    "job_posting_url": "https://example.com/1",
                    "application_url": None,
                    "application_type": "OffsiteApply",
                    "expiry": 1715990400000,
                    "closed_time": None,
                    "experience_level": "Mid-Senior level",
                    "required_skills": None,
                    "posting_date": "2024-04-18 00:00:00+00:00",
                    "posting_domain": None,
                    "sponsored": 0,
                    "work_type": "FULL_TIME",
                    "salary_currency": "USD",
                    "compensation_type": "BASE_SALARY",
                    "normalized_salary": 120000.0,
                    "zip_code": 78701.0,
                    "fips": None,
                    "has_job_description": True,
                    "is_remote_allowed": True,
                    "listed_time_ms": 1713398400000,
                    "original_listed_date": "2024-04-18 00:00:00+00:00",
                    "expiry_date": "2024-05-18 00:00:00+00:00",
                    "closed_date": None,
                    "annual_salary_native": 120000.0,
                    "annual_salary_usd": 120000.0,
                    "annual_salary_min_usd": 110000.0,
                    "annual_salary_max_usd": 130000.0,
                    "salary_outlier_flag": False,
                    "is_salary_plausible": True,
                    "salary_validation_reason": "valid",
                    "annual_salary_usd_clean": 120000.0,
                    "city": "Austin",
                    "state": "TX",
                    "country": "United States",
                    "extracted_skills": "Python, SQL",
                    "extracted_skills_count": 2,
                },
                {
                    "job_id": 2,
                    "company_name": "Unknown Company",
                    "job_title": "Outlier Role",
                    "job_description": None,
                    "salary_max": 250000.0,
                    "pay_period": "HOURLY",
                    "location": "New York, NY",
                    "company_id": 999999.0,  # Orphan company_id -> nullified safely
                    "views": None,
                    "med_salary": None,
                    "salary_min": 200000.0,
                    "employment_type": "Full-time",
                    "applies": None,
                    "original_listed_time": 1713398400000,
                    "remote_allowed": None,
                    "job_posting_url": "https://example.com/2",
                    "application_url": None,
                    "application_type": "OffsiteApply",
                    "expiry": 1715990400000,
                    "closed_time": None,
                    "experience_level": "Not Specified",
                    "required_skills": None,
                    "posting_date": "2024-04-18 00:00:00+00:00",
                    "posting_domain": None,
                    "sponsored": 0,
                    "work_type": "FULL_TIME",
                    "salary_currency": "USD",
                    "compensation_type": "BASE_SALARY",
                    "normalized_salary": 468000000.0,
                    "zip_code": None,
                    "fips": None,
                    "has_job_description": False,
                    "is_remote_allowed": None,
                    "listed_time_ms": 1713398400000,
                    "original_listed_date": "2024-04-18 00:00:00+00:00",
                    "expiry_date": "2024-05-18 00:00:00+00:00",
                    "closed_date": None,
                    "annual_salary_native": 468000000.0,
                    "annual_salary_usd": 468000000.0,
                    "annual_salary_min_usd": 416000000.0,
                    "annual_salary_max_usd": 520000000.0,
                    "salary_outlier_flag": True,
                    "is_salary_plausible": False,
                    "salary_validation_reason": "above_pay_period_threshold",
                    "annual_salary_usd_clean": None,
                    "city": "New York",
                    "state": "NY",
                    "country": "United States",
                    "extracted_skills": None,
                    "extracted_skills_count": 0,
                },
            ]
        ).to_csv(postings_csv, index=False)

        conn = get_sqlite_connection(db_path=db_path, enforce_foreign_keys=True)
        try:
            create_tables_from_schema(conn, schema_path=DEFAULT_SCHEMA_PATH)

            res_co = import_csv_to_table(conn, "companies", companies_csv)
            assert res_co["inserted"] == 1

            res_ind = import_csv_to_table(conn, "company_industries", industries_csv)
            assert res_ind["inserted"] == 1

            res_post = import_csv_to_table(
                conn,
                "job_postings",
                postings_csv,
                nullable_fk_column="company_id",
                valid_fk_values={100},
            )
            assert res_post["inserted"] == 2
            assert res_post["orphan_fk_nullified"] == 1

            # Re-importing same CSV skips duplicates cleanly
            res_post_dup = import_csv_to_table(
                conn,
                "job_postings",
                postings_csv,
                nullable_fk_column="company_id",
                valid_fk_values={100},
            )
            assert res_post_dup["inserted"] == 0
            assert res_post_dup["skipped"] == 2

            validation = validate_database(conn)
            assert validation["is_valid"] is True
            assert validation["foreign_key_violations"] == 0

            # salary_insights excludes the implausible outlier row
            sal_df = execute_query(conn, "SELECT * FROM salary_insights")
            assert len(sal_df) == 1
            assert sal_df.loc[0, "annual_salary_usd_clean"] == 120000.0

            # NULL preservation & zip_code text formatting check
            null_df = execute_query(
                conn,
                "SELECT company_id, job_description, zip_code FROM job_postings ORDER BY job_id",
            )
            assert null_df.loc[0, "zip_code"] == "78701"
            assert pd.isna(null_df.loc[1, "company_id"])
            assert pd.isna(null_df.loc[1, "job_description"])

            # Verify foreign key constraint rejects uncleaned orphan in child table
            bad_fk_caught = False
            try:
                conn.execute(
                    "INSERT INTO company_industries (company_id, industry) VALUES (999999, 'Tech')"
                )
            except sqlite3.IntegrityError:
                bad_fk_caught = True
            assert bad_fk_caught is True
        finally:
            conn.close()


def test_analysis_queries_file_contains_at_least_20_queries() -> None:
    """Ensure sql/analysis_queries.sql defines at least 20 parseable SQL queries."""
    queries = parse_named_sql_queries("sql/analysis_queries.sql")
    assert len(queries) >= 20
