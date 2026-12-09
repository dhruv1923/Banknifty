import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api.services import (
    compute_correlations,
    compute_custom_portfolio_analysis,
    compute_descriptive_stats,
    compute_portfolio_analysis,
    compute_regression_analysis,
    compute_robustness_analysis,
    compute_strategy_backtest,
    compute_vif_analysis,
    get_bank_detail,
    get_fundamental_definitions,
    get_fundamentals_panel,
    get_market_overview,
    get_market_prices_comparison,
    predict_bank_return,
    resolve_repo_path,
    safe_df_to_records,
    sanitize_json,
    screen_banks,
)
from app.core.logging import logger
from app.data.storage.duckdb import DuckDBManager

app = FastAPI(
    title="BANKQUANT — NIFTY Bank Fundamental Ratios & Stock Returns API",
    description="REST API serving empirical panel dataset, market data, econometrics, screening, and portfolio analysis.",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = DuckDBManager(read_only=True)


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {
        "status": "HEALTHY",
        "system": "BANKQUANT — NIFTY Bank Empirical Research Platform",
        "version": "0.2.0",
    }


@app.get("/universe")
def get_universe() -> List[Dict[str, Any]]:
    try:
        df = db.fetch_df("SELECT * FROM companies ORDER BY symbol")
        return safe_df_to_records(df)
    except Exception as e:
        logger.error(f"Error fetching universe: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/constituents/history")
def get_constituent_history() -> List[Dict[str, Any]]:
    try:
        df = db.fetch_df("SELECT * FROM constituent_history ORDER BY effective_from DESC")
        return safe_df_to_records(df)
    except Exception as e:
        logger.error(f"Error fetching constituent history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/dataset/summary")
def get_dataset_summary() -> Dict[str, Any]:
    try:
        agg = db.fetch_df(
            """
            SELECT
                COUNT(*) AS total_observations,
                COUNT(DISTINCT symbol) AS unique_banks,
                COUNT(DISTINCT as_of_date) AS unique_quarters,
                MIN(as_of_date) AS sample_start,
                MAX(as_of_date) AS sample_end
            FROM research_observations
            """
        )
        cols_df = db.fetch_df("SELECT * FROM research_observations LIMIT 0")
        src_df = db.fetch_df("SELECT DISTINCT source FROM fundamental_observations")
        sources = list(src_df["source"].dropna().astype(str)) if not src_df.empty else []
        row = agg.iloc[0] if not agg.empty else None
        total_obs = int(row["total_observations"]) if row is not None else 0
        return sanitize_json({
            "total_observations": total_obs,
            "unique_banks": int(row["unique_banks"]) if row is not None else 0,
            "unique_quarters": int(row["unique_quarters"]) if row is not None else 0,
            "sample_start": str(row["sample_start"])[:10] if (row is not None and total_obs > 0) else "N/A",
            "sample_end": str(row["sample_end"])[:10] if (row is not None and total_obs > 0) else "N/A",
            "data_sources": sources,
            "is_fixture_dataset": sources == ["FIXTURE_INGESTION"],
            "variables_available": list(cols_df.columns),
        })
    except Exception as e:
        logger.error(f"Error fetching dataset summary: {e}")
        return {"total_observations": 0, "status": "NOT_INITIALIZED"}


@app.get("/dataset/observations")
def get_observations(
    symbol: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = Query(500, ge=1, le=5000),
) -> List[Dict[str, Any]]:
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if symbol:
            clauses.append("symbol = ?")
            params.append(symbol)
        if start_date:
            clauses.append("as_of_date >= ?")
            params.append(start_date)
        if end_date:
            clauses.append("as_of_date <= ?")
            params.append(end_date)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        query = f"SELECT * FROM research_observations {where_sql} ORDER BY as_of_date DESC LIMIT ?"
        df = db.fetch_df(query, params)
        return safe_df_to_records(df)
    except Exception as e:
        logger.error(f"Error fetching observations: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/dataset/timeseries")
def get_timeseries_aggregated(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Returns quarterly sector-wide averages and medians for plotting time-series curves."""
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if start_date:
            clauses.append("as_of_date >= ?")
            params.append(start_date)
        if end_date:
            clauses.append("as_of_date <= ?")
            params.append(end_date)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT 
                as_of_date,
                reporting_period,
                COUNT(symbol) as bank_count,
                ROUND(AVG(roa), 3) as avg_roa,
                ROUND(MEDIAN(roa), 3) as median_roa,
                ROUND(AVG(roe), 3) as avg_roe,
                ROUND(AVG(nim), 3) as avg_nim,
                ROUND(AVG(gnpa_ratio), 3) as avg_gnpa,
                ROUND(AVG(nnpa_ratio), 3) as avg_nnpa,
                ROUND(AVG(crar), 3) as avg_crar,
                ROUND(AVG(casa_ratio), 3) as avg_casa,
                ROUND(AVG(cost_to_income_ratio), 3) as avg_cost_to_income,
                ROUND(AVG(provision_coverage_ratio), 3) as avg_pcr,
                ROUND(AVG(future_12m_return) * 100, 2) as avg_future_12m_return,
                ROUND(AVG(excess_12m_return) * 100, 2) as avg_excess_12m_return,
                ROUND(AVG(composite_f_score), 3) as avg_composite_score
            FROM research_observations
            {where_sql}
            GROUP BY as_of_date, reporting_period
            ORDER BY as_of_date ASC
        """
        df = db.fetch_df(query, params if params else None)
        return safe_df_to_records(df)
    except Exception as e:
        logger.error(f"Error generating timeseries: {e}")
        return []


# ============================================================================
# MODULE 1: MARKET OVERVIEW & BENCHMARK COMPARISON
# ============================================================================

@app.get("/market/overview")
def market_overview(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        return get_market_overview(db, start_date=start_date, end_date=end_date)
    except Exception as e:
        logger.error(f"Error computing market overview: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/market/prices")
def market_prices(
    symbols: str = Query(..., description="Comma-separated NSE ticker symbols"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    include_benchmark: bool = True,
) -> Dict[str, Any]:
    try:
        sym_list = [s.strip() for s in symbols.split(",") if s.strip()]
        return get_market_prices_comparison(
            db,
            symbols=sym_list,
            start_date=start_date,
            end_date=end_date,
            include_benchmark=include_benchmark,
        )
    except Exception as e:
        logger.error(f"Error fetching market prices comparison: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# MODULE 2 & 3: FUNDAMENTAL ANALYSIS & BANK EXPLORER
# ============================================================================

@app.get("/fundamentals/definitions")
def fundamental_definitions() -> List[Dict[str, Any]]:
    return get_fundamental_definitions()


@app.get("/fundamentals/panel")
def fundamental_panel(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    symbols: Optional[str] = None,
    include_observations: bool = False,
) -> Dict[str, Any]:
    try:
        sym_list = [s.strip() for s in symbols.split(",") if s.strip()] if symbols else None
        return get_fundamentals_panel(
            db,
            start_date=start_date,
            end_date=end_date,
            symbols=sym_list,
            include_observations=include_observations,
        )
    except Exception as e:
        logger.error(f"Error fetching fundamentals panel: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/banks/{symbol}/detail")
def bank_detail(
    symbol: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        detail = get_bank_detail(db, symbol=symbol, start_date=start_date, end_date=end_date)
        if not detail:
            raise HTTPException(status_code=404, detail=f"Bank '{symbol}' not found.")
        return detail
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching bank detail for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# MODULE 4: FUNDAMENTAL STOCK SCREENER
# ============================================================================

@app.get("/screener")
def fundamental_screener(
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
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
) -> Dict[str, Any]:
    try:
        return screen_banks(
            db,
            search=search,
            as_of_date=as_of_date,
            min_roe=min_roe,
            max_roe=max_roe,
            min_roa=min_roa,
            max_roa=max_roa,
            min_nim=min_nim,
            max_nim=max_nim,
            min_gnpa=min_gnpa,
            max_gnpa=max_gnpa,
            min_nnpa=min_nnpa,
            max_nnpa=max_nnpa,
            min_pcr=min_pcr,
            max_pcr=max_pcr,
            min_crar=min_crar,
            max_crar=max_crar,
            min_casa=min_casa,
            max_casa=max_casa,
            min_cost_to_income=min_cost_to_income,
            max_cost_to_income=max_cost_to_income,
            min_loan_growth=min_loan_growth,
            max_loan_growth=max_loan_growth,
            min_deposit_growth=min_deposit_growth,
            max_deposit_growth=max_deposit_growth,
            min_pb=min_pb,
            max_pb=max_pb,
            min_pe=min_pe,
            max_pe=max_pe,
            min_f_score=min_f_score,
            max_f_score=max_f_score,
            active_only=active_only,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error screening banks: {e}")
        raise HTTPException(status_code=500, detail="Bank screening failed.")


# ============================================================================
# MODULE 5: STATISTICAL & ECONOMETRIC RESEARCH
# ============================================================================

def _parse_csv_param(raw: Optional[str], allow_empty: bool = False) -> Optional[List[str]]:
    if raw is None:
        return None
    items = [x.strip() for x in raw.split(",") if x.strip()]
    if not items and allow_empty:
        return None
    return items


@app.get("/statistics/descriptive")
def get_descriptive_stats(
    variables: Optional[str] = None,
    include_returns: bool = True,
    symbols: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    try:
        return compute_descriptive_stats(
            db,
            variables=_parse_csv_param(variables),
            include_returns=include_returns,
            symbols=_parse_csv_param(symbols, allow_empty=True),
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing descriptive statistics: {e}")
        raise HTTPException(status_code=500, detail="Descriptive statistics calculation failed.")


@app.get("/statistics/vif")
def get_vif_stats(
    predictors: Optional[str] = None,
    dependent_var: Optional[str] = None,
    symbols: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    try:
        return compute_vif_analysis(
            db,
            predictors=_parse_csv_param(predictors),
            dependent_var=dependent_var,
            symbols=_parse_csv_param(symbols, allow_empty=True),
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing VIF diagnostics: {e}")
        raise HTTPException(status_code=500, detail="VIF calculation failed.")


@app.get("/statistics/correlation")
def get_correlation_matrix(
    method: str = "pearson",
    include_returns: bool = True,
    variables: Optional[str] = None,
    symbols: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        return compute_correlations(
            db,
            method=method,
            include_returns=include_returns,
            variables=_parse_csv_param(variables),
            symbols=_parse_csv_param(symbols, allow_empty=True),
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing correlation matrix: {e}")
        raise HTTPException(status_code=500, detail="Correlation matrix calculation failed.")


@app.get("/econometrics/regression")
def get_regression_results(
    model_type: Optional[str] = None,
    dependent_var: str = "excess_12m_return",
    cov_type: str = "clustered",
    predictors: Optional[str] = None,
    symbols: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        return compute_regression_analysis(
            db,
            model_type=model_type or "twoway_fe",
            dependent_var=dependent_var,
            predictors=_parse_csv_param(predictors),
            cov_type=cov_type,
            symbols=_parse_csv_param(symbols, allow_empty=True),
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing regression: {e}")
        raise HTTPException(status_code=500, detail="Econometric regression failed.")


@app.get("/econometrics/robustness")
def get_robustness_results(
    model_type: str = "twoway_fe",
    dependent_var: str = "excess_12m_return",
    cov_type: str = "clustered",
    predictors: Optional[str] = None,
    symbols: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        return compute_robustness_analysis(
            db,
            model_type=model_type,
            dependent_var=dependent_var,
            predictors=_parse_csv_param(predictors),
            cov_type=cov_type,
            symbols=_parse_csv_param(symbols, allow_empty=True),
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing subperiod robustness analysis: {e}")
        raise HTTPException(status_code=500, detail="Subperiod robustness analysis failed.")


# ============================================================================
# MODULE 6: PORTFOLIO ANALYSIS
# ============================================================================

@app.get("/portfolio/results")
def get_portfolio_results() -> Dict[str, Any]:
    p = resolve_repo_path("reports/generated/results.json")
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            data = sanitize_json(json.load(f))
            return data.get("portfolio", {})
    return {}


@app.get("/portfolio/analysis")
def get_portfolio_analysis(
    factor: str = "composite_f_score",
    transaction_cost_bps: float = Query(0.0, ge=0.0, le=200.0),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    mar_pct: Optional[float] = None,
) -> Dict[str, Any]:
    try:
        return compute_portfolio_analysis(
            db,
            factor_col=factor,
            transaction_cost_bps=transaction_cost_bps,
            start_date=start_date,
            end_date=end_date,
            mar_pct=mar_pct,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing portfolio analysis: {e}")
        raise HTTPException(status_code=500, detail="Portfolio analysis calculation failed.")


class CustomPortfolioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weights_pct: Dict[str, float] = Field(..., description="Mapping of ticker symbol to percentage weight (e.g. 25.0).")
    normalize_weights: bool = Field(False, description="When True, explicitly normalize positive weights to 100%.")
    rebalance_mode: str = Field("quarterly", description="quarterly or buy_and_hold.")
    missing_return_policy: str = Field("strict", description="strict or renormalize_available.")
    transaction_cost_bps: float = Field(0.0, ge=0.0, le=200.0)
    mar_pct: Optional[float] = Field(None, description="Annual Minimum Acceptable Return (%) for Sortino calculation.")
    benchmark_symbol: str = Field("^NSEBANK", description="^NSEBANK or ^NSEI.")
    start_date: Optional[str] = None
    end_date: Optional[str] = None


@app.post("/portfolio/custom")
def run_custom_portfolio(payload: CustomPortfolioRequest) -> Dict[str, Any]:
    try:
        return compute_custom_portfolio_analysis(
            db,
            weights_pct=payload.weights_pct,
            normalize_weights=payload.normalize_weights,
            rebalance_mode=payload.rebalance_mode,
            missing_return_policy=payload.missing_return_policy,
            transaction_cost_bps=payload.transaction_cost_bps,
            mar_pct=payload.mar_pct,
            benchmark_symbol=payload.benchmark_symbol,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing custom portfolio: {e}")
        raise HTTPException(status_code=500, detail="Custom portfolio calculation failed.")


class StrategyBacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_name: str = Field("Factor Quantile Strategy", min_length=1, max_length=100)
    symbols: Optional[List[str]] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    rebalance_frequency: str = Field("quarterly", description="quarterly, semi_annual, or annual.")
    return_horizon: str = Field("3m", description="3m, 6m, or 12m (must match rebalance cadence).")
    ranking_factor: str = Field("composite_f_score")
    ranking_direction: str = Field("auto", description="auto, highest_first, or lowest_first.")
    num_quantiles: int = Field(3, ge=2, le=5)
    selected_quantile: Optional[int] = Field(None, ge=1, le=5)
    position_mode: str = Field("long_only")
    weighting_scheme: str = Field("equal", description="equal or custom.")
    custom_weights_pct: Optional[Dict[str, float]] = None
    normalize_weights: bool = Field(False)
    benchmark_symbol: str = Field("^NSEBANK")
    transaction_cost_bps: float = Field(0.0, ge=0.0, le=200.0)
    mar_pct: Optional[float] = None


@app.post("/portfolio/strategy")
def run_portfolio_strategy(payload: StrategyBacktestRequest) -> Dict[str, Any]:
    try:
        return compute_strategy_backtest(
            db,
            strategy_name=payload.strategy_name,
            symbols=payload.symbols,
            start_date=payload.start_date,
            end_date=payload.end_date,
            rebalance_frequency=payload.rebalance_frequency,
            return_horizon=payload.return_horizon,
            ranking_factor=payload.ranking_factor,
            ranking_direction=payload.ranking_direction,
            num_quantiles=payload.num_quantiles,
            selected_quantile=payload.selected_quantile,
            position_mode=payload.position_mode,
            weighting_scheme=payload.weighting_scheme,
            custom_weights_pct=payload.custom_weights_pct,
            normalize_weights=payload.normalize_weights,
            benchmark_symbol=payload.benchmark_symbol,
            transaction_cost_bps=payload.transaction_cost_bps,
            mar_pct=payload.mar_pct,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error running strategy backtest: {e}")
        raise HTTPException(status_code=500, detail="Strategy backtest calculation failed.")


@app.get("/data-quality")
def get_data_quality() -> Dict[str, Any]:
    p = resolve_repo_path("reports/data_quality_report.json")
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return sanitize_json(json.load(f))
    return {"status": "NOT_AUDITED", "quality_score": 0.0}


@app.get("/data-sources")
def get_data_sources() -> List[Dict[str, Any]]:
    """Metadata regarding active DuckDB dataset provenance and configured ingestion adapters."""
    try:
        price_count = int(db.fetch_df("SELECT COUNT(*) AS c FROM prices").iloc[0]["c"])
        bm_count = int(db.fetch_df("SELECT COUNT(*) AS c FROM benchmarks").iloc[0]["c"])
        fund_count = int(db.fetch_df("SELECT COUNT(*) AS c FROM fundamental_observations").iloc[0]["c"])
        obs_count = int(db.fetch_df("SELECT COUNT(*) AS c FROM research_observations").iloc[0]["c"])
        bank_count = int(db.fetch_df("SELECT COUNT(*) AS c FROM companies").iloc[0]["c"])
        src_df = db.fetch_df("SELECT DISTINCT source FROM fundamental_observations")
        active_src = ", ".join(src_df["source"].dropna().astype(str)) if not src_df.empty else "UNKNOWN"
    except Exception:
        price_count, bm_count, fund_count, obs_count, bank_count, active_src = 0, 0, 0, 0, 0, "UNAVAILABLE"

    is_fixture = "FIXTURE" in active_src.upper()

    return [
        {
            "id": "duckdb_canonical",
            "name": "DuckDB Embedded OLAP Research Core",
            "provider": "In-Process Columnar Store (DuckDB + Parquet)",
            "scope": "Canonical point-in-time research panel, cross-sectional factor z-scores, and forward returns.",
            "frequency": "Quarterly Panel (2016–2025) + Daily Prices",
            "format": "DuckDB Relational Tables + Apache Parquet",
            "bias_mitigation": "Strict effective_date <= as_of_date temporal guard and point-in-time index membership.",
            "status": "ACTIVE — FIXTURE PANEL" if is_fixture else "ACTIVE & VERIFIED",
            "records": f"{obs_count} panel obs across {bank_count} banks (source: {active_src})",
            "confidence": 100,
        },
        {
            "id": "nse_constituents",
            "name": "NIFTY Bank Point-in-Time Constituent Schedule",
            "provider": "NSE India Index Reconstitution Seeds (app/universe/constituents.py)",
            "scope": "Historical index inclusion and exclusion windows preventing survivorship bias (includes Yes Bank & RBL Bank).",
            "frequency": "Point-in-Time Effective Windows",
            "format": "DuckDB constituent_history Table",
            "bias_mitigation": "Survivorship Bias Elimination: Excluded/restructured banks remain in panel during active tenure.",
            "status": "ACTIVE IN DUCKDB",
            "records": f"{bank_count} constituent banks tracked (2016–2026)",
            "confidence": 100,
        },
        {
            "id": "fixture_prices",
            "name": "Historical Equity & Benchmark Price Series",
            "provider": "Deterministic Fixture Generator (SEED=42) / Yahoo Finance Adapter Ready",
            "scope": "Daily OHLCV and Adjusted Close for 14 bank tickers + ^NSEBANK & ^NSEI benchmarks.",
            "frequency": "Daily Business Sessions (2015–2026)",
            "format": "DuckDB prices & benchmarks Tables",
            "bias_mitigation": "Forward returns computed strictly from t to t+h; YahooFinanceProvider adapter ready for live ingestion.",
            "status": "DETERMINISTIC FIXTURE" if is_fixture else "LIVE MARKET FEED",
            "records": f"{price_count:,} stock rows & {bm_count:,} benchmark rows",
            "confidence": 100 if not is_fixture else 95,
        },
        {
            "id": "fixture_fundamentals",
            "name": "Quarterly Bank Financial Ratios Panel",
            "provider": f"Active Source: {active_src} (CSVDataProvider Adapter Ready)",
            "scope": "ROA, ROE, NIM, Gross NPA, Net NPA, PCR, CRAR, CASA Ratio, Cost-to-Income Ratio.",
            "frequency": "Quarterly (Q1_FY2015 – Q4_FY2025)",
            "format": "DuckDB fundamental_observations Table",
            "bias_mitigation": "Enforces publication_date and effective_date lag before portfolio formation.",
            "status": "DETERMINISTIC FIXTURE" if is_fixture else "VERIFIED FILINGS",
            "records": f"{fund_count} bank-quarter fundamental filings",
            "confidence": 100 if not is_fixture else 95,
        },
    ]


@app.get("/provenance")
def get_provenance() -> Dict[str, Any]:
    p = resolve_repo_path("data/metadata/provenance_registry.json")
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return sanitize_json(json.load(f))
    return {}


# ============================================================================
# RETURN PREDICTION ENGINE
# ============================================================================

class PredictionRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    symbol: str = Field(..., description="NSE ticker symbol of the bank, e.g. HDFCBANK.NS")
    roa: Optional[float] = Field(None, description="Return on Assets (%)")
    nim: Optional[float] = Field(None, description="Net Interest Margin (%)")
    nnpa_ratio: Optional[float] = Field(None, description="Net NPA Ratio (%)")
    crar: Optional[float] = Field(None, description="Capital to Risk-Weighted Assets Ratio (%)")
    casa_ratio: Optional[float] = Field(None, description="Current & Savings Account Ratio (%)")
    model_type: str = Field("bank_fe", description="Econometric specification: 'bank_fe', 'pooled_ols', or 'twoway_fe'")
    as_of_date: Optional[str] = Field(None, description="In-sample YYYY-MM-DD date required for 'twoway_fe' fitted prediction")
    cov_type: str = Field("clustered", description="Covariance estimator: 'clustered', 'robust', or 'unadjusted'")


@app.get("/predict/banks")
def get_predictable_banks() -> List[Dict[str, Any]]:
    try:
        query = """
            WITH ranked AS (
                SELECT 
                    symbol, as_of_date, reporting_period,
                    roa, roe, nim, gnpa_ratio, nnpa_ratio,
                    provision_coverage_ratio, crar, casa_ratio,
                    cost_to_income_ratio, composite_f_score,
                    future_3m_return, future_6m_return, future_12m_return,
                    excess_12m_return,
                    ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY as_of_date DESC) AS rn
                FROM research_observations
            )
            SELECT * EXCLUDE (rn) FROM ranked WHERE rn = 1 ORDER BY symbol
        """
        df = db.fetch_df(query)
        return safe_df_to_records(df)
    except Exception as e:
        logger.error(f"Error fetching predictable banks: {e}")
        return []


@app.get("/predict/bank-history/{symbol}")
def get_bank_history(symbol: str) -> List[Dict[str, Any]]:
    try:
        query = """
            SELECT 
                as_of_date, reporting_period,
                roa, roe, nim, gnpa_ratio, nnpa_ratio,
                provision_coverage_ratio, crar, casa_ratio,
                cost_to_income_ratio, composite_f_score,
                future_3m_return, future_6m_return, future_12m_return,
                excess_12m_return
            FROM research_observations
            WHERE symbol = ?
            ORDER BY as_of_date ASC
        """
        df = db.fetch_df(query, [symbol])
        return safe_df_to_records(df)
    except Exception as e:
        logger.error(f"Error fetching bank history for {symbol}: {e}")
        return []


@app.post("/predict")
def predict_return(req: PredictionRequest) -> Dict[str, Any]:
    try:
        return predict_bank_return(
            db=db,
            symbol=req.symbol,
            roa=req.roa,
            nim=req.nim,
            nnpa_ratio=req.nnpa_ratio,
            crar=req.crar,
            casa_ratio=req.casa_ratio,
            model_type=req.model_type,
            as_of_date=req.as_of_date,
            cov_type=req.cov_type,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing return prediction for {req.symbol}: {e}")
        raise HTTPException(status_code=500, detail="Return prediction failed.")


@app.get("/reports/paper", response_class=HTMLResponse)
def get_paper_html() -> str:
    p = resolve_repo_path("reports/generated/research_report.html")
    if p.exists():
        return p.read_text(encoding="utf-8")
    return "<h1>Paper not yet generated. Please run analysis pipeline.</h1>"
