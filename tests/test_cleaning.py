"""Unit tests for Stage 3 JobScope data cleaning, preprocessing, and salary validation."""

import pandas as pd

from src.data_cleaning import (
    audit_raw_salary_fields,
    clean_company_industries,
    map_linkedin_columns,
    remove_duplicates_keep_most_complete,
    standardize_column_names,
)
from src.preprocessing import (
    SalaryValidationConfig,
    extract_skills_from_text,
    process_dates,
    process_locations,
    process_salaries,
)


def test_standardize_column_names_normalizes_headers() -> None:
    """Column headers should be trimmed, lowercased, and snake_cased."""
    empty_df = pd.DataFrame(columns=[" Job Title ", "Company-Name", "Min Salary"])
    result = standardize_column_names(empty_df)
    assert list(result.columns) == ["job_title", "company_name", "min_salary"]


def test_map_linkedin_columns_preserves_extra_columns() -> None:
    """LinkedIn columns map to JobScope names while keeping extra columns intact."""
    df = pd.DataFrame(
        columns=["job_id", "title", "min_salary", "max_salary", "pay_period", "currency"]
    )
    mapped = map_linkedin_columns(df)
    assert "job_title" in mapped.columns
    assert "salary_min" in mapped.columns
    assert "salary_max" in mapped.columns
    assert "salary_currency" in mapped.columns
    assert "pay_period" in mapped.columns


def test_remove_duplicates_keeps_most_complete_record() -> None:
    """When duplicate IDs conflict, the row with more non-null fields is retained."""
    df = pd.DataFrame(
        [
            {"id": 1, "a": "alpha", "b": None, "c": None},
            {"id": 1, "a": "alpha", "b": "beta", "c": "gamma"},
            {"id": 2, "a": "delta", "b": None, "c": None},
        ]
    )
    deduped, removed = remove_duplicates_keep_most_complete(df, subset=["id"])
    assert removed == 1
    assert len(deduped) == 2
    row_1 = deduped[deduped["id"] == 1].iloc[0]
    assert row_1["b"] == "beta"
    assert row_1["c"] == "gamma"


def test_process_salaries_valid_different_pay_periods() -> None:
    """Valid salaries across all supported pay periods (including med_salary-only) compute expected annual USD values."""
    df = pd.DataFrame(
        [
            {"salary_min": 25.0, "salary_max": 35.0, "med_salary": None, "pay_period": "HOURLY", "salary_currency": "USD"},
            {"salary_min": None, "salary_max": None, "med_salary": 25.0, "pay_period": "HOURLY", "salary_currency": "USD"},
            {"salary_min": 1000.0, "salary_max": 1200.0, "med_salary": None, "pay_period": "WEEKLY", "salary_currency": "USD"},
            {"salary_min": 2000.0, "salary_max": 2400.0, "med_salary": None, "pay_period": "BIWEEKLY", "salary_currency": "USD"},
            {"salary_min": 5000.0, "salary_max": 6000.0, "med_salary": None, "pay_period": "MONTHLY", "salary_currency": "USD"},
            {"salary_min": 80000.0, "salary_max": 100000.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "USD"},
            {"salary_min": None, "salary_max": None, "med_salary": 45000.0, "pay_period": "YEARLY", "salary_currency": "USD"},
        ]
    )
    result, stats = process_salaries(df)

    expected_annuals = [62400.0, 52000.0, 57200.0, 57200.0, 66000.0, 90000.0, 45000.0]
    assert result["annual_salary_usd"].tolist() == expected_annuals
    assert result["annual_salary_usd_clean"].tolist() == expected_annuals
    assert result["is_salary_plausible"].all()
    assert not result["salary_outlier_flag"].any()
    assert stats["valid_usd_salary_records"] == 7


def test_process_salaries_extremely_high_values_flagged_and_audit_preserved() -> None:
    """Extremely high / mislabeled pay-period salaries are flagged and excluded from clean USD."""
    df = pd.DataFrame(
        [
            {"salary_min": 240000.0, "salary_max": 275000.0, "med_salary": None, "pay_period": "HOURLY", "salary_currency": "USD"},
            {"salary_min": 85000000.0, "salary_max": 120000000.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "USD"},
        ]
    )
    result, stats = process_salaries(df)

    # Original columns & audit column remain intact
    assert result.loc[0, "salary_min"] == 240000.0
    assert result.loc[0, "annual_salary_usd"] == 535600000.0
    assert result.loc[1, "annual_salary_usd"] == 102500000.0

    # Quality flags and clean column exclude extremes
    assert bool(result.loc[0, "salary_outlier_flag"]) is True
    assert bool(result.loc[0, "is_salary_plausible"]) is False
    assert bool(result.loc[1, "salary_outlier_flag"]) is True
    assert bool(result.loc[1, "is_salary_plausible"]) is False
    assert result["annual_salary_usd_clean"].isna().all()
    assert stats["suspicious_salary_records"] == 2


def test_process_salaries_extremely_low_and_zero_values() -> None:
    """Extremely low (hourly mislabeled as yearly) and zero salaries are flagged."""
    df = pd.DataFrame(
        [
            {"salary_min": 12.0, "salary_max": 14.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "USD"},
            {"salary_min": None, "salary_max": None, "med_salary": 350.0, "pay_period": "MONTHLY", "salary_currency": "USD"},
            {"salary_min": None, "salary_max": None, "med_salary": 0.0, "pay_period": "YEARLY", "salary_currency": "USD"},
        ]
    )
    result, _ = process_salaries(df)

    assert result.loc[0, "annual_salary_usd"] == 13.0
    assert pd.isna(result.loc[0, "annual_salary_usd_clean"])
    assert bool(result.loc[0, "salary_outlier_flag"]) is True

    assert result.loc[1, "annual_salary_usd"] == 4200.0
    assert pd.isna(result.loc[1, "annual_salary_usd_clean"])
    assert bool(result.loc[1, "salary_outlier_flag"]) is True

    assert pd.isna(result.loc[2, "annual_salary_usd"])
    assert pd.isna(result.loc[2, "annual_salary_usd_clean"])
    assert result.loc[2, "salary_validation_reason"] == "non_positive_salary"


def test_process_salaries_missing_values_remain_nan() -> None:
    """Missing salary rows must remain NaN and never be zero-filled or fabricated."""
    df = pd.DataFrame(
        [{"salary_min": None, "salary_max": None, "med_salary": None, "pay_period": None, "salary_currency": None}]
    )
    result, stats = process_salaries(df)
    assert pd.isna(result.loc[0, "annual_salary_native"])
    assert pd.isna(result.loc[0, "annual_salary_usd"])
    assert pd.isna(result.loc[0, "annual_salary_usd_clean"])
    assert pd.isna(result.loc[0, "salary_outlier_flag"])
    assert pd.isna(result.loc[0, "is_salary_plausible"])
    assert result.loc[0, "salary_validation_reason"] == "missing_salary"
    assert stats["missing_salary_records"] == 1


def test_process_salaries_different_currencies_isolated() -> None:
    """Non-USD currencies stay in annual_salary_native and are excluded from USD columns."""
    df = pd.DataFrame(
        [
            {"salary_min": 50000.0, "salary_max": 60000.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "EUR"},
            {"salary_min": 94000.0, "salary_max": 107000.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "CAD"},
            {"salary_min": 1200.0, "salary_max": 1200.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "EUR"},
        ]
    )
    result, stats = process_salaries(df)

    assert result.loc[0, "annual_salary_native"] == 55000.0
    assert bool(result.loc[0, "is_salary_plausible"]) is True
    assert bool(result.loc[1, "is_salary_plausible"]) is True
    assert bool(result.loc[2, "salary_outlier_flag"]) is True
    assert result["annual_salary_usd"].isna().all()
    assert result["annual_salary_usd_clean"].isna().all()
    assert stats["non_usd_rows_kept_out_of_usd_column"] == 3


def test_process_salaries_inverted_ranges_flagged_and_excluded() -> None:
    """Inverted salary_min > salary_max ranges are flagged and excluded from derivations."""
    df = pd.DataFrame(
        [
            {"salary_min": 120000.0, "salary_max": 90000.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "USD"},
            {"salary_min": 70000.0, "salary_max": 90000.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "USD"},
        ]
    )
    audit = audit_raw_salary_fields(df)
    assert audit["inverted_salary_ranges"] == 1

    result, stats = process_salaries(df)

    # Original inverted bounds remain untouched
    assert result.loc[0, "salary_min"] == 120000.0
    assert result.loc[0, "salary_max"] == 90000.0
    # Excluded from all derived fields
    assert pd.isna(result.loc[0, "annual_salary_native"])
    assert pd.isna(result.loc[0, "annual_salary_usd"])
    assert pd.isna(result.loc[0, "annual_salary_usd_clean"])
    assert bool(result.loc[0, "salary_outlier_flag"]) is True
    assert bool(result.loc[0, "is_salary_plausible"]) is False
    assert result.loc[0, "salary_validation_reason"] == "inverted_salary_range"
    assert stats["inverted_salary_ranges"] == 1

    # Valid row unaffected
    assert result.loc[1, "annual_salary_usd_clean"] == 80000.0


def test_process_salaries_respects_configurable_thresholds() -> None:
    """Custom SalaryValidationConfig overrides default plausibility thresholds."""
    df = pd.DataFrame(
        [{"salary_min": 1200000.0, "salary_max": 1200000.0, "med_salary": None, "pay_period": "YEARLY", "salary_currency": "USD"}]
    )
    custom_cfg = SalaryValidationConfig(
        pay_period_unit_bounds={"YEARLY": (15000.0, 2000000.0)},
        annual_min=15000.0,
        annual_max=2000000.0,
    )
    default_res, _ = process_salaries(df)
    custom_res, _ = process_salaries(df, config=custom_cfg)

    assert pd.isna(default_res.loc[0, "annual_salary_usd_clean"])
    assert custom_res.loc[0, "annual_salary_usd_clean"] == 1200000.0


def test_process_dates_converts_ms_and_handles_invalid_values() -> None:
    """Epoch millisecond timestamps convert to UTC datetimes; invalid values yield NaT."""
    df = pd.DataFrame({"posting_date": [1713398400000.0, "not-a-timestamp", None]})
    result, stats = process_dates(df)
    assert pd.api.types.is_datetime64_any_dtype(result["posting_date"])
    assert result.loc[0, "posting_date"].year == 2024
    assert pd.isna(result.loc[1, "posting_date"])
    assert pd.isna(result.loc[2, "posting_date"])
    assert stats["invalid_timestamps_coerced"]["posting_date"] == 1


def test_process_locations_extracts_supported_parts_only() -> None:
    """Structured locations parse cleanly while unstructured areas remain NA."""
    df = pd.DataFrame(
        {
            "location": [
                "Austin, TX",
                "Toronto, ON",
                "California, United States",
                "United States",
                "Greater Metro Area",
            ]
        }
    )
    result, _ = process_locations(df)
    assert list(result.loc[0, ["city", "state", "country"]]) == ["Austin", "TX", "United States"]
    assert list(result.loc[1, ["city", "state", "country"]]) == ["Toronto", "ON", "Canada"]
    assert pd.isna(result.loc[2, "city"])
    assert result.loc[2, "state"] == "CA"
    assert result.loc[2, "country"] == "United States"
    assert pd.isna(result.loc[3, "city"])
    assert result.loc[3, "country"] == "United States"
    assert pd.isna(result.loc[4, "city"])
    assert pd.isna(result.loc[4, "country"])


def test_extract_skills_from_text_is_grounded_and_deterministic() -> None:
    """Only skills explicitly present in text are returned, avoiding ordinary verb uses of 'excel'."""
    assert extract_skills_from_text(
        "Requires Python/SQL, C++, C#, .NET, Node.js, Power BI, and Microsoft Excel."
    ) == [
        ".NET",
        "C#",
        "C++",
        "Microsoft Excel",
        "Node.js",
        "Power BI",
        "Python",
        "SQL",
    ]
    assert extract_skills_from_text("Proficient in Excel spreadsheets and Word.") == [
        "Microsoft Excel"
    ]
    assert extract_skills_from_text("Ability to excel in a fast-paced environment.") == []
    assert extract_skills_from_text("General communication skills required.") == []
    assert extract_skills_from_text(None) == []


def test_clean_company_industries_preserves_distinct_industries() -> None:
    """Companies with multiple distinct industries should retain both rows."""
    df = pd.DataFrame(
        [
            {"company_id": 10, "industry": "Software Development"},
            {"company_id": 10, "industry": "IT Services"},
            {"company_id": 10, "industry": " software development "},
        ]
    )
    cleaned, stats = clean_company_industries(df)
    assert len(cleaned) == 2
    assert stats["duplicates_removed"] == 1
