import math
from datetime import date
import numpy as np
import pandas as pd
import pytest

from app.api.services import (
    _compute_price_metrics,
    _compute_return_series_metrics,
    compute_portfolio_analysis,
    get_market_overview,
)
from app.portfolio.analytics import (
    compute_max_drawdown_from_prices,
    compute_max_drawdown_from_returns,
    compute_rebalance_turnover,
    compute_weighted_portfolio_return,
    drift_weights,
    normalize_portfolio_weights,
)
from app.portfolio.sorting import PortfolioSortingEngine
from app.returns.calculator import ReturnCalculator


# ---------------------------------------------------------------------------
# 1. Independent Reference Helpers (separate from production implementation)
# ---------------------------------------------------------------------------
def _ref_max_drawdown_from_returns(rets: list[float]) -> float:
    wealth = [1.0]
    for r in rets:
        wealth.append(wealth[-1] * (1.0 + r))
    peak = wealth[0]
    worst = 0.0
    for w in wealth:
        peak = max(peak, w)
        dd = (w / peak) - 1.0
        worst = min(worst, dd)
    return worst


def _ref_sharpe_from_returns(rets: list[float], periods_per_year: float, rf_annual: float) -> float:
    n = len(rets)
    mean_r = sum(rets) / n
    var_r = sum((r - mean_r) ** 2 for r in rets) / (n - 1)
    std_r = math.sqrt(var_r)
    rf_p = (1.0 + rf_annual) ** (1.0 / periods_per_year) - 1.0
    return ((mean_r - rf_p) / std_r) * math.sqrt(periods_per_year)


# ---------------------------------------------------------------------------
# 2. Maximum Drawdown Validation
# ---------------------------------------------------------------------------
def test_max_drawdown_immediate_first_period_loss():
    # Price series peaking on day 0: 100 -> 80 -> 90 => -20% drawdown
    m_px = _compute_price_metrics(pd.Series([100.0, 80.0, 90.0]), rf_annual=0.065)
    assert m_px["max_drawdown_pct"] == pytest.approx(-20.0, abs=1e-6)

    # Return series with immediate first-period loss: [-20%, +12.5%] => -20% drawdown
    m_ret = _compute_return_series_metrics([-0.20, 0.125], periods_per_year=4.0, rf_annual=0.065)
    assert m_ret["max_drawdown_pct"] == pytest.approx(-20.0, abs=1e-6)
    assert compute_max_drawdown_from_returns([-0.20, 0.125]) == pytest.approx(-0.20, abs=1e-9)


def test_max_drawdown_gain_then_loss_and_multiple_peaks():
    # +20% (120), -25% (90), +20% (108) => -25% DD
    rets_1 = [0.20, -0.25, 0.20]
    expected_1 = _ref_max_drawdown_from_returns(rets_1) * 100.0
    m_1 = _compute_return_series_metrics(rets_1)
    assert m_1["max_drawdown_pct"] == pytest.approx(expected_1, abs=0.01)

    # Multiple peaks: 100 -> 120 -> 102 (-15%) -> 130 -> 91 (-30%) -> 110
    prices = pd.Series([100.0, 120.0, 102.0, 130.0, 91.0, 110.0])
    m_px = _compute_price_metrics(prices)
    assert m_px["max_drawdown_pct"] == pytest.approx(-30.0, abs=0.01)


def test_max_drawdown_continuous_gains_flat_empty_single_missing_large_loss():
    # Continuous gains -> 0.0%
    assert _compute_price_metrics(pd.Series([100.0, 110.0, 121.0, 133.1]))["max_drawdown_pct"] == 0.0
    assert _compute_return_series_metrics([0.05, 0.03, 0.08, 0.02])["max_drawdown_pct"] == 0.0

    # Flat series -> 0.0%
    assert _compute_price_metrics(pd.Series([100.0, 100.0, 100.0]))["max_drawdown_pct"] == 0.0
    assert _compute_return_series_metrics([0.0, 0.0, 0.0])["max_drawdown_pct"] == 0.0

    # Empty series -> None
    empty_px = _compute_price_metrics(pd.Series([], dtype=float))
    assert empty_px["max_drawdown_pct"] is None
    empty_ret = _compute_return_series_metrics([])
    assert empty_ret["max_drawdown_pct"] is None

    # Single observation
    single_px = _compute_price_metrics(pd.Series([125.0]))
    assert single_px["max_drawdown_pct"] is None
    assert single_px["start_price"] == 125.0
    single_ret = _compute_return_series_metrics([-0.15])
    assert single_ret["max_drawdown_pct"] == pytest.approx(-15.0, abs=0.01)
    assert single_ret["volatility_pct"] is None
    assert single_ret["sharpe_ratio"] is None

    # Missing observations in price series -> peak 100 to 80 is still -20%
    gapped_px = _compute_price_metrics(pd.Series([100.0, np.nan, 80.0, 90.0]))
    assert gapped_px["max_drawdown_pct"] == pytest.approx(-20.0, abs=0.01)

    # Large negative returns (-90% then +50%) -> -90% DD
    large_neg = _compute_return_series_metrics([-0.90, 0.50])
    assert large_neg["max_drawdown_pct"] == pytest.approx(-90.0, abs=0.01)
    assert compute_max_drawdown_from_prices(pd.Series([100.0, 5.0, 10.0])) == pytest.approx(-0.95, abs=1e-9)


# ---------------------------------------------------------------------------
# 3. Sharpe Ratio and Volatility Edge Cases
# ---------------------------------------------------------------------------
def test_sharpe_normal_positive_and_negative_returns():
    q_rets = [0.10, -0.05, 0.08, 0.02]
    m = _compute_return_series_metrics(q_rets, periods_per_year=4.0, rf_annual=0.065)
    exp_sharpe = _ref_sharpe_from_returns(q_rets, 4.0, 0.065)
    assert m["sharpe_ratio"] == pytest.approx(round(exp_sharpe, 3), abs=1e-6)

    # Negative return series -> negative Sharpe
    neg_rets = [-0.08, -0.03, -0.10, -0.01]
    m_neg = _compute_return_series_metrics(neg_rets, periods_per_year=4.0, rf_annual=0.065)
    exp_neg_sharpe = _ref_sharpe_from_returns(neg_rets, 4.0, 0.065)
    assert m_neg["sharpe_ratio"] < 0.0
    assert m_neg["sharpe_ratio"] == pytest.approx(round(exp_neg_sharpe, 3), abs=1e-6)

    # Daily price series with positive noisy growth -> independent check
    prices = pd.Series([100.0, 102.0, 101.0, 104.0, 103.5, 106.0])
    daily_rets = prices.pct_change().dropna().tolist()
    m_px = _compute_price_metrics(prices, rf_annual=0.065)
    exp_px_sharpe = _ref_sharpe_from_returns(daily_rets, 252.0, 0.065)
    assert m_px["sharpe_ratio"] == pytest.approx(round(exp_px_sharpe, 3), abs=1e-6)


def test_sharpe_zero_and_near_zero_volatility_never_explodes():
    # Constant prices -> 0 vol, None Sharpe
    m_flat = _compute_price_metrics(pd.Series([100.0, 100.0, 100.0, 100.0]), rf_annual=0.065)
    assert m_flat["volatility_pct"] == 0.0
    assert m_flat["sharpe_ratio"] is None

    # Exact constant return series -> 0 vol, None Sharpe
    m_const_ret = _compute_return_series_metrics([0.03, 0.03, 0.03, 0.03], periods_per_year=4.0, rf_annual=0.065)
    assert m_const_ret["volatility_pct"] == 0.0
    assert m_const_ret["sharpe_ratio"] is None

    # Near-zero float64 rounding volatility (previously produced 8.49e13)
    r_d = (1.21 ** (1.0 / 252.0)) - 1.0
    p_253 = pd.Series([100.0 * ((1.0 + r_d) ** i) for i in range(253)])
    m_253 = _compute_price_metrics(p_253, rf_annual=0.065)
    assert m_253["period_return_pct"] == pytest.approx(21.0, abs=0.01)
    assert m_253["annualized_return_pct"] == pytest.approx(21.0, abs=0.01)
    assert m_253["volatility_pct"] == 0.0
    assert m_253["sharpe_ratio"] is None


def test_sharpe_rf_exceeds_returns_insufficient_and_nan():
    # Risk-free rate (8% p.a.) > returns (~1% quarterly -> ~4% p.a.) => negative Sharpe
    low_rets = [0.01, 0.012, 0.008, 0.01]
    m_rf = _compute_return_series_metrics(low_rets, periods_per_year=4.0, rf_annual=0.08)
    assert m_rf["sharpe_ratio"] < 0.0
    assert m_rf["sharpe_ratio"] == pytest.approx(round(_ref_sharpe_from_returns(low_rets, 4.0, 0.08), 3), abs=1e-6)

    # Insufficient observations (2 prices = 1 daily return; 1 period return)
    m_2px = _compute_price_metrics(pd.Series([100.0, 110.0]))
    assert m_2px["period_return_pct"] == 10.0
    assert m_2px["volatility_pct"] is None
    assert m_2px["sharpe_ratio"] is None

    # Missing / Inf returns safely filtered
    m_nan = _compute_return_series_metrics([0.05, float("nan"), float("inf"), -0.02, 0.04], periods_per_year=4.0, rf_annual=0.065)
    assert m_nan["sharpe_ratio"] == pytest.approx(round(_ref_sharpe_from_returns([0.05, -0.02, 0.04], 4.0, 0.065), 3), abs=1e-6)


# ---------------------------------------------------------------------------
# 4. Portfolio Returns, Weight Normalization & Missing-Day Integrity
# ---------------------------------------------------------------------------
def test_weight_normalization_and_weighted_returns():
    w = normalize_portfolio_weights({"A": 2.0, "B": 3.0, "C": 5.0})
    assert w.sum() == pytest.approx(1.0)
    assert w["A"] == pytest.approx(0.2)
    assert w["B"] == pytest.approx(0.3)
    assert w["C"] == pytest.approx(0.5)

    # Reject invalid weights
    with pytest.raises(ValueError):
        normalize_portfolio_weights({"A": -0.2, "B": 1.2})
    with pytest.raises(ValueError):
        normalize_portfolio_weights({"A": 0.0, "B": 0.0})
    with pytest.raises(ValueError):
        normalize_portfolio_weights({"A": float("nan"), "B": 1.0})

    # Weighted portfolio return
    rets = {"A": 0.10, "B": -0.05, "C": 0.04}
    # 0.2*0.10 + 0.3*(-0.05) + 0.5*0.04 = 0.02 - 0.015 + 0.02 = 0.025
    assert compute_weighted_portfolio_return(rets, w) == pytest.approx(0.025)

    # Missing observation is NOT silently replaced with 0.0
    rets_missing = {"A": 0.10, "B": float("nan"), "C": 0.04}
    assert compute_weighted_portfolio_return(rets_missing, w, renormalize_missing=False) is None
    # With explicit renormalization over A (0.2) and C (0.5): (0.2/0.7)*0.10 + (0.5/0.7)*0.04
    expected_renorm = (0.2 / 0.7) * 0.10 + (0.5 / 0.7) * 0.04
    assert compute_weighted_portfolio_return(rets_missing, w, renormalize_missing=True) == pytest.approx(expected_renorm)


def test_market_overview_missing_day_not_filled_with_zero_return():
    class _StubDB:
        def __init__(self):
            self.companies = pd.DataFrame([
                {"company_id": "C1", "symbol": "BANKA.NS", "isin": "I1", "company_name": "Bank A", "sector": "Fin", "industry": "Bank", "active_from": "2024-01-01", "active_to": None},
                {"company_id": "C2", "symbol": "BANKB.NS", "isin": "I2", "company_name": "Bank B", "sector": "Fin", "industry": "Bank", "active_from": "2024-01-01", "active_to": None},
            ])
            self.benchmarks = pd.DataFrame([
                {"benchmark_symbol": "^NSEBANK", "trade_date": "2024-01-01", "close_price": 100.0, "adj_close_price": 100.0},
                {"benchmark_symbol": "^NSEBANK", "trade_date": "2024-01-02", "close_price": 102.0, "adj_close_price": 102.0},
                {"benchmark_symbol": "^NSEBANK", "trade_date": "2024-01-03", "close_price": 104.0, "adj_close_price": 104.0},
                {"benchmark_symbol": "^NSEBANK", "trade_date": "2024-01-04", "close_price": 106.0, "adj_close_price": 106.0},
            ])
            # Day 2024-01-03 has NO stock prices at all (missing stock data day)
            # BANKA & BANKB both return +10% on 2024-01-02, missing on 2024-01-03, and 0% on 2024-01-04?
            # Note: on 2024-01-04, because 2024-01-03 was missing, pct_change(fill_method=None) does NOT create a fake 0% on 01-03!
            self.prices = pd.DataFrame([
                {"symbol": "BANKA.NS", "trade_date": "2024-01-01", "close_price": 100.0, "adj_close_price": 100.0, "volume": 1000},
                {"symbol": "BANKA.NS", "trade_date": "2024-01-02", "close_price": 110.0, "adj_close_price": 110.0, "volume": 1000},
                {"symbol": "BANKA.NS", "trade_date": "2024-01-04", "close_price": 110.0, "adj_close_price": 110.0, "volume": 1000},
                {"symbol": "BANKB.NS", "trade_date": "2024-01-01", "close_price": 200.0, "adj_close_price": 200.0, "volume": 1000},
                {"symbol": "BANKB.NS", "trade_date": "2024-01-02", "close_price": 220.0, "adj_close_price": 220.0, "volume": 1000},
                {"symbol": "BANKB.NS", "trade_date": "2024-01-04", "close_price": 220.0, "adj_close_price": 220.0, "volume": 1000},
            ])

        def fetch_df(self, query, params=None):
            if "FROM benchmarks" in query and "MIN(" in query:
                return pd.DataFrame([{"min_dt": "2024-01-01", "max_dt": "2024-01-04"}])
            if "FROM benchmarks" in query:
                return self.benchmarks
            if "FROM companies" in query:
                return self.companies
            if "FROM prices" in query:
                return self.prices
            return pd.DataFrame()

    ov = get_market_overview(_StubDB(), start_date="2024-01-01", end_date="2024-01-04")
    # 2024-01-03 had no stock prices -> ew_bank_daily_pct must be None (not 0.0!)
    row_03 = [r for r in ov["daily_returns"] if r["date"] == "2024-01-03"][0]
    assert row_03["ew_bank_daily_pct"] is None
    assert ov["benchmarks"]["NIFTYBANK_EW"]["period_return_pct"] == pytest.approx(10.0, abs=0.01)


# ---------------------------------------------------------------------------
# 5. Turnover & Transaction Cost Validation
# ---------------------------------------------------------------------------
def test_turnover_drift_and_no_double_counting():
    w0 = normalize_portfolio_weights({"A": 0.5, "B": 0.5})
    # Initial buy from cash -> one-way turnover = 1.0, traded notional = 1.0
    to0, not0 = compute_rebalance_turnover(None, w0)
    assert to0 == pytest.approx(1.0)
    assert not0 == pytest.approx(1.0)

    # Identical weights -> zero turnover, zero traded notional
    to_same, not_same = compute_rebalance_turnover(w0, w0)
    assert to_same == pytest.approx(0.0)
    assert not_same == pytest.approx(0.0)

    # Weight drift: A grows +20%, B stays flat 0%
    # End weights: A = 0.6/1.1 = 6/11, B = 0.5/1.1 = 5/11
    drifted = drift_weights(w0, {"A": 0.20, "B": 0.0})
    assert drifted["A"] == pytest.approx(6.0 / 11.0)
    assert drifted["B"] == pytest.approx(5.0 / 11.0)

    # Rebalance back to 50/50: sell 1/22 of A, buy 1/22 of B
    to_reb, not_reb = compute_rebalance_turnover(drifted, w0)
    assert to_reb == pytest.approx(1.0 / 22.0)   # one-way turnover = 4.545%
    assert not_reb == pytest.approx(1.0 / 11.0)  # buys + sells = 9.091%

    # Full 100% swap [1, 0] -> [0, 1]: one-way turnover = 1.0 (not 2.0!), traded notional = 2.0
    to_swap, not_swap = compute_rebalance_turnover({"A": 1.0, "B": 0.0}, {"A": 0.0, "B": 1.0})
    assert to_swap == pytest.approx(1.0)
    assert not_swap == pytest.approx(2.0)


def test_portfolio_sorting_turnover_vs_cohort_and_zero_var_tstat():
    # Same 6 stocks in identical order across 3 periods:
    # - cohort_roundtrip charges 50 bps (0.005) every period
    # - rebalance_turnover charges 50 bps on initial buy (0.005) and 0 on periods 2 & 3 => mean cost = 0.005 / 3
    rows = []
    for dt in ["2020-03-31", "2020-06-30", "2020-09-30"]:
        for idx, sym in enumerate(["B1", "B2", "B3", "B4", "B5", "B6"]):
            rows.append({"as_of_date": dt, "symbol": sym, "fac": float(idx), "ret": 0.02 * idx})
    df = pd.DataFrame(rows)

    eng = PortfolioSortingEngine()
    gross = eng.run_portfolio_sort(df, "fac", "ret", transaction_cost_bps=0.0)
    cohort_net = eng.run_portfolio_sort(df, "fac", "ret", transaction_cost_bps=50.0, cost_mode="cohort_roundtrip")
    to_net = eng.run_portfolio_sort(df, "fac", "ret", transaction_cost_bps=50.0, cost_mode="rebalance_turnover")

    t3_gross = [r for r in gross["summary"] if r["Portfolio"] == "Tercile_3"][0]
    t3_cohort = [r for r in cohort_net["summary"] if r["Portfolio"] == "Tercile_3"][0]
    t3_to = [r for r in to_net["summary"] if r["Portfolio"] == "Tercile_3"][0]
    spread_gross = [r for r in gross["summary"] if r["Portfolio"] == "Spread_T3_T1"][0]

    assert t3_gross["Mean_Return"] - t3_cohort["Mean_Return"] == pytest.approx(0.0050, abs=1e-4)
    assert t3_gross["Mean_Return"] - t3_to["Mean_Return"] == pytest.approx(0.0050 / 3.0, abs=1e-4)
    # Zero-variance returns must return None for Sharpe & Spread T_Statistic (no catastrophic cancellation warning)
    assert t3_gross["Std_Dev"] == 0.0
    assert t3_gross["Sharpe_Ratio"] is None
    assert spread_gross["T_Statistic"] is None
    assert spread_gross["P_Value"] is None


def test_compute_portfolio_analysis_turnover_cost_controlled():
    # 2 quarters, 3 stocks: B1, B2 stay in same terciles with 0% return => 0% turnover in Q2!
    # At 50 bps one-way: Q1 incurs 1.0 * 0.005 = 0.005; Q2 incurs 0.0 (0% turnover)
    class _PortStubDB:
        def fetch_df(self, query, params=None):
            return pd.DataFrame([
                {"symbol": "B1", "as_of_date": "2020-03-31", "reporting_period": "Q4_FY2020", "composite_f_score": 1.0, "future_3m_return": 0.0, "benchmark_3m_return": 0.0, "excess_12m_return": None},
                {"symbol": "B2", "as_of_date": "2020-03-31", "reporting_period": "Q4_FY2020", "composite_f_score": 2.0, "future_3m_return": 0.0, "benchmark_3m_return": 0.0, "excess_12m_return": None},
                {"symbol": "B3", "as_of_date": "2020-03-31", "reporting_period": "Q4_FY2020", "composite_f_score": 3.0, "future_3m_return": 0.0, "benchmark_3m_return": 0.0, "excess_12m_return": None},
                {"symbol": "B1", "as_of_date": "2020-06-30", "reporting_period": "Q1_FY2021", "composite_f_score": 1.0, "future_3m_return": 0.0, "benchmark_3m_return": 0.0, "excess_12m_return": None},
                {"symbol": "B2", "as_of_date": "2020-06-30", "reporting_period": "Q1_FY2021", "composite_f_score": 2.0, "future_3m_return": 0.0, "benchmark_3m_return": 0.0, "excess_12m_return": None},
                {"symbol": "B3", "as_of_date": "2020-06-30", "reporting_period": "Q1_FY2021", "composite_f_score": 3.0, "future_3m_return": 0.0, "benchmark_3m_return": 0.0, "excess_12m_return": None},
            ])

    res = compute_portfolio_analysis(_PortStubDB(), factor_col="composite_f_score", transaction_cost_bps=50.0)
    assert res["cumulative_series"][0]["ew_turnover_pct"] == 100.0
    assert res["cumulative_series"][1]["ew_turnover_pct"] == 0.0
    ew_sum = [s for s in res["strategies_summary"] if s["id"] == "Equal_Weighted"][0]
    # Only Q1 cost (-0.50%), Q2 cost = 0% -> cumulative = -0.50%, avg rebalance turnover = 0.0%
    assert ew_sum["cumulative_return_pct"] == pytest.approx(-0.50, abs=0.01)
    assert ew_sum["avg_rebalance_turnover_pct"] == 0.0


# ---------------------------------------------------------------------------
# 6. Stale-Price Handling in ReturnCalculator
# ---------------------------------------------------------------------------
def test_return_calculator_stale_price_and_calendar_lag():
    bm_df = pd.DataFrame([
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2023-03-31", "adj_close_price": 1000.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2023-07-03", "adj_close_price": 1050.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2023-10-03", "adj_close_price": 1100.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2024-04-01", "adj_close_price": 1200.0},
    ])

    # Case A: Normal weekend lag (3 days) within max_lag_days=10 -> valid returns
    px_ok = pd.DataFrame([
        {"symbol": "OK", "trade_date": "2023-03-31", "adj_close_price": 100.0},
        {"symbol": "OK", "trade_date": "2023-07-03", "adj_close_price": 110.0},
        {"symbol": "OK", "trade_date": "2023-10-03", "adj_close_price": 120.0},
        {"symbol": "OK", "trade_date": "2024-04-01", "adj_close_price": 150.0},
    ])
    rc_ok = ReturnCalculator(px_ok, bm_df, max_lag_days=10)
    out_ok = rc_ok.compute_forward_returns_for_row("OK", date(2023, 3, 31))
    assert out_ok["future_3m_return"] == pytest.approx(0.10, abs=1e-6)
    assert out_ok["future_12m_return"] == pytest.approx(0.50, abs=1e-6)
    assert out_ok["excess_12m_return"] == pytest.approx(0.30, abs=1e-6)

    # Case B: Stale price 6 months after as_of_date -> MUST return None, NOT 0.0!
    px_stale = pd.DataFrame([
        {"symbol": "STALE", "trade_date": "2023-09-29", "adj_close_price": 100.0},
        {"symbol": "STALE", "trade_date": "2024-04-01", "adj_close_price": 120.0},
    ])
    rc_stale = ReturnCalculator(px_stale, bm_df, max_lag_days=10)
    out_stale = rc_stale.compute_forward_returns_for_row("STALE", date(2023, 3, 31))
    assert out_stale["future_3m_return"] is None
    assert out_stale["future_6m_return"] is None
    assert out_stale["future_12m_return"] is None

    # Case C: Mid-horizon gap beyond max_lag_days=10 (no 3M price until 25 days late)
    px_gap = pd.DataFrame([
        {"symbol": "GAP", "trade_date": "2023-03-31", "adj_close_price": 100.0},
        {"symbol": "GAP", "trade_date": "2023-07-25", "adj_close_price": 115.0},
        {"symbol": "GAP", "trade_date": "2024-04-01", "adj_close_price": 130.0},
    ])
    rc_gap = ReturnCalculator(px_gap, bm_df, max_lag_days=10)
    out_gap = rc_gap.compute_forward_returns_for_row("GAP", date(2023, 3, 31))
    assert out_gap["future_3m_return"] is None
    assert out_gap["future_12m_return"] == pytest.approx(0.30, abs=1e-6)

    # Case D: Zero / non-positive prices rejected
    px_zero = pd.DataFrame([
        {"symbol": "ZERO", "trade_date": "2023-03-31", "adj_close_price": 0.0},
        {"symbol": "ZERO", "trade_date": "2023-07-01", "adj_close_price": 110.0},
    ])
    rc_zero = ReturnCalculator(px_zero, bm_df, max_lag_days=10)
    assert rc_zero.compute_forward_returns_for_row("ZERO", date(2023, 3, 31))["future_3m_return"] is None
