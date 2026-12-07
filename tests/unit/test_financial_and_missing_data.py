import pandas as pd
import numpy as np
from datetime import date

from app.returns.calculator import ReturnCalculator
from app.features.builder import FeatureBuilder
from app.portfolio.sorting import PortfolioSortingEngine
from app.econometrics.correlation import CorrelationAnalyzer
from app.econometrics.models import PanelEconometricEngine
from app.core.validation.quality import DataQualityEngine


def test_return_calculator_missing_data():
    prices_data = [
        {"symbol": "HDFCBANK.NS", "trade_date": "2020-01-01", "adj_close_price": 100.0},
        {"symbol": "HDFCBANK.NS", "trade_date": "2020-04-01", "adj_close_price": 110.0},
    ]
    bm_data = [
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2020-01-01", "adj_close_price": 30000.0},
        {"benchmark_symbol": "^NSEBANK", "trade_date": "2020-04-01", "adj_close_price": 31500.0},
    ]
    calc = ReturnCalculator(pd.DataFrame(prices_data), pd.DataFrame(bm_data))
    res = calc.compute_forward_returns_for_row("HDFCBANK.NS", date(2020, 1, 1))
    assert res["future_3m_return"] == 0.10
    assert res["excess_3m_return"] == 0.05
    # 12M price is missing, must return None cleanly instead of raising
    assert res["future_12m_return"] is None
    assert res["excess_12m_return"] is None

    # Unknown symbol returns None safely
    missing_sym = calc.compute_forward_returns_for_row("UNKNOWN.NS", date(2020, 1, 1))
    assert missing_sym["future_3m_return"] is None


def test_feature_builder_composite_score_and_missing_values():
    df = pd.DataFrame([
        {"symbol": "A", "eps": 10.0, "advances": 100.0, "deposits": 120.0, "book_value_per_share": 50.0, "roa": 2.0, "roe": 18.0, "nim": 4.2, "nnpa_ratio": 0.4, "crar": 18.0},
        {"symbol": "B", "eps": 5.0, "advances": 100.0, "deposits": 120.0, "book_value_per_share": 50.0, "roa": 0.6, "roe": 7.0, "nim": 2.8, "nnpa_ratio": 3.5, "crar": 13.0},
        {"symbol": "C", "eps": 8.0, "advances": 100.0, "deposits": 120.0, "book_value_per_share": 50.0, "roa": np.nan, "roe": 12.0, "nim": 3.5, "nnpa_ratio": 1.2, "crar": 16.0},
    ])
    out = FeatureBuilder().build_features_for_panel(df)
    assert "composite_f_score" in out.columns
    assert out["composite_f_score"].isna().sum() == 0
    # Bank A (strongest fundamentals, lowest NNPA) must rank above Bank B
    assert out.loc[0, "composite_f_score"] > out.loc[1, "composite_f_score"]


def test_portfolio_sorting_with_transaction_costs():
    rows = []
    for dt in ["2020-03-31", "2020-06-30", "2020-09-30"]:
        for idx, sym in enumerate(["B1", "B2", "B3", "B4", "B5", "B6"]):
            rows.append({
                "as_of_date": dt,
                "symbol": sym,
                "composite_f_score": float(idx),
                "excess_12m_return": 0.02 * idx,
            })
    df = pd.DataFrame(rows)
    engine = PortfolioSortingEngine()
    gross = engine.run_portfolio_sort(df, factor_col="composite_f_score", return_col="excess_12m_return", transaction_cost_bps=0.0)
    net = engine.run_portfolio_sort(df, factor_col="composite_f_score", return_col="excess_12m_return", transaction_cost_bps=50.0)

    t3_gross = [r for r in gross["summary"] if r["Portfolio"] == "Tercile_3"][0]["Mean_Return"]
    t3_net = [r for r in net["summary"] if r["Portfolio"] == "Tercile_3"][0]["Mean_Return"]
    assert t3_gross > t3_net
    assert round(t3_gross - t3_net, 4) == 0.0050


def test_correlation_and_panel_econometrics():
    np.random.seed(42)
    dates = pd.date_range("2020-03-31", periods=10, freq="QE")
    records = []
    for sym in ["BANK1", "BANK2", "BANK3", "BANK4"]:
        for dt in dates:
            roa = np.random.uniform(0.5, 2.0)
            nnpa = np.random.uniform(0.3, 3.0)
            ret = 0.05 * roa - 0.08 * nnpa + np.random.normal(0, 0.01)
            records.append({
                "symbol": sym,
                "as_of_date": dt,
                "roa": roa,
                "nnpa_ratio": nnpa,
                "excess_12m_return": ret,
            })
    df = pd.DataFrame(records)

    corr_p, p_p = CorrelationAnalyzer().compute_correlation_matrix(df, ["roa", "nnpa_ratio", "excess_12m_return"], method="pearson")
    corr_s, _ = CorrelationAnalyzer().compute_correlation_matrix(df, ["roa", "nnpa_ratio", "excess_12m_return"], method="spearman")
    assert corr_p.loc["roa", "roa"] == 1.0
    assert corr_s.loc["nnpa_ratio", "nnpa_ratio"] == 1.0
    assert p_p.loc["nnpa_ratio", "excess_12m_return"] < 0.05

    res_ols = PanelEconometricEngine().fit_model(df, "excess_12m_return", ["roa", "nnpa_ratio"], model_type="pooled_ols", cov_type="robust")
    res_fe = PanelEconometricEngine().fit_model(df, "excess_12m_return", ["roa", "nnpa_ratio"], model_type="twoway_fe", cov_type="clustered")
    assert res_ols["nobs"] == 40
    assert res_fe["nobs"] == 40
    assert len(res_fe["coefficients"]) == 2


def test_data_quality_audit_flags_anomalies(tmp_path):
    df = pd.DataFrame([
        {"symbol": "HDFCBANK.NS", "as_of_date": "2024-03-31", "crar": -2.0, "gnpa_ratio": 1.5},
        {"symbol": "HDFCBANK.NS", "as_of_date": "2024-03-31", "crar": 17.0, "gnpa_ratio": 105.0},
    ])
    report = DataQualityEngine().audit_dataset(df, output_dir=str(tmp_path))
    assert report["duplicate_observations"] == 1
    assert len(report["anomalies_detected"]) == 2
    assert report["quality_score"] < 80.0
