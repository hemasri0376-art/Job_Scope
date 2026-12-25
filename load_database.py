"""Stage 4 SQLite Database Builder & Importer for JobScope.

Creates the relational SQLite database at ``data/jobscope.db`` using
``sql/schema.sql``, imports the five cleaned CSV datasets from
``data/processed/`` inside transactions with foreign-key enforcement,
executes validation checks and analytical queries from ``sql/analysis_queries.sql``,
and writes ``data/processed/database_report.txt``.

Cleaned CSV files in ``data/processed/`` and raw CSVs in ``data/raw/`` are
read in read-only mode and never modified.

Usage (Windows PowerShell):
    python load_database.py
    python load_database.py --rebuild
"""

import argparse
from pathlib import Path
import sqlite3
import sys
from typing import Any, Optional

import pandas as pd

from src.database import (
    DEFAULT_SCHEMA_PATH,
    DEFAULT_SQLITE_PATH,
    EXPECTED_VIEWS,
    create_tables_from_schema,
    execute_query,
    get_sqlite_connection,
    import_csv_to_table,
    parse_named_sql_queries,
    validate_database,
)

DEFAULT_PROCESSED_DIR = Path("data/processed")
DEFAULT_QUERIES_PATH = Path("sql/analysis_queries.sql")
DEFAULT_REPORT_PATH = Path("data/processed/database_report.txt")

CLEANED_INPUT_FILES: tuple[tuple[str, str], ...] = (
    ("companies", "cleaned_companies.csv"),
    ("company_industries", "cleaned_company_industries.csv"),
    ("company_specialities", "cleaned_company_specialities.csv"),
    ("employee_counts", "cleaned_employee_counts.csv"),
    ("job_postings", "cleaned_postings.csv"),
)


def _configure_windows_console() -> None:
    """Ensure stdout/stderr can safely print UTF-8 text on Windows terminals."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _snapshot_csv_metadata(
    processed_dir: Path,
    file_pairs: tuple[tuple[str, str], ...],
) -> dict[str, tuple[int, int]]:
    """Capture (size_bytes, mtime_ns) for cleaned CSVs to verify immutability."""
    snapshot: dict[str, tuple[int, int]] = {}
    for _, filename in file_pairs:
        path = processed_dir / filename
        if path.exists():
            st = path.stat()
            snapshot[filename] = (st.st_size, st.st_mtime_ns)
    return snapshot


def _format_df_preview(df: pd.DataFrame, max_rows: int = 10, max_col_width: int = 38) -> str:
    """Format query output DataFrame cleanly for text report readability."""
    if df.empty:
        return "(0 rows returned)"
    preview = df.head(max_rows).copy()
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
    with pd.option_context("display.max_columns", None, "display.width", 2000):
        return preview.to_string(index=False)


def format_database_report(
    db_path: Path,
    schema_path: Path,
    queries_path: Path,
    import_summary: dict[str, dict[str, int]],
    validation_summary: dict[str, Any],
    view_summaries: dict[str, dict[str, Any]],
    query_results: list[dict[str, Any]],
    csv_unchanged: bool,
) -> str:
    """Build the comprehensive Stage 4 database and SQL analytics report."""
    divider = "=" * 96
    subdivider = "-" * 96

    lines: list[str] = [
        divider,
        "JOBSCOPE - STAGE 4 SQL DATABASE & ANALYTICS REPORT",
        divider,
        f"SQLite Database Path     : {db_path}",
        f"Database File Size (MB)  : {db_path.stat().st_size / (1024 * 1024):.2f} MB",
        f"Schema Script            : {schema_path}",
        f"Analytics Queries Script : {queries_path}",
        f"Cleaned CSVs Unchanged   : {'YES (verified size & timestamp match)' if csv_unchanged else 'WARNING: mismatch'}",
        f"Overall Validation       : {'PASSED' if validation_summary['is_valid'] else 'FAILED'}",
        "",
        subdivider,
        "1. DATABASE SCHEMA & RELATIONSHIPS",
        subdivider,
        "Tables:",
        "  1. companies            (PK: company_id)",
        "  2. company_industries   (PK: (company_id, industry); FK: company_id -> companies.company_id)",
        "  3. company_specialities (PK: (company_id, speciality); FK: company_id -> companies.company_id)",
        "  4. employee_counts      (PK: (company_id, time_recorded); FK: company_id -> companies.company_id)",
        "  5. job_postings         (PK: job_id; FK: company_id -> companies.company_id ON DELETE SET NULL)",
        "",
        "Relationships:",
        "  - companies (1) ----< (N) job_postings (nullable company_id; orphan IDs set to NULL)",
        "  - companies (1) ----< (N) company_industries (composite PK supports multi-industry companies)",
        "  - companies (1) ----< (N) company_specialities",
        "  - companies (1) ----< (N) employee_counts (time-series snapshots keyed by time_recorded)",
        "",
        "Views Created:",
        "  - job_market_overview, salary_insights, location_insights, company_hiring_insights",
        "",
        subdivider,
        "2. CSV IMPORT SUMMARY",
        subdivider,
    ]

    for table_name, stats in import_summary.items():
        lines.append(
            f"  {table_name:<22} | CSV Rows: {stats['total_csv_rows']:>7,} | "
            f"Inserted: {stats['inserted']:>7,} | Skipped (Dup): {stats['skipped']:>5,} | "
            f"Failed: {stats['failed']:>3,} | Orphan FK->NULL: {stats['orphan_fk_nullified']:>3,}"
        )

    lines.extend(
        [
            "",
            subdivider,
            "3. TABLE RECORD COUNTS & INTEGRITY VALIDATION",
            subdivider,
        ]
    )
    for table_name, count in validation_summary["table_counts"].items():
        lines.append(f"  {table_name:<22} : {count:>8,} rows")
    lines.extend(
        [
            f"  Missing tables                 : {validation_summary['missing_tables'] or 'None'}",
            f"  Missing views                  : {validation_summary['missing_views'] or 'None'}",
            f"  Foreign key violations         : {validation_summary['foreign_key_violations']}",
            f"  Duplicate job_ids              : {validation_summary['duplicate_job_ids']}",
            f"  Duplicate company_ids          : {validation_summary['duplicate_company_ids']}",
            f"  Non-USD rows in salary_insights: {validation_summary['non_usd_in_salary_view']}",
            f"  Implausible in salary_insights : {validation_summary['implausible_in_salary_view']}",
            "",
            subdivider,
            "4. SQL VIEWS SUMMARY",
            subdivider,
        ]
    )
    for view_name, vinfo in view_summaries.items():
        lines.append(f"  View `{view_name}` ({vinfo['row_count']:,} total rows) - top sample:")
        lines.append(_format_df_preview(vinfo["sample"], max_rows=5))
        lines.append("")

    lines.extend(
        [
            subdivider,
            f"5. ANALYTICAL SQL QUERY EXECUTION RESULTS ({len(query_results)} QUERIES)",
            subdivider,
        ]
    )
    for item in query_results:
        lines.append(f"\n[{item['title']}] (returned {item['row_count']} rows)")
        lines.append(_format_df_preview(item["df"], max_rows=10))

    lines.append("\n" + divider)
    return "\n".join(lines)


def build_and_load_database(
    db_path: Path = DEFAULT_SQLITE_PATH,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    queries_path: Path = DEFAULT_QUERIES_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
    rebuild: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Create schema, import cleaned CSVs, validate DB, run queries, and save report."""
    csv_before = _snapshot_csv_metadata(processed_dir, CLEANED_INPUT_FILES)

    if rebuild and db_path.exists():
        db_path.unlink()

    conn = get_sqlite_connection(db_path=db_path, enforce_foreign_keys=True)
    try:
        create_tables_from_schema(conn, schema_path=schema_path)

        import_summary: dict[str, dict[str, int]] = {}

        # Load companies first so all foreign-key references can be verified
        import_summary["companies"] = import_csv_to_table(
            conn, "companies", processed_dir / "cleaned_companies.csv"
        )

        valid_company_ids = {
            int(row["company_id"])
            for row in conn.execute("SELECT company_id FROM companies").fetchall()
        }

        for table_name, filename in CLEANED_INPUT_FILES[1:]:
            fk_col = "company_id" if table_name == "job_postings" else None
            fk_vals = valid_company_ids if table_name == "job_postings" else None
            import_summary[table_name] = import_csv_to_table(
                conn,
                table_name,
                processed_dir / filename,
                nullable_fk_column=fk_col,
                valid_fk_values=fk_vals,
            )

        validation_summary = validate_database(conn)

        view_summaries: dict[str, dict[str, Any]] = {}
        for view_name in EXPECTED_VIEWS:
            cnt = int(
                conn.execute(f'SELECT COUNT(*) AS cnt FROM "{view_name}"').fetchone()["cnt"]
            )
            sample_df = execute_query(conn, f'SELECT * FROM "{view_name}" LIMIT 5')
            view_summaries[view_name] = {"row_count": cnt, "sample": sample_df}

        named_queries = parse_named_sql_queries(queries_path)
        query_results: list[dict[str, Any]] = []
        for title, sql_text in named_queries:
            df_res = execute_query(conn, sql_text)
            query_results.append(
                {"title": title, "row_count": len(df_res), "df": df_res}
            )
    finally:
        conn.close()

    csv_after = _snapshot_csv_metadata(processed_dir, CLEANED_INPUT_FILES)
    csv_unchanged = csv_before == csv_after

    report = format_database_report(
        db_path=db_path,
        schema_path=schema_path,
        queries_path=queries_path,
        import_summary=import_summary,
        validation_summary=validation_summary,
        view_summaries=view_summaries,
        query_results=query_results,
        csv_unchanged=csv_unchanged,
    )

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")

    return report, {
        "import_summary": import_summary,
        "validation_summary": validation_summary,
        "queries_executed": len(query_results),
        "csv_unchanged": csv_unchanged,
    }


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse CLI arguments for loading the JobScope SQLite database."""
    parser = argparse.ArgumentParser(
        description="Build and load the Stage 4 JobScope SQLite database."
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_SQLITE_PATH,
        help=f"Target SQLite database path (default: {DEFAULT_SQLITE_PATH.as_posix()}).",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=DEFAULT_PROCESSED_DIR,
        help=f"Directory containing cleaned CSV files (default: {DEFAULT_PROCESSED_DIR.as_posix()}).",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Delete existing database file before recreating schema and importing rows.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point for Stage 4 database creation and data loading."""
    _configure_windows_console()
    args = parse_args(argv)

    try:
        report, meta = build_and_load_database(
            db_path=args.db_path,
            processed_dir=args.processed_dir,
            rebuild=args.rebuild,
        )
    except FileNotFoundError as exc:
        print(f"[ERROR] Missing required input file: {exc}", file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        print(f"[ERROR] SQLite database error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[ERROR] Unexpected error during database load: {exc}", file=sys.stderr)
        return 3

    print(report)
    print(f"\nDatabase report saved to: {DEFAULT_REPORT_PATH}")
    return 0 if meta["validation_summary"]["is_valid"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
