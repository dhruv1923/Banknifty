import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
import pandas as pd
import requests

try:
    import yfinance as yf
    _HAS_YFINANCE = True
except ImportError:
    yf = None
    _HAS_YFINANCE = False

from app.core.exceptions import DataProviderError
from app.core.logging import logger
from app.data.ingestion.base import MarketDataProvider
from app.data.ingestion.validators import (
    AUTHENTICITY_VERIFIED_GENUINE,
    compute_dataframe_checksum,
    validate_benchmark_prices_df,
    validate_stock_prices_df,
)


class YahooFinanceProvider(MarketDataProvider):
    """Ingestion provider for fetching verified daily stock and index data from Yahoo Finance."""

    def fetch(self, symbols: List[str], start_date: str, end_date: str, **kwargs) -> pd.DataFrame:
        raw_response_dir: Optional[str | Path] = kwargs.get("raw_response_dir")
        logger.info(f"Fetching Yahoo Finance market data for {symbols} ({start_date} to {end_date})...")
        try:
            df_list = []
            for symbol in symbols:
                if _HAS_YFINANCE and not raw_response_dir:
                    ticker = yf.Ticker(symbol)
                    hist = ticker.history(start=start_date, end=end_date, auto_adjust=False)
                    if not hist.empty:
                        hist = hist.reset_index()
                        if isinstance(hist.columns, pd.MultiIndex):
                            hist.columns = [c[0] for c in hist.columns]
                        hist["symbol"] = symbol
                        if "Adj Close" not in hist.columns and "Close" in hist.columns:
                            hist["Adj Close"] = hist["Close"]
                        df_list.append(hist)
                else:
                    hist = self._fetch_via_chart_api(symbol, start_date, end_date, raw_response_dir=raw_response_dir)
                    if not hist.empty:
                        df_list.append(hist)

            if not df_list:
                logger.warning("No price data returned from Yahoo Finance.")
                return pd.DataFrame()

            return pd.concat(df_list, ignore_index=True)
        except Exception as e:
            logger.error(f"YahooFinanceProvider fetch error: {str(e)}")
            raise DataProviderError(f"Failed to fetch market data from Yahoo Finance: {str(e)}")

    @staticmethod
    def _fetch_via_chart_api(
        symbol: str,
        start_date: str,
        end_date: str,
        raw_response_dir: Optional[str | Path] = None,
    ) -> pd.DataFrame:
        """Fetches daily OHLCV + Adjusted Close directly from Yahoo Finance Chart v8 API and optionally saves raw JSON."""
        p1 = int(pd.Timestamp(start_date, tz="UTC").timestamp())
        p2 = int(pd.Timestamp(end_date, tz="UTC").timestamp())
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        resp = requests.get(
            url,
            params={"period1": p1, "period2": p2, "interval": "1d", "events": "div,splits"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=25,
        )
        resp.raise_for_status()
        raw_bytes = resp.content
        payload = resp.json()

        if raw_response_dir:
            rdir = Path(raw_response_dir)
            rdir.mkdir(parents=True, exist_ok=True)
            safe_sym = symbol.replace("^", "IDX_")
            raw_file = rdir / f"{safe_sym}_{start_date}_{end_date}.json"
            raw_file.write_bytes(raw_bytes)
            sha = hashlib.sha256(raw_bytes).hexdigest()
            (rdir / f"{safe_sym}_{start_date}_{end_date}.json.sha256").write_text(
                f"{sha}  {raw_file.name}\n", encoding="utf-8"
            )

        results = payload.get("chart", {}).get("result") or []
        if not results:
            return pd.DataFrame()

        res = results[0]
        timestamps = res.get("timestamp") or []
        if not timestamps:
            return pd.DataFrame()

        tz_name = res.get("meta", {}).get("exchangeTimezoneName") or "Asia/Kolkata"
        tz = ZoneInfo(tz_name)
        dates = [datetime.fromtimestamp(ts, tz).date() for ts in timestamps]

        indicators = res.get("indicators", {})
        quote = (indicators.get("quote") or [{}])[0]
        adj_list = (indicators.get("adjclose") or [{}])[0].get("adjclose")
        closes = quote.get("close") or [None] * len(dates)

        df = pd.DataFrame({
            "Date": dates,
            "Open": quote.get("open", [None] * len(dates)),
            "High": quote.get("high", [None] * len(dates)),
            "Low": quote.get("low", [None] * len(dates)),
            "Close": closes,
            "Adj Close": adj_list if adj_list is not None else closes,
            "Volume": quote.get("volume", [0] * len(dates)),
            "symbol": symbol,
        })
        return df.dropna(subset=["Close"]).reset_index(drop=True)

    def validate(self, df: pd.DataFrame, dataset_type: str = "stock") -> bool:
        if df.empty:
            return False
        if dataset_type == "benchmark":
            required = {"Date", "Close", "Adj Close", "symbol"}
            return required.issubset(df.columns)
        required = {"Date", "Close", "Adj Close", "symbol"}
        return required.issubset(df.columns)

    def normalize(
        self,
        df: pd.DataFrame,
        dataset_type: str = "stock",
    ) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame()

        ingested_at = datetime.now(timezone.utc).replace(tzinfo=None)
        normalized = df.copy()
        normalized = normalized.rename(
            columns={
                "Date": "trade_date",
                "Open": "open_price",
                "High": "high_price",
                "Low": "low_price",
                "Close": "close_price",
                "Adj Close": "adj_close_price",
                "Volume": "volume",
            }
        )

        # Strip timezone safely for NSE Asia/Kolkata timestamps
        dt_series = pd.to_datetime(normalized["trade_date"])
        if getattr(dt_series.dt, "tz", None) is not None:
            dt_series = dt_series.dt.tz_localize(None)
        normalized["trade_date"] = dt_series.dt.date

        normalized["close_price"] = pd.to_numeric(normalized["close_price"], errors="coerce").round(4)
        normalized["adj_close_price"] = pd.to_numeric(normalized["adj_close_price"], errors="coerce").round(4)
        normalized["source"] = "YAHOO_FINANCE_API"
        normalized["authenticity_status"] = AUTHENTICITY_VERIFIED_GENUINE
        normalized["ingestion_timestamp"] = ingested_at

        if dataset_type == "benchmark":
            normalized["benchmark_symbol"] = normalized["symbol"]
            normalized["source_reference"] = normalized["benchmark_symbol"].apply(
                lambda s: f"https://finance.yahoo.com/quote/{s}"
            )
            validated, reasons = validate_benchmark_prices_df(normalized, allow_fixture=False)
            for msg in reasons:
                logger.warning(f"[Yahoo Benchmark Validation] {msg}")
            checksum = compute_dataframe_checksum(
                validated[["benchmark_symbol", "trade_date", "close_price", "adj_close_price"]]
            )
            validated["data_checksum"] = checksum
            validated["benchmark_id"] = (
                "BM_" + validated["benchmark_symbol"] + "_" + pd.to_datetime(validated["trade_date"]).dt.strftime("%Y%m%d")
            )
            return validated[
                [
                    "benchmark_id",
                    "benchmark_symbol",
                    "trade_date",
                    "close_price",
                    "adj_close_price",
                    "source",
                    "source_reference",
                    "data_checksum",
                    "authenticity_status",
                    "ingestion_timestamp",
                ]
            ]

        # Stock prices normalization
        for col in ["open_price", "high_price", "low_price"]:
            if col in normalized.columns:
                normalized[col] = pd.to_numeric(normalized[col], errors="coerce").round(4)
            else:
                normalized[col] = None
        if "volume" in normalized.columns:
            normalized["volume"] = pd.to_numeric(normalized["volume"], errors="coerce").fillna(0).astype("int64")
        else:
            normalized["volume"] = 0

        normalized["source_reference"] = normalized["symbol"].apply(
            lambda s: f"https://finance.yahoo.com/quote/{s}"
        )
        validated, reasons = validate_stock_prices_df(normalized, allow_fixture=False)
        for msg in reasons:
            logger.warning(f"[Yahoo Stock Validation] {msg}")

        checksum = compute_dataframe_checksum(
            validated[["symbol", "trade_date", "close_price", "adj_close_price", "volume"]]
        )
        validated["data_checksum"] = checksum
        validated["created_at"] = ingested_at
        validated["price_id"] = (
            "PRC_" + validated["symbol"] + "_" + pd.to_datetime(validated["trade_date"]).dt.strftime("%Y%m%d")
        )
        return validated[
            [
                "price_id",
                "symbol",
                "trade_date",
                "open_price",
                "high_price",
                "low_price",
                "close_price",
                "adj_close_price",
                "volume",
                "created_at",
                "source",
                "source_reference",
                "data_checksum",
                "authenticity_status",
            ]
        ]

    @staticmethod
    def save_raw_snapshot(df: pd.DataFrame, out_dir: str | Path, filename: str) -> tuple[Path, str]:
        """Saves raw fetched CSV snapshot and returns (path, sha256_hex)."""
        target_dir = Path(out_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        out_path = target_dir / filename
        df.to_csv(out_path, index=False)
        checksum = compute_dataframe_checksum(df)
        (target_dir / f"{filename}.sha256").write_text(f"{checksum}  {filename}\n", encoding="utf-8")
        return out_path, checksum

    def metadata(self) -> Dict[str, Any]:
        return {
            "provider_name": "YahooFinanceProvider",
            "type": "market_api",
            "source": "Yahoo Finance (yfinance)",
            "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
        }
