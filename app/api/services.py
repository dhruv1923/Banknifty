import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.core.exceptions import EconometricError
from app.core.logging import logger
from app.data.storage.duckdb import DuckDBManager
from app.econometrics.correlation import CorrelationAnalyzer
from app.econometrics.descriptive import DescriptiveAnalyzer
from app.econometrics.models import ALLOWED_COV_TYPES, ALLOWED_MODEL_TYPES, PanelEconometricEngine
from app.econometrics.multicollinearity import MulticollinearityAnalyzer
from app.econometrics.robustness import RobustnessSuite
from app.portfolio.analytics import (
    compute_price_metrics as _analytics_compute_price_metrics,
    compute_rebalance_turnover,
    compute_return_series_metrics as _analytics_compute_return_series_metrics,
    compute_weighted_portfolio_return,
    drift_weights,
    normalize_portfolio_weights,
)
from app.portfolio.sorting import PortfolioSortingEngine

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

DEFAULT_PREDICTORS = ["roa", "nim", "nnpa_ratio", "crar", "casa_ratio"]
ALL_FUNDAMENTAL_VARS = [
    "roa",
    "roe",
    "nim",
    "gnpa_ratio",
    "nnpa_ratio",
    "provision_coverage_ratio",
    "crar",
    "casa_ratio",
    "cost_to_income_ratio",
    "composite_f_score",
]
FORWARD_RETURN_VARS = [
    "future_3m_return",
    "future_6m_return",
    "future_12m_return",
    "excess_3m_return",
    "excess_6m_return",
    "excess_12m_return",
]
ALLOWED_STAT_VARS = ALL_FUNDAMENTAL_VARS + FORWARD_RETURN_VARS + [
    "pb_ratio",
    "pe_ratio",
    "volatility_12m",
    "beta_12m",
]
ALLOWED_DEP_VARS = set(FORWARD_RETURN_VARS)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def resolve_repo_path(rel_path: str) -> Path:
    p = Path(rel_path)
    if p.exists():
        return p
    candidate = _REPO_ROOT / rel_path
    return candidate


def sanitize_json(obj: Any) -> Any:
    """Recursively converts NaN/Inf/numpy/Timestamp values to strict JSON-compatible primitives."""
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        return None if (math.isnan(val) or math.isinf(val)) else val
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, pd.Timestamp):
        return None if pd.isna(obj) else obj.strftime("%Y-%m-%d")
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return obj


def safe_df_to_records(df: pd.DataFrame) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    json_str = df.to_json(orient="records", date_format="iso", default_handler=str)
    return sanitize_json(json.loads(json_str))


def _compute_price_metrics(price_series: pd.Series, rf_annual: float = 0.065) -> Dict[str, Optional[float]]:
    """Computes return, annualized volatility, Sharpe ratio, and max drawdown from a price series."""
    return _analytics_compute_price_metrics(price_series, rf_annual=rf_annual, periods_per_year=252.0)


def _compute_return_series_metrics(
    period_returns: Sequence[float],
    periods_per_year: float = 4.0,
    rf_annual: float = 0.065,
    mar_annual: Optional[float] = None,
) -> Dict[str, Any]:
    """Computes cumulative return, CAGR, volatility, Sharpe, Sortino, downside deviation, and max drawdown."""
    return _analytics_compute_return_series_metrics(
        period_returns,
        periods_per_year=periods_per_year,
        rf_annual=rf_annual,
        mar_annual=mar_annual,
    )


def _build_date_filter(col: str, start_date: Optional[str], end_date: Optional[str]) -> tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if start_date:
        clauses.append(f"{col} >= ?")
        params.append(start_date)
    if end_date:
        clauses.append(f"{col} <= ?")
        params.append(end_date)
    return (" AND ".join(clauses), params)


def get_market_overview(
    db: DuckDBManager,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    settings = get_settings()
    rf_annual = settings.research.risk_free_rate_annual

    bounds_df = db.fetch_df("SELECT MIN(trade_date) AS min_dt, MAX(trade_date) AS max_dt FROM benchmarks")
    min_avail = str(bounds_df.iloc[0]["min_dt"])[:10] if not bounds_df.empty else "2015-01-01"
    max_avail = str(bounds_df.iloc[0]["max_dt"])[:10] if not bounds_df.empty else "2026-01-01"

    eff_start = start_date or "2016-01-01"
    eff_end = end_date or max_avail

    bm_df = db.fetch_df(
        """
        SELECT benchmark_symbol, trade_date, close_price, adj_close_price
        FROM benchmarks
        WHERE trade_date >= ? AND trade_date <= ?
        ORDER BY trade_date ASC
        """,
        [eff_start, eff_end],
    )

    if bm_df.empty:
        return sanitize_json({
            "available_range": {"min_date": min_avail, "max_date": max_avail},
            "selected_range": {"start_date": eff_start, "end_date": eff_end},
            "benchmarks": {},
            "performance_series": [],
            "monthly_returns": [],
            "daily_returns": [],
            "constituents": [],
        })

    bm_df["trade_date"] = pd.to_datetime(bm_df["trade_date"])

    # Compute benchmark summaries
    bm_summaries: Dict[str, Any] = {}
    for sym in ["^NSEBANK", "^NSEI"]:
        sub = bm_df[bm_df["benchmark_symbol"] == sym].sort_values("trade_date")
        if not sub.empty:
            metrics = _compute_price_metrics(sub["adj_close_price"], rf_annual=rf_annual)
            metrics["symbol"] = sym
            metrics["name"] = "NIFTY Bank Index" if sym == "^NSEBANK" else "NIFTY 50 Index"
            metrics["trading_days"] = int(len(sub))
            metrics["latest_date"] = sub["trade_date"].iloc[-1].strftime("%Y-%m-%d")
            bm_summaries[sym] = metrics

    # Stock prices and companies
    companies_df = db.fetch_df("SELECT * FROM companies ORDER BY symbol")
    prices_df = db.fetch_df(
        """
        SELECT symbol, trade_date, close_price, adj_close_price, volume
        FROM prices
        WHERE trade_date >= ? AND trade_date <= ?
        ORDER BY symbol, trade_date ASC
        """,
        [eff_start, eff_end],
    )
    prices_df["trade_date"] = pd.to_datetime(prices_df["trade_date"])

    # Equal-weighted active bank index
    # Pivot daily prices for all stocks, mask outside active_from/active_to
    pivot_prices = prices_df.pivot(index="trade_date", columns="symbol", values="adj_close_price").sort_index()
    daily_rets_stocks = pivot_prices.pct_change(fill_method=None)
    for _, comp in companies_df.iterrows():
        sym = comp["symbol"]
        if sym in daily_rets_stocks.columns:
            af = pd.to_datetime(comp["active_from"])
            at = pd.to_datetime(comp["active_to"]) if pd.notna(comp["active_to"]) else None
            mask = daily_rets_stocks.index < af
            if at is not None:
                mask = mask | (daily_rets_stocks.index > at)
            daily_rets_stocks.loc[mask, sym] = np.nan

    ew_daily_ret_raw = daily_rets_stocks.mean(axis=1, skipna=True)
    valid_ew_rets = ew_daily_ret_raw.dropna()
    if not valid_ew_rets.empty:
        first_valid_pos = daily_rets_stocks.index.get_loc(valid_ew_rets.index[0])
        base_dt = daily_rets_stocks.index[first_valid_pos - 1] if first_valid_pos > 0 else None
        ew_curve = (1.0 + valid_ew_rets).cumprod() * 100.0
        if base_dt is not None:
            ew_index = pd.concat([pd.Series([100.0], index=[base_dt]), ew_curve]).sort_index()
        else:
            ew_index = ew_curve
    else:
        ew_index = pd.Series(dtype=float)

    ew_metrics = _compute_price_metrics(ew_index, rf_annual=rf_annual)
    ew_metrics["symbol"] = "NIFTYBANK_EW"
    ew_metrics["name"] = "Equal-Weighted NIFTY Bank Constituents"
    bm_summaries["NIFTYBANK_EW"] = ew_metrics

    # Normalized Base=100 performance series (downsample to ~260 points if > 400 days for fast UI rendering)
    nsebank = bm_df[bm_df["benchmark_symbol"] == "^NSEBANK"].set_index("trade_date")["adj_close_price"]
    nsei = bm_df[bm_df["benchmark_symbol"] == "^NSEI"].set_index("trade_date")["adj_close_price"]

    perf_df = pd.DataFrame({
        "nifty_bank_raw": nsebank,
        "nifty_50_raw": nsei,
        "ew_bank_index": ew_index,
    }).dropna(subset=["nifty_bank_raw"])

    if not perf_df.empty:
        perf_df["nifty_bank_idx"] = (perf_df["nifty_bank_raw"] / perf_df["nifty_bank_raw"].iloc[0]) * 100.0
        if perf_df["nifty_50_raw"].notna().any():
            first_n50 = perf_df["nifty_50_raw"].dropna().iloc[0]
            perf_df["nifty_50_idx"] = (perf_df["nifty_50_raw"] / first_n50) * 100.0
        else:
            perf_df["nifty_50_idx"] = None
        if perf_df["ew_bank_index"].notna().any():
            first_ew = perf_df["ew_bank_index"].dropna().iloc[0]
            perf_df["ew_bank_idx"] = (perf_df["ew_bank_index"] / first_ew) * 100.0
        else:
            perf_df["ew_bank_idx"] = None

    # Monthly returns for NIFTY Bank & NIFTY 50 & EW
    monthly_df = perf_df[["nifty_bank_raw", "nifty_50_raw", "ew_bank_index"]].resample("ME").last().pct_change(fill_method=None).dropna(how="all")
    monthly_records = []
    for dt, row in monthly_df.iterrows():
        monthly_records.append({
            "month": dt.strftime("%Y-%m"),
            "date": dt.strftime("%Y-%m-%d"),
            "nifty_bank_return_pct": round(float(row["nifty_bank_raw"]) * 100, 2) if pd.notna(row["nifty_bank_raw"]) else None,
            "nifty_50_return_pct": round(float(row["nifty_50_raw"]) * 100, 2) if pd.notna(row["nifty_50_raw"]) else None,
            "ew_bank_return_pct": round(float(row["ew_bank_index"]) * 100, 2) if pd.notna(row["ew_bank_index"]) else None,
        })

    # Recent daily returns (last 90 trading sessions in range)
    daily_bm = perf_df[["nifty_bank_raw", "nifty_50_raw", "ew_bank_index"]].pct_change(fill_method=None).dropna(how="all").tail(90)
    daily_records = []
    for dt, row in daily_bm.iterrows():
        daily_records.append({
            "date": dt.strftime("%Y-%m-%d"),
            "nifty_bank_daily_pct": round(float(row["nifty_bank_raw"]) * 100, 3) if pd.notna(row["nifty_bank_raw"]) else None,
            "nifty_50_daily_pct": round(float(row["nifty_50_raw"]) * 100, 3) if pd.notna(row["nifty_50_raw"]) else None,
            "ew_bank_daily_pct": round(float(row["ew_bank_index"]) * 100, 3) if pd.notna(row["ew_bank_index"]) else None,
        })

    # Resample performance series to weekly if > 400 days so chart renders crisply
    resolution = "daily"
    if len(perf_df) > 400:
        resolution = "weekly"
        sampled_perf = perf_df.resample("W-FRI").last().dropna(subset=["nifty_bank_raw"])
        # Always include final trading day
        if perf_df.index[-1] not in sampled_perf.index:
            sampled_perf = pd.concat([sampled_perf, perf_df.iloc[[-1]]])
    else:
        sampled_perf = perf_df

    perf_records = []
    for dt, row in sampled_perf.iterrows():
        perf_records.append({
            "date": dt.strftime("%Y-%m-%d"),
            "nifty_bank_close": round(float(row["nifty_bank_raw"]), 2),
            "nifty_bank_idx": round(float(row["nifty_bank_idx"]), 2),
            "nifty_50_idx": round(float(row["nifty_50_idx"]), 2) if pd.notna(row["nifty_50_idx"]) else None,
            "ew_bank_idx": round(float(row["ew_bank_idx"]), 2) if pd.notna(row["ew_bank_idx"]) else None,
        })

    # Constituent performance table over selected range (respecting tenure overlap)
    constituent_rows = []
    for _, comp in companies_df.iterrows():
        sym = comp["symbol"]
        af = pd.to_datetime(comp["active_from"])
        at = pd.to_datetime(comp["active_to"]) if pd.notna(comp["active_to"]) else None
        sub = prices_df[prices_df["symbol"] == sym].copy()
        sub = sub[sub["trade_date"] >= af]
        if at is not None:
            sub = sub[sub["trade_date"] <= at]
        sub = sub.sort_values("trade_date")

        if sub.empty:
            constituent_rows.append({
                "symbol": sym,
                "company_name": comp["company_name"],
                "active_from": str(comp["active_from"])[:10],
                "active_to": str(comp["active_to"])[:10] if pd.notna(comp["active_to"]) else None,
                "is_active": pd.isna(comp["active_to"]),
                "data_available": False,
                "period_return_pct": None,
                "annualized_return_pct": None,
                "volatility_pct": None,
                "max_drawdown_pct": None,
                "sharpe_ratio": None,
                "benchmark_excess_pct": None,
                "start_price": None,
                "end_price": None,
            })
            continue

        m = _compute_price_metrics(sub["adj_close_price"], rf_annual=rf_annual)
        # Benchmark return over exact same tenure dates for fair excess comparison
        bm_sub = nsebank[(nsebank.index >= sub["trade_date"].iloc[0]) & (nsebank.index <= sub["trade_date"].iloc[-1])]
        bm_m = _compute_price_metrics(bm_sub, rf_annual=rf_annual) if len(bm_sub) >= 2 else {}
        excess_pct = (
            round(m["period_return_pct"] - bm_m["period_return_pct"], 2)
            if (m["period_return_pct"] is not None and bm_m.get("period_return_pct") is not None)
            else None
        )

        constituent_rows.append({
            "symbol": sym,
            "company_name": comp["company_name"],
            "active_from": str(comp["active_from"])[:10],
            "active_to": str(comp["active_to"])[:10] if pd.notna(comp["active_to"]) else None,
            "is_active": pd.isna(comp["active_to"]),
            "data_available": True,
            "start_date_actual": sub["trade_date"].iloc[0].strftime("%Y-%m-%d"),
            "end_date_actual": sub["trade_date"].iloc[-1].strftime("%Y-%m-%d"),
            "benchmark_excess_pct": excess_pct,
            **m,
        })

    return sanitize_json({
        "available_range": {"min_date": min_avail, "max_date": max_avail},
        "selected_range": {"start_date": eff_start, "end_date": eff_end},
        "resolution": resolution,
        "benchmarks": bm_summaries,
        "performance_series": perf_records,
        "monthly_returns": monthly_records,
        "daily_returns": daily_records,
        "constituents": constituent_rows,
    })


def get_market_prices_comparison(
    db: DuckDBManager,
    symbols: List[str],
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    include_benchmark: bool = True,
) -> Dict[str, Any]:
    eff_start = start_date or "2016-01-01"
    eff_end = end_date or "2026-01-01"

    clean_syms = [s.strip() for s in symbols if s.strip()][:8]
    if not clean_syms:
        return {"series": [], "symbols": [], "resolution": "daily"}

    placeholders = ", ".join(["?"] * len(clean_syms))
    prices_df = db.fetch_df(
        f"""
        SELECT symbol, trade_date, adj_close_price
        FROM prices
        WHERE symbol IN ({placeholders}) AND trade_date >= ? AND trade_date <= ?
        ORDER BY trade_date ASC
        """,
        [*clean_syms, eff_start, eff_end],
    )
    if prices_df.empty:
        return {"series": [], "symbols": clean_syms, "resolution": "daily"}

    prices_df["trade_date"] = pd.to_datetime(prices_df["trade_date"])
    pivot = prices_df.pivot(index="trade_date", columns="symbol", values="adj_close_price").sort_index()

    if include_benchmark:
        bm_df = db.fetch_df(
            """
            SELECT trade_date, adj_close_price
            FROM benchmarks
            WHERE benchmark_symbol = '^NSEBANK' AND trade_date >= ? AND trade_date <= ?
            ORDER BY trade_date ASC
            """,
            [eff_start, eff_end],
        )
        if not bm_df.empty:
            bm_df["trade_date"] = pd.to_datetime(bm_df["trade_date"])
            pivot["^NSEBANK"] = bm_df.set_index("trade_date")["adj_close_price"]

    # Normalize each column to Base = 100 from its first valid observation in window
    norm_df = pd.DataFrame(index=pivot.index)
    for col in pivot.columns:
        valid = pivot[col].dropna()
        if not valid.empty and valid.iloc[0] != 0:
            norm_df[col] = (pivot[col] / valid.iloc[0]) * 100.0
        else:
            norm_df[col] = np.nan

    resolution = "daily"
    if len(norm_df) > 400:
        resolution = "weekly"
        sampled_norm = norm_df.resample("W-FRI").last()
        sampled_raw = pivot.resample("W-FRI").last()
    else:
        sampled_norm = norm_df
        sampled_raw = pivot

    series = []
    for dt in sampled_norm.index:
        row: Dict[str, Any] = {"date": dt.strftime("%Y-%m-%d")}
        for col in sampled_norm.columns:
            nval = sampled_norm.loc[dt, col]
            rval = sampled_raw.loc[dt, col]
            row[f"{col}_idx"] = round(float(nval), 2) if pd.notna(nval) else None
            row[f"{col}_price"] = round(float(rval), 2) if pd.notna(rval) else None
        series.append(row)

    return sanitize_json({
        "symbols": list(pivot.columns),
        "resolution": resolution,
        "series": series,
    })


def get_fundamental_definitions() -> List[Dict[str, Any]]:
    settings = get_settings()
    defs: List[Dict[str, Any]] = []
    for category, items in settings.variables.items():
        if isinstance(items, dict):
            for _, meta in items.items():
                if isinstance(meta, dict) and "variable_id" in meta:
                    defs.append({
                        "category": category.replace("_", " ").title(),
                        **meta,
                    })

    defs.append({
        "category": "Composite Factor",
        "variable_id": "composite_f_score",
        "display_name": "Composite Fundamental Score (F-Score)",
        "definition": "Equal-weighted standardized cross-sectional z-score combining ROA (+), ROE (+), NIM (+), Net NPA (-), CRAR (+), and EPS Growth YoY (+).",
        "formula": "Mean(Z(ROA), Z(ROE), Z(NIM), -Z(NNPA), Z(CRAR), Z(EPS Growth))",
        "unit": "z-score",
        "frequency": "quarterly",
        "expected_direction": "positive",
        "higher_is_favorable": True,
    })
    return defs


def get_fundamentals_panel(
    db: DuckDBManager,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    symbols: Optional[List[str]] = None,
    include_observations: bool = False,
) -> Dict[str, Any]:
    clauses: List[str] = []
    params: List[Any] = []
    if start_date:
        clauses.append("r.as_of_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("r.as_of_date <= ?")
        params.append(end_date)
    if symbols:
        clean_syms = [s.strip() for s in symbols if s.strip()]
        if clean_syms:
            ph = ", ".join(["?"] * len(clean_syms))
            clauses.append(f"r.symbol IN ({ph})")
            params.extend(clean_syms)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT
            r.observation_id, r.symbol, c.company_name, c.active_from, c.active_to,
            r.as_of_date, r.reporting_period,
            r.roa, r.roe, r.nim, r.gnpa_ratio, r.nnpa_ratio,
            r.provision_coverage_ratio, r.crar, r.casa_ratio,
            r.cost_to_income_ratio, r.eps_growth_yoy, r.loan_growth_yoy,
            r.deposit_growth_yoy, r.pb_ratio, r.pe_ratio, r.composite_f_score,
            r.future_3m_return, r.future_6m_return, r.future_12m_return,
            r.excess_3m_return, r.excess_6m_return, r.excess_12m_return,
            r.constituent_status, r.data_quality_flag, r.provenance_id,
            f.publication_date, f.effective_date, f.source AS raw_source
        FROM research_observations r
        LEFT JOIN companies c ON r.symbol = c.symbol
        LEFT JOIN fundamental_observations f
            ON r.symbol = f.symbol AND r.reporting_period = f.fiscal_period
        {where_sql}
        ORDER BY r.as_of_date ASC, r.symbol ASC
    """
    df = db.fetch_df(query, params if params else None)
    if df.empty:
        return {"latest_by_bank": [], "sector_timeseries": [], "observations": []}

    # Latest per bank (preserve exact latest row rather than column-wise non-null .last())
    latest_df = df.sort_values("as_of_date").drop_duplicates(subset=["symbol"], keep="last").copy()
    latest_df["is_active"] = latest_df["active_to"].isna()

    # Quarterly sector timeseries
    ts_df = (
        df.groupby(["as_of_date", "reporting_period"], as_index=False)
        .agg(
            bank_count=("symbol", "count"),
            avg_roa=("roa", "mean"),
            avg_roe=("roe", "mean"),
            avg_nim=("nim", "mean"),
            avg_gnpa=("gnpa_ratio", "mean"),
            avg_nnpa=("nnpa_ratio", "mean"),
            avg_casa=("casa_ratio", "mean"),
            avg_crar=("crar", "mean"),
            avg_cost_to_income=("cost_to_income_ratio", "mean"),
            avg_pcr=("provision_coverage_ratio", "mean"),
            avg_composite_score=("composite_f_score", "mean"),
            avg_future_12m_return=("future_12m_return", lambda x: x.mean() * 100.0 if x.notna().any() else None),
            avg_excess_12m_return=("excess_12m_return", lambda x: x.mean() * 100.0 if x.notna().any() else None),
        )
        .sort_values("as_of_date")
    )
    num_cols = [c for c in ts_df.columns if c.startswith("avg_")]
    for c in num_cols:
        ts_df[c] = ts_df[c].round(3)

    return sanitize_json({
        "latest_by_bank": safe_df_to_records(latest_df.sort_values("symbol")),
        "sector_timeseries": safe_df_to_records(ts_df),
        "observations": safe_df_to_records(df) if (include_observations or bool(symbols)) else [],
    })


def get_bank_detail(
    db: DuckDBManager,
    symbol: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    comp_df = db.fetch_df("SELECT * FROM companies WHERE symbol = ?", [symbol])
    if comp_df.empty:
        return {}

    hist_df = db.fetch_df(
        "SELECT * FROM constituent_history WHERE symbol = ? ORDER BY effective_from DESC",
        [symbol],
    )

    fund_clauses = ["r.symbol = ?"]
    fund_params: List[Any] = [symbol]
    if start_date:
        fund_clauses.append("r.as_of_date >= ?")
        fund_params.append(start_date)
    if end_date:
        fund_clauses.append("r.as_of_date <= ?")
        fund_params.append(end_date)

    fund_df = db.fetch_df(
        f"""
        SELECT r.*, f.publication_date, f.effective_date, f.source AS raw_source, f.source_doc
        FROM research_observations r
        LEFT JOIN fundamental_observations f
            ON r.symbol = f.symbol AND r.reporting_period = f.fiscal_period
        WHERE {' AND '.join(fund_clauses)}
        ORDER BY r.as_of_date ASC
        """,
        fund_params,
    )

    eff_start = start_date or str(comp_df.iloc[0]["active_from"])[:10]
    eff_end = end_date or (
        str(comp_df.iloc[0]["active_to"])[:10] if pd.notna(comp_df.iloc[0]["active_to"]) else "2026-01-01"
    )
    price_comp = get_market_prices_comparison(db, [symbol], eff_start, eff_end, include_benchmark=True)

    # Price summary metrics
    raw_prices = db.fetch_df(
        """
        SELECT trade_date, adj_close_price
        FROM prices
        WHERE symbol = ? AND trade_date >= ? AND trade_date <= ?
        ORDER BY trade_date ASC
        """,
        [symbol, eff_start, eff_end],
    )
    settings = get_settings()
    price_metrics = _compute_price_metrics(
        raw_prices["adj_close_price"],
        rf_annual=settings.research.risk_free_rate_annual,
    ) if not raw_prices.empty else {}

    return sanitize_json({
        "company": safe_df_to_records(comp_df)[0],
        "constituent_history": safe_df_to_records(hist_df),
        "fundamentals_history": safe_df_to_records(fund_df),
        "latest_fundamentals": safe_df_to_records(fund_df.tail(1))[0] if not fund_df.empty else None,
        "price_metrics": price_metrics,
        "price_series": price_comp.get("series", []),
        "price_resolution": price_comp.get("resolution", "daily"),
    })


def _validate_bound(val: Optional[float], name: str) -> Optional[float]:
    if val is None:
        return None
    f = float(val)
    if not math.isfinite(f):
        raise ValueError(f"Filter parameter '{name}' must be a finite number.")
    return f


def screen_banks(
    db: DuckDBManager,
    search: Optional[str] = None,
    as_of_date: Optional[str] = None,
    min_roe: Optional[float] = None,
    max_roe: Optional[float] = None,
    min_roa: Optional[float] = None,
    max_roa: Optional[float] = None,
    min_nim: Optional[float] = None,
    max_nim: Optional[float] = None,
    min_gnpa: Optional[float] = None,
    max_gnpa: Optional[float] = None,
    min_nnpa: Optional[float] = None,
    max_nnpa: Optional[float] = None,
    min_pcr: Optional[float] = None,
    max_pcr: Optional[float] = None,
    min_crar: Optional[float] = None,
    max_crar: Optional[float] = None,
    min_casa: Optional[float] = None,
    max_casa: Optional[float] = None,
    min_cost_to_income: Optional[float] = None,
    max_cost_to_income: Optional[float] = None,
    min_loan_growth: Optional[float] = None,
    max_loan_growth: Optional[float] = None,
    min_deposit_growth: Optional[float] = None,
    max_deposit_growth: Optional[float] = None,
    min_pb: Optional[float] = None,
    max_pb: Optional[float] = None,
    min_pe: Optional[float] = None,
    max_pe: Optional[float] = None,
    min_f_score: Optional[float] = None,
    max_f_score: Optional[float] = None,
    active_only: bool = False,
    sort_by: str = "composite_f_score",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 10,
) -> Dict[str, Any]:
    if page < 1:
        raise ValueError("Parameter 'page' must be >= 1.")
    if page_size < 1 or page_size > 100:
        raise ValueError("Parameter 'page_size' must be between 1 and 100.")

    eff_as_of = _validate_iso_date(as_of_date, "as_of_date")

    allowed_sort = {
        "composite_f_score",
        "roe",
        "roa",
        "nim",
        "gnpa_ratio",
        "nnpa_ratio",
        "provision_coverage_ratio",
        "crar",
        "casa_ratio",
        "cost_to_income_ratio",
        "loan_growth_yoy",
        "deposit_growth_yoy",
        "pb_ratio",
        "pe_ratio",
        "future_12m_return",
        "excess_12m_return",
        "symbol",
        "company_name",
        "as_of_date",
    }
    if sort_by not in allowed_sort:
        raise ValueError(f"Unsupported sort_by '{sort_by}'. Allowed: {sorted(allowed_sort)}.")
    sort_dir_norm = sort_dir.strip().lower()
    if sort_dir_norm not in {"asc", "desc"}:
        raise ValueError("Parameter 'sort_dir' must be 'asc' or 'desc'.")

    raw_rules = [
        ("roe", "ROE (%)", _validate_bound(min_roe, "min_roe"), _validate_bound(max_roe, "max_roe")),
        ("roa", "ROA (%)", _validate_bound(min_roa, "min_roa"), _validate_bound(max_roa, "max_roa")),
        ("nim", "NIM (%)", _validate_bound(min_nim, "min_nim"), _validate_bound(max_nim, "max_nim")),
        ("gnpa_ratio", "Gross NPA (%)", _validate_bound(min_gnpa, "min_gnpa"), _validate_bound(max_gnpa, "max_gnpa")),
        ("nnpa_ratio", "Net NPA (%)", _validate_bound(min_nnpa, "min_nnpa"), _validate_bound(max_nnpa, "max_nnpa")),
        ("provision_coverage_ratio", "PCR (%)", _validate_bound(min_pcr, "min_pcr"), _validate_bound(max_pcr, "max_pcr")),
        ("crar", "CRAR (%)", _validate_bound(min_crar, "min_crar"), _validate_bound(max_crar, "max_crar")),
        ("casa_ratio", "CASA (%)", _validate_bound(min_casa, "min_casa"), _validate_bound(max_casa, "max_casa")),
        ("cost_to_income_ratio", "Cost/Income (%)", _validate_bound(min_cost_to_income, "min_cost_to_income"), _validate_bound(max_cost_to_income, "max_cost_to_income")),
        ("loan_growth_yoy", "Loan Growth YoY (%)", _validate_bound(min_loan_growth, "min_loan_growth"), _validate_bound(max_loan_growth, "max_loan_growth")),
        ("deposit_growth_yoy", "Deposit Growth YoY (%)", _validate_bound(min_deposit_growth, "min_deposit_growth"), _validate_bound(max_deposit_growth, "max_deposit_growth")),
        ("pb_ratio", "P/B Ratio", _validate_bound(min_pb, "min_pb"), _validate_bound(max_pb, "max_pb")),
        ("pe_ratio", "P/E Ratio", _validate_bound(min_pe, "min_pe"), _validate_bound(max_pe, "max_pe")),
        ("composite_f_score", "Composite F-Score", _validate_bound(min_f_score, "min_f_score"), _validate_bound(max_f_score, "max_f_score")),
    ]
    for col, label, low, high in raw_rules:
        if low is not None and high is not None and low > high:
            raise ValueError(f"Invalid bounds for {label} ({col}): min ({low}) cannot exceed max ({high}).")

    date_where = "WHERE r.as_of_date <= ?" if eff_as_of else ""
    sql_params = [eff_as_of] if eff_as_of else None
    df = db.fetch_df(
        f"""
        WITH ranked AS (
            SELECT
                r.*,
                c.company_name,
                c.active_from,
                c.active_to,
                f.source AS raw_source,
                f.publication_date,
                ROW_NUMBER() OVER (PARTITION BY r.symbol ORDER BY r.as_of_date DESC) AS rn
            FROM research_observations r
            JOIN companies c ON r.symbol = c.symbol
            LEFT JOIN fundamental_observations f
                ON r.symbol = f.symbol AND r.reporting_period = f.fiscal_period
            {date_where}
        )
        SELECT * FROM ranked WHERE rn = 1
        ORDER BY symbol ASC
        """,
        sql_params,
    )

    if df.empty:
        return sanitize_json({
            "total_universe": 0,
            "matched_count": 0,
            "page": page,
            "page_size": page_size,
            "total_pages": 0,
            "has_next": False,
            "has_prev": page > 1,
            "out_of_range": False,
            "observation_date_max": eff_as_of,
            "active_filters": [],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "matched_count": 0,
                "total_pages": 0,
                "has_next": False,
                "has_prev": page > 1,
                "out_of_range": False,
                "start_index": 0,
                "end_index": 0,
            },
            "bounds": {},
            "results": [],
        })

    df["is_active"] = df["active_to"].isna()
    if eff_as_of:
        eff_ts = pd.Timestamp(eff_as_of)
        df["is_active"] = pd.to_datetime(df["active_from"]) <= eff_ts
        has_end = df["active_to"].notna()
        df.loc[has_end, "is_active"] = df.loc[has_end, "is_active"] & (pd.to_datetime(df.loc[has_end, "active_to"]) >= eff_ts)

    bounds_cols = [
        "roe",
        "roa",
        "nim",
        "gnpa_ratio",
        "nnpa_ratio",
        "provision_coverage_ratio",
        "crar",
        "casa_ratio",
        "cost_to_income_ratio",
        "loan_growth_yoy",
        "deposit_growth_yoy",
        "pb_ratio",
        "pe_ratio",
        "composite_f_score",
    ]
    bounds: Dict[str, Dict[str, float]] = {}
    for col in bounds_cols:
        if col in df.columns and df[col].notna().any():
            bounds[col] = {
                "min": round(float(df[col].min()), 2),
                "max": round(float(df[col].max()), 2),
            }

    filtered = df.copy()
    active_filters: List[str] = []

    if eff_as_of:
        active_filters.append(f"As of <= {eff_as_of}")

    search_q = search.strip() if search else ""
    if search_q:
        q_lower = search_q.lower()
        sym_series = filtered["symbol"].fillna("").astype(str).str.lower()
        short_sym_series = sym_series.str.replace(".ns", "", regex=False)
        name_series = filtered["company_name"].fillna("").astype(str).str.lower()
        mask = (
            sym_series.str.contains(q_lower, regex=False)
            | short_sym_series.str.contains(q_lower, regex=False)
            | name_series.str.contains(q_lower, regex=False)
        )
        filtered = filtered[mask]
        active_filters.append(f"Search: '{search_q}'")

    if active_only:
        filtered = filtered[filtered["is_active"]]
        active_filters.append("Active Constituents Only")

    for col, label, low, high in raw_rules:
        if col not in filtered.columns:
            continue
        if low is not None:
            filtered = filtered[filtered[col].notna() & (filtered[col] >= low)]
            active_filters.append(f"{label} >= {low:g}")
        if high is not None:
            filtered = filtered[filtered[col].notna() & (filtered[col] <= high)]
            active_filters.append(f"{label} <= {high:g}")

    ascending = sort_dir_norm == "asc"
    filtered = filtered.sort_values(
        [sort_by, "symbol"],
        ascending=[ascending, True],
        na_position="last",
    ).reset_index(drop=True)
    filtered["rank"] = range(1, len(filtered) + 1)

    matched_count = int(len(filtered))
    total_pages = int(math.ceil(matched_count / page_size)) if matched_count > 0 else 0
    out_of_range = matched_count > 0 and page > total_pages
    start_idx = (page - 1) * page_size
    end_idx = min(start_idx + page_size, matched_count)
    paged_df = filtered.iloc[start_idx:end_idx] if not out_of_range and matched_count > 0 else filtered.iloc[0:0]

    obs_max_val = (
        pd.to_datetime(df["as_of_date"]).max().strftime("%Y-%m-%d")
        if not df.empty and "as_of_date" in df.columns
        else eff_as_of
    )

    return sanitize_json({
        "total_universe": int(len(df)),
        "matched_count": matched_count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_next": bool(total_pages > 0 and page < total_pages),
        "has_prev": bool(page > 1 and total_pages > 0),
        "out_of_range": out_of_range,
        "observation_date_max": obs_max_val,
        "active_filters": active_filters,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "matched_count": matched_count,
            "total_pages": total_pages,
            "has_next": bool(total_pages > 0 and page < total_pages),
            "has_prev": bool(page > 1 and total_pages > 0),
            "out_of_range": out_of_range,
            "start_index": (start_idx + 1) if len(paged_df) > 0 else 0,
            "end_index": (start_idx + len(paged_df)) if len(paged_df) > 0 else 0,
        },
        "bounds": bounds,
        "results": safe_df_to_records(paged_df),
    })


def _validate_iso_date(date_str: Optional[str], param_name: str) -> Optional[str]:
    if date_str is None:
        return None
    cleaned = date_str.strip()
    if not cleaned:
        return None
    if not _ISO_DATE_RE.match(cleaned):
        raise ValueError(f"Invalid {param_name} '{date_str}'. Expected YYYY-MM-DD format.")
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"Invalid {param_name} '{date_str}'. Expected valid calendar date in YYYY-MM-DD format.") from exc
    return cleaned


def _validate_date_range(start_date: Optional[str], end_date: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    start = _validate_iso_date(start_date, "start_date")
    end = _validate_iso_date(end_date, "end_date")
    if start and end and start > end:
        raise ValueError(f"Invalid date range: start_date ({start}) cannot be after end_date ({end}).")
    return start, end


def _validate_symbols(db: DuckDBManager, symbols: Optional[Sequence[str]]) -> Optional[List[str]]:
    if not symbols:
        return None
    cleaned = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))
    if not cleaned:
        return None
    known_df = db.fetch_df("SELECT DISTINCT UPPER(symbol) AS symbol FROM companies")
    known = set(known_df["symbol"].tolist()) if not known_df.empty else set()
    invalid = [s for s in cleaned if s not in known]
    if invalid:
        raise ValueError(f"Unknown bank symbol(s): {', '.join(invalid)}. Valid symbols: {sorted(known)}.")
    return cleaned


def _validate_var_list(
    variables: Optional[Sequence[str]],
    allowed_vars: Sequence[str],
    default_vars: Sequence[str],
    field_name: str,
) -> List[str]:
    if variables is None:
        return list(default_vars)
    cleaned = list(dict.fromkeys(v.strip() for v in variables if v and v.strip()))
    if not cleaned:
        raise ValueError(f"Parameter '{field_name}' cannot be empty when specified.")
    allowed_set = set(allowed_vars)
    invalid = [v for v in cleaned if v not in allowed_set]
    if invalid:
        raise ValueError(f"Unsupported {field_name}: {', '.join(invalid)}. Allowed: {sorted(allowed_set)}.")
    return cleaned


def _load_filtered_research_df(
    db: DuckDBManager,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    symbols: Optional[Sequence[str]] = None,
) -> tuple[pd.DataFrame, Optional[str], Optional[str], Optional[List[str]]]:
    eff_start, eff_end = _validate_date_range(start_date, end_date)
    eff_symbols = _validate_symbols(db, symbols)

    clauses: List[str] = []
    params: List[Any] = []
    if eff_start:
        clauses.append("as_of_date >= ?")
        params.append(eff_start)
    if eff_end:
        clauses.append("as_of_date <= ?")
        params.append(eff_end)
    if eff_symbols:
        placeholders = ", ".join(["?"] * len(eff_symbols))
        clauses.append(f"UPPER(symbol) IN ({placeholders})")
        params.extend(eff_symbols)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    df = db.fetch_df(
        f"SELECT * FROM research_observations {where_sql} ORDER BY as_of_date ASC, symbol ASC",
        params if params else None,
    )
    return df, eff_start, eff_end, eff_symbols


def compute_descriptive_stats(
    db: DuckDBManager,
    variables: Optional[Sequence[str]] = None,
    include_returns: bool = True,
    symbols: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    default_vars = list(ALL_FUNDAMENTAL_VARS)
    if include_returns:
        default_vars += ["future_3m_return", "future_6m_return", "future_12m_return", "excess_12m_return"]

    target_vars = _validate_var_list(variables, ALLOWED_STAT_VARS, default_vars, "variables")
    df, _, _, _ = _load_filtered_research_df(db, start_date=start_date, end_date=end_date, symbols=symbols)

    analyzer = DescriptiveAnalyzer()
    if df.empty:
        empty_df = pd.DataFrame({v: pd.Series(dtype=float) for v in target_vars})
        summary_df = analyzer.summarize_variables(empty_df, target_vars, include_unavailable=True)
        num_entities = 0
    else:
        summary_df = analyzer.summarize_variables(df, target_vars, include_unavailable=True)
        num_entities = int(df["symbol"].nunique()) if "symbol" in df.columns else 0

    records = safe_df_to_records(summary_df)
    for row in records:
        row["Entities"] = num_entities
    return sanitize_json(records)


def compute_vif_analysis(
    db: DuckDBManager,
    predictors: Optional[Sequence[str]] = None,
    dependent_var: Optional[str] = None,
    symbols: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if dependent_var is not None and dependent_var not in ALLOWED_DEP_VARS:
        raise ValueError(f"Unsupported dependent_var '{dependent_var}'. Allowed: {sorted(ALLOWED_DEP_VARS)}.")

    preds = _validate_var_list(predictors, ALL_FUNDAMENTAL_VARS, DEFAULT_PREDICTORS, "predictors")
    df, _, _, _ = _load_filtered_research_df(db, start_date=start_date, end_date=end_date, symbols=symbols)

    if dependent_var and not df.empty and dependent_var in df.columns:
        df = df.dropna(subset=[dependent_var])

    if df.empty:
        empty_df = pd.DataFrame({p: pd.Series(dtype=float) for p in preds})
        vif_df = MulticollinearityAnalyzer().compute_vif(empty_df, preds)
    else:
        vif_df = MulticollinearityAnalyzer().compute_vif(df, preds)

    return sanitize_json(safe_df_to_records(vif_df))


def compute_correlations(
    db: DuckDBManager,
    method: str = "pearson",
    include_returns: bool = True,
    variables: Optional[Sequence[str]] = None,
    symbols: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    if method not in {"pearson", "spearman"}:
        raise ValueError(f"Unsupported correlation method '{method}'. Allowed: ['pearson', 'spearman'].")

    default_vars = list(ALL_FUNDAMENTAL_VARS)
    if include_returns:
        default_vars += ["future_3m_return", "future_6m_return", "future_12m_return", "excess_12m_return"]

    target_vars = _validate_var_list(variables, ALLOWED_STAT_VARS, default_vars, "variables")
    df, eff_start, eff_end, eff_symbols = _load_filtered_research_df(
        db,
        start_date=start_date,
        end_date=end_date,
        symbols=symbols,
    )

    valid_vars = [v for v in target_vars if v in df.columns] if not df.empty else target_vars
    if df.empty:
        return sanitize_json({
            "method": method,
            "start_date": eff_start,
            "end_date": eff_end,
            "symbols": eff_symbols,
            "nobs": 0,
            "complete_cases": 0,
            "variables": valid_vars,
            "matrix": [{"variable": rv, **{cv: None for cv in valid_vars}} for rv in valid_vars],
            "pvalues": [{"variable": rv, **{cv: None for cv in valid_vars}} for rv in valid_vars],
            "pair_counts": [{"variable": rv, **{cv: 0 for cv in valid_vars}} for rv in valid_vars],
        })

    analyzer = CorrelationAnalyzer()
    corr_df, p_df, count_df = analyzer.compute_correlation_matrix_with_counts(df, valid_vars, method=method)
    complete_cases = int(df[valid_vars].dropna().shape[0]) if valid_vars else 0

    matrix_rows = []
    pval_rows = []
    count_rows = []
    for row_var in valid_vars:
        c_row: Dict[str, Any] = {"variable": row_var}
        p_row: Dict[str, Any] = {"variable": row_var}
        n_row: Dict[str, Any] = {"variable": row_var}
        for col_var in valid_vars:
            c_val = corr_df.loc[row_var, col_var]
            p_val = p_df.loc[row_var, col_var]
            n_val = int(count_df.loc[row_var, col_var])
            c_row[col_var] = round(float(c_val), 4) if pd.notnull(c_val) else None
            p_row[col_var] = round(float(p_val), 4) if pd.notnull(p_val) else None
            n_row[col_var] = n_val
        matrix_rows.append(c_row)
        pval_rows.append(p_row)
        count_rows.append(n_row)

    return sanitize_json({
        "method": method,
        "start_date": eff_start,
        "end_date": eff_end,
        "symbols": eff_symbols,
        "nobs": int(len(df)),
        "complete_cases": complete_cases,
        "variables": valid_vars,
        "matrix": matrix_rows,
        "pvalues": pval_rows,
        "pair_counts": count_rows,
    })


def compute_robustness_analysis(
    db: DuckDBManager,
    model_type: str = "twoway_fe",
    dependent_var: str = "excess_12m_return",
    predictors: Optional[Sequence[str]] = None,
    cov_type: str = "clustered",
    symbols: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    if model_type not in ALLOWED_MODEL_TYPES:
        raise ValueError(f"Unsupported model_type '{model_type}'. Allowed: {sorted(ALLOWED_MODEL_TYPES)}.")
    if dependent_var not in ALLOWED_DEP_VARS:
        raise ValueError(f"Unsupported dependent_var '{dependent_var}'. Allowed: {sorted(ALLOWED_DEP_VARS)}.")
    if cov_type not in ALLOWED_COV_TYPES:
        raise ValueError(f"Unsupported cov_type '{cov_type}'. Allowed: {sorted(ALLOWED_COV_TYPES)}.")

    preds = _validate_var_list(predictors, ALL_FUNDAMENTAL_VARS, DEFAULT_PREDICTORS, "predictors")
    df, eff_start, eff_end, eff_symbols = _load_filtered_research_df(
        db,
        start_date=start_date,
        end_date=end_date,
        symbols=symbols,
    )

    suite = RobustnessSuite()
    subperiods = suite.run_subperiod_analysis(
        panel_df=df,
        dependent_var=dependent_var,
        predictors=preds,
        model_type=model_type,
        cov_type=cov_type,
    )

    return sanitize_json({
        "model_type": model_type,
        "dependent_variable": dependent_var,
        "cov_type": cov_type,
        "predictors": preds,
        "start_date": eff_start,
        "end_date": eff_end,
        "symbols": eff_symbols,
        "total_filtered_rows": int(len(df)),
        "subperiods": subperiods,
    })


def compute_regression_analysis(
    db: DuckDBManager,
    model_type: str = "twoway_fe",
    dependent_var: str = "excess_12m_return",
    predictors: Optional[List[str]] = None,
    cov_type: str = "clustered",
    symbols: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    if model_type not in ALLOWED_MODEL_TYPES:
        raise ValueError(f"Unsupported model_type '{model_type}'. Allowed: {sorted(ALLOWED_MODEL_TYPES)}.")
    if dependent_var not in ALLOWED_DEP_VARS:
        raise ValueError(f"Unsupported dependent_var '{dependent_var}'. Allowed: {sorted(ALLOWED_DEP_VARS)}.")
    if cov_type not in ALLOWED_COV_TYPES:
        raise ValueError(f"Unsupported cov_type '{cov_type}'. Allowed: {sorted(ALLOWED_COV_TYPES)}.")

    m_type = model_type
    dep = dependent_var
    c_type = cov_type
    preds = _validate_var_list(predictors, ALL_FUNDAMENTAL_VARS, DEFAULT_PREDICTORS, "predictors")
    df, _, _, _ = _load_filtered_research_df(
        db,
        start_date=start_date,
        end_date=end_date,
        symbols=symbols,
    )

    valid_sample = df[[dep] + preds + ["symbol", "as_of_date"]].dropna() if not df.empty else df
    valid_n = int(valid_sample.shape[0]) if not df.empty else 0
    if valid_n < 10:
        return sanitize_json({
            "estimable": False,
            "insufficient_data": True,
            "message": f"Only {valid_n} observations have realized {dep} values in this date range (minimum 10 required). Widen the date range or choose a shorter return horizon (e.g. 3M).",
            "engine": PanelEconometricEngine.available_engine(),
            "model_type": m_type,
            "dependent_variable": dep,
            "cov_type": c_type,
            "nobs": valid_n,
            "num_entities": int(valid_sample["symbol"].nunique()) if valid_n > 0 else 0,
            "df_resid": 0,
            "r_squared": None,
            "r_squared_type": "overall" if m_type == "pooled_ols" else "within",
            "r_squared_within": None,
            "r_squared_overall": None,
            "r_squared_between": None,
            "adj_r_squared": None,
            "f_statistic": None,
            "f_pvalue": None,
            "coefficients": [],
            "vif": [],
        })

    engine = PanelEconometricEngine()
    try:
        res = engine.fit_model(
            panel_df=df,
            dependent_var=dep,
            predictors=preds,
            model_type=m_type,
            cov_type=c_type,
        )
    except EconometricError as e:
        return sanitize_json({
            "estimable": False,
            "insufficient_data": True,
            "message": str(e),
            "engine": PanelEconometricEngine.available_engine(),
            "model_type": m_type,
            "dependent_variable": dep,
            "cov_type": c_type,
            "nobs": valid_n,
            "num_entities": int(valid_sample["symbol"].nunique()) if valid_n > 0 else 0,
            "df_resid": 0,
            "r_squared": None,
            "r_squared_type": "overall" if m_type == "pooled_ols" else "within",
            "r_squared_within": None,
            "r_squared_overall": None,
            "r_squared_between": None,
            "adj_r_squared": None,
            "f_statistic": None,
            "f_pvalue": None,
            "coefficients": [],
            "vif": [],
        })

    # Compute BH FDR q-values on estimated predictor coefficients (exclude const for FDR)
    coefs = res.get("coefficients", [])
    pred_coefs = [c for c in coefs if c["variable"] != "const"]
    if pred_coefs:
        robust = RobustnessSuite()
        fdr = robust.apply_fdr_correction([c["p_value"] for c in pred_coefs])
        for c, q, rej in zip(pred_coefs, fdr["pvals_corrected"], fdr["reject"]):
            c["fdr_q_value"] = q
            c["fdr_significant"] = rej

    # Compute VIF aligned with estimation sample
    vif_records = []
    if len(preds) >= 2:
        vif_df = MulticollinearityAnalyzer().compute_vif(valid_sample, preds)
        vif_records = safe_df_to_records(vif_df)

    res["vif"] = vif_records
    return sanitize_json(res)


def predict_bank_return(
    db: DuckDBManager,
    symbol: str,
    roa: Optional[float] = None,
    nim: Optional[float] = None,
    nnpa_ratio: Optional[float] = None,
    crar: Optional[float] = None,
    casa_ratio: Optional[float] = None,
    model_type: str = "bank_fe",
    as_of_date: Optional[str] = None,
    cov_type: str = "clustered",
) -> Dict[str, Any]:
    """
    Produces a statistically valid 12M excess return prediction using live OLS / LSDV estimation
    on research_observations. Distinguishes conditional mean CI from future observation PI,
    and rejects unidentifiable fixed-effect scenarios (unknown entity or future time effect).
    """
    allowed_pred_models = {"bank_fe", "pooled_ols", "twoway_fe"}
    if model_type not in allowed_pred_models:
        raise ValueError(f"Unsupported prediction model_type '{model_type}'. Allowed: {sorted(allowed_pred_models)}.")
    if cov_type not in ALLOWED_COV_TYPES:
        raise ValueError(f"Unsupported cov_type '{cov_type}'. Allowed: {sorted(ALLOWED_COV_TYPES)}.")

    panel_df = db.fetch_df("SELECT * FROM research_observations ORDER BY as_of_date ASC")
    if panel_df.empty:
        return sanitize_json({
            "symbol": symbol,
            "prediction_available": False,
            "prediction_type": "no_training_data",
            "unavailable_reason": "Research observations panel is empty; cannot estimate regression model.",
            "prediction": {
                "predicted_excess_12m_return": None,
                "predicted_return_pct": None,
                "confidence_interval": None,
                "prediction_interval": None,
                "mean_se": None,
                "prediction_se": None,
                "risk_classification": "UNAVAILABLE",
                "risk_color": "slate",
            },
            "inputs_used": {},
            "z_scores": {},
            "composite_f_score": None,
            "quality_tercile": "Unavailable",
            "factor_contributions": [],
            "model_metadata": {"model_type": model_type, "cov_type": cov_type, "nobs": 0},
            "latest_actual": None,
        })

    # Fetch latest row for requested bank (never substitute hardcoded fixture constants)
    sym_rows = panel_df[panel_df["symbol"] == symbol].sort_values("as_of_date", ascending=False)
    latest_data: Dict[str, Any] = safe_df_to_records(sym_rows.head(1))[0] if not sym_rows.empty else {}

    user_overrides = {
        "roa": roa,
        "nim": nim,
        "nnpa_ratio": nnpa_ratio,
        "crar": crar,
        "casa_ratio": casa_ratio,
    }
    final_inputs: Dict[str, Optional[float]] = {}
    for var in DEFAULT_PREDICTORS:
        u_val = user_overrides.get(var)
        if u_val is not None:
            final_inputs[var] = float(u_val)
        elif latest_data.get(var) is not None:
            final_inputs[var] = float(latest_data[var])
        else:
            final_inputs[var] = None

    # Compute live canonical 6-factor z-scores from training panel (no hardcoded fixture means)
    canonical_signals = [
        ("roa", 1.0),
        ("roe", 1.0),
        ("nim", 1.0),
        ("nnpa_ratio", -1.0),
        ("crar", 1.0),
        ("eps_growth_yoy", 1.0),
    ]
    live_inputs_for_z: Dict[str, Optional[float]] = {
        "roa": final_inputs.get("roa"),
        "roe": float(latest_data["roe"]) if latest_data.get("roe") is not None else None,
        "nim": final_inputs.get("nim"),
        "nnpa_ratio": final_inputs.get("nnpa_ratio"),
        "crar": final_inputs.get("crar"),
        "eps_growth_yoy": float(latest_data["eps_growth_yoy"]) if latest_data.get("eps_growth_yoy") is not None else None,
    }

    z_scores: Dict[str, Optional[float]] = {}
    valid_z: List[float] = []
    for var, weight in canonical_signals:
        x_v = live_inputs_for_z.get(var)
        if x_v is None or var not in panel_df.columns:
            z_scores[var] = None
            continue
        col_ser = pd.to_numeric(panel_df[var], errors="coerce").dropna()
        if len(col_ser) >= 2 and float(col_ser.std(ddof=1)) > 1e-12:
            z_val = ((float(x_v) - float(col_ser.mean())) / float(col_ser.std(ddof=1))) * weight
            z_scores[var] = round(z_val, 3)
            valid_z.append(z_val)
        else:
            z_scores[var] = None

    composite_z: Optional[float] = round(float(np.mean(valid_z)), 4) if len(valid_z) >= 3 else None
    if composite_z is None:
        quality_tercile = "Unavailable (<3 canonical factors)"
    elif composite_z > 0.3:
        quality_tercile = "Tercile 3 (Strong Fundamentals)"
    elif composite_z > -0.3:
        quality_tercile = "Tercile 2 (Median Fundamentals)"
    else:
        quality_tercile = "Tercile 1 (Distressed / Weak)"

    engine = PanelEconometricEngine()
    try:
        clean_inputs = {k: float(v) for k, v in final_inputs.items() if v is not None}
        pred_out = engine.fit_and_predict(
            panel_df=panel_df,
            dependent_var="excess_12m_return",
            predictors=list(DEFAULT_PREDICTORS),
            input_values=clean_inputs,
            symbol=symbol,
            as_of_date=as_of_date,
            model_type=model_type,
            cov_type=cov_type,
        )
    except EconometricError as e:
        pred_out = {
            "prediction_available": False,
            "prediction_type": "unestimable_model",
            "unavailable_reason": str(e),
        }

    if not pred_out.get("prediction_available"):
        return sanitize_json({
            "symbol": symbol,
            "prediction_available": False,
            "prediction_type": pred_out.get("prediction_type", "unavailable"),
            "unavailable_reason": pred_out.get("unavailable_reason", "Prediction unavailable."),
            "prediction": {
                "predicted_excess_12m_return": None,
                "predicted_return_pct": None,
                "confidence_interval": None,
                "prediction_interval": None,
                "mean_se": None,
                "prediction_se": None,
                "risk_classification": "UNAVAILABLE",
                "risk_color": "slate",
            },
            "inputs_used": final_inputs,
            "z_scores": z_scores,
            "composite_f_score": composite_z,
            "composite_f_score_factors": len(valid_z),
            "quality_tercile": quality_tercile,
            "factor_contributions": [],
            "model_metadata": {
                "model_type": model_type,
                "cov_type": cov_type,
                "dependent_variable": "excess_12m_return",
                "nobs": int(panel_df[["excess_12m_return"] + list(DEFAULT_PREDICTORS)].dropna().shape[0]),
            },
            "latest_actual": {
                "as_of_date": latest_data.get("as_of_date"),
                "reporting_period": latest_data.get("reporting_period"),
                "actual_excess_12m_return": latest_data.get("excess_12m_return"),
            } if latest_data else None,
        })

    model_summary = pred_out["model_summary"]
    coef_map = {c["variable"]: c for c in model_summary["coefficients"]}

    factor_contributions = []
    for var in DEFAULT_PREDICTORS:
        beta = coef_map.get(var, {}).get("coefficient", 0.0)
        p_val = coef_map.get(var, {}).get("p_value", 1.0)
        x_val = float(final_inputs[var])  # guaranteed non-None when prediction_available
        factor_contributions.append({
            "variable": var,
            "input_value": round(x_val, 4),
            "coefficient": round(beta, 6),
            "contribution": round(beta * x_val, 6),
            "p_value": round(p_val, 4),
            "significant": p_val < 0.05,
        })

    predicted_return = float(pred_out["predicted_value"])
    mean_se = float(pred_out["mean_se"])
    prediction_se = float(pred_out["prediction_se"])
    ci_lower, ci_upper = pred_out["confidence_interval"]
    pi_lower, pi_upper = pred_out["prediction_interval"]

    if predicted_return > 0.05:
        risk_label, risk_color = "BULLISH", "green"
    elif predicted_return > -0.05:
        risk_label, risk_color = "NEUTRAL", "amber"
    else:
        risk_label, risk_color = "BEARISH", "rose"

    return sanitize_json({
        "symbol": symbol,
        "prediction_available": True,
        "prediction_type": pred_out["prediction_type"],
        "unavailable_reason": None,
        "prediction": {
            "predicted_excess_12m_return": round(predicted_return, 6),
            "predicted_return_pct": round(predicted_return * 100.0, 2),
            "confidence_interval": {
                "interval_type": "conditional_mean_95_ci",
                "df": pred_out["ci_df"],
                "t_critical": round(pred_out["t_critical"], 4),
                "lower": round(ci_lower, 6),
                "upper": round(ci_upper, 6),
                "lower_pct": round(ci_lower * 100.0, 2),
                "upper_pct": round(ci_upper * 100.0, 2),
            },
            "prediction_interval": {
                "interval_type": "future_observation_95_pi",
                "df": pred_out["ci_df"],
                "t_critical": round(pred_out["t_critical"], 4),
                "lower": round(pi_lower, 6),
                "upper": round(pi_upper, 6),
                "lower_pct": round(pi_lower * 100.0, 2),
                "upper_pct": round(pi_upper * 100.0, 2),
            },
            "mean_se": round(mean_se, 6),
            "prediction_se": round(prediction_se, 6),
            "intercept_and_fe_contribution": round(pred_out["intercept_and_fe_contribution"], 6),
            "entity_fixed_effect": round(pred_out["entity_fixed_effect"], 6) if pred_out["entity_fixed_effect"] is not None else None,
            "time_fixed_effect": round(pred_out["time_fixed_effect"], 6) if pred_out["time_fixed_effect"] is not None else None,
            "risk_classification": risk_label,
            "risk_color": risk_color,
        },
        "inputs_used": final_inputs,
        "z_scores": z_scores,
        "composite_f_score": composite_z,
        "composite_f_score_factors": len(valid_z),
        "quality_tercile": quality_tercile,
        "factor_contributions": factor_contributions,
        "model_metadata": {
            "engine": model_summary.get("engine"),
            "model_type": model_summary.get("model_type"),
            "cov_type": model_summary.get("cov_type"),
            "se_method": model_summary.get("se_method"),
            "r_squared": model_summary.get("r_squared"),
            "r_squared_type": model_summary.get("r_squared_type"),
            "r_squared_between": model_summary.get("r_squared_between"),
            "f_statistic": model_summary.get("f_statistic"),
            "f_pvalue": model_summary.get("f_pvalue"),
            "nobs": model_summary.get("nobs"),
            "df_resid": model_summary.get("df_resid"),
            "dependent_variable": model_summary.get("dependent_variable", "excess_12m_return"),
        },
        "latest_actual": {
            "as_of_date": latest_data.get("as_of_date"),
            "reporting_period": latest_data.get("reporting_period"),
            "actual_excess_12m_return": latest_data.get("excess_12m_return"),
        } if latest_data else None,
    })


_ALLOWED_PORTFOLIO_FACTORS = {
    "composite_f_score",
    "roa",
    "roe",
    "nim",
    "gnpa_ratio",
    "nnpa_ratio",
    "provision_coverage_ratio",
    "crar",
    "casa_ratio",
    "cost_to_income_ratio",
    "loan_growth_yoy",
    "deposit_growth_yoy",
    "pb_ratio",
    "pe_ratio",
}
_DEFAULT_INVERTED_FACTORS = {"nnpa_ratio", "gnpa_ratio", "cost_to_income_ratio"}
_REBALANCE_CONFIG = {
    "quarterly": {"step_quarters": 1, "expected_horizon": "3m", "horizon_months": 3, "periods_per_year": 4.0},
    "semi_annual": {"step_quarters": 2, "expected_horizon": "6m", "horizon_months": 6, "periods_per_year": 2.0},
    "annual": {"step_quarters": 4, "expected_horizon": "12m", "horizon_months": 12, "periods_per_year": 1.0},
}


def _resolve_mar_annual(mar_pct: Optional[float], default_rf_annual: float) -> float:
    if mar_pct is None:
        return float(default_rf_annual)
    val = float(mar_pct)
    if not math.isfinite(val) or val <= -100.0:
        raise ValueError("Parameter 'mar_pct' must be a finite percentage strictly greater than -100.0.")
    return val / 100.0


def _avg_rebalance_to(turnovers: List[float]) -> Optional[float]:
    if not turnovers:
        return None
    if len(turnovers) == 1:
        return round(turnovers[0] * 100.0, 2)
    return round(float(np.mean(turnovers[1:])) * 100.0, 2)


def _build_strategy_metrics_entry(
    strategy_id: str,
    name: str,
    gross_returns: List[float],
    net_returns: List[float],
    benchmark_returns: List[float],
    turnovers: Optional[List[float]],
    periods_per_year: float,
    rf_annual: float,
    mar_annual: float,
    rebalances_count: Optional[int] = None,
) -> Dict[str, Any]:
    net_m = _compute_return_series_metrics(
        net_returns,
        periods_per_year=periods_per_year,
        rf_annual=rf_annual,
        mar_annual=mar_annual,
    )
    gross_m = _compute_return_series_metrics(
        gross_returns,
        periods_per_year=periods_per_year,
        rf_annual=rf_annual,
        mar_annual=mar_annual,
    )
    bm_m = _compute_return_series_metrics(
        benchmark_returns,
        periods_per_year=periods_per_year,
        rf_annual=rf_annual,
        mar_annual=mar_annual,
    )

    gross_cum = gross_m.get("cumulative_return_pct")
    net_cum = net_m.get("cumulative_return_pct")
    gross_cagr = gross_m.get("annualized_return_pct")
    net_cagr = net_m.get("annualized_return_pct")
    bm_cum = bm_m.get("cumulative_return_pct")
    bm_cagr = bm_m.get("annualized_return_pct")

    win_count = sum(1 for r in net_returns if r > 0.0)
    loss_count = sum(1 for r in net_returns if r < 0.0)
    total_periods = len(net_returns)

    return {
        "id": strategy_id,
        "name": name,
        **net_m,
        "gross_cumulative_return_pct": gross_cum,
        "gross_annualized_return_pct": gross_cagr,
        "total_cost_drag_pct": round(gross_cum - net_cum, 2) if (gross_cum is not None and net_cum is not None) else None,
        "benchmark_excess_cumulative_pct": round(net_cum - bm_cum, 2) if (net_cum is not None and bm_cum is not None) else None,
        "benchmark_excess_cagr_pct": round(net_cagr - bm_cagr, 2) if (net_cagr is not None and bm_cagr is not None) else None,
        "avg_rebalance_turnover_pct": _avg_rebalance_to(turnovers) if turnovers is not None else None,
        "num_rebalances": rebalances_count if rebalances_count is not None else (len(turnovers) if turnovers is not None else 0),
        "winning_periods": int(win_count),
        "losing_periods": int(loss_count),
        "win_rate_pct": round((win_count / total_periods) * 100.0, 2) if total_periods > 0 else None,
    }


def _compute_benchmark_period_returns(
    db: DuckDBManager,
    dates_ts: List[pd.Timestamp],
    horizon_months: int,
    benchmark_symbol: str,
    panel_df: Optional[pd.DataFrame] = None,
) -> Dict[pd.Timestamp, Optional[float]]:
    if benchmark_symbol not in {"^NSEBANK", "^NSEI"}:
        raise ValueError(f"Unsupported benchmark_symbol '{benchmark_symbol}'. Allowed: ['^NSEBANK', '^NSEI'].")

    bm_col = f"benchmark_{horizon_months}m_return"
    if benchmark_symbol == "^NSEBANK" and panel_df is not None and bm_col in panel_df.columns:
        tmp = panel_df.dropna(subset=[bm_col, "as_of_date"]).copy()
        tmp["_dt"] = pd.to_datetime(tmp["as_of_date"])
        grouped = tmp.groupby("_dt")[bm_col].mean()
        return {
            dt: (float(grouped.loc[dt]) if dt in grouped.index and pd.notnull(grouped.loc[dt]) else None)
            for dt in dates_ts
        }

    bm_df = db.fetch_df(
        """
        SELECT trade_date, COALESCE(adj_close_price, close_price) AS px
        FROM benchmarks
        WHERE benchmark_symbol = ?
        ORDER BY trade_date ASC
        """,
        [benchmark_symbol],
    )
    if bm_df.empty:
        return {dt: None for dt in dates_ts}

    bm_df["trade_date"] = pd.to_datetime(bm_df["trade_date"])
    bm_df["px"] = pd.to_numeric(bm_df["px"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    bm_df = bm_df.dropna(subset=["px"]).sort_values("trade_date")
    if bm_df.empty:
        return {dt: None for dt in dates_ts}

    trade_dates = bm_df["trade_date"].to_numpy()
    prices = bm_df["px"].to_numpy(dtype=float)
    max_trade_dt = pd.Timestamp(trade_dates[-1])

    def _lookup_px(target: pd.Timestamp) -> Optional[float]:
        idx = int(np.searchsorted(trade_dates, np.datetime64(target), side="right")) - 1
        if idx < 0:
            return None
        matched_dt = pd.Timestamp(trade_dates[idx])
        if (target - matched_dt).days > 14:
            return None
        px = float(prices[idx])
        return px if math.isfinite(px) and px > 0.0 else None

    out: Dict[pd.Timestamp, Optional[float]] = {}
    for dt in dates_ts:
        target_end = dt + pd.DateOffset(months=horizon_months)
        if target_end > max_trade_dt + pd.Timedelta(days=5):
            out[dt] = None
            continue
        p0 = _lookup_px(dt)
        p1 = _lookup_px(target_end)
        if p0 is None or p1 is None or p0 <= 0.0:
            out[dt] = None
        else:
            out[dt] = (p1 / p0) - 1.0
    return out


def compute_portfolio_analysis(
    db: DuckDBManager,
    factor_col: str = "composite_f_score",
    transaction_cost_bps: float = 0.0,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    mar_pct: Optional[float] = None,
) -> Dict[str, Any]:
    if factor_col not in _ALLOWED_PORTFOLIO_FACTORS:
        raise ValueError(f"Unsupported factor '{factor_col}'. Allowed: {sorted(_ALLOWED_PORTFOLIO_FACTORS)}.")
    factor = factor_col

    bps_val = float(transaction_cost_bps)
    if not math.isfinite(bps_val) or bps_val < 0.0 or bps_val > 200.0:
        raise ValueError("Parameter 'transaction_cost_bps' must be finite and between 0 and 200 bps.")
    bps = bps_val

    eff_start, eff_end = _validate_date_range(start_date, end_date)
    settings = get_settings()
    rf_annual = settings.research.risk_free_rate_annual
    mar_annual = _resolve_mar_annual(mar_pct, rf_annual)

    clause, params = _build_date_filter("as_of_date", eff_start, eff_end)
    where_sql = f"WHERE {clause}" if clause else ""
    df = db.fetch_df(f"SELECT * FROM research_observations {where_sql} ORDER BY as_of_date ASC", params if params else None)

    if df.empty:
        return sanitize_json({
            "factor_col": factor,
            "signal_inverted": factor in _DEFAULT_INVERTED_FACTORS,
            "transaction_cost_bps": bps,
            "risk_free_rate_annual_pct": round(rf_annual * 100.0, 2),
            "mar_annual_pct": round(mar_annual * 100.0, 2),
            "num_quarters": 0,
            "strategies_summary": [],
            "cumulative_series": [],
            "tercile_12m_excess_sort": {"error": "No observations in selected range."},
        })

    # 1. Existing 12M forward excess-return tercile sort (via PortfolioSortingEngine)
    invert_signal = factor in _DEFAULT_INVERTED_FACTORS
    sort_df = df.copy()
    sort_col_used = "_sort_signal"
    sort_df[sort_col_used] = -sort_df[factor] if invert_signal else sort_df[factor]

    engine = PortfolioSortingEngine()
    sort_12m = engine.run_portfolio_sort(
        panel_df=sort_df,
        factor_col=sort_col_used,
        return_col="excess_12m_return",
        num_quantiles=3,
        transaction_cost_bps=bps,
    )

    # 2. Non-overlapping quarterly holding curves (future_3m_return & benchmark_3m_return)
    q_df = sort_df.dropna(subset=[sort_col_used, "future_3m_return", "benchmark_3m_return", "as_of_date"]).copy()
    q_df["as_of_date"] = pd.to_datetime(q_df["as_of_date"])
    cost_rate = bps / 10000.0

    dates = sorted(q_df["as_of_date"].unique())
    curve_rows: List[Dict[str, Any]] = []
    cum_ew = 100.0
    cum_t3 = 100.0
    cum_t2 = 100.0
    cum_t1 = 100.0
    cum_bm = 100.0

    gross_rets_ew: List[float] = []
    gross_rets_t3: List[float] = []
    gross_rets_t2: List[float] = []
    gross_rets_t1: List[float] = []

    rets_ew: List[float] = []
    rets_t3: List[float] = []
    rets_t2: List[float] = []
    rets_t1: List[float] = []
    rets_bm: List[float] = []

    turnovers_ew: List[float] = []
    turnovers_t3: List[float] = []
    turnovers_t2: List[float] = []
    turnovers_t1: List[float] = []

    prev_drifted_ew: Optional[pd.Series] = None
    prev_drifted_t3: Optional[pd.Series] = None
    prev_drifted_t2: Optional[pd.Series] = None
    prev_drifted_t1: Optional[pd.Series] = None

    peak_ew = 100.0
    peak_t3 = 100.0
    peak_bm = 100.0

    for dt in dates:
        sub = q_df[q_df["as_of_date"] == dt].copy()
        if len(sub) < 3:
            continue
        sub["q"] = pd.qcut(sub[sort_col_used].rank(method="first"), q=3, labels=False) + 1

        ret_series = pd.Series(sub["future_3m_return"].astype(float).values, index=sub["symbol"].values)

        w_ew = normalize_portfolio_weights({sym: 1.0 for sym in sub["symbol"]})
        w_t1 = normalize_portfolio_weights({sym: 1.0 for sym in sub[sub["q"] == 1]["symbol"]})
        w_t2 = normalize_portfolio_weights({sym: 1.0 for sym in sub[sub["q"] == 2]["symbol"]})
        w_t3 = normalize_portfolio_weights({sym: 1.0 for sym in sub[sub["q"] == 3]["symbol"]})

        gross_ew = compute_weighted_portfolio_return(ret_series, w_ew)
        gross_t1 = compute_weighted_portfolio_return(ret_series, w_t1)
        gross_t2 = compute_weighted_portfolio_return(ret_series, w_t2)
        gross_t3 = compute_weighted_portfolio_return(ret_series, w_t3)
        if None in (gross_ew, gross_t1, gross_t2, gross_t3):
            continue

        to_ew, notional_ew = compute_rebalance_turnover(prev_drifted_ew, w_ew)
        to_t1, notional_t1 = compute_rebalance_turnover(prev_drifted_t1, w_t1)
        to_t2, notional_t2 = compute_rebalance_turnover(prev_drifted_t2, w_t2)
        to_t3, notional_t3 = compute_rebalance_turnover(prev_drifted_t3, w_t3)

        r_ew = float(gross_ew) - (notional_ew * cost_rate)
        r_t1 = float(gross_t1) - (notional_t1 * cost_rate)
        r_t2 = float(gross_t2) - (notional_t2 * cost_rate)
        r_t3 = float(gross_t3) - (notional_t3 * cost_rate)
        r_bm = float(sub["benchmark_3m_return"].mean())

        prev_drifted_ew = drift_weights(w_ew, ret_series)
        prev_drifted_t1 = drift_weights(w_t1, ret_series)
        prev_drifted_t2 = drift_weights(w_t2, ret_series)
        prev_drifted_t3 = drift_weights(w_t3, ret_series)

        turnovers_ew.append(to_ew)
        turnovers_t1.append(to_t1)
        turnovers_t2.append(to_t2)
        turnovers_t3.append(to_t3)

        gross_rets_ew.append(float(gross_ew))
        gross_rets_t1.append(float(gross_t1))
        gross_rets_t2.append(float(gross_t2))
        gross_rets_t3.append(float(gross_t3))

        cum_ew *= (1.0 + r_ew)
        cum_t1 *= (1.0 + r_t1)
        cum_t2 *= (1.0 + r_t2)
        cum_t3 *= (1.0 + r_t3)
        cum_bm *= (1.0 + r_bm)

        peak_ew = max(peak_ew, cum_ew)
        peak_t3 = max(peak_t3, cum_t3)
        peak_bm = max(peak_bm, cum_bm)

        rets_ew.append(r_ew)
        rets_t1.append(r_t1)
        rets_t2.append(r_t2)
        rets_t3.append(r_t3)
        rets_bm.append(r_bm)

        curve_rows.append({
            "date": pd.Timestamp(dt).strftime("%Y-%m-%d"),
            "reporting_period": str(sub["reporting_period"].iloc[0]),
            "equal_weight_idx": round(cum_ew, 2),
            "tercile_3_idx": round(cum_t3, 2),
            "tercile_2_idx": round(cum_t2, 2),
            "tercile_1_idx": round(cum_t1, 2),
            "benchmark_idx": round(cum_bm, 2),
            "ew_drawdown_pct": round(((cum_ew / peak_ew) - 1.0) * 100.0, 2),
            "t3_drawdown_pct": round(((cum_t3 / peak_t3) - 1.0) * 100.0, 2),
            "bm_drawdown_pct": round(((cum_bm / peak_bm) - 1.0) * 100.0, 2),
            "ew_q_ret_pct": round(r_ew * 100.0, 2),
            "t3_q_ret_pct": round(r_t3 * 100.0, 2),
            "t1_q_ret_pct": round(r_t1 * 100.0, 2),
            "bm_q_ret_pct": round(r_bm * 100.0, 2),
            "ew_turnover_pct": round(to_ew * 100.0, 2),
            "t3_turnover_pct": round(to_t3 * 100.0, 2),
        })

    strategies = [
        _build_strategy_metrics_entry(
            "Equal_Weighted",
            "Equal-Weighted NIFTY Bank Portfolio",
            gross_rets_ew,
            rets_ew,
            rets_bm,
            turnovers_ew,
            4.0,
            rf_annual,
            mar_annual,
        ),
        _build_strategy_metrics_entry(
            "Tercile_3",
            f"Top Tercile (High {factor}{' Inverted' if invert_signal else ''})",
            gross_rets_t3,
            rets_t3,
            rets_bm,
            turnovers_t3,
            4.0,
            rf_annual,
            mar_annual,
        ),
        _build_strategy_metrics_entry(
            "Tercile_2",
            "Middle Tercile (Median Factor)",
            gross_rets_t2,
            rets_t2,
            rets_bm,
            turnovers_t2,
            4.0,
            rf_annual,
            mar_annual,
        ),
        _build_strategy_metrics_entry(
            "Tercile_1",
            f"Bottom Tercile (Low {factor}{' Inverted' if invert_signal else ''})",
            gross_rets_t1,
            rets_t1,
            rets_bm,
            turnovers_t1,
            4.0,
            rf_annual,
            mar_annual,
        ),
        _build_strategy_metrics_entry(
            "Benchmark_NSEBANK",
            "NIFTY Bank Benchmark (^NSEBANK)",
            rets_bm,
            rets_bm,
            rets_bm,
            None,
            4.0,
            rf_annual,
            mar_annual,
            rebalances_count=0,
        ),
    ]

    return sanitize_json({
        "factor_col": factor,
        "signal_inverted": invert_signal,
        "transaction_cost_bps": bps,
        "risk_free_rate_annual_pct": round(rf_annual * 100.0, 2),
        "mar_annual_pct": round(mar_annual * 100.0, 2),
        "num_quarters": len(curve_rows),
        "strategies_summary": strategies,
        "cumulative_series": curve_rows,
        "tercile_12m_excess_sort": sort_12m,
    })


def _validate_custom_weights(
    db: DuckDBManager,
    weights_pct: Dict[str, float],
    normalize_weights: bool,
) -> tuple[Dict[str, float], Dict[str, float], pd.Series, float]:
    if not weights_pct:
        raise ValueError("Portfolio weights cannot be empty.")

    cleaned: Dict[str, float] = {}
    for raw_sym, raw_w in weights_pct.items():
        sym = str(raw_sym).strip().upper()
        if not sym:
            raise ValueError("Portfolio weights contain an empty ticker symbol.")
        try:
            w_val = float(raw_w)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Weight for '{sym}' must be a valid finite number.") from exc
        if not math.isfinite(w_val):
            raise ValueError(f"Weight for '{sym}' must be finite (no NaN or Infinity).")
        if w_val < 0.0:
            raise ValueError(f"Negative weight ({w_val}%) for '{sym}' is not permitted (long-only portfolios only).")
        cleaned[sym] = cleaned.get(sym, 0.0) + w_val

    _validate_symbols(db, list(cleaned.keys()))

    total_pct = float(sum(cleaned.values()))
    if total_pct <= 1e-12:
        raise ValueError("All portfolio weights are zero; at least one positive weight is required.")

    if not normalize_weights and abs(total_pct - 100.0) > 0.01:
        raise ValueError(
            f"Portfolio weights sum to {total_pct:.2f}% (must equal 100.00%, or enable explicit normalization)."
        )

    positive = {k: v for k, v in cleaned.items() if v > 1e-12}
    norm_series = normalize_portfolio_weights(positive, allow_short=False)
    effective_pct = {k: round(float(v) * 100.0, 4) for k, v in norm_series.items()}
    return cleaned, effective_pct, norm_series, round(total_pct, 4)


def compute_custom_portfolio_analysis(
    db: DuckDBManager,
    weights_pct: Dict[str, float],
    normalize_weights: bool = False,
    rebalance_mode: str = "quarterly",
    missing_return_policy: str = "strict",
    transaction_cost_bps: float = 0.0,
    mar_pct: Optional[float] = None,
    benchmark_symbol: str = "^NSEBANK",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    if rebalance_mode not in {"quarterly", "buy_and_hold"}:
        raise ValueError("Unsupported rebalance_mode. Allowed: ['quarterly', 'buy_and_hold'].")
    if missing_return_policy not in {"strict", "renormalize_available"}:
        raise ValueError("Unsupported missing_return_policy. Allowed: ['strict', 'renormalize_available'].")
    bps_val = float(transaction_cost_bps)
    if not math.isfinite(bps_val) or bps_val < 0.0 or bps_val > 200.0:
        raise ValueError("Parameter 'transaction_cost_bps' must be finite and between 0 and 200 bps.")

    eff_start, eff_end = _validate_date_range(start_date, end_date)
    settings = get_settings()
    rf_annual = settings.research.risk_free_rate_annual
    mar_annual = _resolve_mar_annual(mar_pct, rf_annual)

    submitted_pct, effective_pct, target_w_series, submitted_sum_pct = _validate_custom_weights(
        db,
        weights_pct=weights_pct,
        normalize_weights=normalize_weights,
    )
    active_symbols = list(target_w_series.index)

    df, _, _, _ = _load_filtered_research_df(
        db,
        start_date=eff_start,
        end_date=eff_end,
        symbols=active_symbols,
    )
    if df.empty:
        return sanitize_json({
            "estimable": False,
            "message": "No observations match the selected banks and date range.",
            "submitted_weights_pct": submitted_pct,
            "submitted_weight_sum_pct": submitted_sum_pct,
            "effective_weights_pct": effective_pct,
            "weights_normalized": bool(normalize_weights and abs(submitted_sum_pct - 100.0) > 0.01),
            "rebalance_mode": rebalance_mode,
            "missing_return_policy": missing_return_policy,
            "benchmark_symbol": benchmark_symbol,
            "transaction_cost_bps": bps_val,
            "risk_free_rate_annual_pct": round(rf_annual * 100.0, 2),
            "mar_annual_pct": round(mar_annual * 100.0, 2),
            "num_periods": 0,
            "skipped_periods": [],
            "renormalized_periods": [],
            "strategies_summary": [],
            "cumulative_series": [],
            "constituent_exposures": [],
            "rebalance_log": [],
        })

    df["as_of_date"] = pd.to_datetime(df["as_of_date"])
    dates = sorted(df["as_of_date"].unique())
    bm_returns_map = _compute_benchmark_period_returns(
        db,
        dates_ts=[pd.Timestamp(d) for d in dates],
        horizon_months=3,
        benchmark_symbol=benchmark_symbol,
        panel_df=df,
    )

    cost_rate = bps_val / 10000.0
    cum_custom_net = 100.0
    cum_custom_gross = 100.0
    cum_ew_net = 100.0
    cum_bm = 100.0
    peak_custom = 100.0
    peak_ew = 100.0
    peak_bm = 100.0

    gross_custom: List[float] = []
    net_custom: List[float] = []
    gross_ew: List[float] = []
    net_ew: List[float] = []
    bm_list: List[float] = []
    turnovers_custom: List[float] = []
    turnovers_ew: List[float] = []

    prev_drifted_custom: Optional[pd.Series] = None
    prev_drifted_ew: Optional[pd.Series] = None

    skipped_periods: List[Dict[str, Any]] = []
    renormalized_periods: List[Dict[str, Any]] = []
    curve_rows: List[Dict[str, Any]] = []
    rebalance_log: List[Dict[str, Any]] = []

    sym_contrib: Dict[str, List[float]] = {s: [] for s in active_symbols}
    sym_rets: Dict[str, List[float]] = {s: [] for s in active_symbols}
    sym_weights_used: Dict[str, List[float]] = {s: [] for s in active_symbols}
    rebalance_count = 0

    for dt in dates:
        dt_ts = pd.Timestamp(dt)
        sub = df[df["as_of_date"] == dt_ts]
        rep_period = str(sub["reporting_period"].iloc[0]) if not sub.empty else dt_ts.strftime("%Y-%m-%d")
        valid_sub = sub.dropna(subset=["future_3m_return"]).copy()
        valid_sub["future_3m_return"] = pd.to_numeric(valid_sub["future_3m_return"], errors="coerce")
        valid_sub = valid_sub[np.isfinite(valid_sub["future_3m_return"])]

        ret_map = {
            str(r["symbol"]).upper(): float(r["future_3m_return"])
            for _, r in valid_sub.iterrows()
        }
        missing_syms = [s for s in active_symbols if s not in ret_map]
        bm_r = bm_returns_map.get(dt_ts)
        if bm_r is None or not math.isfinite(bm_r):
            skipped_periods.append({
                "date": dt_ts.strftime("%Y-%m-%d"),
                "reporting_period": rep_period,
                "reason": f"Missing {benchmark_symbol} benchmark return",
                "missing_symbols": missing_syms,
            })
            continue

        if missing_syms and missing_return_policy == "strict":
            skipped_periods.append({
                "date": dt_ts.strftime("%Y-%m-%d"),
                "reporting_period": rep_period,
                "reason": f"Missing constituent return(s) under strict policy",
                "missing_symbols": missing_syms,
            })
            continue

        ret_series = pd.Series(ret_map, dtype=float)
        if rebalance_mode == "quarterly" or prev_drifted_custom is None:
            desired_w = target_w_series
        else:
            desired_w = prev_drifted_custom

        if missing_syms:
            usable_syms = [s for s in desired_w.index if s in ret_map]
            if not usable_syms:
                skipped_periods.append({
                    "date": dt_ts.strftime("%Y-%m-%d"),
                    "reporting_period": rep_period,
                    "reason": "All selected constituents missing forward returns",
                    "missing_symbols": missing_syms,
                })
                continue
            w_period = normalize_portfolio_weights({s: float(desired_w.loc[s]) for s in usable_syms})
            renormalized_periods.append({
                "date": dt_ts.strftime("%Y-%m-%d"),
                "reporting_period": rep_period,
                "missing_symbols": missing_syms,
                "active_count": len(usable_syms),
            })
        else:
            w_period = desired_w

        w_ew = normalize_portfolio_weights({s: 1.0 for s in w_period.index})

        g_custom = compute_weighted_portfolio_return(ret_series, w_period, renormalize_missing=False)
        g_ew = compute_weighted_portfolio_return(ret_series, w_ew, renormalize_missing=False)
        if g_custom is None or g_ew is None:
            continue

        if rebalance_mode == "buy_and_hold" and prev_drifted_custom is not None:
            to_custom, notional_custom = 0.0, 0.0
        else:
            to_custom, notional_custom = compute_rebalance_turnover(prev_drifted_custom, w_period)
            rebalance_count += 1

        to_ew, notional_ew = compute_rebalance_turnover(prev_drifted_ew, w_ew)

        cost_drag_custom = notional_custom * cost_rate
        n_custom = float(g_custom) - cost_drag_custom
        n_ew = float(g_ew) - (notional_ew * cost_rate)

        next_drifted = drift_weights(w_period, ret_series)
        if next_drifted is not None:
            prev_drifted_custom = next_drifted
        next_drifted_ew = drift_weights(w_ew, ret_series)
        if next_drifted_ew is not None:
            prev_drifted_ew = next_drifted_ew

        for s in active_symbols:
            if s in w_period.index and s in ret_map:
                w_val = float(w_period.loc[s])
                r_val = float(ret_map[s])
                sym_weights_used[s].append(w_val)
                sym_rets[s].append(r_val)
                sym_contrib[s].append(w_val * r_val)

        gross_custom.append(float(g_custom))
        net_custom.append(n_custom)
        gross_ew.append(float(g_ew))
        net_ew.append(n_ew)
        bm_list.append(float(bm_r))
        turnovers_custom.append(to_custom)
        turnovers_ew.append(to_ew)

        cum_custom_net *= (1.0 + n_custom)
        cum_custom_gross *= (1.0 + float(g_custom))
        cum_ew_net *= (1.0 + n_ew)
        cum_bm *= (1.0 + float(bm_r))
        peak_custom = max(peak_custom, cum_custom_net)
        peak_ew = max(peak_ew, cum_ew_net)
        peak_bm = max(peak_bm, cum_bm)

        curve_rows.append({
            "date": dt_ts.strftime("%Y-%m-%d"),
            "reporting_period": rep_period,
            "custom_net_idx": round(cum_custom_net, 2),
            "custom_gross_idx": round(cum_custom_gross, 2),
            "equal_weight_idx": round(cum_ew_net, 2),
            "benchmark_idx": round(cum_bm, 2),
            "custom_drawdown_pct": round(((cum_custom_net / peak_custom) - 1.0) * 100.0, 2),
            "ew_drawdown_pct": round(((cum_ew_net / peak_ew) - 1.0) * 100.0, 2),
            "bm_drawdown_pct": round(((cum_bm / peak_bm) - 1.0) * 100.0, 2),
            "custom_net_ret_pct": round(n_custom * 100.0, 2),
            "custom_gross_ret_pct": round(float(g_custom) * 100.0, 2),
            "benchmark_ret_pct": round(float(bm_r) * 100.0, 2),
        })

        rebalance_log.append({
            "date": dt_ts.strftime("%Y-%m-%d"),
            "reporting_period": rep_period,
            "holdings_count": int(len(w_period)),
            "holdings": ", ".join(sorted(w_period.index)),
            "turnover_pct": round(to_custom * 100.0, 2),
            "traded_notional_pct": round(notional_custom * 100.0, 2),
            "cost_drag_pct": round(cost_drag_custom * 100.0, 3),
            "gross_return_pct": round(float(g_custom) * 100.0, 2),
            "net_return_pct": round(n_custom * 100.0, 2),
            "benchmark_return_pct": round(float(bm_r) * 100.0, 2),
            "active_return_pct": round((n_custom - float(bm_r)) * 100.0, 2),
        })

    if not curve_rows:
        return sanitize_json({
            "estimable": False,
            "message": "No quarters had complete return data for all selected constituents.",
            "submitted_weights_pct": submitted_pct,
            "submitted_weight_sum_pct": submitted_sum_pct,
            "effective_weights_pct": effective_pct,
            "weights_normalized": bool(normalize_weights and abs(submitted_sum_pct - 100.0) > 0.01),
            "rebalance_mode": rebalance_mode,
            "missing_return_policy": missing_return_policy,
            "benchmark_symbol": benchmark_symbol,
            "transaction_cost_bps": bps_val,
            "risk_free_rate_annual_pct": round(rf_annual * 100.0, 2),
            "mar_annual_pct": round(mar_annual * 100.0, 2),
            "num_periods": 0,
            "skipped_periods": skipped_periods,
            "renormalized_periods": renormalized_periods,
            "strategies_summary": [],
            "cumulative_series": [],
            "constituent_exposures": [],
            "rebalance_log": [],
        })

    strategies = [
        _build_strategy_metrics_entry(
            "Custom_Portfolio",
            "Custom Weighted Portfolio",
            gross_custom,
            net_custom,
            bm_list,
            turnovers_custom,
            4.0,
            rf_annual,
            mar_annual,
            rebalances_count=rebalance_count,
        ),
        _build_strategy_metrics_entry(
            "Equal_Weight_Matched",
            "Equal-Weight (Selected Constituents)",
            gross_ew,
            net_ew,
            bm_list,
            turnovers_ew,
            4.0,
            rf_annual,
            mar_annual,
            rebalances_count=len(curve_rows),
        ),
        _build_strategy_metrics_entry(
            "Benchmark",
            f"Benchmark ({benchmark_symbol})",
            bm_list,
            bm_list,
            bm_list,
            None,
            4.0,
            rf_annual,
            mar_annual,
            rebalances_count=0,
        ),
    ]

    constituent_exposures = []
    for s in active_symbols:
        final_drifted = float(prev_drifted_custom.loc[s]) * 100.0 if (prev_drifted_custom is not None and s in prev_drifted_custom.index) else None
        constituent_exposures.append({
            "symbol": s,
            "target_weight_pct": round(float(target_w_series.loc[s]) * 100.0, 2),
            "avg_realized_weight_pct": round(float(np.mean(sym_weights_used[s])) * 100.0, 2) if sym_weights_used[s] else None,
            "final_drifted_weight_pct": round(final_drifted, 2) if final_drifted is not None else None,
            "periods_held": len(sym_weights_used[s]),
            "avg_quarterly_return_pct": round(float(np.mean(sym_rets[s])) * 100.0, 2) if sym_rets[s] else None,
            "avg_quarterly_contribution_pct": round(float(np.mean(sym_contrib[s])) * 100.0, 3) if sym_contrib[s] else None,
        })

    return sanitize_json({
        "estimable": True,
        "submitted_weights_pct": submitted_pct,
        "submitted_weight_sum_pct": submitted_sum_pct,
        "effective_weights_pct": effective_pct,
        "weights_normalized": bool(normalize_weights and abs(submitted_sum_pct - 100.0) > 0.01),
        "rebalance_mode": rebalance_mode,
        "missing_return_policy": missing_return_policy,
        "benchmark_symbol": benchmark_symbol,
        "transaction_cost_bps": bps_val,
        "risk_free_rate_annual_pct": round(rf_annual * 100.0, 2),
        "mar_annual_pct": round(mar_annual * 100.0, 2),
        "num_periods": len(curve_rows),
        "skipped_periods": skipped_periods,
        "renormalized_periods": renormalized_periods,
        "strategies_summary": strategies,
        "cumulative_series": curve_rows,
        "constituent_exposures": constituent_exposures,
        "rebalance_log": rebalance_log,
    })


def compute_strategy_backtest(
    db: DuckDBManager,
    strategy_name: str = "Factor Quantile Strategy",
    symbols: Optional[Sequence[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    rebalance_frequency: str = "quarterly",
    return_horizon: str = "3m",
    ranking_factor: str = "composite_f_score",
    ranking_direction: str = "auto",
    num_quantiles: int = 3,
    selected_quantile: Optional[int] = None,
    position_mode: str = "long_only",
    weighting_scheme: str = "equal",
    custom_weights_pct: Optional[Dict[str, float]] = None,
    normalize_weights: bool = False,
    benchmark_symbol: str = "^NSEBANK",
    transaction_cost_bps: float = 0.0,
    mar_pct: Optional[float] = None,
) -> Dict[str, Any]:
    clean_name = strategy_name.strip() if strategy_name else ""
    if not clean_name:
        raise ValueError("Strategy name cannot be empty.")
    if len(clean_name) > 100:
        raise ValueError("Strategy name cannot exceed 100 characters.")

    if rebalance_frequency not in _REBALANCE_CONFIG:
        raise ValueError(
            f"Rebalance frequency '{rebalance_frequency}' is not supported on quarterly point-in-time observations. "
            f"Allowed: {sorted(_REBALANCE_CONFIG.keys())}."
        )
    reb_cfg = _REBALANCE_CONFIG[rebalance_frequency]
    if return_horizon not in {"3m", "6m", "12m"}:
        raise ValueError("Unsupported return_horizon. Allowed: ['3m', '6m', '12m'].")
    if return_horizon != reb_cfg["expected_horizon"]:
        raise ValueError(
            f"Holding horizon '{return_horizon}' does not match non-overlapping '{rebalance_frequency}' rebalancing "
            f"(expected '{reb_cfg['expected_horizon']}'). Matching cadence is required to prevent overlapping wealth compounding."
        )

    if ranking_factor not in _ALLOWED_PORTFOLIO_FACTORS:
        raise ValueError(f"Unsupported ranking_factor '{ranking_factor}'. Allowed: {sorted(_ALLOWED_PORTFOLIO_FACTORS)}.")
    if ranking_direction not in {"auto", "highest_first", "lowest_first"}:
        raise ValueError("Unsupported ranking_direction. Allowed: ['auto', 'highest_first', 'lowest_first'].")

    if num_quantiles < 2 or num_quantiles > 5:
        raise ValueError("Parameter 'num_quantiles' must be between 2 and 5.")
    target_q = num_quantiles if selected_quantile is None else int(selected_quantile)
    if target_q < 1 or target_q > num_quantiles:
        raise ValueError(f"Parameter 'selected_quantile' must be between 1 and {num_quantiles}.")

    if position_mode != "long_only":
        raise ValueError(
            f"Position mode '{position_mode}' is unsupported; only 'long_only' portfolios are supported in the current architecture."
        )
    if weighting_scheme not in {"equal", "custom"}:
        raise ValueError("Unsupported weighting_scheme. Allowed: ['equal', 'custom'].")

    bps_val = float(transaction_cost_bps)
    if not math.isfinite(bps_val) or bps_val < 0.0 or bps_val > 200.0:
        raise ValueError("Parameter 'transaction_cost_bps' must be finite and between 0 and 200 bps.")

    eff_start, eff_end = _validate_date_range(start_date, end_date)
    settings = get_settings()
    rf_annual = settings.research.risk_free_rate_annual
    mar_annual = _resolve_mar_annual(mar_pct, rf_annual)

    df, _, _, valid_symbols = _load_filtered_research_df(
        db,
        start_date=eff_start,
        end_date=eff_end,
        symbols=symbols,
    )
    if valid_symbols is not None and len(valid_symbols) < num_quantiles:
        raise ValueError(
            f"Selected universe has {len(valid_symbols)} bank(s), fewer than num_quantiles={num_quantiles}."
        )

    custom_w_series: Optional[pd.Series] = None
    weights_normalized = False
    if weighting_scheme == "custom":
        if not custom_weights_pct:
            raise ValueError("Custom weights must be provided when weighting_scheme='custom'.")
        _, _, custom_w_series, submitted_sum = _validate_custom_weights(
            db,
            weights_pct=custom_weights_pct,
            normalize_weights=normalize_weights,
        )
        weights_normalized = bool(normalize_weights and abs(submitted_sum - 100.0) > 0.01)

    horizon_m = int(reb_cfg["horizon_months"])
    ret_col = f"future_{horizon_m}m_return"
    periods_per_year = float(reb_cfg["periods_per_year"])
    step_quarters = int(reb_cfg["step_quarters"])

    invert_signal = (
        ranking_factor in _DEFAULT_INVERTED_FACTORS
        if ranking_direction == "auto"
        else (ranking_direction == "lowest_first")
    )

    if df.empty or ranking_factor not in df.columns or ret_col not in df.columns:
        return sanitize_json({
            "estimable": False,
            "message": "No observations available for the selected strategy filters and horizon.",
            "config": {
                "strategy_name": clean_name,
                "symbols": valid_symbols,
                "start_date": eff_start,
                "end_date": eff_end,
                "rebalance_frequency": rebalance_frequency,
                "return_horizon": return_horizon,
                "ranking_factor": ranking_factor,
                "ranking_direction": ranking_direction,
                "signal_inverted": invert_signal,
                "num_quantiles": num_quantiles,
                "selected_quantile": target_q,
                "position_mode": position_mode,
                "weighting_scheme": weighting_scheme,
                "weights_normalized": weights_normalized,
                "benchmark_symbol": benchmark_symbol,
                "transaction_cost_bps": bps_val,
                "mar_annual_pct": round(mar_annual * 100.0, 2),
            },
            "num_rebalances": 0,
            "skipped_periods": [],
            "strategies_summary": [],
            "quantile_summary": [],
            "cumulative_series": [],
            "constituent_exposures": [],
            "rebalance_log": [],
        })

    work = df.copy()
    work["as_of_date"] = pd.to_datetime(work["as_of_date"])
    work[ranking_factor] = pd.to_numeric(work[ranking_factor], errors="coerce").replace([np.inf, -np.inf], np.nan)
    work[ret_col] = pd.to_numeric(work[ret_col], errors="coerce").replace([np.inf, -np.inf], np.nan)
    work["_sort_signal"] = -work[ranking_factor] if invert_signal else work[ranking_factor]

    all_dates = sorted(work["as_of_date"].unique())
    scheduled_dates = [pd.Timestamp(d) for d in all_dates[::step_quarters]]
    bm_returns_map = _compute_benchmark_period_returns(
        db,
        dates_ts=scheduled_dates,
        horizon_months=horizon_m,
        benchmark_symbol=benchmark_symbol,
        panel_df=work,
    )

    cost_rate = bps_val / 10000.0
    cum_strat_net = 100.0
    cum_strat_gross = 100.0
    cum_ew_net = 100.0
    cum_bm = 100.0
    peak_strat = 100.0
    peak_ew = 100.0
    peak_bm = 100.0

    gross_q: Dict[int, List[float]] = {q: [] for q in range(1, num_quantiles + 1)}
    net_q: Dict[int, List[float]] = {q: [] for q in range(1, num_quantiles + 1)}
    to_q: Dict[int, List[float]] = {q: [] for q in range(1, num_quantiles + 1)}
    prev_drifted_q: Dict[int, Optional[pd.Series]] = {q: None for q in range(1, num_quantiles + 1)}

    gross_ew: List[float] = []
    net_ew: List[float] = []
    to_ew_list: List[float] = []
    prev_drifted_ew: Optional[pd.Series] = None
    bm_list: List[float] = []

    skipped_periods: List[Dict[str, Any]] = []
    curve_rows: List[Dict[str, Any]] = []
    rebalance_log: List[Dict[str, Any]] = []
    exposure_weights: Dict[str, List[float]] = {}
    exposure_returns: Dict[str, List[float]] = {}

    for dt_ts in scheduled_dates:
        sub_all = work[work["as_of_date"] == dt_ts]
        rep_period = str(sub_all["reporting_period"].iloc[0]) if not sub_all.empty else dt_ts.strftime("%Y-%m-%d")
        sub = sub_all.dropna(subset=["_sort_signal", ret_col]).copy()
        bm_r = bm_returns_map.get(dt_ts)

        if len(sub) < num_quantiles or bm_r is None or not math.isfinite(bm_r):
            skipped_periods.append({
                "date": dt_ts.strftime("%Y-%m-%d"),
                "reporting_period": rep_period,
                "reason": (
                    f"Only {len(sub)} valid point-in-time banks (< {num_quantiles} quantiles)"
                    if len(sub) < num_quantiles
                    else f"Unavailable {benchmark_symbol} {return_horizon} benchmark return"
                ),
            })
            continue

        # Deterministic tie-breaking by symbol preserves strict reproducibility
        sub = sub.sort_values(["_sort_signal", "symbol"], ascending=[True, True]).reset_index(drop=True)
        sub["q"] = pd.qcut(sub.index + 1, q=num_quantiles, labels=False) + 1
        ret_series = pd.Series(sub[ret_col].astype(float).values, index=sub["symbol"].astype(str).str.upper().values)

        # Build weights for selected quantile & each quantile bucket
        q_weights: Dict[int, pd.Series] = {}
        target_fallback_used = False
        for q in range(1, num_quantiles + 1):
            q_syms = [str(s).upper() for s in sub[sub["q"] == q]["symbol"].tolist()]
            if weighting_scheme == "custom" and custom_w_series is not None:
                matched_custom = {s: float(custom_w_series.loc[s]) for s in q_syms if s in custom_w_series.index}
                if matched_custom:
                    q_weights[q] = normalize_portfolio_weights(matched_custom)
                else:
                    if q == target_q:
                        target_fallback_used = True
                    q_weights[q] = normalize_portfolio_weights({s: 1.0 for s in q_syms})
            else:
                q_weights[q] = normalize_portfolio_weights({s: 1.0 for s in q_syms})

        if target_fallback_used:
            skipped_periods.append({
                "date": dt_ts.strftime("%Y-%m-%d"),
                "reporting_period": rep_period,
                "reason": f"None of the custom-weighted banks qualified for Q{target_q} on this rebalance date",
            })
            continue

        w_ew = normalize_portfolio_weights({str(s).upper(): 1.0 for s in sub["symbol"]})
        g_ew = compute_weighted_portfolio_return(ret_series, w_ew)
        if g_ew is None:
            continue

        period_q_net: Dict[int, float] = {}
        period_q_gross: Dict[int, float] = {}
        period_q_to: Dict[int, float] = {}
        period_q_notional: Dict[int, float] = {}

        valid_step = True
        for q in range(1, num_quantiles + 1):
            gq = compute_weighted_portfolio_return(ret_series, q_weights[q])
            if gq is None:
                valid_step = False
                break
            toq, notq = compute_rebalance_turnover(prev_drifted_q[q], q_weights[q])
            nq = float(gq) - (notq * cost_rate)
            period_q_gross[q] = float(gq)
            period_q_net[q] = nq
            period_q_to[q] = toq
            period_q_notional[q] = notq

        if not valid_step:
            continue

        for q in range(1, num_quantiles + 1):
            gross_q[q].append(period_q_gross[q])
            net_q[q].append(period_q_net[q])
            to_q[q].append(period_q_to[q])
            dr = drift_weights(q_weights[q], ret_series)
            if dr is not None:
                prev_drifted_q[q] = dr

        to_ew, not_ew = compute_rebalance_turnover(prev_drifted_ew, w_ew)
        n_ew = float(g_ew) - (not_ew * cost_rate)
        dr_ew = drift_weights(w_ew, ret_series)
        if dr_ew is not None:
            prev_drifted_ew = dr_ew

        gross_ew.append(float(g_ew))
        net_ew.append(n_ew)
        to_ew_list.append(to_ew)
        bm_list.append(float(bm_r))

        target_w = q_weights[target_q]
        for sym, w_val in target_w.items():
            exposure_weights.setdefault(sym, []).append(float(w_val))
            exposure_returns.setdefault(sym, []).append(float(ret_series.loc[sym]))

        s_gross = period_q_gross[target_q]
        s_net = period_q_net[target_q]
        s_to = period_q_to[target_q]
        s_notional = period_q_notional[target_q]

        cum_strat_net *= (1.0 + s_net)
        cum_strat_gross *= (1.0 + s_gross)
        cum_ew_net *= (1.0 + n_ew)
        cum_bm *= (1.0 + float(bm_r))
        peak_strat = max(peak_strat, cum_strat_net)
        peak_ew = max(peak_ew, cum_ew_net)
        peak_bm = max(peak_bm, cum_bm)

        curve_rows.append({
            "date": dt_ts.strftime("%Y-%m-%d"),
            "reporting_period": rep_period,
            "strategy_net_idx": round(cum_strat_net, 2),
            "strategy_gross_idx": round(cum_strat_gross, 2),
            "equal_weight_idx": round(cum_ew_net, 2),
            "benchmark_idx": round(cum_bm, 2),
            "strategy_drawdown_pct": round(((cum_strat_net / peak_strat) - 1.0) * 100.0, 2),
            "ew_drawdown_pct": round(((cum_ew_net / peak_ew) - 1.0) * 100.0, 2),
            "bm_drawdown_pct": round(((cum_bm / peak_bm) - 1.0) * 100.0, 2),
            "strategy_net_ret_pct": round(s_net * 100.0, 2),
            "strategy_gross_ret_pct": round(s_gross * 100.0, 2),
            "benchmark_ret_pct": round(float(bm_r) * 100.0, 2),
        })

        rebalance_log.append({
            "date": dt_ts.strftime("%Y-%m-%d"),
            "reporting_period": rep_period,
            "holdings_count": int(len(target_w)),
            "holdings": ", ".join(sorted(target_w.index)),
            "turnover_pct": round(s_to * 100.0, 2),
            "traded_notional_pct": round(s_notional * 100.0, 2),
            "cost_drag_pct": round((s_notional * cost_rate) * 100.0, 3),
            "gross_return_pct": round(s_gross * 100.0, 2),
            "net_return_pct": round(s_net * 100.0, 2),
            "benchmark_return_pct": round(float(bm_r) * 100.0, 2),
            "active_return_pct": round((s_net - float(bm_r)) * 100.0, 2),
        })

    if len(curve_rows) < 2:
        return sanitize_json({
            "estimable": False,
            "message": f"Only {len(curve_rows)} non-overlapping rebalance period(s) available (minimum 2 required for strategy backtest).",
            "config": {
                "strategy_name": clean_name,
                "symbols": valid_symbols,
                "start_date": eff_start,
                "end_date": eff_end,
                "rebalance_frequency": rebalance_frequency,
                "return_horizon": return_horizon,
                "ranking_factor": ranking_factor,
                "ranking_direction": ranking_direction,
                "signal_inverted": invert_signal,
                "num_quantiles": num_quantiles,
                "selected_quantile": target_q,
                "position_mode": position_mode,
                "weighting_scheme": weighting_scheme,
                "weights_normalized": weights_normalized,
                "benchmark_symbol": benchmark_symbol,
                "transaction_cost_bps": bps_val,
                "mar_annual_pct": round(mar_annual * 100.0, 2),
            },
            "num_rebalances": len(curve_rows),
            "skipped_periods": skipped_periods,
            "strategies_summary": [],
            "quantile_summary": [],
            "cumulative_series": curve_rows,
            "constituent_exposures": [],
            "rebalance_log": rebalance_log,
        })

    strategies = [
        _build_strategy_metrics_entry(
            "Selected_Strategy",
            f"{clean_name} (Q{target_q}/{num_quantiles})",
            gross_q[target_q],
            net_q[target_q],
            bm_list,
            to_q[target_q],
            periods_per_year,
            rf_annual,
            mar_annual,
        ),
        _build_strategy_metrics_entry(
            "Equal_Weight_Universe",
            "Equal-Weight Filtered Universe",
            gross_ew,
            net_ew,
            bm_list,
            to_ew_list,
            periods_per_year,
            rf_annual,
            mar_annual,
        ),
        _build_strategy_metrics_entry(
            "Benchmark",
            f"Benchmark ({benchmark_symbol})",
            bm_list,
            bm_list,
            bm_list,
            None,
            periods_per_year,
            rf_annual,
            mar_annual,
            rebalances_count=0,
        ),
    ]

    quantile_summary = [
        _build_strategy_metrics_entry(
            f"Q{q}",
            f"Quantile {q} of {num_quantiles}{' (Selected)' if q == target_q else ''}",
            gross_q[q],
            net_q[q],
            bm_list,
            to_q[q],
            periods_per_year,
            rf_annual,
            mar_annual,
        )
        for q in range(1, num_quantiles + 1)
    ]

    total_periods = len(curve_rows)
    constituent_exposures = []
    for sym in sorted(exposure_weights.keys()):
        w_list = exposure_weights[sym]
        r_list = exposure_returns[sym]
        constituent_exposures.append({
            "symbol": sym,
            "periods_held": len(w_list),
            "holding_frequency_pct": round((len(w_list) / total_periods) * 100.0, 2),
            "avg_weight_when_held_pct": round(float(np.mean(w_list)) * 100.0, 2),
            "avg_period_return_pct": round(float(np.mean(r_list)) * 100.0, 2),
        })

    return sanitize_json({
        "estimable": True,
        "config": {
            "strategy_name": clean_name,
            "symbols": valid_symbols,
            "start_date": eff_start,
            "end_date": eff_end,
            "rebalance_frequency": rebalance_frequency,
            "return_horizon": return_horizon,
            "ranking_factor": ranking_factor,
            "ranking_direction": ranking_direction,
            "signal_inverted": invert_signal,
            "num_quantiles": num_quantiles,
            "selected_quantile": target_q,
            "position_mode": position_mode,
            "weighting_scheme": weighting_scheme,
            "weights_normalized": weights_normalized,
            "benchmark_symbol": benchmark_symbol,
            "transaction_cost_bps": bps_val,
            "mar_annual_pct": round(mar_annual * 100.0, 2),
        },
        "num_rebalances": total_periods,
        "skipped_periods": skipped_periods,
        "strategies_summary": strategies,
        "quantile_summary": quantile_summary,
        "cumulative_series": curve_rows,
        "constituent_exposures": constituent_exposures,
        "rebalance_log": rebalance_log,
    })
