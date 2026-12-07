from datetime import date
from typing import Optional
from pydantic import BaseModel, Field

class ConstituentHistory(BaseModel):
    membership_id: str = Field(..., description="Primary key e.g. CONST_HDFCBANK_2016")
    symbol: str = Field(..., description="NSE Stock Ticker Symbol")
    company_name: str = Field(..., description="Company Name")
    index_name: str = Field("NIFTY BANK", description="Index Name")
    effective_from: date = Field(..., description="Date inclusion became effective in index")
    effective_to: Optional[date] = Field(None, description="Date exclusion became effective (null if currently active)")
    inclusion_date: date = Field(..., description="Official announced inclusion date")
    exclusion_date: Optional[date] = Field(None, description="Official announced exclusion date")
    source: str = Field(..., description="Data Source e.g. NSE_ARCHIVE, MANUAL_CSV")
    source_reference: Optional[str] = Field(None, description="Document URL or file reference")
