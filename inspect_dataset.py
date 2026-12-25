"""Command-line dataset inspection script for JobScope (Stage 2).

Loads a raw job-postings CSV file (default: ``data/raw/postings.csv``) in
read-only mode, inspects the actual dataset schema without rejecting missing
generic column names, compares columns against the separate LinkedIn-to-JobScope
mapping, and saves the readable report to ``data/processed/dataset_report.txt``.

Original dataset records are never cleaned, modified, or deleted.

Usage (Windows PowerShell):
    python inspect_dataset.py
    python inspect_dataset.py data/raw/postings.csv
"""

import argparse
import sys
from pathlib import Path
from typing import Optional

from src.data_loader import (
    EmptyDatasetError,
    InvalidCSVError,
    LINKEDIN_TO_JOBSCOPE_MAPPING,
    format_dataset_report,
    generate_dataset_summary,
    load_csv_dataset,
)

DEFAULT_DATASET_PATH = Path("data/raw/postings.csv")
DEFAULT_REPORT_PATH = Path("data/processed/dataset_report.txt")


def _configure_windows_console() -> None:
    """Ensure stdout/stderr can safely print UTF-8 text on Windows terminals."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments for dataset inspection."""
    parser = argparse.ArgumentParser(
        description=(
            "Inspect a JobScope CSV dataset (including LinkedIn postings.csv) "
            "and save a readable inspection report without modifying the source CSV."
        )
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help=(
            "Path to the input CSV dataset "
            f"(default: {DEFAULT_DATASET_PATH.as_posix()})."
        ),
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="File character encoding used to read the CSV (default: utf-8).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help=(
            "Path to save the generated report as a UTF-8 text file "
            f"(default: {DEFAULT_REPORT_PATH.as_posix()})."
        ),
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    """Run read-only dataset loading, schema mapping inspection, and reporting."""
    _configure_windows_console()
    args = parse_args(argv)

    try:
        # validate_columns=False ensures actual LinkedIn columns are accepted
        # without failing on generic JobScope column names.
        df = load_csv_dataset(
            file_path=args.csv_path,
            encoding=args.encoding,
            validate_columns=False,
        )
    except FileNotFoundError as exc:
        print(f"[ERROR] Missing file: {exc}", file=sys.stderr)
        return 1
    except EmptyDatasetError as exc:
        print(f"[ERROR] Empty dataset: {exc}", file=sys.stderr)
        return 2
    except InvalidCSVError as exc:
        print(f"[ERROR] Invalid CSV file: {exc}", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"[ERROR] Unexpected failure while inspecting dataset: {exc}", file=sys.stderr)
        return 5

    summary = generate_dataset_summary(
        df,
        file_path=args.csv_path,
        column_mapping=LINKEDIN_TO_JOBSCOPE_MAPPING,
    )
    report = format_dataset_report(summary)
    print(report)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")
        print(f"\nReport saved to: {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
