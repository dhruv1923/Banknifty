import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.api.services import (
    compute_correlations,
    compute_portfolio_analysis,
    compute_regression_analysis,
    get_bank_detail,
    get_fundamental_definitions,
    get_fundamentals_panel,
    get_market_overview,
    get_market_prices_comparison,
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
    try:
        return screen_banks(
            db,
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
            min_crar=min_crar,
            min_casa=min_casa,
            max_cost_to_income=max_cost_to_income,
            active_only=active_only,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
    except Exception as e:
        logger.error(f"Error screening banks: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# MODULE 5: STATISTICAL & ECONOMETRIC RESEARCH
# ============================================================================

@app.get("/statistics/descriptive")
def get_descriptive_stats() -> List[Dict[str, Any]]:
    p = resolve_repo_path("reports/tables/descriptive_statistics.csv")
    if p.exists():
        df = pd.read_csv(p)
        return safe_df_to_records(df)
    return []


@app.get("/statistics/vif")
def get_vif_stats() -> List[Dict[str, Any]]:
    p = resolve_repo_path("reports/tables/vif_results.csv")
    if p.exists():
        df = pd.read_csv(p)
        return safe_df_to_records(df)
    return []


@app.get("/statistics/correlation")
def get_correlation_matrix(
    method: str = Query("pearson", pattern="^(pearson|spearman)$"),
    include_returns: bool = True,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        return compute_correlations(
            db,
            method=method,
            include_returns=include_returns,
            start_date=start_date,
            end_date=end_date,
        )
    except Exception as e:
        logger.error(f"Error computing correlation matrix: {e}")
        p = resolve_repo_path("reports/tables/correlation_matrix.csv")
        if p.exists():
            df = pd.read_csv(p, index_col=0)
            variables = list(df.columns)
            matrix = []
            for row_var in variables:
                row_data: Dict[str, Any] = {"variable": row_var}
                for col_var in variables:
                    val = df.loc[row_var, col_var]
                    row_data[col_var] = round(float(val), 4) if pd.notnull(val) else None
                matrix.append(row_data)
            return sanitize_json({"method": "pearson", "variables": variables, "matrix": matrix, "pvalues": []})
        return {"method": method, "variables": [], "matrix": [], "pvalues": []}


@app.get("/econometrics/regression")
def get_regression_results(
    model_type: Optional[str] = None,
    dependent_var: str = "excess_12m_return",
    cov_type: str = "clustered",
    predictors: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    # Preserve fast precomputed response for default call without filters
    if (
        model_type is None
        and dependent_var == "excess_12m_return"
        and cov_type == "clustered"
        and predictors is None
        and start_date is None
        and end_date is None
    ):
        p = resolve_repo_path("reports/generated/results.json")
        if p.exists():
            with open(p, "r", encoding="utf-8") as f:
                data = sanitize_json(json.load(f))
                econ = data.get("econometrics", {})
                rob = data.get("robustness", {}).get("fdr_adjusted_pvalues", {})
                pvals_corr = rob.get("pvals_corrected", [])
                rejects = rob.get("reject", [])
                for idx, coef in enumerate(econ.get("coefficients", [])):
                    if idx < len(pvals_corr):
                        coef["fdr_q_value"] = pvals_corr[idx]
                        coef["fdr_significant"] = rejects[idx]
                return econ
    try:
        pred_list = [x.strip() for x in predictors.split(",") if x.strip()] if predictors else None
        return compute_regression_analysis(
            db,
            model_type=model_type or "twoway_fe",
            dependent_var=dependent_var,
            predictors=pred_list,
            cov_type=cov_type,
            start_date=start_date,
            end_date=end_date,
        )
    except Exception as e:
        logger.error(f"Error computing regression: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/econometrics/robustness")
def get_robustness_results() -> Dict[str, Any]:
    p = resolve_repo_path("reports/generated/results.json")
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            data = sanitize_json(json.load(f))
            return data.get("robustness", {})
    return {}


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
) -> Dict[str, Any]:
    try:
        return compute_portfolio_analysis(
            db,
            factor_col=factor,
            transaction_cost_bps=transaction_cost_bps,
            start_date=start_date,
            end_date=end_date,
        )
    except Exception as e:
        logger.error(f"Error computing portfolio analysis: {e}")
        raise HTTPException(status_code=500, detail=str(e))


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
# RETURN PREDICTION ENGINE (PRESERVED)
# ============================================================================

def _load_model_coefficients() -> Dict[str, Any]:
    p = resolve_repo_path("reports/generated/results.json")
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        data = sanitize_json(json.load(f))
    return data.get("econometrics", {})


class PredictionRequest(BaseModel):
    symbol: str = Field(..., description="NSE ticker symbol of the bank, e.g. HDFCBANK.NS")
    roa: Optional[float] = Field(None, description="Return on Assets (%)")
    nim: Optional[float] = Field(None, description="Net Interest Margin (%)")
    nnpa_ratio: Optional[float] = Field(None, description="Net NPA Ratio (%)")
    crar: Optional[float] = Field(None, description="Capital to Risk-Weighted Assets Ratio (%)")
    casa_ratio: Optional[float] = Field(None, description="Current & Savings Account Ratio (%)")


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
    model = _load_model_coefficients()
    if not model or "coefficients" not in model:
        raise HTTPException(status_code=500, detail="Regression model not found. Run the analysis pipeline first.")

    coef_map = {}
    for c in model["coefficients"]:
        coef_map[c["variable"]] = {
            "beta": c["coefficient"],
            "se": c["std_err"],
            "t": c["t_stat"],
            "p": c["p_value"],
            "ci_lower": c["ci_lower"],
            "ci_upper": c["ci_upper"],
        }

    latest_data: Dict[str, Any] = {}
    try:
        obs_query = """
            SELECT roa, nim, nnpa_ratio, crar, casa_ratio,
                   composite_f_score, as_of_date, reporting_period,
                   excess_12m_return
            FROM research_observations
            WHERE symbol = ?
            ORDER BY as_of_date DESC
            LIMIT 1
        """
        obs_df = db.fetch_df(obs_query, [req.symbol])
        if not obs_df.empty:
            latest_data = safe_df_to_records(obs_df)[0]
    except Exception as e:
        logger.warning(f"Could not fetch latest data for {req.symbol}: {e}")

    sector_means = {"roa": 1.3467, "nim": 3.8791, "nnpa_ratio": 1.3075, "crar": 17.0378, "casa_ratio": 45.6314}

    final_inputs = {}
    for var in ["roa", "nim", "nnpa_ratio", "crar", "casa_ratio"]:
        user_val = getattr(req, var, None)
        if user_val is not None:
            final_inputs[var] = user_val
        elif latest_data.get(var) is not None:
            final_inputs[var] = latest_data[var]
        else:
            final_inputs[var] = sector_means[var]

    predicted_return = 0.0
    factor_contributions = []
    for var in ["roa", "nim", "nnpa_ratio", "crar", "casa_ratio"]:
        beta = coef_map.get(var, {}).get("beta", 0.0)
        x_val = final_inputs[var]
        contribution = beta * x_val
        predicted_return += contribution
        factor_contributions.append({
            "variable": var,
            "input_value": round(x_val, 4),
            "coefficient": round(beta, 6),
            "contribution": round(contribution, 6),
            "p_value": round(coef_map.get(var, {}).get("p", 1.0), 4),
            "significant": coef_map.get(var, {}).get("p", 1.0) < 0.05,
        })

    prediction_se = 0.0
    for var in ["roa", "nim", "nnpa_ratio", "crar", "casa_ratio"]:
        se = coef_map.get(var, {}).get("se", 0.0)
        x_val = final_inputs[var]
        prediction_se += (se * x_val) ** 2
    prediction_se = math.sqrt(prediction_se)

    ci_lower = predicted_return - 1.96 * prediction_se
    ci_upper = predicted_return + 1.96 * prediction_se

    if predicted_return > 0.05:
        risk_label, risk_color = "BULLISH", "green"
    elif predicted_return > -0.05:
        risk_label, risk_color = "NEUTRAL", "amber"
    else:
        risk_label, risk_color = "BEARISH", "rose"

    composite_z = 0.0
    z_scores = {}
    for var, mean, std in [
        ("roa", 1.3467, 0.5681),
        ("nim", 3.8791, 0.6327),
        ("nnpa_ratio", 1.3075, 1.0205),
        ("crar", 17.0378, 2.0726),
        ("casa_ratio", 45.6314, 3.5345),
    ]:
        z = (final_inputs[var] - mean) / std if std > 0 else 0.0
        if var == "nnpa_ratio":
            z = -z
        z_scores[var] = round(z, 3)
        composite_z += z
    composite_z = composite_z / 5.0

    if composite_z > 0.3:
        quality_tercile = "Tercile 3 (Strong Fundamentals)"
    elif composite_z > -0.3:
        quality_tercile = "Tercile 2 (Median Fundamentals)"
    else:
        quality_tercile = "Tercile 1 (Distressed / Weak)"

    return sanitize_json({
        "symbol": req.symbol,
        "prediction": {
            "predicted_excess_12m_return": round(predicted_return, 6),
            "predicted_return_pct": round(predicted_return * 100, 2),
            "confidence_interval": {
                "lower": round(ci_lower, 6),
                "upper": round(ci_upper, 6),
                "lower_pct": round(ci_lower * 100, 2),
                "upper_pct": round(ci_upper * 100, 2),
            },
            "prediction_se": round(prediction_se, 6),
            "risk_classification": risk_label,
            "risk_color": risk_color,
        },
        "inputs_used": final_inputs,
        "z_scores": z_scores,
        "composite_f_score": round(composite_z, 4),
        "quality_tercile": quality_tercile,
        "factor_contributions": factor_contributions,
        "model_metadata": {
            "model_type": model.get("model_type", "twoway_fe"),
            "r_squared": model.get("r_squared", 0.0),
            "r_squared_between": model.get("r_squared_between", 0.0),
            "f_statistic": model.get("f_statistic", 0.0),
            "f_pvalue": model.get("f_pvalue", 0.0),
            "nobs": model.get("nobs", 0),
            "dependent_variable": model.get("dependent_variable", "excess_12m_return"),
        },
        "latest_actual": {
            "as_of_date": latest_data.get("as_of_date"),
            "reporting_period": latest_data.get("reporting_period"),
            "actual_excess_12m_return": latest_data.get("excess_12m_return"),
        },
    })


@app.get("/reports/paper", response_class=HTMLResponse)
def get_paper_html() -> str:
    p = resolve_repo_path("reports/generated/research_report.html")
    if p.exists():
        return p.read_text(encoding="utf-8")
    return "<h1>Paper not yet generated. Please run analysis pipeline.</h1>"
