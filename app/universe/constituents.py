from datetime import date
from typing import List, Dict, Any
import pandas as pd
from app.core.models.company import CompanyMaster
from app.core.models.constituent import ConstituentHistory
from app.core.logging import logger

# Canonical Bank Companies Master List
COMPANY_MASTER_SEEDS: List[Dict[str, Any]] = [
    {
        "company_id": "CMP_HDFCBANK",
        "symbol": "HDFCBANK.NS",
        "isin": "INE040A01034",
        "company_name": "HDFC Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_ICICIBANK",
        "symbol": "ICICIBANK.NS",
        "isin": "INE090A01021",
        "company_name": "ICICI Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_SBIN",
        "symbol": "SBIN.NS",
        "isin": "INE062A01020",
        "company_name": "State Bank of India",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_AXISBANK",
        "symbol": "AXISBANK.NS",
        "isin": "INE238A01034",
        "company_name": "Axis Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_KOTAKBANK",
        "symbol": "KOTAKBANK.NS",
        "isin": "INE237A01028",
        "company_name": "Kotak Mahindra Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_INDUSINDBK",
        "symbol": "INDUSINDBK.NS",
        "isin": "INE095A01012",
        "company_name": "IndusInd Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_BANKBARODA",
        "symbol": "BANKBARODA.NS",
        "isin": "INE028A01039",
        "company_name": "Bank of Baroda",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_PNB",
        "symbol": "PNB.NS",
        "isin": "INE160A01022",
        "company_name": "Punjab National Bank",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_FEDERALBNK",
        "symbol": "FEDERALBNK.NS",
        "isin": "INE171A01029",
        "company_name": "Federal Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": None
    },
    {
        "company_id": "CMP_IDFCFIRSTB",
        "symbol": "IDFCFIRSTB.NS",
        "isin": "INE092T01019",
        "company_name": "IDFC First Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2018-12-01",
        "active_to": None
    },
    {
        "company_id": "CMP_AUBANK",
        "symbol": "AUBANK.NS",
        "isin": "INE949L01017",
        "company_name": "AU Small Finance Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2021-03-31",
        "active_to": None
    },
    {
        "company_id": "CMP_BANDHANBNK",
        "symbol": "BANDHANBNK.NS",
        "isin": "INE545U01014",
        "company_name": "Bandhan Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2019-03-29",
        "active_to": None
    },
    {
        "company_id": "CMP_YESBANK",
        "symbol": "YESBANK.NS",
        "isin": "INE528G01035",
        "company_name": "Yes Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2016-01-01",
        "active_to": "2020-03-27"
    },
    {
        "company_id": "CMP_RBLBANK",
        "symbol": "RBLBANK.NS",
        "isin": "INE976G01028",
        "company_name": "RBL Bank Ltd.",
        "sector": "Financial Services",
        "industry": "Banking",
        "active_from": "2017-09-29",
        "active_to": "2022-03-31"
    }
]

# Genuine Price Universe (14 existing banks + CANBK.NS with verified NSE listing dates; NOT index tenure)
GENUINE_PRICE_UNIVERSE_SEEDS: List[Dict[str, Any]] = [
    {"company_id": "CMP_HDFCBANK", "symbol": "HDFCBANK.NS", "isin": "INE040A01034", "company_name": "HDFC Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "1995-11-08", "active_to": None},
    {"company_id": "CMP_ICICIBANK", "symbol": "ICICIBANK.NS", "isin": "INE090A01021", "company_name": "ICICI Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "1997-09-17", "active_to": None},
    {"company_id": "CMP_SBIN", "symbol": "SBIN.NS", "isin": "INE062A01020", "company_name": "State Bank of India", "sector": "Financial Services", "industry": "Banking", "active_from": "1995-03-01", "active_to": None},
    {"company_id": "CMP_AXISBANK", "symbol": "AXISBANK.NS", "isin": "INE238A01034", "company_name": "Axis Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "1998-11-16", "active_to": None},
    {"company_id": "CMP_KOTAKBANK", "symbol": "KOTAKBANK.NS", "isin": "INE237A01028", "company_name": "Kotak Mahindra Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "1995-12-20", "active_to": None},
    {"company_id": "CMP_INDUSINDBK", "symbol": "INDUSINDBK.NS", "isin": "INE095A01012", "company_name": "IndusInd Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "1998-01-28", "active_to": None},
    {"company_id": "CMP_BANKBARODA", "symbol": "BANKBARODA.NS", "isin": "INE028A01039", "company_name": "Bank of Baroda", "sector": "Financial Services", "industry": "Banking", "active_from": "1997-02-19", "active_to": None},
    {"company_id": "CMP_PNB", "symbol": "PNB.NS", "isin": "INE160A01022", "company_name": "Punjab National Bank", "sector": "Financial Services", "industry": "Banking", "active_from": "2002-04-24", "active_to": None},
    {"company_id": "CMP_FEDERALBNK", "symbol": "FEDERALBNK.NS", "isin": "INE171A01029", "company_name": "Federal Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "1995-02-01", "active_to": None},
    {"company_id": "CMP_IDFCFIRSTB", "symbol": "IDFCFIRSTB.NS", "isin": "INE092T01019", "company_name": "IDFC First Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "2015-11-06", "active_to": None},
    {"company_id": "CMP_AUBANK", "symbol": "AUBANK.NS", "isin": "INE949L01017", "company_name": "AU Small Finance Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "2017-07-10", "active_to": None},
    {"company_id": "CMP_BANDHANBNK", "symbol": "BANDHANBNK.NS", "isin": "INE545U01014", "company_name": "Bandhan Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "2018-03-27", "active_to": None},
    {"company_id": "CMP_YESBANK", "symbol": "YESBANK.NS", "isin": "INE528G01035", "company_name": "Yes Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "2005-07-12", "active_to": None},
    {"company_id": "CMP_RBLBANK", "symbol": "RBLBANK.NS", "isin": "INE976G01028", "company_name": "RBL Bank Ltd.", "sector": "Financial Services", "industry": "Banking", "active_from": "2016-08-31", "active_to": None},
    {"company_id": "CMP_CANBK", "symbol": "CANBK.NS", "isin": "INE476A01022", "company_name": "Canara Bank", "sector": "Financial Services", "industry": "Banking", "active_from": "2002-12-23", "active_to": None},
]

# Historical NIFTY Bank Point-in-Time Constituent Eligibility Windows
CONSTITUENT_HISTORY_SEEDS: List[Dict[str, Any]] = [
    {"membership_id": "MEM_HDFCBANK", "symbol": "HDFCBANK.NS", "company_name": "HDFC Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_ICICIBANK", "symbol": "ICICIBANK.NS", "company_name": "ICICI Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_SBIN", "symbol": "SBIN.NS", "company_name": "State Bank of India", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_AXISBANK", "symbol": "AXISBANK.NS", "company_name": "Axis Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_KOTAKBANK", "symbol": "KOTAKBANK.NS", "company_name": "Kotak Mahindra Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_INDUSINDBK", "symbol": "INDUSINDBK.NS", "company_name": "IndusInd Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_BANKBARODA", "symbol": "BANKBARODA.NS", "company_name": "Bank of Baroda", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_PNB", "symbol": "PNB.NS", "company_name": "Punjab National Bank", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_FEDERALBNK", "symbol": "FEDERALBNK.NS", "company_name": "Federal Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": None, "inclusion_date": "2016-01-01", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2016"},
    {"membership_id": "MEM_IDFCFIRSTB", "symbol": "IDFCFIRSTB.NS", "company_name": "IDFC First Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2018-12-28", "effective_to": None, "inclusion_date": "2018-12-28", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2018"},
    {"membership_id": "MEM_AUBANK", "symbol": "AUBANK.NS", "company_name": "AU Small Finance Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2021-03-31", "effective_to": None, "inclusion_date": "2021-03-31", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2021"},
    {"membership_id": "MEM_BANDHANBNK", "symbol": "BANDHANBNK.NS", "company_name": "Bandhan Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2019-03-29", "effective_to": None, "inclusion_date": "2019-03-29", "exclusion_date": None, "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2019"},
    {"membership_id": "MEM_YESBANK", "symbol": "YESBANK.NS", "company_name": "Yes Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2016-01-01", "effective_to": "2020-03-27", "inclusion_date": "2016-01-01", "exclusion_date": "2020-03-27", "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2020"},
    {"membership_id": "MEM_RBLBANK", "symbol": "RBLBANK.NS", "company_name": "RBL Bank Ltd.", "index_name": "NIFTY BANK", "effective_from": "2017-09-29", "effective_to": "2022-03-31", "inclusion_date": "2017-09-29", "exclusion_date": "2022-03-31", "source": "NSE_ARCHIVE", "source_reference": "NSE_CIRCULAR_2022"}
]

class ConstituentManager:
    """Provides point-in-time checking for NIFTY Bank constituent eligibility."""
    
    def __init__(self, constituent_df: pd.DataFrame):
        self.df = constituent_df.copy()
        self.df['effective_from'] = pd.to_datetime(self.df['effective_from'])
        self.df['effective_to'] = pd.to_datetime(self.df['effective_to'])

    def is_eligible(self, symbol: str, as_of_date: pd.Timestamp) -> bool:
        """Returns True if symbol was an active constituent on as_of_date."""
        sub = self.df[self.df['symbol'] == symbol]
        if sub.empty:
            return False
            
        for _, row in sub.iterrows():
            from_dt = row['effective_from']
            to_dt = row['effective_to']
            
            if as_of_date >= from_dt:
                if pd.isna(to_dt) or as_of_date <= to_dt:
                    return True
        return False

    def get_eligible_symbols(self, as_of_date: pd.Timestamp) -> List[str]:
        """Returns list of all active symbols on as_of_date."""
        eligible = []
        for symbol in self.df['symbol'].unique():
            if self.is_eligible(symbol, as_of_date):
                eligible.append(symbol)
        return eligible
