from datetime import date
import numpy as np
import pandas as pd
import pytest

from app.core.exceptions import AuthenticityViolationError, DataQualityError
from app.data.ingestion.providers.csv_provider import CSVDataProvider
from app.data.ingestion.validators import (
    AUTHENTICITY_SIMULATED_FIXTURE,
    AUTHENTICITY_VERIFIED_GENUINE,
    enforce_mode_separation,
    validate_benchmark_prices_df,
    validate_fundamentals_df,
    validate_stock_prices_df,
    validate_trading_calendar_against_exchange,
)
from app.data.storage.duckdb import DuckDBManager
from app.features.builder import FeatureBuilder
from app.fundamentals.indian_fy import format_indian_fy_quarter, validate_indian_fy_label
from scripts.run_analysis import run_pipeline


def test_mode_separation_blocks_cross_database_writes():
    with pytest.raises(AuthenticityViolationError):
        enforce_mode_separation("genuine", "data/processed/research_bank.duckdb")

    with pytest.raises(AuthenticityViolationError):
        enforce_mode_separation("fixture", "data/processed/research_bank_genuine.duckdb")

    assert enforce_mode_separation("genuine", "data/processed/research_bank_genuine.duckdb").name == "research_bank_genuine.duckdb"
    assert enforce_mode_separation("fixture", "data/processed/research_bank.duckdb").name == "research_bank.duckdb"


def test_indian_fy_quarter_conventions():
    assert format_indian_fy_quarter(date(2024, 3, 31)) == "Q4_FY2024"
    assert format_indian_fy_quarter(date(2024, 6, 30)) == "Q1_FY2025"
    assert format_indian_fy_quarter(date(2024, 9, 30)) == "Q2_FY2025"
    assert format_indian_fy_quarter(date(2024, 12, 31)) == "Q3_FY2025"
    assert format_indian_fy_quarter(date(2025, 3, 31)) == "Q4_FY2025"

    # Rejects the old fixture bug where 2024-06-30 was labeled Q1_FY2024
    assert validate_indian_fy_label("Q1_FY2025", date(2024, 6, 30)) is True
    assert validate_indian_fy_label("Q1_FY2024", date(2024, 6, 30)) is False


def test_stock_validator_rejects_fixture_pre_ipo_and_holidays():
    # Rejects simulated/fixture source in genuine mode
    fixture_df = pd.DataFrame([
        {
            "symbol": "HDFCBANK.NS",
            "trade_date": "2024-03-28",
            "close_price": 1447.9,
            "adj_close_price": 1447.9,
            "volume": 1000000,
            "source": "FIXTURE_INGESTION",
        }
    ])
    with pytest.raises(AuthenticityViolationError):
        validate_stock_prices_df(fixture_df, allow_fixture=False)

    # Rejects pre-IPO BANDHANBNK (before 2018-03-27), weekend (2024-03-30), and Jan 26 holiday (2024-01-26)
    mixed_df = pd.DataFrame([
        {"symbol": "BANDHANBNK.NS", "trade_date": "2017-05-10", "close_price": 400.0, "adj_close_price": 400.0, "volume": 10000, "source": "YAHOO_FINANCE_API"},
        {"symbol": "HDFCBANK.NS", "trade_date": "2024-01-26", "close_price": 1430.0, "adj_close_price": 1430.0, "volume": 10000, "source": "YAHOO_FINANCE_API"},
        {"symbol": "HDFCBANK.NS", "trade_date": "2024-03-30", "close_price": 1445.0, "adj_close_price": 1445.0, "volume": 10000, "source": "YAHOO_FINANCE_API"},
        {"symbol": "HDFCBANK.NS", "trade_date": "2024-03-28", "close_price": 1447.9, "adj_close_price": 1447.9, "volume": 10000, "source": "YAHOO_FINANCE_API"},
    ])
    valid, reasons = validate_stock_prices_df(mixed_df, allow_fixture=False)
    assert len(valid) == 1
    assert valid.iloc[0]["symbol"] == "HDFCBANK.NS"
    assert len(reasons) >= 2


def test_csv_fundamentals_validation_and_missing_preservation(tmp_path):
    csv_file = tmp_path / "genuine_sample.csv"
    pd.DataFrame([
        {
            "symbol": "HDFCBANK.NS",
            "fiscal_period": "Q4_FY2024",
            "reporting_period_end": "2024-03-31",
            "publication_date": "2024-04-20",
            "source": "NSE_XBRL_REG33",
            "source_doc": "HDFCBANK_Q4FY24_Results.pdf",
            "roa": 1.96,
            "roe": 15.4,
            "nim": 3.44,
            "gnpa_ratio": 1.24,
            "nnpa_ratio": 0.33,
            "crar": 18.8,
            "casa_ratio": np.nan,  # Intentionally missing -> must remain NaN!
        }
    ]).to_csv(csv_file, index=False)

    provider = CSVDataProvider()
    raw = provider.fetch(str(csv_file))
    norm = provider.normalize(raw, allow_fixture=False)
    assert len(norm) == 1
    assert norm.iloc[0]["authenticity_status"] == AUTHENTICITY_VERIFIED_GENUINE
    assert pd.isna(norm.iloc[0]["casa_ratio"])
    assert pd.isna(norm.iloc[0]["cost_to_income_ratio"])

    # Rejects fixture label or wrong Indian FY label
    bad_fy = raw.copy()
    bad_fy["fiscal_period"] = "Q1_FY2024"  # Wrong for 2024-03-31
    with pytest.raises(DataQualityError):
        validate_fundamentals_df(bad_fy, allow_fixture=False)

    bad_src = raw.copy()
    bad_src["source"] = "FIXTURE_INGESTION"
    with pytest.raises(AuthenticityViolationError):
        validate_fundamentals_df(bad_src, allow_fixture=False)


def test_feature_builder_strict_pe_pb_and_no_imputation():
    panel = pd.DataFrame([
        {"symbol": "HDFCBANK.NS", "as_of_date": "2024-03-31", "eps": 20.0, "book_value_per_share": 500.0, "advances": 100.0, "deposits": 120.0, "roa": 1.9, "roe": 15.0, "nim": 3.4, "nnpa_ratio": 0.3, "crar": 18.8},
        {"symbol": "HDFCBANK.NS", "as_of_date": "2024-06-30", "eps": 21.0, "book_value_per_share": 515.0, "advances": 105.0, "deposits": 125.0, "roa": 1.9, "roe": 15.1, "nim": 3.4, "nnpa_ratio": 0.3, "crar": 18.9},
        {"symbol": "HDFCBANK.NS", "as_of_date": "2024-09-30", "eps": 22.0, "book_value_per_share": 530.0, "advances": 110.0, "deposits": 130.0, "roa": 1.9, "roe": 15.2, "nim": 3.5, "nnpa_ratio": 0.3, "crar": 19.0},
        {"symbol": "HDFCBANK.NS", "as_of_date": "2024-12-31", "eps": 23.0, "book_value_per_share": 550.0, "advances": 115.0, "deposits": 135.0, "roa": 1.95, "roe": 15.3, "nim": 3.5, "nnpa_ratio": 0.3, "crar": 19.1},
    ])
    # Include a future price (2025-01-15) to verify point-in-time price lookup ignores future prices
    prices = pd.DataFrame([
        {"symbol": "HDFCBANK.NS", "trade_date": "2024-03-28", "adj_close_price": 1500.0},
        {"symbol": "HDFCBANK.NS", "trade_date": "2024-12-31", "adj_close_price": 1650.0},
        {"symbol": "HDFCBANK.NS", "trade_date": "2025-01-15", "adj_close_price": 9999.0},
    ])
    out = FeatureBuilder().build_features_for_panel(panel, prices_df=prices, strict_missing=True)
    # Row 0: close=1500, bvps=500 -> P/B = 3.0; <4 quarters so P/E & YoY growth must stay NaN!
    assert out.loc[0, "pb_ratio"] == 3.0
    assert pd.isna(out.loc[0, "pe_ratio"])
    assert pd.isna(out.loc[0, "eps_growth_yoy"])

    # Row 3 (2024-12-31): close=1650 (NOT 9999!), bvps=550 -> P/B = 3.0; TTM EPS = 20+21+22+23 = 86 -> P/E = 1650/86 = 19.19
    assert out.loc[3, "pb_ratio"] == 3.0
    assert out.loc[3, "pe_ratio"] == round(1650.0 / 86.0, 2)


def test_genuine_pipeline_blocks_contaminated_duckdb(tmp_path):
    contaminated_db = tmp_path / "test_genuine_contaminated.duckdb"
    db = DuckDBManager(str(contaminated_db))
    db.init_tables(include_provenance_cols=True)
    db.insert_df("prices", pd.DataFrame([{
        "price_id": "PRC_FAKE",
        "symbol": "HDFCBANK.NS",
        "trade_date": date(2024, 3, 28),
        "close_price": 1500.0,
        "adj_close_price": 1500.0,
        "volume": 1000,
        "source": "FIXTURE_INGESTION",
        "authenticity_status": AUTHENTICITY_SIMULATED_FIXTURE,
    }]))
    db.insert_df("benchmarks", pd.DataFrame([{
        "benchmark_id": "BM_FAKE",
        "benchmark_symbol": "^NSEBANK",
        "trade_date": date(2024, 3, 28),
        "close_price": 47000.0,
        "adj_close_price": 47000.0,
        "source": "YAHOO_FINANCE_API",
        "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
    }]))
    db.insert_df("fundamental_observations", pd.DataFrame([{
        "obs_id": "OBS_1",
        "company_id": "CMP_HDFCBANK",
        "symbol": "HDFCBANK.NS",
        "fiscal_period": "Q4_FY2024",
        "reporting_period_end": date(2024, 3, 31),
        "publication_date": date(2024, 4, 20),
        "effective_date": date(2024, 4, 21),
        "ingestion_timestamp": pd.Timestamp("2025-01-01"),
        "source": "NSE_XBRL",
        "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
    }]))
    db.close()

    with pytest.raises(AuthenticityViolationError):
        run_pipeline(mode="genuine", db_path=str(contaminated_db))


def test_exchange_calendar_corroboration_rejects_uncorroborated_dates():
    bm_df = pd.DataFrame([
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2024-03-27", "close_price": 46785.0, "adj_close_price": 46785.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2024-03-28", "close_price": 47124.6, "adj_close_price": 47124.6},
    ])
    # 2024-03-29 is Good Friday (NSE closed), 2024-03-28 is valid NSE session;
    # 2005-01-03 has 3-stock quorum (pre-^NSEBANK), 2005-01-04 has only 1 stock (rejected).
    stock_df = pd.DataFrame([
        {"symbol": "HDFCBANK.NS", "trade_date": "2024-03-28", "close_price": 723.95, "adj_close_price": 693.21, "volume": 1000},
        {"symbol": "HDFCBANK.NS", "trade_date": "2024-03-29", "close_price": 725.00, "adj_close_price": 694.00, "volume": 1000},
        {"symbol": "HDFCBANK.NS", "trade_date": "2005-01-03", "close_price": 50.0, "adj_close_price": 45.0, "volume": 1000},
        {"symbol": "SBIN.NS", "trade_date": "2005-01-03", "close_price": 60.0, "adj_close_price": 55.0, "volume": 1000},
        {"symbol": "KOTAKBANK.NS", "trade_date": "2005-01-03", "close_price": 40.0, "adj_close_price": 38.0, "volume": 1000},
        {"symbol": "HDFCBANK.NS", "trade_date": "2005-01-04", "close_price": 51.0, "adj_close_price": 46.0, "volume": 1000},
    ])
    corroborated, notes = validate_trading_calendar_against_exchange(stock_df, bm_df, min_stock_quorum=3)
    kept_dates = set(corroborated["trade_date"].astype(str))
    assert "2024-03-28" in kept_dates
    assert "2005-01-03" in kept_dates
    assert "2024-03-29" not in kept_dates
    assert "2005-01-04" not in kept_dates
    assert len(notes) == 1
