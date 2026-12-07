from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
import pandas as pd

from app.core.exceptions import DataProviderError
from app.core.logging import logger
from app.data.ingestion.base import FundamentalDataProvider
from app.data.ingestion.validators import (
    AUTHENTICITY_VERIFIED_GENUINE,
    compute_dataframe_checksum,
    validate_fundamentals_df,
)

NUMERIC_FUNDAMENTAL_COLS = [
    "roa",
    "roe",
    "nim",
    "net_interest_income",
    "gross_npa",
    "net_npa",
    "gnpa_ratio",
    "nnpa_ratio",
    "provision_coverage_ratio",
    "crar",
    "tier1_ratio",
    "cet1_ratio",
    "casa_ratio",
    "credit_deposit_ratio",
    "eps",
    "book_value_per_share",
    "dividend_per_share",
    "cost_to_income_ratio",
    "total_assets",
    "total_income",
    "interest_income",
    "interest_expense",
    "operating_profit",
    "provisions_and_contingencies",
    "profit_before_tax",
    "profit_after_tax",
    "advances",
    "deposits",
]

PHASE3_COLUMN_ALIASES = {
    "ROA": "roa",
    "ROE": "roe",
    "NIM": "nim",
    "gross_npa_ratio": "gnpa_ratio",
    "net_npa_ratio": "nnpa_ratio",
    "capital_adequacy_ratio": "crar",
    "tier1_capital_ratio": "tier1_ratio",
    "common_equity_tier1_ratio": "cet1_ratio",
    "CASA_ratio": "casa_ratio",
    "EPS": "eps",
    "total_advances": "advances",
    "total_deposits": "deposits",
    "source_document": "source_doc",
}

OPTIONAL_PROVENANCE_META_COLS = [
    "bank_name",
    "financial_year",
    "quarter",
    "publication_timestamp",
    "reporting_basis",
    "source_url",
    "page_number_or_table_reference",
    "retrieval_date",
    "verification_status",
    "original_units",
    "unit_conversion_notes",
    "reported_vs_calculated_notes",
    "period_derivation_notes",
]


class CSVDataProvider(FundamentalDataProvider):
    """Validated ingestion provider for genuine quarterly bank fundamentals from CSV files."""

    def __init__(self, data_dir: str = "data/raw/fundamentals"):
        self.data_dir = Path(data_dir)

    def fetch(self, filename: str, **kwargs) -> pd.DataFrame:
        candidate = Path(filename)
        file_path = candidate if (candidate.is_absolute() or candidate.exists()) else (self.data_dir / filename)
        if not file_path.exists():
            raise DataProviderError(f"CSV file not found at {file_path}")

        logger.info(f"Reading genuine fundamentals CSV from {file_path}")
        return pd.read_csv(file_path)

    def validate(self, df: pd.DataFrame, allow_fixture: bool = False) -> bool:
        validate_fundamentals_df(df, allow_fixture=allow_fixture)
        return True

    def normalize(self, df: pd.DataFrame, allow_fixture: bool = False) -> pd.DataFrame:
        """
        Validates, normalizes, and attaches row-level provenance and SHA-256 checksums.
        Strictly preserves missing values as NaN (no imputation).
        """
        prepped = df.copy()
        for src_col, dst_col in PHASE3_COLUMN_ALIASES.items():
            if src_col in prepped.columns and dst_col not in prepped.columns:
                prepped[dst_col] = prepped[src_col]
        if "symbol" not in prepped.columns and "ticker" in prepped.columns:
            prepped["symbol"] = prepped["ticker"].astype(str).apply(
                lambda t: t if t.endswith(".NS") else f"{t}.NS"
            )

        validated = validate_fundamentals_df(prepped, allow_fixture=allow_fixture)
        ingested_at = datetime.now(timezone.utc).replace(tzinfo=None)

        out = validated.copy()
        for col in NUMERIC_FUNDAMENTAL_COLS:
            if col in out.columns:
                out[col] = pd.to_numeric(out[col], errors="coerce")
            else:
                out[col] = pd.Series([float("nan")] * len(out), dtype="float64")

        if "is_revised" in out.columns:
            out["is_revised"] = out["is_revised"].fillna(False).astype(bool)
        else:
            out["is_revised"] = False

        out["ingestion_timestamp"] = ingested_at
        out["company_id"] = out["symbol"].apply(lambda s: f"CMP_{str(s).split('.')[0]}")
        out["obs_id"] = out["symbol"].astype(str) + "_" + out["fiscal_period"].astype(str) + "_" + pd.to_datetime(out["publication_date"]).dt.strftime("%Y%m%d")

        if "source_reference" not in out.columns:
            out["source_reference"] = out["source_doc"]
        if "authenticity_status" not in out.columns:
            out["authenticity_status"] = AUTHENTICITY_VERIFIED_GENUINE

        checksum = compute_dataframe_checksum(
            out[["symbol", "fiscal_period", "reporting_period_end", "publication_date", "source", "source_doc"]]
        )
        out["data_checksum"] = checksum

        ordered_cols = [
            "obs_id",
            "company_id",
            "symbol",
            "fiscal_period",
            "reporting_period_end",
            "publication_date",
            "effective_date",
            "ingestion_timestamp",
            *NUMERIC_FUNDAMENTAL_COLS,
            "source",
            "source_doc",
            "source_reference",
            "data_checksum",
            "authenticity_status",
            "is_revised",
        ]
        for meta_col in OPTIONAL_PROVENANCE_META_COLS:
            if meta_col in out.columns:
                if meta_col == "publication_timestamp":
                    out[meta_col] = pd.to_datetime(out[meta_col], errors="coerce")
                elif meta_col == "retrieval_date":
                    out[meta_col] = pd.to_datetime(out[meta_col], errors="coerce").dt.date
                ordered_cols.append(meta_col)
        return out[ordered_cols]

    def metadata(self) -> Dict[str, Any]:
        return {
            "provider_name": "CSVDataProvider",
            "type": "local_csv_fundamentals",
            "data_dir": str(self.data_dir),
            "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
        }
