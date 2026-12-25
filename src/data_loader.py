"""Dataset ingestion, schema mapping, and inspection utilities for JobScope.

This module implements Stage 2 functionality:
- Defining the planned JobScope target columns and the separate mapping from
  raw LinkedIn job-postings columns to JobScope columns.
- Safely loading CSV datasets with Pandas in read-only mode (never modifying
  or deleting original records).
- Inspecting actual dataset dimensions, columns, data types, sample records,
  missing values, duplicate rows, and summary statistics.
- Handling missing files, invalid CSVs, empty datasets, and optional columns
  gracefully without crashing.
"""

from pathlib import Path
from typing import Any, Mapping, Optional, Sequence, Union

import numpy as np
import pandas as pd

# Planned canonical JobScope columns used across downstream analytics stages
PLANNED_JOBSCOPE_COLUMNS: tuple[str, ...] = (
    "job_id",
    "job_title",
    "company_name",
    "location",
    "country",
    "salary_min",
    "salary_max",
    "salary_currency",
    "experience_level",
    "employment_type",
    "required_skills",
    "job_description",
    "posting_date",
)

# Backward-compatible alias
REQUIRED_COLUMNS: tuple[str, ...] = PLANNED_JOBSCOPE_COLUMNS

# Separate schema mapping: actual LinkedIn column name -> planned JobScope column name
LINKEDIN_TO_JOBSCOPE_MAPPING: dict[str, str] = {
    "job_id": "job_id",
    "title": "job_title",
    "company_name": "company_name",
    "location": "location",
    "min_salary": "salary_min",
    "max_salary": "salary_max",
    "currency": "salary_currency",
    "formatted_experience_level": "experience_level",
    "formatted_work_type": "employment_type",
    "skills_desc": "required_skills",
    "description": "job_description",
    "listed_time": "posting_date",
}


class DatasetValidationError(ValueError):
    """Base exception raised when a dataset fails structural validation."""


class InvalidCSVError(DatasetValidationError):
    """Raised when a file is not a valid CSV or cannot be parsed."""


class EmptyDatasetError(DatasetValidationError):
    """Raised when a dataset file has no data or contains zero rows."""


class MissingRequiredColumnsError(DatasetValidationError):
    """Raised when strict schema validation is enabled and columns are absent."""

    def __init__(self, missing_columns: Sequence[str], found_columns: Sequence[str]) -> None:
        self.missing_columns = list(missing_columns)
        self.found_columns = list(found_columns)
        missing_str = ", ".join(self.missing_columns)
        super().__init__(
            f"Missing required column(s): {missing_str}. "
            f"Found columns: {', '.join(self.found_columns) if self.found_columns else 'none'}."
        )


def find_missing_columns(
    df: pd.DataFrame,
    required_columns: Sequence[str] = PLANNED_JOBSCOPE_COLUMNS,
) -> list[str]:
    """Return column names from ``required_columns`` not present in ``df``."""
    existing = set(df.columns)
    return [col for col in required_columns if col not in existing]


def validate_required_columns(
    df: pd.DataFrame,
    required_columns: Sequence[str] = PLANNED_JOBSCOPE_COLUMNS,
) -> None:
    """Ensure all columns in ``required_columns`` are present in ``df``."""
    missing = find_missing_columns(df, required_columns=required_columns)
    if missing:
        raise MissingRequiredColumnsError(
            missing_columns=missing,
            found_columns=list(df.columns),
        )


def build_schema_mapping_summary(
    df: pd.DataFrame,
    column_mapping: Mapping[str, str] = LINKEDIN_TO_JOBSCOPE_MAPPING,
    target_columns: Sequence[str] = PLANNED_JOBSCOPE_COLUMNS,
) -> dict[str, Any]:
    """Compare actual dataset columns against the planned JobScope schema.

    Does not rename or modify any columns in ``df``. Optional or unmapped
    columns are reported cleanly without raising errors.
    """
    actual_columns = list(df.columns.astype(str))
    actual_set = set(actual_columns)
    reverse_mapping = {target: source for source, target in column_mapping.items()}

    mapping_rows: list[dict[str, str]] = []
    for target_col in target_columns:
        source_col = reverse_mapping.get(target_col)
        if source_col is None:
            mapping_rows.append(
                {
                    "jobscope_column": target_col,
                    "linkedin_source_column": "(unmapped)",
                    "status": "Optional / Derived Later",
                }
            )
        elif source_col in actual_set:
            mapping_rows.append(
                {
                    "jobscope_column": target_col,
                    "linkedin_source_column": source_col,
                    "status": "Present",
                }
            )
        else:
            mapping_rows.append(
                {
                    "jobscope_column": target_col,
                    "linkedin_source_column": source_col,
                    "status": "Missing (Optional)",
                }
            )

    mapped_sources = set(column_mapping.keys())
    additional_columns = [col for col in actual_columns if col not in mapped_sources]

    return {
        "mapping_table": pd.DataFrame(mapping_rows),
        "additional_source_columns": additional_columns,
    }


def load_csv_dataset(
    file_path: Union[str, Path],
    encoding: str = "utf-8",
    validate_columns: bool = False,
    required_columns: Sequence[str] = PLANNED_JOBSCOPE_COLUMNS,
    **read_kwargs: Any,
) -> pd.DataFrame:
    """Load a CSV dataset into a Pandas DataFrame in read-only mode.

    By default ``validate_columns`` is False so real-world source schemas
    (such as LinkedIn ``postings.csv``) are inspected as-is without rejecting
    missing generic column names.

    Args:
        file_path: Path to the CSV file.
        encoding: Text encoding used to decode the CSV file (default: ``utf-8``).
        validate_columns: Whether to strictly enforce ``required_columns``.
        required_columns: Expected column names when ``validate_columns`` is True.
        **read_kwargs: Additional keyword arguments passed to ``pandas.read_csv``.

    Returns:
        Loaded Pandas DataFrame.

    Raises:
        FileNotFoundError: If ``file_path`` does not exist.
        InvalidCSVError: If the path is a directory, not a ``.csv`` file,
            or fails CSV/encoding parsing.
        EmptyDatasetError: If the CSV file is empty or contains zero data rows.
        MissingRequiredColumnsError: If ``validate_columns`` is True and any
            required columns are missing.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    if not path.is_file():
        raise InvalidCSVError(f"Path is not a file: {path}")

    if path.suffix.lower() != ".csv":
        raise InvalidCSVError(
            f"Invalid file extension '{path.suffix or 'none'}'. Expected a '.csv' file."
        )

    csv_options = {"low_memory": False, **read_kwargs}

    try:
        df = pd.read_csv(path, encoding=encoding, **csv_options)
    except pd.errors.EmptyDataError as exc:
        raise EmptyDatasetError(
            f"The CSV file '{path}' is empty and contains no columns or records."
        ) from exc
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as exc:
        raise InvalidCSVError(
            f"Failed to parse CSV file '{path}' (encoding='{encoding}'): {exc}"
        ) from exc
    except OSError as exc:
        raise InvalidCSVError(f"Unable to read CSV file '{path}': {exc}") from exc

    if len(df.columns) == 0:
        raise EmptyDatasetError(f"The CSV file '{path}' has no columns.")

    if validate_columns:
        validate_required_columns(df, required_columns=required_columns)

    if df.empty:
        raise EmptyDatasetError(
            f"The dataset '{path}' contains column headers but zero records (0 rows)."
        )

    return df


def load_raw_dataset(file_path: Union[str, Path], **read_kwargs: Any) -> pd.DataFrame:
    """Load a raw dataset (.csv, .json, .xlsx, .xls) without mutating source data."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".csv":
        return load_csv_dataset(path, validate_columns=False, **read_kwargs)
    if suffix == ".json":
        return pd.read_json(path, **read_kwargs)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path, **read_kwargs)

    raise ValueError(f"Unsupported dataset format: '{suffix}'")


def get_dataset_dimensions(df: pd.DataFrame) -> dict[str, int]:
    """Return row count, column count, and total cell count."""
    rows, cols = df.shape
    return {
        "rows": int(rows),
        "columns": int(cols),
        "total_cells": int(rows * cols),
    }


def get_column_schema(df: pd.DataFrame) -> pd.DataFrame:
    """Return a table of actual column names, Pandas dtypes, non-null, and null counts."""
    total_rows = len(df)
    null_counts = df.isna().sum()
    return pd.DataFrame(
        {
            "column_name": df.columns.astype(str),
            "dtype": [str(dtype) for dtype in df.dtypes],
            "non_null_count": [int(total_rows - null_counts[col]) for col in df.columns],
            "null_count": [int(null_counts[col]) for col in df.columns],
        }
    )


def get_first_records(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """Return the first ``n`` records without modifying the DataFrame."""
    return df.head(n).copy()


def calculate_missing_values(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate missing value counts and percentages per actual column."""
    total_rows = len(df)
    missing_counts = df.isna().sum()
    missing_pct = (
        (missing_counts / total_rows * 100.0).round(2)
        if total_rows > 0
        else pd.Series(0.0, index=df.columns)
    )
    summary = pd.DataFrame(
        {
            "column_name": df.columns.astype(str),
            "missing_count": [int(missing_counts[col]) for col in df.columns],
            "missing_pct": [float(missing_pct[col]) for col in df.columns],
        }
    )
    return summary.sort_values(
        by=["missing_count", "column_name"],
        ascending=[False, True],
        ignore_index=True,
    )


def identify_duplicate_records(df: pd.DataFrame) -> dict[str, Any]:
    """Identify exact duplicate rows and duplicate ``job_id`` values (read-only).

    Does not drop or alter any records in ``df``. Handles optional ``job_id``
    safely if absent.
    """
    total_rows = len(df)
    exact_dup_mask = df.duplicated(keep="first")
    exact_duplicate_count = int(exact_dup_mask.sum())
    exact_duplicate_pct = (
        round((exact_duplicate_count / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
    )

    duplicate_job_id_count: Optional[int] = None
    if "job_id" in df.columns:
        non_null_ids = df["job_id"].dropna()
        duplicate_job_id_count = int(non_null_ids.duplicated(keep="first").sum())

    return {
        "exact_duplicate_rows": exact_duplicate_count,
        "exact_duplicate_pct": exact_duplicate_pct,
        "duplicate_job_ids": duplicate_job_id_count,
    }


def generate_dataset_summary(
    df: pd.DataFrame,
    file_path: Optional[Union[str, Path]] = None,
    column_mapping: Mapping[str, str] = LINKEDIN_TO_JOBSCOPE_MAPPING,
) -> dict[str, Any]:
    """Generate a comprehensive read-only inspection summary for a DataFrame."""
    dimensions = get_dataset_dimensions(df)
    schema = get_column_schema(df)
    first_records = get_first_records(df, n=5)
    missing_values = calculate_missing_values(df)
    duplicates = identify_duplicate_records(df)
    schema_mapping = build_schema_mapping_summary(df, column_mapping=column_mapping)

    total_missing_cells = int(df.isna().sum().sum())
    total_cells = dimensions["total_cells"]
    overall_missing_pct = (
        round((total_missing_cells / total_cells) * 100.0, 2) if total_cells > 0 else 0.0
    )

    memory_mb = round(float(df.memory_usage(deep=True).sum()) / (1024 * 1024), 4)

    numeric_df = df.select_dtypes(include=[np.number])
    numeric_summary = (
        numeric_df.describe().round(2).transpose()
        if not numeric_df.empty
        else pd.DataFrame()
    )

    categorical_cols = df.select_dtypes(exclude=[np.number]).columns
    categorical_rows: list[dict[str, Any]] = []
    for col in categorical_cols:
        series = df[col].dropna()
        if not series.empty:
            mode_series = series.mode()
            top_value = str(mode_series.iloc[0]) if not mode_series.empty else "N/A"
        else:
            top_value = "N/A (all missing)"
        top_value = top_value.replace("\r", " ").replace("\n", " ")
        if len(top_value) > 40:
            top_value = top_value[:37] + "..."
        categorical_rows.append(
            {
                "column_name": str(col),
                "unique_values": int(series.nunique()),
                "most_frequent": top_value,
            }
        )
    categorical_summary = pd.DataFrame(categorical_rows)

    return {
        "file_path": str(Path(file_path)) if file_path is not None else "In-Memory DataFrame",
        "dimensions": dimensions,
        "memory_mb": memory_mb,
        "schema": schema,
        "first_records": first_records,
        "missing_values": missing_values,
        "total_missing_cells": total_missing_cells,
        "overall_missing_pct": overall_missing_pct,
        "duplicates": duplicates,
        "schema_mapping": schema_mapping,
        "numeric_summary": numeric_summary,
        "categorical_summary": categorical_summary,
    }


def _truncate_preview_df(df: pd.DataFrame, max_col_width: int = 30) -> pd.DataFrame:
    """Return a display-only copy with newlines removed and long strings truncated."""
    preview = df.copy()
    for col in preview.columns:
        if pd.api.types.is_string_dtype(preview[col]) or preview[col].dtype == object:
            preview[col] = preview[col].apply(
                lambda val: (
                    (
                        cleaned[: max_col_width - 3] + "..."
                        if len(cleaned) > max_col_width
                        else cleaned
                    )
                    if isinstance(val, str)
                    and (cleaned := val.replace("\r", " ").replace("\n", " ")) is not None
                    else val
                )
            )
    return preview


def format_dataset_report(summary: dict[str, Any]) -> str:
    """Format a summary dictionary from ``generate_dataset_summary`` into a readable report."""
    dims = summary["dimensions"]
    dups = summary["duplicates"]
    mapping_info = summary["schema_mapping"]
    additional_cols = mapping_info["additional_source_columns"]
    divider = "=" * 90
    subdivider = "-" * 90

    with pd.option_context("display.max_columns", None, "display.width", 2000):
        schema_str = summary["schema"].to_string(index=False)
        preview_str = _truncate_preview_df(summary["first_records"]).to_string(index=False)
        missing_str = summary["missing_values"].to_string(index=False)
        mapping_str = mapping_info["mapping_table"].to_string(index=False)
        numeric_str = (
            summary["numeric_summary"].to_string()
            if not summary["numeric_summary"].empty
            else "No numeric columns detected."
        )
        categorical_str = (
            summary["categorical_summary"].to_string(index=False)
            if not summary["categorical_summary"].empty
            else "No non-numeric columns detected."
        )

    additional_cols_str = (
        ", ".join(additional_cols) if additional_cols else "None"
    )

    lines: list[str] = [
        divider,
        "JOBSCOPE - DATASET INSPECTION REPORT",
        divider,
        f"Source File            : {summary['file_path']}",
        f"Dimensions             : {dims['rows']:,} rows x {dims['columns']} columns ({dims['total_cells']:,} cells)",
        f"Estimated Memory Usage : {summary['memory_mb']:.4f} MB",
        f"Total Missing Cells    : {summary['total_missing_cells']:,} ({summary['overall_missing_pct']:.2f}%)",
        "",
        subdivider,
        "1. ACTUAL COLUMN NAMES & DATA TYPES",
        subdivider,
        schema_str,
        "",
        subdivider,
        "2. FIRST FIVE RECORDS (TEXT TRUNCATED FOR DISPLAY)",
        subdivider,
        preview_str,
        "",
        subdivider,
        "3. MISSING VALUES SUMMARY",
        subdivider,
        missing_str,
        "",
        subdivider,
        "4. DUPLICATE RECORDS CHECK",
        subdivider,
        f"Exact Duplicate Rows   : {dups['exact_duplicate_rows']:,} ({dups['exact_duplicate_pct']:.2f}%)",
        (
            f"Duplicate job_id Values: {dups['duplicate_job_ids']:,}"
            if dups["duplicate_job_ids"] is not None
            else "Duplicate job_id Values: N/A (job_id column not present)"
        ),
        "",
        subdivider,
        "5. SCHEMA MAPPING (ACTUAL LINKEDIN COLUMNS -> PLANNED JOBSCOPE COLUMNS)",
        subdivider,
        mapping_str,
        "",
        f"Additional Optional Source Columns ({len(additional_cols)}):",
        additional_cols_str,
        "",
        subdivider,
        "6. NUMERIC COLUMNS SUMMARY",
        subdivider,
        numeric_str,
        "",
        subdivider,
        "7. CATEGORICAL / TEXT COLUMNS SUMMARY",
        subdivider,
        categorical_str,
        divider,
    ]
    return "\n".join(lines)
