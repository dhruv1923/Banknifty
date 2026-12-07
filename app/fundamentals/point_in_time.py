"""
Point-in-time effective-date calculation using actual NSE exchange trading calendar
and filing publication timestamps (IST market close = 15:30).
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from datetime import date, datetime, time
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

import duckdb
import pandas as pd

NSE_MARKET_CLOSE_TIME = time(15, 30, 0)


def load_nse_trading_calendar_from_duckdb(
    db_path: str | Path = "data/processed/research_bank_genuine.duckdb",
) -> List[date]:
    """
    Loads sorted unique NSE trading dates corroborated by genuine benchmark (^NSEBANK)
    and genuine stock prices in DuckDB (never uses a synthetic business-day calendar).
    """
    p = Path(db_path)
    if not p.exists():
        raise FileNotFoundError(f"Genuine DuckDB not found at {p}")
    conn = duckdb.connect(str(p), read_only=True)
    try:
        df = conn.execute(
            """
            SELECT DISTINCT trade_date FROM benchmarks WHERE benchmark_symbol = '^NSEBANK'
            UNION
            SELECT DISTINCT trade_date FROM prices
            ORDER BY trade_date ASC
            """
        ).fetchdf()
    finally:
        conn.close()
    return sorted(pd.to_datetime(df["trade_date"]).dt.date.tolist())


def compute_effective_date(
    publication_date: date,
    trading_calendar: Sequence[date],
    publication_timestamp: Optional[datetime] = None,
    market_close: time = NSE_MARKET_CLOSE_TIME,
) -> Optional[date]:
    """
    Determines the first valid NSE trading session on or after filing publication:
    - If publication_timestamp is present:
      - If pub_date is an NSE trading day AND pub_time < 15:30:00 IST:
        information is available for end-of-day trading on pub_date (effective_date = pub_date).
      - Otherwise (pub_time >= 15:30:00 IST, or weekend/holiday):
        effective_date = strictly next valid NSE trading session (> pub_date).
    - If publication_timestamp is None (time of day unknown):
      - Conservatively use the strictly next valid NSE trading session (> publication_date)
        to prevent intraday look-ahead leakage if filed after market close.
    """
    if not trading_calendar:
        raise ValueError("Trading calendar cannot be empty.")

    if publication_timestamp is not None:
        pub_dt = publication_timestamp.date()
        pub_tm = publication_timestamp.time()
        idx = bisect_left(trading_calendar, pub_dt)
        is_trading_day = idx < len(trading_calendar) and trading_calendar[idx] == pub_dt
        if is_trading_day and pub_tm < market_close:
            return pub_dt
        next_idx = bisect_right(trading_calendar, pub_dt)
        return trading_calendar[next_idx] if next_idx < len(trading_calendar) else None

    # Timestamp unavailable: conservative next trading session strictly after publication_date
    next_idx = bisect_right(trading_calendar, publication_date)
    return trading_calendar[next_idx] if next_idx < len(trading_calendar) else None
