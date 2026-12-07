import duckdb
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any
import pandas as pd
from app.core.logging import logger
from app.core.exceptions import ResearchPlatformError

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


class DuckDBManager:
    """Manages DuckDB connection, schemas, and thread-safe analytical data operations."""
    
    def __init__(self, db_path: str = "data/processed/research_bank.duckdb", read_only: bool = False):
        p = Path(db_path)
        if not p.is_absolute() and not p.exists():
            candidate = _REPO_ROOT / p
            if candidate.exists() or candidate.parent.exists():
                p = candidate
        self.db_path = p
        self.read_only = read_only
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[duckdb.DuckDBPyConnection] = None
        self._lock = threading.RLock()

    def get_connection(self) -> duckdb.DuckDBPyConnection:
        with self._lock:
            if self._conn is None:
                self._conn = duckdb.connect(str(self.db_path), read_only=self.read_only and self.db_path.exists())
            return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def init_tables(self, include_provenance_cols: bool = False) -> None:
        """
        Initializes canonical relational database tables.
        When include_provenance_cols=True (used for genuine DBs), includes row-level
        source provenance, checksum, and authenticity status columns plus dataset_authenticity table.
        """
        with self._lock:
            conn = self.get_connection()
            logger.info(f"Initializing DuckDB relational schemas ({self.db_path.name})...")

            prov_cols_sql = (
                """,
                source VARCHAR,
                source_reference VARCHAR,
                data_checksum VARCHAR,
                authenticity_status VARCHAR"""
                if include_provenance_cols
                else ""
            )

            # 1. Company Master Table
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS companies (
                    company_id VARCHAR PRIMARY KEY,
                    symbol VARCHAR UNIQUE NOT NULL,
                    isin VARCHAR UNIQUE,
                    company_name VARCHAR NOT NULL,
                    sector VARCHAR DEFAULT 'Financial Services',
                    industry VARCHAR DEFAULT 'Banking',
                    active_from DATE NOT NULL,
                    active_to DATE
                    {prov_cols_sql}
                );
            """)

            # 2. Constituent History Table (Point-In-Time)
            const_prov_sql = ",\n                    authenticity_status VARCHAR" if include_provenance_cols else ""
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS constituent_history (
                    membership_id VARCHAR PRIMARY KEY,
                    symbol VARCHAR NOT NULL,
                    company_name VARCHAR NOT NULL,
                    index_name VARCHAR DEFAULT 'NIFTY BANK',
                    effective_from DATE NOT NULL,
                    effective_to DATE,
                    inclusion_date DATE NOT NULL,
                    exclusion_date DATE,
                    source VARCHAR NOT NULL,
                    source_reference VARCHAR
                    {const_prov_sql}
                );
            """)

            # 3. Stock Price Time Series
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS prices (
                    price_id VARCHAR PRIMARY KEY,
                    symbol VARCHAR NOT NULL,
                    trade_date DATE NOT NULL,
                    open_price DOUBLE,
                    high_price DOUBLE,
                    low_price DOUBLE,
                    close_price DOUBLE NOT NULL,
                    adj_close_price DOUBLE NOT NULL,
                    volume BIGINT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    {prov_cols_sql},
                    UNIQUE(symbol, trade_date)
                );
            """)

            # 4. Benchmark Price Time Series
            bm_prov_sql = (
                """,
                source VARCHAR,
                source_reference VARCHAR,
                data_checksum VARCHAR,
                authenticity_status VARCHAR,
                ingestion_timestamp TIMESTAMP"""
                if include_provenance_cols
                else ""
            )
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS benchmarks (
                    benchmark_id VARCHAR PRIMARY KEY,
                    benchmark_symbol VARCHAR NOT NULL,
                    trade_date DATE NOT NULL,
                    close_price DOUBLE NOT NULL,
                    adj_close_price DOUBLE NOT NULL
                    {bm_prov_sql},
                    UNIQUE(benchmark_symbol, trade_date)
                );
            """)

            # 5. Raw Fundamental Observations
            fund_prov_sql = (
                """,
                source_reference VARCHAR,
                data_checksum VARCHAR,
                authenticity_status VARCHAR,
                bank_name VARCHAR,
                financial_year VARCHAR,
                quarter VARCHAR,
                publication_timestamp TIMESTAMP,
                reporting_basis VARCHAR,
                source_url VARCHAR,
                page_number_or_table_reference VARCHAR,
                retrieval_date DATE,
                verification_status VARCHAR,
                total_income DOUBLE,
                interest_income DOUBLE,
                interest_expense DOUBLE,
                operating_profit DOUBLE,
                provisions_and_contingencies DOUBLE,
                profit_before_tax DOUBLE,
                profit_after_tax DOUBLE,
                cet1_ratio DOUBLE,
                dividend_per_share DOUBLE,
                original_units VARCHAR,
                unit_conversion_notes VARCHAR,
                reported_vs_calculated_notes VARCHAR,
                period_derivation_notes VARCHAR"""
                if include_provenance_cols
                else ""
            )
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS fundamental_observations (
                    obs_id VARCHAR PRIMARY KEY,
                    company_id VARCHAR NOT NULL,
                    symbol VARCHAR NOT NULL,
                    fiscal_period VARCHAR NOT NULL,
                    reporting_period_end DATE NOT NULL,
                    publication_date DATE NOT NULL,
                    effective_date DATE NOT NULL,
                    ingestion_timestamp TIMESTAMP NOT NULL,
                    roa DOUBLE,
                    roe DOUBLE,
                    nim DOUBLE,
                    net_interest_income DOUBLE,
                    gross_npa DOUBLE,
                    net_npa DOUBLE,
                    gnpa_ratio DOUBLE,
                    nnpa_ratio DOUBLE,
                    provision_coverage_ratio DOUBLE,
                    crar DOUBLE,
                    tier1_ratio DOUBLE,
                    casa_ratio DOUBLE,
                    credit_deposit_ratio DOUBLE,
                    eps DOUBLE,
                    book_value_per_share DOUBLE,
                    cost_to_income_ratio DOUBLE,
                    total_assets DOUBLE,
                    advances DOUBLE,
                    deposits DOUBLE,
                    source VARCHAR NOT NULL,
                    source_doc VARCHAR,
                    is_revised BOOLEAN DEFAULT FALSE
                    {fund_prov_sql},
                    UNIQUE(symbol, fiscal_period, publication_date)
                );
            """)

            if include_provenance_cols:
                extra_fund_cols = [
                    ("bank_name", "VARCHAR"),
                    ("financial_year", "VARCHAR"),
                    ("quarter", "VARCHAR"),
                    ("publication_timestamp", "TIMESTAMP"),
                    ("reporting_basis", "VARCHAR"),
                    ("source_url", "VARCHAR"),
                    ("page_number_or_table_reference", "VARCHAR"),
                    ("retrieval_date", "DATE"),
                    ("verification_status", "VARCHAR"),
                    ("total_income", "DOUBLE"),
                    ("interest_income", "DOUBLE"),
                    ("interest_expense", "DOUBLE"),
                    ("operating_profit", "DOUBLE"),
                    ("provisions_and_contingencies", "DOUBLE"),
                    ("profit_before_tax", "DOUBLE"),
                    ("profit_after_tax", "DOUBLE"),
                    ("cet1_ratio", "DOUBLE"),
                    ("dividend_per_share", "DOUBLE"),
                    ("original_units", "VARCHAR"),
                    ("unit_conversion_notes", "VARCHAR"),
                    ("reported_vs_calculated_notes", "VARCHAR"),
                    ("period_derivation_notes", "VARCHAR"),
                ]
                for col_name, col_type in extra_fund_cols:
                    conn.execute(f"ALTER TABLE fundamental_observations ADD COLUMN IF NOT EXISTS {col_name} {col_type};")

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS fundamentals_raw_line_items (
                        line_item_id VARCHAR PRIMARY KEY,
                        ticker VARCHAR NOT NULL,
                        symbol VARCHAR NOT NULL,
                        reporting_period_end DATE NOT NULL,
                        financial_year VARCHAR NOT NULL,
                        quarter VARCHAR NOT NULL,
                        line_item VARCHAR NOT NULL,
                        reported_value DOUBLE,
                        reported_unit VARCHAR,
                        reporting_basis VARCHAR NOT NULL,
                        period_type VARCHAR NOT NULL,
                        source_document VARCHAR,
                        source_url VARCHAR,
                        page_number VARCHAR,
                        publication_date DATE,
                        retrieval_date DATE,
                        verification_status VARCHAR
                    );
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS bank_fundamentals_annual (
                        obs_id VARCHAR PRIMARY KEY,
                        ticker VARCHAR NOT NULL,
                        symbol VARCHAR NOT NULL,
                        bank_name VARCHAR,
                        financial_year VARCHAR NOT NULL,
                        reporting_period_end DATE NOT NULL,
                        publication_date DATE,
                        effective_date DATE,
                        reporting_basis VARCHAR NOT NULL,
                        total_assets DOUBLE,
                        total_income DOUBLE,
                        interest_income DOUBLE,
                        interest_expense DOUBLE,
                        net_interest_income DOUBLE,
                        operating_profit DOUBLE,
                        provisions_and_contingencies DOUBLE,
                        profit_before_tax DOUBLE,
                        profit_after_tax DOUBLE,
                        roa DOUBLE,
                        roe DOUBLE,
                        nim DOUBLE,
                        gross_npa DOUBLE,
                        net_npa DOUBLE,
                        gnpa_ratio DOUBLE,
                        nnpa_ratio DOUBLE,
                        provision_coverage_ratio DOUBLE,
                        crar DOUBLE,
                        tier1_ratio DOUBLE,
                        cet1_ratio DOUBLE,
                        total_deposits DOUBLE,
                        total_advances DOUBLE,
                        casa_ratio DOUBLE,
                        cost_to_income_ratio DOUBLE,
                        credit_deposit_ratio DOUBLE,
                        eps DOUBLE,
                        book_value_per_share DOUBLE,
                        dividend_per_share DOUBLE,
                        source VARCHAR NOT NULL,
                        source_url VARCHAR,
                        source_document VARCHAR,
                        verification_status VARCHAR
                    );
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS issuer_history (
                        event_id VARCHAR PRIMARY KEY,
                        ticker VARCHAR NOT NULL,
                        issuer_name VARCHAR NOT NULL,
                        valid_from DATE NOT NULL,
                        valid_to DATE,
                        corporate_event VARCHAR NOT NULL,
                        source_document VARCHAR,
                        source_url VARCHAR,
                        verification_status VARCHAR
                    );
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS fundamentals_source_manifest (
                        manifest_id VARCHAR PRIMARY KEY,
                        ticker VARCHAR NOT NULL,
                        document_title VARCHAR NOT NULL,
                        source_url VARCHAR NOT NULL,
                        publication_date DATE,
                        publication_timestamp TIMESTAMP,
                        reporting_period VARCHAR NOT NULL,
                        document_type VARCHAR NOT NULL,
                        retrieval_date DATE NOT NULL,
                        page_number_or_table_reference VARCHAR,
                        local_file_path VARCHAR,
                        sha256_checksum VARCHAR,
                        verification_status VARCHAR NOT NULL
                    );
                """)

            # 6. Research Panel Observations
            res_prov_sql = (
                """,
                source VARCHAR,
                data_checksum VARCHAR,
                authenticity_status VARCHAR"""
                if include_provenance_cols
                else ""
            )
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS research_observations (
                    observation_id VARCHAR PRIMARY KEY,
                    company_id VARCHAR NOT NULL,
                    symbol VARCHAR NOT NULL,
                    as_of_date DATE NOT NULL,
                    reporting_period VARCHAR NOT NULL,
                    roa DOUBLE,
                    roe DOUBLE,
                    nim DOUBLE,
                    gnpa_ratio DOUBLE,
                    nnpa_ratio DOUBLE,
                    provision_coverage_ratio DOUBLE,
                    crar DOUBLE,
                    casa_ratio DOUBLE,
                    cost_to_income_ratio DOUBLE,
                    eps_growth_yoy DOUBLE,
                    loan_growth_yoy DOUBLE,
                    deposit_growth_yoy DOUBLE,
                    pb_ratio DOUBLE,
                    pe_ratio DOUBLE,
                    composite_f_score DOUBLE,
                    market_cap DOUBLE,
                    beta_12m DOUBLE,
                    volatility_12m DOUBLE,
                    prior_12m_return DOUBLE,
                    future_3m_return DOUBLE,
                    future_6m_return DOUBLE,
                    future_12m_return DOUBLE,
                    benchmark_3m_return DOUBLE,
                    benchmark_6m_return DOUBLE,
                    benchmark_12m_return DOUBLE,
                    excess_3m_return DOUBLE,
                    excess_6m_return DOUBLE,
                    excess_12m_return DOUBLE,
                    constituent_status BOOLEAN NOT NULL,
                    data_quality_flag VARCHAR DEFAULT 'CLEAN',
                    provenance_id VARCHAR NOT NULL
                    {res_prov_sql}
                );
            """)

            # 7. Experiment Registry Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS experiments (
                    experiment_id VARCHAR PRIMARY KEY,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    git_commit VARCHAR,
                    config_hash VARCHAR NOT NULL,
                    model_spec VARCHAR NOT NULL,
                    sample_start DATE NOT NULL,
                    sample_end DATE NOT NULL,
                    dependent_variable VARCHAR NOT NULL,
                    predictors_json TEXT NOT NULL,
                    results_summary_json TEXT NOT NULL
                );
            """)

            # 8. Dataset Authenticity Registry Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS dataset_authenticity (
                    dataset_name VARCHAR PRIMARY KEY,
                    pipeline_mode VARCHAR NOT NULL,
                    authenticity_status VARCHAR NOT NULL,
                    source VARCHAR NOT NULL,
                    source_reference VARCHAR,
                    record_count BIGINT NOT NULL,
                    content_checksum VARCHAR NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            logger.info("DuckDB relational schemas successfully initialized.")

    def execute(self, query: str, params: Optional[list] = None) -> Any:
        with self._lock:
            conn = self.get_connection()
            if params:
                return conn.execute(query, params)
            return conn.execute(query)

    def fetch_df(self, query: str, params: Optional[list] = None) -> pd.DataFrame:
        with self._lock:
            conn = self.get_connection()
            if params:
                return conn.execute(query, params).fetchdf()
            return conn.execute(query).fetchdf()

    def insert_df(self, table_name: str, df: pd.DataFrame) -> None:
        if df.empty:
            return
        with self._lock:
            conn = self.get_connection()
            conn.register("temp_df", df)
            cols = ", ".join([f'"{c}"' for c in df.columns])
            try:
                conn.execute(f"INSERT INTO {table_name} ({cols}) SELECT {cols} FROM temp_df ON CONFLICT DO NOTHING")
            except Exception:
                conn.execute(f"INSERT INTO {table_name} ({cols}) SELECT {cols} FROM temp_df")
            finally:
                conn.unregister("temp_df")

    def upsert_authenticity_record(
        self,
        dataset_name: str,
        pipeline_mode: str,
        authenticity_status: str,
        source: str,
        source_reference: str,
        record_count: int,
        content_checksum: str,
    ) -> None:
        with self._lock:
            conn = self.get_connection()
            now_ts = datetime.now(timezone.utc).replace(tzinfo=None)
            conn.execute(
                """
                INSERT INTO dataset_authenticity
                    (dataset_name, pipeline_mode, authenticity_status, source, source_reference, record_count, content_checksum, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (dataset_name) DO UPDATE SET
                    pipeline_mode = EXCLUDED.pipeline_mode,
                    authenticity_status = EXCLUDED.authenticity_status,
                    source = EXCLUDED.source,
                    source_reference = EXCLUDED.source_reference,
                    record_count = EXCLUDED.record_count,
                    content_checksum = EXCLUDED.content_checksum,
                    updated_at = EXCLUDED.updated_at
                """,
                [dataset_name, pipeline_mode, authenticity_status, source, source_reference, record_count, content_checksum, now_ts],
            )
