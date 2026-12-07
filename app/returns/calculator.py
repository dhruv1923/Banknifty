from datetime import date
from typing import Optional, Dict
import pandas as pd
import numpy as np
from app.core.logging import logger

class ReturnCalculator:
    """Calculates forward returns (3M, 6M, 12M) and benchmark-adjusted excess returns."""

    def __init__(self, prices_df: pd.DataFrame, benchmark_df: pd.DataFrame):
        self.prices = prices_df.copy()
        self.prices['trade_date'] = pd.to_datetime(self.prices['trade_date'])
        self.prices = self.prices.sort_values(['symbol', 'trade_date'])

        self.benchmarks = benchmark_df.copy()
        self.benchmarks['trade_date'] = pd.to_datetime(self.benchmarks['trade_date'])
        self.benchmarks = self.benchmarks.sort_values(['benchmark_symbol', 'trade_date'])

    def _get_price_on_or_after(self, symbol: str, target_date: pd.Timestamp) -> Optional[float]:
        """Returns the first available closing price on or after target_date."""
        sub = self.prices[(self.prices['symbol'] == symbol) & (self.prices['trade_date'] >= target_date)]
        if sub.empty:
            return None
        return float(sub.iloc[0]['adj_close_price'])

    def _get_benchmark_on_or_after(self, benchmark_symbol: str, target_date: pd.Timestamp) -> Optional[float]:
        """Returns the first available benchmark closing price on or after target_date."""
        sub = self.benchmarks[(self.benchmarks['benchmark_symbol'] == benchmark_symbol) & (self.benchmarks['trade_date'] >= target_date)]
        if sub.empty:
            return None
        return float(sub.iloc[0]['adj_close_price'])

    def compute_forward_returns_for_row(
        self,
        symbol: str,
        as_of_date: date,
        benchmark_symbol: str = "^NSEBANK"
    ) -> Dict[str, Optional[float]]:
        """
        Computes 3M, 6M, 12M forward returns and benchmark excess returns.
        """
        t0 = pd.to_datetime(as_of_date)
        t_3m = t0 + pd.DateOffset(months=3)
        t_6m = t0 + pd.DateOffset(months=6)
        t_12m = t0 + pd.DateOffset(months=12)

        p0 = self._get_price_on_or_after(symbol, t0)
        p_3m = self._get_price_on_or_after(symbol, t_3m)
        p_6m = self._get_price_on_or_after(symbol, t_6m)
        p_12m = self._get_price_on_or_after(symbol, t_12m)

        bm0 = self._get_benchmark_on_or_after(benchmark_symbol, t0)
        bm_3m = self._get_benchmark_on_or_after(benchmark_symbol, t_3m)
        bm_6m = self._get_benchmark_on_or_after(benchmark_symbol, t_6m)
        bm_12m = self._get_benchmark_on_or_after(benchmark_symbol, t_12m)

        def calc_ret(p_start, p_end):
            if p_start is None or p_end is None or p_start == 0:
                return None
            return float(np.round((p_end / p_start) - 1.0, 6))

        ret_3m = calc_ret(p0, p_3m)
        ret_6m = calc_ret(p0, p_6m)
        ret_12m = calc_ret(p0, p_12m)

        bm_ret_3m = calc_ret(bm0, bm_3m)
        bm_ret_6m = calc_ret(bm0, bm_6m)
        bm_ret_12m = calc_ret(bm0, bm_12m)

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
