"""Validation tests for Stage 7 web JSON exports against SQLite and EDA."""

import json
from pathlib import Path
import sqlite3

WEB_DATA_DIR = Path("web/public/data")
DB_PATH = Path("data/jobscope.db")


def test_web_json_files_exist_and_stay_lightweight() -> None:
    """All 7 JSON files must exist and total payload must remain Vercel-friendly (< 2 MB)."""
    expected = [
        "overview.json",
        "skills.json",
        "salaries.json",
        "roles.json",
        "companies.json",
        "locations.json",
        "career.json",
    ]
    total_bytes = 0
    for fname in expected:
        p = WEB_DATA_DIR / fname
        assert p.exists(), f"Missing web export: {p}"
        sz = p.stat().st_size
        assert sz > 0
        total_bytes += sz
    assert total_bytes < 2 * 1024 * 1024


def test_web_json_metrics_match_sqlite_and_eda() -> None:
    """Verify exported overview, salary, skills, locations, and career metrics match SQLite."""
    overview = json.loads((WEB_DATA_DIR / "overview.json").read_text(encoding="utf-8"))
    skills = json.loads((WEB_DATA_DIR / "skills.json").read_text(encoding="utf-8"))
    salaries = json.loads((WEB_DATA_DIR / "salaries.json").read_text(encoding="utf-8"))
    locations = json.loads((WEB_DATA_DIR / "locations.json").read_text(encoding="utf-8"))
    career = json.loads((WEB_DATA_DIR / "career.json").read_text(encoding="utf-8"))

    meta = overview["metadata"]
    assert meta["datasetDateMin"] == "2024-03-24"
    assert meta["datasetDateMax"] == "2024-04-20"
    assert meta["totalPostings"] == 123849
    assert meta["totalCompanies"] == 24473
    assert meta["validatedUsdSalaryCount"] == 35474
    assert meta["averageAnnualSalaryUsd"] == 96466.64
    assert meta["medianAnnualSalaryUsd"] == 82500.0
    assert meta["remoteAllowedCount"] == 15246
    assert meta["entryLevelCount"] == 36708

    # Overview filterSlices sum must equal totalPostings & validatedUsdSalaryCount
    assert sum(s["postingCount"] for s in overview["filterSlices"]) == 123849
    assert sum(s["salaryCount"] for s in overview["filterSlices"]) == 35474

    # Compact salary records match validated USD count
    assert len(salaries["records"]) == 35474
    assert salaries["overall"]["medianUsd"] == 82500.0

    # Skills count & core SQL/Python/Microsoft Excel checks
    assert len(skills["skills"]) == 59
    assert skills["summary"]["coreComparison"]["sql"] == 5020
    assert skills["summary"]["coreComparison"]["python"] == 4532
    assert skills["summary"]["coreComparison"]["microsoftExcelContextual"] == 13715
    assert skills["summary"]["coreComparison"]["microsoftExcelExplicit"] == 2490
    assert skills["summary"]["coreComparison"]["excelBroadTokenLegacy"] == 17700
    skill_names = {s["skill"] for s in skills["skills"]}
    assert "Microsoft Excel" in skill_names
    assert "Excel" not in skill_names

    # Country-only aggregates separated from topCities
    top_city_names = [c["location"] for c in locations["topCities"]]
    assert "United States" not in top_city_names
    assert top_city_names[0] == "New York, NY"

    # Career cohorts present
    role_ids = {r["id"] for r in career["roles"]}
    assert role_ids == {"data-analyst", "data-scientist", "data-engineer", "bi-analyst"}

    # Cross-check directly with SQLite
    conn = sqlite3.connect(DB_PATH)
    try:
        db_total = conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
        assert db_total == meta["totalPostings"]
    finally:
        conn.close()


def test_location_explorer_index_and_shards_consistency() -> None:
    """Verify Location Explorer index, dependent geo tree, and shard row totals."""
    idx_path = WEB_DATA_DIR / "explorer-index.json"
    assert idx_path.exists()
    idx = json.loads(idx_path.read_text(encoding="utf-8"))

    assert idx["globalSnapshot"]["totalPostings"] == 123849
    assert len(idx["skillsTable"]) == 59

    shard_dir = WEB_DATA_DIR / "explorer"
    assert shard_dir.exists()

    total_tree_rows = 0
    total_shard_rows = 0
    seen_shards: set[str] = set()

    for c_node in idx["geoTree"]:
        c_sum = sum(s["postingCount"] for s in c_node["states"])
        assert c_sum == c_node["postingCount"]
        total_tree_rows += c_node["postingCount"]

        for s_node in c_node["states"]:
            shard_file = s_node["shardFile"]
            assert shard_file not in seen_shards
            seen_shards.add(shard_file)

            shard_path = shard_dir / shard_file
            assert shard_path.exists(), f"Missing shard: {shard_path}"
            shard = json.loads(shard_path.read_text(encoding="utf-8"))
            assert len(shard["rows"]) == s_node["postingCount"]
            total_shard_rows += len(shard["rows"])

            city_sum = sum(ct["postingCount"] for ct in s_node["cities"])
            assert city_sum <= s_node["postingCount"]

    assert total_tree_rows == 123849
    assert total_shard_rows == 123849

    # Verify full state names and Austin grouping parity (1,083 exact 'Austin, TX' vs 1,085 parsed city)
    us_node = next(c for c in idx["geoTree"] if c["country"] == "United States")
    state_names = {s["state"]: s.get("stateName") for s in us_node["states"]}
    assert state_names["CA"] == "California"
    assert state_names["TX"] == "Texas"
    assert state_names["DC"] == "District of Columbia"

    tx_node = next(s for s in us_node["states"] if s["state"] == "TX")
    austin_city = next(ct for ct in tx_node["cities"] if ct["city"] == "Austin")
    assert austin_city["postingCount"] == 1085

    locations = json.loads((WEB_DATA_DIR / "locations.json").read_text(encoding="utf-8"))
    exact_austin_loc = next(
        c for c in locations["topCities"] if c["location"] == "Austin, TX"
    )
    assert exact_austin_loc["totalPostings"] == 1083

