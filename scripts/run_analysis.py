import argparse
import sys
from pathlib import Path
import pandas as pd

# Add workspace root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import get_settings
from app.core.exceptions import AuthenticityViolationError, DataQualityError
from app.core.logging import logger
from app.core.validation.quality import DataQualityEngine
from app.data.fixtures import generate_fixture_fundamentals, generate_fixture_prices
from app.data.ingestion.validators import (
    AUTHENTICITY_PARTIALLY_VERIFIED,
    AUTHENTICITY_SIMULATED_FIXTURE,
    AUTHENTICITY_VERIFIED_GENUINE,
    compute_dataframe_checksum,
    enforce_mode_separation,
    is_fixture_source,
)
from app.data.storage.duckdb import DuckDBManager
from app.econometrics.correlation import CorrelationAnalyzer
from app.econometrics.descriptive import DescriptiveAnalyzer
from app.econometrics.models import PanelEconometricEngine
from app.econometrics.multicollinearity import MulticollinearityAnalyzer
from app.econometrics.robustness import RobustnessSuite
from app.features.builder import FeatureBuilder
from app.fundamentals.temporal import TemporalAlignmentEngine
from app.portfolio.sorting import PortfolioSortingEngine
from app.provenance.registry import ProvenanceRegistry
from app.reporting.report_generator import ResearchReportGenerator
from app.returns.calculator import ReturnCalculator
from app.universe.constituents import COMPANY_MASTER_SEEDS, CONSTITUENT_HISTORY_SEEDS, ConstituentManager


def run_pipeline(mode: str = "fixture", db_path: str | None = None) -> None:
    settings = get_settings()
    is_genuine = mode == "genuine"

    default_db = settings.data.genuine_database_path if is_genuine else settings.data.database_path
    target_db_path = enforce_mode_separation(mode, db_path or default_db)

    parquet_path = Path(
        settings.data.genuine_parquet_output_path if is_genuine else settings.data.parquet_output_path
    )
    report_dir = "reports/genuine" if is_genuine else "reports"
    prov_file = "provenance_registry_genuine.json" if is_genuine else "provenance_registry.json"

    logger.info("================================================================================")
    logger.info(f"STARTING EMPIRICAL RESEARCH PIPELINE [MODE={mode.upper()}] -> {target_db_path}")
    logger.info("================================================================================")

    db = DuckDBManager(str(target_db_path))
    db.init_tables(include_provenance_cols=is_genuine)

    if not is_genuine:
        # FIXTURE MODE: Explicitly isolated from genuine database
        logger.info("Step 2 [FIXTURE]: Seeding companies and constituent history...")
        df_companies = pd.DataFrame(COMPANY_MASTER_SEEDS)
        df_constituents = pd.DataFrame(CONSTITUENT_HISTORY_SEEDS)
        db.insert_df("companies", df_companies)
        db.insert_df("constituent_history", df_constituents)

        logger.info("Step 3 [FIXTURE]: Generating deterministic fixture prices & benchmarks (SEED=42)...")
        df_prices, df_benchmarks = generate_fixture_prices(start_date="2015-01-01", end_date="2026-01-01")
        db.insert_df("prices", df_prices)
        db.insert_df("benchmarks", df_benchmarks)

        logger.info("Step 4 [FIXTURE]: Generating deterministic fixture fundamentals...")
        df_fundamentals = generate_fixture_fundamentals()
        db.insert_df("fundamental_observations", df_fundamentals)

        db.upsert_authenticity_record(
            "prices", "fixture", AUTHENTICITY_SIMULATED_FIXTURE, "FIXTURE_INGESTION", "app/data/fixtures.py",
            len(df_prices), compute_dataframe_checksum(df_prices)
        )
        db.upsert_authenticity_record(
            "benchmarks", "fixture", AUTHENTICITY_SIMULATED_FIXTURE, "FIXTURE_INGESTION", "app/data/fixtures.py",
            len(df_benchmarks), compute_dataframe_checksum(df_benchmarks)
        )
        db.upsert_authenticity_record(
            "fundamental_observations", "fixture", AUTHENTICITY_SIMULATED_FIXTURE, "FIXTURE_INGESTION", "app/data/fixtures.py",
            len(df_fundamentals), compute_dataframe_checksum(df_fundamentals)
        )
        db.upsert_authenticity_record(
            "companies", "fixture", AUTHENTICITY_PARTIALLY_VERIFIED, "NSE_SEED_METADATA", "app/universe/constituents.py",
            len(df_companies), compute_dataframe_checksum(df_companies)
        )
        db.upsert_authenticity_record(
            "constituent_history", "fixture", AUTHENTICITY_SIMULATED_FIXTURE, "NSE_ARCHIVE_SEED", "app/universe/constituents.py",
            len(df_constituents), compute_dataframe_checksum(df_constituents)
        )
    else:
        # GENUINE MODE: Never calls fixtures.py; reads pre-ingested genuine tables and verifies authenticity
        logger.info("Step 2 [GENUINE]: Loading verified genuine data from DuckDB...")
        df_companies = db.fetch_df("SELECT * FROM companies")
        df_constituents = db.fetch_df("SELECT * FROM constituent_history")
        df_prices = db.fetch_df("SELECT * FROM prices")
        df_benchmarks = db.fetch_df("SELECT * FROM benchmarks")
        df_fundamentals = db.fetch_df("SELECT * FROM fundamental_observations")

        if df_prices.empty or df_benchmarks.empty:
            raise DataQualityError(
                "Genuine database is missing prices or benchmarks. Run scripts/ingest_genuine.py first."
            )
        if df_fundamentals.empty:
            raise DataQualityError(
                "Genuine database has no genuine fundamental_observations yet. "
                "Provide a validated fundamentals CSV via scripts/ingest_genuine.py --fundamentals-csv <path>."
            )

        # Hard isolation guard: abort immediately if any fixture/simulated rows exist in genuine DB
        for tbl_name, tbl_df in [
            ("prices", df_prices),
            ("benchmarks", df_benchmarks),
            ("fundamental_observations", df_fundamentals),
        ]:
            if "source" in tbl_df.columns and tbl_df["source"].apply(is_fixture_source).any():
                raise AuthenticityViolationError(
                    f"Contamination detected: table '{tbl_name}' in genuine DB contains simulated/fixture rows."
                )
            if "authenticity_status" in tbl_df.columns and (tbl_df["authenticity_status"] == AUTHENTICITY_SIMULATED_FIXTURE).any():
                raise AuthenticityViolationError(
                    f"Contamination detected: table '{tbl_name}' contains SIMULATED_FIXTURE status."
                )

    # Step 5: Construct Canonical Research Panel Dataset
    logger.info("Step 5: Building point-in-time research panel with anti-look-ahead enforcement...")
    constituent_mgr = ConstituentManager(df_constituents)
    temporal_engine = TemporalAlignmentEngine(constituent_mgr)
    return_calc = ReturnCalculator(df_prices, df_benchmarks)
    feature_builder = FeatureBuilder()

    rebalance_dates = pd.date_range(start="2016-03-31", end="2025-09-30", freq="QE")
    panel_rows = []
    prov_id = "PROV_GENUINE_PANEL_V1" if is_genuine else "PROV_CANONICAL_PANEL_V1"

    for dt in rebalance_dates:
        pit_df = temporal_engine.get_point_in_time_panel_universe(df_fundamentals, dt)
        if pit_df.empty:
            continue

        for _, row in pit_df.iterrows():
            sym = row["symbol"]
            as_of_dt = row["as_of_date"]
            rets = return_calc.compute_forward_returns_for_row(sym, as_of_dt)

            row_dict = row.to_dict()
            row_dict.update(rets)
            row_dict["reporting_period"] = row_dict.get("fiscal_period", "")
            row_dict["observation_id"] = f"OBS_{sym}_{as_of_dt.strftime('%Y%m%d')}"
            row_dict["provenance_id"] = prov_id
            panel_rows.append(row_dict)

    df_panel = pd.DataFrame(panel_rows)
    if df_panel.empty:
        raise DataQualityError("Constructed panel is empty. Verify constituent windows and effective dates.")

    # Pass actual prices_df and strict_missing flag so P/B, P/E, and YoY growth are computed properly
    df_panel = feature_builder.build_features_for_panel(
        df_panel,
        prices_df=df_prices if is_genuine else None,
        strict_missing=is_genuine,
    )

    if is_genuine:
        panel_checksum = compute_dataframe_checksum(df_panel)
        df_panel["source"] = "GENUINE_CANONICAL_PIPELINE"
        df_panel["data_checksum"] = panel_checksum
        df_panel["authenticity_status"] = AUTHENTICITY_VERIFIED_GENUINE

    research_cols = [
        "observation_id", "company_id", "symbol", "as_of_date", "reporting_period",
        "roa", "roe", "nim", "gnpa_ratio", "nnpa_ratio", "provision_coverage_ratio",
        "crar", "casa_ratio", "cost_to_income_ratio", "eps_growth_yoy", "loan_growth_yoy",
        "deposit_growth_yoy", "pb_ratio", "pe_ratio", "composite_f_score",
        "future_3m_return", "future_6m_return", "future_12m_return",
        "benchmark_3m_return", "benchmark_6m_return", "benchmark_12m_return",
        "excess_3m_return", "excess_6m_return", "excess_12m_return",
        "constituent_status", "provenance_id",
        *(["source", "data_checksum", "authenticity_status"] if is_genuine else []),
    ]
    valid_cols = [c for c in research_cols if c in df_panel.columns]
    df_panel_db = df_panel[valid_cols].copy()

    db.insert_df("research_observations", df_panel_db)
    db.upsert_authenticity_record(
        "research_observations",
        mode,
        AUTHENTICITY_VERIFIED_GENUINE if is_genuine else AUTHENTICITY_SIMULATED_FIXTURE,
        "GENUINE_CANONICAL_PIPELINE" if is_genuine else "FIXTURE_INGESTION",
        str(parquet_path),
        len(df_panel_db),
        compute_dataframe_checksum(df_panel_db),
    )

    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df_panel.to_parquet(parquet_path, index=False)
    logger.info(f"Research dataset exported to {parquet_path} ({len(df_panel)} observations)")

    # Step 6: Data Quality Engine Audit
    quality_engine = DataQualityEngine()
    quality_engine.audit_dataset(df_panel, output_dir=report_dir)

    # Step 7: Descriptive & Correlation Analysis
    target_variables = [
        "roa", "roe", "nim", "gnpa_ratio", "nnpa_ratio", "provision_coverage_ratio",
        "crar", "casa_ratio", "cost_to_income_ratio", "composite_f_score",
    ]
    desc_df = DescriptiveAnalyzer().summarize_variables(df_panel, target_variables)
    corr_matrix, _ = CorrelationAnalyzer().compute_correlation_matrix(df_panel, target_variables)
    vif_df = MulticollinearityAnalyzer().compute_vif(df_panel, ["roa", "nim", "nnpa_ratio", "crar", "casa_ratio"])

    reg_predictors = ["roa", "nim", "nnpa_ratio", "crar", "casa_ratio"]
    reg_results = PanelEconometricEngine().fit_model(
        panel_df=df_panel,
        dependent_var="excess_12m_return",
        predictors=reg_predictors,
        model_type="twoway_fe",
        cov_type="clustered",
    )
    reg_df = pd.DataFrame(reg_results["coefficients"])

    port_sort_res = PortfolioSortingEngine().run_portfolio_sort(
        panel_df=df_panel,
        factor_col="composite_f_score",
        return_col="excess_12m_return",
        num_quantiles=3,
    )
    port_df = pd.DataFrame(port_sort_res["summary"])

    robust_suite = RobustnessSuite()
    subperiod_res = robust_suite.run_subperiod_analysis(df_panel, "excess_12m_return", reg_predictors)
    fdr_res = robust_suite.apply_fdr_correction([c["p_value"] for c in reg_results["coefficients"]])

    prov_reg = ProvenanceRegistry(registry_filename=prov_file)
    prov_reg.register_dataset(
        dataset_name="research_observations_panel",
        content=df_panel.to_json(date_format="iso").encode("utf-8"),
        source="GENUINE_DUCKDB" if is_genuine else "FIXTURE_DUCKDB",
        source_reference=str(parquet_path),
        row_count=len(df_panel),
        authenticity_status=AUTHENTICITY_VERIFIED_GENUINE if is_genuine else AUTHENTICITY_SIMULATED_FIXTURE,
    )

    report_gen = ResearchReportGenerator(output_dir=report_dir)
    results_summary = {
        "mode": mode,
        "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE if is_genuine else AUTHENTICITY_SIMULATED_FIXTURE,
        "dataset": {"total_observations": len(df_panel)},
        "econometrics": reg_results,
        "portfolio": port_sort_res,
        "robustness": {"fdr_adjusted_pvalues": fdr_res, "subperiods": subperiod_res},
    }
    report_gen.export_tables(desc_df, corr_matrix, vif_df, reg_df, port_df, results_summary)
    html_report_path = report_gen.generate_html_paper(results_summary)
    db.close()
    logger.info(f"RESEARCH PIPELINE [{mode.upper()}] COMPLETED: {html_report_path}")


def main():
    parser = argparse.ArgumentParser(description="BANKQUANT Empirical Research Pipeline")
    parser.add_argument(
        "--mode",
        choices=["fixture", "genuine"],
        default="fixture",
        help="Execution mode: 'fixture' (deterministic simulation DB) or 'genuine' (verified real data DB).",
    )
    parser.add_argument("--db-path", type=str, default=None, help="Optional DuckDB file override.")
    args = parser.parse_args()
    run_pipeline(mode=args.mode, db_path=args.db_path)


if __name__ == "__main__":
    main()
