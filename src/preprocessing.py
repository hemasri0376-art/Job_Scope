"""Feature engineering and preprocessing utilities for JobScope (Stage 3).

Handles:
- Safe conversion of LinkedIn Unix millisecond timestamps to readable UTC datetimes.
- Unit-aware, currency-safe annual salary calculation (without fabricating data
  or mixing currencies).
- Conservative geographic parsing (extracting ``city``, ``state``, ``country``
  only when explicitly supported by the raw location string).
- Text-grounded technical skill extraction from ``required_skills`` and
  ``job_description`` without inventing artificial skills.
"""

from dataclasses import dataclass, field
import re
from typing import Any, Optional

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class SalaryValidationConfig:
    """Configurable unit-aware plausibility rules for salary validation.

    These thresholds act as transparent, adjustable analytical guardrails
    rather than universal labor-market constants. They flag likely pay-period
    mislabeling (e.g., annual figures tagged as HOURLY or hourly wages tagged
    as YEARLY), placeholder numbers, and corrupt extremes without modifying
    original salary values.
    """

    pay_period_unit_bounds: dict[str, tuple[float, float]] = field(
        default_factory=lambda: {
            "HOURLY": (7.25, 500.0),
            "WEEKLY": (200.0, 15000.0),
            "BIWEEKLY": (400.0, 20000.0),
            "MONTHLY": (1000.0, 50000.0),
            "YEARLY": (15000.0, 1000000.0),
        }
    )
    annual_min: float = 15000.0
    annual_max: float = 1000000.0
    allowed_usd_currencies: frozenset[str] = frozenset({"USD"})


DEFAULT_SALARY_VALIDATION_CONFIG = SalaryValidationConfig()

# Standard annualization multipliers by LinkedIn pay_period
PAY_PERIOD_MULTIPLIERS: dict[str, float] = {
    "YEARLY": 1.0,
    "MONTHLY": 12.0,
    "BIWEEKLY": 26.0,
    "WEEKLY": 52.0,
    "HOURLY": 2080.0,
}

US_STATE_NAME_TO_CODE: dict[str, str] = {
    "Alabama": "AL",
    "Alaska": "AK",
    "Arizona": "AZ",
    "Arkansas": "AR",
    "California": "CA",
    "Colorado": "CO",
    "Connecticut": "CT",
    "Delaware": "DE",
    "District of Columbia": "DC",
    "Florida": "FL",
    "Georgia": "GA",
    "Hawaii": "HI",
    "Idaho": "ID",
    "Illinois": "IL",
    "Indiana": "IN",
    "Iowa": "IA",
    "Kansas": "KS",
    "Kentucky": "KY",
    "Louisiana": "LA",
    "Maine": "ME",
    "Maryland": "MD",
    "Massachusetts": "MA",
    "Michigan": "MI",
    "Minnesota": "MN",
    "Mississippi": "MS",
    "Missouri": "MO",
    "Montana": "MT",
    "Nebraska": "NE",
    "Nevada": "NV",
    "New Hampshire": "NH",
    "New Jersey": "NJ",
    "New Mexico": "NM",
    "New York": "NY",
    "North Carolina": "NC",
    "North Dakota": "ND",
    "Ohio": "OH",
    "Oklahoma": "OK",
    "Oregon": "OR",
    "Pennsylvania": "PA",
    "Rhode Island": "RI",
    "South Carolina": "SC",
    "South Dakota": "SD",
    "Tennessee": "TN",
    "Texas": "TX",
    "Utah": "UT",
    "Vermont": "VT",
    "Virginia": "VA",
    "Washington": "WA",
    "West Virginia": "WV",
    "Wisconsin": "WI",
    "Wyoming": "WY",
    "Puerto Rico": "PR",
}

US_STATE_CODES: frozenset[str] = frozenset(US_STATE_NAME_TO_CODE.values()) | {
    "AS",
    "GU",
    "MP",
    "VI",
}

CA_PROVINCE_CODES: frozenset[str] = frozenset(
    {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}
)

# Single-token canonical skill lookup (lowercased tokens -> canonical skill name)
SINGLE_TOKEN_SKILL_MAP: dict[str, str] = {
    "python": "Python",
    "sql": "SQL",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "sqlite": "SQLite",
    "mssql": "SQL Server",
    "t-sql": "SQL Server",
    "oracle": "Oracle",
    "mongodb": "MongoDB",
    "snowflake": "Snowflake",
    "bigquery": "BigQuery",
    "redshift": "Redshift",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "scikit-learn": "Scikit-learn",
    "sklearn": "Scikit-learn",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "powerbi": "Power BI",
    "tableau": "Tableau",
    "looker": "Looker",
    "vba": "VBA",
    "rstudio": "RStudio",
    "java": "Java",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "c++": "C++",
    "c#": "C#",
    ".net": ".NET",
    "golang": "Golang",
    "scala": "Scala",
    "spark": "Apache Spark",
    "pyspark": "Apache Spark",
    "hadoop": "Hadoop",
    "kafka": "Kafka",
    "airflow": "Airflow",
    "dbt": "dbt",
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "git": "Git",
    "github": "Git",
    "gitlab": "Git",
    "linux": "Linux",
    "jira": "Jira",
    "sas": "SAS",
    "spss": "SPSS",
    "matlab": "MATLAB",
    "alteryx": "Alteryx",
    "ssis": "SSIS",
    "ssrs": "SSRS",
    "etl": "ETL",
    "restful": "REST API",
    "graphql": "GraphQL",
    "react": "React",
    "react.js": "React",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "streamlit": "Streamlit",
    "plotly": "Plotly",
}

_SINGLE_SKILL_KEYS: frozenset[str] = frozenset(SINGLE_TOKEN_SKILL_MAP.keys())

# Explicit & spreadsheet-context Microsoft Excel patterns (avoids ordinary verb uses like "excel in")
MICROSOFT_EXCEL_EXPLICIT_RE = re.compile(r"\b(?:microsoft|ms)\s+excel\b", flags=re.IGNORECASE)
MICROSOFT_EXCEL_CONTEXT_RE = re.compile(
    r"\b(?:microsoft|ms)\s+excel\b|"
    r"\bexcel\s+(?:spreadsheets?|workbooks?|sheets?|pivot|macros?|vlookup|xlookup|formulas?|dashboards?|charts?|skills?|proficiency|experience|knowledge|functions?|tables?|files?|reports?|modeling|analytics)\b|"
    r"\b(?:proficient|proficiency|experience|skilled|knowledge|expert|advanced|intermediate|basic|using|with|including|via)\s+(?:in\s+|with\s+)?excel\b|"
    r"\b(?:word|powerpoint|outlook|office|sql|tableau|power\s*bi|vba|access|google\s+sheets)[,/&\s]+(?:and\s+|or\s+)?excel\b|"
    r"\bexcel[,/&\s]+(?:and\s+|or\s+)?(?:word|powerpoint|outlook|office|sql|tableau|power\s*bi|vba|access|google\s+sheets)\b",
    flags=re.IGNORECASE,
)

# Multi-word / contextual phrases pre-filtered by an anchor token for O(N) speed
_MULTI_WORD_PHRASES: dict[str, list[tuple[re.Pattern[str], str]]] = {
    "power": [(re.compile(r"\bpower\s+bi\b"), "Power BI")],
    "server": [(re.compile(r"\bsql\s+server\b"), "SQL Server")],
    "amazon": [(re.compile(r"\bamazon\s+web\s+services\b"), "AWS")],
    "google": [(re.compile(r"\bgoogle\s+cloud\b"), "GCP")],
    "apache": [(re.compile(r"\bapache\s+spark\b"), "Apache Spark")],
    "rest": [(re.compile(r"\brest\s+apis?\b"), "REST API")],
    "excel": [(MICROSOFT_EXCEL_CONTEXT_RE, "Microsoft Excel")],
}

# Tokenizer puts C++/C# and .NET before general word tokens so suffixes are kept
_SKILL_TOKEN_RE = re.compile(
    r"(?:c\+\+|c#)(?![a-z0-9_])|\B\.net\b|[a-z0-9]+(?:[._-][a-z0-9]+)*"
)


def process_dates(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Convert Unix millisecond timestamp columns into readable UTC datetimes.

    - ``posting_date`` (mapped from ``listed_time``) is preserved as
      ``listed_time_ms`` and converted to a UTC datetime in ``posting_date``.
    - ``original_listed_time``, ``expiry``, and ``closed_time`` produce
      readable datetime columns ``original_listed_date``, ``expiry_date``,
      and ``closed_date`` while keeping original timestamp columns intact.
    - Invalid timestamps are safely coerced to ``NaT``.
    """
    processed = df.copy()
    stats: dict[str, Any] = {
        "timestamp_unit": "milliseconds (Unix epoch ms -> UTC datetime)",
        "invalid_timestamps_coerced": {},
        "posting_date_min": None,
        "posting_date_max": None,
    }

    if "posting_date" in processed.columns:
        raw_ms = pd.to_numeric(processed["posting_date"], errors="coerce")
        processed["listed_time_ms"] = raw_ms
        dt = pd.to_datetime(raw_ms, unit="ms", utc=True, errors="coerce")
        invalid_count = int(dt.isna().sum() - processed["posting_date"].isna().sum())
        stats["invalid_timestamps_coerced"]["posting_date"] = max(0, invalid_count)
        processed["posting_date"] = dt

        valid_dt = dt.dropna()
        if not valid_dt.empty:
            stats["posting_date_min"] = str(valid_dt.min())
            stats["posting_date_max"] = str(valid_dt.max())

    extra_ts_map = {
        "original_listed_time": "original_listed_date",
        "expiry": "expiry_date",
        "closed_time": "closed_date",
    }
    for src_col, dst_col in extra_ts_map.items():
        if src_col not in processed.columns:
            continue
        raw_ms = pd.to_numeric(processed[src_col], errors="coerce")
        dt = pd.to_datetime(raw_ms, unit="ms", utc=True, errors="coerce")
        invalid_count = int(dt.isna().sum() - processed[src_col].isna().sum())
        stats["invalid_timestamps_coerced"][src_col] = max(0, invalid_count)
        processed[dst_col] = dt

    return processed, stats


def process_salaries(
    df: pd.DataFrame,
    config: SalaryValidationConfig = DEFAULT_SALARY_VALIDATION_CONFIG,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Process salary columns into unit-consistent, validated annual fields.

    Rules:
    - Original columns (``salary_min``, ``salary_max``, ``med_salary``,
      ``normalized_salary``, ``pay_period``, ``salary_currency``) are never
      overwritten or fabricated.
    - Inverted salary ranges (``salary_min > salary_max``) and non-positive
      salary values (``<= 0``) are flagged and excluded from all derived annual
      calculations.
    - ``annual_salary_native`` is calculated in the posting's own currency when
      ``pay_period`` is in ``PAY_PERIOD_MULTIPLIERS`` and bounds are valid.
    - ``annual_salary_usd`` keeps the unit-converted USD figure for auditability
      (only where ``salary_currency`` is in ``config.allowed_usd_currencies``).
    - ``salary_outlier_flag``, ``is_salary_plausible``, and
      ``salary_validation_reason`` record configurable unit and annualized
      plausibility checks.
    - ``annual_salary_usd_clean`` contains ``annual_salary_usd`` only when
      ``is_salary_plausible`` is ``True`` (and ``NaN`` otherwise).
    """
    processed = df.copy()

    s_min_raw = (
        pd.to_numeric(processed["salary_min"], errors="coerce")
        if "salary_min" in processed.columns
        else pd.Series(np.nan, index=processed.index, dtype="float64")
    )
    s_max_raw = (
        pd.to_numeric(processed["salary_max"], errors="coerce")
        if "salary_max" in processed.columns
        else pd.Series(np.nan, index=processed.index, dtype="float64")
    )
    s_med_raw = (
        pd.to_numeric(processed["med_salary"], errors="coerce")
        if "med_salary" in processed.columns
        else pd.Series(np.nan, index=processed.index, dtype="float64")
    )

    has_any_salary = s_min_raw.notna() | s_max_raw.notna() | s_med_raw.notna()
    inverted_mask = s_min_raw.notna() & s_max_raw.notna() & (s_min_raw > s_max_raw)
    non_positive_mask = has_any_salary & (~inverted_mask) & (
        (s_min_raw <= 0) | (s_max_raw <= 0) | (s_med_raw <= 0)
    )
    valid_input_mask = has_any_salary & (~inverted_mask) & (~non_positive_mask)

    s_min = s_min_raw.where(valid_input_mask & s_min_raw.notna())
    s_max = s_max_raw.where(valid_input_mask & s_max_raw.notna())
    s_med = s_med_raw.where(valid_input_mask & s_med_raw.notna())

    non_positive_min = int((s_min_raw <= 0).sum())
    non_positive_max = int((s_max_raw <= 0).sum())
    non_positive_med = int((s_med_raw <= 0).sum())

    # Determine base compensation in native pay_period units (excluding inverted/non-positive)
    both_bounds = s_min.notna() & s_max.notna()
    base_salary = pd.Series(np.nan, index=processed.index, dtype="float64")
    base_salary = base_salary.where(~both_bounds, (s_min + s_max) / 2.0)
    base_salary = base_salary.fillna(s_min).fillna(s_max).fillna(s_med)

    if "pay_period" in processed.columns:
        pay_period_upper = processed["pay_period"].astype("string").str.strip().str.upper()
        multiplier = pay_period_upper.map(PAY_PERIOD_MULTIPLIERS)
    else:
        pay_period_upper = pd.Series(pd.NA, index=processed.index, dtype="string")
        multiplier = pd.Series(np.nan, index=processed.index, dtype="float64")

    valid_conversion = base_salary.notna() & multiplier.notna()
    processed["annual_salary_native"] = (base_salary * multiplier).where(valid_conversion).round(2)

    if "salary_currency" in processed.columns:
        currency_upper = processed["salary_currency"].astype("string").str.strip().str.upper()
        is_usd = currency_upper.isin(config.allowed_usd_currencies).fillna(False)
    else:
        currency_upper = pd.Series(pd.NA, index=processed.index, dtype="string")
        is_usd = pd.Series(False, index=processed.index)

    # Audit columns kept intact for non-inverted positive USD rows
    processed["annual_salary_usd"] = processed["annual_salary_native"].where(is_usd).round(2)
    processed["annual_salary_min_usd"] = (
        (s_min * multiplier).where(s_min.notna() & multiplier.notna() & is_usd).round(2)
    )
    processed["annual_salary_max_usd"] = (
        (s_max * multiplier).where(s_max.notna() & multiplier.notna() & is_usd).round(2)
    )

    # Unit-aware & annualized plausibility checks (explicit float64 + fillna(False)
    # to avoid Pandas 3 nullable PyArrow Kleene <NA> propagation on NaN bounds)
    unit_min = pay_period_upper.map(
        {pp: bounds[0] for pp, bounds in config.pay_period_unit_bounds.items()}
    ).astype("float64")
    unit_max = pay_period_upper.map(
        {pp: bounds[1] for pp, bounds in config.pay_period_unit_bounds.items()}
    ).astype("float64")

    below_unit_min = (
        valid_input_mask
        & unit_min.notna()
        & (
            (s_min.notna() & (s_min < unit_min))
            | (s_max.notna() & (s_max < unit_min))
            | (base_salary.notna() & (base_salary < unit_min))
        )
    ).fillna(False)
    above_unit_max = (
        valid_input_mask
        & unit_max.notna()
        & (
            (s_min.notna() & (s_min > unit_max))
            | (s_max.notna() & (s_max > unit_max))
            | (base_salary.notna() & (base_salary > unit_max))
        )
    ).fillna(False)
    annual_out_of_range = (
        valid_input_mask
        & processed["annual_salary_native"].notna()
        & (
            (processed["annual_salary_native"] < config.annual_min)
            | (processed["annual_salary_native"] > config.annual_max)
        )
    ).fillna(False)
    missing_currency = (valid_input_mask & currency_upper.isna()).fillna(False)
    unsupported_period = (valid_input_mask & multiplier.isna()).fillna(False)

    reason = pd.Series("missing_salary", index=processed.index, dtype="string")
    reason = reason.mask(has_any_salary, "valid")
    reason = reason.mask(annual_out_of_range, "annual_salary_out_of_range")
    reason = reason.mask(above_unit_max, "above_pay_period_threshold")
    reason = reason.mask(below_unit_min, "below_pay_period_threshold")
    reason = reason.mask(unsupported_period, "unsupported_or_missing_pay_period")
    reason = reason.mask(missing_currency, "missing_currency")
    reason = reason.mask(non_positive_mask, "non_positive_salary")
    reason = reason.mask(inverted_mask, "inverted_salary_range")

    is_suspicious = has_any_salary & (reason != "valid")
    is_plausible = has_any_salary & (reason == "valid")

    processed["salary_outlier_flag"] = pd.Series(pd.NA, index=processed.index, dtype="boolean")
    processed.loc[has_any_salary, "salary_outlier_flag"] = is_suspicious.loc[has_any_salary]

    processed["is_salary_plausible"] = pd.Series(pd.NA, index=processed.index, dtype="boolean")
    processed.loc[has_any_salary, "is_salary_plausible"] = is_plausible.loc[has_any_salary]

    processed["salary_validation_reason"] = reason
    processed["annual_salary_usd_clean"] = (
        processed["annual_salary_usd"].where(is_plausible & is_usd).round(2)
    )

    currency_breakdown = (
        processed["salary_currency"].dropna().value_counts().to_dict()
        if "salary_currency" in processed.columns
        else {}
    )
    pay_period_breakdown = (
        processed["pay_period"].dropna().value_counts().to_dict()
        if "pay_period" in processed.columns
        else {}
    )

    non_usd_annual_count = int(
        (processed["annual_salary_native"].notna() & (~is_usd)).sum()
    )

    usd_audit_series = processed["annual_salary_usd"].dropna()
    usd_clean_series = processed["annual_salary_usd_clean"].dropna()
    suspicious_reason_breakdown = (
        reason.loc[is_suspicious].value_counts().to_dict()
        if int(is_suspicious.sum()) > 0
        else {}
    )

    stats: dict[str, Any] = {
        "total_salary_records": int(has_any_salary.sum()),
        "missing_salary_records": int((~has_any_salary).sum()),
        "suspicious_salary_records": int(is_suspicious.sum()),
        "valid_salary_records": int(is_plausible.sum()),
        "valid_usd_salary_records": int(usd_clean_series.notna().sum()),
        "inverted_salary_ranges": int(inverted_mask.sum()),
        "suspicious_reason_breakdown": suspicious_reason_breakdown,
        "rows_with_any_raw_salary_info": int(valid_input_mask.sum()),
        "non_positive_values_excluded": {
            "salary_min": non_positive_min,
            "salary_max": non_positive_max,
            "med_salary": non_positive_med,
        },
        "pay_period_breakdown": pay_period_breakdown,
        "currency_breakdown": currency_breakdown,
        "annual_salary_native_populated": int(processed["annual_salary_native"].notna().sum()),
        "annual_salary_usd_populated": int(usd_audit_series.notna().sum()),
        "annual_salary_usd_clean_populated": int(usd_clean_series.notna().sum()),
        "non_usd_rows_kept_out_of_usd_column": non_usd_annual_count,
        "usd_annual_salary_median": round(float(usd_audit_series.median()), 2)
        if not usd_audit_series.empty
        else None,
        "usd_annual_salary_mean": round(float(usd_audit_series.mean()), 2)
        if not usd_audit_series.empty
        else None,
        "plausible_usd_annual_salary_median": round(float(usd_clean_series.median()), 2)
        if not usd_clean_series.empty
        else None,
        "plausible_usd_annual_salary_mean": round(float(usd_clean_series.mean()), 2)
        if not usd_clean_series.empty
        else None,
        "validation_thresholds": {
            "pay_period_unit_bounds": config.pay_period_unit_bounds,
            "annual_min": config.annual_min,
            "annual_max": config.annual_max,
        },
    }
    return processed, stats


def _parse_single_location(raw_location: Any) -> tuple[Any, Any, Any]:
    """Parse city, state, and country only when explicitly supported by text."""
    if pd.isna(raw_location):
        return pd.NA, pd.NA, pd.NA

    loc = str(raw_location).strip()
    if not loc:
        return pd.NA, pd.NA, pd.NA

    parts = [part.strip() for part in loc.split(",")]

    if len(parts) == 1:
        if parts[0] == "United States":
            return pd.NA, pd.NA, "United States"
        if parts[0] in {"Canada", "United Kingdom"}:
            return pd.NA, pd.NA, parts[0]
        return pd.NA, pd.NA, pd.NA

    if len(parts) == 2:
        first, second = parts[0], parts[1]
        if second in US_STATE_CODES:
            return (first or pd.NA), second, "United States"
        if second in CA_PROVINCE_CODES:
            return (first or pd.NA), second, "Canada"
        if second == "United States":
            if first in US_STATE_NAME_TO_CODE:
                return pd.NA, US_STATE_NAME_TO_CODE[first], "United States"
            return pd.NA, pd.NA, "United States"
        return pd.NA, pd.NA, pd.NA

    if len(parts) == 3:
        city_part, state_part, country_part = parts[0], parts[1], parts[2]
        mapped_state = US_STATE_NAME_TO_CODE.get(state_part, state_part)
        return (
            city_part or pd.NA,
            mapped_state or pd.NA,
            country_part or pd.NA,
        )

    return pd.NA, pd.NA, pd.NA


def process_locations(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Standardize ``location`` text and extract ``city``, ``state``, ``country``."""
    processed = df.copy()
    if "location" not in processed.columns:
        processed["city"] = pd.NA
        processed["state"] = pd.NA
        processed["country"] = pd.NA
        return processed, {"extracted_city": 0, "extracted_state": 0, "extracted_country": 0}

    standardized_loc = (
        processed["location"]
        .astype("string")
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
    )
    processed["location"] = standardized_loc

    # Parse unique location strings once and map back for fast vectorization
    unique_locs = standardized_loc.dropna().unique()
    parsed_lookup = {loc: _parse_single_location(loc) for loc in unique_locs}

    cities = standardized_loc.map(lambda v: parsed_lookup[v][0] if pd.notna(v) else pd.NA)
    states = standardized_loc.map(lambda v: parsed_lookup[v][1] if pd.notna(v) else pd.NA)
    countries = standardized_loc.map(lambda v: parsed_lookup[v][2] if pd.notna(v) else pd.NA)

    processed["city"] = cities.astype("string")
    processed["state"] = states.astype("string")
    processed["country"] = countries.astype("string")

    stats = {
        "total_rows": int(len(processed)),
        "unique_location_strings": int(len(unique_locs)),
        "extracted_city": int(processed["city"].notna().sum()),
        "extracted_state": int(processed["state"].notna().sum()),
        "extracted_country": int(processed["country"].notna().sum()),
        "unparsed_metro_or_region_rows": int(
            (processed["location"].notna() & processed["country"].isna()).sum()
        ),
    }
    return processed, stats


def extract_skills_from_text(text: Any) -> list[str]:
    """Return sorted unique canonical technical skills explicitly present in ``text``."""
    if pd.isna(text):
        return []
    raw_text = str(text)
    if not raw_text.strip():
        return []

    lowered = raw_text.lower()
    tokens = set(_SKILL_TOKEN_RE.findall(lowered))
    matched: set[str] = {SINGLE_TOKEN_SKILL_MAP[tok] for tok in (tokens & _SINGLE_SKILL_KEYS)}

    for anchor, phrase_patterns in _MULTI_WORD_PHRASES.items():
        if anchor in tokens:
            for pattern, canonical_name in phrase_patterns:
                if pattern.search(lowered):
                    matched.add(canonical_name)

    return sorted(matched)


def process_skills(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Extract technical skills strictly from non-null ``required_skills`` and ``job_description``."""
    processed = df.copy()

    req_series = (
        processed["required_skills"].fillna("")
        if "required_skills" in processed.columns
        else pd.Series("", index=processed.index)
    )
    desc_series = (
        processed["job_description"].fillna("")
        if "job_description" in processed.columns
        else pd.Series("", index=processed.index)
    )

    skills_from_req = [extract_skills_from_text(text) for text in req_series]
    skills_from_desc = [extract_skills_from_text(text) for text in desc_series]

    combined_lists = [
        sorted(set(req) | set(desc))
        for req, desc in zip(skills_from_req, skills_from_desc)
    ]

    processed["extracted_skills"] = pd.Series(
        [", ".join(items) if items else pd.NA for items in combined_lists],
        index=processed.index,
        dtype="string",
    )
    processed["extracted_skills_count"] = pd.Series(
        [len(items) for items in combined_lists],
        index=processed.index,
        dtype="int64",
    )

    stats = {
        "rows_with_required_skills_text": int(
            processed["required_skills"].notna().sum()
        )
        if "required_skills" in processed.columns
        else 0,
        "rows_with_skills_matched_in_required_skills": int(
            sum(1 for items in skills_from_req if items)
        ),
        "rows_with_skills_matched_in_job_description": int(
            sum(1 for items in skills_from_desc if items)
        ),
        "rows_with_extracted_skills": int(processed["extracted_skills"].notna().sum()),
        "rows_without_matched_skills": int(processed["extracted_skills"].isna().sum()),
    }
    return processed, stats


def preprocess_job_postings_with_report(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run all Stage 3 preprocessing steps and return DataFrame + audit stats."""
    processed, date_stats = process_dates(df)
    processed, salary_stats = process_salaries(processed)
    processed, location_stats = process_locations(processed)
    processed, skills_stats = process_skills(processed)

    report = {
        "dates": date_stats,
        "salaries": salary_stats,
        "locations": location_stats,
        "skills": skills_stats,
        "final_rows": int(len(processed)),
        "final_columns": int(len(processed.columns)),
    }
    return processed, report


def preprocess_job_postings(df: pd.DataFrame) -> pd.DataFrame:
    """Transform a cleaned job-postings DataFrame into analysis-ready features."""
    processed, _ = preprocess_job_postings_with_report(df)
    return processed
