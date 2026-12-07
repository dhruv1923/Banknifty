from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd

from app.core.config import get_settings
from app.core.exceptions import AuthenticityViolationError, DataQualityError
from app.core.logging import logger
from app.data.ingestion.providers.csv_provider import CSVDataProvider
from app.data.ingestion.providers.yahoo_provider import YahooFinanceProvider
from app.data.ingestion.validators import (
    AUTHENTICITY_PARTIALLY_VERIFIED,
    AUTHENTICITY_SIMULATED_FIXTURE,
    AUTHENTICITY_VERIFIED_GENUINE,
    compute_dataframe_checksum,
    enforce_mode_separation,
    validate_trading_calendar_against_exchange,
)
from app.data.storage.duckdb import DuckDBManager
from app.provenance.registry import ProvenanceRegistry
from app.universe.constituents import GENUINE_PRICE_UNIVERSE_SEEDS


def seed_companies_and_constituents(
    db: DuckDBManager,
    companies_csv: Optional[str] = None,
    constituents_csv: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Populates bank price-universe metadata (companies) and, only if an authentic external
    CSV is supplied, constituent_history in the genuine DB.
    Never copies invented NSE circular references or assumed index membership dates.
    """
    if companies_csv:
        df_comp = pd.read_csv(companies_csv)
        comp_auth = AUTHENTICITY_VERIFIED_GENUINE
        comp_src = "NSE_CSV_MASTER"
        comp_ref = str(companies_csv)
    else:
        df_comp = pd.DataFrame(GENUINE_PRICE_UNIVERSE_SEEDS)
        comp_auth = AUTHENTICITY_PARTIALLY_VERIFIED
        comp_src = "NSE_LISTING_METADATA_PRICE_UNIVERSE"
        comp_ref = "app/universe/constituents.py::GENUINE_PRICE_UNIVERSE_SEEDS (NSE listing dates; NOT index tenure)"

    comp_checksum = compute_dataframe_checksum(df_comp)
    df_comp["source"] = comp_src
    df_comp["source_reference"] = comp_ref
    df_comp["data_checksum"] = comp_checksum
    df_comp["authenticity_status"] = comp_auth
    db.insert_df("companies", df_comp)
    db.upsert_authenticity_record(
        dataset_name="companies",
        pipeline_mode="genuine",
        authenticity_status=comp_auth,
        source=comp_src,
        source_reference=comp_ref,
        record_count=len(df_comp),
        content_checksum=comp_checksum,
    )

    if constituents_csv:
        df_const = pd.read_csv(constituents_csv)
        df_const["authenticity_status"] = AUTHENTICITY_VERIFIED_GENUINE
        const_checksum = compute_dataframe_checksum(df_const)
        db.insert_df("constituent_history", df_const)
        db.upsert_authenticity_record(
            dataset_name="constituent_history",
            pipeline_mode="genuine",
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
            source="NSE_RECONSTITUTION_CSV",
            source_reference=str(constituents_csv),
            record_count=len(df_const),
            content_checksum=const_checksum,
        )
        const_rows = len(df_const)
        const_auth = AUTHENTICITY_VERIFIED_GENUINE
    else:
        # Do not invent circular references or index effective dates.
        db.upsert_authenticity_record(
            dataset_name="constituent_history",
            pipeline_mode="genuine",
            authenticity_status=AUTHENTICITY_PARTIALLY_VERIFIED,
            source="PENDING_NSE_RECONSTITUTION_ARCHIVE",
            source_reference="No circular-verified constituent CSV ingested yet; companies table reflects price coverage only.",
            record_count=0,
            content_checksum=compute_dataframe_checksum(pd.DataFrame()),
        )
        const_rows = 0
        const_auth = AUTHENTICITY_PARTIALLY_VERIFIED

    return {
        "companies_rows": len(df_comp),
        "companies_authenticity": comp_auth,
        "constituent_history_rows": const_rows,
        "constituent_history_authenticity": const_auth,
    }


def ingest_genuine_market_data(
    symbols: List[str],
    benchmarks: List[str],
    start_date: str,
    end_date: str,
    db_path: Optional[str] = None,
    raw_dir: str = "data/raw",
    metadata_dir: str = "data/metadata",
) -> Dict[str, Any]:
    """
    Fetches real historical stock & benchmark prices via YahooFinanceProvider,
    preserves raw JSON responses + CSV + SHA-256 checksums, validates against
    pre-listing cutoffs and exchange-corroborated trading calendar (^NSEBANK + multi-stock quorum),
    and writes exclusively to the genuine DuckDB database.
    """
    settings = get_settings()
    target_db = enforce_mode_separation("genuine", db_path or settings.data.genuine_database_path)

    db = DuckDBManager(str(target_db))
    db.init_tables(include_provenance_cols=True)
    seed_summary = seed_companies_and_constituents(db)

    yahoo = YahooFinanceProvider()
    prov = ProvenanceRegistry(metadata_dir=metadata_dir, registry_filename="provenance_registry_genuine.json")
    raw_resp_dir = Path(raw_dir) / "yahoo_responses"

    summary: Dict[str, Any] = {
        "db_path": str(target_db),
        "seed": seed_summary,
        "stocks": {"rows": 0, "symbols": [], "per_symbol": {}, "raw_snapshot": None, "checksum": None},
        "benchmarks": {"rows": 0, "symbols": [], "raw_snapshot": None, "checksum": None},
        "calendar_validation_notes": [],
    }

    norm_bm = pd.DataFrame()
    if benchmarks:
        raw_bm = yahoo.fetch(
            symbols=benchmarks,
            start_date=start_date,
            end_date=end_date,
            raw_response_dir=raw_resp_dir,
        )
        if raw_bm.empty:
            raise DataQualityError(f"Yahoo Finance returned no benchmark rows for {benchmarks}.")
        norm_bm = yahoo.normalize(raw_bm, dataset_type="benchmark")
        snap_path, snap_hash = yahoo.save_raw_snapshot(
            norm_bm, Path(raw_dir) / "benchmarks", f"yahoo_benchmarks_{start_date}_{end_date}.csv"
        )
        db.insert_df("benchmarks", norm_bm)
        db.upsert_authenticity_record(
            dataset_name="benchmarks",
            pipeline_mode="genuine",
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
            source="YAHOO_FINANCE_API",
            source_reference=str(snap_path),
            record_count=len(norm_bm),
            content_checksum=snap_hash,
        )
        prov.register_dataset(
            dataset_name="genuine_benchmarks",
            content=norm_bm.to_json(date_format="iso").encode("utf-8"),
            source="YAHOO_FINANCE_API",
            source_reference=str(snap_path),
            row_count=len(norm_bm),
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
        )
        summary["benchmarks"] = {
            "rows": int(len(norm_bm)),
            "symbols": sorted(norm_bm["benchmark_symbol"].unique().tolist()),
            "min_date": str(norm_bm["trade_date"].min()),
            "max_date": str(norm_bm["trade_date"].max()),
            "raw_snapshot": str(snap_path),
            "checksum": snap_hash,
            "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
        }

    if symbols:
        raw_stocks = yahoo.fetch(
            symbols=symbols,
            start_date=start_date,
            end_date=end_date,
            raw_response_dir=raw_resp_dir,
        )
        if raw_stocks.empty:
            raise DataQualityError(f"Yahoo Finance returned no stock rows for {symbols}.")
        norm_stocks = yahoo.normalize(raw_stocks, dataset_type="stock")

        # Corroborate stock trading dates against exchange benchmark (^NSEBANK) + pre-2007 multi-stock quorum
        if not norm_bm.empty:
            norm_stocks, cal_notes = validate_trading_calendar_against_exchange(
                norm_stocks, norm_bm, min_stock_quorum=3
            )
            for msg in cal_notes:
                logger.warning(f"[Exchange Calendar Validation] {msg}")
            summary["calendar_validation_notes"] = cal_notes

        # Recompute checksum after calendar corroboration
        final_stock_hash = compute_dataframe_checksum(
            norm_stocks[["symbol", "trade_date", "close_price", "adj_close_price", "volume"]]
        )
        norm_stocks["data_checksum"] = final_stock_hash

        snap_path, snap_hash = yahoo.save_raw_snapshot(
            norm_stocks, Path(raw_dir) / "prices", f"yahoo_stocks_{start_date}_{end_date}.csv"
        )
        db.insert_df("prices", norm_stocks)
        db.upsert_authenticity_record(
            dataset_name="prices",
            pipeline_mode="genuine",
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
            source="YAHOO_FINANCE_API",
            source_reference=str(snap_path),
            record_count=len(norm_stocks),
            content_checksum=snap_hash,
        )
        prov.register_dataset(
            dataset_name="genuine_stock_prices",
            content=norm_stocks.to_json(date_format="iso").encode("utf-8"),
            source="YAHOO_FINANCE_API",
            source_reference=str(snap_path),
            row_count=len(norm_stocks),
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
        )

        per_sym: Dict[str, Any] = {}
        for sym, grp in norm_stocks.groupby("symbol"):
            per_sym[str(sym)] = {
                "rows": int(len(grp)),
                "min_date": str(grp["trade_date"].min()),
                "max_date": str(grp["trade_date"].max()),
            }

        summary["stocks"] = {
            "rows": int(len(norm_stocks)),
            "symbols": sorted(norm_stocks["symbol"].unique().tolist()),
            "min_date": str(norm_stocks["trade_date"].min()),
            "max_date": str(norm_stocks["trade_date"].max()),
            "per_symbol": per_sym,
            "raw_snapshot": str(snap_path),
            "checksum": snap_hash,
            "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
        }

    db.close()
    return summary


def ingest_genuine_fundamentals_csv(
    csv_path: str,
    db_path: Optional[str] = None,
    metadata_dir: str = "data/metadata",
) -> Dict[str, Any]:
    """
    Validates and ingests genuine quarterly bank fundamentals CSV into the genuine DuckDB database.
    Rejects fixture/simulated sources, invalid Indian FY labels, and preserves NaN for missing metrics.
    """
    settings = get_settings()
    target_db = enforce_mode_separation("genuine", db_path or settings.data.genuine_database_path)

    provider = CSVDataProvider()
    raw_df = provider.fetch(csv_path)
    norm_df = provider.normalize(raw_df, allow_fixture=False)

    if (norm_df["authenticity_status"] == AUTHENTICITY_SIMULATED_FIXTURE).any():
        raise AuthenticityViolationError("Simulated fixture rows cannot be ingested into genuine DB.")

    db = DuckDBManager(str(target_db))
    db.init_tables(include_provenance_cols=True)
    db.insert_df("fundamental_observations", norm_df)

    checksum = str(norm_df["data_checksum"].iloc[0])
    db.upsert_authenticity_record(
        dataset_name="fundamental_observations",
        pipeline_mode="genuine",
        authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
        source=",".join(sorted(norm_df["source"].unique().tolist())),
        source_reference=str(csv_path),
        record_count=len(norm_df),
        content_checksum=checksum,
    )

    prov = ProvenanceRegistry(metadata_dir=metadata_dir, registry_filename="provenance_registry_genuine.json")
    prov.register_dataset(
        dataset_name="genuine_fundamentals",
        content=norm_df.to_json(date_format="iso").encode("utf-8"),
        source=",".join(sorted(norm_df["source"].unique().tolist())),
        source_reference=str(csv_path),
        row_count=len(norm_df),
        authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
    )

    db.close()
    return {
        "db_path": str(target_db),
        "rows": int(len(norm_df)),
        "symbols": sorted(norm_df["symbol"].unique().tolist()),
        "checksum": checksum,
        "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
    }
