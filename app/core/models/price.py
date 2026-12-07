from datetime import date
from typing import Optional
from pydantic import BaseModel, Field

class StockPrice(BaseModel):
    price_id: str = Field(..., description="Unique price entry key")
    symbol: str = Field(..., description="NSE Stock Symbol")
    trade_date: date = Field(..., description="Trading Day Date")
    open_price: Optional[float] = Field(None, description="Open Price")
    high_price: Optional[float] = Field(None, description="High Price")
    low_price: Optional[float] = Field(None, description="Low Price")
    close_price: float = Field(..., description="Unadjusted Close Price")
    adj_close_price: float = Field(..., description="Corporate Action Adjusted Close Price")
    volume: Optional[int] = Field(None, description="Shares Traded Volume")

class BenchmarkPrice(BaseModel):
    benchmark_id: str = Field(..., description="Benchmark price entry key")
    benchmark_symbol: str = Field(..., description="Index Ticker Symbol e.g. ^NSEBANK")
    trade_date: date = Field(..., description="Trading Day Date")
    close_price: float = Field(..., description="Close Index Value")
    adj_close_price: float = Field(..., description="Adjusted Close Index Value")
