import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.logging import logger
from app.data.ingestion.genuine_pipeline import (
    ingest_genuine_fundamentals_csv,
    ingest_genuine_market_data,
)


def main():
    parser = argparse.ArgumentParser(
        description="BANKQUANT Genuine Data Ingestion CLI (strictly isolated from fixture database)."
    )
    parser.add_argument(
        "--symbols",
        type=str,
        default="HDFCBANK.NS,ICICIBANK.NS,SBIN.NS,AXISBANK.NS,KOTAKBANK.NS,INDUSINDBK.NS,BANKBARODA.NS,PNB.NS,FEDERALBNK.NS,IDFCFIRSTB.NS,AUBANK.NS,BANDHANBNK.NS,YESBANK.NS,RBLBANK.NS,CANBK.NS",
        help="Comma-separated NSE bank symbols to fetch via Yahoo Finance.",
    )
    parser.add_argument(
        "--benchmarks",
        type=str,
        default="^NSEBANK",
        help="Comma-separated benchmark tickers to fetch via Yahoo Finance.",
    )
    parser.add_argument("--start-date", type=str, default="1995-01-01", help="Start date (YYYY-MM-DD).")
    parser.add_argument("--end-date", type=str, default="2026-12-06", help="End date (YYYY-MM-DD).")
    parser.add_argument(
        "--fundamentals-csv",
        type=str,
        default=None,
        help="Optional path to validated genuine quarterly fundamentals CSV.",
    )
    parser.add_argument(
        "--skip-market",
        action="store_true",
        help="Skip Yahoo Finance market ingestion and ingest only --fundamentals-csv.",
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default=None,
        help="Optional target genuine DuckDB path (defaults to config genuine_database_path).",
    )
    args = parser.parse_args()

    symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
    benchmarks = [b.strip() for b in args.benchmarks.split(",") if b.strip()]

    output = {}
    if not args.skip_market:
        logger.info("Starting BANKQUANT Genuine Market Ingestion Pipeline...")
        output["market_ingestion"] = ingest_genuine_market_data(
            symbols=symbols,
            benchmarks=benchmarks,
            start_date=args.start_date,
            end_date=args.end_date,
            db_path=args.db_path,
        )

    if args.fundamentals_csv:
        logger.info("Starting BANKQUANT Genuine Fundamentals CSV Ingestion...")
        output["fundamentals_ingestion"] = ingest_genuine_fundamentals_csv(
            csv_path=args.fundamentals_csv,
            db_path=args.db_path,
        )

    print(json.dumps(output, indent=2, default=str))


if __name__ == "__main__":
    main()
