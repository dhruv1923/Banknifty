import json
import warnings

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from scipy import stats
from statsmodels.stats.outliers_influence import variance_inflation_factor

from app.api.main import app
from app.econometrics.correlation import CorrelationAnalyzer
from app.econometrics.descriptive import DescriptiveAnalyzer
from app.econometrics.multicollinearity import MulticollinearityAnalyzer
from app.econometrics.robustness import RobustnessSuite

client = TestClient(app)


def _assert_strict_json(payload) -> None:
    dumped = json.dumps(payload, allow_nan=False)
    assert "NaN" not in dumped
    assert "Infinity" not in dumped


def _make_synthetic_panel(seed: int = 123) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    banks = [f"BANK{i}.NS" for i in range(1, 9)]
    dates = pd.date_range("2017-03-31", "2024-12-31", freq="QE")
    rows = []
    for bi, bank in enumerate(banks):
        bank_fe = (bi - 3.5) * 0.015
        for dt in dates:
            roa = float(0.8 + 0.08 * bi + rng.normal(0.0, 0.35))
            roe = float(8.0 + 2.0 * roa + rng.normal(0.0, 1.2))
            nim = float(3.0 + 0.12 * roa + rng.normal(0.0, 0.4))
            nnpa = float(max(0.2, 2.5 - 0.5 * roa + rng.normal(0.0, 0.5)))
            crar = float(14.0 + 0.5 * roa + rng.normal(0.0, 1.0))
            casa = float(40.0 + 1.5 * nim + rng.normal(0.0, 3.0))
            ret = float(bank_fe + 0.04 * roa - 0.02 * nnpa + 0.01 * nim + rng.normal(0.0, 0.06))
            rows.append(
                {
                    "symbol": bank,
                    "as_of_date": dt.strftime("%Y-%m-%d"),
                    "roa": roa,
                    "roe": roe,
                    "nim": nim,
                    "nnpa_ratio": nnpa,
                    "crar": crar,
                    "casa_ratio": casa,
                    "excess_12m_return": ret,
                    "future_3m_return": ret * 0.3,
                }
            )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Task A: Descriptive Statistics (Unit + Live API)
# ---------------------------------------------------------------------------


def test_descriptive_analyzer_exact_moments_and_edge_cases():
    df = pd.DataFrame(
        {
            "metric": [1.0, 2.0, 4.0, 8.0, 10.0, np.nan, np.inf],
            "constant_var": [5.0, 5.0, 5.0, 5.0, 5.0, np.nan, np.nan],
            "single_var": [42.0, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
            "empty_var": [np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
        }
    )

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = DescriptiveAnalyzer().summarize_variables(
            df, ["metric", "constant_var", "single_var", "empty_var"]
        )
    assert len(caught) == 0

    by_var = res.set_index("Variable").to_dict(orient="index")
    arr = np.array([1.0, 2.0, 4.0, 8.0, 10.0])

    m = by_var["metric"]
    assert m["Count"] == 5
    assert m["Missing"] == 2
    assert m["Mean"] == pytest.approx(float(np.mean(arr)), abs=1e-4)
    assert m["Std Dev"] == pytest.approx(float(np.std(arr, ddof=1)), abs=1e-4)
    assert m["Min"] == 1.0
    assert m["Q25 (25%)"] == pytest.approx(float(np.quantile(arr, 0.25)), abs=1e-4)
    assert m["Median"] == pytest.approx(float(np.median(arr)), abs=1e-4)
    assert m["Q75 (75%)"] == pytest.approx(float(np.quantile(arr, 0.75)), abs=1e-4)
    assert m["Max"] == 10.0
    assert m["Skewness"] == pytest.approx(float(stats.skew(arr)), abs=1e-4)
    assert m["Kurtosis"] == pytest.approx(float(stats.kurtosis(arr)), abs=1e-4)

    c = by_var["constant_var"]
    assert c["Count"] == 5
    assert c["Std Dev"] == 0.0
    assert pd.isna(c["Skewness"])
    assert pd.isna(c["Kurtosis"])
    assert "Constant" in c["Status"]

    s = by_var["single_var"]
    assert s["Count"] == 1
    assert pd.isna(s["Std Dev"])
    assert pd.isna(s["Skewness"])

    e = by_var["empty_var"]
    assert e["Count"] == 0
    assert e["Missing"] == 7
    assert pd.isna(e["Mean"])


def test_descriptive_api_dynamic_filters_and_validation():
    full = client.get("/statistics/descriptive").json()
    hdfc = client.get("/statistics/descriptive?symbols=HDFCBANK.NS").json()
    recent = client.get("/statistics/descriptive?start_date=2023-01-01&end_date=2025-12-31").json()
    _assert_strict_json(full)
    _assert_strict_json(hdfc)
    _assert_strict_json(recent)

    full_roa = next(r for r in full if r["Variable"] == "roa")
    hdfc_roa = next(r for r in hdfc if r["Variable"] == "roa")
    recent_roa = next(r for r in recent if r["Variable"] == "roa")

    assert full_roa["Count"] == 460
    assert hdfc_roa["Count"] < 50
    assert hdfc_roa["Entities"] == 1
    assert recent_roa["Count"] < full_roa["Count"]
    assert hdfc_roa["Mean"] != full_roa["Mean"]

    # Custom variables subset
    custom = client.get("/statistics/descriptive?variables=roa,roe,future_3m_return").json()
    assert [r["Variable"] for r in custom] == ["roa", "roe", "future_3m_return"]

    # Empty valid window returns explicit unavailable rows (not fabricated zeros)
    empty_resp = client.get("/statistics/descriptive?start_date=2010-01-01&end_date=2011-01-01")
    assert empty_resp.status_code == 200
    empty_rows = empty_resp.json()
    _assert_strict_json(empty_rows)
    assert all(r["Count"] == 0 and r["Mean"] is None for r in empty_rows)

    # Strict 422 validation
    assert client.get("/statistics/descriptive?start_date=not-a-date").status_code == 422
    assert client.get("/statistics/descriptive?start_date=2025-01-01&end_date=2020-01-01").status_code == 422
    assert client.get("/statistics/descriptive?symbols=NOTABANK.NS").status_code == 422
    assert client.get("/statistics/descriptive?variables=unknown_var").status_code == 422


# ---------------------------------------------------------------------------
# Task B: Dynamic VIF Analysis (Unit + Live API)
# ---------------------------------------------------------------------------


def test_vif_matches_statsmodels_and_handles_degeneracies():
    rng = np.random.default_rng(99)
    x1 = rng.normal(0.0, 1.0, 120)
    x2 = x1 * 0.95 + rng.normal(0.0, 0.25, 120)  # highly collinear
    x3 = rng.normal(0.0, 1.0, 120)
    df = pd.DataFrame(
        {
            "x1": x1,
            "x2": x2,
            "x3": x3,
            "x_collinear": 2.0 * x1 + 3.0 * x2,
            "x_const": 7.0,
        }
    )

    analyzer = MulticollinearityAnalyzer()

    # Cross-check non-degenerate VIF directly against statsmodels
    vif_df = analyzer.compute_vif(df, ["x1", "x2", "x3"]).set_index("Predictor")
    X_sm = df[["x1", "x2", "x3"]].assign(const=1.0)
    for i, col in enumerate(["x1", "x2", "x3"]):
        expected_vif = float(variance_inflation_factor(X_sm.values, i))
        assert vif_df.loc[col, "VIF"] == pytest.approx(expected_vif, rel=1e-3, abs=1e-3)
        assert vif_df.loc[col, "Tolerance"] == pytest.approx(1.0 / expected_vif, rel=1e-3, abs=1e-3)
        assert bool(vif_df.loc[col, "Flagged_High_Multicollinearity"]) == (expected_vif > 5.0)
    assert bool(vif_df.loc["x1", "Flagged_High_Multicollinearity"]) is True
    assert bool(vif_df.loc["x3", "Flagged_High_Multicollinearity"]) is False

    # Degenerate perfect collinearity & constant predictor without warnings
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        deg = analyzer.compute_vif(df, ["x1", "x2", "x_collinear", "x_const"]).set_index("Predictor")
    assert len(caught) == 0
    assert pd.isna(deg.loc["x_collinear", "VIF"])
    assert deg.loc["x_collinear", "Tolerance"] == 0.0
    assert bool(deg.loc["x_collinear", "Flagged_High_Multicollinearity"]) is True
    assert "collinearity" in str(deg.loc["x_collinear", "Status"]).lower()
    assert pd.isna(deg.loc["x_const", "VIF"])
    assert "constant" in str(deg.loc["x_const", "Status"]).lower()

    # Insufficient sample rows
    tiny = analyzer.compute_vif(df.iloc[:3], ["x1", "x2", "x3"])
    assert (tiny["Estimable"] == False).all()  # noqa: E712


def test_vif_api_dynamic_filters_and_validation():
    default_vif = client.get("/statistics/vif").json()
    collinear_vif = client.get("/statistics/vif?predictors=roa,roe,gnpa_ratio,nnpa_ratio").json()
    short_1y_e12 = client.get(
        "/statistics/vif?start_date=2025-01-01&end_date=2026-01-01&dependent_var=excess_12m_return"
    ).json()
    short_1y_e3 = client.get(
        "/statistics/vif?start_date=2025-01-01&end_date=2026-01-01&dependent_var=excess_3m_return"
    ).json()

    _assert_strict_json(default_vif)
    _assert_strict_json(collinear_vif)
    _assert_strict_json(short_1y_e12)
    _assert_strict_json(short_1y_e3)

    assert len(default_vif) == 5
    assert [r["Predictor"] for r in collinear_vif] == ["roa", "roe", "gnpa_ratio", "nnpa_ratio"]
    assert all(r["Nobs"] == 460 for r in default_vif)
    assert all(r["Nobs"] == 0 and r["Estimable"] is False for r in short_1y_e12)
    assert all(r["Nobs"] == 36 and r["Estimable"] is True for r in short_1y_e3)
    assert default_vif[0]["VIF"] != collinear_vif[0]["VIF"]

    assert client.get("/statistics/vif?predictors=bad_col").status_code == 422
    assert client.get("/statistics/vif?start_date=2025-01-01&end_date=2020-01-01").status_code == 422


# ---------------------------------------------------------------------------
# Task C: Subperiod Robustness Analysis (Unit + Live API)
# ---------------------------------------------------------------------------


def test_robustness_suite_respects_model_and_reports_insufficient_regimes():
    df = _make_synthetic_panel()
    suite = RobustnessSuite()
    preds = ["roa", "nim", "nnpa_ratio"]

    fe_res = suite.run_subperiod_analysis(
        df, dependent_var="excess_12m_return", predictors=preds, model_type="twoway_fe", cov_type="clustered"
    )
    ols_res = suite.run_subperiod_analysis(
        df, dependent_var="excess_12m_return", predictors=preds, model_type="pooled_ols", cov_type="robust"
    )

    assert set(fe_res.keys()) == {"Pre_COVID_2016_2019", "COVID_2020_2021", "Post_COVID_2022_Present"}
    assert fe_res["COVID_2020_2021"]["estimable"] is True
    assert ols_res["COVID_2020_2021"]["estimable"] is True
    assert fe_res["COVID_2020_2021"]["r_squared"] != pytest.approx(ols_res["COVID_2020_2021"]["r_squared"], abs=1e-6)
    assert fe_res["COVID_2020_2021"]["model_type"] == "twoway_fe"
    assert ols_res["COVID_2020_2021"]["model_type"] == "pooled_ols"

    # Restrict to Post-COVID only -> earlier regimes explicitly marked non-estimable without fabricated 0s
    post_only = df[df["as_of_date"] >= "2022-01-01"]
    post_res = suite.run_subperiod_analysis(
        post_only, dependent_var="excess_12m_return", predictors=preds, model_type="pooled_ols"
    )
    assert post_res["Pre_COVID_2016_2019"]["estimable"] is False
    assert post_res["Pre_COVID_2016_2019"]["nobs"] == 0
    assert post_res["Pre_COVID_2016_2019"]["r_squared"] is None
    assert post_res["COVID_2020_2021"]["estimable"] is False
    assert post_res["Post_COVID_2022_Present"]["estimable"] is True


def test_robustness_api_dynamic_spec_and_filters():
    fe_resp = client.get("/econometrics/robustness?model_type=twoway_fe&dependent_var=excess_12m_return").json()
    ols_resp = client.get("/econometrics/robustness?model_type=pooled_ols&dependent_var=future_3m_return&cov_type=robust").json()
    post_resp = client.get("/econometrics/robustness?start_date=2022-01-01&end_date=2025-12-31").json()

    _assert_strict_json(fe_resp)
    _assert_strict_json(ols_resp)
    _assert_strict_json(post_resp)

    assert fe_resp["model_type"] == "twoway_fe"
    assert ols_resp["model_type"] == "pooled_ols"
    assert fe_resp["subperiods"]["Post_COVID_2022_Present"]["r_squared"] != ols_resp["subperiods"]["Post_COVID_2022_Present"]["r_squared"]

    assert post_resp["subperiods"]["Pre_COVID_2016_2019"]["estimable"] is False
    assert post_resp["subperiods"]["COVID_2020_2021"]["estimable"] is False
    assert post_resp["subperiods"]["Post_COVID_2022_Present"]["estimable"] is True

    assert client.get("/econometrics/robustness?model_type=invalid").status_code == 422
    assert client.get("/econometrics/robustness?cov_type=bad_cov").status_code == 422
    assert client.get("/econometrics/robustness?start_date=bad").status_code == 422


# ---------------------------------------------------------------------------
# Task D: Pairwise Correlation & 1Y Date-Range Fix (Unit + Live API)
# ---------------------------------------------------------------------------


def test_correlation_analyzer_pairwise_behavior():
    df = pd.DataFrame(
        {
            "v1": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            "v2": [2.0, 4.1, 5.9, 8.2, 9.8, 12.1],
            "v3_missing": [np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
            "v4_const": [3.0, 3.0, 3.0, 3.0, 3.0, 3.0],
        }
    )

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        corr_df, p_df, cnt_df = CorrelationAnalyzer().compute_correlation_matrix_with_counts(
            df, ["v1", "v2", "v3_missing", "v4_const"], method="pearson"
        )
    assert len(caught) == 0

    expected_r, expected_p = stats.pearsonr(df["v1"], df["v2"])
    assert corr_df.loc["v1", "v2"] == pytest.approx(float(expected_r), abs=1e-4)
    assert p_df.loc["v1", "v2"] == pytest.approx(float(expected_p), abs=1e-4)
    assert int(cnt_df.loc["v1", "v2"]) == 6
    assert pd.isna(corr_df.loc["v1", "v3_missing"])
    assert int(cnt_df.loc["v1", "v3_missing"]) == 0
    assert pd.isna(corr_df.loc["v1", "v4_const"])


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_correlation_api_1y_window_pairwise_regression(method):
    resp = client.get(
        f"/statistics/correlation?method={method}&include_returns=true&start_date=2025-01-01&end_date=2026-01-01"
    )
    assert resp.status_code == 200
    data = resp.json()
    _assert_strict_json(data)

    assert data["method"] == method
    assert data["nobs"] == 36
    assert data["complete_cases"] == 0
    assert "roa" in data["variables"]
    assert "roe" in data["variables"]
    assert "future_3m_return" in data["variables"]
    assert "excess_12m_return" in data["variables"]

    matrix_map = {r["variable"]: r for r in data["matrix"]}
    count_map = {r["variable"]: r for r in data["pair_counts"]}

    # Fundamental-vs-fundamental & realized short-horizon returns must compute cleanly
    assert matrix_map["roa"]["roe"] is not None
    assert count_map["roa"]["roe"] == 36
    assert matrix_map["roa"]["future_3m_return"] is not None
    assert count_map["roa"]["future_3m_return"] == 36
    assert matrix_map["roa"]["future_6m_return"] is not None
    assert count_map["roa"]["future_6m_return"] == 24

    # Unrealized 12M forward returns in 2025 must honestly remain null with 0 pairs
    assert matrix_map["roa"]["excess_12m_return"] is None
    assert count_map["roa"]["excess_12m_return"] == 0


def test_correlation_api_filters_and_validation():
    full = client.get("/statistics/correlation?method=pearson").json()
    subset = client.get("/statistics/correlation?method=pearson&symbols=HDFCBANK.NS,ICICIBANK.NS,SBIN.NS").json()
    _assert_strict_json(full)
    _assert_strict_json(subset)
    assert subset["nobs"] < full["nobs"]

    # Strict validation (must NOT silently swallow and return static CSV!)
    assert client.get("/statistics/correlation?start_date=bad-date").status_code == 422
    assert client.get("/statistics/correlation?start_date=2025-01-01&end_date=2020-01-01").status_code == 422
    assert client.get("/statistics/correlation?method=kendall").status_code == 422
    assert client.get("/statistics/correlation?symbols=UNKNOWN.NS").status_code == 422
