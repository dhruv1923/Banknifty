"""
Phase 3 Source Discovery & Archival Downloader (NSE Official Filings).

Downloads and caches locally (idempotently, resumably):
1. NSE XBRL XML files (Quarterly + Annual + Integrated Filings)
2. NSE corporates-financial-results-data JSONs (for all standalone & annual rows)
3. NSE corporate-announcements (2014-04-01 to 2026-12-06)
4. NSE corporates-corporateActions (dividends & corporate events)
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_ROOT = REPO_ROOT / "data" / "raw" / "fundamentals"
NSE_INDEX_DIR = RAW_ROOT / "nse_index"
NSE_XBRL_DIR = RAW_ROOT / "nse_xbrl"
NSE_DATA_DIR = RAW_ROOT / "nse_results_data"
NSE_ANN_DIR = RAW_ROOT / "nse_announcements"
NSE_CA_DIR = RAW_ROOT / "nse_corporate_actions"
BSE_ANN_DIR = RAW_ROOT / "bse_announcements"

for d in [NSE_INDEX_DIR, NSE_XBRL_DIR, NSE_DATA_DIR, NSE_ANN_DIR, NSE_CA_DIR, BSE_ANN_DIR]:
    d.mkdir(parents=True, exist_ok=True)

BANKS = [
    "AUBANK", "AXISBANK", "BANDHANBNK", "BANKBARODA", "CANBK",
    "FEDERALBNK", "HDFCBANK", "ICICIBANK", "IDFCFIRSTB", "INDUSINDBK",
    "KOTAKBANK", "PNB", "RBLBANK", "SBIN", "YESBANK",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}

_thread_local = threading.local()


def get_thread_nse_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        s = requests.Session()
        s.get("https://www.nseindia.com", headers=HEADERS, timeout=20)
        _thread_local.session = s
    return _thread_local.session


def parse_nse_date(dt_str: str) -> datetime | None:
    if not dt_str:
        return None
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(dt_str.strip(), fmt)
        except ValueError:
            pass
    return None


def safe_get_json(url: str, headers: Dict[str, str], retries: int = 2) -> Any:
    s = get_thread_nse_session()
    for attempt in range(retries):
        try:
            r = s.get(url, headers=headers, timeout=20)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (401, 403):
                s.get("https://www.nseindia.com", headers=HEADERS, timeout=15)
        except Exception:
            pass
        time.sleep(0.3 * (attempt + 1))
    return None


def safe_get_bytes(url: str, headers: Dict[str, str], retries: int = 2) -> bytes | None:
    s = get_thread_nse_session()
    for attempt in range(retries):
        try:
            r = s.get(url, headers=headers, timeout=25)
            if r.status_code == 200 and r.content:
                return r.content
        except Exception:
            pass
        time.sleep(0.3 * (attempt + 1))
    return None


def _download_one(task: Tuple[str, str, str, Path]) -> Tuple[str, bool]:
    kind, sym, url, out_path = task
    if out_path.exists():
        return (kind, True)
    h2 = {**HEADERS, "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-financial-results"}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "xbrl":
        content = safe_get_bytes(url, h2)
        if content and b"<" in content[:150]:
            out_path.write_bytes(content)
            return (kind, True)
        return (kind, False)
    else:
        js = safe_get_json(url, h2)
        if isinstance(js, dict):
            out_path.write_text(json.dumps(js, indent=2), encoding="utf-8")
            return (kind, True)
        return (kind, False)


def fetch_nse_structured_filings(max_workers: int = 4) -> None:
    cutoff = datetime(2014, 1, 1)
    tasks: List[Tuple[str, str, str, Path]] = []

    for sym in BANKS:
        q_rows = json.loads((NSE_INDEX_DIR / f"{sym}_quarterly.json").read_text(encoding="utf-8"))
        a_rows = json.loads((NSE_INDEX_DIR / f"{sym}_annual.json").read_text(encoding="utf-8"))
        i_rows = json.loads((NSE_INDEX_DIR / f"{sym}_integrated.json").read_text(encoding="utf-8"))

        for row in q_rows + a_rows:
            if row.get("consolidated") not in ("Non-Consolidated", "Standalone"):
                continue
            td = parse_nse_date(row.get("toDate", ""))
            if not (td and td >= cutoff):
                continue

            xurl = row.get("xbrl")
            if xurl and not str(xurl).endswith("/-"):
                fname = xurl.rstrip("/").split("/")[-1]
                tasks.append(("xbrl", sym, xurl, NSE_XBRL_DIR / sym / fname))

            seq = str(row.get("seqNumber", "")).strip()
            if seq:
                url = (
                    "https://www.nseindia.com/api/corporates-financial-results-data"
                    f"?index=equities&params={row.get('params','')}&seq_id={seq}"
                    f"&industry={row.get('industry','')}&ind={row.get('indAs','')}&format={row.get('format','')}"
                )
                tasks.append(("data2", sym, url, NSE_DATA_DIR / sym / f"{seq}.json"))

        for row in i_rows:
            if row.get("type") != "Integrated Filing- Financials":
                continue
            if row.get("consolidated") not in ("Standalone", "Non-Consolidated"):
                continue
            xurl = row.get("xbrl")
            if xurl and not str(xurl).endswith("/-"):
                fname = xurl.rstrip("/").split("/")[-1]
                tasks.append(("xbrl", sym, xurl, NSE_XBRL_DIR / sym / fname))

    pending = [t for t in tasks if not t[3].exists()]
    print(f"Total structured tasks: {len(tasks)}, pending downloads: {len(pending)}", flush=True)
    ok_cnt = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_download_one, t) for t in pending]
        for idx, f in enumerate(as_completed(futs), 1):
            _, ok = f.result()
            if ok:
                ok_cnt += 1
            if idx % 100 == 0 or idx == len(futs):
                print(f"Progress: {idx}/{len(futs)} completed (ok={ok_cnt})", flush=True)


def main() -> None:
    fetch_nse_structured_filings(max_workers=4)


if __name__ == "__main__":
    main()
