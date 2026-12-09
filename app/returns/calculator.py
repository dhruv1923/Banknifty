from datetime import date
import math
from typing import Optional, Dict, Tuple
import pandas as pd
import numpy as np
from app.core.logging import logger

DEFAULT_MAX_PRICE_LAG_DAYS = 10


class ReturnCalculator:
    """Calculates forward returns (3M, 6M, 12M) and benchmark-adjusted excess returns."""

    def __init__(
        self,
        prices_df: pd.DataFrame,
        benchmark_df: pd.DataFrame,
        max_lag_days: int = DEFAULT_MAX_PRICE_LAG_DAYS,
    ):
        if max_lag_days < 0:
            raise ValueError("max_lag_days must be non-negative.")
        self.max_lag_days = int(max_lag_days)

        self.prices = prices_df.copy()
        if not self.prices.empty:
            self.prices['trade_date'] = pd.to_datetime(self.prices['trade_date'])
            self.prices = self.prices.dropna(subset=['adj_close_price']).sort_values(['symbol', 'trade_date'])

        self.benchmarks = benchmark_df.copy()
        if not self.benchmarks.empty:
            self.benchmarks['trade_date'] = pd.to_datetime(self.benchmarks['trade_date'])
            self.benchmarks = self.benchmarks.dropna(subset=['adj_close_price']).sort_values(['benchmark_symbol', 'trade_date'])

    def _get_price_with_date_on_or_after(
        self,
        symbol: str,
        target_date: pd.Timestamp,
    ) -> Tuple[Optional[float], Optional[pd.Timestamp]]:
        """
        Returns (adj_close_price, trade_date) for the first valid trading session
        on or after target_date within self.max_lag_days. Rejects stale prices beyond
        max_lag_days and non-positive/non-finite prices.
        """
        if self.prices.empty:
            return None, None
        cutoff = target_date + pd.Timedelta(days=self.max_lag_days)
        sub = self.prices[
            (self.prices['symbol'] == symbol)
            & (self.prices['trade_date'] >= target_date)
            & (self.prices['trade_date'] <= cutoff)
        ]
        if sub.empty:
            return None, None
        row = sub.iloc[0]
        px = float(row['adj_close_price'])
        if not math.isfinite(px) or px <= 0.0:
            return None, None
        return px, pd.Timestamp(row['trade_date'])

    def _get_benchmark_with_date_on_or_after(
        self,
        benchmark_symbol: str,
        target_date: pd.Timestamp,
    ) -> Tuple[Optional[float], Optional[pd.Timestamp]]:
        """Returns (adj_close_price, trade_date) for benchmark within self.max_lag_days."""
        if self.benchmarks.empty:
            return None, None
        cutoff = target_date + pd.Timedelta(days=self.max_lag_days)
        sub = self.benchmarks[
            (self.benchmarks['benchmark_symbol'] == benchmark_symbol)
            & (self.benchmarks['trade_date'] >= target_date)
            & (self.benchmarks['trade_date'] <= cutoff)
        ]
        if sub.empty:
            return None, None
        row = sub.iloc[0]
        px = float(row['adj_close_price'])
        if not math.isfinite(px) or px <= 0.0:
            return None, None
        return px, pd.Timestamp(row['trade_date'])

    def _get_price_on_or_after(self, symbol: str, target_date: pd.Timestamp) -> Optional[float]:
        """Returns the first available valid closing price on or after target_date within max_lag_days."""
        px, _ = self._get_price_with_date_on_or_after(symbol, target_date)
        return px

    def _get_benchmark_on_or_after(self, benchmark_symbol: str, target_date: pd.Timestamp) -> Optional[float]:
        """Returns the first available valid benchmark closing price on or after target_date within max_lag_days."""
        px, _ = self._get_benchmark_with_date_on_or_after(benchmark_symbol, target_date)
        return px

    def compute_forward_returns_for_row(
        self,
        symbol: str,
        as_of_date: date,
        benchmark_symbol: str = "^NSEBANK"
    ) -> Dict[str, Optional[float]]:
        """
        Computes 3M, 6M, 12M forward returns and benchmark excess returns.
        Rejects stale matches beyond max_lag_days and requires end_date > start_date.
        """
        t0 = pd.to_datetime(as_of_date)
        t_3m = t0 + pd.DateOffset(months=3)
        t_6m = t0 + pd.DateOffset(months=6)
        t_12m = t0 + pd.DateOffset(months=12)

        p0, dt0 = self._get_price_with_date_on_or_after(symbol, t0)
        p_3m, dt_3m = self._get_price_with_date_on_or_after(symbol, t_3m)
        p_6m, dt_6m = self._get_price_with_date_on_or_after(symbol, t_6m)
        p_12m, dt_12m = self._get_price_with_date_on_or_after(symbol, t_12m)

        bm0, bdt0 = self._get_benchmark_with_date_on_or_after(benchmark_symbol, t0)
        bm_3m, bdt_3m = self._get_benchmark_with_date_on_or_after(benchmark_symbol, t_3m)
        bm_6m, bdt_6m = self._get_benchmark_with_date_on_or_after(benchmark_symbol, t_6m)
        bm_12m, bdt_12m = self._get_benchmark_with_date_on_or_after(benchmark_symbol, t_12m)

        def calc_ret(
            p_start: Optional[float],
            dt_start: Optional[pd.Timestamp],
            p_end: Optional[float],
            dt_end: Optional[pd.Timestamp],
        ) -> Optional[float]:
            if p_start is None or p_end is None or dt_start is None or dt_end is None:
                return None
            if p_start <= 0.0 or p_end <= 0.0 or dt_end <= dt_start:
                return None
            return float(np.round((p_end / p_start) - 1.0, 6))

        ret_3m = calc_ret(p0, dt0, p_3m, dt_3m)
        ret_6m = calc_ret(p0, dt0, p_6m, dt_6m)
        ret_12m = calc_ret(p0, dt0, p_12m, dt_12m)

        bm_ret_3m = calc_ret(bm0, bdt0, bm_3m, bdt_3m)
        bm_ret_6m = calc_ret(bm0, bdt0, bm_6m, bdt_6m)
        bm_ret_12m = calc_ret(bm0, bdt0, bm_12m, bdt_12m)

        excess_3m = (ret_3m - bm_ret_3m) if (ret_3m is not None and bm_ret_3m is not None) else None
        excess_6m = (ret_6m - bm_ret_6m) if (ret_6m is not None and bm_ret_6m is not None) else None
        excess_12m = (ret_12m - bm_ret_12m) if (ret_12m is not None and bm_ret_12m is not None) else None

        return {
            "future_3m_return": ret_3m,
            "future_6m_return": ret_6m,
            "future_12m_return": ret_12m,
            "benchmark_3m_return": bm_ret_3m,
            "benchmark_6m_return": bm_ret_6m,
            "benchmark_12m_return": bm_ret_12m,
            "excess_3m_return": float(np.round(excess_3m, 6)) if excess_3m is not None else None,
            "excess_6m_return": float(np.round(excess_6m, 6)) if excess_6m is not None else None,
            "excess_12m_return": float(np.round(excess_12m, 6)) if excess_12m is not None else None,
        }
