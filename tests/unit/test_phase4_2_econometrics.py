import json
import math
import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from fastapi.testclient import TestClient
from scipy import stats

from app.api.main import app
from app.api.services import compute_regression_analysis, predict_bank_return
from app.core.exceptions import EconometricError
from app.econometrics.models import PanelEconometricEngine
from app.portfolio.sorting import (
    PortfolioSortingEngine,
    compute_mean_inference,
    determine_hac_lags,
)


# ---------------------------------------------------------------------------
# Helpers: Independent Reference Implementations & Synthetic Panels
# ---------------------------------------------------------------------------
def _ref_newey_west_mean(x: np.ndarray, maxlags: int) -> tuple[float, float, float]:
    """
    Independent pure-NumPy Newey-West (1987) Bartlett-kernel HAC estimator for sample mean
    with small-sample correction n/(n-1) and Student's t(n-1) p-value.
    """
    n = len(x)
    mu = float(np.mean(x))
    e = x - mu
    gamma0 = float(np.dot(e, e) / n)
    long_run_var = gamma0
    for j in range(1, maxlags + 1):
        w_j = 1.0 - (j / (maxlags + 1.0))
        cov_j = float(np.dot(e[j:], e[:-j]) / n)
        long_run_var += 2.0 * w_j * cov_j
    # Small-sample dof correction matches statsmodels use_correction=True (n / (n - k), k=1)
    se = math.sqrt((long_run_var * (n / (n - 1.0))) / n)
    t_stat = mu / se
    p_val = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1))
    return se, t_stat, p_val


def _make_synthetic_panel(unbalanced: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(123)
    banks = ["B1.NS", "B2.NS", "B3.NS", "B4.NS", "B5.NS"]
    dates = pd.date_range("2018-03-31", periods=12, freq="QE")
    bank_fe = {"B1.NS": 0.15, "B2.NS": -0.10, "B3.NS": 0.05, "B4.NS": -0.08, "B5.NS": 0.12}
    time_fe = {dt: 0.03 * math.sin(i) for i, dt in enumerate(dates)}

    rows = []
    for i, b in enumerate(banks):
        for j, dt in enumerate(dates):
            if unbalanced and b == "B5.NS" and j < 4:
                continue
            x1 = 1.0 + 0.2 * i + 0.1 * math.cos(j) + rng.normal(0, 0.25)
            x2 = 3.0 - 0.15 * i + 0.2 * math.sin(j) + rng.normal(0, 0.30)
            eps = rng.normal(0, 0.02)
            y = 0.05 + bank_fe[b] + time_fe[dt] + 0.40 * x1 - 0.25 * x2 + eps
            rows.append({
                "symbol": b,
                "as_of_date": dt.strftime("%Y-%m-%d"),
                "reporting_period": f"Q{(j % 4) + 1}_FY{dt.year}",
                "roa": x1,
                "roe": x1 * 10.0,
                "nim": x2,
                "nnpa_ratio": 1.0 + 0.1 * i + rng.normal(0, 0.15),
                "crar": 16.0 + 0.2 * j + rng.normal(0, 0.3),
                "casa_ratio": 44.0 + rng.normal(0, 1.5),
                "eps_growth_yoy": 10.0 + rng.normal(0, 2.0),
                "excess_12m_return": y,
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Task A: Regression Engine Consistency & Edge Cases
# ---------------------------------------------------------------------------
def test_panel_regression_specifications_and_unbalanced_missing():
    df = _make_synthetic_panel(unbalanced=True)
    # Inject missing value row
    df.loc[3, "roa"] = np.nan
    engine = PanelEconometricEngine()

    for m_type in ["pooled_ols", "bank_fe", "time_fe", "twoway_fe"]:
        res = engine.fit_model(df, "excess_12m_return", ["roa", "nim"], model_type=m_type, cov_type="clustered")
        assert res["estimable"] is True
        assert res["nobs"] == len(df) - 1
        assert res["num_entities"] == 5
        assert res["r_squared_type"] == ("overall" if m_type == "pooled_ols" else "within")
        assert 0.0 <= res["r_squared"] <= 1.0
        for c in res["coefficients"]:
            assert math.isfinite(c["coefficient"])
            assert c["std_err"] > 0
            assert 0.0 <= c["p_value"] <= 1.0

    # Two-way FE recovers planted slopes (0.40 on roa, -0.25 on nim)
    tw = engine.fit_model(df, "excess_12m_return", ["roa", "nim"], model_type="twoway_fe", cov_type="unadjusted")
    coefs = {c["variable"]: c["coefficient"] for c in tw["coefficients"]}
    assert coefs["roa"] == pytest.approx(0.40, abs=0.05)
    assert coefs["nim"] == pytest.approx(-0.25, abs=0.05)


def test_panel_regression_rejects_collinear_absorbed_singular_and_insufficient():
    df = _make_synthetic_panel()
    engine = PanelEconometricEngine()

    # Exact collinear predictor: col2 = 2 * roa
    df["col2"] = 2.0 * df["roa"]
    with pytest.raises(EconometricError):
        engine.fit_model(df, "excess_12m_return", ["roa", "col2"], model_type="twoway_fe")

    # Absorbed time-invariant predictor in bank_fe
    df["entity_const"] = df["symbol"].map({"B1.NS": 1.0, "B2.NS": 2.0, "B3.NS": 3.0, "B4.NS": 4.0, "B5.NS": 5.0})
    with pytest.raises(EconometricError):
        engine.fit_model(df, "excess_12m_return", ["roa", "entity_const"], model_type="bank_fe")

    # Constant predictor (zero variance)
    df["zero_var"] = 5.0
    with pytest.raises(EconometricError):
        engine.fit_model(df, "excess_12m_return", ["roa", "zero_var"], model_type="pooled_ols")

    # Insufficient observations (< 10)
    with pytest.raises(EconometricError):
        engine.fit_model(df.head(8), "excess_12m_return", ["roa", "nim"], model_type="pooled_ols")

    # Single entity with clustered SEs
    single_ent = df[df["symbol"] == "B1.NS"]
    with pytest.raises(EconometricError):
        engine.fit_model(single_ent, "excess_12m_return", ["roa", "nim"], model_type="pooled_ols", cov_type="clustered")

    # Insufficient residual DOF after two-way FE (10 obs across 5 banks & 5 dates with 3 predictors => df_resid < 2)
    tiny_tw = df[(df["as_of_date"] <= "2019-03-31")].groupby("symbol").head(2).head(10)
    with pytest.raises(EconometricError):
        engine.fit_model(tiny_tw, "excess_12m_return", ["roa", "nim", "crar"], model_type="twoway_fe")


def test_api_regression_default_matches_explicit_live_and_rejects_invalid():
    client = TestClient(app)
    r_default = client.get("/econometrics/regression")
    r_explicit = client.get("/econometrics/regression?model_type=twoway_fe&dependent_var=excess_12m_return&cov_type=clustered")
    assert r_default.status_code == 200
    assert r_explicit.status_code == 200

    b1 = r_default.json()
    b2 = r_explicit.json()
    assert b1["engine"] == b2["engine"]
    assert b1["nobs"] == b2["nobs"]
    assert b1["r_squared"] == b2["r_squared"]
    assert b1["r_squared_between"] == b2["r_squared_between"]
    assert b1["f_statistic"] == b2["f_statistic"]
    assert b1["coefficients"] == b2["coefficients"]
    assert b1["vif"] == b2["vif"]

    # FDR q-values must lie in [0, 1] and strict JSON must hold
    for c in b1["coefficients"]:
        assert 0.0 <= c["fdr_q_value"] <= 1.0
    json.dumps(b1, allow_nan=False)

    # Invalid model_type / cov_type must return HTTP 422 rather than silent fallback
    assert client.get("/econometrics/regression?model_type=bad_model").status_code == 422
    assert client.get("/econometrics/regression?cov_type=bad_cov").status_code == 422


# ---------------------------------------------------------------------------
# Task B: POST /predict Methodology & Intervals
# ---------------------------------------------------------------------------
def test_fit_and_predict_valid_and_unsupported_scenarios():
    df = _make_synthetic_panel()
    engine = PanelEconometricEngine()
    preds = ["roa", "nim", "nnpa_ratio", "crar", "casa_ratio"]
    inp = {"roa": 1.5, "nim": 3.5, "nnpa_ratio": 1.2, "crar": 16.5, "casa_ratio": 45.0}

    # 1. Existing bank + known period (twoway_fe in-sample fitted)
    known_dt = df["as_of_date"].iloc[0]
    res_tw = engine.fit_and_predict(
        df, "excess_12m_return", preds, inp,
        symbol="B1.NS", as_of_date=known_dt, model_type="twoway_fe", cov_type="robust"
    )
    assert res_tw["prediction_available"] is True
    assert res_tw["prediction_type"] == "in_sample_fitted_twoway_fe"
    assert res_tw["prediction_se"] > res_tw["mean_se"]
    ci_l, ci_u = res_tw["confidence_interval"]
    pi_l, pi_u = res_tw["prediction_interval"]
    assert pi_l < ci_l < res_tw["predicted_value"] < ci_u < pi_u

    # Cross-check twoway_fe fitted value directly against statsmodels OLS on an actual training row
    row0 = df.iloc[0]
    row0_inp = {p: float(row0[p]) for p in preds}
    res_row0 = engine.fit_and_predict(
        df, "excess_12m_return", preds, row0_inp,
        symbol=row0["symbol"], as_of_date=row0["as_of_date"], model_type="twoway_fe", cov_type="unadjusted"
    )
    X_full, _ = engine._build_lsdv_design(
        engine._prepare_panel_data(df, "excess_12m_return", preds, "twoway_fe", "unadjusted"),
        preds, True, True, drop_first=True
    )
    ols_ref = sm.OLS(df["excess_12m_return"].astype(float), X_full).fit()
    assert res_row0["predicted_value"] == pytest.approx(float(ols_ref.fittedvalues.iloc[0]), abs=1e-9)
    # Also verify get_prediction SE matches exact mean_se and obs_se
    pred_ref = ols_ref.get_prediction(X_full.iloc[[0]]).summary_frame(alpha=0.05).iloc[0]
    assert res_row0["mean_se"] == pytest.approx(float(pred_ref["mean_se"]), abs=1e-9)
    assert res_row0["confidence_interval"][0] == pytest.approx(float(pred_ref["mean_ci_lower"]), abs=1e-6)
    assert res_row0["prediction_interval"][0] == pytest.approx(float(pred_ref["obs_ci_lower"]), abs=1e-6)

    # 2. Unknown future period with twoway_fe -> explicitly unavailable
    res_future = engine.fit_and_predict(
        df, "excess_12m_return", preds, inp,
        symbol="B1.NS", as_of_date="2027-03-31", model_type="twoway_fe"
    )
    assert res_future["prediction_available"] is False
    assert res_future["prediction_type"] == "unsupported_future_time_effect"

    # Omitted period with twoway_fe -> explicitly unavailable
    res_no_dt = engine.fit_and_predict(
        df, "excess_12m_return", preds, inp,
        symbol="B1.NS", as_of_date=None, model_type="twoway_fe"
    )
    assert res_no_dt["prediction_available"] is False

    # 3. Unknown bank with bank_fe -> explicitly unavailable
    res_unk_fe = engine.fit_and_predict(
        df, "excess_12m_return", preds, inp,
        symbol="UNKNOWN.NS", model_type="bank_fe"
    )
    assert res_unk_fe["prediction_available"] is False
    assert res_unk_fe["prediction_type"] == "unsupported_unseen_entity"

    # 4. Unknown bank with pooled_ols + complete inputs -> valid out-of-sample population mean
    res_unk_ols = engine.fit_and_predict(
        df, "excess_12m_return", preds, inp,
        symbol="UNKNOWN.NS", model_type="pooled_ols"
    )
    assert res_unk_ols["prediction_available"] is True
    assert res_unk_ols["prediction_type"] == "pooled_ols_out_of_sample_mean"


def test_predict_service_missing_predictors_insufficient_and_api():
    df = _make_synthetic_panel()

    class _StubDB:
        def __init__(self, frame):
            self.frame = frame

        def fetch_df(self, query, params=None):
            return self.frame.copy()

    # Unknown bank with pooled_ols + missing predictors -> MUST NOT use hardcoded fixture means
    res_missing = predict_bank_return(_StubDB(df), symbol="UNKNOWN.NS", roa=1.5, model_type="pooled_ols")
    assert res_missing["prediction_available"] is False
    assert res_missing["prediction_type"] == "missing_predictors"
    assert res_missing["prediction"]["predicted_return_pct"] is None

    # Insufficient training observations (< 10) -> unavailable cleanly
    res_small = predict_bank_return(_StubDB(df.head(5)), symbol="B1.NS", model_type="bank_fe")
    assert res_small["prediction_available"] is False

    # Singular training panel -> unavailable cleanly
    df_sing = df.copy()
    df_sing["nim"] = 2.0 * df_sing["roa"]
    res_sing = predict_bank_return(_StubDB(df_sing), symbol="B1.NS", model_type="bank_fe")
    assert res_sing["prediction_available"] is False

    # Live API tests
    client = TestClient(app)
    r_ok = client.post("/predict", json={"symbol": "HDFCBANK.NS", "roa": 1.8, "nnpa_ratio": 0.4})
    assert r_ok.status_code == 200
    body_ok = r_ok.json()
    assert body_ok["prediction_available"] is True
    assert body_ok["prediction"]["prediction_se"] > body_ok["prediction"]["mean_se"]
    assert body_ok["composite_f_score_factors"] == 6
    json.dumps(body_ok, allow_nan=False)

    # Live API twoway_fe without period -> unavailable
    r_unavail = client.post("/predict", json={"symbol": "HDFCBANK.NS", "model_type": "twoway_fe"})
    assert r_unavail.status_code == 200
    assert r_unavail.json()["prediction_available"] is False

    # Live API invalid model_type -> 422
    assert client.post("/predict", json={"symbol": "HDFCBANK.NS", "model_type": "xgb"}).status_code == 422


# ---------------------------------------------------------------------------
# Task C: HAC / Newey-West Inference for Overlapping Returns
# ---------------------------------------------------------------------------
def test_hac_lag_determination_by_horizon_and_frequency():
    q_dates = list(pd.date_range("2018-03-31", periods=12, freq="QE"))
    m_dates = list(pd.date_range("2020-01-31", periods=24, freq="ME"))
    a_dates = list(pd.date_range("2015-12-31", periods=8, freq="YE"))

    lag_12q, _, _, _ = determine_hac_lags(q_dates, "excess_12m_return")
    lag_6q, _, _, _ = determine_hac_lags(q_dates, "excess_6m_return")
    lag_3q, _, _, _ = determine_hac_lags(q_dates, "excess_3m_return")
    lag_12m, _, _, _ = determine_hac_lags(m_dates, "excess_12m_return")
    lag_12a, _, _, _ = determine_hac_lags(a_dates, "excess_12m_return")

    assert lag_12q == 3
    assert lag_6q == 1
    assert lag_3q == 0
    assert lag_12m == 11
    assert lag_12a == 0


def test_hac_cross_check_positive_and_negative_serial_correlation():
    rng = np.random.default_rng(7)
    shocks = rng.normal(0.02, 0.05, size=60)
    # Positive overlap MA(3) process (simulating 12M quarterly overlap)
    pos_overlap = np.array([sum(shocks[i : i + 4]) for i in range(40)])

    inf_hac = compute_mean_inference(pd.Series(pos_overlap), hac_lags=3)
    inf_iid = compute_mean_inference(pd.Series(pos_overlap), hac_lags=0)

    ref_se, ref_t, ref_p = _ref_newey_west_mean(pos_overlap, maxlags=3)
    assert inf_hac["inference_available"] is True
    assert inf_hac["std_err"] == pytest.approx(ref_se, abs=1e-5)
    assert inf_hac["t_stat"] == pytest.approx(ref_t, abs=1e-3)
    assert inf_hac["p_val"] == pytest.approx(ref_p, abs=1e-5)
    # Under positive serial correlation, HAC SE > IID SE and HAC p-val > IID p-val
    assert inf_hac["std_err"] > inf_iid["std_err"]
    assert inf_hac["p_val"] > inf_iid["p_val"]

    # Negative serial correlation (alternating around mean 0.05) -> HAC SE < IID SE
    neg_ser = np.array([0.05 + (0.10 if i % 2 == 0 else -0.10) + rng.normal(0, 0.005) for i in range(40)])
    neg_hac = compute_mean_inference(pd.Series(neg_ser), hac_lags=1)
    neg_iid = compute_mean_inference(pd.Series(neg_ser), hac_lags=0)
    assert neg_hac["std_err"] < neg_iid["std_err"]


def test_portfolio_sorting_hac_edge_cases():
    eng = PortfolioSortingEngine()

    # 1. Small sample (4 quarterly 12M periods -> insufficient for lag=3 HAC!)
    rows_small = []
    for dt in pd.date_range("2020-03-31", periods=4, freq="QE"):
        for idx, sym in enumerate(["B1", "B2", "B3"]):
            rows_small.append({
                "as_of_date": dt.strftime("%Y-%m-%d"),
                "symbol": sym,
                "fac": float(idx),
                "excess_12m_return": 0.05 * idx + 0.01 * dt.month,
            })
    res_small = eng.run_portfolio_sort(pd.DataFrame(rows_small), "fac", "excess_12m_return")
    spread_small = [r for r in res_small["summary"] if r["Portfolio"] == "Spread_T3_T1"][0]
    assert res_small["inference"]["hac_lags"] == 3
    assert spread_small["Inference_Available"] is False
    assert spread_small["T_Statistic"] is None
    assert spread_small["P_Value"] is None

    # 2. Sufficient 12M overlapping periods -> uses Newey-West HAC lag=3
    rows_long = []
    rng = np.random.default_rng(99)
    for k, dt in enumerate(pd.date_range("2018-03-31", periods=16, freq="QE")):
        for idx, sym in enumerate(["B1", "B2", "B3", "B4", "B5", "B6"]):
            rows_long.append({
                "as_of_date": dt.strftime("%Y-%m-%d"),
                "symbol": sym,
                "fac": float(idx),
                "excess_12m_return": 0.02 * idx + 0.03 * math.sin(k) + float(rng.normal(0, 0.01)),
            })
    res_long = eng.run_portfolio_sort(pd.DataFrame(rows_long), "fac", "excess_12m_return", transaction_cost_bps=25.0)
    spread_long = [r for r in res_long["summary"] if r["Portfolio"] == "Spread_T3_T1"][0]
    assert res_long["inference"]["hac_lags"] == 3
    assert "Newey-West HAC" in spread_long["Inference_Method"]
    assert spread_long["Inference_Available"] is True
    assert 0.0 <= spread_long["P_Value"] <= 1.0

    # 3. Non-overlapping 3M quarterly returns -> lag=0 IID
    df_3m = pd.DataFrame(rows_long).rename(columns={"excess_12m_return": "excess_3m_return"})
    res_3m = eng.run_portfolio_sort(df_3m, "fac", "excess_3m_return")
    assert res_3m["inference"]["hac_lags"] == 0
    assert "IID" in res_3m["inference"]["method"]

    # 4. Constant spread / zero variance + NaN filtering
    inf_const = compute_mean_inference(pd.Series([0.05, 0.05, np.nan, np.inf, 0.05]), hac_lags=0)
    assert inf_const["inference_available"] is False
    assert inf_const["t_stat"] is None
    assert inf_const["p_val"] is None
