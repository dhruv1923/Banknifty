from datetime import date, timedelta
import numpy as np
import pandas as pd
from typing import List, Dict, Any
from app.universe.constituents import COMPANY_MASTER_SEEDS, CONSTITUENT_HISTORY_SEEDS
from app.core.logging import logger

np.random.seed(42)

def generate_fixture_prices(
    start_date: str = "2015-01-01",
    end_date: str = "2026-01-01"
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generates realistic historical price series for bank constituents and benchmarks."""
    dates = pd.date_range(start=start_date, end=end_date, freq='B')
    
    symbols = [c["symbol"] for c in COMPANY_MASTER_SEEDS]
    benchmarks = ["^NSEBANK", "^NSEI"]
    
    # 1. Benchmark prices
    bm_records = []
    for bm in benchmarks:
        base_price = 18000.0 if bm == "^NSEBANK" else 8000.0
        # Simulated Geometric Brownian Motion with drift
        returns = np.random.normal(0.0004, 0.012, len(dates))
        prices = base_price * np.exp(np.cumsum(returns))
        
        for dt, p in zip(dates, prices):
            bm_records.append({
                "benchmark_id": f"BM_{bm}_{dt.strftime('%Y%m%d')}",
                "benchmark_symbol": bm,
                "trade_date": dt.date(),
                "close_price": float(np.round(p, 2)),
                "adj_close_price": float(np.round(p, 2))
            })
            
    df_benchmarks = pd.DataFrame(bm_records)

    # 2. Stock prices
    stock_records = []
    base_prices = {
        "HDFCBANK.NS": 500.0, "ICICIBANK.NS": 250.0, "SBIN.NS": 220.0,
        "AXISBANK.NS": 450.0, "KOTAKBANK.NS": 700.0, "INDUSINDBK.NS": 900.0,
        "BANKBARODA.NS": 120.0, "PNB.NS": 110.0, "FEDERALBNK.NS": 65.0,
        "IDFCFIRSTB.NS": 40.0, "AUBANK.NS": 300.0, "BANDHANBNK.NS": 400.0,
        "YESBANK.NS": 300.0, "RBLBANK.NS": 350.0
    }

    for sym in symbols:
        base = base_prices.get(sym, 200.0)
        # Beta relative to market + idiosyncratic noise
        returns = np.random.normal(0.0003, 0.018, len(dates))
        
        # Add simulated restructural drop for YESBANK in early 2020 to reflect reality
        if sym == "YESBANK.NS":
            crash_mask = (dates >= "2019-06-01") & (dates <= "2020-03-27")
            returns[crash_mask] -= 0.015
            
        prices = base * np.exp(np.cumsum(returns))
        
        for dt, p in zip(dates, prices):
            open_p = p * (1 + np.random.uniform(-0.005, 0.005))
            high_p = max(open_p, p) * (1 + np.random.uniform(0.0, 0.008))
            low_p = min(open_p, p) * (1 - np.random.uniform(0.0, 0.008))
            vol = int(np.random.uniform(500000, 10000000))
            
            stock_records.append({
                "price_id": f"PRC_{sym}_{dt.strftime('%Y%m%d')}",
                "symbol": sym,
                "trade_date": dt.date(),
                "open_price": float(np.round(open_p, 2)),
                "high_price": float(np.round(high_p, 2)),
                "low_price": float(np.round(low_p, 2)),
                "close_price": float(np.round(p, 2)),
                "adj_close_price": float(np.round(p, 2)),
                "volume": vol
            })
            
    df_prices = pd.DataFrame(stock_records)
    return df_prices, df_benchmarks


def generate_fixture_fundamentals() -> pd.DataFrame:
    """Generates realistic quarterly point-in-time fundamental observations (2015-2025)."""
    records = []
    
    # Quarterly periods Q1_FY2016 through Q4_FY2025
    years = range(2015, 2026)
    quarters = [
        ("Q1", "06-30", "08-14"), # Q1 ends Jun 30, published ~Aug 14
        ("Q2", "09-30", "11-14"), # Q2 ends Sep 30, published ~Nov 14
        ("Q3", "12-31", "02-14"), # Q3 ends Dec 31, published ~Feb 14
        ("Q4", "03-31", "05-25")  # Q4 ends Mar 31, published ~May 25
    ]
    
    symbols = [c["symbol"] for c in COMPANY_MASTER_SEEDS]
    
    for yr in years:
        for q_name, end_str, pub_str in quarters:
            fiscal_period = f"{q_name}_FY{yr}"
            period_end = pd.to_datetime(f"{yr}-{end_str}").date()
            
            # Pub year logic: Q3 published next cal year, Q4 published next cal year
            pub_year = yr if q_name in ["Q1", "Q2", "Q3"] else yr
            if q_name == "Q3":
                pub_date = pd.to_datetime(f"{yr+1}-{pub_str}").date()
            else:
                pub_date = pd.to_datetime(f"{pub_year}-{pub_str}").date()
                
            # Information effective date: Next trading morning after publication
            effective_date = pub_date + timedelta(days=1)
            
            for sym in symbols:
                # Realistic bank-specific fundamentals range
                is_psu = sym in ["SBIN.NS", "BANKBARODA.NS", "PNB.NS"]
                is_distressed = sym == "YESBANK.NS" and yr >= 2019
                
                roa = np.random.uniform(0.3, 0.9) if is_psu else np.random.uniform(1.2, 2.1)
                if is_distressed:
                    roa = np.random.uniform(-3.5, -0.5)
                    
                roe = roa * np.random.uniform(8.0, 12.0)
                nim = np.random.uniform(2.5, 3.2) if is_psu else np.random.uniform(3.8, 4.6)
                
                gnpa = np.random.uniform(4.5, 9.5) if is_psu else np.random.uniform(1.2, 3.5)
                if is_distressed:
                    gnpa = np.random.uniform(15.0, 28.0)
                    
                nnpa = gnpa * np.random.uniform(0.25, 0.45)
                pcr = (1 - (nnpa / max(gnpa, 0.01))) * 100
                crar = np.random.uniform(12.5, 15.5) if is_psu else np.random.uniform(16.0, 20.0)
                casa = np.random.uniform(38.0, 45.0) if is_psu else np.random.uniform(42.0, 52.0)
                cost_income = np.random.uniform(45.0, 55.0)
                
                eps = np.random.uniform(5.0, 45.0)
                bvps = eps * np.random.uniform(8.0, 15.0)
                total_assets = np.random.uniform(150000, 1200000) if is_psu else np.random.uniform(80000, 800000)
                advances = total_assets * np.random.uniform(0.6, 0.7)
                deposits = total_assets * np.random.uniform(0.75, 0.85)

                obs_id = f"OBS_{sym}_{fiscal_period}"
                company_id = f"CMP_{sym.split('.')[0]}"
                
                records.append({
                    "obs_id": obs_id,
                    "company_id": company_id,
                    "symbol": sym,
                    "fiscal_period": fiscal_period,
                    "reporting_period_end": period_end,
                    "publication_date": pub_date,
                    "effective_date": effective_date,
                    "ingestion_timestamp": pd.to_datetime("2026-10-02 21:00:00"),
                    "roa": float(np.round(roa, 3)),
                    "roe": float(np.round(roe, 3)),
                    "nim": float(np.round(nim, 3)),
                    "net_interest_income": float(np.round(advances * (nim/100), 2)),
                    "gross_npa": float(np.round(advances * (gnpa/100), 2)),
                    "net_npa": float(np.round(advances * (nnpa/100), 2)),
                    "gnpa_ratio": float(np.round(gnpa, 3)),
                    "nnpa_ratio": float(np.round(nnpa, 3)),
                    "provision_coverage_ratio": float(np.round(pcr, 3)),
                    "crar": float(np.round(crar, 3)),
                    "tier1_ratio": float(np.round(crar * 0.85, 3)),
                    "casa_ratio": float(np.round(casa, 3)),
                    "credit_deposit_ratio": float(np.round((advances/deposits)*100, 3)),
                    "eps": float(np.round(eps, 2)),
                    "book_value_per_share": float(np.round(bvps, 2)),
                    "cost_to_income_ratio": float(np.round(cost_income, 3)),
                    "total_assets": float(np.round(total_assets, 2)),
                    "advances": float(np.round(advances, 2)),
                    "deposits": float(np.round(deposits, 2)),
                    "source": "FIXTURE_INGESTION",
                    "source_doc": "Quarterly_Result_Filing.pdf",
                    "is_revised": False
                })

    return pd.DataFrame(records)
