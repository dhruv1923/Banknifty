# BANKQUANT Phase 3: Final Warning Remediation Report (`PHASE3_REMEDIATION_REPORT.md`)

**Remediation Date:** 2026-12-07  
**Baseline:** Acceptance audit (`7 PASS`, `3 WARNING`, `0 FAIL`) in `documentation/PHASE3_FINAL_ACCEPTANCE_AUDIT.md`  
**Constraint Compliance:** No full Phase 3 dataset rebuild; no re-extraction across the `682` already-verified rows; `80,779` genuine prices and `4,729` benchmarks preserved intact; raw archives preserved; missing unrecoverable values kept `NULL`.

---

## 1. Pre-Remediation Backups Created

All modified CSVs, metadata, and `research_bank_genuine.duckdb` were backed up prior to edits in `data/processed/backups/pre_remediation_phase3/`:
- `research_bank_genuine.duckdb` (`27,275,264` bytes)
- `bank_fundamentals_quarterly.csv` (`667,031` bytes)
- `bank_fundamentals_annual.csv` (`73,897` bytes)
- `fundamentals_raw_line_items.csv` (`6,250,145` bytes)
- `issuer_history.csv` (`9,149` bytes)
- `fundamentals_source_manifest.csv` (`565,733` bytes)
- `provenance_registry_genuine.json` (`5,149` bytes)

---

## 2. Task 1 — Remediation of `26` `PARTIALLY_VERIFIED` Quarterly Observations

Inspected all `26` `PARTIALLY_VERIFIED` rows (`17` with archived Reg 33 FR/PR PDFs on disk, `9` XBRL/JSON filings without locally archived FR PDFs).

### A. `17` Observations Recovered Directly from Official Standalone Reg 33 PDFs (**RESOLVED**)
Each page was visually rendered and inspected directly against the original NSE PDF, verified for P&L accounting identities (`interest_income + other_income == total_income`, `total_income - (interest_expense + opex) == operating_profit`, `operating_profit - provisions == PBT`), logged in `fundamentals_raw_line_items.csv` (`REMEDIATED_REG33_*`), and synced to `research_bank_genuine.duckdb`:

| # | Ticker | Fiscal Period | Pages & Original Filing Reference | Metrics Recovered / Summary | New Status |
|---:|---|---|---|---|---|
| 1 | `BANDHANBNK` | `Q1_FY2023` | `BANDHANBNK_Q1_FY2023_FR.pdf` (`p.3–4` Standalone Table & `p.8–9` attached PR) | Recovered full standalone P&L (`NII=2514.42`, `OP=1820.63`, `PBT=1178.20`, `PAT=886.50`), `CRAR=19.44%`, `Tier1=18.3%`, `GNPA=6967.55` (`7.25%`), `NNPA=1749.07` (`1.92%`), `EPS=5.50`, `ROA=2.5%`, `ROE=19.7%`, `NIM=8.0%`, `PCR=74.9%`, `CASA=43.2%`, `Assets=141235.47`, `Deposits=93057.0`. Off-book AUM advances excluded (`total_advances=NULL`). | `VERIFIED` |
| 2 | `BANDHANBNK` | `Q2_FY2023` | `BANDHANBNK_Q2_FY2023_FR.pdf` (`p.3, p.5` Balance Sheet & `p.9–10` PR) | Recovered full standalone P&L (`NII=2193.00`, `OP=1552.89`, `PBT=273.22`, `PAT=209.27`), `Assets=138961.73`, `Deposits=99365.76`, `Advances=90203.36`, `CRAR=19.37%`, `GNPA=6853.85` (`7.19%`), `NNPA=1678.16` (`1.86%`), `EPS=1.30`, `ROA=0.6%`, `ROE=4.5%`, `NIM=7.0%`, `PCR=75.5%`, `CASA=40.8%`. | `VERIFIED` |
| 3 | `INDUSINDBK` | `Q4_FY2025` | `INDUSINDBK_Q4_FY2025_FR.pdf` (`p.17` Audited Standalone Results & `p.18` BS) | Recovered full audited standalone P&L (`II=10633.85`, `OP=-472.51`, `Provisions=2416.57`, `PBT=-2889.08`, `PAT=-2235.99`), `Assets=554018.43`, `Deposits=411078.14`, `Advances=345018.63`, `CRAR=16.24%`, `CET1=15.10%`, `GNPA=11046.39` (`3.13%`), `NNPA=3287.14` (`0.95%`), `ROA=-1.67%`, `EPS=-28.71`. Consolidated PR excluded. | `VERIFIED` |
| 4 | `AUBANK` | `Q2_FY2023` | `AUBANK_Q2_FY2023_FR.pdf` (`p.2` rotated scan + `IP p.6–7`) | Recovered standalone P&L, `GNPA=996.70` (`1.90%`), `NNPA=288.22` (`0.56%`), `EPS=5.27`, `CRAR=23.36%`. | `VERIFIED` |
| 5 | `BANKBARODA` | `Q1_FY2023` | `BANKBARODA_Q1_FY2023_FR.pdf` (`p.2` + `IP p.3`) | Recovered `PAT=2168.13`, `ROA=0.68%`, `CET1=11.24%`, `GNPA=52590.83` (`6.26%`), `NNPA=12652.74` (`1.58%`). | `VERIFIED` |
| 6 | `CANBK` | `Q2_FY2023` | `CANBK_Q2_FY2023_FR.pdf` (`p.2` + `PR p.2`) | Recovered full standalone P&L (`PAT=2525.47`), `CET1=11.14%`, `GNPA=52485.14` (`6.37%`), `NNPA=17286.13` (`2.19%`), `EPS=13.92`. | `VERIFIED` |
| 7 | `CANBK` | `Q4_FY2025` | `CANBK_Q4_FY2025_FR.pdf` (`p.2` + `PR p.2–3`) | Recovered full audited standalone P&L (`PAT=5002.66`), `GNPA=31530.03` (`2.94%`), `NNPA=7353.31` (`0.70%`), `EPS=5.52`, `ROA=1.25%`. | `VERIFIED` |
| 8 | `CANBK` | `Q1_FY2026` | `CANBK_Q1_FY2026_FR.pdf` (`p.2` + `PR p.2`) | Recovered full standalone P&L (`PAT=4752.03`), `GNPA=29518.43` (`2.69%`), `NNPA=6765.24` (`0.63%`), `EPS=5.24`, `ROA=1.14%`. | `VERIFIED` |
| 9 | `FEDERALBNK` | `Q4_FY2025` | `FEDERALBNK_Q4_FY2025_FR.pdf` (`p.6` + `PR p.2,4`) | Recovered full audited standalone P&L (`PAT=1030.23`), `GNPA=4375.54` (`1.84%`), `NNPA=1040.38` (`0.44%`), `EPS=4.20`. | `VERIFIED` |
| 10 | `ICICIBANK` | `Q1_FY2023` | `ICICIBANK_Q1_FY2023_FR.pdf` (`p.2` + `IP p.6,14`) | Recovered standalone P&L (`PAT=6904.94`), `GNPA=33163.15` (`3.41%`), `NNPA=6656.15` (`0.70%`), `ROA=1.98%`, `EPS=9.93`. | `VERIFIED` |
| 11 | `ICICIBANK` | `Q1_FY2025` | `ICICIBANK_Q1_FY2025_FR.pdf` (`p.3` line 19(iii)–(iv)) | Recovered `gross_npa_ratio=2.15%`, `net_npa_ratio=0.43%` (matching existing XBRL customer asset NPA amounts). | `VERIFIED` |
| 12 | `IDFCFIRSTB` | `Q4_FY2025` | `IDFCFIRSTB_Q4_FY2025_FR.pdf` (`p.6`) | Recovered `Provisions=1450.47`, `PBT=361.14`, `PAT=304.08`, `NNPA=1229.92`, `GNPA%=1.87%`, `NNPA%=0.53%`, `ROA=0.36%`, `EPS=0.42`. | `VERIFIED` |
| 13 | `INDUSINDBK` | `Q2_FY2023` | `INDUSINDBK_Q2_FY2023_FR.pdf` (`p.13` + `PR p.2–4`) | Recovered standalone P&L (`PAT=1786.72`), `CET1=15.97%`, `GNPA=5567.12` (`2.11%`), `NNPA=1583.95` (`0.61%`), `ROA=1.78%`, `EPS=23.05`. | `VERIFIED` |
| 14 | `PNB` | `Q1_FY2026` | `PNB_Q1_FY2026_FR.pdf` (`p.2` + `PR p.2–4`) | Recovered standalone P&L (`PAT=1675.00`), `GNPA=42672.97` (`3.78%`), `NNPA=4132.24` (`0.38%`), `ROA=0.37%`, `EPS=1.46`. | `VERIFIED` |
| 15 | `SBIN` | `Q1_FY2023` | `SBIN_Q1_FY2023_FR.pdf` (`p.2` + `PR p.2`) | Recovered standalone P&L (`PAT=6068.08`), `CET1=9.72%`, `GNPA=113271.72` (`3.91%`), `NNPA=28257.92` (`1.00%`), `ROA=0.48%`, `EPS=6.80`. | `VERIFIED` |
| 16 | `SBIN` | `Q4_FY2025` | `SBIN_Q4_FY2025_FR.pdf` (`p.2` + `PR p.2`) | Recovered audited standalone P&L (`PAT=18642.59`), `CET1=10.81%`, `GNPA=76880.20` (`1.82%`), `NNPA=19666.92` (`0.47%`), `ROA=1.12%`, `EPS=20.89`. | `VERIFIED` |
| 17 | `YESBANK` | `Q2_FY2025` | `YESBANK_Q2_FY2025_FR.pdf` (`p.5` + `PR p.2–3`) | Recovered `CRAR=15.6%`, `GNPA%=1.6%`, `NNPA%=0.5%`, `ROA=0.5%`, `NIM=2.4%`, `CASA=32.0%`. | `VERIFIED` |

### B. `9` Remaining `PARTIALLY_VERIFIED` Observations Retained with `NULL` Missing Ratios (**UNRESOLVED — AUTHENTIC LIMITATION DOCUMENTED**)
Per rule *"Do not upgrade a row to VERIFIED solely because its PDF exists"* and *"If they cannot be reliably recovered, retain NULL and document the reason"*, these `9` rows remain explicitly marked **`PARTIALLY_VERIFIED`** in both CSV and DuckDB (`authenticity_status = 'PARTIALLY_VERIFIED'`, `source_authenticity_status = 'VERIFIED_GENUINE'`):
- `BANDHANBNK Q1_FY2021` (`BANKING_57814_286719_15072020044807_WEB.xml`): No FR/PR PDF cached locally; XBRL file itself contains 100x filer-divided placeholder tags (`PercentageOfGrossNpa=0.0001`, `PercentageOfNpa=0.00`, `CET1Ratio=0.0026`), rejected to `NULL`.
- `IDFCFIRSTB Q2_FY2020` (`NSE_resultsData2_seq_1069465.json`): No FR/PR PDF cached locally; NSE `resultsData2` JSON contains 100x-scaled-down placeholders (`re_per_grs_npa=0.03`, `re_grs_npa_per=0.01`, `re_cap_ade_rat=0`, `re_cet_1_ret=0.15`), rejected to `NULL`.
- `YESBANK` `Q2_FY2021`, `Q3_FY2021`, `Q4_FY2021`, `Q1_FY2022`, `Q2_FY2022`, `Q4_FY2022`, `Q2_FY2023` (`7` XBRL filings): No FR/PR PDF cached locally; Yes Bank's XBRL form divided `PercentageOfGrossNpa` and `PercentageOfNpa` by `10,000` (`0.0013`–`0.0017`), stripped to `NULL` rather than fabricated, with `CRAR` also absent.

---

## 3. Task 2 — IDFC Historical Bank Naming (**RESOLVED**)

Verified directly against official NSE filings fetched and inspected during remediation:
- `IDFCBANK_18122018203855_IDFCBANKPRESSRELEASE18122018_179.pdf` (`December 18, 2018`, NSE symbol `IDFCBANK`) — Capital First Limited amalgamation effective `2018-12-18`.
- `listcontract1_141201972037_IDFCBANKNAMECHANGE_017.pdf` (`January 12, 2019`, MCA Certificate of Incorporation pursuant to change of name under Rule 29) — legal name changed from **`IDFC BANK LIMITED`** to **`IDFC FIRST BANK LIMITED`** (`NSE symbol IDFCFIRSTB` effective `2019-01-15`).

**Targeted Corrections Applied (preserving `ticker='IDFCFIRSTB'`, `symbol='IDFCFIRSTB.NS'`, source refs, and all financial figures):**
- Updated `bank_name` to **`IDFC Bank Limited`** on the exact **12 pre-December-2018 quarterly observations** (`Q3_FY2016` ended `2015-12-31` through `Q2_FY2019` ended `2018-09-30`) in both `bank_fundamentals_quarterly.csv` and DuckDB `fundamental_observations`, while keeping **`IDFC First Bank Limited`** on the `32` observations from `Q3_FY2019` (`2018-12-31`) onwards.
- Updated `bank_name` to **`IDFC Bank Limited`** on the **3 pre-December-2018 annual rows** (`FY2016`, `FY2017`, `FY2018`) in `bank_fundamentals_annual.csv` and DuckDB `bank_fundamentals_annual`.
- Aligned `issuer_history.csv` and DuckDB `issuer_history` `issuer_name` strings cleanly so `0 / 708` issuer-interval mismatches remain across the entire dataset.

---

## 4. Task 3 — Historical Constituent Data Separation (**RESOLVED WITH EXPLICIT UNVERIFIED BOUNDARY WARNING**)

Separated the three universe layers cleanly without inventing any NIFTY Bank membership dates:
1. **Current 15-Bank Research Universe (`companies` table):** Marked **`VERIFIED_GENUINE`** (`15` NSE-listed bank equities backed by verified ISINs and `80,779` price records).
2. **Historically Verified NIFTY Bank Constituents (`constituent_history` table & `fundamentals/nifty_bank_verified_history.csv`):** Populated strictly with the **`14`** intervals that have an explicit `INCLUSION` date recorded in official NSE `data/raw/indices/IndexInclExcl.xls` (`2000-05-02` to `2020-03-19`):
   - Closed verified intervals (`VERIFIED_GENUINE`): `ANDHRABANK.NS`, `CANBK.NS` (`2003-05-02`..`2018-04-02`), `IDBI.NS`, `SYNDIBANK.NS`, `UNIONBANK.NS`, `YESBANK.NS` (`2012-04-27`..`2020-03-19`).
   - Open verified inclusion intervals (`PARTIALLY_VERIFIED`, `effective_to = NULL`, `UNVERIFIED_POST_2020`): `AXISBANK.NS`, `BANDHANBNK.NS`, `FEDERALBNK.NS`, `IDFCFIRSTB.NS`, `INDUSINDBK.NS`, `KOTAKBANK.NS`, `PNB.NS`, `RBLBANK.NS`.
3. **Unverified Membership Intervals (`fundamentals/universe_classification.csv`):** Explicitly catalogs pre-`2000-05-02` NIFTY Bank incumbent entries (`HDFCBANK`, `ICICIBANK`, `SBIN`, `BANKBARODA`) and post-`2020-03-19` reconstitutions (`AUBANK`, `CANBK`, `BANDHANBNK`, `RBLBANK`, `YESBANK`, etc.) as **`UNVERIFIED_MEMBERSHIP_INTERVAL`** / `PARTIALLY_VERIFIED`. Therefore `dataset_authenticity` for `constituent_history` remains honestly classified as **`PARTIALLY_VERIFIED`** until official post-2020 NSE Index reconstitution circulars are archived.

---

## 5. Task 4 — Database Verification Status Architecture (**RESOLVED**)

Updated `research_bank_genuine.duckdb` (`fundamental_observations` and `dataset_authenticity`) to prevent genuine source documents from masking partial metric coverage:
- **`source_authenticity_status` (`VARCHAR`):** `'VERIFIED_GENUINE'` across all `708` rows (each row is traced to an archived official NSE filing with SHA-256 checksum).
- **`verification_status` (`VARCHAR`):** `'VERIFIED'` (`699` rows) vs. `'PARTIALLY_VERIFIED'` (`9` rows with stripped 100x/10,000x NPA% or CAR placeholders).
- **`authenticity_status` (`VARCHAR`):** Mirrors true observation verification — `'VERIFIED_GENUINE'` on `699` rows and `'PARTIALLY_VERIFIED'` on the `9` unrecovered rows (never labels partially verified observations as `VERIFIED_GENUINE`).
- **`metric_confidence_summary` (`VARCHAR`):** Explicit extraction tier (`434` `HIGH_STRUCTURED_XBRL`, `235` `HIGH_RESULTS_API`, `30` `VERIFIED_REG33_TABLE_EXTRACTION`, `9` `PARTIAL_MISSING_RATIOS_NULL_RETAINED`).
- **`dataset_authenticity`:** Set `fundamental_observations` table summary status to **`PARTIALLY_VERIFIED`** (`699 VERIFIED, 9 PARTIALLY_VERIFIED`), `companies` to **`VERIFIED_GENUINE`** (`15`), and `constituent_history` to **`PARTIALLY_VERIFIED`** (`14`).

---

## 6. Task 5 — Final Validation & Remaining Unresolved Items

- **CSV vs. DuckDB Parity (`708` rows across `12` core columns):** `0` mismatches.
- **Quarterly Metric Floor:** Minimum populated metrics across all `708` rows improved from `0` to **`11 / 28`** (`0` rows `< 6` metrics).
- **IDFC & Issuer-Interval Check:** `IDFCFIRSTB` shows `12` `'IDFC Bank Limited'` rows (`<= 2018-09-30`) and `32` `'IDFC First Bank Limited'` rows (`>= 2018-12-31`); `0 / 708` issuer-interval mismatches overall.
- **Genuine Market Data Unchanged:** `prices` = `80,779` rows (`15` symbols, `1996-01-01`..`2026-12-04`), `benchmarks` = `4,729` rows (`2007-09-17`..`2026-12-04`).
- **Automated Test Suite (`python -m pytest -v`):** **`31 passed, 2 warnings in 9.07s`** (`0` failures, `0` skipped).

### Unresolved Warnings Preserved Transparently (Not Overstated as Complete)
1. **`9` `PARTIALLY_VERIFIED` XBRL/JSON Quarterly Observations (`BANDHANBNK Q1_FY2021`, `IDFCFIRSTB Q2_FY2020`, `YESBANK` `7` quarters FY21–FY23):** Official NSE Reg 33 / PR PDFs for these `9` quarters are not cached locally, and raw XML/JSON percentage fields contained `100x`/`10,000x` filer scaling errors; `gross_npa_ratio`, `net_npa_ratio`, and `capital_adequacy_ratio` remain `NULL` (`PARTIALLY_VERIFIED`).
2. **Post-`2020-03-19` & Pre-`2000-05-02` NIFTY Bank Constituent Intervals:** Official `IndexInclExcl.xls` covers only changes from `2000-05-02` through `2020-03-19`. Historical NIFTY Bank index tenure remains `PARTIALLY_VERIFIED` unless official post-2020 NSE Index circulars are acquired in a future step.
