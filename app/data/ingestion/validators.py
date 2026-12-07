import hashlib
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import pandas as pd

from app.core.exceptions import AuthenticityViolationError, DataQualityError
from app.fundamentals.indian_fy import validate_indian_fy_label

# Canonical Dataset Authenticity Classifications
AUTHENTICITY_VERIFIED_GENUINE = "VERIFIED_GENUINE"
AUTHENTICITY_PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
AUTHENTICITY_SIMULATED_FIXTURE = "SIMULATED_FIXTURE"
AUTHENTICITY_UNKNOWN = "UNKNOWN"

VALID_AUTHENTICITY_LABELS = {
    AUTHENTICITY_VERIFIED_GENUINE,
    AUTHENTICITY_PARTIALLY_VERIFIED,
    AUTHENTICITY_SIMULATED_FIXTURE,
    AUTHENTICITY_UNKNOWN,
}

# Verified NSE Listing / IPO Dates for NIFTY Bank Universe
STOCK_LISTING_DATES: Dict[str, date] = {
    "HDFCBANK.NS": date(1995, 11, 8),
    "ICICIBANK.NS": date(1997, 9, 17),
    "SBIN.NS": date(1995, 3, 1),
    "AXISBANK.NS": date(1998, 11, 16),
    "KOTAKBANK.NS": date(1995, 12, 20),
    "INDUSINDBK.NS": date(1998, 1, 28),
    "BANKBARODA.NS": date(1997, 2, 19),
    "PNB.NS": date(2002, 4, 24),
    "FEDERALBNK.NS": date(1995, 2, 1),
    "YESBANK.NS": date(2005, 7, 12),
    "IDFCFIRSTB.NS": date(2015, 11, 6),
    "RBLBANK.NS": date(2016, 8, 31),
    "AUBANK.NS": date(2017, 7, 10),
    "BANDHANBNK.NS": date(2018, 3, 27),
    "CANBK.NS": date(2002, 12, 23),
}

# Fixed Annual NSE Equity Market Holidays (MM-DD)
FIXED_NSE_HOLIDAYS_MMDD = {"01-26", "05-01", "08-15", "10-02", "12-25"}

_FIXTURE_SOURCE_MARKERS = {"FIXTURE", "SIMULATED", "SYNTHETIC", "MOCK"}


def is_fixture_source(source: Optional[str]) -> bool:
    if not source:
        return False
    upper = str(source).upper()
    return any(marker in upper for marker in _FIXTURE_SOURCE_MARKERS)


def compute_dataframe_checksum(df: pd.DataFrame) -> str:
    """Computes deterministic SHA-256 checksum over DataFrame contents."""
    if df.empty:
        return hashlib.sha256(b"EMPTY_DF").hexdigest()
    ordered = df.sort_index(axis=1).copy()
    csv_bytes = ordered.to_csv(index=False).encode("utf-8")
    return hashlib.sha256(csv_bytes).hexdigest()


def enforce_mode_separation(mode: str, db_path: str | Path) -> Path:
    """
    Guarantees physical separation between fixture and genuine DuckDB databases.
    Raises AuthenticityViolationError if fixture mode targets a genuine DB or vice versa.
    """
    norm_mode = mode.strip().lower()
    if norm_mode not in {"fixture", "genuine"}:
        raise ValueError(f"Unsupported pipeline mode '{mode}'. Expected 'fixture' or 'genuine'.")

    p = Path(db_path)
    name_lower = p.name.lower()

    if norm_mode == "genuine" and name_lower == "research_bank.duckdb":
        raise AuthenticityViolationError(
            "Genuine pipeline mode cannot write to the fixture database 'research_bank.duckdb'. "
            "Use 'research_bank_genuine.duckdb'."
        )
    if norm_mode == "fixture" and "genuine" in name_lower:
        raise AuthenticityViolationError(
            "Fixture pipeline mode cannot write to a genuine database path."
        )
    return p


def _check_non_trading_dates(dates: pd.Series) -> pd.Series:
    """Returns boolean mask of dates that fall on weekends or fixed NSE holidays or future dates."""
    dt = pd.to_datetime(dates)
    today = pd.Timestamp(date.today())
    mmdd = dt.dt.strftime("%m-%d")
    is_weekend = dt.dt.dayofweek >= 5
    is_fixed_holiday = mmdd.isin(FIXED_NSE_HOLIDAYS_MMDD)
    is_future = dt > today
    return is_weekend | is_fixed_holiday | is_future


def validate_stock_prices_df(
    df: pd.DataFrame,
    allow_fixture: bool = False,
) -> Tuple[pd.DataFrame, List[str]]:
    """
    Validates stock price observations and rejects fabricated, pre-IPO,
    non-trading-day, zero/negative price, or cross-mode contaminated records.
    """
    if df.empty:
        raise DataQualityError("Stock price DataFrame is empty.")

    required = {"symbol", "trade_date", "close_price", "adj_close_price"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        raise DataQualityError(f"Stock prices missing required columns: {sorted(missing_cols)}")

    out = df.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"]).dt.date
    rejected_reasons: List[str] = []

    # 1. Mode contamination guard
    if not allow_fixture:
        if "source" in out.columns and out["source"].apply(is_fixture_source).any():
            raise AuthenticityViolationError("Rejected simulated/fixture source rows in genuine stock price ingestion.")
        if "authenticity_status" in out.columns and (out["authenticity_status"] == AUTHENTICITY_SIMULATED_FIXTURE).any():
            raise AuthenticityViolationError("Rejected SIMULATED_FIXTURE rows in genuine stock price ingestion.")

    # 2. Positive price check
    invalid_price = (out["close_price"].isna()) | (out["adj_close_price"].isna()) | (out["close_price"] <= 0) | (out["adj_close_price"] <= 0)
    if invalid_price.any():
        n_bad = int(invalid_price.sum())
        rejected_reasons.append(f"Rejected {n_bad} non-positive or missing price rows.")
        out = out[~invalid_price]

    # 3. Non-trading-day / future-date check
    bad_dates = _check_non_trading_dates(out["trade_date"])
    if bad_dates.any():
        n_bad = int(bad_dates.sum())
        rejected_reasons.append(f"Rejected {n_bad} weekend, fixed NSE holiday, or future-dated rows.")
        out = out[~bad_dates]

    # 4. Pre-IPO check
    pre_ipo_mask = pd.Series(False, index=out.index)
    for sym, ipo_dt in STOCK_LISTING_DATES.items():
        sym_mask = (out["symbol"] == sym) & (out["trade_date"] < ipo_dt)
        if sym_mask.any():
            pre_ipo_mask = pre_ipo_mask | sym_mask
    if pre_ipo_mask.any():
        n_ipo = int(pre_ipo_mask.sum())
        rejected_reasons.append(f"Rejected {n_ipo} pre-IPO stock price rows.")
        out = out[~pre_ipo_mask]

    # 5. OHLC structural consistency check (within floating rounding tolerance)
    if {"open_price", "high_price", "low_price"}.issubset(out.columns):
        has_ohlc = out["open_price"].notna() & out["high_price"].notna() & out["low_price"].notna()
        bad_ohlc = has_ohlc & (
            (out["open_price"] <= 0)
            | (out["high_price"] <= 0)
            | (out["low_price"] <= 0)
            | (out["high_price"] + 1e-4 < out["low_price"])
            | (out["high_price"] + 1e-4 < out["close_price"])
            | (out["low_price"] - 1e-4 > out["close_price"])
        )
        if bad_ohlc.any():
            n_ohlc = int(bad_ohlc.sum())
            rejected_reasons.append(f"Rejected {n_ohlc} OHLC consistency violation rows.")
            out = out[~bad_ohlc]

    # 6. Zero-volume check for individual NSE stocks (only reject if volume <= 0)
    if "volume" in out.columns:
        zero_vol = out["volume"].notna() & (out["volume"] <= 0)
        if zero_vol.any():
            n_zv = int(zero_vol.sum())
            rejected_reasons.append(f"Rejected {n_zv} zero-volume non-trading rows.")
            out = out[~zero_vol]

    # 6. Deduplicate (symbol, trade_date)
    dups = out.duplicated(subset=["symbol", "trade_date"], keep="first")
    if dups.any():
        rejected_reasons.append(f"Dropped {int(dups.sum())} duplicate (symbol, trade_date) rows.")
        out = out[~dups]

    if out.empty:
        raise DataQualityError(f"All stock price rows were rejected during validation: {rejected_reasons}")

    return out.reset_index(drop=True), rejected_reasons


def validate_benchmark_prices_df(
    df: pd.DataFrame,
    allow_fixture: bool = False,
) -> Tuple[pd.DataFrame, List[str]]:
    """Validates benchmark index prices and rejects fabricated/holiday/future rows."""
    if df.empty:
        raise DataQualityError("Benchmark DataFrame is empty.")

    required = {"benchmark_symbol", "trade_date", "close_price", "adj_close_price"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        raise DataQualityError(f"Benchmark prices missing required columns: {sorted(missing_cols)}")

    out = df.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"]).dt.date
    rejected_reasons: List[str] = []

    if not allow_fixture:
        if "source" in out.columns and out["source"].apply(is_fixture_source).any():
            raise AuthenticityViolationError("Rejected simulated/fixture source rows in genuine benchmark ingestion.")
        if "authenticity_status" in out.columns and (out["authenticity_status"] == AUTHENTICITY_SIMULATED_FIXTURE).any():
            raise AuthenticityViolationError("Rejected SIMULATED_FIXTURE rows in genuine benchmark ingestion.")

    invalid_price = (out["close_price"].isna()) | (out["adj_close_price"].isna()) | (out["close_price"] <= 0) | (out["adj_close_price"] <= 0)
    if invalid_price.any():
        rejected_reasons.append(f"Rejected {int(invalid_price.sum())} invalid benchmark price rows.")
        out = out[~invalid_price]

    bad_dates = _check_non_trading_dates(out["trade_date"])
    if bad_dates.any():
        rejected_reasons.append(f"Rejected {int(bad_dates.sum())} non-trading/future benchmark rows.")
        out = out[~bad_dates]

    dups = out.duplicated(subset=["benchmark_symbol", "trade_date"], keep="first")
    if dups.any():
        rejected_reasons.append(f"Dropped {int(dups.sum())} duplicate benchmark rows.")
        out = out[~dups]

    if out.empty:
        raise DataQualityError(f"All benchmark rows were rejected during validation: {rejected_reasons}")

    return out.reset_index(drop=True), rejected_reasons


def validate_trading_calendar_against_exchange(
    stock_df: pd.DataFrame,
    benchmark_df: pd.DataFrame,
    min_stock_quorum: int = 3,
) -> Tuple[pd.DataFrame, List[str]]:
    """
    Corroborates stock trading dates against actual NSE exchange sessions rather than
    relying solely on a hardcoded holiday list:
    - Within the benchmark's active span [bm_min, bm_max], every stock trade_date must
      match a corroborated benchmark trading session (^NSEBANK).
    - Prior to bm_min (e.g. 1996-2007 before ^NSEBANK index history begins on Yahoo),
      a date must be corroborated by >= min_stock_quorum active NSE stocks trading
      with positive volume on that date.
    """
    if stock_df.empty or benchmark_df.empty:
        return stock_df, []

    out = stock_df.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"]).dt.date
    bm_dates = set(pd.to_datetime(benchmark_df["trade_date"]).dt.date)
    bm_min = min(bm_dates)
    bm_max = max(bm_dates)

    # Pre-benchmark quorum count per date
    date_counts = out.groupby("trade_date")["symbol"].nunique()
    quorum_dates = set(date_counts[date_counts >= min_stock_quorum].index)

    in_bm_span = (out["trade_date"] >= bm_min) & (out["trade_date"] <= bm_max)
    valid_in_span = out["trade_date"].isin(bm_dates)
    valid_pre_bm = (out["trade_date"] < bm_min) & out["trade_date"].isin(quorum_dates)
    # Any date > bm_max is uncorroborated by benchmark
    keep_mask = (in_bm_span & valid_in_span) | valid_pre_bm

    rejected_reasons: List[str] = []
    if not keep_mask.all():
        dropped = out.loc[~keep_mask, "trade_date"].nunique()
        n_rows = int((~keep_mask).sum())
        rejected_reasons.append(
            f"Rejected {n_rows} stock rows across {dropped} date(s) not corroborated by NSE exchange trading calendar (^NSEBANK / {min_stock_quorum}-stock quorum)."
        )
        out = out[keep_mask].reset_index(drop=True)

    return out, rejected_reasons


def validate_fundamentals_df(
    df: pd.DataFrame,
    allow_fixture: bool = False,
) -> pd.DataFrame:
    """
    Validates quarterly bank fundamentals CSV/DataFrame for genuine ingestion.
    Preserves missing numeric values as NaN (never fabricates or imputes defaults).
    """
    if df.empty:
        raise DataQualityError("Fundamentals DataFrame is empty.")

    required = {"symbol", "fiscal_period", "reporting_period_end", "publication_date", "source", "source_doc"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        raise DataQualityError(f"Fundamentals missing required provenance/temporal columns: {sorted(missing_cols)}")

    out = df.copy()
    out["reporting_period_end"] = pd.to_datetime(out["reporting_period_end"]).dt.date
    out["publication_date"] = pd.to_datetime(out["publication_date"]).dt.date

    if "effective_date" in out.columns and out["effective_date"].notna().all():
        out["effective_date"] = pd.to_datetime(out["effective_date"]).dt.date
    else:
        out["effective_date"] = out["publication_date"].apply(lambda d: d + timedelta(days=1))

    if not allow_fixture:
        if out["source"].isna().any() or (out["source"].astype(str).str.strip() == "").any():
            raise AuthenticityViolationError("All genuine fundamental rows must declare a non-empty 'source'.")
        if out["source_doc"].isna().any() or (out["source_doc"].astype(str).str.strip() == "").any():
            raise AuthenticityViolationError("All genuine fundamental rows must declare a non-empty 'source_doc'.")
        if out["source"].apply(is_fixture_source).any():
            raise AuthenticityViolationError("Rejected FIXTURE/SIMULATED fundamental rows in genuine pipeline.")
        if "authenticity_status" in out.columns and (out["authenticity_status"] == AUTHENTICITY_SIMULATED_FIXTURE).any():
            raise AuthenticityViolationError("Rejected SIMULATED_FIXTURE rows in genuine pipeline.")

    # Validate Indian FY quarter labels strictly
    bad_fy = ~out.apply(lambda r: validate_indian_fy_label(r["fiscal_period"], r["reporting_period_end"]), axis=1)
    if bad_fy.any():
        examples = out.loc[bad_fy, ["symbol", "fiscal_period", "reporting_period_end"]].head(3).to_dict(orient="records")
        raise DataQualityError(f"Invalid Indian FY quarter label(s) detected (e.g., {examples}).")

    # Temporal sanity: publication_date >= reporting_period_end, effective_date >= publication_date
    bad_pub = out["publication_date"] < out["reporting_period_end"]
    if bad_pub.any():
        raise DataQualityError(f"Found {int(bad_pub.sum())} row(s) where publication_date precedes reporting_period_end.")

    bad_eff = out["effective_date"] < out["publication_date"]
    if bad_eff.any():
        raise DataQualityError(f"Found {int(bad_eff.sum())} row(s) where effective_date precedes publication_date.")

    # Economic ratio sanity checks (only evaluated on non-null values; NaNs are preserved!)
    if "reporting_basis" in out.columns:
        bases = out["reporting_basis"].dropna().astype(str).str.upper().str.strip()
        if not bases.empty and not bases.isin({"STANDALONE"}).all():
            bad_bases = sorted(set(bases[~bases.isin({"STANDALONE"})]))
            raise DataQualityError(f"Mixed or non-standalone reporting_basis detected in standalone panel: {bad_bases}")

    bounds = {
        "crar": (0.0, 100.0),
        "gnpa_ratio": (0.0, 100.0),
        "nnpa_ratio": (0.0, 100.0),
        "casa_ratio": (0.0, 100.0),
        "provision_coverage_ratio": (0.0, 150.0),
        "cost_to_income_ratio": (0.0, 250.0),
    }
    for col, (low, high) in bounds.items():
        if col in out.columns:
            s = pd.to_numeric(out[col], errors="coerce")
            bad = s.notna() & ((s < low) | (s > high))
            if bad.any():
                raise DataQualityError(f"Column '{col}' has {int(bad.sum())} out-of-range value(s) outside [{low}, {high}].")

    if "gnpa_ratio" in out.columns and "nnpa_ratio" in out.columns:
        gnpa = pd.to_numeric(out["gnpa_ratio"], errors="coerce")
        nnpa = pd.to_numeric(out["nnpa_ratio"], errors="coerce")
        bad_npa = gnpa.notna() & nnpa.notna() & (nnpa > gnpa + 1e-6)
        if bad_npa.any():
            raise DataQualityError(f"Found {int(bad_npa.sum())} row(s) where Net NPA exceeds Gross NPA.")

    if out.duplicated(subset=["symbol", "fiscal_period", "publication_date"]).any():
        raise DataQualityError("Duplicate (symbol, fiscal_period, publication_date) rows detected in fundamentals.")

    return out.reset_index(drop=True)
