"""
Phase 3 Complete Dataset Builder:
1. Parses all cached NSE XBRL XMLs, NSE resultsData2 JSONs, Reg 33 FR PDFs,
   Press Release / Investor Presentation PDFs, and NSE Corporate Actions.
2. Enforces strict standalone vs consolidated separation, Indian FY mapping,
   issuer-history boundaries, cumulative-vs-standalone tracking, unit traceability,
   and NSE-calendar point-in-time effective dates.
3. Exports all required CSVs:
   - fundamentals/bank_fundamentals_quarterly.csv
   - fundamentals/bank_fundamentals_annual.csv
   - fundamentals/fundamentals_raw_line_items.csv
   - fundamentals/issuer_history.csv
   - provenance/fundamentals_source_manifest.csv
"""

from __future__ import annotations

from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from app.fundamentals.extractor import (
    parse_cash_dividends,
    parse_date_flex,
    parse_pr_ip_text,
    parse_reg33_fr_text,
    parse_results_data2,
    parse_xbrl_file,
)
from app.fundamentals.indian_fy import get_indian_fy_parts
from app.fundamentals.issuer_history import (
    get_issuer_history_df,
    validate_reporting_period_against_issuer_history,
)
from app.fundamentals.point_in_time import (
    compute_effective_date,
    load_nse_trading_calendar_from_duckdb,
)

RAW = REPO_ROOT / "data" / "raw" / "fundamentals"
FUND_OUT = REPO_ROOT / "fundamentals"
PROV_OUT = REPO_ROOT / "provenance"
FUND_OUT.mkdir(parents=True, exist_ok=True)
PROV_OUT.mkdir(parents=True, exist_ok=True)

RETRIEVAL_DATE = "2026-12-06"

BANKS_META = {
    "AUBANK": ("AU Small Finance Bank Limited", date(2017, 6, 30)),
    "AXISBANK": ("Axis Bank Limited", date(2014, 6, 30)),
    "BANDHANBNK": ("Bandhan Bank Limited", date(2018, 3, 31)),
    "BANKBARODA": ("Bank of Baroda", date(2014, 6, 30)),
    "CANBK": ("Canara Bank", date(2014, 6, 30)),
    "FEDERALBNK": ("The Federal Bank Limited", date(2014, 6, 30)),
    "HDFCBANK": ("HDFC Bank Limited", date(2014, 6, 30)),
    "ICICIBANK": ("ICICI Bank Limited", date(2014, 6, 30)),
    "IDFCFIRSTB": ("IDFC First Bank Limited", date(2015, 12, 31)),
    "INDUSINDBK": ("IndusInd Bank Limited", date(2014, 6, 30)),
    "KOTAKBANK": ("Kotak Mahindra Bank Limited", date(2014, 6, 30)),
    "PNB": ("Punjab National Bank", date(2014, 6, 30)),
    "RBLBANK": ("RBL Bank Limited", date(2016, 9, 30)),
    "SBIN": ("State Bank of India", date(2014, 6, 30)),
    "YESBANK": ("Yes Bank Limited", date(2014, 6, 30)),
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_qends(min_d: date) -> List[date]:
    out = []
    for fy in range(2015, 2028):
        for m, day in [(6, 30), (9, 30), (12, 31), (3, 31)]:
            y = fy - 1 if m in (6, 9, 12) else fy
            d = date(y, m, day)
            if min_d <= d <= date(2026, 9, 30):
                out.append(d)
    return out


def parse_dt_ts(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
        try:
            return datetime.strptime(s.strip(), fmt)
        except ValueError:
            pass
    return None


def main() -> None:
    print("Loading corroborated NSE trading calendar from genuine DuckDB...", flush=True)
    trading_cal = load_nse_trading_calendar_from_duckdb(
        REPO_ROOT / "data" / "processed" / "research_bank_genuine.duckdb"
    )
    print(f"Loaded {len(trading_cal)} NSE trading dates ({trading_cal[0]} .. {trading_cal[-1]}).", flush=True)

    qmap = json.loads((RAW / "quarter_announcement_map.json").read_text(encoding="utf-8"))

    quarterly_rows: List[Dict[str, Any]] = []
    annual_rows: List[Dict[str, Any]] = []
    raw_line_items: List[Dict[str, Any]] = []
    manifest_rows: List[Dict[str, Any]] = []
    seen_manifest_keys = set()

    def add_manifest(
        ticker: str,
        doc_title: str,
        src_url: str,
        pub_date: Optional[str],
        pub_ts: Optional[str],
        rep_period: str,
        doc_type: str,
        page_ref: str,
        local_path: Optional[Path],
        ver_status: str,
    ) -> None:
        mkey = (ticker, rep_period, doc_type, src_url)
        if mkey in seen_manifest_keys:
            return
        seen_manifest_keys.add(mkey)
        checksum = sha256_file(local_path) if (local_path and local_path.exists()) else None
        rel_path = str(local_path.relative_to(REPO_ROOT)) if (local_path and local_path.exists()) else None
        manifest_rows.append({
            "ticker": ticker,
            "document_title": doc_title,
            "source_url": src_url,
            "publication_date": pub_date,
            "publication_timestamp": pub_ts,
            "reporting_period": rep_period,
            "document_type": doc_type,
            "retrieval_date": RETRIEVAL_DATE,
            "page_number_or_table_reference": page_ref,
            "local_file_path": rel_path,
            "sha256_checksum": checksum,
            "verification_status": ver_status,
        })

    for sym, (bank_name, min_qend) in BANKS_META.items():
        print(f"Processing {sym}...", flush=True)
        q_idx = json.loads((RAW / "nse_index" / f"{sym}_quarterly.json").read_text(encoding="utf-8"))
        a_idx = json.loads((RAW / "nse_index" / f"{sym}_annual.json").read_text(encoding="utf-8"))
        i_idx = json.loads((RAW / "nse_index" / f"{sym}_integrated.json").read_text(encoding="utf-8"))
        dividends = parse_cash_dividends(RAW / "nse_corporate_actions" / f"{sym}_corporate_actions.json")

        # Index XBRLs by reporting_period_end (preferring Integrated > legacy latest filing)
        xbrl_by_qend: Dict[date, Tuple[Dict[str, Any], Path, str, Optional[datetime]]] = {}
        xdir = RAW / "nse_xbrl" / sym
        # Map filename -> (url, filing_ts) from indices
        xurl_meta: Dict[str, Tuple[str, Optional[datetime]]] = {}
        for row in q_idx + a_idx:
            if row.get("consolidated") not in ("Non-Consolidated", "Standalone"):
                continue
            xu = row.get("xbrl")
            if xu and not str(xu).endswith("/-"):
                fn = xu.rstrip("/").split("/")[-1]
                ts = parse_dt_ts(row.get("filingDate")) or parse_dt_ts(row.get("broadCastDate"))
                xurl_meta[fn] = (xu, ts)
        for row in i_idx:
            if row.get("type") == "Integrated Filing- Financials" and row.get("consolidated") in ("Standalone", "Non-Consolidated"):
                xu = row.get("xbrl")
                if xu and not str(xu).endswith("/-"):
                    fn = xu.rstrip("/").split("/")[-1]
                    ts = parse_dt_ts(row.get("broadcast_Date")) or parse_dt_ts(row.get("creation_Date"))
                    xurl_meta[fn] = (xu, ts)

        if xdir.exists():
            for xf in sorted(xdir.glob("*.xml")):
                parsed = parse_xbrl_file(xf)
                if not parsed:
                    continue
                qend = parsed["reporting_period_end"]
                xu, xts = xurl_meta.get(xf.name, (f"https://nsearchives.nseindia.in/corporate/xbrl/{xf.name}", None))
                cur = xbrl_by_qend.get(qend)
                # Prefer filings that have standalone quarterly facts and/or Integrated filing
                if cur is None or (len(parsed["quarterly"]) >= len(cur[0]["quarterly"])):
                    xbrl_by_qend[qend] = (parsed, xf, xu, xts)

        # Index resultsData2 by (qend, period_type)
        rd2_q_by_qend: Dict[date, Tuple[Dict[str, Any], Path, str, Optional[datetime]]] = {}
        rd2_a_by_qend: Dict[date, Tuple[Dict[str, Any], Path, str, Optional[datetime]]] = {}
        for row in q_idx:
            if row.get("consolidated") not in ("Non-Consolidated", "Standalone"):
                continue
            seq = str(row.get("seqNumber", "")).strip()
            jp = RAW / "nse_results_data" / sym / f"{seq}.json"
            if not jp.exists():
                continue
            parsed = parse_results_data2(
                jp,
                con_non_con_hint=row.get("consolidated"),
                cumulative_hint=row.get("cumulative"),
                period_hint=row.get("period"),
            )
            if not parsed or parsed["period_type"] != "STANDALONE_QUARTER":
                continue
            qend = parsed["reporting_period_end"]
            ts = parse_dt_ts(row.get("filingDate")) or parse_dt_ts(row.get("broadCastDate"))
            src_url = (
                "https://www.nseindia.com/api/corporates-financial-results-data"
                f"?index=equities&params={row.get('params','')}&seq_id={seq}"
                f"&industry={row.get('industry','')}&ind={row.get('indAs','')}&format={row.get('format','')}"
            )
            rd2_q_by_qend[qend] = (parsed, jp, src_url, ts)

        for row in a_idx:
            if row.get("consolidated") not in ("Non-Consolidated", "Standalone"):
                continue
            seq = str(row.get("seqNumber", "")).strip()
            jp = RAW / "nse_results_data" / sym / f"{seq}.json"
            if not jp.exists():
                continue
            parsed = parse_results_data2(
                jp,
                con_non_con_hint=row.get("consolidated"),
                cumulative_hint=row.get("cumulative"),
                period_hint=row.get("period"),
            )
            if not parsed:
                continue
            qend = parsed["reporting_period_end"]
            ts = parse_dt_ts(row.get("filingDate")) or parse_dt_ts(row.get("broadCastDate"))
            src_url = (
                "https://www.nseindia.com/api/corporates-financial-results-data"
                f"?index=equities&params={row.get('params','')}&seq_id={seq}"
                f"&industry={row.get('industry','')}&ind={row.get('indAs','')}&format={row.get('format','')}"
            )
            rd2_a_by_qend[qend] = (parsed, jp, src_url, ts)

        # Keep track of neighboring interest_income for OCR scale verification
        last_known_ii: Optional[float] = None

        # Process each expected post-listing quarter
        for qend in expected_qends(min_qend):
            if not validate_reporting_period_against_issuer_history(sym, qend):
                continue
            fp, fy_str, q_str = get_indian_fy_parts(qend)
            qmap_entry = qmap.get(f"{sym}|{fp}", {})
            docs_meta = qmap_entry.get("docs", {})

            # Publication timestamp & effective date
            pub_ts = parse_dt_ts(qmap_entry.get("publication_timestamp"))
            if pub_ts is None and qend in xbrl_by_qend:
                pub_ts = xbrl_by_qend[qend][3]
            if pub_ts is None and qend in rd2_q_by_qend:
                pub_ts = rd2_q_by_qend[qend][3]
            pub_date = pub_ts.date() if pub_ts else None
            eff_date = compute_effective_date(pub_date, trading_cal, publication_timestamp=pub_ts) if pub_date else None

            # Gather structured data
            x_tuple = xbrl_by_qend.get(qend)
            d2_tuple = rd2_q_by_qend.get(qend)

            q_vals: Dict[str, float] = {}
            orig_units_set: List[str] = []
            conv_notes: List[str] = []
            calc_notes: List[str] = []
            period_notes: List[str] = []
            primary_source = None
            primary_url = None
            primary_doc = None
            primary_ref = None

            if x_tuple and x_tuple[0]["quarterly"]:
                xp, xf_path, x_url, _ = x_tuple
                q_vals.update(xp["quarterly"])
                orig_units_set.append(xp["rounding"])
                primary_source = "NSE_XBRL_REG33"
                primary_url = x_url
                primary_doc = xf_path.name
                primary_ref = "XBRL Context OneD (3M Standalone) & OneI (Balance Sheet)"
                add_manifest(
                    sym, f"{sym} {fp} Standalone XBRL Filing ({xf_path.name})", x_url,
                    pub_date.isoformat() if pub_date else None,
                    pub_ts.strftime("%Y-%m-%d %H:%M:%S") if pub_ts else None,
                    fp, "XBRL_FILING", "Context OneD/OneI/FourD", xf_path, "VERIFIED"
                )
                # Raw line items from XBRL (OneD, OneI, AND FourD cumulative)
                for item in xp["raw_items"]:
                    raw_line_items.append({
                        "ticker": sym,
                        "reporting_period_end": qend.isoformat(),
                        "financial_year": fy_str,
                        "quarter": q_str,
                        "line_item": item["line_item"],
                        "reported_value": item["reported_value"],
                        "reported_unit": item["reported_unit"],
                        "reporting_basis": "STANDALONE",
                        "period_type": item["period_type"],
                        "source_document": xf_path.name,
                        "source_url": x_url,
                        "page_number": f"XBRL:{item['period_type']}",
                        "publication_date": pub_date.isoformat() if pub_date else None,
                        "retrieval_date": RETRIEVAL_DATE,
                        "verification_status": "VERIFIED",
                    })
            elif d2_tuple:
                dp, jp_path, d2_url, _ = d2_tuple
                q_vals.update(dp["values"])
                orig_units_set.append("INR Lakhs")
                primary_source = "NSE_RESULTS_API"
                primary_url = d2_url
                primary_doc = f"NSE_resultsData2_seq_{jp_path.stem}.json"
                primary_ref = "NSE corporates-financial-results-data (Non-Consolidated, Non-Cumulative)"
                add_manifest(
                    sym, f"{sym} {fp} NSE Financial Results Data (seq {jp_path.stem})", d2_url,
                    pub_date.isoformat() if pub_date else None,
                    pub_ts.strftime("%Y-%m-%d %H:%M:%S") if pub_ts else None,
                    fp, "NSE_RESULTS_DATA", "resultsData2 JSON (Non-Cumulative)", jp_path, "VERIFIED"
                )
                for item in dp["raw_items"]:
                    raw_line_items.append({
                        "ticker": sym,
                        "reporting_period_end": qend.isoformat(),
                        "financial_year": fy_str,
                        "quarter": q_str,
                        "line_item": item["line_item"],
                        "reported_value": item["reported_value"],
                        "reported_unit": item["reported_unit"],
                        "reporting_basis": "STANDALONE",
                        "period_type": item["period_type"],
                        "source_document": primary_doc,
                        "source_url": d2_url,
                        "page_number": "resultsData2",
                        "publication_date": pub_date.isoformat() if pub_date else None,
                        "retrieval_date": RETRIEVAL_DATE,
                        "verification_status": "VERIFIED",
                    })

            if q_vals.get("interest_income"):
                last_known_ii = q_vals["interest_income"]

            # Resolve total_assets from XBRL NetSegmentAssets before PDF fallback
            if "total_assets" not in q_vals and "total_assets_from_segment" in q_vals:
                seg_a = q_vals["total_assets_from_segment"]
                if 10000.0 <= seg_a <= 8000000.0:
                    q_vals["total_assets"] = seg_a
                    calc_notes.append("total_assets=XBRL_NetSegmentAssets(Segment+Unallocable)")

            # Reg 33 FR PDF extraction (mandatory when structured missing; also supplements CRAR/Assets/Deposits/Advances)
            fr_meta = docs_meta.get("FR")
            fr_txt_path = RAW / "pdf_text" / sym / f"{sym}_{fp}_FR.txt"
            fr_pdf_path = RAW / "pdfs" / sym / f"{sym}_{fp}_FR.pdf"
            fr_parsed = None
            if fr_txt_path.exists():
                fr_parsed = parse_reg33_fr_text(fr_txt_path, expected_ii_cr=last_known_ii)
                if fr_meta:
                    add_manifest(
                        sym, f"{sym} {fp} Standalone Reg 33 Financial Results PDF", fr_meta["url"],
                        pub_date.isoformat() if pub_date else None,
                        fr_meta.get("an_dt"), fp, "REG33_PDF",
                        f"Pages {fr_parsed['pages_scanned']}" if fr_parsed else "PDF",
                        fr_pdf_path, "VERIFIED" if fr_parsed else "PARTIALLY_VERIFIED"
                    )

            if fr_parsed:
                fr_vals = fr_parsed["values"]
                if not primary_source:
                    # This quarter came purely from Reg 33 PDF (the 30 structured gaps)
                    q_vals.update(fr_vals)
                    orig_units_set.append(fr_parsed["unit"])
                    primary_source = "NSE_REG33_FILING_PDF"
                    primary_url = fr_meta["url"] if fr_meta else None
                    primary_doc = f"{sym}_{fp}_FR.pdf"
                    pages_str = ",".join(str(p) for p in fr_parsed["pages_scanned"])
                    primary_ref = f"Reg 33 Standalone Table (Pages {pages_str})"
                    for k_fr, v_fr in fr_vals.items():
                        raw_line_items.append({
                            "ticker": sym,
                            "reporting_period_end": qend.isoformat(),
                            "financial_year": fy_str,
                            "quarter": q_str,
                            "line_item": f"FR_PDF_{k_fr}",
                            "reported_value": v_fr,
                            "reported_unit": "INR Crores (normalized from " + fr_parsed["unit"] + ")" if k_fr in {"interest_income","other_income","total_income","interest_expense","operating_expenses","operating_profit","provisions_and_contingencies","profit_before_tax","profit_after_tax","gross_npa","net_npa","total_deposits","total_advances","total_assets"} else "Percent_or_PerShare",
                            "reporting_basis": "STANDALONE",
                            "period_type": "STANDALONE_QUARTER",
                            "source_document": primary_doc,
                            "source_url": primary_url,
                            "page_number": f"Page {fr_parsed['page_refs'].get(k_fr, '')}",
                            "publication_date": pub_date.isoformat() if pub_date else None,
                            "retrieval_date": RETRIEVAL_DATE,
                            "verification_status": "VERIFIED",
                        })
                else:
                    # Supplement missing fields from FR PDF (like capital_adequacy_ratio, deposits, advances, assets, or glitched NPA ratios)
                    for k_fr in ("capital_adequacy_ratio", "total_deposits", "total_advances", "total_assets", "gross_npa_ratio", "net_npa_ratio"):
                        if k_fr in fr_vals:
                            if k_fr not in q_vals:
                                q_vals[k_fr] = fr_vals[k_fr]
                            elif k_fr == "gross_npa_ratio" and q_vals.get("gross_npa", 0) > 50 and q_vals.get("gross_npa_ratio", 0) < 0.1:
                                q_vals["gross_npa_ratio"] = fr_vals[k_fr]
                            elif k_fr == "net_npa_ratio" and q_vals.get("net_npa", 0) > 50 and q_vals.get("net_npa_ratio", 0) < 0.02:
                                q_vals["net_npa_ratio"] = fr_vals[k_fr]

            # Press Release & Investor Presentation Enrichment
            pr_meta = docs_meta.get("PR")
            ip_meta = docs_meta.get("IP")
            pr_txt_path = RAW / "pdf_text" / sym / f"{sym}_{fp}_PR.txt"
            ip_txt_path = RAW / "pdf_text" / sym / f"{sym}_{fp}_IP.txt"
            pr_pdf_path = RAW / "pdfs" / sym / f"{sym}_{fp}_PR.pdf"
            ip_pdf_path = RAW / "pdfs" / sym / f"{sym}_{fp}_IP.pdf"

            pr_parsed = parse_pr_ip_text(pr_txt_path, qend) if pr_txt_path.exists() else {}
            ip_parsed = parse_pr_ip_text(ip_txt_path, qend) if ip_txt_path.exists() else {}

            if pr_meta and pr_pdf_path.exists():
                add_manifest(
                    sym, f"{sym} {fp} Press Release PDF", pr_meta["url"],
                    pub_date.isoformat() if pub_date else None,
                    pr_meta.get("an_dt"), fp, "PRESS_RELEASE_PDF",
                    "Press Release Highlights", pr_pdf_path, "VERIFIED" if pr_parsed else "PARTIALLY_VERIFIED"
                )
            if ip_meta and ip_pdf_path.exists():
                add_manifest(
                    sym, f"{sym} {fp} Investor Presentation PDF", ip_meta["url"],
                    pub_date.isoformat() if pub_date else None,
                    ip_meta.get("an_dt"), fp, "INVESTOR_PRESENTATION_PDF",
                    "Investor Presentation Highlights", ip_pdf_path, "VERIFIED" if ip_parsed else "PARTIALLY_VERIFIED"
                )

            # Merge PR then IP metrics cleanly
            supplemented_refs: List[str] = []
            for src_role, parsed_map, meta_obj in [("PR", pr_parsed, pr_meta), ("IP", ip_parsed, ip_meta)]:
                if not parsed_map:
                    continue
                doc_name = f"{sym}_{fp}_{src_role}.pdf"
                doc_url = meta_obj["url"] if meta_obj else None
                for k_m, (val_m, pg_m, snip_m) in parsed_map.items():
                    raw_line_items.append({
                        "ticker": sym,
                        "reporting_period_end": qend.isoformat(),
                        "financial_year": fy_str,
                        "quarter": q_str,
                        "line_item": f"{src_role}_{k_m}",
                        "reported_value": val_m,
                        "reported_unit": "INR Crores" if k_m in {"total_deposits", "total_advances", "total_assets"} else ("INR_per_share" if k_m == "book_value_per_share" else "Percent"),
                        "reporting_basis": "STANDALONE",
                        "period_type": "STANDALONE_QUARTER" if k_m not in {"total_deposits", "total_advances", "total_assets", "book_value_per_share", "capital_adequacy_ratio", "tier1_capital_ratio", "common_equity_tier1_ratio", "gross_npa_ratio", "net_npa_ratio", "provision_coverage_ratio", "CASA_ratio"} else "BALANCE_SHEET_INSTANT",
                        "source_document": doc_name,
                        "source_url": doc_url,
                        "page_number": f"Page {pg_m}",
                        "publication_date": pub_date.isoformat() if pub_date else None,
                        "retrieval_date": RETRIEVAL_DATE,
                        "verification_status": "VERIFIED",
                    })
                    # Set metric if missing or if PR provides cleaner reported ratio
                    if k_m in {"NIM", "ROE", "ROA", "CASA_ratio", "cost_to_income_ratio", "provision_coverage_ratio",
                               "capital_adequacy_ratio", "tier1_capital_ratio", "common_equity_tier1_ratio",
                               "book_value_per_share"}:
                        if k_m not in q_vals:
                            q_vals[k_m] = val_m
                            supplemented_refs.append(f"{k_m}:{doc_name}#p.{pg_m}")
                    elif k_m in {"total_deposits", "total_advances", "total_assets"}:
                        if k_m not in q_vals:
                            q_vals[k_m] = val_m
                            supplemented_refs.append(f"{k_m}:{doc_name}#p.{pg_m}")
                    elif k_m in {"gross_npa_ratio", "net_npa_ratio"}:
                        # Replace missing or glitched XBRL NPA ratios
                        cur_npa = q_vals.get(k_m)
                        if cur_npa is None or (k_m == "gross_npa_ratio" and q_vals.get("gross_npa", 0) > 50 and cur_npa < 0.1) or (k_m == "net_npa_ratio" and q_vals.get("net_npa", 0) > 50 and cur_npa < 0.02):
                            q_vals[k_m] = val_m
                            supplemented_refs.append(f"{k_m}:{doc_name}#p.{pg_m}")

            # Resolve total_assets from NetSegmentAssets if still missing
            if "total_assets" not in q_vals and "total_assets_from_segment" in q_vals:
                seg_a = q_vals["total_assets_from_segment"]
                if 10000.0 <= seg_a <= 8000000.0:
                    q_vals["total_assets"] = seg_a
                    calc_notes.append("total_assets=XBRL_NetSegmentAssets(Segment+Unallocable)")

            # Resolve capital_adequacy_ratio from XBRL CapitalAdequacyRatio tag if valid (>8%)
            if "capital_adequacy_ratio" not in q_vals and 8.0 <= q_vals.get("capital_adequacy_ratio_tag", 0) <= 40.0:
                q_vals["capital_adequacy_ratio"] = q_vals["capital_adequacy_ratio_tag"]

            # Enforce regulatory capital hierarchy sanity: Total CRAR >= Tier 1 >= CET1
            crar_v = q_vals.get("capital_adequacy_ratio")
            t1_v = q_vals.get("tier1_capital_ratio")
            cet1_v = q_vals.get("common_equity_tier1_ratio")
            if crar_v is not None and t1_v is not None and crar_v + 0.05 < t1_v:
                q_vals.pop("capital_adequacy_ratio", None)
            if t1_v is not None and cet1_v is not None and t1_v + 0.05 < cet1_v:
                q_vals.pop("tier1_capital_ratio", None)

            # Clean glitched XBRL NPA ratios if no PDF repaired them (set None rather than bogus <0.4%)
            if q_vals.get("gross_npa", 0) > 2000 and q_vals.get("gross_npa_ratio", 99) < 0.35:
                q_vals.pop("gross_npa_ratio", None)
                q_vals.pop("net_npa_ratio", None)
            if q_vals.get("gross_npa", 0) > 50 and q_vals.get("gross_npa_ratio", 99) < 0.1:
                q_vals.pop("gross_npa_ratio", None)
            if q_vals.get("net_npa", 0) > 50 and q_vals.get("net_npa_ratio", 99) < 0.02:
                q_vals.pop("net_npa_ratio", None)

            # Drop sub-segment or unscaled Balance Sheet stocks if implausible vs quarterly Interest Income
            ii_ref = q_vals.get("interest_income")
            if ii_ref and ii_ref > 100.0:
                for bs_k in ("total_assets", "total_deposits", "total_advances"):
                    bs_v = q_vals.get(bs_k)
                    if bs_v is not None and (bs_v < 10.0 * ii_ref or bs_v > 180.0 * ii_ref):
                        q_vals.pop(bs_k, None)

            # Resolve ROA (annualized % convention)
            roa_val = q_vals.get("ROA")
            if roa_val is not None:
                # Check if PR ROA was accidentally unannualized vs PAT*4/Assets
                pat = q_vals.get("profit_after_tax")
                ta = q_vals.get("total_assets")
                if pat is not None and ta and ta > 0:
                    imp_ann = (pat * 4.0 / ta) * 100.0
                    if imp_ann > 0.6 and abs(roa_val * 4.0 - imp_ann) < abs(roa_val - imp_ann) * 0.5:
                        # Reported ROA was unannualized quarterly
                        roa_val = round(roa_val * 4.0, 2)
                        calc_notes.append("ROA=4*reported_quarterly_unannualized_ROA")
                q_vals["ROA"] = roa_val
            elif "roa_raw_tag" in q_vals or "roa_raw" in q_vals:
                raw_r = q_vals.get("roa_raw_tag", q_vals.get("roa_raw"))
                pat = q_vals.get("profit_after_tax")
                ta = q_vals.get("total_assets")
                if raw_r is not None and pat is not None and ta and ta > 0:
                    imp_ann = (pat * 4.0 / ta) * 100.0
                    if abs(raw_r - imp_ann) <= max(0.35, 0.4 * abs(imp_ann)):
                        q_vals["ROA"] = round(raw_r, 2)
                    elif abs(raw_r * 4.0 - imp_ann) <= max(0.35, 0.4 * abs(imp_ann)):
                        q_vals["ROA"] = round(raw_r * 4.0, 2)
                        calc_notes.append("ROA=4*Reg33_quarterly_unannualized_ROA")

            # Calculated Ratios (explicitly documented!)
            if "net_interest_income" not in q_vals:
                ii = q_vals.get("interest_income")
                ie = q_vals.get("interest_expense")
                if ii is not None and ie is not None:
                    q_vals["net_interest_income"] = round(ii - ie, 4)
                    calc_notes.append("net_interest_income=interest_income-interest_expense")

            if "cost_to_income_ratio" not in q_vals:
                opex = q_vals.get("operating_expenses")
                nii = q_vals.get("net_interest_income")
                oi = q_vals.get("other_income")
                if opex is not None and nii is not None and oi is not None and (nii + oi) > 0:
                    c2i = round((opex / (nii + oi)) * 100.0, 2)
                    if 15.0 <= c2i <= 120.0:
                        q_vals["cost_to_income_ratio"] = c2i
                        calc_notes.append("cost_to_income_ratio=operating_expenses/(net_interest_income+other_income)*100")

            if "credit_deposit_ratio" not in q_vals:
                adv = q_vals.get("total_advances")
                dep = q_vals.get("total_deposits")
                if adv is not None and dep is not None and dep > 0:
                    cdr = round((adv / dep) * 100.0, 2)
                    if 25.0 <= cdr <= 165.0:
                        q_vals["credit_deposit_ratio"] = cdr
                        calc_notes.append("credit_deposit_ratio=total_advances/total_deposits*100")

            if "book_value_per_share" not in q_vals:
                cap = q_vals.get("equity_capital")
                res = q_vals.get("reserves_and_surplus")
                paid = q_vals.get("paid_up_equity_capital")
                fv = q_vals.get("face_value")
                if cap is not None and res is not None and paid and fv and paid > 0 and fv > 0:
                    shares_cr = paid / fv
                    bvps = round((cap + res) / shares_cr, 2)
                    if 5.0 <= bvps <= 5000.0:
                        q_vals["book_value_per_share"] = bvps
                        calc_notes.append("book_value_per_share=(Capital+ReservesAndSurplus)/(PaidUpCapital/FaceValue)")

            # Dividend matching: Q4 final dividend typically ex-date Apr-Sep of FY+1; interim matched to quarter window
            div_amt = None
            for d_rec in dividends:
                exd = d_rec["ex_date"]
                days_after = (exd - qend).days
                if d_rec["is_interim"] and 5 <= days_after <= 65:
                    div_amt = (div_amt or 0.0) + d_rec["amount_inr"]
                elif (not d_rec["is_interim"]) and q_str == "Q4" and 20 <= days_after <= 170:
                    div_amt = (div_amt or 0.0) + d_rec["amount_inr"]

            if not primary_source:
                if supplemented_refs:
                    primary_source = "NSE_PRESS_RELEASE_OR_PPT"
                    primary_url = (pr_meta or ip_meta or {}).get("url")
                    primary_doc = f"{sym}_{fp}_{'PR' if pr_parsed else 'IP'}.pdf"
                    primary_ref = "; ".join(supplemented_refs[:4])
                else:
                    # No valid filing extracted for this quarter
                    continue

            # Verification status
            core_count = sum(
                1 for m in ["interest_income", "interest_expense", "net_interest_income", "profit_after_tax", "gross_npa_ratio", "net_npa_ratio"]
                if m in q_vals
            )
            ver_status = "VERIFIED" if (primary_source in {"NSE_XBRL_REG33", "NSE_RESULTS_API", "NSE_REG33_FILING_PDF"} and core_count >= 5) else "PARTIALLY_VERIFIED"

            if not orig_units_set:
                orig_units_set.append("INR Crores / Percent")
            conv_notes.append("All monetary figures standardized to INR Crore (1 INR Crore = 100 INR Lakhs = 1e7 INR); ratios in %.")
            if not period_notes:
                period_notes.append("Direct standalone 3-month quarterly statement (non-cumulative).")

            ref_full = primary_ref or ""
            if supplemented_refs:
                ref_full = (ref_full + " | " if ref_full else "") + "; ".join(supplemented_refs[:6])

            quarterly_rows.append({
                "ticker": sym,
                "symbol": f"{sym}.NS",
                "bank_name": bank_name,
                "reporting_period_end": qend.isoformat(),
                "fiscal_period": fp,
                "financial_year": fy_str,
                "quarter": q_str,
                "publication_date": pub_date.isoformat() if pub_date else None,
                "publication_timestamp": pub_ts.strftime("%Y-%m-%d %H:%M:%S") if pub_ts else None,
                "effective_date": eff_date.isoformat() if eff_date else None,
                "reporting_basis": "STANDALONE",
                "source": primary_source,
                "source_url": primary_url,
                "source_document": primary_doc,
                "page_number_or_table_reference": ref_full,
                "retrieval_date": RETRIEVAL_DATE,
                "verification_status": ver_status,
                # Profitability
                "total_assets": q_vals.get("total_assets"),
                "total_income": q_vals.get("total_income"),
                "interest_income": q_vals.get("interest_income"),
                "interest_expense": q_vals.get("interest_expense"),
                "net_interest_income": q_vals.get("net_interest_income"),
                "operating_profit": q_vals.get("operating_profit"),
                "profit_before_tax": q_vals.get("profit_before_tax"),
                "profit_after_tax": q_vals.get("profit_after_tax"),
                "ROA": q_vals.get("ROA"),
                "ROE": q_vals.get("ROE"),
                "NIM": q_vals.get("NIM"),
                # Asset quality
                "gross_npa": q_vals.get("gross_npa"),
                "net_npa": q_vals.get("net_npa"),
                "gross_npa_ratio": q_vals.get("gross_npa_ratio"),
                "net_npa_ratio": q_vals.get("net_npa_ratio"),
                "provision_coverage_ratio": q_vals.get("provision_coverage_ratio"),
                "provisions_and_contingencies": q_vals.get("provisions_and_contingencies"),
                # Capital adequacy
                "capital_adequacy_ratio": q_vals.get("capital_adequacy_ratio"),
                "tier1_capital_ratio": q_vals.get("tier1_capital_ratio"),
                "common_equity_tier1_ratio": q_vals.get("common_equity_tier1_ratio"),
                # Funding and efficiency
                "total_deposits": q_vals.get("total_deposits"),
                "total_advances": q_vals.get("total_advances"),
                "CASA_ratio": q_vals.get("CASA_ratio"),
                "cost_to_income_ratio": q_vals.get("cost_to_income_ratio"),
                "credit_deposit_ratio": q_vals.get("credit_deposit_ratio"),
                # Per-share
                "EPS": q_vals.get("eps"),
                "book_value_per_share": q_vals.get("book_value_per_share"),
                "dividend_per_share": round(div_amt, 2) if div_amt is not None else None,
                # Notes
                "original_units": "; ".join(dict.fromkeys(orig_units_set)),
                "unit_conversion_notes": " ".join(conv_notes),
                "reported_vs_calculated_notes": "; ".join(calc_notes) if calc_notes else "All reported directly in official filings",
                "period_derivation_notes": "; ".join(period_notes),
            })

        # Build Annual dataset (FY2015..FY2026, March 31 fiscal year ends)
        all_fy_ends = sorted(set(list(rd2_a_by_qend.keys()) + [d for d, (xp, _, _, _) in xbrl_by_qend.items() if xp.get("cumulative_period_type") == "CUMULATIVE_12M"]))
        for qend in all_fy_ends:
            if qend < min_qend or qend.month != 3 or not validate_reporting_period_against_issuer_history(sym, qend):
                continue
            fp, fy_str, _ = get_indian_fy_parts(qend)
            qmap_entry = qmap.get(f"{sym}|{fp}", {})
            pub_ts = parse_dt_ts(qmap_entry.get("publication_timestamp"))
            a_vals: Dict[str, float] = {}
            src_name, src_url, src_doc = None, None, None

            if qend in xbrl_by_qend and xbrl_by_qend[qend][0].get("cumulative_period_type") == "CUMULATIVE_12M":
                xp, xf_path, x_url, x_ts = xbrl_by_qend[qend]
                a_vals.update(xp["cumulative"])
                # Attach year-end instant balance sheet items from quarterly dict (OneI)
                for bkey in ("total_assets", "total_deposits", "total_advances", "equity_capital", "reserves_and_surplus", "paid_up_equity_capital", "face_value"):
                    if bkey in xp["quarterly"]:
                        a_vals[bkey] = xp["quarterly"][bkey]
                if "total_assets" not in a_vals and "total_assets_from_segment" in xp["quarterly"]:
                    a_vals["total_assets"] = xp["quarterly"]["total_assets_from_segment"]
                src_name, src_url, src_doc = "NSE_XBRL_REG33_ANNUAL", x_url, xf_path.name
                pub_ts = pub_ts or x_ts
            elif qend in rd2_a_by_qend:
                dp, jp_path, d2_url, d_ts = rd2_a_by_qend[qend]
                a_vals.update(dp["values"])
                src_name, src_url, src_doc = "NSE_RESULTS_API_ANNUAL", d2_url, f"NSE_annual_resultsData2_seq_{jp_path.stem}.json"
                pub_ts = pub_ts or d_ts
                for item in dp["raw_items"]:
                    raw_line_items.append({
                        "ticker": sym,
                        "reporting_period_end": qend.isoformat(),
                        "financial_year": fy_str,
                        "quarter": "FY",
                        "line_item": item["line_item"],
                        "reported_value": item["reported_value"],
                        "reported_unit": item["reported_unit"],
                        "reporting_basis": "STANDALONE",
                        "period_type": "CUMULATIVE_12M",
                        "source_document": src_doc,
                        "source_url": d2_url,
                        "page_number": "resultsData2_Annual",
                        "publication_date": pub_ts.date().isoformat() if pub_ts else None,
                        "retrieval_date": RETRIEVAL_DATE,
                        "verification_status": "VERIFIED",
                    })
            if not src_name:
                continue

            pub_date = pub_ts.date() if pub_ts else None
            eff_date = compute_effective_date(pub_date, trading_cal, publication_timestamp=pub_ts) if pub_date else None

            if "net_interest_income" not in a_vals and a_vals.get("interest_income") is not None and a_vals.get("interest_expense") is not None:
                a_vals["net_interest_income"] = round(a_vals["interest_income"] - a_vals["interest_expense"], 4)
            if "cost_to_income_ratio" not in a_vals and a_vals.get("operating_expenses") and a_vals.get("net_interest_income") is not None and a_vals.get("other_income") is not None:
                denom = a_vals["net_interest_income"] + a_vals["other_income"]
                if denom > 0:
                    a_vals["cost_to_income_ratio"] = round((a_vals["operating_expenses"] / denom) * 100.0, 2)
            if "credit_deposit_ratio" not in a_vals and a_vals.get("total_advances") and a_vals.get("total_deposits"):
                a_vals["credit_deposit_ratio"] = round((a_vals["total_advances"] / a_vals["total_deposits"]) * 100.0, 2)
            if "book_value_per_share" not in a_vals and a_vals.get("equity_capital") and a_vals.get("reserves_and_surplus") and a_vals.get("paid_up_equity_capital") and a_vals.get("face_value"):
                shares_cr = a_vals["paid_up_equity_capital"] / a_vals["face_value"]
                if shares_cr > 0:
                    a_vals["book_value_per_share"] = round((a_vals["equity_capital"] + a_vals["reserves_and_surplus"]) / shares_cr, 2)

            # Sum dividends pertaining to this FY
            fy_div = 0.0
            has_div = False
            for d_rec in dividends:
                days_after = (d_rec["ex_date"] - qend).days
                if (not d_rec["is_interim"] and 20 <= days_after <= 170) or (d_rec["is_interim"] and -300 <= days_after <= 20):
                    fy_div += d_rec["amount_inr"]
                    has_div = True

            # Match Q4 quarterly row if available for PR-derived NIM/ROE/CASA/PCR/CRAR/Tier1/CET1
            q4_match = [r for r in quarterly_rows if r["ticker"] == sym and r["reporting_period_end"] == qend.isoformat()]
            q4_r = q4_match[0] if q4_match else {}

            annual_rows.append({
                "ticker": sym,
                "symbol": f"{sym}.NS",
                "bank_name": bank_name,
                "financial_year": fy_str,
                "reporting_period_end": qend.isoformat(),
                "publication_date": pub_date.isoformat() if pub_date else None,
                "effective_date": eff_date.isoformat() if eff_date else None,
                "reporting_basis": "STANDALONE",
                "total_assets": a_vals.get("total_assets") or q4_r.get("total_assets"),
                "total_income": a_vals.get("total_income"),
                "interest_income": a_vals.get("interest_income"),
                "interest_expense": a_vals.get("interest_expense"),
                "net_interest_income": a_vals.get("net_interest_income"),
                "operating_profit": a_vals.get("operating_profit"),
                "provisions_and_contingencies": a_vals.get("provisions_and_contingencies"),
                "profit_before_tax": a_vals.get("profit_before_tax"),
                "profit_after_tax": a_vals.get("profit_after_tax"),
                "ROA": a_vals.get("roa_raw_tag") if (a_vals.get("roa_raw_tag") and a_vals.get("roa_raw_tag") > 0.2) else q4_r.get("ROA"),
                "ROE": q4_r.get("ROE"),
                "NIM": q4_r.get("NIM"),
                "gross_npa": a_vals.get("gross_npa") or q4_r.get("gross_npa"),
                "net_npa": a_vals.get("net_npa") or q4_r.get("net_npa"),
                "gross_npa_ratio": a_vals.get("gross_npa_ratio") if (a_vals.get("gross_npa_ratio", 0) >= 0.1) else q4_r.get("gross_npa_ratio"),
                "net_npa_ratio": a_vals.get("net_npa_ratio") if (a_vals.get("net_npa_ratio", 0) >= 0.02) else q4_r.get("net_npa_ratio"),
                "provision_coverage_ratio": q4_r.get("provision_coverage_ratio"),
                "capital_adequacy_ratio": a_vals.get("capital_adequacy_ratio_tag") if a_vals.get("capital_adequacy_ratio_tag", 0) > 5.0 else q4_r.get("capital_adequacy_ratio"),
                "tier1_capital_ratio": q4_r.get("tier1_capital_ratio"),
                "common_equity_tier1_ratio": q4_r.get("common_equity_tier1_ratio"),
                "total_deposits": a_vals.get("total_deposits") or q4_r.get("total_deposits"),
                "total_advances": a_vals.get("total_advances") or q4_r.get("total_advances"),
                "CASA_ratio": q4_r.get("CASA_ratio"),
                "cost_to_income_ratio": a_vals.get("cost_to_income_ratio"),
                "credit_deposit_ratio": a_vals.get("credit_deposit_ratio") or q4_r.get("credit_deposit_ratio"),
                "EPS": a_vals.get("eps"),
                "book_value_per_share": a_vals.get("book_value_per_share") or q4_r.get("book_value_per_share"),
                "dividend_per_share": round(fy_div, 2) if has_div else None,
                "source": src_name,
                "source_url": src_url,
                "source_document": src_doc,
                "verification_status": "VERIFIED",
            })

    # Export all 5 CSV outputs
    df_q = pd.DataFrame(quarterly_rows).sort_values(["ticker", "reporting_period_end"]).reset_index(drop=True)
    df_a = pd.DataFrame(annual_rows).sort_values(["ticker", "reporting_period_end"]).reset_index(drop=True)
    df_raw = pd.DataFrame(raw_line_items).sort_values(["ticker", "reporting_period_end", "period_type", "line_item"]).reset_index(drop=True)
    df_ih = get_issuer_history_df()
    df_man = pd.DataFrame(manifest_rows).sort_values(["ticker", "reporting_period", "document_type"]).reset_index(drop=True)

    df_q.to_csv(FUND_OUT / "bank_fundamentals_quarterly.csv", index=False)
    df_a.to_csv(FUND_OUT / "bank_fundamentals_annual.csv", index=False)
    df_raw.to_csv(FUND_OUT / "fundamentals_raw_line_items.csv", index=False)
    df_ih.to_csv(FUND_OUT / "issuer_history.csv", index=False)
    df_man.to_csv(PROV_OUT / "fundamentals_source_manifest.csv", index=False)

    print("\n=== PHASE 3 CSV EXPORT SUMMARY ===")
    print(f"bank_fundamentals_quarterly.csv : {len(df_q)} rows across {df_q['ticker'].nunique()} banks")
    print(f"bank_fundamentals_annual.csv    : {len(df_a)} rows across {df_a['ticker'].nunique()} banks")
    print(f"fundamentals_raw_line_items.csv : {len(df_raw)} rows")
    print(f"issuer_history.csv              : {len(df_ih)} rows")
    print(f"fundamentals_source_manifest.csv: {len(df_man)} rows")
    print("\nQuarterly rows per bank:")
    print(df_q.groupby("ticker")["reporting_period_end"].agg(["count", "min", "max"]).to_string())


if __name__ == "__main__":
    main()
