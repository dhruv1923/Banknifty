from datetime import date, timedelta
import pytest
import pandas as pd
from app.fundamentals.temporal import TemporalAlignmentEngine
from app.universe.constituents import ConstituentManager, CONSTITUENT_HISTORY_SEEDS
from app.core.exceptions import LookAheadError

def test_no_lookahead_validation():
    constituent_mgr = ConstituentManager(pd.DataFrame(CONSTITUENT_HISTORY_SEEDS))
    engine = TemporalAlignmentEngine(constituent_mgr)

    pub_date = date(2022, 8, 14)
    eff_date = date(2022, 8, 15)
    pred_date_invalid = date(2022, 7, 1) # Trying to predict returns starting July 1st using Aug 15 info
    pred_date_valid = date(2022, 9, 1)   # Valid prediction date after info publication

    # Should raise LookAheadError for invalid prediction date
    with pytest.raises(LookAheadError):
        engine.validate_no_lookahead(eff_date, pred_date_invalid)

    # Should pass without error for valid prediction date
    engine.validate_no_lookahead(eff_date, pred_date_valid)

def test_temporal_cutoff_filtering():
    constituent_mgr = ConstituentManager(pd.DataFrame(CONSTITUENT_HISTORY_SEEDS))
    engine = TemporalAlignmentEngine(constituent_mgr)

    data = [
        {"symbol": "HDFCBANK.NS", "fiscal_period": "Q1_FY2023", "effective_date": "2022-08-15", "roa": 2.1},
        {"symbol": "HDFCBANK.NS", "fiscal_period": "Q2_FY2023", "effective_date": "2022-11-15", "roa": 2.2},
    ]
    df = pd.DataFrame(data)

    # As of Sept 1, 2022, only Q1_FY2023 should be selected
    filtered = engine.filter_latest_available_fundamentals(df, pd.Timestamp("2022-09-01"))
    assert len(filtered) == 1
    assert filtered.iloc[0]["fiscal_period"] == "Q1_FY2023"
