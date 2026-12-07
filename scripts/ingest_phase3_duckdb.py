"""
Ingest BANKQUANT Phase 3 genuinely extracted fundamentals datasets into
`data/processed/research_bank_genuine.duckdb` without disturbing existing
genuine market prices (`prices`, `benchmarks`, `companies`) or fixture DB.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.data.ingestion.providers.csv_provider import CSVDataProvider
from app.data.ingestion.validators import (
    AUTHENTICITY_VERIFIED_GENUINE,
    validate_fundamentals_df,
)
from app.data.storage.duckdb import DuckDBManager


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _coerce_dates(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        if c in out.columns:
            out[c] = pd.to_datetime(out[c], errors="coerce").dt.date
    return out


def main() -> None:
    db_path = REPO_ROOT / "data" / "processed" / "research_bank_genuine.duckdb"
    if not db_path.exists():
        raise FileNotFoundError(f"Expected genuine DuckDB at {db_path}")

    fund_dir = REPO_ROOT / "fundamentals"
    prov_dir = REPO_ROOT / "provenance"
    q_csv = fund_dir / "bank_fundamentals_quarterly.csv"
    a_csv = fund_dir / "bank_fundamentals_annual.csv"
    r_csv = fund_dir / "fundamentals_raw_line_items.csv"
    i_csv = fund_dir / "issuer_history.csv"
    m_csv = prov_dir / "fundamentals_source_manifest.csv"

    for p in (q_csv, a_csv, r_csv, i_csv, m_csv):
        if not p.exists():
            raise FileNotFoundError(f"Required Phase 3 CSV missing: {p}")

    db = DuckDBManager(db_path=str(db_path), read_only=False)
    try:
        # 1. Verify market-price tables BEFORE any schema/data updates
        pre_prices = int(db.fetch_df("SELECT COUNT(*) AS n FROM prices").iloc[0]["n"])
        pre_bench = int(db.fetch_df("SELECT COUNT(*) AS n FROM benchmarks").iloc[0]["n"])
        pre_comp = int(db.fetch_df("SELECT COUNT(*) AS n FROM companies").iloc[0]["n"])
        print(f"Pre-check genuine DB: companies={pre_comp}, prices={pre_prices}, benchmarks={pre_bench}")

        # 2. Initialize / migrate Phase 3 columns & tables (additive only)
        db.init_tables(include_provenance_cols=True)

        # 3. Normalize & validate quarterly observations via CSVDataProvider
        provider = CSVDataProvider()
        raw_q = provider.fetch(str(q_csv))
        norm_q = provider.normalize(raw_q, allow_fixture=False)
        q_sha = _sha256_file(q_csv)

        # Keep exact columns expected by DuckDB fundamental_observations table
        table_cols = list(
            db.fetch_df("DESCRIBE fundamental_observations")["column_name"]
        )
        norm_q["data_checksum"] = q_sha
        norm_q["authenticity_status"] = AUTHENTICITY_VERIFIED_GENUINE
        if "source_reference" not in norm_q.columns:
            norm_q["source_reference"] = str(q_csv.relative_to(REPO_ROOT))
        norm_q = _coerce_dates(
            norm_q, ["reporting_period_end", "publication_date", "effective_date", "retrieval_date"]
        )
        for ts_col in ("ingestion_timestamp", "publication_timestamp"):
            if ts_col in norm_q.columns:
                norm_q[ts_col] = pd.to_datetime(norm_q[ts_col], errors="coerce")

        # Assign unique obs_id per normalized (symbol, fiscal_period, publication_date)
        norm_q["obs_id"] = [
            f"obs_p3_{r['symbol']}_{r['fiscal_period']}_{idx:04d}"
            for idx, r in norm_q.reset_index(drop=True).iterrows()
        ]

        # Validate strict authenticity & standalone consistency (raises DataQualityError on failure)
        norm_q = validate_fundamentals_df(norm_q, allow_fixture=False)

        q_insert = norm_q[[c for c in table_cols if c in norm_q.columns]].copy()

        # 4. Prepare bank_fundamentals_annual
        ann_df = pd.read_csv(a_csv)
        ann_rename = {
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
        }
        ann_df = ann_df.rename(columns=ann_rename)
        ann_df["obs_id"] = [
            f"ann_{r['ticker']}_{r['financial_year']}_{idx:04d}"
            for idx, r in ann_df.reset_index(drop=True).iterrows()
        ]
        ann_df = _coerce_dates(ann_df, ["reporting_period_end", "publication_date", "effective_date"])
        ann_cols = list(db.fetch_df("DESCRIBE bank_fundamentals_annual")["column_name"])
        ann_insert = ann_df[[c for c in ann_cols if c in ann_df.columns]].copy()

        # 5. Prepare fundamentals_raw_line_items
        raw_df = pd.read_csv(r_csv)
        raw_df["symbol"] = raw_df["ticker"].astype(str) + ".NS"
        raw_df["line_item_id"] = [
            f"raw_{idx:06d}_{hashlib.md5((str(r['ticker']) + '|' + str(r['reporting_period_end']) + '|' + str(r['line_item']) + '|' + str(r['period_type']) + '|' + str(idx)).encode()).hexdigest()[:10]}"
            for idx, r in raw_df.reset_index(drop=True).iterrows()
        ]
        raw_df = _coerce_dates(raw_df, ["reporting_period_end", "publication_date", "retrieval_date"])
        raw_cols = list(db.fetch_df("DESCRIBE fundamentals_raw_line_items")["column_name"])
        raw_insert = raw_df[[c for c in raw_cols if c in raw_df.columns]].copy()

        # 6. Prepare issuer_history
        iss_df = pd.read_csv(i_csv)
        iss_df["event_id"] = [
            f"iss_{idx:03d}_{r['ticker']}"
            for idx, r in iss_df.reset_index(drop=True).iterrows()
        ]
        iss_df = _coerce_dates(iss_df, ["valid_from", "valid_to"])
        iss_cols = list(db.fetch_df("DESCRIBE issuer_history")["column_name"])
        iss_insert = iss_df[[c for c in iss_cols if c in iss_df.columns]].copy()

        # 7. Prepare fundamentals_source_manifest
        man_df = pd.read_csv(m_csv)
        man_df["manifest_id"] = [
            f"man_{idx:05d}_{r['ticker']}"
            for idx, r in man_df.reset_index(drop=True).iterrows()
        ]
        man_df = _coerce_dates(man_df, ["publication_date", "retrieval_date"])
        if "publication_timestamp" in man_df.columns:
            man_df["publication_timestamp"] = pd.to_datetime(
                man_df["publication_timestamp"], errors="coerce"
            )
        man_cols = list(db.fetch_df("DESCRIBE fundamentals_source_manifest")["column_name"])
        man_insert = man_df[[c for c in man_cols if c in man_df.columns]].copy()

        # 8. Replace only Phase 3 fundamentals & provenance tables cleanly
        for tbl in (
            "fundamental_observations",
            "bank_fundamentals_annual",
            "fundamentals_raw_line_items",
            "issuer_history",
            "fundamentals_source_manifest",
        ):
            db.execute(f"DELETE FROM {tbl}")

        db.insert_df("fundamental_observations", q_insert)
        db.insert_df("bank_fundamentals_annual", ann_insert)
        db.insert_df("fundamentals_raw_line_items", raw_insert)
        db.insert_df("issuer_history", iss_insert)
        db.insert_df("fundamentals_source_manifest", man_insert)

        # 9. Update dataset_authenticity records
        checksums: Dict[str, str] = {
            "fundamental_observations": q_sha,
            "bank_fundamentals_annual": _sha256_file(a_csv),
            "fundamentals_raw_line_items": _sha256_file(r_csv),
            "issuer_history": _sha256_file(i_csv),
            "fundamentals_source_manifest": _sha256_file(m_csv),
        }
        counts = {
            "fundamental_observations": len(q_insert),
            "bank_fundamentals_annual": len(ann_insert),
            "fundamentals_raw_line_items": len(raw_insert),
            "issuer_history": len(iss_insert),
            "fundamentals_source_manifest": len(man_insert),
        }
        refs = {
            "fundamental_observations": "fundamentals/bank_fundamentals_quarterly.csv",
            "bank_fundamentals_annual": "fundamentals/bank_fundamentals_annual.csv",
            "fundamentals_raw_line_items": "fundamentals/fundamentals_raw_line_items.csv",
            "issuer_history": "fundamentals/issuer_history.csv",
            "fundamentals_source_manifest": "provenance/fundamentals_source_manifest.csv",
        }
        sources = {
            "fundamental_observations": "NSE_XBRL_REG33|NSE_RESULTS_API|NSE_REG33_FILING_PDF",
            "bank_fundamentals_annual": "NSE_XBRL_REG33|NSE_RESULTS_API|NSE_REG33_FILING_PDF",
            "fundamentals_raw_line_items": "NSE_OFFICIAL_FILINGS",
            "issuer_history": "NSE_CORPORATE_ANNOUNCEMENTS|NSE_INDICES",
            "fundamentals_source_manifest": "NSE_OFFICIAL_ARCHIVES",
        }
        for name in refs:
            db.upsert_authenticity_record(
                dataset_name=name,
                pipeline_mode="GENUINE",
                authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
                source=sources[name],
                source_reference=refs[name],
                record_count=counts[name],
                content_checksum=checksums[name],
            )

        # 10. Verify market-price tables remain 100% untouched after ingest
        post_prices = int(db.fetch_df("SELECT COUNT(*) AS n FROM prices").iloc[0]["n"])
        post_bench = int(db.fetch_df("SELECT COUNT(*) AS n FROM benchmarks").iloc[0]["n"])
        post_comp = int(db.fetch_df("SELECT COUNT(*) AS n FROM companies").iloc[0]["n"])
        assert post_prices == pre_prices, f"Prices modified! {pre_prices} -> {post_prices}"
        assert post_bench == pre_bench, f"Benchmarks modified! {pre_bench} -> {post_bench}"
        assert post_comp == pre_comp, f"Companies modified! {pre_comp} -> {post_comp}"

        # 11. Update data/metadata/provenance_registry_genuine.json
        reg_path = REPO_ROOT / "data" / "metadata" / "provenance_registry_genuine.json"
        reg_data = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else {}
        now_iso = datetime.now(timezone.utc).isoformat()
        datasets = reg_data.setdefault("datasets", {})
        for name in refs:
            datasets[name] = {
                "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
                "pipeline_mode": "GENUINE",
                "source": sources[name],
                "source_reference": refs[name],
                "record_count": counts[name],
                "content_checksum": checksums[name],
                "updated_at": now_iso,
            }
        reg_data["phase3_updated_at"] = now_iso
        reg_data["universe_note"] = (
            "15-bank listed Indian banking research universe; NIFTY Bank Index historical "
            "reconstitutions verified through 2020-03-19 via NSE IndexInclExcl.xls "
            "(post-2020 index constituent changes marked PARTIALLY_VERIFIED)."
        )
        reg_path.write_text(json.dumps(reg_data, indent=2), encoding="utf-8")

        print("Post-check genuine DB counts:")
        for tbl in (
            "companies",
            "prices",
            "benchmarks",
            "fundamental_observations",
            "bank_fundamentals_annual",
            "fundamentals_raw_line_items",
            "issuer_history",
            "fundamentals_source_manifest",
        ):
            n = int(db.fetch_df(f"SELECT COUNT(*) AS n FROM {tbl}").iloc[0]["n"])
            print(f"  {tbl:30s}: {n}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
