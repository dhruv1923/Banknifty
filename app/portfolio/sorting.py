import math
import re
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm

from app.core.logging import logger
from app.portfolio.analytics import (
    VOLATILITY_EPSILON,
    compute_rebalance_turnover,
    normalize_portfolio_weights,
)

_HORIZON_MONTHS_RE = re.compile(r"_(\d+)m_", re.IGNORECASE)


def infer_holding_months(return_col: str) -> Optional[int]:
    """Infers holding horizon in months from canonical return column names (e.g. excess_12m_return -> 12)."""
    m = _HORIZON_MONTHS_RE.search(str(return_col))
    if m:
        return int(m.group(1))
    return None


def infer_observation_interval_months(dates: List[pd.Timestamp]) -> Optional[int]:
    """Infers canonical observation spacing (1, 3, 6, or 12 months) from sorted formation dates."""
    if len(dates) < 2:
        return None
    diffs = np.diff(np.sort(pd.to_datetime(dates).to_numpy())).astype("timedelta64[D]").astype(float)
    median_days = float(np.median(diffs))
    if median_days <= 45.0:
        return 1
    if median_days <= 135.0:
        return 3
    if median_days <= 250.0:
        return 6
    return 12


def determine_hac_lags(
    dates: List[pd.Timestamp],
    return_col: str,
    holding_months: Optional[int] = None,
    hac_lags: Optional[int] = None,
) -> Tuple[int, Optional[int], Optional[int], str]:
    """
    Determines the Newey-West HAC lag length from the return overlap structure:
    lag = max(0, ceil(holding_months / obs_interval_months) - 1).

    For example, 12-month forward returns sampled quarterly (3M spacing) overlap across
    3 subsequent quarters (lag = 3), whereas 3-month returns sampled quarterly are non-overlapping (lag = 0).
    """
    if hac_lags is not None:
        if hac_lags < 0:
            raise ValueError("hac_lags must be non-negative.")
        eff_h = holding_months if holding_months is not None else infer_holding_months(return_col)
        obs_m = infer_observation_interval_months(dates)
        return int(hac_lags), eff_h, obs_m, f"Explicit user-specified lag={int(hac_lags)}"

    eff_h = holding_months if holding_months is not None else infer_holding_months(return_col)
    obs_m = infer_observation_interval_months(dates)
    if eff_h is None or obs_m is None:
        return 0, eff_h, obs_m, "Non-overlapping / unrecognized horizon (lag=0)"

    overlap_lags = max(0, math.ceil(eff_h / obs_m) - 1)
    if overlap_lags == 0:
        rationale = f"Non-overlapping: {eff_h}M horizon at {obs_m}M observation spacing (lag=0)"
    else:
        rationale = (
            f"Overlapping {eff_h}M returns at {obs_m}M spacing: "
            f"MA({overlap_lags}) overlap structure -> Newey-West lag={overlap_lags}"
        )
    return overlap_lags, eff_h, obs_m, rationale


def compute_mean_inference(
    series: pd.Series,
    hac_lags: int = 0,
) -> Dict[str, Any]:
    """
    Performs one-sample mean inference (H0: E[r] = 0):
    - When hac_lags == 0: IID one-sample Student's t-test.
    - When hac_lags > 0: Newey-West (1987) Bartlett-kernel HAC standard error with small-sample
      correction and Student's t(T-1) reference distribution.

    Never falls back silently to IID when HAC is required but sample size is insufficient.
    """
    s = pd.to_numeric(series, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna().astype(float)
    n = int(len(s))
    if n < 2:
        return {
            "inference_available": False,
            "inference_method": "UNAVAILABLE_INSUFFICIENT_OBS",
            "hac_lags": int(hac_lags),
            "std_err": None,
            "t_stat": None,
            "p_val": None,
        }

    std_val = float(s.std(ddof=1))
    if not math.isfinite(std_val) or std_val <= VOLATILITY_EPSILON:
        return {
            "inference_available": False,
            "inference_method": "UNAVAILABLE_ZERO_VARIANCE",
            "hac_lags": int(hac_lags),
            "std_err": None,
            "t_stat": None,
            "p_val": None,
        }

    if hac_lags > 0:
        min_obs_hac = max(5, int(hac_lags) + 2)
        if n < min_obs_hac:
            return {
                "inference_available": False,
                "inference_method": f"UNAVAILABLE_INSUFFICIENT_OBS_FOR_HAC (n={n} < {min_obs_hac})",
                "hac_lags": int(hac_lags),
                "std_err": None,
                "t_stat": None,
                "p_val": None,
            }

        exog = np.ones((n, 1), dtype=float)
        res = sm.OLS(s.to_numpy(dtype=float), exog).fit(
            cov_type="HAC",
            cov_kwds={"maxlags": int(hac_lags), "use_correction": True},
            use_t=True,
        )
        hac_se = float(res.bse[0])
        t_stat = float(res.tvalues[0])
        p_val = float(res.pvalues[0])
        if (
            not math.isfinite(hac_se)
            or hac_se <= VOLATILITY_EPSILON
            or not math.isfinite(t_stat)
            or not math.isfinite(p_val)
            or p_val < 0.0
            or p_val > 1.0
        ):
            return {
                "inference_available": False,
                "inference_method": "UNAVAILABLE_DEGENERATE_HAC",
                "hac_lags": int(hac_lags),
                "std_err": None,
                "t_stat": None,
                "p_val": None,
            }

        return {
            "inference_available": True,
            "inference_method": f"Newey-West HAC (lag={int(hac_lags)}, Bartlett, small-sample)",
            "hac_lags": int(hac_lags),
            "std_err": float(np.round(hac_se, 6)),
            "t_stat": float(np.round(t_stat, 4)),
            "p_val": float(np.round(p_val, 6)),
        }

    # Non-overlapping IID t-test
    res = stats.ttest_1samp(s.to_numpy(dtype=float), 0.0)
    iid_se = std_val / math.sqrt(n)
    t_stat = float(res.statistic)
    p_val = float(res.pvalue)
    if not (math.isfinite(iid_se) and math.isfinite(t_stat) and math.isfinite(p_val) and 0.0 <= p_val <= 1.0):
        return {
            "inference_available": False,
            "inference_method": "UNAVAILABLE_NON_FINITE",
            "hac_lags": 0,
            "std_err": None,
            "t_stat": None,
            "p_val": None,
        }

    return {
        "inference_available": True,
        "inference_method": "IID one-sample t-test (non-overlapping)",
        "hac_lags": 0,
        "std_err": float(np.round(iid_se, 6)),
        "t_stat": float(np.round(t_stat, 4)),
        "p_val": float(np.round(p_val, 6)),
    }


class PortfolioSortingEngine:
    """Executes point-in-time factor quantile portfolio sorting and spread performance evaluation."""

    def run_portfolio_sort(
        self,
        panel_df: pd.DataFrame,
        factor_col: str,
        return_col: str = "excess_12m_return",
        num_quantiles: int = 3,
        transaction_cost_bps: float = 0.0,
        cost_mode: str = "cohort_roundtrip",
        hac_lags: Optional[int] = None,
        holding_months: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Sorts constituents into quantiles (terciles by default) at each rebalance period.

        cost_mode:
        - 'cohort_roundtrip' (default): treats each formation period as an independent
          buy-and-hold cohort incurring 1.0 * (bps / 10000) transaction cost.
        - 'rebalance_turnover': tracks target equal weights across consecutive formation
          dates and charges (bps / 10000) per unit of traded notional (1.0 at initial
          formation, sum(|w_t - w_{t-1}|) on subsequent rebalances).
        """
        if cost_mode not in {"cohort_roundtrip", "rebalance_turnover"}:
            raise ValueError(f"Unsupported cost_mode '{cost_mode}'. Use 'cohort_roundtrip' or 'rebalance_turnover'.")

        df = panel_df.dropna(subset=[factor_col, return_col, "as_of_date"]).copy()
        if df.empty:
            return {"error": "Empty panel for portfolio sorting."}

        df[factor_col] = pd.to_numeric(df[factor_col], errors="coerce").replace([np.inf, -np.inf], np.nan)
        df[return_col] = pd.to_numeric(df[return_col], errors="coerce").replace([np.inf, -np.inf], np.nan)
        df = df.dropna(subset=[factor_col, return_col])
        if df.empty:
            return {"error": "Empty panel for portfolio sorting."}

        rebalance_dates = sorted(pd.to_datetime(df["as_of_date"]).unique())
        df["_dt_norm"] = pd.to_datetime(df["as_of_date"])

        portfolio_returns: Dict[str, List[float]] = {f"Tercile_{i+1}": [] for i in range(num_quantiles)}
        dates_list: List[str] = []
        used_timestamps: List[pd.Timestamp] = []
        prev_weights: Dict[int, Optional[pd.Series]] = {q: None for q in range(1, num_quantiles + 1)}

        cost_rate = float(transaction_cost_bps) / 10000.0

        for dt in rebalance_dates:
            sub = df[df["_dt_norm"] == dt].copy()
            if len(sub) < num_quantiles:
                continue

            sub["quantile"] = pd.qcut(sub[factor_col].rank(method="first"), q=num_quantiles, labels=False) + 1
            dt_ts = pd.Timestamp(dt)
            dates_list.append(dt_ts.strftime("%Y-%m-%d"))
            used_timestamps.append(dt_ts)

            for q in range(1, num_quantiles + 1):
                q_sub = sub[sub["quantile"] == q]
                gross_ret = float(q_sub[return_col].mean())
                if cost_mode == "rebalance_turnover" and "symbol" in q_sub.columns:
                    target_w = normalize_portfolio_weights({sym: 1.0 for sym in q_sub["symbol"]})
                    _, traded_notional = compute_rebalance_turnover(prev_weights[q], target_w)
                    prev_weights[q] = target_w
                    cost_impact = traded_notional * cost_rate
                else:
                    cost_impact = cost_rate

                net_ret = gross_ret - cost_impact
                portfolio_returns[f"Tercile_{q}"].append(float(np.round(net_ret, 6)))

        if not dates_list:
            return {"error": "Empty panel for portfolio sorting."}

        eff_lags, eff_holding_m, obs_interval_m, lag_rationale = determine_hac_lags(
            used_timestamps,
            return_col=return_col,
            holding_months=holding_months,
            hac_lags=hac_lags,
        )

        ret_df = pd.DataFrame(portfolio_returns, index=dates_list)
        top_col = f"Tercile_{num_quantiles}"
        bot_col = "Tercile_1"
        ret_df["Spread_T3_T1"] = ret_df[top_col] - ret_df[bot_col]

        summary_records = []
        spread_inference: Optional[Dict[str, Any]] = None

        for col in ret_df.columns:
            s = ret_df[col].dropna().astype(float)
            ann_mean = float(s.mean()) if not s.empty else None
            if len(s) >= 2:
                raw_std = float(s.std(ddof=1))
                ann_std: Optional[float] = 0.0 if raw_std <= VOLATILITY_EPSILON else raw_std
            else:
                ann_std = None

            sharpe: Optional[float] = (
                float(np.round(ann_mean / ann_std, 4))
                if (ann_mean is not None and ann_std is not None and ann_std > VOLATILITY_EPSILON)
                else None
            )

            inf_res: Optional[Dict[str, Any]] = None
            if col == "Spread_T3_T1":
                inf_res = compute_mean_inference(s, hac_lags=eff_lags)
                spread_inference = inf_res

            summary_records.append({
                "Portfolio": col,
                "Mean_Return": float(np.round(ann_mean, 4)) if ann_mean is not None else None,
                "Std_Dev": float(np.round(ann_std, 4)) if ann_std is not None else None,
                "Sharpe_Ratio": sharpe,
                "Min_Return": float(np.round(s.min(), 4)) if not s.empty else None,
                "Max_Return": float(np.round(s.max(), 4)) if not s.empty else None,
                "Std_Error": inf_res["std_err"] if inf_res is not None else None,
                "T_Statistic": inf_res["t_stat"] if inf_res is not None else None,
                "P_Value": inf_res["p_val"] if inf_res is not None else None,
                "Inference_Available": inf_res["inference_available"] if inf_res is not None else None,
                "Inference_Method": inf_res["inference_method"] if inf_res is not None else None,
                "HAC_Lags": inf_res["hac_lags"] if inf_res is not None else None,
            })

        return {
            "factor_col": factor_col,
            "return_col": return_col,
            "num_quantiles": num_quantiles,
            "cost_mode": cost_mode,
            "num_periods": len(dates_list),
            "inference": {
                "method": spread_inference["inference_method"] if spread_inference else None,
                "inference_available": spread_inference["inference_available"] if spread_inference else False,
                "hac_lags": eff_lags,
                "holding_months": eff_holding_m,
                "observation_interval_months": obs_interval_m,
                "lag_rationale": lag_rationale,
            },
            "summary": summary_records,
            "period_returns": ret_df.to_dict(),
        }
