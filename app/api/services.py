import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.core.logging import logger
from app.data.storage.duckdb import DuckDBManager
from app.econometrics.correlation import CorrelationAnalyzer
from app.econometrics.models import PanelEconometricEngine
from app.econometrics.multicollinearity import MulticollinearityAnalyzer
from app.econometrics.robustness import RobustnessSuite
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
    s = price_series.dropna().astype(float)
    if len(s) < 2:
        return {
            "period_return_pct": None,
            "annualized_return_pct": None,
            "volatility_pct": None,
            "max_drawdown_pct": None,
            "sharpe_ratio": None,
            "start_price": float(round(s.iloc[0], 2)) if len(s) == 1 else None,
            "end_price": float(round(s.iloc[-1], 2)) if len(s) == 1 else None,
        }

    daily_ret = s.pct_change().dropna()
    start_p = float(s.iloc[0])
    end_p = float(s.iloc[-1])
    total_ret = (end_p / start_p) - 1.0 if start_p > 0 else 0.0

    n_days = len(daily_ret)
    years = max(n_days / 252.0, 1.0 / 252.0)
    ann_ret = ((1.0 + total_ret) ** (1.0 / years)) - 1.0 if (1.0 + total_ret) > 0 else -1.0
    ann_vol = float(daily_ret.std() * math.sqrt(252.0)) if len(daily_ret) > 1 else 0.0
    sharpe = (ann_ret - rf_annual) / ann_vol if ann_vol > 0 else None

    cum = (1.0 + daily_ret).cumprod()
    running_max = cum.cummax()
    drawdown = (cum / running_max) - 1.0
    max_dd = float(drawdown.min()) if not drawdown.empty else 0.0

    return {
        "period_return_pct": round(total_ret * 100.0, 2),
        "annualized_return_pct": round(ann_ret * 100.0, 2),
        "volatility_pct": round(ann_vol * 100.0, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "sharpe_ratio": round(sharpe, 3) if sharpe is not None else None,
        "start_price": round(start_p, 2),
        "end_price": round(end_p, 2),
    }


def _compute_return_series_metrics(period_returns: Sequence[float], periods_per_year: float = 4.0, rf_annual: float = 0.065) -> Dict[str, Optional[float]]:
    """Computes cumulative return, CAGR, volatility, Sharpe, and max drawdown from periodic returns."""
    arr = [float(x) for x in period_returns if x is not None and not math.isnan(float(x))]
    if not arr:
        return {
            "cumulative_return_pct": None,
            "annualized_return_pct": None,
            "volatility_pct": None,
            "sharpe_ratio": None,
            "max_drawdown_pct": None,
        }
    s = pd.Series(arr)
    cum_curve = (1.0 + s).cumprod()
    cum_ret = float(cum_curve.iloc[-1] - 1.0)
    years = max(len(s) / periods_per_year, 1.0 / periods_per_year)
    cagr = ((1.0 + cum_ret) ** (1.0 / years)) - 1.0 if (1.0 + cum_ret) > 0 else -1.0
    ann_vol = float(s.std(ddof=1) * math.sqrt(periods_per_year)) if len(s) > 1 else 0.0
    sharpe = (cagr - rf_annual) / ann_vol if ann_vol > 0 else None
    running_max = cum_curve.cummax()
    max_dd = float(((cum_curve / running_max) - 1.0).min())

    return {
        "cumulative_return_pct": round(cum_ret * 100.0, 2),
        "annualized_return_pct": round(cagr * 100.0, 2),
        "volatility_pct": round(ann_vol * 100.0, 2),
        "sharpe_ratio": round(sharpe, 3) if sharpe is not None else None,
        "max_drawdown_pct": round(max_dd * 100.0, 2),
    }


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
    daily_rets_stocks = pivot_prices.pct_change()
    for _, comp in companies_df.iterrows():
        sym = comp["symbol"]
        if sym in daily_rets_stocks.columns:
            af = pd.to_datetime(comp["active_from"])
            at = pd.to_datetime(comp["active_to"]) if pd.notna(comp["active_to"]) else None
            mask = daily_rets_stocks.index < af
            if at is not None:
                mask = mask | (daily_rets_stocks.index > at)
            daily_rets_stocks.loc[mask, sym] = np.nan

    ew_daily_ret = daily_rets_stocks.mean(axis=1).fillna(0.0)
    ew_index = (1.0 + ew_daily_ret).cumprod() * 100.0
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
        perf_df["ew_bank_idx"] = (perf_df["ew_bank_index"] / perf_df["ew_bank_index"].iloc[0]) * 100.0

    # Monthly returns for NIFTY Bank & NIFTY 50 & EW
    monthly_df = perf_df[["nifty_bank_raw", "nifty_50_raw", "ew_bank_index"]].resample("ME").last().pct_change().dropna(how="all")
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
    daily_bm = perf_df[["nifty_bank_raw", "nifty_50_raw", "ew_bank_index"]].pct_change().dropna(how="all").tail(90)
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


def screen_banks(
    db: DuckDBManager,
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
    min_crar: Optional[float] = None,
    min_casa: Optional[float] = None,
    max_cost_to_income: Optional[float] = None,
    active_only: bool = False,
    sort_by: str = "composite_f_score",
    sort_dir: str = "desc",
) -> Dict[str, Any]:
    df = db.fetch_df(
        """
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
        )
        SELECT * FROM ranked WHERE rn = 1
        ORDER BY symbol ASC
        """
    )
    if df.empty:
        return {"total_universe": 0, "matched_count": 0, "results": [], "bounds": {}}

    df["is_active"] = df["active_to"].isna()

    # Universe bounds before filtering
    bounds = {}
    for col in ["roe", "roa", "nim", "gnpa_ratio", "nnpa_ratio", "crar", "casa_ratio", "cost_to_income_ratio", "composite_f_score"]:
        if col in df.columns and df[col].notna().any():
            bounds[col] = {
                "min": round(float(df[col].min()), 2),
                "max": round(float(df[col].max()), 2),
            }

    filtered = df.copy()
    if active_only:
        filtered = filtered[filtered["is_active"]]

    filter_rules = [
        ("roe", min_roe, max_roe),
        ("roa", min_roa, max_roa),
        ("nim", min_nim, max_nim),
        ("gnpa_ratio", min_gnpa, max_gnpa),
        ("nnpa_ratio", min_nnpa, max_nnpa),
        ("crar", min_crar, None),
        ("casa_ratio", min_casa, None),
        ("cost_to_income_ratio", None, max_cost_to_income),
    ]
    for col, low, high in filter_rules:
        if low is not None:
            filtered = filtered[filtered[col].notna() & (filtered[col] >= low)]
        if high is not None:
            filtered = filtered[filtered[col].notna() & (filtered[col] <= high)]

    allowed_sort = {
        "composite_f_score", "roe", "roa", "nim", "gnpa_ratio", "nnpa_ratio",
        "crar", "casa_ratio", "cost_to_income_ratio", "future_12m_return", "excess_12m_return", "symbol"
    }
    sort_col = sort_by if sort_by in allowed_sort else "composite_f_score"
    ascending = sort_dir.lower() == "asc"
    filtered = filtered.sort_values(sort_col, ascending=ascending, na_position="last").reset_index(drop=True)
    filtered["rank"] = range(1, len(filtered) + 1)

    return sanitize_json({
        "total_universe": int(len(df)),
        "matched_count": int(len(filtered)),
        "bounds": bounds,
        "results": safe_df_to_records(filtered),
    })


def compute_correlations(
    db: DuckDBManager,
    method: str = "pearson",
    include_returns: bool = True,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    clause, params = _build_date_filter("as_of_date", start_date, end_date)
    where_sql = f"WHERE {clause}" if clause else ""
    df = db.fetch_df(f"SELECT * FROM research_observations {where_sql}", params if params else None)

    target_vars = list(ALL_FUNDAMENTAL_VARS)
    if include_returns:
        target_vars += ["future_3m_return", "future_6m_return", "future_12m_return", "excess_12m_return"]

    valid_vars = [v for v in target_vars if v in df.columns]
    sub = df[valid_vars].dropna()
    if sub.empty:
        return {"method": method, "nobs": 0, "variables": [], "matrix": [], "pvalues": []}

    analyzer = CorrelationAnalyzer()
    corr_df, p_df = analyzer.compute_correlation_matrix(sub, valid_vars, method="spearman" if method == "spearman" else "pearson")

    matrix_rows = []
    pval_rows = []
    for row_var in valid_vars:
        c_row: Dict[str, Any] = {"variable": row_var}
        p_row: Dict[str, Any] = {"variable": row_var}
        for col_var in valid_vars:
            c_val = corr_df.loc[row_var, col_var]
            p_val = p_df.loc[row_var, col_var]
            c_row[col_var] = round(float(c_val), 4) if pd.notnull(c_val) else None
            p_row[col_var] = round(float(p_val), 4) if pd.notnull(p_val) else None
        matrix_rows.append(c_row)
        pval_rows.append(p_row)

    return sanitize_json({
        "method": "spearman" if method == "spearman" else "pearson",
        "nobs": int(len(sub)),
        "variables": valid_vars,
        "matrix": matrix_rows,
        "pvalues": pval_rows,
    })


def compute_regression_analysis(
    db: DuckDBManager,
    model_type: str = "twoway_fe",
    dependent_var: str = "excess_12m_return",
    predictors: Optional[List[str]] = None,
    cov_type: str = "clustered",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    allowed_models = {"pooled_ols", "bank_fe", "time_fe", "twoway_fe"}
    allowed_dep = {"excess_12m_return", "excess_6m_return", "excess_3m_return", "future_12m_return", "future_6m_return", "future_3m_return"}
    allowed_cov = {"clustered", "robust", "unadjusted"}

    m_type = model_type if model_type in allowed_models else "twoway_fe"
    dep = dependent_var if dependent_var in allowed_dep else "excess_12m_return"
    c_type = cov_type if cov_type in allowed_cov else "clustered"
    preds = [p for p in (predictors or DEFAULT_PREDICTORS) if p in ALL_FUNDAMENTAL_VARS]
    if not preds:
        preds = list(DEFAULT_PREDICTORS)

    clause, params = _build_date_filter("as_of_date", start_date, end_date)
    where_sql = f"WHERE {clause}" if clause else ""
    df = db.fetch_df(f"SELECT * FROM research_observations {where_sql}", params if params else None)

    valid_n = int(df[[dep] + preds + ["symbol", "as_of_date"]].dropna().shape[0]) if not df.empty else 0
    if valid_n < 10:
        return sanitize_json({
            "insufficient_data": True,
            "message": f"Only {valid_n} observations have realized {dep} values in this date range (minimum 10 required). Widen the date range or choose a shorter return horizon (e.g. 3M).",
            "model_type": m_type,
            "dependent_variable": dep,
            "cov_type": c_type,
            "nobs": valid_n,
            "num_entities": int(df["symbol"].nunique()) if not df.empty else 0,
            "r_squared": 0.0,
            "r_squared_between": None,
            "f_statistic": None,
            "f_pvalue": None,
            "coefficients": [],
            "vif": [],
        })

    engine = PanelEconometricEngine()
    res = engine.fit_model(
        panel_df=df,
        dependent_var=dep,
        predictors=preds,
        model_type=m_type,
        cov_type=c_type,
    )

    # Compute BH FDR q-values on estimated predictor coefficients (exclude const for FDR)
    coefs = res.get("coefficients", [])
    pred_coefs = [c for c in coefs if c["variable"] != "const"]
    if pred_coefs:
        robust = RobustnessSuite()
        fdr = robust.apply_fdr_correction([c["p_value"] for c in pred_coefs])
        for c, q, rej in zip(pred_coefs, fdr["pvals_corrected"], fdr["reject"]):
            c["fdr_q_value"] = q
            c["fdr_significant"] = rej

    # Compute VIF if >= 2 predictors
    vif_records = []
    if len(preds) >= 2:
        vif_df = MulticollinearityAnalyzer().compute_vif(df, preds)
        vif_records = safe_df_to_records(vif_df)

    res["vif"] = vif_records
    return sanitize_json(res)


def compute_portfolio_analysis(
    db: DuckDBManager,
    factor_col: str = "composite_f_score",
    transaction_cost_bps: float = 0.0,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    allowed_factors = {
        "composite_f_score", "roa", "roe", "nim", "nnpa_ratio", "gnpa_ratio", "crar", "casa_ratio", "cost_to_income_ratio"
    }
    factor = factor_col if factor_col in allowed_factors else "composite_f_score"
    bps = max(0.0, min(float(transaction_cost_bps), 200.0))

    clause, params = _build_date_filter("as_of_date", start_date, end_date)
    where_sql = f"WHERE {clause}" if clause else ""
    df = db.fetch_df(f"SELECT * FROM research_observations {where_sql} ORDER BY as_of_date ASC", params if params else None)

    if df.empty:
        return {"error": "No observations in selected range."}

    settings = get_settings()
    rf_annual = settings.research.risk_free_rate_annual

    # 1. Existing 12M forward excess-return tercile sort (via PortfolioSortingEngine)
    # Note: for ratios where lower is better (nnpa_ratio, gnpa_ratio, cost_to_income_ratio), sort on negated signal so Tercile 3 is always "High Quality"
    invert_signal = factor in {"nnpa_ratio", "gnpa_ratio", "cost_to_income_ratio"}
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
    cost_dec = bps / 10000.0

    dates = sorted(q_df["as_of_date"].unique())
    curve_rows: List[Dict[str, Any]] = []
    cum_ew = 100.0
    cum_t3 = 100.0
    cum_t2 = 100.0
    cum_t1 = 100.0
    cum_bm = 100.0

    rets_ew: List[float] = []
    rets_t3: List[float] = []
    rets_t2: List[float] = []
    rets_t1: List[float] = []
    rets_bm: List[float] = []

    peak_ew = 100.0
    peak_t3 = 100.0
    peak_bm = 100.0

    for dt in dates:
        sub = q_df[q_df["as_of_date"] == dt].copy()
        if len(sub) < 3:
            continue
        sub["q"] = pd.qcut(sub[sort_col_used].rank(method="first"), q=3, labels=False) + 1

        r_ew = float(sub["future_3m_return"].mean() - cost_dec)
        r_t1 = float(sub[sub["q"] == 1]["future_3m_return"].mean() - cost_dec)
        r_t2 = float(sub[sub["q"] == 2]["future_3m_return"].mean() - cost_dec)
        r_t3 = float(sub[sub["q"] == 3]["future_3m_return"].mean() - cost_dec)
        r_bm = float(sub["benchmark_3m_return"].mean())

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
        })

    strategies = [
        {
            "id": "Equal_Weighted",
            "name": "Equal-Weighted NIFTY Bank Portfolio",
            **_compute_return_series_metrics(rets_ew, periods_per_year=4.0, rf_annual=rf_annual),
        },
        {
            "id": "Tercile_3",
            "name": f"Top Tercile (High {factor}{' Inverted' if invert_signal else ''})",
            **_compute_return_series_metrics(rets_t3, periods_per_year=4.0, rf_annual=rf_annual),
        },
        {
            "id": "Tercile_2",
            "name": "Middle Tercile (Median Factor)",
            **_compute_return_series_metrics(rets_t2, periods_per_year=4.0, rf_annual=rf_annual),
        },
        {
            "id": "Tercile_1",
            "name": f"Bottom Tercile (Low {factor}{' Inverted' if invert_signal else ''})",
            **_compute_return_series_metrics(rets_t1, periods_per_year=4.0, rf_annual=rf_annual),
        },
        {
            "id": "Benchmark_NSEBANK",
            "name": "NIFTY Bank Benchmark (^NSEBANK)",
            **_compute_return_series_metrics(rets_bm, periods_per_year=4.0, rf_annual=rf_annual),
        },
    ]

    return sanitize_json({
        "factor_col": factor,
        "signal_inverted": invert_signal,
        "transaction_cost_bps": bps,
        "risk_free_rate_annual_pct": round(rf_annual * 100.0, 2),
        "num_quarters": len(curve_rows),
        "strategies_summary": strategies,
        "cumulative_series": curve_rows,
        "tercile_12m_excess_sort": sort_12m,
    })
