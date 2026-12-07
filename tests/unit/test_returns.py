from datetime import date
import pandas as pd
from app.returns.calculator import ReturnCalculator

def test_return_calculator():
    prices_data = [
        {"symbol": "HDFCBANK.NS", "trade_date": "2020-01-01", "adj_close_price": 100.0},
        {"symbol": "HDFCBANK.NS", "trade_date": "2020-04-01", "adj_close_price": 110.0},
        {"symbol": "HDFCBANK.NS", "trade_date": "2020-07-01", "adj_close_price": 120.0},
        {"symbol": "HDFCBANK.NS", "trade_date": "2021-01-01", "adj_close_price": 130.0},
    ]
    bm_data = [
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2020-01-01", "adj_close_price": 30000.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2020-04-01", "adj_close_price": 31500.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2020-07-01", "adj_close_price": 33000.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2021-01-01", "adj_close_price": 36000.0},
    ]

    calc = ReturnCalculator(pd.DataFrame(prices_data), pd.DataFrame(bm_data))
    res = calc.compute_forward_returns_for_row("HDFCBANK.NS", date(2020, 1, 1))

    assert res["future_3m_return"] == 0.10
    assert res["future_12m_return"] == 0.30
    assert res["benchmark_12m_return"] == 0.20
    assert res["excess_12m_return"] == 0.10
