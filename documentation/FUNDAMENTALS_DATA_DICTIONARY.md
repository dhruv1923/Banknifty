# BANKQUANT Phase 3: Genuine Bank Fundamentals Data Dictionary

**Research Universe:** 15 Listed Indian Commercial & Small Finance Banks (`AUBANK`, `AXISBANK`, `BANDHANBNK`, `BANKBARODA`, `CANBK`, `FEDERALBNK`, `HDFCBANK`, `ICICIBANK`, `IDFCFIRSTB`, `INDUSINDBK`, `KOTAKBANK`, `PNB`, `RBLBANK`, `SBIN`, `YESBANK`)  
**Coverage Horizon:** FY2015 (`Q1_FY2015`, ended `2014-06-30`) through latest officially published quarter (`Q2_FY2027`, ended `2026-09-30`), subject to bank listing/banking-commencement boundaries in `fundamentals/issuer_history.csv`.  
**Reporting Basis:** Strictly `STANDALONE` across all primary observations (consolidated results are never mixed into standalone series).  
**Missing Data Policy:** Genuine missing or unverified metrics remain `NULL` / `NaN`. No imputation, interpolation, synthetic averages, or placeholder zeros are inserted.

---

## 1. Output Artifacts & Relational Tables

| Deliverable File | DuckDB Table (`research_bank_genuine.duckdb`) | Granularity | Description |
|---|---|---|---|
| `fundamentals/bank_fundamentals_quarterly.csv` | `fundamental_observations` | 1 row per `(ticker, fiscal_period)` | Point-in-time verified standalone quarterly bank fundamentals |
| `fundamentals/bank_fundamentals_annual.csv` | `bank_fundamentals_annual` | 1 row per `(ticker, financial_year)` | Audited FY full-year financial results + cash dividends |
| `fundamentals/fundamentals_raw_line_items.csv` | `fundamentals_raw_line_items` | 1 row per extracted raw line item | Unconverted original filing line items (preserves cumulative 6M/9M/12M, Q4, balance-sheet instants) |
| `fundamentals/issuer_history.csv` | `issuer_history` | 1 row per corporate event / tenure window | Listing dates, SFB/universal-bank license starts, mergers, name changes |
| `provenance/fundamentals_source_manifest.csv` | `fundamentals_source_manifest` | 1 row per source document | Filing URLs, publication timestamps, SHA-256 checksums, page/table refs |

---

## 2. Fiscal Period & Point-in-Time Alignment Conventions

### Indian Financial Year Mapping (`app/fundamentals/indian_fy.py`)
Indian banks follow an April 1 – March 31 fiscal calendar (`FY2025` runs `2024-04-01` to `2025-03-31`):

| Quarter End Date | `quarter` | `financial_year` | `fiscal_period` |
|---|---|---|---|
| `YYYY-06-30` | `Q1` | `FY{YYYY+1}` | `Q1_FY{YYYY+1}` |
| `YYYY-09-30` | `Q2` | `FY{YYYY+1}` | `Q2_FY{YYYY+1}` |
| `YYYY-12-31` | `Q3` | `FY{YYYY+1}` | `Q3_FY{YYYY+1}` |
| `YYYY-03-31` | `Q4` | `FY{YYYY}` | `Q4_FY{YYYY}` |

Example validation benchmarks:
- `2024-03-31` -> `Q4_FY2024`
- `2024-06-30` -> `Q1_FY2025`
- `2024-09-30` -> `Q2_FY2025`
- `2024-12-31` -> `Q3_FY2025`
- `2025-03-31` -> `Q4_FY2025`

### Point-in-Time Trading Availability (`app/fundamentals/point_in_time.py`)
- `publication_date` / `publication_timestamp`: Official NSE filing receipt / broadcast date-time (IST).
- `effective_date`: First valid NSE trading session (from the 7,638-day NSE calendar corroborated by `prices` & `benchmarks` in `research_bank_genuine.duckdb`) where the information is usable without look-ahead bias:
  - If `publication_timestamp` is strictly before NSE market close (`15:30:00 IST`) on a valid trading day, `effective_date == publication_date` (or first valid trading session if unknown/after close).
  - If `publication_timestamp >= 15:30:00 IST` on a trading day, or published on a weekend/exchange holiday, or timestamp unavailable, `effective_date` is strictly the **next** valid NSE trading date after `publication_date`.

---

## 3. Primary Schema: `fundamentals/bank_fundamentals_quarterly.csv` (49 Columns)

### A. Identification & Provenance Columns
| Column (CSV / DuckDB if different) | Type | Unit / Format | Definition & Convention |
|---|---|---|---|
| `ticker` / `symbol` | `VARCHAR` | e.g. `HDFCBANK` / `HDFCBANK.NS` | NSE Equity Symbol / `.NS` Yahoo Finance ticker key |
| `bank_name` | `VARCHAR` | Text | Registered bank entity name active during `reporting_period_end` (via `issuer_history`) |
| `reporting_period_end` | `DATE` | `YYYY-MM-DD` | Quarter-end balance-sheet date (`06-30`, `09-30`, `12-31`, `03-31`) |
| `fiscal_period` | `VARCHAR` | `Q[1-4]_FY[YYYY]` | Canonical Indian FY quarter identifier |
| `financial_year` | `VARCHAR` | `FY[YYYY]` | Canonical Indian Financial Year label |
| `quarter` | `VARCHAR` | `Q1`..`Q4` | Fiscal quarter within Indian FY |
| `publication_date` | `DATE` | `YYYY-MM-DD` | Exchange filing publication date |
| `publication_timestamp` | `TIMESTAMP` | `YYYY-MM-DD HH:MM:SS` | Exchange broadcast/filing timestamp (IST), where available |
| `effective_date` | `DATE` | `YYYY-MM-DD` | Earliest non-look-ahead NSE trading date (`effective_date >= publication_date`) |
| `reporting_basis` | `VARCHAR` | `STANDALONE` | Accounting consolidation scope (always `STANDALONE`) |
| `source` | `VARCHAR` | Code | Primary source format: `NSE_XBRL_REG33`, `NSE_RESULTS_API`, or `NSE_REG33_FILING_PDF` |
| `source_url` | `VARCHAR` | URL | Authoritative `nsearchives.nseindia.com` / NSE API filing URL |
| `source_document` | `VARCHAR` | Filename | Official XBRL XML / attachment PDF / JSON document identifier |
| `page_number_or_table_reference` | `VARCHAR` | Text | XBRL context / JSON key / exact PDF `[PAGE N]` reference |
| `retrieval_date` | `DATE` | `YYYY-MM-DD` | Local archive retrieval date |
| `verification_status` | `VARCHAR` | Code | `VERIFIED` or `PARTIALLY_VERIFIED` (e.g., Reg 33 PDF fallback with partial lines) |

### B. Financial Metrics (Standardized Units: `INR Crores`, `%`, `INR per share`)
| Column (CSV / DuckDB if renamed) | Unit | Category | Sign / Accounting / Calculation Convention |
|---|---|---|---|
| `total_assets` | `INR Crores` | Profitability / BS | Total Balance Sheet Assets as of `reporting_period_end`; from Reg 33 Balance Sheet (`Assets` instant) or XBRL `NetSegmentAssets` (`Segment+Unallocable`) when exact total assets match Reg 33 BS |
| `total_income` | `INR Crores` | Profitability | `interest_income + other_income` (quarterly standalone flow) |
| `interest_income` | `INR Crores` | Profitability | Interest earned for the standalone quarter |
| `interest_expense` | `INR Crores` | Profitability | Interest expended for the standalone quarter |
| `net_interest_income` | `INR Crores` | Profitability | `interest_income - interest_expense` (derived when not explicitly itemized; noted in `reported_vs_calculated_notes`) |
| `operating_profit` | `INR Crores` | Profitability | Operating profit before provisions and contingencies |
| `profit_before_tax` | `INR Crores` | Profitability | Profit/(loss) from ordinary activities before tax |
| `profit_after_tax` | `INR Crores` | Profitability | Net profit/(loss) for the standalone quarter |
| `ROA` / `roa` | `Percent (%)` | Profitability | Return on Assets (annualized %). Uses Press Release / Investor Presentation annualized ROA first; where Reg 33 XBRL/PDF reports unannualized quarterly ROA (identified against `4 * PAT / total_assets`), annualized via `4 * quarterly_ROA` and recorded in `reported_vs_calculated_notes` |
| `ROE` / `roe` | `Percent (%)` | Profitability | Return on Equity (annualized %), extracted from official PR/IP disclosures |
| `NIM` / `nim` | `Percent (%)` | Profitability | Net Interest Margin (%), extracted from official PR/IP disclosures |
| `gross_npa` | `INR Crores` | Asset Quality | Gross Non-Performing Assets outstanding at quarter end |
| `net_npa` | `INR Crores` | Asset Quality | Net Non-Performing Assets outstanding at quarter end |
| `gross_npa_ratio` / `gnpa_ratio` | `Percent (%)` | Asset Quality | `% of Gross NPAs to Gross Advances` (normalized from XBRL `pure` decimal `0.0133 -> 1.33%`) |
| `net_npa_ratio` / `nnpa_ratio` | `Percent (%)` | Asset Quality | `% of Net NPAs to Net Advances` |
| `provision_coverage_ratio` | `Percent (%)` | Asset Quality | Official reported PCR (%) from PR/IP filings (technical write-off inclusion varies by bank as disclosed in PR/IP) |
| `provisions_and_contingencies` | `INR Crores` | Asset Quality | Provisions (other than tax) and contingencies (credit/NPA/other provisions, can be negative on write-backs) |
| `capital_adequacy_ratio` / `crar` | `Percent (%)` | Capital Adequacy | Basel III Total CRAR (%) from Reg 33 table / PR / IP (`CET1Ratio` XBRL quirk is never blindly aliased to CRAR) |
| `tier1_capital_ratio` / `tier1_ratio` | `Percent (%)` | Capital Adequacy | Basel III Tier 1 CAR (%) from official PR/IP filings |
| `common_equity_tier1_ratio` / `cet1_ratio` | `Percent (%)` | Capital Adequacy | Basel III CET-1 ratio (%) from official PR/IP or verified XBRL `CET1Ratio` (distinct from Total CRAR) |
| `total_deposits` / `deposits` | `INR Crores` | Funding | Total Customer Deposits at quarter end |
| `total_advances` / `advances` | `INR Crores` | Funding | Total Net Advances at quarter end |
| `CASA_ratio` / `casa_ratio` | `Percent (%)` | Funding | Current Account + Savings Account deposits to Total Deposits (%), from PR/IP |
| `cost_to_income_ratio` | `Percent (%)` | Efficiency | Reported PR/IP Cost-to-Income OR calculated `operating_expenses / (net_interest_income + other_income) * 100` when both components exist (formula documented) |
| `credit_deposit_ratio` | `Percent (%)` | Efficiency | Calculated `total_advances / total_deposits * 100` where both quarter-end standalone stocks are present (formula documented) |
| `EPS` / `eps` | `INR per share` | Per-Share | Basic Earnings Per Share before extraordinary items (unannualized quarterly EPS as reported in Reg 33) |
| `book_value_per_share` | `INR per share` | Per-Share | Book Value per Share (INR) reported in PR/IP disclosures (computed ratio avoided if share count / reserves adjustments ambiguous) |
| `dividend_per_share` | `INR per share` | Per-Share | Cash Dividend per equity share attributed via NSE Corporate Actions (`nse_corporate_actions`) mapped to quarter-end ex-date/declaration window |

### C. Traceability & Unit Audit Columns
| Column | Definition |
|---|---|
| `original_units` | Source filing unit (e.g., `INR Lakhs`, `INR Crores`) before standardization to `INR Crores` |
| `unit_conversion_notes` | Explicit multiplier log (`INR_value / 1e7 -> INR Crores`, `Lakhs * 0.01 -> INR Crores`, XBRL `pure * 100 -> Percent`) |
| `reported_vs_calculated_notes` | Exact formulas & denominator conventions for every derived metric (`NII`, `Cost/Income`, `Credit/Deposit`, `ROA` annualization) |
| `period_derivation_notes` | Whether values came directly from `OneD` / `STANDALONE_QUARTER` or were derived for Q4 by subtracting cumulative `9M` from `12M FY` (`Q4 = 12M - 9M`) |

---

## 4. Supporting Tables

### `fundamentals/fundamentals_raw_line_items.csv` (`fundamentals_raw_line_items`)
Preserves pre-standardization reported numbers and raw filing period scopes (`STANDALONE_QUARTER`, `CUMULATIVE_6M`, `CUMULATIVE_9M`, `CUMULATIVE_12M`, `BALANCE_SHEET_INSTANT`, `PR_OR_IP_HIGHLIGHT`, `CORPORATE_ACTION`):
- Key fields: `ticker`, `reporting_period_end`, `financial_year`, `quarter`, `line_item`, `reported_value`, `reported_unit`, `reporting_basis`, `period_type`, `source_document`, `source_url`, `page_number`, `publication_date`, `retrieval_date`, `verification_status`.

### `fundamentals/bank_fundamentals_annual.csv` (`bank_fundamentals_annual`)
Full-year standalone audited results (typically FY ending March 31) extracted directly from `FourD` (12M audited XBRL context), `Annual` `resultsData2` filings, or Q4 Reg 33 audited FY columns:
- Includes annual `financial_year`, `reporting_period_end`, `publication_date`, `effective_date`, `reporting_basis`, all P&L/balance-sheet/asset-quality/capital/per-share metrics, plus cash `dividend_per_share`.

### `fundamentals/issuer_history.csv` (`issuer_history`)
Chronological entity continuity and corporate event log across all 15 banks (`ticker`, `issuer_name`, `valid_from`, `valid_to`, `corporate_event`, `source_document`, `source_url`, `verification_status`), enforcing pre-listing / pre-SFB exclusions (`AUBANK` from FY2018 Q1, `BANDHANBNK` from FY2018 Q4, `IDFCFIRSTB` distinguishing `IDFCBANK` vs post-Capital-First merger `IDFCFIRSTB`, `RBLBANK` from FY2017 Q2) and recording PSU amalgamations (`BANKBARODA` 2019, `PNB` 2020, `CANBK` 2020), `HDFCBANK–HDFC Ltd` (Jul 2023), `SBIN` associate bank merger (Apr 2017), and `YESBANK` reconstruction (Mar 2020).

### `provenance/fundamentals_source_manifest.csv` (`fundamentals_source_manifest`)
Complete document inventory (`ticker`, `document_title`, `source_url`, `publication_date`, `publication_timestamp`, `reporting_period`, `document_type`, `retrieval_date`, `page_number_or_table_reference`, `local_file_path`, `sha256_checksum`, `verification_status`).
