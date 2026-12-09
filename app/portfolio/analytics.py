import math
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple
import numpy as np
import pandas as pd

# Threshold below which periodic standard deviation is treated as zero volatility
# (guards against IEEE-754 floating-point noise on constant-return series).
VOLATILITY_EPSILON = 1e-10


def normalize_portfolio_weights(
    weights: Mapping[str, float] | pd.Series | Sequence[float],
    allow_short: bool = False,
) -> pd.Series:
    """
    Validates and normalizes a vector of portfolio weights so they sum to 1.0.

    Raises ValueError on empty inputs, NaN/Inf values, negative weights (when
    allow_short is False), or zero net weight sum.
    """
    if isinstance(weights, pd.Series):
        w = weights.astype(float).copy()
    elif isinstance(weights, Mapping):
        w = pd.Series(dict(weights), dtype=float)
    else:
        w = pd.Series(list(weights), dtype=float)

    if w.empty:
        raise ValueError("Portfolio weights cannot be empty.")
    if not np.isfinite(w.to_numpy(dtype=float)).all():
        raise ValueError("Portfolio weights must be finite numbers (no NaN or Inf).")
    if not allow_short and (w < 0.0).any():
        raise ValueError("Negative portfolio weights are not permitted when allow_short=False.")

    total = float(w.sum())
    if abs(total) <= 1e-12:
        raise ValueError("Portfolio weights sum to zero and cannot be normalized.")

    return w / total


def compute_weighted_portfolio_return(
    asset_returns: Mapping[str, float] | pd.Series,
    weights: Mapping[str, float] | pd.Series,
    renormalize_missing: bool = False,
) -> Optional[float]:
    """
    Computes weighted portfolio return sum(w_i * r_i).

    Missing/non-finite asset returns are never silently converted to 0.0:
    - If renormalize_missing=False (default), any positively weighted asset with a
      missing or non-finite return causes the portfolio return to be None.
    - If renormalize_missing=True, missing assets are dropped and the remaining
      active weights are renormalized to 1.0 (returns None if none remain).
    """
    r_ser = asset_returns.astype(float) if isinstance(asset_returns, pd.Series) else pd.Series(dict(asset_returns), dtype=float)
    w_ser = weights.astype(float) if isinstance(weights, pd.Series) else pd.Series(dict(weights), dtype=float)

    if w_ser.empty:
        return None

    aligned_r = r_ser.reindex(w_ser.index)
    finite_mask = np.isfinite(aligned_r.to_numpy(dtype=float))
    nonzero_w = w_ser.abs() > 1e-12

    if not renormalize_missing:
        if (nonzero_w & ~finite_mask).any():
            return None
        valid_w = w_ser[nonzero_w]
        if valid_w.empty:
            return None
        return float((valid_w * aligned_r.loc[valid_w.index]).sum())

    usable = nonzero_w & finite_mask
    if not usable.any():
        return None
    sub_w = w_ser[usable]
    total_w = float(sub_w.sum())
    if abs(total_w) <= 1e-12:
        return None
    norm_w = sub_w / total_w
    return float((norm_w * aligned_r.loc[norm_w.index]).sum())


def drift_weights(
    weights: Mapping[str, float] | pd.Series,
    period_returns: Mapping[str, float] | pd.Series,
) -> Optional[pd.Series]:
    """
    Updates portfolio weights from start-of-period to end-of-period after realized
    asset returns: w_end_i = w_i * (1 + r_i) / sum_j(w_j * (1 + r_j)).
    """
    w_ser = weights.astype(float) if isinstance(weights, pd.Series) else pd.Series(dict(weights), dtype=float)
    r_ser = period_returns.astype(float) if isinstance(period_returns, pd.Series) else pd.Series(dict(period_returns), dtype=float)
    if w_ser.empty:
        return None

    aligned_r = r_ser.reindex(w_ser.index)
    if not np.isfinite(aligned_r.to_numpy(dtype=float)).all():
        return None

    gross_vals = w_ser * (1.0 + aligned_r)
    total_gross = float(gross_vals.sum())
    if not math.isfinite(total_gross) or total_gross <= 1e-12:
        return None
    return gross_vals / total_gross


def compute_rebalance_turnover(
    prev_drifted_weights: Optional[Mapping[str, float] | pd.Series],
    target_weights: Mapping[str, float] | pd.Series,
) -> Tuple[float, float]:
    """
    Computes (one_way_turnover, traded_notional) for a portfolio rebalance.

    - Initial formation from cash (prev_drifted_weights is None):
      traded_notional = sum(|w_target|) (buys only, 1.0 for fully invested long-only),
      one_way_turnover = traded_notional.
    - Subsequent self-financing rebalance:
      traded_notional = sum(|w_target - w_prev|) (total buys + sells),
      one_way_turnover = 0.5 * traded_notional (avoids double-counting buys and sells).
    """
    w_target = target_weights.astype(float) if isinstance(target_weights, pd.Series) else pd.Series(dict(target_weights), dtype=float)
    if prev_drifted_weights is None:
        notional = float(w_target.abs().sum())
        return notional, notional

    w_prev = prev_drifted_weights.astype(float) if isinstance(prev_drifted_weights, pd.Series) else pd.Series(dict(prev_drifted_weights), dtype=float)
    union_idx = w_target.index.union(w_prev.index)
    t_aligned = w_target.reindex(union_idx, fill_value=0.0)
    p_aligned = w_prev.reindex(union_idx, fill_value=0.0)

    traded_notional = float((t_aligned - p_aligned).abs().sum())
    one_way_turnover = 0.5 * traded_notional
    return one_way_turnover, traded_notional


def compute_max_drawdown_from_returns(period_returns: Sequence[float]) -> Optional[float]:
    """
    Computes maximum peak-to-trough drawdown as a negative decimal (e.g. -0.20 for -20%),
    explicitly anchoring the cumulative wealth curve at an initial baseline of 1.0
    so immediate first-period losses are captured accurately.
    """
    if not period_returns:
        return None
    arr = np.asarray([float(x) for x in period_returns], dtype=float)
    if arr.size == 0 or not np.isfinite(arr).all():
        return None

    wealth_steps = np.cumprod(1.0 + arr)
    wealth = np.concatenate(([1.0], wealth_steps))
    running_max = np.maximum.accumulate(wealth)
    drawdowns = np.where(running_max > 0.0, (wealth / running_max) - 1.0, 0.0)
    return float(np.min(drawdowns))


def compute_max_drawdown_from_prices(prices: Sequence[float] | pd.Series) -> Optional[float]:
    """
    Computes maximum peak-to-trough drawdown from a positive price series,
    anchoring the running peak at the initial observation p_0.
    """
    s = pd.Series(prices, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    if len(s) < 2 or (s <= 0.0).any():
        return None
    running_max = s.cummax()
    drawdowns = (s / running_max) - 1.0
    return float(drawdowns.min())


def compute_sortino_metrics(
    period_returns: Sequence[float],
    periods_per_year: float = 4.0,
    mar_annual: float = 0.065,
) -> Dict[str, Any]:
    """
    Computes annualized Sortino ratio and target downside deviation (Sortino & van der Meer convention):
    - Periodic MAR: mar_p = (1 + mar_annual)**(1 / periods_per_year) - 1
    - Periodic target downside deviation across ALL N observations:
      dd_p = sqrt(mean(min(0, r_t - mar_p)**2))
    - Annualized downside deviation: dd_ann = dd_p * sqrt(periods_per_year)
    - Annualized Sortino: (mean(r_t - mar_p) / dd_p) * sqrt(periods_per_year)

    Returns unavailable (None) when len < 2 or dd_p <= VOLATILITY_EPSILON (never fabricates huge numbers).
    """
    if not math.isfinite(periods_per_year) or periods_per_year <= 0.0:
        raise ValueError("periods_per_year must be a finite positive number.")
    if not math.isfinite(mar_annual) or mar_annual <= -1.0:
        raise ValueError("mar_annual must be finite and greater than -1.0 (-100%).")

    arr = [
        float(x)
        for x in period_returns
        if x is not None and isinstance(x, (int, float, np.number)) and math.isfinite(float(x))
    ]
    mar_pct = round(mar_annual * 100.0, 2)
    if len(arr) < 2:
        return {
            "sortino_ratio": None,
            "downside_deviation_pct": None,
            "mar_annual_pct": mar_pct,
            "sortino_status": "UNAVAILABLE_INSUFFICIENT_OBS",
        }

    s = np.asarray(arr, dtype=float)
    mar_period = ((1.0 + mar_annual) ** (1.0 / periods_per_year)) - 1.0
    excess = s - mar_period
    downside = np.minimum(0.0, excess)
    dd_period = float(math.sqrt(float(np.mean(downside ** 2))))

    if not math.isfinite(dd_period) or dd_period <= VOLATILITY_EPSILON:
        return {
            "sortino_ratio": None,
            "downside_deviation_pct": 0.0,
            "mar_annual_pct": mar_pct,
            "sortino_status": "UNAVAILABLE_ZERO_DOWNSIDE_DEVIATION",
        }

    dd_ann_pct = round(dd_period * math.sqrt(periods_per_year) * 100.0, 2)
    sortino = round(float((np.mean(excess) / dd_period) * math.sqrt(periods_per_year)), 3)
    return {
        "sortino_ratio": sortino,
        "downside_deviation_pct": dd_ann_pct,
        "mar_annual_pct": mar_pct,
        "sortino_status": "OK",
    }


def compute_return_series_metrics(
    period_returns: Sequence[float],
    periods_per_year: float = 4.0,
    rf_annual: float = 0.065,
    mar_annual: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Computes cumulative return, CAGR, annualized volatility, Sharpe ratio, Sortino ratio,
    downside deviation, and max drawdown from periodic simple returns.

    Sharpe ratio uses periodic excess returns relative to the compounding-consistent
    periodic risk-free rate rf_period = (1 + rf_annual)**(1 / periods_per_year) - 1,
    annualized by sqrt(periods_per_year). Returns None when len < 2 or volatility <= VOLATILITY_EPSILON.
    """
    eff_mar = rf_annual if mar_annual is None else float(mar_annual)
    sortino_info = compute_sortino_metrics(period_returns, periods_per_year=periods_per_year, mar_annual=eff_mar)

    arr = [
        float(x)
        for x in period_returns
        if x is not None and isinstance(x, (int, float, np.number)) and math.isfinite(float(x))
    ]
    if not arr:
        return {
            "cumulative_return_pct": None,
            "annualized_return_pct": None,
            "volatility_pct": None,
            "sharpe_ratio": None,
            "max_drawdown_pct": None,
            **sortino_info,
        }

    s = pd.Series(arr, dtype=float)
    cum_curve = (1.0 + s).cumprod()
    cum_ret = float(cum_curve.iloc[-1] - 1.0)
    years = len(s) / periods_per_year
    cagr = ((1.0 + cum_ret) ** (1.0 / years)) - 1.0 if (1.0 + cum_ret) > 0.0 else -1.0

    max_dd = compute_max_drawdown_from_returns(arr)

    if len(s) < 2:
        ann_vol_pct: Optional[float] = None
        sharpe: Optional[float] = None
    else:
        std_p = float(s.std(ddof=1))
        if not math.isfinite(std_p) or std_p <= VOLATILITY_EPSILON:
            ann_vol_pct = 0.0
            sharpe = None
        else:
            ann_vol = std_p * math.sqrt(periods_per_year)
            ann_vol_pct = round(ann_vol * 100.0, 2)
            rf_period = ((1.0 + rf_annual) ** (1.0 / periods_per_year)) - 1.0
            excess_p = s - rf_period
            sharpe = round(float((excess_p.mean() / std_p) * math.sqrt(periods_per_year)), 3)

    return {
        "cumulative_return_pct": round(cum_ret * 100.0, 2),
        "annualized_return_pct": round(cagr * 100.0, 2),
        "volatility_pct": ann_vol_pct,
        "sharpe_ratio": sharpe,
        "max_drawdown_pct": round(max_dd * 100.0, 2) if max_dd is not None else None,
        **sortino_info,
    }


def compute_price_metrics(
    price_series: pd.Series,
    rf_annual: float = 0.065,
    periods_per_year: float = 252.0,
    mar_annual: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Computes period return, CAGR, annualized volatility, Sharpe ratio, Sortino ratio,
    and max drawdown from a price series without forward-filling missing observations.
    """
    eff_mar = rf_annual if mar_annual is None else float(mar_annual)
    raw = pd.to_numeric(price_series, errors="coerce").replace([np.inf, -np.inf], np.nan).astype(float)
    s = raw.dropna()
    if len(s) < 2:
        single_p = float(round(s.iloc[0], 2)) if len(s) == 1 and math.isfinite(float(s.iloc[0])) else None
        return {
            "period_return_pct": None,
            "annualized_return_pct": None,
            "volatility_pct": None,
            "max_drawdown_pct": None,
            "sharpe_ratio": None,
            "sortino_ratio": None,
            "downside_deviation_pct": None,
            "mar_annual_pct": round(eff_mar * 100.0, 2),
            "sortino_status": "UNAVAILABLE_INSUFFICIENT_OBS",
            "start_price": single_p,
            "end_price": single_p,
        }

    start_p = float(s.iloc[0])
    end_p = float(s.iloc[-1])
    if start_p <= 0.0 or (s <= 0.0).any():
        return {
            "period_return_pct": None,
            "annualized_return_pct": None,
            "volatility_pct": None,
            "max_drawdown_pct": None,
            "sharpe_ratio": None,
            "sortino_ratio": None,
            "downside_deviation_pct": None,
            "mar_annual_pct": round(eff_mar * 100.0, 2),
            "sortino_status": "UNAVAILABLE_INVALID_PRICE",
            "start_price": round(start_p, 2),
            "end_price": round(end_p, 2),
        }

    # Compute session-to-session returns without forward-filling NaN gaps
    daily_ret = raw.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan).dropna()
    total_ret = (end_p / start_p) - 1.0

    n_sessions = max(len(s) - 1, 1)
    years = n_sessions / periods_per_year
    ann_ret = ((1.0 + total_ret) ** (1.0 / years)) - 1.0 if (1.0 + total_ret) > 0.0 else -1.0

    max_dd = compute_max_drawdown_from_prices(s)
    sortino_info = compute_sortino_metrics(daily_ret.tolist(), periods_per_year=periods_per_year, mar_annual=eff_mar)

    if len(daily_ret) < 2:
        ann_vol_pct: Optional[float] = None
        sharpe: Optional[float] = None
    else:
        std_d = float(daily_ret.std(ddof=1))
        if not math.isfinite(std_d) or std_d <= VOLATILITY_EPSILON:
            ann_vol_pct = 0.0
            sharpe = None
        else:
            ann_vol = std_d * math.sqrt(periods_per_year)
            ann_vol_pct = round(ann_vol * 100.0, 2)
            rf_daily = ((1.0 + rf_annual) ** (1.0 / periods_per_year)) - 1.0
            excess_d = daily_ret - rf_daily
            sharpe = round(float((excess_d.mean() / std_d) * math.sqrt(periods_per_year)), 3)

    return {
        "period_return_pct": round(total_ret * 100.0, 2),
        "annualized_return_pct": round(ann_ret * 100.0, 2),
        "volatility_pct": ann_vol_pct,
        "max_drawdown_pct": round(max_dd * 100.0, 2) if max_dd is not None else None,
        "sharpe_ratio": sharpe,
        **sortino_info,
        "start_price": round(start_p, 2),
        "end_price": round(end_p, 2),
    }
