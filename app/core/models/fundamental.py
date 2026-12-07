from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field

class FundamentalObservation(BaseModel):
    obs_id: str = Field(..., description="Unique observation ID")
    company_id: str = Field(..., description="Company ID")
    symbol: str = Field(..., description="NSE Stock Symbol")
    fiscal_period: str = Field(..., description="Reporting Period e.g. Q1_FY2022")
    reporting_period_end: date = Field(..., description="End date of accounting period")
    publication_date: date = Field(..., description="Official publication / earnings call date")
    effective_date: date = Field(..., description="First date information is available to market")
    ingestion_timestamp: datetime = Field(default_factory=datetime.utcnow, description="Ingestion timestamp")
    
    # Financial Ratios & Banking Fundamentals
    roa: Optional[float] = Field(None, description="Return on Assets (%)")
    roe: Optional[float] = Field(None, description="Return on Equity (%)")
    nim: Optional[float] = Field(None, description="Net Interest Margin (%)")
    net_interest_income: Optional[float] = Field(None, description="NII (INR Cr)")
    gross_npa: Optional[float] = Field(None, description="Gross NPA (INR Cr)")
    net_npa: Optional[float] = Field(None, description="Net NPA (INR Cr)")
    gnpa_ratio: Optional[float] = Field(None, description="Gross NPA Ratio (%)")
    nnpa_ratio: Optional[float] = Field(None, description="Net NPA Ratio (%)")
    provision_coverage_ratio: Optional[float] = Field(None, description="Provision Coverage Ratio (%)")
    crar: Optional[float] = Field(None, description="CRAR / CAR (%)")
    tier1_ratio: Optional[float] = Field(None, description="Tier-1 Capital Ratio (%)")
    casa_ratio: Optional[float] = Field(None, description="CASA Ratio (%)")
    credit_deposit_ratio: Optional[float] = Field(None, description="Credit-Deposit Ratio (%)")
    eps: Optional[float] = Field(None, description="Earnings Per Share (INR)")
    book_value_per_share: Optional[float] = Field(None, description="Book Value Per Share (INR)")
    cost_to_income_ratio: Optional[float] = Field(None, description="Cost-to-Income Ratio (%)")
    total_assets: Optional[float] = Field(None, description="Total Assets (INR Cr)")
    advances: Optional[float] = Field(None, description="Total Advances (INR Cr)")
    deposits: Optional[float] = Field(None, description="Total Deposits (INR Cr)")
    
    source: str = Field(..., description="Data Source Provider")
    source_doc: Optional[str] = Field(None, description="Source PDF / Filing link")
    is_revised: bool = Field(False, description="Flag indicating if restated/revised")
