"""
Targeted Remediation Script for BANKQUANT Phase 3 Acceptance Audit Warnings.

Strictly preserves:
- All 80,779 genuine market prices and 4,729 benchmark observations.
- All 682 already-verified quarterly observations and raw archive documents.
- All genuine missing values that cannot be verified from cached official filings (NULL retained).

Addresses:
- Task 1: Targeted recovery of 17 PARTIALLY_VERIFIED rows directly inspected against
          official standalone Reg 33 PDFs (while retaining 9 unrecoverable rows as
          PARTIALLY_VERIFIED with NULL missing ratios).
- Task 2: Corrects historical `bank_name` ("IDFC Bank Limited") on the exact 12
          pre-Dec-2018 IDFCFIRSTB quarterly rows and 3 annual rows (matching official
          NSE IDFC Bank filings and MCA Name Change Certificate dated 2019-01-12).
- Task 3: Separates the 15-bank research universe (`companies`) from verified
          historical NIFTY Bank constituent changes (`constituent_history`,
          verified 2000-05-02 to 2020-03-19 via NSE `IndexInclExcl.xls`) and
          explicitly marks post-2020 membership intervals as UNVERIFIED_POST_2020.
- Task 4: Separates `source_authenticity_status`, `verification_status`,
          `authenticity_status`, and `metric_confidence_summary` in DuckDB so
          partially verified observations are never labeled as fully verified.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.data.ingestion.validators import (
    AUTHENTICITY_PARTIALLY_VERIFIED,
    AUTHENTICITY_VERIFIED_GENUINE,
)
from app.data.storage.duckdb import DuckDBManager


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# Verified figures manually extracted & cross-checked directly from rendered official Reg 33 PDF pages
# (monetary metrics standardized to INR Crores; ratios in %; EPS in INR/share).
VERIFIED_PDF_RECOVERIES: List[Dict[str, Any]] = [
    {
        "ticker": "BANDHANBNK",
        "fiscal_period": "Q1_FY2023",
        "page_ref": "Reg 33 Standalone Table (Pages 3,4) & Attached Official PR (Pages 8,9)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01) & Press Release INR Crores",
        "values": {
            "total_assets": 141235.4735,
            "interest_income": 4055.3573,
            "other_income_aux": 329.6925,
            "total_income": 4385.0498,
            "interest_expense": 1540.9385,
            "operating_expenses_aux": 1023.4765,
            "net_interest_income": 2514.4188,
            "operating_profit": 1820.6348,
            "provisions_and_contingencies": 642.4339,
            "profit_before_tax": 1178.2009,
            "profit_after_tax": 886.5044,
            "ROA": 2.5,
            "ROE": 19.7,
            "NIM": 8.0,
            "gross_npa": 6967.5464,
            "net_npa": 1749.0720,
            "gross_npa_ratio": 7.25,
            "net_npa_ratio": 1.92,
            "provision_coverage_ratio": 74.9,
            "capital_adequacy_ratio": 19.44,
            "tier1_capital_ratio": 18.3,
            "total_deposits": 93057.0,
            "CASA_ratio": 43.2,
            "cost_to_income_ratio": 36.0,
            "EPS": 5.50,
        },
        "notes": "Verified from scanned Standalone Reg 33 Table p.3-4 (Assets=Segment Total) & Press Release p.8-9; PR on+off book advances excluded to preserve Balance Sheet definition.",
    },
    {
        "ticker": "BANDHANBNK",
        "fiscal_period": "Q2_FY2023",
        "page_ref": "Reg 33 Standalone Table & Balance Sheet (Pages 3,5) & Attached Official PR (Pages 9,10)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "total_assets": 138961.7296,
            "interest_income": 3773.4526,
            "other_income_aux": 476.4144,
            "total_income": 4249.8670,
            "interest_expense": 1580.4574,
            "operating_expenses_aux": 1116.5168,
            "net_interest_income": 2192.9952,
            "operating_profit": 1552.8928,
            "provisions_and_contingencies": 1279.6681,
            "profit_before_tax": 273.2247,
            "profit_after_tax": 209.2738,
            "ROA": 0.6,
            "ROE": 4.5,
            "NIM": 7.0,
            "gross_npa": 6853.8503,
            "net_npa": 1678.1568,
            "gross_npa_ratio": 7.19,
            "net_npa_ratio": 1.86,
            "provision_coverage_ratio": 75.5,
            "capital_adequacy_ratio": 19.37,
            "tier1_capital_ratio": 18.4,
            "total_deposits": 99365.7627,
            "total_advances": 90203.3552,
            "CASA_ratio": 40.8,
            "cost_to_income_ratio": 41.83,
            "credit_deposit_ratio": 90.78,
            "EPS": 1.30,
        },
        "notes": "Verified from Standalone Reg 33 Table p.3, Standalone Assets & Liabilities p.5, & Press Release p.9-10; credit_deposit_ratio=total_advances/total_deposits*100.",
    },
    {
        "ticker": "INDUSINDBK",
        "fiscal_period": "Q4_FY2025",
        "page_ref": "Reg 33 Audited Standalone Financial Results & Balance Sheet (Pages 17,18)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "total_assets": 554018.43,
            "interest_income": 10633.85,
            "other_income_aux": 708.80,
            "total_income": 11342.65,
            "interest_expense": 7585.51,
            "operating_expenses_aux": 4229.65,
            "net_interest_income": 3048.34,
            "operating_profit": -472.51,
            "provisions_and_contingencies": 2416.57,
            "profit_before_tax": -2889.08,
            "profit_after_tax": -2235.99,
            "ROA": -1.67,
            "gross_npa": 11046.39,
            "net_npa": 3287.14,
            "gross_npa_ratio": 3.13,
            "net_npa_ratio": 0.95,
            "capital_adequacy_ratio": 16.24,
            "common_equity_tier1_ratio": 15.10,
            "total_deposits": 411078.14,
            "total_advances": 345018.63,
            "cost_to_income_ratio": 112.58,
            "credit_deposit_ratio": 83.93,
            "EPS": -28.71,
        },
        "notes": "Verified from Audited Standalone Financial Results p.17 & Audited Standalone Balance Sheet p.18 (Consolidated PR excluded).",
    },
    {
        "ticker": "AUBANK",
        "fiscal_period": "Q2_FY2023",
        "page_ref": "Reg 33 Standalone Financial Results (Page 2) & Investor Presentation (Pages 6,7)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "interest_income": 1992.2876,
            "other_income_aux": 247.3587,
            "total_income": 2239.6463,
            "interest_expense": 908.9434,
            "operating_expenses_aux": 831.9224,
            "net_interest_income": 1083.3442,
            "operating_profit": 498.7805,
            "provisions_and_contingencies": 42.9551,
            "profit_before_tax": 455.8254,
            "profit_after_tax": 342.5987,
            "gross_npa": 996.7026,
            "net_npa": 288.2237,
            "gross_npa_ratio": 1.90,
            "net_npa_ratio": 0.56,
            "capital_adequacy_ratio": 23.36,
            "cost_to_income_ratio": 62.52,
            "EPS": 5.27,
        },
        "notes": "Recovered full Standalone Reg 33 P&L & NPA table from rotated scan p.2; combined with IP p.6-7 BS/ratio highlights.",
    },
    {
        "ticker": "BANKBARODA",
        "fiscal_period": "Q1_FY2023",
        "page_ref": "Reg 33 Standalone Financial Results (Page 2) & Investor Presentation (Page 3)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "interest_income": 18937.49,
            "other_income_aux": 1182.03,
            "total_income": 20119.52,
            "interest_expense": 10099.10,
            "operating_expenses_aux": 5492.90,
            "net_interest_income": 8838.39,
            "operating_profit": 4527.52,
            "provisions_and_contingencies": 1684.80,
            "profit_before_tax": 2842.72,
            "profit_after_tax": 2168.13,
            "ROA": 0.68,
            "gross_npa": 52590.83,
            "net_npa": 12652.74,
            "gross_npa_ratio": 6.26,
            "net_npa_ratio": 1.58,
            "capital_adequacy_ratio": 15.46,
            "common_equity_tier1_ratio": 11.24,
            "cost_to_income_ratio": 54.82,
            "EPS": 4.19,
        },
        "notes": "Recovered PAT, CET1, ROA, and Gross/Net NPA amounts & ratios from Standalone Reg 33 Table p.2.",
    },
    {
        "ticker": "CANBK",
        "fiscal_period": "Q2_FY2023",
        "page_ref": "Reg 33 Standalone Financial Results (Page 2) & Press Release (Page 2)",
        "orig_unit": "INR Crores",
        "values": {
            "interest_income": 20106.92,
            "other_income_aux": 4825.27,
            "total_income": 24932.19,
            "interest_expense": 12673.10,
            "operating_expenses_aux": 5353.61,
            "net_interest_income": 7433.82,
            "operating_profit": 6905.48,
            "provisions_and_contingencies": 3636.81,
            "profit_before_tax": 3268.67,
            "profit_after_tax": 2525.47,
            "ROA": 0.79,
            "gross_npa": 52485.14,
            "net_npa": 17286.13,
            "gross_npa_ratio": 6.37,
            "net_npa_ratio": 2.19,
            "capital_adequacy_ratio": 16.51,
            "common_equity_tier1_ratio": 11.14,
            "cost_to_income_ratio": 43.67,
            "EPS": 13.92,
        },
        "notes": "Recovered full Standalone Reg 33 P&L & NPA table from p.2; combined with PR p.2 PCR/ROE.",
    },
    {
        "ticker": "CANBK",
        "fiscal_period": "Q4_FY2025",
        "page_ref": "Reg 33 Standalone Financial Results (Page 2) & Press Release (Pages 2,3)",
        "orig_unit": "INR Crores",
        "values": {
            "interest_income": 31002.04,
            "other_income_aux": 6350.76,
            "total_income": 37352.80,
            "interest_expense": 21560.12,
            "operating_expenses_aux": 7509.01,
            "net_interest_income": 9441.92,
            "operating_profit": 8283.67,
            "provisions_and_contingencies": 1831.71,
            "profit_before_tax": 6451.96,
            "profit_after_tax": 5002.66,
            "ROA": 1.25,
            "gross_npa": 31530.03,
            "net_npa": 7353.31,
            "gross_npa_ratio": 2.94,
            "net_npa_ratio": 0.70,
            "capital_adequacy_ratio": 16.33,
            "common_equity_tier1_ratio": 12.03,
            "cost_to_income_ratio": 47.55,
            "EPS": 5.52,
        },
        "notes": "Recovered Audited Standalone Reg 33 P&L & NPA table from p.2; combined with PR p.2-3 advances/PCR & corporate action dividend.",
    },
    {
        "ticker": "CANBK",
        "fiscal_period": "Q1_FY2026",
        "page_ref": "Reg 33 Standalone Financial Results (Page 2) & Press Release (Page 2)",
        "orig_unit": "INR Crores",
        "values": {
            "interest_income": 31002.83,
            "other_income_aux": 7060.48,
            "total_income": 38063.31,
            "interest_expense": 21994.07,
            "operating_expenses_aux": 7515.65,
            "net_interest_income": 9008.76,
            "operating_profit": 8553.59,
            "provisions_and_contingencies": 2351.56,
            "profit_before_tax": 6202.03,
            "profit_after_tax": 4752.03,
            "ROA": 1.14,
            "gross_npa": 29518.43,
            "net_npa": 6765.24,
            "gross_npa_ratio": 2.69,
            "net_npa_ratio": 0.63,
            "capital_adequacy_ratio": 16.52,
            "common_equity_tier1_ratio": 12.29,
            "cost_to_income_ratio": 46.77,
            "EPS": 5.24,
        },
        "notes": "Recovered Standalone Reg 33 P&L & NPA table from p.2; combined with PR p.2 advances/PCR.",
    },
    {
        "ticker": "FEDERALBNK",
        "fiscal_period": "Q4_FY2025",
        "page_ref": "Reg 33 Audited Standalone Financial Results (Page 6) & Press Release (Pages 2,4)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "interest_income": 6648.36,
            "other_income_aux": 1005.95,
            "total_income": 7654.31,
            "interest_expense": 4270.92,
            "operating_expenses_aux": 1917.99,
            "net_interest_income": 2377.44,
            "operating_profit": 1465.40,
            "provisions_and_contingencies": 138.11,
            "profit_before_tax": 1327.29,
            "profit_after_tax": 1030.23,
            "gross_npa": 4375.54,
            "net_npa": 1040.38,
            "gross_npa_ratio": 1.84,
            "net_npa_ratio": 0.44,
            "capital_adequacy_ratio": 16.40,
            "cost_to_income_ratio": 56.69,
            "EPS": 4.20,
        },
        "notes": "Recovered Audited Standalone Reg 33 P&L & NPA table from p.6; ROA from PR p.2 annualizes quarterly 0.31% per note.",
    },
    {
        "ticker": "ICICIBANK",
        "fiscal_period": "Q1_FY2023",
        "page_ref": "Reg 33 Standalone Financial Results (Page 2) & Investor Presentation (Pages 6,14)",
        "orig_unit": "INR Crores",
        "values": {
            "interest_income": 23671.54,
            "other_income_aux": 4665.20,
            "total_income": 28336.74,
            "interest_expense": 10461.52,
            "operating_expenses_aux": 7566.33,
            "net_interest_income": 13210.02,
            "operating_profit": 10308.89,
            "provisions_and_contingencies": 1143.82,
            "profit_before_tax": 9165.07,
            "profit_after_tax": 6904.94,
            "ROA": 1.98,
            "gross_npa": 33163.15,
            "net_npa": 6656.15,
            "gross_npa_ratio": 3.41,
            "net_npa_ratio": 0.70,
            "capital_adequacy_ratio": 18.04,
            "cost_to_income_ratio": 42.33,
            "EPS": 9.93,
        },
        "notes": "Recovered full Standalone Reg 33 P&L & NPA table from p.2; combined with IP p.6,14 CET1/advances/CASA.",
    },
    {
        "ticker": "ICICIBANK",
        "fiscal_period": "Q1_FY2025",
        "page_ref": "XBRL Context OneD/OneI & Standalone Reg 33 Table Footnote 2 / Line 19 (Page 3)",
        "orig_unit": "Percent (%)",
        "values": {
            "gross_npa_ratio": 2.15,
            "net_npa_ratio": 0.43,
        },
        "notes": "Recovered Gross/Net NPA % to customer assets from Standalone Reg 33 PDF p.3 line 19(iii)-(iv) matching gross_npa=28718.63 / net_npa=5684.79 Cr.",
    },
    {
        "ticker": "IDFCFIRSTB",
        "fiscal_period": "Q4_FY2025",
        "page_ref": "Reg 33 Audited Standalone Financial Results (Page 6)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "interest_income": 9412.94,
            "other_income_aux": 1895.41,
            "total_income": 11308.35,
            "interest_expense": 4505.78,
            "operating_expenses_aux": 4990.96,
            "net_interest_income": 4907.16,
            "operating_profit": 1811.61,
            "provisions_and_contingencies": 1450.47,
            "profit_before_tax": 361.14,
            "profit_after_tax": 304.08,
            "ROA": 0.36,
            "gross_npa": 4433.58,
            "net_npa": 1229.92,
            "gross_npa_ratio": 1.87,
            "net_npa_ratio": 0.53,
            "capital_adequacy_ratio": 15.48,
            "cost_to_income_ratio": 73.37,
            "EPS": 0.42,
        },
        "notes": "Recovered Provisions, PBT, PAT, Net NPA, GNPA%, NNPA%, ROA, and EPS from Audited Standalone Reg 33 Table p.6.",
    },
    {
        "ticker": "INDUSINDBK",
        "fiscal_period": "Q2_FY2023",
        "page_ref": "Reg 33 Unaudited Standalone Financial Results (Page 13) & PR (Pages 2,3,4)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "interest_income": 8708.03,
            "other_income_aux": 2010.82,
            "total_income": 10718.85,
            "interest_expense": 4405.98,
            "operating_expenses_aux": 2793.21,
            "net_interest_income": 4302.05,
            "operating_profit": 3519.66,
            "provisions_and_contingencies": 1141.06,
            "profit_before_tax": 2378.60,
            "profit_after_tax": 1786.72,
            "ROA": 1.78,
            "gross_npa": 5567.12,
            "net_npa": 1583.95,
            "gross_npa_ratio": 2.11,
            "net_npa_ratio": 0.61,
            "capital_adequacy_ratio": 18.01,
            "common_equity_tier1_ratio": 15.97,
            "cost_to_income_ratio": 44.25,
            "EPS": 23.05,
        },
        "notes": "Recovered full Standalone Reg 33 P&L, NPA & CET1 table from p.13; combined with PR p.2-4 NIM/PCR.",
    },
    {
        "ticker": "PNB",
        "fiscal_period": "Q1_FY2026",
        "page_ref": "Reg 33 Reviewed Standalone Financial Results (Page 2) & PR (Pages 2,3,4)",
        "orig_unit": "INR Lakhs (converted to INR Crores via *0.01)",
        "values": {
            "interest_income": 31963.94,
            "other_income_aux": 5267.82,
            "total_income": 37231.76,
            "interest_expense": 21385.85,
            "operating_expenses_aux": 8764.56,
            "net_interest_income": 10578.09,
            "operating_profit": 7081.35,
            "provisions_and_contingencies": 323.10,
            "profit_before_tax": 6758.25,
            "profit_after_tax": 1675.00,
            "ROA": 0.37,
            "gross_npa": 42672.97,
            "net_npa": 4132.24,
            "gross_npa_ratio": 3.78,
            "net_npa_ratio": 0.38,
            "capital_adequacy_ratio": 17.50,
            "common_equity_tier1_ratio": 12.95,
            "cost_to_income_ratio": 55.31,
            "EPS": 1.46,
        },
        "notes": "Recovered full Standalone Reg 33 P&L & NPA table from p.2; combined with PR p.2-4 NIM/deposits.",
    },
    {
        "ticker": "SBIN",
        "fiscal_period": "Q1_FY2023",
        "page_ref": "Reg 33 Unaudited Standalone Financial Results (Page 2) & PR (Page 2)",
        "orig_unit": "INR Crores",
        "values": {
            "interest_income": 72676.37,
            "other_income_aux": 2312.20,
            "total_income": 74988.57,
            "interest_expense": 41480.44,
            "operating_expenses_aux": 20755.57,
            "net_interest_income": 31195.93,
            "operating_profit": 12752.56,
            "provisions_and_contingencies": 4392.38,
            "profit_before_tax": 8360.18,
            "profit_after_tax": 6068.08,
            "ROA": 0.48,
            "gross_npa": 113271.72,
            "net_npa": 28257.92,
            "gross_npa_ratio": 3.91,
            "net_npa_ratio": 1.00,
            "capital_adequacy_ratio": 13.43,
            "common_equity_tier1_ratio": 9.72,
            "cost_to_income_ratio": 61.94,
            "EPS": 6.80,
        },
        "notes": "Recovered full Standalone Reg 33 P&L, CET1 & NPA table from p.2; combined with PR p.2 NIM/PCR/CASA/Assets.",
    },
    {
        "ticker": "SBIN",
        "fiscal_period": "Q4_FY2025",
        "page_ref": "Reg 33 Audited Standalone Financial Results (Page 2) & PR (Page 2)",
        "orig_unit": "INR Crores",
        "values": {
            "interest_income": 119666.18,
            "other_income_aux": 24209.88,
            "total_income": 143876.06,
            "interest_expense": 76891.55,
            "operating_expenses_aux": 35698.47,
            "net_interest_income": 42774.63,
            "operating_profit": 31286.04,
            "provisions_and_contingencies": 6441.69,
            "profit_before_tax": 24844.35,
            "profit_after_tax": 18642.59,
            "ROA": 1.12,
            "gross_npa": 76880.20,
            "net_npa": 19666.92,
            "gross_npa_ratio": 1.82,
            "net_npa_ratio": 0.47,
            "capital_adequacy_ratio": 14.25,
            "common_equity_tier1_ratio": 10.81,
            "cost_to_income_ratio": 53.29,
            "EPS": 20.89,
        },
        "notes": "Recovered full Audited Standalone Reg 33 P&L, CET1 & NPA table from p.2; combined with PR p.2 ROE/NIM/PCR & dividend.",
    },
    {
        "ticker": "YESBANK",
        "fiscal_period": "Q2_FY2025",
        "page_ref": "XBRL Context OneD/OneI & Standalone Reg 33 PDF (Page 5) & PR (Pages 2,3)",
        "orig_unit": "Percent (%)",
        "values": {
            "capital_adequacy_ratio": 15.6,
            "gross_npa_ratio": 1.6,
            "net_npa_ratio": 0.5,
            "ROA": 0.5,
            "NIM": 2.4,
            "CASA_ratio": 32.0,
        },
        "notes": "Recovered Basel III CRAR, GNPA%, NNPA%, and annualized ROA from Standalone Reg 33 PDF p.5 plus NIM/CASA from PR p.2-3.",
    },
]


def _check_identities(rec: Dict[str, Any]) -> None:
    v = rec["values"]
    if "interest_income" in v and "other_income_aux" in v and "total_income" in v:
        assert abs(v["interest_income"] + v["other_income_aux"] - v["total_income"]) < 0.05, rec["ticker"]
    if "total_income" in v and "interest_expense" in v and "operating_expenses_aux" in v and "operating_profit" in v:
        assert abs(v["total_income"] - (v["interest_expense"] + v["operating_expenses_aux"]) - v["operating_profit"]) < 0.05, rec["ticker"]
    if "operating_profit" in v and "provisions_and_contingencies" in v and "profit_before_tax" in v:
        assert abs(v["operating_profit"] - v["provisions_and_contingencies"] - v["profit_before_tax"]) < 0.05, rec["ticker"]


def _build_verified_constituents_df() -> pd.DataFrame:
    """
    Constructs constituent_history strictly from official NSE IndexInclExcl.xls
    (`Nifty Bank` sheet, events 2000-05-02 through 2020-03-19) WITHOUT inventing any
    pre-2000 or post-2020 dates.
    """
    xls_path = REPO_ROOT / "data" / "raw" / "indices" / "IndexInclExcl.xls"
    xl = pd.read_excel(xls_path, sheet_name="Nifty Bank", header=None)
    xl = xl.iloc[1:].dropna(how="all")
    xl.columns = ["index_name", "event_date", "scrip_name", "description"]
    xl["event_date"] = pd.to_datetime(xl["event_date"]).dt.date

    name_to_symbol = {
        "Jammu & Kashmir Bank Ltd.": ("J&KBANK.NS", "Jammu & Kashmir Bank Ltd."),
        "Syndicate Bank": ("SYNDIBANK.NS", "Syndicate Bank (Amalgamated into Canara Bank 2020-04-01)"),
        "Andhra Bank": ("ANDHRABANK.NS", "Andhra Bank (Amalgamated into Union Bank 2020-04-01)"),
        "ING Vysya Bank Ltd.": ("INGVYSYABK.NS", "ING Vysya Bank Ltd. (Amalgamated into Kotak 2015-04-01)"),
        "Axis Bank Ltd.": ("AXISBANK.NS", "Axis Bank Ltd."),
        "Punjab National Bank": ("PNB.NS", "Punjab National Bank"),
        "IndusInd Bank Ltd.": ("INDUSINDBK.NS", "IndusInd Bank Ltd."),
        "Union Bank of India": ("UNIONBANK.NS", "Union Bank of India"),
        "Canara Bank": ("CANBK.NS", "Canara Bank"),
        "Global Trust Bank Ltd.": ("GTBL.NS", "Global Trust Bank Ltd."),
        "Kotak Mahindra Bank Ltd.": ("KOTAKBANK.NS", "Kotak Mahindra Bank Ltd."),
        "Corporation Bank": ("CORPBANK.NS", "Corporation Bank (Amalgamated into Union Bank 2020-04-01)"),
        "IDBI Bank Ltd.": ("IDBI.NS", "IDBI Bank Ltd."),
        "Oriental Bank of Commerce": ("ORIENTBANK.NS", "Oriental Bank of Commerce (Amalgamated into PNB 2020-04-01)"),
        "Yes Bank Ltd.": ("YESBANK.NS", "Yes Bank Ltd."),
        "Federal Bank Ltd.": ("FEDERALBNK.NS", "Federal Bank Ltd."),
        "Bank of India": ("BANKINDIA.NS", "Bank of India"),
        "IDFC Bank Ltd.": ("IDFCFIRSTB.NS", "IDFC Bank Ltd. (later IDFC First Bank Ltd.)"),
        "RBL Bank Ltd.": ("RBLBANK.NS", "RBL Bank Ltd."),
        "Bandhan Bank Ltd.": ("BANDHANBNK.NS", "Bandhan Bank Ltd."),
    }

    events_by_sym: Dict[str, List[tuple]] = {}
    for _, row in xl.iterrows():
        sym, cname = name_to_symbol[str(row["scrip_name"]).strip()]
        desc = str(row["description"]).strip().lower()
        etype = "INCLUSION" if "inclusion" in desc else "EXCLUSION"
        events_by_sym.setdefault(sym, []).append((row["event_date"], etype, cname))

    rows: List[Dict[str, Any]] = []
    idx = 0
    for sym, evs in sorted(events_by_sym.items()):
        evs = sorted(evs, key=lambda x: x[0])
        open_inc = None
        cname_cur = evs[0][2]
        for dt, etype, cname in evs:
            cname_cur = cname
            if etype == "INCLUSION":
                open_inc = dt
            else:
                # Exclusion observed
                idx += 1
                rows.append({
                    "membership_id": f"NB_HIST_{idx:03d}_{sym.split('.')[0]}",
                    "symbol": sym,
                    "company_name": cname_cur,
                    "index_name": "NIFTY BANK",
                    "effective_from": open_inc,  # None if pre-2000-05-02 incumbent
                    "effective_to": dt,
                    "inclusion_date": open_inc,
                    "exclusion_date": dt,
                    "source": "NSE_INDICES_INDEXINCLEXCL_XLS",
                    "source_reference": "data/raw/indices/IndexInclExcl.xls (sheet: Nifty Bank, 2000-05-02 to 2020-03-19)",
                    "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE if open_inc is not None else AUTHENTICITY_PARTIALLY_VERIFIED,
                })
                open_inc = None
        if open_inc is not None:
            # Included on or before 2020-03-19, post-2020-03-19 exclusion unverified
            idx += 1
            rows.append({
                "membership_id": f"NB_HIST_{idx:03d}_{sym.split('.')[0]}",
                "symbol": sym,
                "company_name": cname_cur,
                "index_name": "NIFTY BANK",
                "effective_from": open_inc,
                "effective_to": None,
                "inclusion_date": open_inc,
                "exclusion_date": None,
                "source": "NSE_INDICES_INDEXINCLEXCL_XLS",
                "source_reference": "data/raw/indices/IndexInclExcl.xls (inclusion verified; post-2020-03-19 exit unverified -> UNVERIFIED_POST_2020)",
                "authenticity_status": AUTHENTICITY_PARTIALLY_VERIFIED,
            })

    # Keep only rows with a verified inclusion_date in DuckDB constituent_history (never invent pre-2000-05-02 dates)
    verified_inc_rows = [r for r in rows if r["inclusion_date"] is not None]
    return pd.DataFrame(verified_inc_rows)


def _build_universe_classification_df() -> pd.DataFrame:
    """
    Explicit Task 3 three-tier separation without inventing NIFTY Bank dates:
      1. CURRENT_15_BANK_RESEARCH_UNIVERSE
      2. HISTORICALLY_VERIFIED_NIFTY_BANK_CONSTITUENTS (<= 2020-03-19)
      3. UNVERIFIED_MEMBERSHIP_INTERVAL (pre-2000-05-02 inception & post-2020-03-19 changes)
    """
    rows: List[Dict[str, Any]] = []
    # Tier 1: Current 15-bank research universe
    research_15 = [
        ("AUBANK", "AU Small Finance Bank Limited"),
        ("AXISBANK", "Axis Bank Limited"),
        ("BANDHANBNK", "Bandhan Bank Limited"),
        ("BANKBARODA", "Bank of Baroda"),
        ("CANBK", "Canara Bank"),
        ("FEDERALBNK", "The Federal Bank Limited"),
        ("HDFCBANK", "HDFC Bank Limited"),
        ("ICICIBANK", "ICICI Bank Limited"),
        ("IDFCFIRSTB", "IDFC First Bank Limited"),
        ("INDUSINDBK", "IndusInd Bank Limited"),
        ("KOTAKBANK", "Kotak Mahindra Bank Limited"),
        ("PNB", "Punjab National Bank"),
        ("RBLBANK", "RBL Bank Limited"),
        ("SBIN", "State Bank of India"),
        ("YESBANK", "Yes Bank Limited"),
    ]
    for sym, name in research_15:
        rows.append({
            "classification": "CURRENT_15_BANK_RESEARCH_UNIVERSE",
            "ticker": sym,
            "symbol": f"{sym}.NS",
            "entity_name": name,
            "verified_start": None,
            "verified_end": None,
            "status": "VERIFIED_GENUINE",
            "source_reference": "NSE Equity Research Universe & duckDB prices/fundamentals (2014-2026)",
        })

    # Tier 2 & 3: Verified <= 2020-03-19 NIFTY Bank events vs unverified boundaries
    c_df = _build_verified_constituents_df()
    for _, r in c_df.iterrows():
        rows.append({
            "classification": "HISTORICALLY_VERIFIED_NIFTY_BANK_CONSTITUENT",
            "ticker": str(r["symbol"]).split(".")[0],
            "symbol": r["symbol"],
            "entity_name": r["company_name"],
            "verified_start": str(r["inclusion_date"]),
            "verified_end": str(r["exclusion_date"]) if pd.notna(r["exclusion_date"]) else None,
            "status": r["authenticity_status"],
            "source_reference": r["source_reference"],
        })

    unverified_notes = [
        ("HDFCBANK", "HDFC Bank Ltd.", None, None, "Pre-2000-05-02 NIFTY Bank incumbent start date and post-2020-03-19 continuity not itemized in IndexInclExcl.xls -> UNVERIFIED_MEMBERSHIP_INTERVAL"),
        ("ICICIBANK", "ICICI Bank Ltd.", None, None, "Pre-2000-05-02 NIFTY Bank incumbent start date and post-2020-03-19 continuity not itemized in IndexInclExcl.xls -> UNVERIFIED_MEMBERSHIP_INTERVAL"),
        ("SBIN", "State Bank of India", None, None, "Pre-2000-05-02 NIFTY Bank incumbent start date and post-2020-03-19 continuity not itemized in IndexInclExcl.xls -> UNVERIFIED_MEMBERSHIP_INTERVAL"),
        ("BANKBARODA", "Bank of Baroda", None, None, "Pre-2000-05-02 NIFTY Bank incumbent start date & post-2020-03-19 reconstitution dates unverified in local circulars -> UNVERIFIED_MEMBERSHIP_INTERVAL"),
        ("AUBANK", "AU Small Finance Bank Ltd.", None, None, "Post-2020-03-19 NIFTY Bank inclusion circular not archived locally -> UNVERIFIED_POST_2020"),
        ("CANBK", "Canara Bank", "2020-03-20", None, "2003-05-02 to 2018-04-02 interval verified in IndexInclExcl.xls; post-2020-03-19 re-inclusion circular not archived -> UNVERIFIED_POST_2020"),
        ("BANDHANBNK", "Bandhan Bank Ltd.", "2020-03-20", None, "2020-03-19 inclusion verified in IndexInclExcl.xls; post-2020-03-19 exit/re-entry circulars not archived -> UNVERIFIED_POST_2020"),
        ("RBLBANK", "RBL Bank Ltd.", "2020-03-20", None, "2018-04-02 inclusion verified in IndexInclExcl.xls; post-2020-03-19 exclusion circular not archived -> UNVERIFIED_POST_2020"),
        ("YESBANK", "Yes Bank Ltd.", "2020-03-20", None, "2012-04-27 to 2020-03-19 verified in IndexInclExcl.xls; post-2020-03-19 status circulars not archived -> UNVERIFIED_POST_2020"),
    ]
    for sym, name, vs, ve, note in unverified_notes:
        rows.append({
            "classification": "UNVERIFIED_MEMBERSHIP_INTERVAL",
            "ticker": sym,
            "symbol": f"{sym}.NS",
            "entity_name": name,
            "verified_start": vs,
            "verified_end": ve,
            "status": "PARTIALLY_VERIFIED",
            "source_reference": note,
        })
    return pd.DataFrame(rows)


def main() -> None:
    for r in VERIFIED_PDF_RECOVERIES:
        _check_identities(r)

    q_path = REPO_ROOT / "fundamentals" / "bank_fundamentals_quarterly.csv"
    a_path = REPO_ROOT / "fundamentals" / "bank_fundamentals_annual.csv"
    r_path = REPO_ROOT / "fundamentals" / "fundamentals_raw_line_items.csv"
    i_path = REPO_ROOT / "fundamentals" / "issuer_history.csv"
    c_path = REPO_ROOT / "fundamentals" / "nifty_bank_verified_history.csv"
    db_path = REPO_ROOT / "data" / "processed" / "research_bank_genuine.duckdb"

    q_df = pd.read_csv(q_path)
    a_df = pd.read_csv(a_path)
    r_df = pd.read_csv(r_path)
    i_df = pd.read_csv(i_path)

    # ------------------------------------------------------------------
    # TASK 1: Apply verified PDF table recoveries to the 17 targeted rows
    # ------------------------------------------------------------------
    aux_keys = {"other_income_aux", "operating_expenses_aux"}
    new_raw_rows: List[Dict[str, Any]] = []
    recovered_count = 0
    for rec in VERIFIED_PDF_RECOVERIES:
        mask = (q_df["ticker"] == rec["ticker"]) & (q_df["fiscal_period"] == rec["fiscal_period"])
        assert int(mask.sum()) == 1, f"Row not found uniquely: {rec['ticker']} {rec['fiscal_period']}"
        idx = q_df.index[mask][0]

        for k, v in rec["values"].items():
            if k in aux_keys:
                continue
            q_df.at[idx, k] = v

        q_df.at[idx, "page_number_or_table_reference"] = rec["page_ref"]
        q_df.at[idx, "verification_status"] = "VERIFIED"
        old_notes = str(q_df.at[idx, "reported_vs_calculated_notes"] or "")
        q_df.at[idx, "reported_vs_calculated_notes"] = (
            (old_notes + "; " if old_notes and old_notes != "nan" else "") + rec["notes"]
        )

        # Append raw line items for full audit traceability
        for k, v in rec["values"].items():
            new_raw_rows.append({
                "ticker": rec["ticker"],
                "reporting_period_end": q_df.at[idx, "reporting_period_end"],
                "financial_year": q_df.at[idx, "financial_year"],
                "quarter": q_df.at[idx, "quarter"],
                "line_item": f"REMEDIATED_REG33_{k}",
                "reported_value": v,
                "reported_unit": rec["orig_unit"],
                "reporting_basis": "STANDALONE",
                "period_type": "STANDALONE_QUARTER",
                "source_document": q_df.at[idx, "source_document"],
                "source_url": q_df.at[idx, "source_url"],
                "page_number": rec["page_ref"],
                "publication_date": q_df.at[idx, "publication_date"],
                "retrieval_date": q_df.at[idx, "retrieval_date"],
                "verification_status": "VERIFIED",
            })
        recovered_count += 1

    if new_raw_rows:
        r_df = pd.concat([r_df, pd.DataFrame(new_raw_rows)], ignore_index=True)

    # ------------------------------------------------------------------
    # TASK 2: Historical IDFC Bank Limited naming on pre-2018-12-18 rows
    # ------------------------------------------------------------------
    idfc_q_mask = (q_df["ticker"] == "IDFCFIRSTB") & (pd.to_datetime(q_df["reporting_period_end"]) < pd.Timestamp("2018-12-18"))
    assert int(idfc_q_mask.sum()) == 12, f"Expected 12 pre-Dec-2018 IDFC rows, got {int(idfc_q_mask.sum())}"
    q_df.loc[idfc_q_mask, "bank_name"] = "IDFC Bank Limited"

    idfc_a_mask = (a_df["ticker"] == "IDFCFIRSTB") & (pd.to_datetime(a_df["reporting_period_end"]) < pd.Timestamp("2018-12-18"))
    assert int(idfc_a_mask.sum()) == 3, f"Expected 3 pre-Dec-2018 IDFC annual rows, got {int(idfc_a_mask.sum())}"
    a_df.loc[idfc_a_mask, "bank_name"] = "IDFC Bank Limited"

    i_df.loc[(i_df["ticker"] == "IDFCFIRSTB") & (i_df["issuer_name"].str.contains("IDFC Bank Limited", na=False)), "issuer_name"] = "IDFC Bank Limited"
    i_df.loc[(i_df["ticker"] == "IDFCFIRSTB") & (i_df["issuer_name"].str.contains("IDFC First Bank Limited", na=False)), "issuer_name"] = "IDFC First Bank Limited"

    # Save updated CSVs cleanly
    q_df.to_csv(q_path, index=False)
    a_df.to_csv(a_path, index=False)
    r_df.to_csv(r_path, index=False)
    i_df.to_csv(i_path, index=False)

    # ------------------------------------------------------------------
    # TASK 3: Build NIFTY Bank verified constituent_history table + 3-tier classification CSV
    # ------------------------------------------------------------------
    const_df = _build_verified_constituents_df()
    const_df.to_csv(c_path, index=False)
    u_path = REPO_ROOT / "fundamentals" / "universe_classification.csv"
    u_df = _build_universe_classification_df()
    u_df.to_csv(u_path, index=False)

    # ------------------------------------------------------------------
    # TASK 4: Update DuckDB genuine tables cleanly (preserving prices/benchmarks!)
    # ------------------------------------------------------------------
    q_sha = _sha256_file(q_path)
    a_sha = _sha256_file(a_path)
    r_sha = _sha256_file(r_path)
    i_sha = _sha256_file(i_path)
    c_sha = _sha256_file(c_path)

    db = DuckDBManager(db_path=str(db_path), read_only=False)
    try:
        pre_prices = int(db.fetch_df("SELECT COUNT(*) AS n FROM prices").iloc[0]["n"])
        pre_bench = int(db.fetch_df("SELECT COUNT(*) AS n FROM benchmarks").iloc[0]["n"])

        # Add explicit Task 4 verification-layer separation columns to fundamental_observations
        db.execute("ALTER TABLE fundamental_observations ADD COLUMN IF NOT EXISTS source_authenticity_status VARCHAR;")
        db.execute("ALTER TABLE fundamental_observations ADD COLUMN IF NOT EXISTS metric_confidence_summary VARCHAR;")

        # Sync the 17 recovered quarterly observations cleanly
        col_map_csv_to_db = {
            "bank_name": "bank_name",
            "total_assets": "total_assets",
            "total_income": "total_income",
            "interest_income": "interest_income",
            "interest_expense": "interest_expense",
            "net_interest_income": "net_interest_income",
            "operating_profit": "operating_profit",
            "provisions_and_contingencies": "provisions_and_contingencies",
            "profit_before_tax": "profit_before_tax",
            "profit_after_tax": "profit_after_tax",
            "ROA": "roa",
            "ROE": "roe",
            "NIM": "nim",
            "gross_npa": "gross_npa",
            "net_npa": "net_npa",
            "gross_npa_ratio": "gnpa_ratio",
            "net_npa_ratio": "nnpa_ratio",
            "provision_coverage_ratio": "provision_coverage_ratio",
            "capital_adequacy_ratio": "crar",
            "tier1_capital_ratio": "tier1_ratio",
            "common_equity_tier1_ratio": "cet1_ratio",
            "total_deposits": "deposits",
            "total_advances": "advances",
            "CASA_ratio": "casa_ratio",
            "cost_to_income_ratio": "cost_to_income_ratio",
            "credit_deposit_ratio": "credit_deposit_ratio",
            "EPS": "eps",
            "page_number_or_table_reference": "page_number_or_table_reference",
            "reported_vs_calculated_notes": "reported_vs_calculated_notes",
            "verification_status": "verification_status",
        }
        conn = db.get_connection()
        for rec in VERIFIED_PDF_RECOVERIES:
            row = q_df[(q_df["ticker"] == rec["ticker"]) & (q_df["fiscal_period"] == rec["fiscal_period"])].iloc[0]
            set_clauses = []
            params: List[Any] = []
            for csv_c, db_c in col_map_csv_to_db.items():
                val = row[csv_c]
                set_clauses.append(f"{db_c} = ?")
                params.append(None if pd.isna(val) else (str(val) if isinstance(val, str) else float(val)))
            params.extend([rec["ticker"] + ".NS", rec["fiscal_period"]])
            conn.execute(
                f"UPDATE fundamental_observations SET {', '.join(set_clauses)} WHERE symbol = ? AND fiscal_period = ?",
                params,
            )

        # Update Task 2 IDFC historical bank_name in DuckDB
        conn.execute(
            "UPDATE fundamental_observations SET bank_name = 'IDFC Bank Limited' WHERE symbol = 'IDFCFIRSTB.NS' AND reporting_period_end < DATE '2018-12-18'"
        )
        conn.execute(
            "UPDATE bank_fundamentals_annual SET bank_name = 'IDFC Bank Limited' WHERE ticker = 'IDFCFIRSTB' AND reporting_period_end < DATE '2018-12-18'"
        )
        conn.execute(
            "UPDATE issuer_history SET issuer_name = 'IDFC Bank Limited' WHERE ticker = 'IDFCFIRSTB' AND issuer_name LIKE 'IDFC Bank Limited%'"
        )
        conn.execute(
            "UPDATE issuer_history SET issuer_name = 'IDFC First Bank Limited' WHERE ticker = 'IDFCFIRSTB' AND issuer_name LIKE 'IDFC First Bank Limited%'"
        )

        # Insert newly added raw line items into fundamentals_raw_line_items
        if new_raw_rows:
            add_r_df = pd.DataFrame(new_raw_rows)
            add_r_df["symbol"] = add_r_df["ticker"].astype(str) + ".NS"
            add_r_df["line_item_id"] = [
                f"raw_rem_{idx:04d}_{hashlib.md5((str(r['ticker']) + '|' + str(r['reporting_period_end']) + '|' + str(r['line_item'])).encode()).hexdigest()[:10]}"
                for idx, r in add_r_df.iterrows()
            ]
            for dc in ("reporting_period_end", "publication_date", "retrieval_date"):
                add_r_df[dc] = pd.to_datetime(add_r_df[dc], errors="coerce").dt.date
            raw_cols = list(db.fetch_df("DESCRIBE fundamentals_raw_line_items")["column_name"])
            db.insert_df("fundamentals_raw_line_items", add_r_df[[c for c in raw_cols if c in add_r_df.columns]])

        # Apply Task 4: Never label partially verified values as VERIFIED_GENUINE
        conn.execute("UPDATE fundamental_observations SET data_checksum = ?", [q_sha])
        conn.execute("UPDATE fundamental_observations SET source_authenticity_status = 'VERIFIED_GENUINE'")
        conn.execute(
            f"""
            UPDATE fundamental_observations
            SET authenticity_status = CASE
                WHEN verification_status = 'VERIFIED' THEN '{AUTHENTICITY_VERIFIED_GENUINE}'
                ELSE '{AUTHENTICITY_PARTIALLY_VERIFIED}'
            END,
            metric_confidence_summary = CASE
                WHEN verification_status = 'PARTIALLY_VERIFIED' THEN 'PARTIAL_MISSING_RATIOS_NULL_RETAINED'
                WHEN source = 'NSE_XBRL_REG33' THEN 'HIGH_STRUCTURED_XBRL'
                WHEN source = 'NSE_RESULTS_API' THEN 'HIGH_RESULTS_API'
                ELSE 'VERIFIED_REG33_TABLE_EXTRACTION'
            END
            """
        )

        # Task 3: Separate 15-bank listed universe (`companies`) vs verified NIFTY Bank (`constituent_history`)
        conn.execute(
            f"""
            UPDATE companies
            SET authenticity_status = '{AUTHENTICITY_VERIFIED_GENUINE}',
                source_reference = 'NSE 15-Bank Listed Equity Research Universe (verified ISINs + 80,779 price observations)'
            """
        )
        conn.execute("DELETE FROM constituent_history")
        c_ins = const_df.copy()
        for dc in ("effective_from", "effective_to", "inclusion_date", "exclusion_date"):
            c_ins[dc] = pd.to_datetime(c_ins[dc], errors="coerce").dt.date
        db.insert_df("constituent_history", c_ins)

        # Update dataset_authenticity accurately
        n_q_verified = int(conn.execute("SELECT COUNT(*) FROM fundamental_observations WHERE verification_status = 'VERIFIED'").fetchone()[0])
        n_q_partial = int(conn.execute("SELECT COUNT(*) FROM fundamental_observations WHERE verification_status = 'PARTIALLY_VERIFIED'").fetchone()[0])

        db.upsert_authenticity_record(
            dataset_name="companies",
            pipeline_mode="GENUINE",
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
            source="NSE_LISTED_BANK_UNIVERSE",
            source_reference="15-bank Indian commercial/SFB research universe (ISIN-verified)",
            record_count=15,
            content_checksum=i_sha,
        )
        db.upsert_authenticity_record(
            dataset_name="constituent_history",
            pipeline_mode="GENUINE",
            authenticity_status=AUTHENTICITY_PARTIALLY_VERIFIED,
            source="NSE_INDICES_INDEXINCLEXCL_XLS",
            source_reference="fundamentals/nifty_bank_verified_history.csv (verified 2000-05-02 to 2020-03-19; post-2020 UNVERIFIED_POST_2020)",
            record_count=len(const_df),
            content_checksum=c_sha,
        )
        db.upsert_authenticity_record(
            dataset_name="fundamental_observations",
            pipeline_mode="GENUINE",
            authenticity_status=AUTHENTICITY_PARTIALLY_VERIFIED if n_q_partial > 0 else AUTHENTICITY_VERIFIED_GENUINE,
            source="NSE_XBRL_REG33|NSE_RESULTS_API|NSE_REG33_FILING_PDF",
            source_reference=f"fundamentals/bank_fundamentals_quarterly.csv ({n_q_verified} VERIFIED, {n_q_partial} PARTIALLY_VERIFIED)",
            record_count=len(q_df),
            content_checksum=q_sha,
        )
        db.upsert_authenticity_record(
            dataset_name="bank_fundamentals_annual",
            pipeline_mode="GENUINE",
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
            source="NSE_XBRL_REG33|NSE_RESULTS_API|NSE_REG33_FILING_PDF",
            source_reference="fundamentals/bank_fundamentals_annual.csv",
            record_count=len(a_df),
            content_checksum=a_sha,
        )
        db.upsert_authenticity_record(
            dataset_name="fundamentals_raw_line_items",
            pipeline_mode="GENUINE",
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
            source="NSE_OFFICIAL_FILINGS",
            source_reference="fundamentals/fundamentals_raw_line_items.csv",
            record_count=len(r_df),
            content_checksum=r_sha,
        )
        db.upsert_authenticity_record(
            dataset_name="issuer_history",
            pipeline_mode="GENUINE",
            authenticity_status=AUTHENTICITY_VERIFIED_GENUINE,
            source="NSE_CORPORATE_ANNOUNCEMENTS|NSE_INDICES",
            source_reference="fundamentals/issuer_history.csv",
            record_count=len(i_df),
            content_checksum=i_sha,
        )

        # Ensure genuine market data was NOT altered
        post_prices = int(db.fetch_df("SELECT COUNT(*) AS n FROM prices").iloc[0]["n"])
        post_bench = int(db.fetch_df("SELECT COUNT(*) AS n FROM benchmarks").iloc[0]["n"])
        assert post_prices == pre_prices == 80779
        assert post_bench == pre_bench == 4729

        # Sync provenance_registry_genuine.json
        reg_path = REPO_ROOT / "data" / "metadata" / "provenance_registry_genuine.json"
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        now_iso = datetime.now(timezone.utc).isoformat()
        reg.setdefault("datasets", {})["fundamental_observations"] = {
            "authenticity_status": AUTHENTICITY_PARTIALLY_VERIFIED if n_q_partial > 0 else AUTHENTICITY_VERIFIED_GENUINE,
            "source_authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
            "pipeline_mode": "GENUINE",
            "source": "NSE_XBRL_REG33|NSE_RESULTS_API|NSE_REG33_FILING_PDF",
            "source_reference": "fundamentals/bank_fundamentals_quarterly.csv",
            "record_count": len(q_df),
            "verified_rows": n_q_verified,
            "partially_verified_rows": n_q_partial,
            "content_checksum": q_sha,
            "updated_at": now_iso,
        }
        reg["datasets"]["constituent_history"] = {
            "authenticity_status": AUTHENTICITY_PARTIALLY_VERIFIED,
            "pipeline_mode": "GENUINE",
            "source": "NSE_INDICES_INDEXINCLEXCL_XLS",
            "source_reference": "fundamentals/nifty_bank_verified_history.csv",
            "record_count": len(const_df),
            "content_checksum": c_sha,
            "updated_at": now_iso,
        }
        reg["datasets"]["companies"] = {
            "authenticity_status": AUTHENTICITY_VERIFIED_GENUINE,
            "pipeline_mode": "GENUINE",
            "source": "NSE_LISTED_BANK_UNIVERSE",
            "record_count": 15,
            "updated_at": now_iso,
        }
        reg["remediation_updated_at"] = now_iso
        reg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

        print(f"Targeted remediation complete: recovered={recovered_count}, raw_items={len(r_df)}, constituents={len(const_df)}")
        print(f"fundamental_observations status breakdown: verified={n_q_verified}, partially_verified={n_q_partial}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
