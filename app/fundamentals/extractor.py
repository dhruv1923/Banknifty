"""
Genuine official filing extractors for BANKQUANT Phase 3:
1. NSE Banking XBRL XML parser (BANKING_*.xml and INTEGRATED_FILING_BANKING_*.xml)
2. NSE corporates-financial-results-data JSON parser (resultsData2)
3. Official Reg 33 Financial Results PDF parser (page-indexed text)
4. Official Press Release / Investor Presentation PDF ratio & balance sheet parser
5. NSE Corporate Actions cash-dividend parser
"""

from __future__ import annotations

from datetime import date, datetime
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET


def parse_date_flex(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    s = str(s).strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def parse_indian_number(token: str) -> Optional[float]:
    """
    Parses Indian-formatted numbers like '1,23,456.78', '(450.12)', or OCR artifacts
    like '17556,98' (comma before 2 trailing digits with no dot).
    Returns None if not a clean numeric token.
    """
    if not token:
        return None
    t = token.strip().replace("₹", "").replace("`", "").replace(" ", "")
    if not t or t in {"-", "--", "Nil", "NIL", "NA", "N.A."}:
        return None
    neg = False
    if t.startswith("(") and t.endswith(")"):
        neg = True
        t = t[1:-1]
    elif t.startswith("-"):
        neg = True
        t = t[1:]

    # Multiple dots OCR guard: e.g. '17.345.68' -> '17345.68'
    if t.count(".") > 1:
        parts = t.split(".")
        if len(parts[-1]) <= 2 and all(p.isdigit() for p in parts):
            t = "".join(parts[:-1]) + "." + parts[-1]
        else:
            return None

    # OCR swap guard: e.g. '7.716,21' (dot before thousands, comma before 2 decimals)
    if "." in t and "," in t and t.rfind(",") > t.rfind("."):
        after_comma = t.split(",")[-1]
        if len(after_comma) == 2 and after_comma.isdigit():
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    # OCR comma-instead-of-dot guard: e.g. '17556,98' or '20,238,93'
    elif "." not in t and "," in t:
        parts = t.split(",")
        if len(parts[-1]) == 2 and all(p.isdigit() for p in parts):
            t = "".join(parts[:-1]) + "." + parts[-1]
        else:
            t = t.replace(",", "")
    else:
        t = t.replace(",", "")

    try:
        val = float(t)
        return -val if neg else val
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 1. XBRL Parser
# ---------------------------------------------------------------------------
XBRL_MONETARY_TAGS = {
    "InterestEarned": "interest_income",
    "InterestExpended": "interest_expense",
    "OtherIncome": "other_income",
    "Income": "total_income",
    "OperatingExpenses": "operating_expenses",
    "OperatingProfitBeforeProvisionAndContingencies": "operating_profit",
    "ProvisionsOtherThanTaxAndContingencies": "provisions_and_contingencies",
    "ProfitLossFromOrdinaryActivitiesBeforeTax": "profit_before_tax",
    "ProfitLossFromOrdinaryActivitiesAfterTax": "profit_after_tax",
    "GrossNonPerformingAssets": "gross_npa",
    "NonPerformingAssets": "net_npa",
    "Assets": "total_assets",
    "NetSegmentAssets": "net_segment_assets",
    "Deposits": "total_deposits",
    "Advances": "total_advances",
    "Capital": "equity_capital",
    "ReservesAndSurplus": "reserves_and_surplus",
    "PaidUpValueOfEquityShareCapital": "paid_up_equity_capital",
}

XBRL_RATIO_TAGS = {
    "PercentageOfGrossNpa": "gross_npa_ratio",
    "PercentageOfNpa": "net_npa_ratio",
    "CapitalAdequacyRatio": "capital_adequacy_ratio_tag",
    "CET1Ratio": "cet1_ratio_tag",
    "AdditionalTier1Ratio": "at1_ratio_tag",
    "ReturnOnAssets": "roa_raw_tag",
}

XBRL_PER_SHARE_TAGS = {
    "BasicEarningsPerShareBeforeExtraordinaryItems": "eps",
    "FaceValueOfEquityShareCapital": "face_value",
}


def _scale_ratio(val: float) -> float:
    # XBRL pure ratios are decimals (0.0133 = 1.33%), unless filer entered percentage (> 1.0)
    if abs(val) <= 1.0:
        return round(val * 100.0, 4)
    return round(val, 4)


def parse_xbrl_file(xml_path: Path) -> Optional[Dict[str, Any]]:
    """
    Parses an NSE Banking XBRL file (legacy BANKING_*.xml or INTEGRATED_FILING_BANKING_*.xml).
    Strictly requires Standalone reporting basis. Returns standalone quarter, cumulative YTD,
    and balance sheet instant dictionaries plus raw line items.
    """
    try:
        root = ET.parse(xml_path).getroot()
    except Exception:
        return None

    facts: Dict[Tuple[str, str], Tuple[str, str]] = {}
    for el in root:
        ctx = el.attrib.get("contextRef")
        if not ctx or ctx not in {"OneD", "OneI", "FourD", "FourI"}:
            continue
        if el.text is None or not el.text.strip():
            continue
        tag = el.tag.split("}")[-1]
        facts[(tag, ctx)] = (el.text.strip(), el.attrib.get("unitRef", ""))

    basis = (facts.get(("NatureOfReportStandaloneConsolidated", "OneD")) or ("", ""))[0]
    if not basis:
        basis = (facts.get(("NatureOfReportStandaloneConsolidated", "FourD")) or ("", ""))[0]
    if basis and basis.lower() not in {"standalone", "non-consolidated"}:
        return None

    q_start = parse_date_flex((facts.get(("DateOfStartOfReportingPeriod", "OneD")) or ("", ""))[0])
    q_end = parse_date_flex((facts.get(("DateOfEndOfReportingPeriod", "OneD")) or ("", ""))[0])
    if not q_end:
        q_end = parse_date_flex((facts.get(("DateOfEndOfReportingPeriod", "FourD")) or ("", ""))[0])
    if not q_end:
        return None

    f_start = parse_date_flex((facts.get(("DateOfStartOfReportingPeriod", "FourD")) or ("", ""))[0])
    f_end = parse_date_flex((facts.get(("DateOfEndOfReportingPeriod", "FourD")) or ("", ""))[0])

    rounding = (
        (facts.get(("LevelOfRoundingUsedInFinancialStatements", "OneD")) or ("", ""))[0]
        or (facts.get(("LevelOfRounding", "OneD")) or ("", ""))[0]
        or "Lakhs"
    )
    orig_divisor = 1e7 if "crore" in rounding.lower() else 1e5
    orig_unit_label = "INR Crores" if "crore" in rounding.lower() else "INR Lakhs"

    # Verify OneD duration is <= 100 days (true standalone quarter, not YTD!)
    oned_days = (q_end - q_start).days if (q_start and q_end) else 91
    oned_period_type = "STANDALONE_QUARTER" if oned_days <= 105 else (
        "CUMULATIVE_6M" if oned_days <= 195 else ("CUMULATIVE_9M" if oned_days <= 285 else "CUMULATIVE_12M")
    )

    fourd_period_type = None
    if f_start and f_end:
        fdays = (f_end - f_start).days
        if fdays <= 105:
            fourd_period_type = "STANDALONE_QUARTER"
        elif fdays <= 195:
            fourd_period_type = "CUMULATIVE_6M"
        elif fdays <= 285:
            fourd_period_type = "CUMULATIVE_9M"
        else:
            fourd_period_type = "CUMULATIVE_12M"

    quarterly: Dict[str, float] = {}
    cumulative: Dict[str, float] = {}
    raw_items: List[Dict[str, Any]] = []

    def _collect(ctx: str, ptype: str, target: Dict[str, float]) -> None:
        for tag, norm_key in XBRL_MONETARY_TAGS.items():
            if (tag, ctx) in facts:
                try:
                    inr_val = float(facts[(tag, ctx)][0])
                except ValueError:
                    continue
                val_cr = round(inr_val / 1e7, 4)
                val_orig = round(inr_val / orig_divisor, 4)
                target[norm_key] = val_cr
                raw_items.append({
                    "line_item": tag,
                    "reported_value": val_orig,
                    "reported_unit": orig_unit_label,
                    "period_type": ptype,
                })
        for tag, norm_key in XBRL_RATIO_TAGS.items():
            if (tag, ctx) in facts:
                try:
                    raw_r = float(facts[(tag, ctx)][0])
                except ValueError:
                    continue
                pct = _scale_ratio(raw_r)
                target[norm_key] = pct
                raw_items.append({
                    "line_item": tag,
                    "reported_value": raw_r,
                    "reported_unit": "Ratio_Decimal" if abs(raw_r) <= 1.0 else "Percent",
                    "period_type": ptype,
                })
        for tag, norm_key in XBRL_PER_SHARE_TAGS.items():
            if (tag, ctx) in facts:
                try:
                    v = float(facts[(tag, ctx)][0])
                except ValueError:
                    continue
                target[norm_key] = round(v, 4)
                raw_items.append({
                    "line_item": tag,
                    "reported_value": v,
                    "reported_unit": "INR_per_share",
                    "period_type": ptype,
                })

    if oned_period_type == "STANDALONE_QUARTER":
        _collect("OneD", "STANDALONE_QUARTER", quarterly)
    else:
        _collect("OneD", oned_period_type, cumulative)

    if fourd_period_type:
        _collect("FourD", fourd_period_type, cumulative if fourd_period_type != "STANDALONE_QUARTER" else quarterly)

    # Instant balance sheet items (OneI)
    for tag, norm_key in XBRL_MONETARY_TAGS.items():
        if (tag, "OneI") in facts:
            try:
                inr_val = float(facts[(tag, "OneI")][0])
            except ValueError:
                continue
            val_cr = round(inr_val / 1e7, 4)
            val_orig = round(inr_val / orig_divisor, 4)
            # Attach to quarterly (balance sheet is point-in-time at quarter end)
            if norm_key == "net_segment_assets":
                if "total_assets" not in quarterly and val_cr > 0:
                    quarterly["total_assets_from_segment"] = val_cr
            else:
                quarterly[norm_key] = val_cr
                if fourd_period_type == "CUMULATIVE_12M":
                    cumulative[norm_key] = val_cr
            raw_items.append({
                "line_item": tag,
                "reported_value": val_orig,
                "reported_unit": orig_unit_label,
                "period_type": "BALANCE_SHEET_INSTANT",
            })

    gn = quarterly.get("gross_npa")
    nn = quarterly.get("net_npa")
    gnr = quarterly.get("gross_npa_ratio")
    nnr = quarterly.get("net_npa_ratio")
    if gn is not None and gn > 2000.0 and gnr is not None and gnr < 0.35:
        # Guards against 10,000x divider XBRL macro bugs (e.g. YESBANK 16.90% stored as 0.0017)
        quarterly.pop("gross_npa_ratio", None)
        quarterly.pop("net_npa_ratio", None)
        gnr = None
        nnr = None
    if gn is not None and nn is not None and gnr and nnr and gnr > 0.1 and nnr > 0.05:
        implied_gn = nn * (gnr / nnr)
        if implied_gn > 0 and (gn > 3.0 * implied_gn or gn < 0.3 * implied_gn):
            quarterly.pop("gross_npa", None)

    return {
        "reporting_period_end": q_end,
        "rounding": orig_unit_label,
        "quarterly": quarterly,
        "cumulative": cumulative,
        "cumulative_period_type": fourd_period_type,
        "raw_items": raw_items,
    }


# ---------------------------------------------------------------------------
# 2. NSE resultsData2 JSON Parser
# ---------------------------------------------------------------------------
RESULTS_DATA2_MAP = {
    "re_int_earned": ("interest_income", "INR Lakhs"),
    "re_int_expd": ("interest_expense", "INR Lakhs"),
    "re_oth_inc": ("other_income", "INR Lakhs"),
    "re_tot_inc": ("total_income", "INR Lakhs"),
    "re_oper_exp": ("operating_expenses", "INR Lakhs"),
    "re_oper_exp_bef_pro_cont": ("operating_profit", "INR Lakhs"),
    "re_oth_pro_cont": ("provisions_and_contingencies", "INR Lakhs"),
    "re_pro_loss_bef_tax": ("profit_before_tax", "INR Lakhs"),
    "re_net_profit": ("profit_after_tax", "INR Lakhs"),
    "re_amt_grs_np_asst": ("gross_npa", "INR Lakhs"),
    "re_grs_npa": ("net_npa", "INR Lakhs"),
    "re_per_grs_npa": ("gross_npa_ratio", "Percent"),
    "re_grs_npa_per": ("net_npa_ratio", "Percent"),
    "re_cap_ade_rat": ("capital_adequacy_ratio_tag", "Percent"),
    "re_cet_1_ret": ("cet1_ratio_tag", "Percent"),
    "re_ret_asset": ("roa_raw_tag", "Percent"),
    "re_basic_eps": ("eps", "INR_per_share"),
    "re_pdup": ("paid_up_equity_capital", "INR Lakhs"),
    "re_face_val": ("face_value", "INR_per_share"),
}


def parse_results_data2(
    json_path: Path,
    con_non_con_hint: Optional[str] = None,
    cumulative_hint: Optional[str] = None,
    period_hint: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    try:
        js = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(js, dict):
        return None
    con_val = js.get("conNonCon") or con_non_con_hint
    if con_val not in ("Non-Consolidated", "Standalone"):
        return None
    rd2 = js.get("resultsData2") or js.get("resultsData")
    if not isinstance(rd2, dict):
        return None
    q_end = parse_date_flex(js.get("periodEndDT"))
    if not q_end:
        return None

    cum_flag = (js.get("cumlativeNonCumlative") or cumulative_hint or "").strip().lower()
    per_flag = (js.get("period") or period_hint or "").strip().lower()
    if per_flag == "annual" or cum_flag == "cumulative":
        ptype = "CUMULATIVE_12M" if per_flag == "annual" else "CUMULATIVE_YTD"
    else:
        ptype = "STANDALONE_QUARTER"

    vals: Dict[str, float] = {}
    raw_items: List[Dict[str, Any]] = []
    for k, (norm_key, unit_lbl) in RESULTS_DATA2_MAP.items():
        v_raw = rd2.get(k)
        if v_raw is None or str(v_raw).strip() in {"", "-", "null", "None"}:
            continue
        try:
            v = float(str(v_raw).replace(",", ""))
        except ValueError:
            continue
        raw_items.append({
            "line_item": k,
            "reported_value": v,
            "reported_unit": unit_lbl,
            "period_type": ptype,
        })
        if unit_lbl == "INR Lakhs":
            vals[norm_key] = round(v / 100.0, 4)
        else:
            vals[norm_key] = round(v, 4)

    # Guard against NSE resultsData2 NPA fields filed directly in INR Crores (while P&L was in INR Lakhs)
    ii_cr = vals.get("interest_income")
    nn_cr = vals.get("net_npa")
    nnr = vals.get("net_npa_ratio")
    if ii_cr and ii_cr > 200.0 and nn_cr is not None and nn_cr > 0 and nnr and nnr > 0.1:
        imp_nn = 0.25 * ii_cr * nnr
        if nn_cr < 0.05 * imp_nn and (0.2 * imp_nn <= nn_cr * 100.0 <= 5.0 * imp_nn):
            vals["net_npa"] = round(nn_cr * 100.0, 4)
            for ri in raw_items:
                if ri["line_item"] == "re_grs_npa":
                    ri["reported_unit"] = "INR Crores (resultsData2 filed in Cr)"

    gn_cr = vals.get("gross_npa")
    gnr = vals.get("gross_npa_ratio")
    if ii_cr and ii_cr > 200.0 and gn_cr is not None and gn_cr > 0 and gnr and gnr > 0.1:
        imp_gn = 0.25 * ii_cr * gnr
        if gn_cr < 0.05 * imp_gn and (0.2 * imp_gn <= gn_cr * 100.0 <= 5.0 * imp_gn):
            vals["gross_npa"] = round(gn_cr * 100.0, 4)
            for ri in raw_items:
                if ri["line_item"] == "re_amt_grs_np_asst":
                    ri["reported_unit"] = "INR Crores (resultsData2 filed in Cr)"

    # Sanity check: reject zero-placeholders for CRAR/ratios
    if vals.get("capital_adequacy_ratio_tag", 0.0) == 0.0:
        vals.pop("capital_adequacy_ratio_tag", None)
    if vals.get("cet1_ratio_tag", 0.0) == 0.0:
        vals.pop("cet1_ratio_tag", None)

    return {
        "reporting_period_end": q_end,
        "period_type": ptype,
        "values": vals,
        "raw_items": raw_items,
        "attachment_filename": js.get("attachment_filename"),
    }


# ---------------------------------------------------------------------------
# 3. Reg 33 Financial Results PDF Parser
# ---------------------------------------------------------------------------
def _split_pages(txt: str) -> List[Tuple[int, str]]:
    pages: List[Tuple[int, str]] = []
    parts = re.split(r"\[PAGE\s+(\d+)\]", txt)
    for i in range(1, len(parts), 2):
        pnum = int(parts[i])
        body = parts[i + 1] if i + 1 < len(parts) else ""
        pages.append((pnum, body))
    return pages


def _normalize_ocr_num_spaces(line: str) -> str:
    """Safely collapses OCR spaces inside ONE number (e.g. '23 671 .54' or '7, 11 2.28') without merging adjacent columns."""
    out = re.sub(r"\b(\d{1,3}),\s*(\d{2})\s+(\d)\s*\.\s*(\d{2})\b", r"\1\2\3.\4", line)
    out = re.sub(r"\b(\d{1,3}),\s*(\d{3})\s*\.\s*(\d{2})\b", r"\1\2.\3", out)
    out = re.sub(r"\b(\d{1,3})\s+(\d{3})\s*\.\s*(\d{2})\b", r"\1\2.\3", out)
    out = re.sub(r"(\d)\s+\.(\d{2})\b", r"\1.\2", out)
    return out


def _extract_first_num_from_line(line: str, allow_small_index: bool = False) -> Optional[float]:
    # Strip leading row numbering like "1.", "1)", "(a)", "(i)", "10.", "A ", "C/"
    cleaned = re.sub(r"^\s*(?:\(?[a-zA-Z0-9]{1,3}[\.\)\/]\s*|\d{1,2}\s+)", "", line)
    # Strip note references like "(Refer note 15 and", "(Note 7)", "Refer Note 12" without eating column values
    cleaned = re.sub(
        r"\(?\s*(?:refer\s+)?notes?\s*(?:no\.?\s*)?\d{1,2}\b(?:\s*(?:and|,|&)\s*\d{1,2}\b)*(?:\s+and\b)?\s*\)?",
        " ",
        cleaned,
        flags=re.I,
    )
    # Strip parenthesized/bracketed formula references like (a)+(b)+(c)+(d), (1+2), (10)-(11), (10-11), [a)+[b)
    for _ in range(3):
        cleaned = re.sub(r"[\(\[][^\(\)\[\]]{1,35}[\)\}\]]", " ", cleaned)
    # Strip trailing unclosed formula reference split across OCR lines like "( 10-" or "(7-"
    cleaned = re.sub(r"[\(\[]\s*\d{1,2}\s*[-+H].*$", " ", cleaned)
    # Remove date tokens like 30.06.2024 or 31-03-2025
    cleaned = re.sub(r"\b\d{1,2}[\./-]\d{1,2}[\./-]\d{2,4}\b", " ", cleaned)
    cleaned = _normalize_ocr_num_spaces(cleaned)
    tokens = re.findall(r"\(?-?[\d,]+(?:\.[\d,]+)*\)?%?", cleaned)
    for tok in tokens:
        t = tok.rstrip("%")
        val = parse_indian_number(t)
        if val is not None:
            if not allow_small_index and abs(val) < 1e-9 and tok in {"0"}:
                return 0.0
            return val
    return None


def parse_reg33_fr_text(
    txt_path: Path,
    expected_ii_cr: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """
    Parses the Standalone Reg 33 P&L + Analytical Ratios + Balance Sheet (if present)
    from a cached Financial Results PDF text file. Validates accounting identity!
    """
    if not txt_path.exists():
        return None
    raw_txt = txt_path.read_text(encoding="utf-8", errors="ignore")
    pages = _split_pages(raw_txt)
    if not pages:
        return None

    # Locate pages actually containing the Standalone P&L financial table (skipping Auditor Reports)
    standalone_pages: List[Tuple[int, str]] = []
    in_standalone = False
    for pnum, body in pages:
        low = body.lower()
        # Skip cover letters and Auditor's Reports (which don't contain the P&L lines)
        is_table_page = (
            re.search(r"[il1]nterest\s+earned", low) is not None
            or "total income (1)+(2)" in low
            or "total income (1+2)" in low
            or ("interest/discount" in low and "other income" in low)
            or ("interes" in low and "other income" in low)
            or ("statement of assets and liabilities" in low and "deposits" in low)
        )
        if not in_standalone and not is_table_page:
            continue

        is_side_by_side = ("standalone" in low and "consolidated" in low and is_table_page)
        if not is_side_by_side and ("consolidated financial results" in low or "statement of consolidated" in low):
            idx_c = low.find("consolidated")
            idx_s = low.find("standalone")
            if idx_s != -1 and idx_s < idx_c and is_table_page:
                standalone_pages.append((pnum, body[:idx_c]))
            if in_standalone:
                break
        if is_table_page:
            in_standalone = True
        if in_standalone:
            standalone_pages.append((pnum, body))
        if len(standalone_pages) >= 5:
            break

    if not standalone_pages:
        standalone_pages = pages[1:6] if len(pages) > 1 else pages

    combined_text = "\n".join(b for _, b in standalone_pages)
    low_all = combined_text.lower()

    # Detect unit (including OCR variations like "~i n lacs)" or "Rs. in lacs")
    if re.search(r"(?:in|i\s*n)\s*(?:lacs|lakhs)", low_all):
        unit_mult = 0.01  # Lakhs -> Crore
        unit_lbl = "INR Lakhs"
    else:
        unit_mult = 1.0
        unit_lbl = "INR Crores"

    line_patterns = [
        ("interest_income", r"(?:^|\s)(?:\d+[\.\s]+)?[il1]nterest\s+earned\b"),
        ("other_income", r"^(?:\d+[\.\s]+)?other\s+income\b"),
        ("total_income", r"^(?:[a3][\.\s\/]+)?tot\s*al\s+income\b"),
        ("interest_expense", r"^(?:\d+[\.\s]+)?[il1]nterest\s+e[x,]pended\b"),
        ("operating_expenses", r"^(?:\d+[\.\s]+)?operat[il]ng\s+e[x,]penses\b"),
        ("total_expenditure", r"^(?:[b6][\.\s\/]+)?total\s+expenditure\b"),
        ("operating_profit", r"^(?:[c7][\.\s\/]+)?operating\s+profit\b"),
        ("provisions_and_contingencies", r"^(?:[d8][\.\s\/]+)?provisions\s*\(other\s+than\s+tax\)"),
        ("profit_before_tax", r"^(?:[e-z0-9]{1,2}[\.\s\/]+)?profit\s*(?:\(\+\)\s*/\s*loss\s*\(-\)\s*)?(?:from\s+ordinary\s+activities\s+)?before\s+tax\b"),
        ("profit_after_tax", r"^(?:[e-z0-9]{1,2}[\.\s\/]+)?(?:net\s+)?profit\s*(?:\(\+\)\s*/\s*loss\s*\(-\)\s*)?(?:from\s+ordinary\s+activities\s+)?after\s+tax\b|^(?:14|12)[\.\s]+net\s+profit\s+for\s+the\s+period\b"),
        ("capital_adequacy_ratio", r"capital\s+adequacy\s+ratio"),
        ("eps", r"(?:^|\s)\(?a\)?\s*basic\s+eps|basic\s+earnings\s+per\s+share|^\(?a\)?\s*basic\b"),
        ("gross_npa", r"\(a\)\s*(?:amount\s+of\s+)?gross\s+npa|^(?:[ivx\d\(\)]+[\.\s]+)?(?:amount\s+of\s+)?gross\s+npas?\b(?!.*%)"),
        ("net_npa", r"\(b\)\s*(?:amount\s+of\s+)?net\s+npa|^(?:[ivx\d\(\)]+[\.\s]+)?(?:amount\s+of\s+)?net\s+npas?\b(?!.*%)"),
        ("gross_npa_ratio", r"%\s*of\s*gross\s*npa|percentage\s+of\s+gross\s+npa|gross\s+npas?\s*%"),
        ("net_npa_ratio", r"%\s*of\s*net\s*npa|percentage\s+of\s+net\s+npa|(?<!gross\s)net\s+npas?\s*%"),
        ("roa_raw", r"return\s+on\s+assets"),
        ("total_deposits", r"^deposits\s+[\d,]"),
        ("total_advances", r"^advances\s+[\d,]"),
        ("total_assets", r"^total\s+(?:assets\s+)?[\d,]{5,}"),
    ]

    extracted_raw_amt: Dict[str, float] = {}
    extracted: Dict[str, float] = {}
    page_refs: Dict[str, int] = {}

    monetary_keys = {
        "interest_income", "other_income", "total_income", "interest_expense",
        "operating_expenses", "total_expenditure", "operating_profit",
        "provisions_and_contingencies", "profit_before_tax", "profit_after_tax",
        "gross_npa", "net_npa", "total_deposits", "total_advances", "total_assets"
    }

    for pnum, body in standalone_pages:
        body_low = body.lower()
        # Exclude half-yearly/annual Cash Flow Statements (which contain H1/FY operating profit & PAT)
        for cf_marker in ("statement of cash flows", "cash flow statement", "cash flow from operating"):
            idx_cf = body_low.find(cf_marker)
            if idx_cf != -1:
                body = body[:idx_cf]
                body_low = body.lower()
        for ln in body.splitlines():
            s = ln.strip()
            if not s:
                continue
            sl = s.lower()
            if "working capital" in sl or "cash flow" in sl:
                continue
            for key, pat in line_patterns:
                if key in extracted or key in extracted_raw_amt:
                    continue
                if re.search(pat, sl):
                    target_str = s
                    if key == "interest_income":
                        m_ie = re.search(r"[il1]nterest\s+earned", sl)
                        if m_ie:
                            target_str = s[m_ie.start():]
                    val = _extract_first_num_from_line(target_str)
                    if val is None:
                        continue
                    if key == "capital_adequacy_ratio" and not (8.0 <= val <= 40.0):
                        continue
                    if key == "eps" and not (-150.0 <= val <= 200.0):
                        continue
                    if key == "gross_npa_ratio" and not (0.0 <= val <= 45.0):
                        continue
                    if key == "net_npa_ratio" and not (0.0 <= val <= 30.0):
                        continue
                    if key == "roa_raw" and not (-10.0 <= val <= 5.0):
                        continue
                    if key in monetary_keys:
                        if key in {"interest_income", "total_income", "interest_expense", "total_deposits", "total_advances", "total_assets"} and abs(val) < 10.0:
                            continue
                        extracted_raw_amt[key] = val
                    else:
                        extracted[key] = round(val, 4)
                    page_refs[key] = pnum

    # Scale check using neighboring quarter expected_ii_cr (prevents OCR 100x dot/comma mismatch!)
    ii_raw = extracted_raw_amt.get("interest_income") or extracted_raw_amt.get("total_income")
    if ii_raw is not None:
        if expected_ii_cr and expected_ii_cr > 0:
            ratio_as_cr = ii_raw / expected_ii_cr
            ratio_as_lakh = (ii_raw * 0.01) / expected_ii_cr
            if 0.35 <= ratio_as_cr <= 2.8 and not (0.35 <= ratio_as_lakh <= 2.8):
                unit_mult = 1.0
                unit_lbl = "INR Crores (OCR decimal-verified)"
            elif 0.35 <= ratio_as_lakh <= 2.8:
                unit_mult = 0.01
        elif unit_lbl == "INR Lakhs" and ii_raw < 100000 and extracted_raw_amt.get("total_income", 0) < 100000:
            if ii_raw > 500:
                unit_mult = 1.0
    else:
        bs_raw = (
            extracted_raw_amt.get("total_assets")
            or extracted_raw_amt.get("total_deposits")
            or extracted_raw_amt.get("total_advances")
        )
        if bs_raw and expected_ii_cr and expected_ii_cr > 100:
            if (bs_raw / expected_ii_cr) > 250.0 and 10.0 <= ((bs_raw * 0.01) / expected_ii_cr) <= 150.0:
                unit_mult = 0.01
                unit_lbl = "INR Lakhs (BS scale-verified)"

    for k, v in extracted_raw_amt.items():
        val_cr = round(v * unit_mult, 4)
        # Plausibility guards for bank-scale Balance Sheet & P&L items (blocks multi-column concatenation artifacts)
        if abs(val_cr) > 8000000.0:
            continue
        if k in {"interest_income", "other_income", "total_income", "interest_expense", "operating_expenses",
                 "total_expenditure", "operating_profit", "provisions_and_contingencies",
                 "profit_before_tax", "profit_after_tax"} and abs(val_cr) > 300000.0:
            continue
        if k in {"gross_npa", "net_npa"} and not (0.0 <= val_cr <= 300000.0):
            continue
        if k == "total_assets" and not (10000.0 <= val_cr <= 8000000.0):
            continue
        if k in {"total_deposits", "total_advances"} and not (5000.0 <= val_cr <= 7000000.0):
            continue
        if expected_ii_cr and expected_ii_cr > 500 and k in {"interest_income", "interest_expense", "total_income"}:
            if val_cr < 0.05 * expected_ii_cr or val_cr > 4.0 * expected_ii_cr:
                continue
        extracted[k] = val_cr

    # Exact GAAP derivations within the same Reg 33 table if one line label was missed by OCR
    if "interest_income" not in extracted and "total_income" in extracted and "other_income" in extracted:
        extracted["interest_income"] = round(extracted["total_income"] - extracted["other_income"], 4)
    if "operating_profit" not in extracted and "total_income" in extracted and "total_expenditure" in extracted:
        extracted["operating_profit"] = round(extracted["total_income"] - extracted["total_expenditure"], 4)

    # Accounting identity validation & OCR 1000x-drop guard for Reg 33 P&L
    ii = extracted.get("interest_income")
    oi = extracted.get("other_income")
    ti = extracted.get("total_income")
    te = extracted.get("total_expenditure")
    op = extracted.get("operating_profit")
    if ii is not None and oi is not None and ti is not None:
        if abs((ii + oi) - ti) > max(5.0, 0.03 * abs(ti)):
            return None
    if ti is not None and te is not None and op is not None:
        expected_op = ti - te
        if abs(expected_op - op) > max(5.0, 0.05 * max(abs(expected_op), 1.0)):
            extracted.pop("operating_profit", None)

    return {
        "values": extracted,
        "page_refs": page_refs,
        "unit": unit_lbl,
        "pages_scanned": [p for p, _ in standalone_pages],
    }


# ---------------------------------------------------------------------------
# 4. Press Release & Investor Presentation Extractor
# ---------------------------------------------------------------------------
_Q_HINT_RE = re.compile(r"(?:q[1-4]\s*['’]?\s*fy\s*\d{2,4}|quarter\s+ended|three\s+months\s+ended|30\.06\.|30\.09\.|31\.12\.|31\.03\.|for\s+the\s+quarter|stood\s+at|stands\s+at|was\s+at|at\s+\d)", re.I)


def _bound_ok(metric: str, val: float) -> bool:
    bounds = {
        "NIM": (1.0, 12.0),
        "ROA": (-5.0, 5.0),
        "ROE": (-80.0, 45.0),
        "CASA_ratio": (10.0, 75.0),
        "cost_to_income_ratio": (15.0, 120.0),
        "provision_coverage_ratio": (20.0, 110.0),
        "capital_adequacy_ratio": (8.0, 40.0),
        "tier1_capital_ratio": (6.0, 38.0),
        "common_equity_tier1_ratio": (5.0, 35.0),
        "gross_npa_ratio": (0.1, 35.0),
        "net_npa_ratio": (0.01, 20.0),
        "credit_deposit_ratio": (30.0, 160.0),
        "book_value_per_share": (10.0, 5000.0),
    }
    if metric in bounds:
        lo, hi = bounds[metric]
        return lo <= val <= hi
    return val > 0


def _extract_pct_near_keyword(line: str, kw_regex: str) -> Optional[float]:
    m = re.search(kw_regex, line, re.I)
    if not m:
        return None
    tail = line[m.end():]
    # Remove comparison clauses like "vs 3.4%" / "from 3.4%" / "against 3.4%" / "compared to 3.4%"
    tail_clean = re.split(r"\b(?:vs\.?|v/s\.?|against|from|compared\s+to|as\s+against|vis-a-vis)\b", tail, flags=re.I)[0]
    nums = re.findall(r"(-?\d+(?:\.\d+)?)\s*%", tail_clean)
    if nums:
        return float(nums[0])
    # Fallback: table cell without % sign right after label
    nums2 = re.findall(r"(?:at|stood\s+at|is|was|:)\s*(-?\d+(?:\.\d+)?)\b", tail_clean, re.I)
    if nums2:
        return float(nums2[0])
    return None


def _extract_amount_cr_near_keyword(line: str, kw_regex: str, default_unit: Optional[str] = None) -> Optional[float]:
    low = line.lower()
    if any(w in low for w in ("video banking", "onboarded", "channel", "digital", "retail term", "bulk deposit")):
        return None
    m = re.search(kw_regex, line, re.I)
    if not m:
        return None
    tail = line[m.end():]
    tail_clean = re.split(r"\b(?:vs\.?|v/s\.?|against|from|compared\s+to|as\s+against)\b", tail, flags=re.I)[0]
    m_num = re.search(r"(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\.\d+)?)\s*(lakh\s*crore|lakh\s*cr|crore|crs|cr|billion|bn|lac|lakh)?", tail_clean, re.I)
    if not m_num:
        return None
    val = parse_indian_number(m_num.group(1))
    if val is None or val <= 0:
        return None
    unit = (m_num.group(2) or default_unit or "").lower()
    if "lakh" in unit and "cr" in unit:
        return round(val * 100000.0, 2)
    if "billion" in unit or unit == "bn":
        return round(val * 100.0, 2)
    if "lakh" in unit or "lac" in unit:
        return round(val / 100.0, 2)
    if "crore" in unit or "cr" in unit:
        return round(val, 2)
    return None


def parse_pr_ip_text(txt_path: Path, qend: date) -> Dict[str, Tuple[float, int, str]]:
    """
    Extracts ratio & balance-sheet highlights from an official Press Release or
    Investor Presentation text file.
    Returns dict: metric -> (value, page_num, evidence_snippet).
    """
    if not txt_path.exists():
        return {}
    raw_txt = txt_path.read_text(encoding="utf-8", errors="ignore")
    pages = _split_pages(raw_txt)
    out: Dict[str, Tuple[float, int, str]] = {}

    patterns = [
        ("NIM", r"\b(?:core\s+)?(?:whole\s+bank\s+)?net\s+interest\s+margin(?:\s*\(nim\))?|\bnims?\b"),
        ("ROE", r"\breturn\s+on\s+(?:average\s+)?equity(?:\s*\(roe\))?|\broe\b"),
        ("ROA", r"\breturn\s+on\s+(?:average\s+)?assets?(?:\s*\(roa\))?|\broa\b"),
        ("CASA_ratio", r"\bcasa\s+ratio\b|\bcasa\s+to\s+total\s+deposit|\bcasa\s+deposits\s+comprising\b"),
        ("cost_to_income_ratio", r"\bcost[- ]to[- ]income(?:\s+ratio)?\b"),
        ("provision_coverage_ratio", r"\bprovision\s+coverage\s+ratio(?:\s*\(pcr\))?|\bpcr\b"),
        ("capital_adequacy_ratio", r"\b(?:overall\s+)?(?:total\s+)?(?:capital\s+adequacy\s+ratio|crar|(?<!tier\s1\s)(?<!tier-1\s)car)\b"),
        ("tier1_capital_ratio", r"(?<!common\s)(?<!common\sequity\s)\btier[- ]?1\s+(?:capital\s+)?(?:adequacy\s+)?(?:ratio|car|crar)\b"),
        ("common_equity_tier1_ratio", r"\b(?:common\s+equity\s+tier[- ]?1|cet[- ]?1)\s*(?:capital\s*)?(?:ratio)?\b"),
        ("gross_npa_ratio", r"\bgross\s+npa\s*(?:ratio|\(%\))?\b|\bgnpa\b"),
        ("net_npa_ratio", r"\bnet\s+npa\s*(?:ratio|\(%\))?\b|\bnnpa\b"),
    ]

    amt_patterns = [
        ("total_deposits", r"\btotal\s+deposits\b|\bdeposits\s+(?:stood\s+at|grew|at|as\s+on)\b"),
        ("total_advances", r"\b(?:gross|net)?\s*advances\s+(?:were\s+at|stood\s+at|grew|at|book)\b|\btotal\s+(?:net\s+)?advances\b"),
        ("total_assets", r"\btotal\s+(?:balance\s+sheet\s+size|assets)\b|\bbalance\s+sheet\s+(?:size|grew|stood)\b"),
    ]

    in_consolidated_section = False
    for pnum, body in pages:
        page_low = body.lower()
        page_default_unit = "crore" if re.search(r"(?:in\s+₹?\s*crore|₹\s*in\s*crore|in\s*crs)", page_low) else None
        segments: List[str] = []
        for raw_ln in body.splitlines():
            raw_ln = raw_ln.strip()
            if not raw_ln:
                continue
            if len(raw_ln) > 220:
                segments.extend(re.split(r"(?<=\.)\s+(?=[A-Z•])", raw_ln))
            else:
                segments.append(raw_ln)

        for s in segments:
            s = s.strip()
            if len(s) < 6 or len(s) > 350:
                continue
            low = s.lower()
            if "consolidated financial results" in low or "consolidated results:" in low:
                in_consolidated_section = True
            if "standalone financial results" in low or "standalone results:" in low:
                in_consolidated_section = False
            if in_consolidated_section or ("consolidated" in low and "standalone" not in low):
                continue

            # Handle joint ROA & ROE sentences BEFORE individual ROE/ROA matchers
            m_both = re.search(
                r"(?:return\s+on\s+(?:average\s+)?assets?\s*(?:\(roa\))?|\broa\b)\s+and\s+(?:return\s+on\s+(?:average\s+)?equity\s*(?:\(roe\))?|\broe\b).*?(?:at|stood\s+at|were|are)\s+(-?\d+(?:\.\d+)?)\s*%?\s+and\s+(-?\d+(?:\.\d+)?)\s*%",
                s,
                re.I,
            )
            if m_both:
                v1, v2 = float(m_both.group(1)), float(m_both.group(2))
                if "ROA" not in out and _bound_ok("ROA", v1):
                    out["ROA"] = (v1, pnum, s[:100])
                if "ROE" not in out and _bound_ok("ROE", v2):
                    out["ROE"] = (v2, pnum, s[:100])

            for metric, pat in patterns:
                if metric in out:
                    continue
                if re.search(pat, s, re.I):
                    val = _extract_pct_near_keyword(s, pat)
                    if val is not None and _bound_ok(metric, val):
                        out[metric] = (val, pnum, s[:100])

            is_yield_or_int_line = re.search(
                r"\b(?:interest\s+income\s+on|interest\s+earned\s+on|yield\s+on|interest\s+(?:expense|expended)\s+on|cost\s+of|slippage|restructur|"
                r"current\s+deposit|savings?\s+deposit|casa\s+deposit|term\s+deposit|retail\s+(?:term\s+)?deposit|core\s+deposit|bulk\s+deposit|"
                r"overseas|international|domestic|foreign\s+branch|priority\s+sector|retail\s+advances|corporate\s+advances|msme\s+advances)\b",
                low,
            ) is not None
            for metric, pat in amt_patterns:
                if metric in out or is_yield_or_int_line:
                    continue
                if re.search(pat, s, re.I):
                    val = _extract_amount_cr_near_keyword(s, pat, default_unit=page_default_unit)
                    min_thr = 10000.0 if metric == "total_assets" else 5000.0
                    max_thr = 8000000.0 if metric == "total_assets" else 7000000.0
                    if val is not None and min_thr <= val <= max_thr:
                        out[metric] = (val, pnum, s[:100])

            if "book_value_per_share" not in out and "book value per share" in low:
                m_bv = re.search(r"book\s+value\s+per\s+share.*?(?:was|at|of|:)\s*(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\.\d+)?)", s, re.I)
                if m_bv:
                    bv = parse_indian_number(m_bv.group(1))
                    if bv and _bound_ok("book_value_per_share", bv):
                        out["book_value_per_share"] = (bv, pnum, s[:100])

    return out


# ---------------------------------------------------------------------------
# 5. Corporate Actions Cash Dividend Extractor
# ---------------------------------------------------------------------------
def parse_cash_dividends(ca_json_path: Path) -> List[Dict[str, Any]]:
    if not ca_json_path.exists():
        return []
    rows = json.loads(ca_json_path.read_text(encoding="utf-8"))
    out: List[Dict[str, Any]] = []
    for r in rows:
        subj = (r.get("subject") or "").strip()
        if "dividend" not in subj.lower():
            continue
        ex_dt = parse_date_flex(r.get("exDate"))
        if not ex_dt:
            continue
        # Parse "Dividend - Rs 19.50 Per Share" or "Interim Dividend - Re 1 Per Share"
        m = re.search(r"(?:rs\.?|re\.?)\s*(\d+(?:\.\d+)?)\s*per\s*share", subj, re.I)
        if not m:
            m = re.search(r"(?:rs\.?|re\.?)\s*(\d+(?:\.\d+)?)", subj, re.I)
        if m:
            out.append({
                "ex_date": ex_dt,
                "amount_inr": float(m.group(1)),
                "is_interim": "interim" in subj.lower(),
                "subject": subj,
            })
    return out
