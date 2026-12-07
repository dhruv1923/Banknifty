import pandas as pd
from app.universe.constituents import ConstituentManager, CONSTITUENT_HISTORY_SEEDS

def test_survivorship_bias_prevention():
    df = pd.DataFrame(CONSTITUENT_HISTORY_SEEDS)
    mgr = ConstituentManager(df)

    # Yes Bank was active constituent in 2018
    assert mgr.is_eligible("YESBANK.NS", pd.Timestamp("2018-06-01")) is True

    # Yes Bank was excluded in March 2020, so it must NOT be eligible in 2021
    assert mgr.is_eligible("YESBANK.NS", pd.Timestamp("2021-06-01")) is False

    # AU Small Finance Bank was included in March 2021
    assert mgr.is_eligible("AUBANK.NS", pd.Timestamp("2018-06-01")) is False
    assert mgr.is_eligible("AUBANK.NS", pd.Timestamp("2022-06-01")) is True
