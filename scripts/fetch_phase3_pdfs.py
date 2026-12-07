"""
Maps every bank-quarter (Q1_FY2015..Q2_FY2027) across all 15 banks to official NSE
announcements (Financial Results PDF, Press Release PDF, Investor Presentation PDF)
and caches the PDFs locally in data/raw/fundamentals/pdfs/<SYM>/.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW = REPO_ROOT / "data" / "raw" / "fundamentals"
PDF_DIR = RAW / "pdfs"
PDF_DIR.mkdir(parents=True, exist_ok=True)

BANKS = [
    "AUBANK", "AXISBANK", "BANDHANBNK", "BANKBARODA", "CANBK",
    "FEDERALBNK", "HDFCBANK", "ICICIBANK", "IDFCFIRSTB", "INDUSINDBK",
    "KOTAKBANK", "PNB", "RBLBANK", "SBIN", "YESBANK",
]

MIN_VALID_QEND = {
    "AUBANK": date(2017, 6, 30),
    "BANDHANBNK": date(2018, 3, 31),
    "IDFCFIRSTB": date(2015, 12, 31),
    "RBLBANK": date(2016, 9, 30),
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://www.nseindia.com/",
}

_thread_local = threading.local()


def get_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        s = requests.Session()
        s.get("https://www.nseindia.com", headers=HEADERS, timeout=20)
        _thread_local.session = s
    return _thread_local.session


def to_fy(d: date) -> str:
    m, y = d.month, d.year
    if m in (4, 5, 6):
        return f"Q1_FY{y + 1}"
    if m in (7, 8, 9):
        return f"Q2_FY{y + 1}"
    if m in (10, 11, 12):
        return f"Q3_FY{y + 1}"
    return f"Q4_FY{y}"


def parse_an_dt(s: str) -> Optional[datetime]:
    if not s:
        return None
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
        try:
            return datetime.strptime(s.strip(), fmt)
        except ValueError:
            pass
    return None


def parse_short_dt(s: str) -> Optional[date]:
    if not s:
        return None
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    return None


def expected_qends_for_bank(sym: str) -> List[date]:
    min_d = MIN_VALID_QEND.get(sym, date(2014, 6, 30))
    out = []
    for fy in range(2015, 2028):
        for m, day in [(6, 30), (9, 30), (12, 31), (3, 31)]:
            y = fy - 1 if m in (6, 9, 12) else fy
            d = date(y, m, day)
            if min_d <= d <= date(2026, 9, 30):
                out.append(d)
    return out


def classify_announcement(a: Dict[str, Any], qend: date) -> Tuple[Optional[str], int]:
    """
    Returns (doc_role, priority_score) or (None, 0) if irrelevant.
    doc_role in {'FR', 'PR', 'IP'}.
    """
    desc = (a.get("desc") or "").strip().lower()
    txt = (a.get("attchmntText") or "").strip().lower()
    att = (a.get("attchmntFile") or "").strip()
    if not att or att == "-":
        return None, 0

    # Ignore irrelevant corporate intimations
    ignore_terms = [
        "newspaper", "transcript", "audio", "recording", "intimation of board meeting",
        "prior intimation", "trading window", "loss of share", "certificate", "esop",
        "esos", "postal ballot", "agm", "egm", "monitoring agency", "credit rating",
        "mclr", "marginal cost", "base rate", "reappointment", "cessation", "secretarial",
        "related party", "deviation", "statement of deviation", "reconciliation of share",
        "investor grievance", "compliance certificate", "intimation of analyst", "schedule of analyst",
        "outcome of analyst", "notice of board meeting",
    ]
    if any(t in desc for t in ignore_terms):
        return None, 0
    if any(t in txt for t in ["audio recording", "transcript of earnings", "newspaper publication", "intimation of board meeting to be held", "prior intimation"]):
        return None, 0

    # Month/quarter words that confirm relevance to this qend
    q_month_words = {
        6: ["june 30", "30th june", "30 june", "q1", "first quarter", "3006", "jun"],
        9: ["september 30", "30th september", "30 september", "sep 30", "q2", "second quarter", "half year", "3009", "sep"],
        12: ["december 31", "31st december", "31 december", "dec 31", "q3", "third quarter", "nine month", "3112", "dec"],
        3: ["march 31", "31st march", "31 march", "mar 31", "q4", "fourth quarter", "year ended", "annual", "3103", "mar"],
    }[qend.month]

    combined = f"{desc} {txt} {att.lower()}"
    has_q_hint = any(w in combined for w in q_month_words)

    if "financial result" in desc or ("outcome of board meeting" in desc and ("result" in txt or "result" in att.lower() or has_q_hint)):
        score = 100
        if "financial result" in desc:
            score += 20
        if has_q_hint:
            score += 10
        if "standalone" in combined or "ufr" in att.lower() or "afr" in att.lower() or "result" in att.lower():
            score += 5
        if "consolidat" in txt and "standalone" not in txt:
            score -= 5
        return "FR", score

    if "press release" in desc or "media release" in desc or "pressrelease" in att.lower() or "mediarelease" in att.lower():
        if "branch" in att.lower() or "mclr" in combined or "rate" in txt and "financial" not in combined:
            return None, 0
        score = 90 + (15 if has_q_hint else 0) + (10 if ("result" in combined or "quarter" in combined or "fy" in combined) else 0)
        return "PR", score

    if "investor presentation" in desc or "presentation" in att.lower() or "ppt" in att.lower():
        score = 80 + (15 if has_q_hint else 0) + (10 if ("result" in combined or "quarter" in combined or "fy" in combined or "financial" in combined) else 0)
        return "IP", score

    return None, 0


def build_quarter_map() -> Dict[str, Dict[str, Any]]:
    mapping: Dict[str, Dict[str, Any]] = {}

    for sym in BANKS:
        anns = json.loads((RAW / "nse_announcements" / f"{sym}_announcements.json").read_text(encoding="utf-8"))
        q_idx = json.loads((RAW / "nse_index" / f"{sym}_quarterly.json").read_text(encoding="utf-8"))
        i_idx = json.loads((RAW / "nse_index" / f"{sym}_integrated.json").read_text(encoding="utf-8"))

        for qend in expected_qends_for_bank(sym):
            fp = to_fy(qend)
            key = f"{sym}|{fp}"

            # Structured filing dates from NSE quarterly & integrated indices
            struct_dates: List[Tuple[datetime, str]] = []
            for row in q_idx:
                if row.get("consolidated") in ("Non-Consolidated", "Standalone") and parse_short_dt(row.get("toDate", "")) == qend:
                    for fld in ("filingDate", "broadCastDate", "exchdisstime"):
                        dt = parse_an_dt(row.get(fld, ""))
                        if dt:
                            struct_dates.append((dt, f"nse_results_{fld}"))
            for row in i_idx:
                if row.get("type") == "Integrated Filing- Financials" and row.get("consolidated") in ("Standalone", "Non-Consolidated"):
                    if parse_short_dt((row.get("qe_Date") or "").title()) == qend:
                        for fld in ("broadcast_Date", "creation_Date"):
                            dt = parse_an_dt(row.get(fld, ""))
                            if dt:
                                struct_dates.append((dt, f"nse_integrated_{fld}"))

            # Announcement PDFs
            w1 = qend + timedelta(days=8)
            w2 = qend + timedelta(days=95 if (qend.year == 2020 and qend.month == 3) else 68)
            best: Dict[str, Tuple[int, datetime, Dict[str, Any]]] = {}
            all_fr_dts: List[datetime] = []

            for a in anns:
                dt = parse_an_dt(a.get("an_dt", ""))
                if not dt or not (w1 <= dt.date() <= w2):
                    continue
                role, score = classify_announcement(a, qend)
                if not role:
                    continue
                if role == "FR":
                    all_fr_dts.append(dt)
                cur = best.get(role)
                # Prefer highest score, then earliest timestamp
                if cur is None or (score, -dt.timestamp()) > (cur[0], -cur[1].timestamp()):
                    best[role] = (score, dt, a)

            # Earliest official publication timestamp across FR announcements and structured results
            cand_dts = all_fr_dts + [d for d, _ in struct_dates]
            if not cand_dts and "PR" in best:
                cand_dts.append(best["PR"][1])
            if not cand_dts and "IP" in best:
                cand_dts.append(best["IP"][1])

            earliest_ts = min(cand_dts) if cand_dts else None

            docs = {}
            for role, (_, dt, a) in best.items():
                url = a["attchmntFile"].strip()
                ext = ".pdf" if url.lower().endswith(".pdf") else (".zip" if url.lower().endswith(".zip") else ".bin")
                local_path = PDF_DIR / sym / f"{sym}_{fp}_{role}{ext}"
                docs[role] = {
                    "url": url,
                    "an_dt": dt.strftime("%Y-%m-%d %H:%M:%S"),
                    "desc": a.get("desc"),
                    "subject": (a.get("attchmntText") or "").strip()[:240],
                    "local_path": str(local_path.relative_to(REPO_ROOT)),
                }

            mapping[key] = {
                "ticker": sym,
                "fiscal_period": fp,
                "reporting_period_end": qend.isoformat(),
                "publication_timestamp": earliest_ts.strftime("%Y-%m-%d %H:%M:%S") if earliest_ts else None,
                "publication_date": earliest_ts.date().isoformat() if earliest_ts else None,
                "docs": docs,
            }

    return mapping


def download_pdf(task: Tuple[str, Path]) -> Tuple[Path, bool]:
    url, dest = task
    if dest.exists() and dest.stat().st_size > 500:
        return dest, True
    s = get_session()
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(2):
        try:
            r = s.get(url, headers=HEADERS, timeout=30)
            if r.status_code == 200 and len(r.content) > 500:
                dest.write_bytes(r.content)
                return dest, True
        except Exception:
            pass
        time.sleep(0.25 * (attempt + 1))
    return dest, False


def main() -> None:
    mapping = build_quarter_map()
    map_path = RAW / "quarter_announcement_map.json"
    map_path.write_text(json.dumps(mapping, indent=2), encoding="utf-8")

    # Determine which quarters lack structured XBRL/resultsData2
    missing_struct = {
        ("AUBANK", "Q2_FY2023"),
        ("AXISBANK", "Q2_FY2023"), ("AXISBANK", "Q3_FY2023"), ("AXISBANK", "Q4_FY2025"), ("AXISBANK", "Q1_FY2026"),
        ("BANDHANBNK", "Q1_FY2023"), ("BANDHANBNK", "Q2_FY2023"), ("BANDHANBNK", "Q1_FY2024"),
        ("BANKBARODA", "Q1_FY2023"),
        ("CANBK", "Q2_FY2023"), ("CANBK", "Q4_FY2025"), ("CANBK", "Q1_FY2026"),
        ("FEDERALBNK", "Q1_FY2023"), ("FEDERALBNK", "Q2_FY2023"), ("FEDERALBNK", "Q4_FY2025"),
        ("HDFCBANK", "Q4_FY2025"),
        ("ICICIBANK", "Q1_FY2023"),
        ("IDFCFIRSTB", "Q4_FY2025"), ("IDFCFIRSTB", "Q1_FY2026"),
        ("INDUSINDBK", "Q2_FY2023"), ("INDUSINDBK", "Q4_FY2025"),
        ("KOTAKBANK", "Q4_FY2025"),
        ("PNB", "Q4_FY2025"), ("PNB", "Q1_FY2026"),
        ("RBLBANK", "Q1_FY2023"),
        ("SBIN", "Q1_FY2023"), ("SBIN", "Q4_FY2025"), ("SBIN", "Q1_FY2026"),
        ("YESBANK", "Q1_FY2023"), ("YESBANK", "Q4_FY2025"),
    }

    # Select:
    # - ALL Press Releases (PR)
    # - Financial Results (FR) for missing_struct + recent quarters (>= 2023-01-01) + Q1_FY2019/Q1_FY2021 verification anchors
    # - Investor Presentations (IP) only when PR is absent (to avoid downloading hundreds of 15MB+ slide decks redundantly)
    tasks: List[Tuple[str, Path]] = []
    for rec in mapping.values():
        sym = rec["ticker"]
        fp = rec["fiscal_period"]
        qend = rec["reporting_period_end"]
        docs = rec["docs"]

        for role, info in docs.items():
            url = info["url"]
            if not url.lower().endswith(".pdf"):
                continue
            dest = REPO_ROOT / info["local_path"]
            keep = False
            if role == "PR":
                keep = True
            elif role == "FR":
                if (sym, fp) in missing_struct or qend >= "2023-01-01" or fp in ("Q1_FY2017", "Q1_FY2019", "Q1_FY2021"):
                    keep = True
            elif role == "IP":
                if "PR" not in docs:
                    keep = True
            if keep:
                tasks.append((url, dest))

    pending = [t for t in tasks if not (t[1].exists() and t[1].stat().st_size > 500)]
    print(f"Mapped {len(mapping)} bank-quarters. Targeted PDFs={len(tasks)}, pending={len(pending)}", flush=True)

    ok_cnt = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(download_pdf, t) for t in pending]
        for idx, f in enumerate(as_completed(futs), 1):
            _, ok = f.result()
            if ok:
                ok_cnt += 1
            if idx % 100 == 0 or idx == len(futs):
                print(f"PDF Progress: {idx}/{len(futs)} (ok={ok_cnt})", flush=True)


if __name__ == "__main__":
    main()
