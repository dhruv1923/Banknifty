"""
Automated verification tests for BANKQUANT Phase 3 Genuine Bank Fundamentals.
Covers Indian FY mapping, cumulative-to-standalone separation, missing-value preservation,
standalone vs consolidated isolation, point-in-time effective dates, no-look-ahead alignment,
issuer continuity boundaries, duplicate prevention, and fixture vs genuine DB isolation.
"""

from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.data.ingestion.providers.csv_provider import CSVDataProvider
from app.data.ingestion.validators import (
    AUTHENTICITY_VERIFIED_GENUINE,
    validate_fundamentals_df,
)
from app.data.storage.duckdb import DuckDBManager
from app.fundamentals.extractor import parse_xbrl_file
from app.fundamentals.indian_fy import (
    expected_quarter_end_for_label,
    format_indian_fy_quarter,
    get_indian_fy_parts,
    validate_indian_fy_label,
)
from app.fundamentals.issuer_history import (
    get_issuer_history_df,
    validate_reporting_period_against_issuer_history,
)
from app.fundamentals.point_in_time import compute_effective_date
from app.fundamentals.temporal import TemporalAlignmentEngine


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_indian_fy_mapping_exact_benchmarks():
    assert format_indian_fy_quarter(date(2024, 3, 31)) == "Q4_FY2024"
    assert format_indian_fy_quarter(date(2024, 6, 30)) == "Q1_FY2025"
    assert format_indian_fy_quarter(date(2024, 9, 30)) == "Q2_FY2025"
    assert format_indian_fy_quarter(date(2024, 12, 31)) == "Q3_FY2025"
    assert format_indian_fy_quarter(date(2025, 3, 31)) == "Q4_FY2025"

    assert get_indian_fy_parts(date(2024, 6, 30)) == ("Q1_FY2025", "FY2025", "Q1")
    assert get_indian_fy_parts(date(2025, 3, 31)) == ("Q4_FY2025", "FY2025", "Q4")
    assert expected_quarter_end_for_label("Q1_FY2025") == date(2024, 6, 30)
    assert expected_quarter_end_for_label("Q4_FY2025") == date(2025, 3, 31)

    assert validate_indian_fy_label("Q1_FY2025", date(2024, 6, 30)) is True
    assert validate_indian_fy_label("Q1_FY2024", date(2024, 6, 30)) is False


def test_point_in_time_effective_date_nse_market_close_and_holidays():
    cal = [
        date(2024, 7, 19),  # Friday
        date(2024, 7, 22),  # Monday (Saturday July 20 is holiday)
        date(2024, 7, 23),  # Tuesday
    ]
    # Weekend publication (e.g. HDFC Bank Saturday AGM/results on 2024-07-20) -> next trading day Monday
    assert compute_effective_date(date(2024, 7, 20), cal, datetime(2024, 7, 20, 14, 15)) == date(2024, 7, 22)
    # Friday before 15:30 IST close -> same session
    assert compute_effective_date(date(2024, 7, 19), cal, datetime(2024, 7, 19, 14, 45)) == date(2024, 7, 19)
    # Friday after 15:30 IST close -> next valid trading day Monday
    assert compute_effective_date(date(2024, 7, 19), cal, datetime(2024, 7, 19, 16, 10)) == date(2024, 7, 22)
    # Unknown timestamp on trading day -> conservative next trading day
    assert compute_effective_date(date(2024, 7, 19), cal, None) == date(2024, 7, 22)


def test_temporal_alignment_no_lookahead():
    df = pd.DataFrame([
        {
            "company_id": "HDFCBANK",
            "symbol": "HDFCBANK.NS",
            "fiscal_period": "Q1_FY2025",
            "reporting_period_end": date(2024, 6, 30),
            "publication_date": date(2024, 7, 20),
            "effective_date": date(2024, 7, 22),
            "net_interest_income": 29837.13,
        }
    ])
    engine = TemporalAlignmentEngine(constituent_manager=None)
    assert engine.filter_latest_available_fundamentals(df, pd.Timestamp("2024-07-19")).empty
    assert engine.filter_latest_available_fundamentals(df, pd.Timestamp("2024-07-20")).empty
    active = engine.filter_latest_available_fundamentals(df, pd.Timestamp("2024-07-22"))
    assert len(active) == 1
    assert active.iloc[0]["fiscal_period"] == "Q1_FY2025"


def test_standalone_consolidated_separation_and_fixture_rejection():
    base = {
        "symbol": "HDFCBANK.NS",
        "fiscal_period": "Q1_FY2025",
        "reporting_period_end": date(2024, 6, 30),
        "publication_date": date(2024, 7, 20),
        "effective_date": date(2024, 7, 22),
        "reporting_basis": "CONSOLIDATED",
        "source": "NSE_XBRL_REG33",
        "source_doc": "test.xml",
        "source_reference": "https://nsearchives.nseindia.com/test.xml",
        "data_checksum": "abc123",
        "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
    }
    with pytest.raises(Exception, match="non-standalone"):
        validate_fundamentals_df(pd.DataFrame([base]), allow_fixture=False)

    fix_row = dict(base, reporting_basis="STANDALONE", source="FIXTURE_INGESTION", authenticity_status="FIXTURE")
    with pytest.raises(Exception):
        validate_fundamentals_df(pd.DataFrame([fix_row]), allow_fixture=False)

    # CSVDataProvider rejects fixture tokens unless allow_fixture=True
    provider = CSVDataProvider()
    with pytest.raises(Exception):
        provider.normalize(pd.DataFrame([fix_row]), allow_fixture=False)


def test_missing_value_preservation_not_zero():
    row = {
        "ticker": "HDFCBANK",
        "reporting_period_end": "2024-06-30",
        "fiscal_period": "Q1_FY2025",
        "publication_date": "2024-07-20",
        "effective_date": "2024-07-22",
        "reporting_basis": "STANDALONE",
        "source": "NSE_XBRL_REG33",
        "source_document": "test.xml",
        "source_url": "https://nsearchives.nseindia.com/test.xml",
        "profit_after_tax": 16174.75,
        "ROE": np.nan,
        "NIM": np.nan,
        "dividend_per_share": np.nan,
    }
    norm = CSVDataProvider().normalize(pd.DataFrame([row]), allow_fixture=False)
    assert norm.loc[0, "profit_after_tax"] == pytest.approx(16174.75)
    assert pd.isna(norm.loc[0, "roe"])
    assert pd.isna(norm.loc[0, "nim"])
    assert pd.isna(norm.loc[0, "dividend_per_share"])


def test_issuer_history_listing_and_merger_boundaries():
    iss_df = get_issuer_history_df()
    assert iss_df["ticker"].nunique() == 15

    assert validate_reporting_period_against_issuer_history("AUBANK", date(2017, 3, 31)) is False
    assert validate_reporting_period_against_issuer_history("AUBANK", date(2017, 6, 30)) is True

    assert validate_reporting_period_against_issuer_history("BANDHANBNK", date(2017, 12, 31)) is False
    assert validate_reporting_period_against_issuer_history("BANDHANBNK", date(2018, 3, 31)) is True

    assert validate_reporting_period_against_issuer_history("IDFCFIRSTB", date(2016, 3, 31)) is True
    assert validate_reporting_period_against_issuer_history("IDFCFIRSTB", date(2019, 3, 31)) is True
    idfc_rows = iss_df[iss_df["ticker"] == "IDFCFIRSTB"].sort_values("valid_from")
    assert any("IDFC Bank" in n for n in idfc_rows["issuer_name"])
    assert any("IDFC First Bank" in n for n in idfc_rows["issuer_name"])


def test_xbrl_cumulative_vs_standalone_separation():
    # Use cached genuine HDFCBANK Q4 XBRL if available to verify OneD vs FourD separation
    xbrl_dir = REPO_ROOT / "data" / "raw" / "fundamentals" / "nse_xbrl" / "HDFCBANK"
    if not xbrl_dir.exists():
        pytest.skip("Raw XBRL cache not present")
    xml_files = sorted(xbrl_dir.glob("*.xml"))
    if not xml_files:
        pytest.skip("No HDFCBANK XML files cached")
    # Pick any file that has FourD CUMULATIVE_12M (Q4) and confirm raw_items preserves both scopes separately
    found_4d = False
    for xp in xml_files:
        parsed = parse_xbrl_file(xp)
        if parsed and parsed.get("cumulative_period_type") == "CUMULATIVE_12M":
            raw_ptypes = {r["period_type"] for r in parsed["raw_items"]}
            assert "CUMULATIVE_12M" in raw_ptypes
            assert parsed["cumulative"]  # Full-year standalone figures preserved separately
            found_4d = True
            break
    assert found_4d


def test_phase3_csv_and_duckdb_production_integrity():
    q_csv = REPO_ROOT / "fundamentals" / "bank_fundamentals_quarterly.csv"
    gen_db_path = REPO_ROOT / "data" / "processed" / "research_bank_genuine.duckdb"
    fix_db_path = REPO_ROOT / "data" / "processed" / "research_bank.duckdb"
    if not (q_csv.exists() and gen_db_path.exists()):
        pytest.skip("Phase 3 outputs or genuine DuckDB not yet materialized")

    q_df = pd.read_csv(q_csv)
    assert len(q_df) >= 700
    assert q_df["ticker"].nunique() == 15
    assert int(q_df.duplicated(["ticker", "fiscal_period"]).sum()) == 0
    assert int((q_df["reporting_basis"] != "STANDALONE").sum()) == 0
    assert int((pd.to_datetime(q_df["publication_date"]) < pd.to_datetime(q_df["reporting_period_end"])).sum()) == 0
    assert int((pd.to_datetime(q_df["effective_date"]) < pd.to_datetime(q_df["publication_date"])).sum()) == 0

    gen_db = DuckDBManager(str(gen_db_path), read_only=True)
    try:
        n_obs = int(gen_db.fetch_df("SELECT COUNT(*) AS n FROM fundamental_observations").iloc[0]["n"])
        n_prices = int(gen_db.fetch_df("SELECT COUNT(*) AS n FROM prices").iloc[0]["n"])
        n_bench = int(gen_db.fetch_df("SELECT COUNT(*) AS n FROM benchmarks").iloc[0]["n"])
        srcs = set(gen_db.fetch_df("SELECT DISTINCT source FROM fundamental_observations")["source"])
        assert n_obs == len(q_df)
        assert n_prices == 80779
        assert n_bench == 4729
        assert "FIXTURE_INGESTION" not in srcs
    finally:
        gen_db.close()

    if fix_db_path.exists():
        fix_db = DuckDBManager(str(fix_db_path), read_only=True)
        try:
            n_fix_comp = int(fix_db.fetch_df("SELECT COUNT(*) AS n FROM companies").iloc[0]["n"])
            n_fix_obs = int(fix_db.fetch_df("SELECT COUNT(*) AS n FROM fundamental_observations").iloc[0]["n"])
            assert n_fix_comp == 14
            assert n_fix_obs == 616
        finally:
            fix_db.close()
