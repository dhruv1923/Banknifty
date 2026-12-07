# BANKQUANT Phase 3: Final Read-Only Acceptance Audit (`PHASE3_FINAL_ACCEPTANCE_AUDIT.md`)

**Audit Date:** 2026-12-07  
**Audit Scope:** Independent read-only acceptance verification of completed Phase 3 deliverables, `research_bank_genuine.duckdb`, raw NSE source archives, provenance manifests, and automated tests.  
**Data Integrity Constraint Applied:** Zero rebuilds, zero re-extraction, zero dataset overwrites, zero code edits.

---

## Executive Verdict Summary

| # | Audit Area | Verdict | Key Finding |
|---|---|---|---|
| 1 | Primary CSV & JSON Deliverables (`6` core files + provenance registry) | **PASS** | All exist and parse cleanly (`708` quarterly, `155` annual, `20,197` raw line items, `28` issuer history, `1,349` source manifest, audit JSON). |
| 2 | `research_bank_genuine.duckdb` Table Counts | **PASS** | Read-only SQL counts match deliverables 1:1 (`708`, `155`, `20,197`, `28`, `1,349`). |
| 3 | All `26` `PARTIALLY_VERIFIED` Quarterly Observations | **WARNING** | All `26` carry valid official provenance, but `16` Reg 33 PDF fallbacks, `9` XBRL rows, and `1` JSON row lack subsets of core ratios/lines; **`3` PDF rows** (`BANDHANBNK Q1_FY2023`, `Q2_FY2023`; `INDUSINDBK Q4_FY2025`) yielded only `0`, `0`, and `1` numeric metrics due to OCR layout / lengthy cover audit qualification pages. |
| 4 | Missing, Ambiguous, or Insufficient Filing Evidence | **WARNING** | `0/708` missing URLs/docs/dates/timestamps and `1,349/1,349` manifest files present on disk with valid SHA-256 hashes; `WARNING` for the `3` sparse Reg 33 PDF extractions (`<6` metrics) and `165` supplemental PR/IP manifest entries flagged `PARTIALLY_VERIFIED`. |
| 5 | `30` Non-Overlapping Original-Source Spot Checks | **PASS** | `30/30` matched CSV, DuckDB, and raw cached XML/JSON/PDF filings (avoiding all `44` earlier pairs; total spot-checked = `74/708` = `10.5%`). |
| 6 | Official Source URL Accessibility | **PASS** | `100%` point to official NSE domains (`nsearchives.nseindia.in`, `www.nseindia.com`); `45/45` stratified live HTTP checks returned `200 OK` (NSE API requires browser session cookies; `1,349/1,349` local SHA-256 hashes match disk bytes). |
| 7 | `15` Bank Identities & Issuer-History Boundaries | **WARNING** | All `15` tickers match across CSV, DuckDB, and `issuer_history.csv` with `0` pre-listing boundary violations; `WARNING` because `bank_name` in `bank_fundamentals_quarterly.csv` uses static `'IDFC First Bank Limited'` on pre-Dec-2018 rows rather than `'IDFC Bank Limited (NSE: IDFCBANK)'`, and `companies`/`constituent_history` are `PARTIALLY_VERIFIED` post-2020. |
| 8 | Zero Fixture / Synthetic Contamination in Genuine DB | **PASS** | `0` `FIXTURE_INGESTION` rows; all `708` rows carry `VERIFIED_GENUINE`; fixture DB `research_bank.duckdb` untouched (`14` companies, `616` obs, `40,194` prices, `5,742` benchmarks). |
| 9 | Existing Genuine `prices` & `benchmarks` Unchanged | **PASS** | `prices` = `80,779` rows (`15` symbols, `1996-01-01`..`2026-12-04`) and `benchmarks` = `4,729` rows (`1` index, `2007-09-17`..`2026-12-04`), matching `provenance_registry_genuine.json`. |
| 10 | Automated Test Suite (`python -m pytest -v`) | **PASS** | `31 passed, 2 warnings in 24.38s` with zero test/code edits. |

> **Scope & Verification Transparency Statement:**  
> This audit strictly distinguishes three assurance tiers:
> 1. **Automated Structural & Integrity Validation (`708/708` rows):** Uniqueness, Indian FY labels, `reporting_basis == 'STANDALONE'`, NSE trading-calendar effective dates, issuer listing bounds, and DuckDB parity across all `708` observations.
> 2. **Original-Source Spot Verification (`74/708` rows = `10.5%`):** Direct comparison of CSV + DuckDB figures against raw XML tags, `resultsData2` JSON fields, and extracted PDF text (`44/44` prior audit + `30/30` non-overlapping checks in Check 5).
> 3. **Uninspected Remainder (`634/708` rows):** Covered by automated validation and parser/file integrity rules, **not** claimed as individually inspected one-by-one against visual PDFs.

---

## Detailed Findings by Audit Check

### Check 1 — Primary CSV & JSON Deliverables (**PASS**)
All six deliverables plus the genuine provenance registry exist, are readable, and contain exact expected schemas:
- `fundamentals/bank_fundamentals_quarterly.csv`: `667,031` bytes, `708` rows, `49` columns.
- `fundamentals/bank_fundamentals_annual.csv`: `73,897` bytes, `155` rows, `40` columns.
- `fundamentals/fundamentals_raw_line_items.csv`: `6,250,145` bytes, `20,197` rows, `15` columns.
- `fundamentals/issuer_history.csv`: `9,149` bytes, `28` rows, `8` columns.
- `provenance/fundamentals_source_manifest.csv`: `565,733` bytes, `1,349` rows, `12` columns.
- `provenance/phase3_audit_summary.json`: `27,518` bytes, valid JSON.
- Supporting provenance metadata: `data/metadata/provenance_registry_genuine.json` (`5,149` bytes, valid JSON).

### Check 2 — `research_bank_genuine.duckdb` Table Counts (**PASS**)
Verified via read-only `duckdb.connect(..., read_only=True)`:
- `fundamental_observations`: `708` (`442 NSE_XBRL_REG33`, `236 NSE_RESULTS_API`, `30 NSE_REG33_FILING_PDF`)
- `bank_fundamentals_annual`: `155`
- `fundamentals_raw_line_items`: `20,197`
- `issuer_history`: `28`
- `fundamentals_source_manifest`: `1,349`
- `companies`: `15` | `prices`: `80,779` | `benchmarks`: `4,729`

### Check 3 — Complete Inventory of All `26` `PARTIALLY_VERIFIED` Quarterly Observations (**WARNING**)

Reasons fall into three transparent categories:
1. **`NSE_REG33_FILING_PDF` Partial OCR / Multi-Column Layouts (`16` rows):** Official FR/PR/IP PDFs exist and are archived, but OCR column misalignment or lengthy auditor-qualification cover pages prevented full extraction of all core P&L/NPA lines (`0`–`11` metrics extracted vs. full XBRL rows; notably `BANDHANBNK Q1_FY2023`, `BANDHANBNK Q2_FY2023`, and `INDUSINDBK Q4_FY2025` have `0`, `0`, and `1` extracted metrics respectively).
2. **`NSE_XBRL_REG33` Partial Core Ratios (`9` rows):** `8` `YESBANK` quarters (`Q2_FY2021`–`Q2_FY2023` plus `Q2_FY2025`) where XBRL `10,000x`-divided NPA% tags (`0.0013`–`0.0017`) were stripped as erroneous and CRAR was unavailable in XBRL/PR, plus `BANDHANBNK Q1_FY2021` and `ICICIBANK Q1_FY2025` missing GNPA%/NNPA%/CRAR.
3. **`NSE_RESULTS_API` Missing Ratios (`1` row):** `IDFCFIRSTB Q2_FY2020` where legacy `resultsData2` JSON omitted `gross_npa_ratio`, `net_npa_ratio`, and `capital_adequacy_ratio`.

| # | Ticker | Fiscal Period | Source | Source Document | Populated (`N/28`) | Missing Core Metrics / Exact Reason |
|---:|---|---|---|---|---:|---|
| 1 | `AUBANK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `AUBANK_Q2_FY2023_FR.pdf` (`p.2–6` + `IP#p.6–7`) | `11` | Missing `interest_income`, `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `EPS` (OCR P&L table row misalignment; BS & IP ratios recovered). |
| 2 | `BANDHANBNK` | `Q1_FY2021` | `NSE_XBRL_REG33` | `BANKING_57814_286719_15072020044807_WEB.xml` | `13` | Missing `gross_npa_ratio`, `net_npa_ratio`, `capital_adequacy_ratio`. |
| 3 | `BANDHANBNK` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `BANDHANBNK_Q1_FY2023_FR.pdf` (`p.3–7`) | `0` | **Sparse Extraction (`WARNING`):** All `13` core metrics `NULL`; scanned FR PDF OCR placed numbers in separate blocks below row labels. |
| 4 | `BANDHANBNK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `BANDHANBNK_Q2_FY2023_FR.pdf` (`p.3–7`) | `0` | **Sparse Extraction (`WARNING`):** All `13` core metrics `NULL`; scanned FR PDF OCR split labels and numeric columns. |
| 5 | `BANKBARODA` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `BANKBARODA_Q1_FY2023_FR.pdf` (`p.2–6` + `IP#p.3`) | `11` | Missing `profit_after_tax`, `gross_npa`, `net_npa`, `gross_npa_ratio`, `net_npa_ratio`. |
| 6 | `CANBK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `CANBK_Q2_FY2023_FR.pdf` (`p.2–3` + `PR#p.2`) | `7` | Missing `interest_income`, `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `EPS` (PR ratios & BS assets recovered; P&L table OCR missed). |
| 7 | `CANBK` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `CANBK_Q4_FY2025_FR.pdf` (`p.2–3` + `PR#p.2–3`) | `9` | Missing `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `EPS`. |
| 8 | `CANBK` | `Q1_FY2026` | `NSE_REG33_FILING_PDF` | `CANBK_Q1_FY2026_FR.pdf` (`p.2–3` + `PR#p.2`) | `8` | Missing `interest_income`, `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `EPS`. |
| 9 | `FEDERALBNK` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `FEDERALBNK_Q4_FY2025_FR.pdf` (`p.6–10` + `PR#p.2,4`) | `9` | Missing `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `EPS`. |
| 10 | `ICICIBANK` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `ICICIBANK_Q1_FY2023_FR.pdf` (`p.2–3` + `IP#p.6,14`) | `8` | Missing `total_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `gross_npa_ratio`, `EPS`. |
| 11 | `ICICIBANK` | `Q1_FY2025` | `NSE_XBRL_REG33` | `BANKING_109642_1204391_27072024032824.xml` | `17` | Missing `gross_npa_ratio`, `net_npa_ratio`. |
| 12 | `IDFCFIRSTB` | `Q2_FY2020` | `NSE_RESULTS_API` | `NSE_resultsData2_seq_1069465.json` | `12` | Missing `gross_npa_ratio`, `net_npa_ratio`, `capital_adequacy_ratio`. |
| 13 | `IDFCFIRSTB` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `IDFCFIRSTB_Q4_FY2025_FR.pdf` (`p.6–10`) | `9` | Missing `PBT`, `PAT`, `net_npa`, `gross_npa_ratio`, `net_npa_ratio`, `EPS`. |
| 14 | `INDUSINDBK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `INDUSINDBK_Q2_FY2023_FR.pdf` (`p.5–9` + `PR#p.2–4`) | `6` | Missing `interest_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `net_npa_ratio`. |
| 15 | `INDUSINDBK` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `INDUSINDBK_Q4_FY2025_FR.pdf` (`p.7–11`) | `1` | **Sparse Extraction (`WARNING`):** Only `total_assets` captured (`13` core metrics `NULL`); lengthy audit qualification notes displaced Reg 33 table beyond page-window scan. |
| 16 | `PNB` | `Q1_FY2026` | `NSE_REG33_FILING_PDF` | `PNB_Q1_FY2026_FR.pdf` (`p.2–3` + `PR#p.2–4`) | `6` | Missing `interest_income`, `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `EPS`. |
| 17 | `SBIN` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `SBIN_Q1_FY2023_FR.pdf` (`p.2–6` + `PR#p.2`) | `6` | Missing `interest_income`, `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `net_npa_ratio`, `EPS`. |
| 18 | `SBIN` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `SBIN_Q4_FY2025_FR.pdf` (`p.2–6` + `PR#p.2`) | `8` | Missing `interest_income`, `total_income`, `interest_expense`, `net_interest_income`, `operating_profit`, `PBT`, `PAT`, `gross_npa`, `net_npa`, `EPS`. |
| 19 | `YESBANK` | `Q2_FY2021` | `NSE_XBRL_REG33` | `BANKING_65860_367956_03122020125518_WEB.xml` | `12` | Missing `gross_npa_ratio`, `net_npa_ratio` (10,000x XBRL macro scaling bug stripped), `capital_adequacy_ratio`. |
| 20 | `YESBANK` | `Q3_FY2021` | `NSE_XBRL_REG33` | `BANKING_66238_397645_22012021070931_WEB.xml` | `14` | Missing `gross_npa_ratio`, `net_npa_ratio` (stripped), `capital_adequacy_ratio`. |
| 21 | `YESBANK` | `Q4_FY2021` | `NSE_XBRL_REG33` | `BANKING_69618_445483_01052021053758_WEB.xml` | `13` | Missing `gross_npa_ratio`, `net_npa_ratio` (stripped), `capital_adequacy_ratio`. |
| 22 | `YESBANK` | `Q1_FY2022` | `NSE_XBRL_REG33` | `BANKING_73308_495047_23072021082418_WEB.xml` | `14` | Missing `gross_npa_ratio`, `net_npa_ratio` (stripped), `capital_adequacy_ratio`. |
| 23 | `YESBANK` | `Q2_FY2022` | `NSE_XBRL_REG33` | `BANKING_76710_545799_25102021065803_WEB.xml` | `12` | Missing `gross_npa_ratio`, `net_npa_ratio` (stripped), `capital_adequacy_ratio`. |
| 24 | `YESBANK` | `Q4_FY2022` | `NSE_XBRL_REG33` | `BANKING_83813_650067_30042022050136_WEB.xml` | `13` | Missing `gross_npa_ratio`, `net_npa_ratio` (stripped), `capital_adequacy_ratio`. |
| 25 | `YESBANK` | `Q2_FY2023` | `NSE_XBRL_REG33` | `BANKING_791166_5291_22102022181112_WEB.xml` | `18` | Missing `gross_npa_ratio`, `net_npa_ratio` (stripped), `capital_adequacy_ratio`. |
| 26 | `YESBANK` | `Q2_FY2025` | `NSE_XBRL_REG33` | `BANKING_113520_1289774_26102024034643.xml` | `17` | Missing `gross_npa_ratio`, `net_npa_ratio`, `capital_adequacy_ratio`. |

### Check 4 — Rows Where Original Filing Evidence Is Missing, Ambiguous, or Insufficient (**WARNING**)
- Missing `source_url`: `0 / 708`
- Missing `source_document`: `0 / 708`
- Missing `publication_date`, `publication_timestamp`, or `effective_date`: `0 / 708`
- Source manifest disk & hash integrity: `1,349 / 1,349` local files exist on disk (`0` missing, `0` SHA-256 checksum mismatches; `1,184 VERIFIED`, `165 PARTIALLY_VERIFIED` across `102 PRESS_RELEASE_PDF`, `60 INVESTOR_PRESENTATION_PDF`, and `3 REG33_PDF`).
- Rows with `< 6` extracted metrics despite archived source files: **3 rows** (`BANDHANBNK Q1_FY2023` (`0` metrics, `BANDHANBNK_Q1_FY2023_FR.txt` = `33,784` B), `BANDHANBNK Q2_FY2023` (`0` metrics, `BANDHANBNK_Q2_FY2023_FR.txt` = `34,080` B), `INDUSINDBK Q4_FY2025` (`1` metric, `INDUSINDBK_Q4_FY2025_FR.txt` = `55,766` B)). Original PDF filings exist and are authentic; extraction coverage on these 3 rows is insufficient and left as `NULL` rather than fabricated.

### Check 5 — Independent Source Verification of `30` Non-Overlapping Observations (**PASS**)
Selected `30` `(ticker, fiscal_period)` observations across all `15` banks (zero overlap with the `44` observations in `phase3_audit_summary.json`), verifying CSV values against both DuckDB and the raw cached XML, JSON, or `[PAGE N]` PDF text files (`30 / 30` matched):

| # | Ticker | Fiscal Period | Source | Metric | CSV | DuckDB | Raw Filing Evidence | Status |
|---:|---|---|---|---|---:|---:|---|---|
| 1 | `AUBANK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `gross_npa_ratio` | `1.90` | `1.90` | `PDF AUBANK_Q2_FY2023_FR.txt` | MATCH |
| 2 | `AUBANK` | `Q2_FY2020` | `NSE_RESULTS_API` | `operating_profit` | `277.6982` | `277.6982` | `JSON 1069067.json re_oper_exp_bef_pro_cont=27769.82` | MATCH |
| 3 | `AXISBANK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `gross_npa_ratio` | `2.50` | `2.50` | `PDF AXISBANK_Q2_FY2023_FR.txt` | MATCH |
| 4 | `AXISBANK` | `Q4_FY2017` | `NSE_RESULTS_API` | `profit_after_tax` | `1225.10` | `1225.10` | `JSON 1020929.json re_net_profit=122510` | MATCH |
| 5 | `BANDHANBNK` | `Q1_FY2024` | `NSE_REG33_FILING_PDF` | `provisions_and_contingencies` | `602.0874` | `602.0874` | `PDF BANDHANBNK_Q1_FY2024_FR.txt` | MATCH |
| 6 | `BANDHANBNK` | `Q4_FY2020` | `NSE_XBRL_REG33` | `EPS` | `3.21` | `3.21` | `XML BANKING_55098_254554_13052020030745_WEB.xml` (`OneD`) | MATCH |
| 7 | `BANKBARODA` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `EPS` | `4.19` | `4.19` | `PDF BANKBARODA_Q1_FY2023_FR.txt` | MATCH |
| 8 | `BANKBARODA` | `Q1_FY2018` | `NSE_RESULTS_API` | `EPS` | `0.88` | `0.88` | `JSON 1029345.json re_basic_eps=0.88` | MATCH |
| 9 | `CANBK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `capital_adequacy_ratio` | `16.51` | `16.51` | `PDF CANBK_Q2_FY2023_FR.txt` | MATCH |
| 10 | `CANBK` | `Q1_FY2018` | `NSE_RESULTS_API` | `interest_income` | `10195.59` | `10195.59` | `JSON 1027812.json re_int_earned=1019559` | MATCH |
| 11 | `FEDERALBNK` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `profit_before_tax` | `806.69` | `806.69` | `PDF FEDERALBNK_Q1_FY2023_FR.txt` | MATCH |
| 12 | `FEDERALBNK` | `Q1_FY2018` | `NSE_RESULTS_API` | `profit_before_tax` | `321.41` | `321.41` | `JSON 1028042.json re_pro_loss_bef_tax=32141` | MATCH |
| 13 | `HDFCBANK` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `profit_after_tax` | `17616.14` | `17616.14` | `PDF HDFCBANK_Q4_FY2025_FR.txt` | MATCH |
| 14 | `HDFCBANK` | `Q1_FY2018` | `NSE_RESULTS_API` | `EPS` | `15.20` | `15.20` | `JSON 1027959.json re_basic_eps=15.2` | MATCH |
| 15 | `ICICIBANK` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `capital_adequacy_ratio` | `18.04` | `18.04` | `PDF ICICIBANK_Q1_FY2023_FR.txt` | MATCH |
| 16 | `ICICIBANK` | `Q1_FY2018` | `NSE_RESULTS_API` | `EPS` | `3.20` | `3.20` | `JSON 1028090.json re_basic_eps=3.2` | MATCH |
| 17 | `IDFCFIRSTB` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `capital_adequacy_ratio` | `15.48` | `15.48` | `PDF IDFCFIRSTB_Q4_FY2025_FR.txt` | MATCH |
| 18 | `IDFCFIRSTB` | `Q1_FY2019` | `NSE_XBRL_REG33` | `interest_income` | `2321.1489` | `2321.1489` | `XML BANKING_37567_30595_30072018054448_WEB.xml` (`OneD`) | MATCH |
| 19 | `INDUSINDBK` | `Q2_FY2023` | `NSE_REG33_FILING_PDF` | `gross_npa_ratio` | `2.11` | `2.11` | `PDF INDUSINDBK_Q2_FY2023_FR.txt` | MATCH |
| 20 | `INDUSINDBK` | `Q1_FY2018` | `NSE_RESULTS_API` | `operating_profit` | `1588.53` | `1588.53` | `JSON 1027706.json re_oper_exp_bef_pro_cont=158853` | MATCH |
| 21 | `KOTAKBANK` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `profit_before_tax` | `6351.10` | `6351.10` | `PDF KOTAKBANK_Q4_FY2025_FR.txt` | MATCH |
| 22 | `KOTAKBANK` | `Q1_FY2018` | `NSE_RESULTS_API` | `profit_after_tax` | `912.73` | `912.73` | `JSON 1027818.json re_net_profit=91273` | MATCH |
| 23 | `PNB` | `Q4_FY2025` | `NSE_REG33_FILING_PDF` | `provisions_and_contingencies` | `359.67` | `359.67` | `PDF PNB_Q4_FY2025_FR.txt` | MATCH |
| 24 | `PNB` | `Q1_FY2018` | `NSE_RESULTS_API` | `EPS` | `1.61` | `1.61` | `JSON 1028363.json re_basic_eps=1.61` | MATCH |
| 25 | `RBLBANK` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `gross_npa_ratio` | `4.08` | `4.08` | `PDF RBLBANK_Q1_FY2023_FR.txt` | MATCH |
| 26 | `RBLBANK` | `Q4_FY2019` | `NSE_XBRL_REG33` | `EPS` | `5.79` | `5.79` | `XML BANKING_43584_97044_18042019074456_WEB.xml` (`OneD`) | MATCH |
| 27 | `SBIN` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `capital_adequacy_ratio` | `13.43` | `13.43` | `PDF SBIN_Q1_FY2023_FR.txt` | MATCH |
| 28 | `SBIN` | `Q1_FY2018` | `NSE_RESULTS_API` | `interest_income` | `54905.42` | `54905.42` | `JSON 1029316.json re_int_earned=5490542` | MATCH |
| 29 | `YESBANK` | `Q1_FY2023` | `NSE_REG33_FILING_PDF` | `operating_profit` | `589.83` | `589.83` | `PDF YESBANK_Q1_FY2023_FR.txt` | MATCH |
| 30 | `YESBANK` | `Q1_FY2018` | `NSE_RESULTS_API` | `profit_before_tax` | `1418.42` | `1418.42` | `JSON 1028052.json re_pro_loss_bef_tax=141842` | MATCH |

### Check 6 — Source URL Integrity & Live Accessibility (**PASS**)
- URL Domain Distribution: `708/708` quarterly URLs (`472` `nsearchives.nseindia.in`, `236` `www.nseindia.com`), `1,349/1,349` manifest URLs (`1,113` `nsearchives.nseindia.in`, `236` `www.nseindia.com`), and `28/28` issuer-history URLs (`15` `nsearchives.nseindia.in`, `13` `www.nseindia.com`).
- Live HTTP Verification (`45` stratified URLs tested via NSE session):
  - `XBRL_XML`: `15 / 15` HTTP `200`
  - `ARCHIVED_PDF`: `15 / 15` HTTP `200`
  - `NSE_API_JSON`: `10 / 10` HTTP `200` (requires NSE session cookies)
  - `ISSUER_PDF`: `5 / 5` HTTP `200`
- Local SHA-256 Integrity: `1,349 / 1,349` cached files verified against `fundamentals_source_manifest.csv` (`0` mismatches). (All `1,349` remote URLs were not blasted simultaneously to avoid NSE rate-limiting.)

### Check 7 — `15` Bank Identities & Issuer-History Boundaries (**WARNING**)
- All `15` symbols (`AUBANK`, `AXISBANK`, `BANDHANBNK`, `BANKBARODA`, `CANBK`, `FEDERALBNK`, `HDFCBANK`, `ICICIBANK`, `IDFCFIRSTB`, `INDUSINDBK`, `KOTAKBANK`, `PNB`, `RBLBANK`, `SBIN`, `YESBANK`) match across `companies`, `issuer_history.csv`, and `bank_fundamentals_quarterly.csv`, with `0` pre-listing quarter violations (`AUBANK >= 2017-06-30`, `BANDHANBNK >= 2018-03-31`, `IDFCFIRSTB >= 2015-12-31`, `RBLBANK >= 2016-09-30`).
- **Warning (`IDFCFIRSTB` Naming):** `36` quarterly rows for `IDFCFIRSTB` use the canonical label `'IDFC First Bank Limited'` in `bank_name` rather than switching to `'IDFC Bank Limited (NSE: IDFCBANK)'` on `Q3_FY2016`–`Q2_FY2019` (`12` rows) or appending `(NSE: IDFCFIRSTB)` as formatted in `issuer_history.csv`.
- **Warning (`companies` / `constituent_history`):** Still marked `PARTIALLY_VERIFIED` in `dataset_authenticity` because NSE `IndexInclExcl.xls` covers NIFTY Bank constituent changes only through `2020-03-19`.

### Check 8 — Zero Fixture / Synthetic Fundamentals in Genuine DB (**PASS**)
- `fundamental_observations` source breakdown in `research_bank_genuine.duckdb`: `442 NSE_XBRL_REG33`, `236 NSE_RESULTS_API`, `30 NSE_REG33_FILING_PDF` — `0` `FIXTURE_INGESTION` rows; `authenticity_status` = `VERIFIED_GENUINE` across all `708` rows.
- Fixture database `data/processed/research_bank.duckdb` remains isolated and untouched (`14` companies, `40,194` prices, `5,742` benchmarks, `616` observations).

### Check 9 — Genuine `prices` & `benchmarks` Unchanged (**PASS**)
- `prices`: `80,779` rows across `15` symbols (`1996-01-01` through `2026-12-04`), matching `PROV_GENUINE_STOCK_PRICES_4b8ad8aa` (`row_count: 80779`) in `data/metadata/provenance_registry_genuine.json`.
- `benchmarks`: `4,729` rows (`1` index `^NSEBANK`, `2007-09-17` through `2026-12-04`), matching `PROV_GENUINE_BENCHMARKS_e5948588` (`row_count: 4729`).

### Check 10 — Automated Test Suite (**PASS**)
Executed `python -m pytest -v` without altering any files: **`31 passed, 2 warnings in 24.38s`** (`0 failed`, `0 skipped`; the `2` warnings are pre-existing SciPy `RuntimeWarning` constant-moment notices in `tests/unit/test_financial_and_missing_data.py::test_portfolio_sorting_with_transaction_costs`).
