from datetime import date
from typing import Optional
from pydantic import BaseModel, Field

class ResearchObservation(BaseModel):
    observation_id: str = Field(..., description="Unique analytical panel row ID")
    company_id: str = Field(..., description="Company ID")
    symbol: str = Field(..., description="NSE Symbol")
    as_of_date: date = Field(..., description="Effective information date t")
    reporting_period: str = Field(..., description="Fiscal quarter/year period")
    
    # Fundamental Predictors
    roa: Optional[float] = Field(None, description="Return on Assets (%)")
    roe: Optional[float] = Field(None, description="Return on Equity (%)")
    nim: Optional[float] = Field(None, description="Net Interest Margin (%)")
    gnpa_ratio: Optional[float] = Field(None, description="Gross NPA Ratio (%)")
    nnpa_ratio: Optional[float] = Field(None, description="Net NPA Ratio (%)")
    provision_coverage_ratio: Optional[float] = Field(None, description="PCR (%)")
    crar: Optional[float] = Field(None, description="CRAR (%)")
    casa_ratio: Optional[float] = Field(None, description="CASA Ratio (%)")
    cost_to_income_ratio: Optional[float] = Field(None, description="Cost-to-Income (%)")
    eps_growth_yoy: Optional[float] = Field(None, description="EPS Growth YoY (%)")
    loan_growth_yoy: Optional[float] = Field(None, description="Loan Growth YoY (%)")
    deposit_growth_yoy: Optional[float] = Field(None, description="Deposit Growth YoY (%)")
    pb_ratio: Optional[float] = Field(None, description="P/B Ratio")
    pe_ratio: Optional[float] = Field(None, description="P/E Ratio")
    composite_f_score: Optional[float] = Field(None, description="Equal-weighted standardized score")
    
    # Market Control Features
    market_cap: Optional[float] = Field(None, description="Market Capitalization (INR Cr)")
    beta_12m: Optional[float] = Field(None, description="12-Month Market Beta")
    volatility_12m: Optional[float] = Field(None, description="12-Month Rolling Return Volatility")
    prior_12m_return: Optional[float] = Field(None, description="Prior 12-Month Return")
    
    # Forward Stock Returns
    future_3m_return: Optional[float] = Field(None, description="3-Month Forward Return")
    future_6m_return: Optional[float] = Field(None, description="6-Month Forward Return")
    future_12m_return: Optional[float] = Field(None, description="12-Month Forward Return")
    
    # Benchmark Returns
    benchmark_3m_return: Optional[float] = Field(None, description="Benchmark 3M Return")
    benchmark_6m_return: Optional[float] = Field(None, description="Benchmark 6M Return")
    benchmark_12m_return: Optional[float] = Field(None, description="Benchmark 12M Return")
    
    # Excess Returns
    excess_3m_return: Optional[float] = Field(None, description="Stock 3M Return minus Benchmark 3M Return")
    excess_6m_return: Optional[float] = Field(None, description="Stock 6M Return minus Benchmark 6M Return")
    excess_12m_return: Optional[float] = Field(None, description="Stock 12M Return minus Benchmark 12M Return")
    
    constituent_status: bool = Field(True, description="Active point-in-time constituent flag")
    data_quality_flag: str = Field("CLEAN", description="Data Quality Flag e.g. CLEAN, IMPUTED, OUTLIER_WINSORIZED")
    provenance_id: str = Field(..., description="Provenance dataset tracking ID")
