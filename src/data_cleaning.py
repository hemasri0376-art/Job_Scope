"""Data cleaning and validation routines for JobScope (Stage 3).

Provides modular, read-only-source cleaning functions for the LinkedIn
``postings.csv`` dataset and its supplementary company tables:
- ``companies.csv``
- ``company_industries.csv``
- ``company_specialities.csv``
- ``employee_counts.csv``

Original raw datasets in ``data/raw/`` are never modified or deleted.
"""

from typing import Any, Mapping, Optional, Sequence

import pandas as pd

from src.data_loader import LINKEDIN_TO_JOBSCOPE_MAPPING

# Placeholders frequently found in raw company metadata columns
DEFAULT_TEXT_PLACEHOLDERS: frozenset[str] = frozenset(
    {"", "0", "-", "--", "n/a", "na", "none", "null", "nan"}
)

# Subset of LinkedIn -> JobScope renames requested for Stage 3 standardization
STAGE3_COLUMN_MAPPING: dict[str, str] = dict(LINKEDIN_TO_JOBSCOPE_MAPPING)


def standardize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of ``df`` with stripped, lowercased snake_case column names."""
    cleaned = df.copy()
    cleaned.columns = [
        str(col).strip().lower().replace(" ", "_").replace("-", "_")
        for col in cleaned.columns
    ]
    return cleaned


def map_linkedin_columns(
    df: pd.DataFrame,
    mapping: Mapping[str, str] = STAGE3_COLUMN_MAPPING,
) -> pd.DataFrame:
    """Map raw LinkedIn column names to standardized JobScope column names.

    All unmapped original columns containing useful information (such as
    ``pay_period``, ``med_salary``, ``normalized_salary``, ``remote_allowed``,
    ``views``, ``applies``, ``company_id``, ``zip_code``, ``fips``, etc.)
    are preserved intact.
    """
    renamed = df.copy()
    applicable_mapping = {
        src: dst
        for src, dst in mapping.items()
        if src in renamed.columns and (dst not in renamed.columns or src == dst)
    }
    return renamed.rename(columns=applicable_mapping)


def clean_string_columns(
    df: pd.DataFrame,
    columns: Sequence[str],
    placeholders: frozenset[str] = DEFAULT_TEXT_PLACEHOLDERS,
    collapse_whitespace: bool = True,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Strip whitespace and convert empty/placeholder strings to ``pd.NA``.

    Returns:
        Tuple of (cleaned DataFrame copy, dict mapping column -> placeholders replaced).
    """
    cleaned = df.copy()
    replaced_counts: dict[str, int] = {}

    for col in columns:
        if col not in cleaned.columns:
            continue

        series = cleaned[col].astype("string").str.strip()
        if collapse_whitespace:
            series = series.str.replace(r"[ \t]+", " ", regex=True)

        lower_series = series.str.lower()
        placeholder_mask = series.notna() & lower_series.isin(placeholders)
        replaced_counts[col] = int(placeholder_mask.sum())
        cleaned[col] = series.mask(placeholder_mask, pd.NA)

    return cleaned, replaced_counts


def remove_duplicates_keep_most_complete(
    df: pd.DataFrame,
    subset: Sequence[str],
    tie_breaker_cols: Optional[Sequence[str]] = None,
) -> tuple[pd.DataFrame, int]:
    """Remove duplicate records on ``subset``, keeping the most complete row.

    Completeness is measured by the count of non-null fields per row. If
    ``tie_breaker_cols`` are provided, higher values break completeness ties
    before falling back to original row order.
    """
    if df.empty or not all(col in df.columns for col in subset):
        return df.copy(), 0

    # Fast path: avoid computing row completeness and sorting when no duplicates exist
    if not df.duplicated(subset=list(subset)).any():
        return df.copy(), 0

    working = df.copy()
    working["_non_null_score"] = working.notna().sum(axis=1)
    working["_orig_pos"] = range(len(working))

    sort_cols: list[str] = ["_non_null_score"]
    ascending: list[bool] = [False]

    if tie_breaker_cols:
        for col in tie_breaker_cols:
            if col in working.columns:
                sort_cols.append(col)
                ascending.append(False)

    sort_cols.append("_orig_pos")
    ascending.append(True)

    working = working.sort_values(by=sort_cols, ascending=ascending, kind="mergesort")
    before_count = len(working)
    deduped = working.drop_duplicates(subset=list(subset), keep="first")
    removed_count = int(before_count - len(deduped))

    deduped = (
        deduped.sort_values(by="_orig_pos", ascending=True, kind="mergesort")
        .drop(columns=["_non_null_score", "_orig_pos"])
        .reset_index(drop=True)
    )
    return deduped, removed_count


def handle_postings_missing_values(
    df: pd.DataFrame,
    companies_df: Optional[pd.DataFrame] = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Apply non-fabricating missing-value treatments to standardized postings.

    Treatments:
    - ``company_name``: Backfill from ``companies_df`` via ``company_id`` when a
      verified match exists; label remaining missing names ``"Unknown Company"``.
    - ``experience_level``: Label missing values ``"Not Specified"``.
    - ``job_description``: Keep nulls as ``pd.NA`` (never fabricate text) and add
      a boolean ``has_job_description`` indicator.
    - ``location``: Trim whitespace only; never guess missing locations.
    - Salary columns: Leave all missing salary fields as ``NaN`` (never zero-fill
      or invent values).
    """
    cleaned = df.copy()
    stats: dict[str, Any] = {
        "company_name_missing_before": 0,
        "company_name_backfilled_from_companies": 0,
        "company_name_labeled_unknown": 0,
        "experience_level_labeled_not_specified": 0,
        "job_description_missing": 0,
        "location_missing": 0,
    }

    if "company_name" in cleaned.columns:
        stats["company_name_missing_before"] = int(cleaned["company_name"].isna().sum())

        if (
            companies_df is not None
            and "company_id" in cleaned.columns
            and "company_id" in companies_df.columns
        ):
            name_col = "company_name" if "company_name" in companies_df.columns else "name"
            if name_col in companies_df.columns:
                lookup = (
                    companies_df[["company_id", name_col]]
                    .dropna(subset=["company_id", name_col])
                    .drop_duplicates(subset=["company_id"])
                    .set_index("company_id")[name_col]
                )
                missing_mask = cleaned["company_name"].isna() & cleaned["company_id"].notna()
                matched_names = cleaned.loc[missing_mask, "company_id"].map(lookup)
                backfill_count = int(matched_names.notna().sum())
                cleaned.loc[missing_mask, "company_name"] = matched_names
                stats["company_name_backfilled_from_companies"] = backfill_count

        still_missing = cleaned["company_name"].isna()
        stats["company_name_labeled_unknown"] = int(still_missing.sum())
        cleaned["company_name"] = cleaned["company_name"].fillna("Unknown Company")

    if "experience_level" in cleaned.columns:
        exp_missing = cleaned["experience_level"].isna()
        stats["experience_level_labeled_not_specified"] = int(exp_missing.sum())
        cleaned["experience_level"] = cleaned["experience_level"].fillna("Not Specified")

    if "job_description" in cleaned.columns:
        desc_missing = cleaned["job_description"].isna()
        stats["job_description_missing"] = int(desc_missing.sum())
        cleaned["has_job_description"] = ~desc_missing

    if "location" in cleaned.columns:
        stats["location_missing"] = int(cleaned["location"].isna().sum())

    if "remote_allowed" in cleaned.columns:
        # Preserve unknown status cleanly as nullable boolean (True where 1.0, <NA> otherwise)
        cleaned["is_remote_allowed"] = (
            cleaned["remote_allowed"]
            .map(lambda val: True if val == 1 or val == 1.0 else pd.NA)
            .astype("boolean")
        )

    return cleaned, stats


def audit_raw_salary_fields(df: pd.DataFrame) -> dict[str, int]:
    """Inspect raw salary columns without modifying or fabricating any values.

    Reports counts of total salary records, missing salary records, inverted
    ranges (``salary_min > salary_max``), negative values, and zero values.
    """
    s_min = (
        pd.to_numeric(df["salary_min"], errors="coerce")
        if "salary_min" in df.columns
        else pd.Series(pd.NA, index=df.index, dtype="float64")
    )
    s_max = (
        pd.to_numeric(df["salary_max"], errors="coerce")
        if "salary_max" in df.columns
        else pd.Series(pd.NA, index=df.index, dtype="float64")
    )
    s_med = (
        pd.to_numeric(df["med_salary"], errors="coerce")
        if "med_salary" in df.columns
        else pd.Series(pd.NA, index=df.index, dtype="float64")
    )

    has_any_salary = s_min.notna() | s_max.notna() | s_med.notna()
    inverted_mask = s_min.notna() & s_max.notna() & (s_min > s_max)
    negative_mask = (s_min < 0) | (s_max < 0) | (s_med < 0)
    zero_mask = (s_min == 0) | (s_max == 0) | (s_med == 0)

    return {
        "total_salary_records": int(has_any_salary.sum()),
        "missing_salary_records": int((~has_any_salary).sum()),
        "inverted_salary_ranges": int(inverted_mask.sum()),
        "negative_salary_records": int(negative_mask.sum()),
        "zero_salary_records": int(zero_mask.sum()),
    }


def clean_job_postings_with_report(
    df: pd.DataFrame,
    companies_df: Optional[pd.DataFrame] = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run the full Stage 3 cleaning pipeline on raw LinkedIn postings.

    Steps:
    1. Map LinkedIn columns to standardized JobScope names while keeping
       useful original columns.
    2. Strip whitespace and normalize placeholder text in key metadata columns.
    3. Deduplicate on ``job_id`` (and exact rows), preserving the most complete
       record when duplicates occur.
    4. Apply documented, non-fabricating missing-value treatments.
    """
    initial_rows = len(df)
    initial_cols = len(df.columns)

    standardized = map_linkedin_columns(df)

    # Clean whitespace and placeholder strings in text metadata fields
    # Note: job_description and required_skills preserve actual prose without
    # replacing short tokens like "-" unless truly empty.
    meta_text_cols = [
        "job_title",
        "company_name",
        "location",
        "salary_currency",
        "pay_period",
        "experience_level",
        "employment_type",
        "work_type",
        "compensation_type",
        "application_type",
        "posting_domain",
    ]
    cleaned, placeholder_counts = clean_string_columns(
        standardized,
        columns=meta_text_cols,
        placeholders=DEFAULT_TEXT_PLACEHOLDERS,
    )

    # Trim whitespace on prose fields without destroying text structure
    for prose_col in ("job_description", "required_skills"):
        if prose_col in cleaned.columns:
            s = cleaned[prose_col].astype("string").str.strip()
            cleaned[prose_col] = s.mask(s == "", pd.NA)

    # Normalize currency & pay_period casing
    if "salary_currency" in cleaned.columns:
        cleaned["salary_currency"] = cleaned["salary_currency"].str.upper()
    if "pay_period" in cleaned.columns:
        cleaned["pay_period"] = cleaned["pay_period"].str.upper()

    # Duplicate handling: first by job_id (keep most complete), then exact rows
    dedup_subset = ["job_id"] if "job_id" in cleaned.columns else list(cleaned.columns)
    cleaned, removed_by_id = remove_duplicates_keep_most_complete(
        cleaned, subset=dedup_subset
    )
    exact_dups = int(cleaned.duplicated().sum())
    if exact_dups > 0:
        cleaned = cleaned.drop_duplicates(keep="first").reset_index(drop=True)

    # Missing value handling
    cleaned, missing_stats = handle_postings_missing_values(
        cleaned, companies_df=companies_df
    )
    raw_salary_audit = audit_raw_salary_fields(cleaned)

    report = {
        "initial_rows": int(initial_rows),
        "initial_columns": int(initial_cols),
        "final_rows": int(len(cleaned)),
        "final_columns": int(len(cleaned.columns)),
        "duplicates_removed_by_job_id": int(removed_by_id),
        "exact_duplicates_removed": int(exact_dups),
        "placeholders_replaced": placeholder_counts,
        "missing_value_treatments": missing_stats,
        "raw_salary_audit": raw_salary_audit,
    }
    return cleaned, report


def clean_job_postings(
    df: pd.DataFrame,
    companies_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Clean a raw job-postings DataFrame and return the cleaned DataFrame."""
    cleaned, _ = clean_job_postings_with_report(df, companies_df=companies_df)
    return cleaned


def clean_companies(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean ``companies.csv``: rename ``name`` -> ``company_name``, remove placeholders, deduplicate."""
    initial_rows = len(df)
    cleaned = df.copy()
    if "name" in cleaned.columns and "company_name" not in cleaned.columns:
        cleaned = cleaned.rename(columns={"name": "company_name"})

    text_cols = [
        "company_name",
        "description",
        "state",
        "country",
        "city",
        "zip_code",
        "address",
        "url",
    ]
    cleaned, placeholder_counts = clean_string_columns(
        cleaned,
        columns=text_cols,
        placeholders=DEFAULT_TEXT_PLACEHOLDERS,
    )

    if "country" in cleaned.columns:
        cleaned["country"] = cleaned["country"].str.upper()

    missing_name_count = 0
    if "company_name" in cleaned.columns:
        missing_name_count = int(cleaned["company_name"].isna().sum())
        cleaned["company_name"] = cleaned["company_name"].fillna("Unknown Company")

    subset = ["company_id"] if "company_id" in cleaned.columns else list(cleaned.columns)
    cleaned, removed_dups = remove_duplicates_keep_most_complete(cleaned, subset=subset)

    report = {
        "initial_rows": int(initial_rows),
        "final_rows": int(len(cleaned)),
        "duplicates_removed": int(removed_dups),
        "placeholders_replaced": placeholder_counts,
        "missing_company_names_labeled_unknown": missing_name_count,
    }
    return cleaned, report


def clean_company_industries(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean ``company_industries.csv`` while preserving multi-industry companies."""
    initial_rows = len(df)
    cleaned, placeholder_counts = clean_string_columns(
        df,
        columns=["industry"],
        placeholders=DEFAULT_TEXT_PLACEHOLDERS,
    )

    dropped_missing = 0
    required_cols = [c for c in ("company_id", "industry") if c in cleaned.columns]
    if required_cols:
        before = len(cleaned)
        cleaned = cleaned.dropna(subset=required_cols).reset_index(drop=True)
        dropped_missing = int(before - len(cleaned))

    removed_dups = 0
    if {"company_id", "industry"}.issubset(cleaned.columns):
        cleaned["_industry_key"] = cleaned["industry"].str.lower()
        cleaned, removed_dups = remove_duplicates_keep_most_complete(
            cleaned, subset=["company_id", "_industry_key"]
        )
        cleaned = cleaned.drop(columns=["_industry_key"])

    report = {
        "initial_rows": int(initial_rows),
        "final_rows": int(len(cleaned)),
        "dropped_missing_rows": dropped_missing,
        "duplicates_removed": int(removed_dups),
        "placeholders_replaced": placeholder_counts,
    }
    return cleaned, report


def clean_company_specialities(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean ``company_specialities.csv`` and deduplicate case-insensitive duplicates."""
    initial_rows = len(df)
    cleaned, placeholder_counts = clean_string_columns(
        df,
        columns=["speciality"],
        placeholders=DEFAULT_TEXT_PLACEHOLDERS,
    )

    dropped_missing = 0
    required_cols = [c for c in ("company_id", "speciality") if c in cleaned.columns]
    if required_cols:
        before = len(cleaned)
        cleaned = cleaned.dropna(subset=required_cols).reset_index(drop=True)
        dropped_missing = int(before - len(cleaned))

    removed_dups = 0
    if {"company_id", "speciality"}.issubset(cleaned.columns):
        cleaned["_spec_key"] = cleaned["speciality"].str.lower()
        cleaned, removed_dups = remove_duplicates_keep_most_complete(
            cleaned, subset=["company_id", "_spec_key"]
        )
        cleaned = cleaned.drop(columns=["_spec_key"])

    report = {
        "initial_rows": int(initial_rows),
        "final_rows": int(len(cleaned)),
        "dropped_missing_rows": dropped_missing,
        "duplicates_removed": int(removed_dups),
        "placeholders_replaced": placeholder_counts,
    }
    return cleaned, report


def clean_employee_counts(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean ``employee_counts.csv``: validate counts, deduplicate snapshots, convert epoch seconds."""
    initial_rows = len(df)
    cleaned = df.copy()

    # Validate numeric fields without fabricating values
    for num_col in ("employee_count", "follower_count"):
        if num_col in cleaned.columns:
            cleaned[num_col] = pd.to_numeric(cleaned[num_col], errors="coerce")
            cleaned.loc[cleaned[num_col] < 0, num_col] = pd.NA

    # time_recorded in employee_counts.csv is Unix epoch SECONDS (10 digits)
    invalid_timestamps = 0
    if "time_recorded" in cleaned.columns:
        numeric_ts = pd.to_numeric(cleaned["time_recorded"], errors="coerce")
        dt = pd.to_datetime(numeric_ts, unit="s", utc=True, errors="coerce")
        invalid_timestamps = int(dt.isna().sum() - cleaned["time_recorded"].isna().sum())
        cleaned["recorded_at"] = dt

    removed_dups = 0
    if {"company_id", "time_recorded"}.issubset(cleaned.columns):
        cleaned, removed_dups = remove_duplicates_keep_most_complete(
            cleaned,
            subset=["company_id", "time_recorded"],
            tie_breaker_cols=["employee_count", "follower_count"],
        )

    unique_companies = (
        int(cleaned["company_id"].nunique()) if "company_id" in cleaned.columns else 0
    )

    report = {
        "initial_rows": int(initial_rows),
        "final_rows": int(len(cleaned)),
        "duplicates_removed": int(removed_dups),
        "invalid_timestamps": invalid_timestamps,
        "unique_companies": unique_companies,
    }
    return cleaned, report
