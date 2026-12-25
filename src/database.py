"""Database connection, schema management, CSV import, and validation for JobScope.

Supports SQLite (default local database at ``data/jobscope.db``) with foreign
key enforcement enabled, as well as SQLAlchemy engine creation for PostgreSQL
or SQLite integrations.
"""

import os
from pathlib import Path
import re
import sqlite3
from typing import TYPE_CHECKING, Any, Optional, Sequence, Union

import pandas as pd

from src import PROJECT_ROOT

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine

DEFAULT_SQLITE_PATH = PROJECT_ROOT / "data" / "jobscope.db"
DEFAULT_SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"

EXPECTED_TABLES: tuple[str, ...] = (
    "companies",
    "company_industries",
    "company_specialities",
    "employee_counts",
    "job_postings",
)

EXPECTED_VIEWS: tuple[str, ...] = (
    "job_market_overview",
    "salary_insights",
    "location_insights",
    "company_hiring_insights",
)

# Column type conversions used when loading Pandas DataFrames into SQLite
TABLE_INT_COLUMNS: dict[str, frozenset[str]] = {
    "companies": frozenset({"company_id", "company_size"}),
    "company_industries": frozenset({"company_id"}),
    "company_specialities": frozenset({"company_id"}),
    "employee_counts": frozenset({"company_id", "employee_count", "follower_count", "time_recorded"}),
    "job_postings": frozenset(
        {
            "job_id",
            "company_id",
            "views",
            "applies",
            "original_listed_time",
            "remote_allowed",
            "expiry",
            "closed_time",
            "sponsored",
            "has_job_description",
            "is_remote_allowed",
            "listed_time_ms",
            "salary_outlier_flag",
            "is_salary_plausible",
            "extracted_skills_count",
        }
    ),
}

TABLE_FLOAT_COLUMNS: dict[str, frozenset[str]] = {
    "job_postings": frozenset(
        {
            "salary_max",
            "med_salary",
            "salary_min",
            "normalized_salary",
            "annual_salary_native",
            "annual_salary_usd",
            "annual_salary_min_usd",
            "annual_salary_max_usd",
            "annual_salary_usd_clean",
        }
    ),
}

TABLE_CODE_TEXT_COLUMNS: dict[str, frozenset[str]] = {
    "companies": frozenset({"zip_code"}),
    "job_postings": frozenset({"zip_code", "fips"}),
}


def get_database_url(database_url: Optional[str] = None) -> str:
    """Resolve SQLAlchemy database URI, defaulting to ``data/jobscope.db``."""
    if database_url:
        return database_url
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return env_url
    return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"


def get_engine(database_url: Optional[str] = None) -> "Engine":
    """Create a SQLAlchemy Engine for PostgreSQL or SQLite."""
    from sqlalchemy import create_engine

    url = get_database_url(database_url)
    return create_engine(url, future=True)


def get_sqlite_connection(
    db_path: Union[str, Path] = DEFAULT_SQLITE_PATH,
    enforce_foreign_keys: bool = True,
) -> sqlite3.Connection:
    """Open a SQLite connection to ``db_path``, creating parent directories if needed."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    if enforce_foreign_keys:
        conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def create_tables_from_schema(
    conn: sqlite3.Connection,
    schema_path: Union[str, Path] = DEFAULT_SCHEMA_PATH,
) -> None:
    """Execute DDL statements (tables, indexes, views) from ``schema_path``."""
    path = Path(schema_path)
    if not path.exists():
        raise FileNotFoundError(f"SQL schema file not found: {path}")

    schema_sql = path.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    conn.execute("PRAGMA foreign_keys = ON;")


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> list[str]:
    """Return ordered column names defined for ``table_name`` in SQLite."""
    rows = conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
    if not rows:
        raise ValueError(f"Table '{table_name}' does not exist in database.")
    return [str(row["name"]) for row in rows]


def _convert_series_for_sqlite(
    series: pd.Series,
    col_name: str,
    int_cols: frozenset[str],
    float_cols: frozenset[str],
    code_text_cols: frozenset[str],
) -> list[Any]:
    """Convert a Pandas Series to native Python types preserving SQL NULLs."""
    if col_name in int_cols:
        return [None if pd.isna(v) else int(v) for v in series]
    if col_name in float_cols:
        return [None if pd.isna(v) else float(v) for v in series]
    if col_name in code_text_cols:
        converted: list[Any] = []
        for v in series:
            if pd.isna(v):
                converted.append(None)
            elif isinstance(v, float) and v.is_integer():
                converted.append(str(int(v)))
            else:
                text = str(v).strip()
                converted.append(text[:-2] if text.endswith(".0") and text[:-2].isdigit() else text)
        return converted
    return [None if pd.isna(v) else str(v) for v in series]


def import_csv_to_table(
    conn: sqlite3.Connection,
    table_name: str,
    csv_path: Union[str, Path],
    batch_size: int = 5000,
    nullable_fk_column: Optional[str] = None,
    valid_fk_values: Optional[set[int]] = None,
) -> dict[str, int]:
    """Import a cleaned CSV file into ``table_name`` using transactions and duplicate protection.

    Preserves missing values as SQL ``NULL``, avoids duplicate inserts via
    ``ON CONFLICT DO NOTHING``, and records exact ``inserted``, ``skipped``,
    ``failed``, and ``orphan_fk_nullified`` counts without modifying the CSV.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Cleaned CSV file not found: {path}")

    df = pd.read_csv(path, low_memory=False)
    table_cols = _get_table_columns(conn, table_name)
    insert_cols = [col for col in table_cols if col in df.columns]
    if not insert_cols:
        raise ValueError(
            f"No matching columns found between '{path.name}' and table '{table_name}'."
        )

    int_cols = TABLE_INT_COLUMNS.get(table_name, frozenset())
    float_cols = TABLE_FLOAT_COLUMNS.get(table_name, frozenset())
    code_text_cols = TABLE_CODE_TEXT_COLUMNS.get(table_name, frozenset())

    col_lists: list[list[Any]] = [
        _convert_series_for_sqlite(df[col], col, int_cols, float_cols, code_text_cols)
        for col in insert_cols
    ]

    orphan_fk_nullified = 0
    if (
        nullable_fk_column is not None
        and valid_fk_values is not None
        and nullable_fk_column in insert_cols
    ):
        fk_idx = insert_cols.index(nullable_fk_column)
        fk_vals = col_lists[fk_idx]
        for row_idx, val in enumerate(fk_vals):
            if val is not None and val not in valid_fk_values:
                fk_vals[row_idx] = None
                orphan_fk_nullified += 1

    quoted_cols = ", ".join(f'"{col}"' for col in insert_cols)
    placeholders = ", ".join("?" for _ in insert_cols)
    insert_sql = (
        f'INSERT INTO "{table_name}" ({quoted_cols}) '
        f"VALUES ({placeholders}) ON CONFLICT DO NOTHING"
    )

    records = list(zip(*col_lists))
    total_rows = len(records)
    inserted = 0
    skipped = 0
    failed = 0

    for start in range(0, total_rows, batch_size):
        batch = records[start : start + batch_size]
        try:
            with conn:
                before_changes = conn.total_changes
                conn.executemany(insert_sql, batch)
                batch_inserted = conn.total_changes - before_changes
                inserted += batch_inserted
                skipped += len(batch) - batch_inserted
        except sqlite3.IntegrityError:
            # Isolate any failing rows within the batch cleanly
            with conn:
                for row in batch:
                    try:
                        before_changes = conn.total_changes
                        conn.execute(insert_sql, row)
                        row_inserted = conn.total_changes - before_changes
                        inserted += row_inserted
                        skipped += 1 - row_inserted
                    except sqlite3.IntegrityError:
                        failed += 1

    return {
        "total_csv_rows": int(total_rows),
        "inserted": int(inserted),
        "skipped": int(skipped),
        "failed": int(failed),
        "orphan_fk_nullified": int(orphan_fk_nullified),
    }


def execute_query(
    conn: sqlite3.Connection,
    query: str,
    params: Optional[Sequence[Any]] = None,
) -> pd.DataFrame:
    """Execute a SQL SELECT/WITH query and return the results as a DataFrame."""
    return pd.read_sql_query(query, conn, params=params)


def parse_named_sql_queries(sql_path: Union[str, Path]) -> list[tuple[str, str]]:
    """Parse numbered SQL queries from ``sql_path`` into ``(title, sql_text)`` pairs."""
    path = Path(sql_path)
    if not path.exists():
        raise FileNotFoundError(f"SQL query file not found: {path}")

    content = path.read_text(encoding="utf-8")
    pattern = re.compile(r"^--\s*(\d+\.\s+.+)$", flags=re.MULTILINE)
    matches = list(pattern.finditer(content))
    queries: list[tuple[str, str]] = []

    for idx, match in enumerate(matches):
        title = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
        stmt = content[start:end].strip()
        # Strip trailing decorative divider comment lines if present
        stmt_lines = [
            line for line in stmt.splitlines() if not line.strip().startswith("-- ===")
        ]
        cleaned_stmt = "\n".join(stmt_lines).strip()
        if cleaned_stmt:
            queries.append((title, cleaned_stmt))
    return queries


def validate_database(conn: sqlite3.Connection) -> dict[str, Any]:
    """Validate tables, views, primary keys, foreign keys, and salary constraints."""
    existing_tables = {
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    }
    existing_views = {
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='view'"
        ).fetchall()
    }

    missing_tables = [t for t in EXPECTED_TABLES if t not in existing_tables]
    missing_views = [v for v in EXPECTED_VIEWS if v not in existing_views]

    table_counts: dict[str, int] = {}
    for table in EXPECTED_TABLES:
        if table in existing_tables:
            row = conn.execute(f'SELECT COUNT(*) AS cnt FROM "{table}"').fetchone()
            table_counts[table] = int(row["cnt"])

    fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()

    # Check salary_insights view currency and plausibility guarantees
    non_usd_in_salary_view = 0
    implausible_in_salary_view = 0
    if "salary_insights" in existing_views and "job_postings" in existing_tables:
        non_usd_in_salary_view = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM salary_insights WHERE salary_currency != 'USD'"
            ).fetchone()["cnt"]
        )
        implausible_in_salary_view = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt "
                "FROM salary_insights AS si "
                "JOIN job_postings AS jp ON si.job_id = jp.job_id "
                "WHERE jp.is_salary_plausible IS NULL OR jp.is_salary_plausible != 1"
            ).fetchone()["cnt"]
        )

    # Check PK uniqueness explicitly
    dup_job_ids = 0
    dup_company_ids = 0
    if "job_postings" in existing_tables:
        dup_job_ids = int(
            conn.execute(
                "SELECT COUNT(*) - COUNT(DISTINCT job_id) AS dups FROM job_postings"
            ).fetchone()["dups"]
        )
    if "companies" in existing_tables:
        dup_company_ids = int(
            conn.execute(
                "SELECT COUNT(*) - COUNT(DISTINCT company_id) AS dups FROM companies"
            ).fetchone()["dups"]
        )

    return {
        "missing_tables": missing_tables,
        "missing_views": missing_views,
        "table_counts": table_counts,
        "foreign_key_violations": len(fk_violations),
        "duplicate_job_ids": dup_job_ids,
        "duplicate_company_ids": dup_company_ids,
        "non_usd_in_salary_view": non_usd_in_salary_view,
        "implausible_in_salary_view": implausible_in_salary_view,
        "is_valid": (
            not missing_tables
            and not missing_views
            and len(fk_violations) == 0
            and dup_job_ids == 0
            and dup_company_ids == 0
            and non_usd_in_salary_view == 0
            and implausible_in_salary_view == 0
        ),
    }
