from datetime import date
from typing import Optional
from pydantic import BaseModel, Field

class CompanyMaster(BaseModel):
    company_id: str = Field(..., description="Unique company identifier e.g. CMP_HDFCBANK")
    symbol: str = Field(..., description="NSE Stock Ticker Symbol e.g. HDFCBANK")
    isin: Optional[str] = Field(None, description="ISIN Code")
    company_name: str = Field(..., description="Full Registered Name of Bank")
    sector: str = Field("Financial Services", description="Industry Sector")
    industry: str = Field("Banking", description="Sub-industry classification")
    active_from: date = Field(..., description="Date bank became active in master database")
    active_to: Optional[date] = Field(None, description="Date bank ceased operations/delisted")
