"""Stage 3 Data Cleaning & Preprocessing Runner for JobScope.

Reads the raw LinkedIn job-market CSV files from ``data/raw/`` in read-only
mode, runs modular cleaning and preprocessing transformations, writes cleaned
outputs to ``data/processed/``, and generates ``data/processed/cleaning_report.txt``.

Original files in ``data/raw/`` are never modified or deleted.

Usage (Windows PowerShell):
    python clean_dataset.py
"""

import argparse
import sys
from pathlib import Path
from typing import Any, Optional

from src.data_cleaning import (
    STAGE3_COLUMN_MAPPING,
    clean_companies,
    clean_company_industries,
    clean_company_specialities,
    clean_employee_counts,
    clean_job_postings_with_report,
)
from src.data_loader import EmptyDatasetError, InvalidCSVError, load_csv_dataset
from src.preprocessing import preprocess_job_postings_with_report

DEFAULT_RAW_DIR = Path("data/raw")
DEFAULT_PROCESSED_DIR = Path("data/processed")

RAW_INPUT_FILENAMES: tuple[str, ...] = (
    "postings.csv",
    "companies.csv",
    "company_industries.csv",
    "company_specialities.csv",
    "employee_counts.csv",
)


def _configure_windows_console() -> None:
    """Ensure stdout/stderr can safely print UTF-8 text on Windows terminals."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _snapshot_file_metadata(directory: Path, filenames: tuple[str, ...]) -> dict[str, tuple[int, int]]:
    """Capture (size_bytes, mtime_ns) for raw input files to verify immutability."""
    snapshot: dict[str, tuple[int, int]] = {}
    for name in filenames:
        path = directory / name
        if path.exists():
            stat = path.stat()
            snapshot[name] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


def format_cleaning_report(
    raw_dir: Path,
    processed_dir: Path,
    datasets_meta: dict[str, dict[str, Any]],
    postings_clean_stats: dict[str, Any],
    postings_prep_stats: dict[str, Any],
    raw_unchanged: bool,
) -> str:
    """Format a comprehensive Stage 3 cleaning and preprocessing report."""
    divider = "=" * 90
    subdivider = "-" * 90

    mv = postings_clean_stats["missing_value_treatments"]
    dates = postings_prep_stats["dates"]
    sal = postings_prep_stats["salaries"]
    loc = postings_prep_stats["locations"]
    sk = postings_prep_stats["skills"]

    lines: list[str] = [
        divider,
        "JOBSCOPE - STAGE 3 DATA CLEANING & PREPROCESSING REPORT",
        divider,
        f"Raw Input Directory      : {raw_dir}",
        f"Processed Output Dir     : {processed_dir}",
        f"Raw Files Unchanged      : {'YES (verified size & timestamp match)' if raw_unchanged else 'WARNING: mismatch detected'}",
        "",
        subdivider,
        "1. DATASET SUMMARY (INPUT -> CLEANED OUTPUT)",
        subdivider,
    ]

    for label, meta in datasets_meta.items():
        lines.append(
            f"- {label:<28} | "
            f"Raw: {meta['raw_rows']:>7,} rows x {meta['raw_cols']:>2} cols -> "
            f"Cleaned: {meta['clean_rows']:>7,} rows x {meta['clean_cols']:>2} cols | "
            f"Output: {meta['output_file']}"
        )

    lines.extend(
        [
            "",
            subdivider,
            "2. COLUMN STANDARDIZATION (POSTINGS)",
            subdivider,
        ]
    )
    for src_col, dst_col in STAGE3_COLUMN_MAPPING.items():
        lines.append(f"  {src_col:<28} -> {dst_col}")
    lines.append("  All additional informative source columns were preserved.")

    lines.extend(
        [
            "",
            subdivider,
            "3. MISSING VALUE TREATMENTS (POSTINGS - NO FABRICATION)",
            subdivider,
            f"  company_name missing before treatment        : {mv['company_name_missing_before']:,}",
            f"  company_name backfilled from companies.csv   : {mv['company_name_backfilled_from_companies']:,}",
            f"  company_name labeled 'Unknown Company'       : {mv['company_name_labeled_unknown']:,}",
            f"  experience_level labeled 'Not Specified'     : {mv['experience_level_labeled_not_specified']:,}",
            f"  job_description missing (kept as NA + flag)  : {mv['job_description_missing']:,}",
            f"  location missing (never guessed)             : {mv['location_missing']:,}",
            "  salary fields                                : Missing salaries kept as NaN (never zero-filled or invented)",
            "",
            subdivider,
            "4. DUPLICATE HANDLING",
            subdivider,
            f"  postings.csv removed by job_id               : {postings_clean_stats['duplicates_removed_by_job_id']:,}",
            f"  postings.csv exact duplicates removed        : {postings_clean_stats['exact_duplicates_removed']:,}",
            f"  companies.csv duplicates removed             : {datasets_meta['companies.csv']['details']['duplicates_removed']:,}",
            f"  company_industries.csv duplicates removed    : {datasets_meta['company_industries.csv']['details']['duplicates_removed']:,}",
            f"  company_specialities.csv duplicates removed  : {datasets_meta['company_specialities.csv']['details']['duplicates_removed']:,}",
            f"  employee_counts.csv duplicates removed       : {datasets_meta['employee_counts.csv']['details']['duplicates_removed']:,}",
            "",
            subdivider,
            "5. SALARY PROCESSING & QUALITY VALIDATION (UNIT-AWARE & CURRENCY-SAFE)",
            subdivider,
            f"  Total salary records                         : {sal['total_salary_records']:,}",
            f"  Missing salary records (kept as NaN)         : {sal['missing_salary_records']:,}",
            f"  Inverted salary ranges (salary_min > max)    : {sal['inverted_salary_ranges']:,}",
            f"  Suspicious salary records (flagged)          : {sal['suspicious_salary_records']:,}",
            f"  Suspicious breakdown by reason               : {sal['suspicious_reason_breakdown']}",
            f"  Valid salary records (is_salary_plausible)   : {sal['valid_salary_records']:,}",
            f"  Valid USD salary records (clean field)       : {sal['valid_usd_salary_records']:,}",
            f"  Non-positive values excluded (<= 0)          : {sal['non_positive_values_excluded']}",
            f"  Pay period distribution                      : {sal['pay_period_breakdown']}",
            f"  Currency distribution                        : {sal['currency_breakdown']}",
            f"  annual_salary_native populated               : {sal['annual_salary_native_populated']:,}",
            f"  annual_salary_usd populated (audit, all USD) : {sal['annual_salary_usd_populated']:,}",
            f"  annual_salary_usd_clean populated (validated): {sal['annual_salary_usd_clean_populated']:,}",
            f"  Non-USD rows kept out of USD columns         : {sal['non_usd_rows_kept_out_of_usd_column']:,}",
            f"  All-USD annual salary mean (unfiltered)      : {sal['usd_annual_salary_mean']}",
            f"  All-USD annual salary median (unfiltered)    : {sal['usd_annual_salary_median']}",
            f"  Plausible annual salary mean (USD clean)     : {sal['plausible_usd_annual_salary_mean']}",
            f"  Plausible annual salary median (USD clean)   : {sal['plausible_usd_annual_salary_median']}",
            f"  Validation thresholds (configurable)         : {sal['validation_thresholds']}",
            "",
            subdivider,
            "6. DATE PROCESSING",
            subdivider,
            f"  Postings timestamp format                    : {dates['timestamp_unit']}",
            f"  posting_date range (UTC)                     : {dates['posting_date_min']} -> {dates['posting_date_max']}",
            f"  Invalid postings timestamps coerced to NaT   : {dates['invalid_timestamps_coerced']}",
            f"  employee_counts.csv timestamp format         : seconds (Unix epoch s -> recorded_at UTC)",
            f"  Invalid employee_counts timestamps           : {datasets_meta['employee_counts.csv']['details']['invalid_timestamps']}",
            "",
            subdivider,
            "7. LOCATION PROCESSING",
            subdivider,
            f"  Unique raw location strings                  : {loc['unique_location_strings']:,}",
            f"  Extracted city values                        : {loc['extracted_city']:,}",
            f"  Extracted state values                       : {loc['extracted_state']:,}",
            f"  Extracted country values                     : {loc['extracted_country']:,}",
            f"  Unstructured metro/area rows kept NA         : {loc['unparsed_metro_or_region_rows']:,}",
            "",
            subdivider,
            "8. SKILLS PROCESSING",
            subdivider,
            f"  Rows with non-null required_skills text      : {sk['rows_with_required_skills_text']:,}",
            f"  Matched skills in required_skills            : {sk['rows_with_skills_matched_in_required_skills']:,}",
            f"  Matched skills in job_description            : {sk['rows_with_skills_matched_in_job_description']:,}",
            f"  Total rows with extracted_skills             : {sk['rows_with_extracted_skills']:,}",
            f"  Rows with no matched technical skills (NA)   : {sk['rows_without_matched_skills']:,}",
            "",
            subdivider,
            "9. PLACEHOLDER CLEANUP COUNTS",
            subdivider,
            f"  postings.csv placeholders -> NA              : {postings_clean_stats['placeholders_replaced']}",
            f"  companies.csv placeholders -> NA             : {datasets_meta['companies.csv']['details']['placeholders_replaced']}",
            divider,
        ]
    )
    return "\n".join(lines)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse CLI arguments for the Stage 3 cleaning script."""
    parser = argparse.ArgumentParser(
        description="Run Stage 3 data cleaning and preprocessing for JobScope."
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=DEFAULT_RAW_DIR,
        help=f"Directory containing raw CSVs (default: {DEFAULT_RAW_DIR.as_posix()}).",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=DEFAULT_PROCESSED_DIR,
        help=f"Directory for cleaned CSVs and report (default: {DEFAULT_PROCESSED_DIR.as_posix()}).",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="Character encoding for reading raw CSVs (default: utf-8).",
    )
    return parser.parse_args(argv)


def run_pipeline(
    raw_dir: Path = DEFAULT_RAW_DIR,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    encoding: str = "utf-8",
) -> str:
    """Execute the full Stage 3 cleaning & preprocessing pipeline and return the report."""
    before_snapshot = _snapshot_file_metadata(raw_dir, RAW_INPUT_FILENAMES)
    processed_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load all 5 raw CSV files (read-only)
    raw_companies = load_csv_dataset(raw_dir / "companies.csv", encoding=encoding)
    raw_industries = load_csv_dataset(raw_dir / "company_industries.csv", encoding=encoding)
    raw_specialities = load_csv_dataset(raw_dir / "company_specialities.csv", encoding=encoding)
    raw_emp_counts = load_csv_dataset(raw_dir / "employee_counts.csv", encoding=encoding)
    raw_postings = load_csv_dataset(raw_dir / "postings.csv", encoding=encoding)

    # 2. Clean supplementary company datasets
    cleaned_companies, companies_details = clean_companies(raw_companies)
    cleaned_industries, industries_details = clean_company_industries(raw_industries)
    cleaned_specialities, specialities_details = clean_company_specialities(raw_specialities)
    cleaned_emp_counts, emp_counts_details = clean_employee_counts(raw_emp_counts)

    # 3. Clean & preprocess main postings dataset
    cleaned_postings, postings_clean_stats = clean_job_postings_with_report(
        raw_postings,
        companies_df=cleaned_companies,
    )
    final_postings, postings_prep_stats = preprocess_job_postings_with_report(
        cleaned_postings
    )

    # 4. Save cleaned outputs to data/processed/
    outputs = {
        "postings.csv": (raw_postings, final_postings, "cleaned_postings.csv", postings_clean_stats),
        "companies.csv": (raw_companies, cleaned_companies, "cleaned_companies.csv", companies_details),
        "company_industries.csv": (raw_industries, cleaned_industries, "cleaned_company_industries.csv", industries_details),
        "company_specialities.csv": (raw_specialities, cleaned_specialities, "cleaned_company_specialities.csv", specialities_details),
        "employee_counts.csv": (raw_emp_counts, cleaned_emp_counts, "cleaned_employee_counts.csv", emp_counts_details),
    }

    datasets_meta: dict[str, dict[str, Any]] = {}
    for name, (raw_df, clean_df, out_name, details) in outputs.items():
        out_path = processed_dir / out_name
        clean_df.to_csv(out_path, index=False, encoding="utf-8")
        datasets_meta[name] = {
            "raw_rows": len(raw_df),
            "raw_cols": len(raw_df.columns),
            "clean_rows": len(clean_df),
            "clean_cols": len(clean_df.columns),
            "output_file": out_path.as_posix(),
            "details": details,
        }

    after_snapshot = _snapshot_file_metadata(raw_dir, RAW_INPUT_FILENAMES)
    raw_unchanged = before_snapshot == after_snapshot

    report = format_cleaning_report(
        raw_dir=raw_dir,
        processed_dir=processed_dir,
        datasets_meta=datasets_meta,
        postings_clean_stats=postings_clean_stats,
        postings_prep_stats=postings_prep_stats,
        raw_unchanged=raw_unchanged,
    )

    report_path = processed_dir / "cleaning_report.txt"
    report_path.write_text(report, encoding="utf-8")
    return report


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point for running Stage 3 cleaning."""
    _configure_windows_console()
    args = parse_args(argv)

    try:
        report = run_pipeline(
            raw_dir=args.raw_dir,
            processed_dir=args.processed_dir,
            encoding=args.encoding,
        )
    except FileNotFoundError as exc:
        print(f"[ERROR] Missing raw dataset file: {exc}", file=sys.stderr)
        return 1
    except EmptyDatasetError as exc:
        print(f"[ERROR] Empty dataset encountered: {exc}", file=sys.stderr)
        return 2
    except InvalidCSVError as exc:
        print(f"[ERROR] Invalid CSV file: {exc}", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"[ERROR] Unexpected error during cleaning pipeline: {exc}", file=sys.stderr)
        return 5

    print(report)
    print(f"\nCleaning report saved to: {(args.processed_dir / 'cleaning_report.txt')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
