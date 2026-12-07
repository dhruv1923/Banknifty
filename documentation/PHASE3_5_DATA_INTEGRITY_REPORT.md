# BANKQUANT — Phase 3.5 Downstream Data Integrity Audit Report

**Audit Date:** 2026-12-07  
**Scope:** Read-only end-to-end audit of genuine Phase 3 fundamentals from original filings and raw line items through CSV exports, DuckDB storage, FastAPI backend services, feature engineering, econometric/portfolio modules, and React frontend components.  
**Data Modification Policy:** Strictly read-only. No production CSVs, JSON artifacts, DuckDB tables (`research_bank_genuine.duckdb` or `research_bank.duckdb`), or market price/benchmark series were modified.

---

## Executive Summary & Classification Matrix

Phase 3 upstream assets (`fundamentals/bank_fundamentals_quarterly.csv`, `fundamentals/fundamentals_raw_line_items.csv`, `fundamentals/issuer_history.csv`, `provenance/fundamentals_source_manifest.csv`, and the core tables inside `data/processed/research_bank_genuine.duckdb`) preserve genuine source provenance, historical IDFC entity naming, and missingness (`NaN`/`NULL`) on the 9 `PARTIALLY_VERIFIED` observations (with one minor XBRL zero-placeholder caveat on `YESBANK.NS` `ROA`).

However, **the downstream application stack (`app/api/`, `app/data/storage/duckdb.py`, `scripts/run_analysis.py`, `reports/`, and `frontend/`) is not yet wired to `research_bank_genuine.duckdb`**, and several downstream code paths contain silent imputation fallbacks, missing verification metadata propagation, or misleading constituent status labels.

| # | Audit Area | Classification | Core Finding Summary |
|---|---|---|---|
| 1 | Upstream Filing → Raw → CSV → Genuine DuckDB Lineage | **PASS** | `20,502` raw line items, `708` quarterly rows, `155` annual rows, `28` issuer history records, and `1,349` source manifest rows align across CSV and `research_bank_genuine.duckdb`. |
| 2 | Downstream Pipeline & Backend DB Routing | **FAIL** | `DuckDBManager` (`app/data/storage/duckdb.py:16`) and `app/api/main.py:43` default to `data/processed/research_bank.duckdb` (fixture DB: `616` `FIXTURE_INGESTION` fundamentals, `460` `research_observations`). Genuine DB (`research_bank_genuine.duckdb`) still has **`0` rows** in `research_observations` and `experiments`. Static endpoints in `app/api/main.py` also read fixture artifacts (`reports/generated/results.json`, `reports/tables/*.csv`, `reports/data_quality_report.json`, `data/metadata/provenance_registry.json`). |
| 3 | Missing-Value Propagation (9 `PARTIALLY_VERIFIED` Rows) | **FAIL** | `gnpa_ratio`, `nnpa_ratio`, `crar`, `roe`, and `nim` remain `NULL`/`NaN` in CSV & genuine DuckDB across all 9 rows, and `strict_missing=True` in `FeatureBuilder` preserves `NaN`. **However:** (a) 3 of the 9 `PARTIALLY_VERIFIED` `YESBANK.NS` XBRL rows (`Q3_FY2021`, `Q1_FY2022`, `Q2_FY2023`, plus 3 `VERIFIED` `YESBANK.NS` rows `Q4_FY2023`, `Q2_FY2024`, `Q3_FY2024`) contain `roa = 0.0` from XBRL zero placeholders; (b) `POST /predict` (`app/api/main.py:650-708`) silently replaces missing ratios with hardcoded `sector_means` (`nnpa_ratio: 1.3075`, `crar: 17.0378`, etc.); (c) `FeatureBuilder` defaults to `strict_missing=False`, applying cross-sectional median imputation and hardcoded growth/valuation fallbacks; (d) `services.py:232` fills missing equal-weight basket daily returns with `0.0`. |
| 4 | Feature Engineering & Panel Alignment (`run_analysis.py`) | **WARNING** | `config/variables.yaml` & `FeatureBuilder(strict_missing=True)` formulas preserve missingness cleanly (`composite_f_score` requires `>= 3` valid cross-sectional signals per date), **but**: (a) `scripts/run_analysis.py:135` stops rebalance dates at `2025-09-30`, excluding FY26–FY27 quarters; (b) `run_analysis.py:171,191` overwrites row `authenticity_status` to `VERIFIED_GENUINE` for all `--mode genuine` panel rows regardless of row-level `PARTIALLY_VERIFIED` status; (c) YoY growth uses positional `shift(4)` and `pb_ratio`/`pe_ratio` use `rolling(4).sum()`. |
| 5 | Look-Ahead Bias Prevention | **PASS** *(core engine)* / **WARNING** *(defaults & UI)* | `point_in_time.py` + `TemporalAlignmentEngine` strictly enforce `effective_date <= prediction_date` using NSE trading calendars (`15:30` IST cutoff or next session when timestamp absent), and `ReturnCalculator` leaves unrealized forward horizons `None`. However, `FeatureBuilder` with default `strict_missing=False` computes `sub[col].median()` over the full panel (`builder.py:34`), introducing global cross-period look-ahead leakage if invoked without `strict_missing=True`. |
| 6 | Database & Artifact Isolation | **FAIL** *(runtime wiring)* / **PASS** *(DB guards)* | `genuine_pipeline.py` & `run_analysis.py` enforce `enforce_mode_separation` and `research_bank_genuine.duckdb` contains `0` fixture observations (`708` genuine quarters, `80,779` genuine prices, `4,729` `^NSEBANK` benchmarks). Yet the live backend API (`main.py`), `DuckDBManager` default parameter, and `reports/` artifacts still serve `research_bank.duckdb` (`FIXTURE_INGESTION`, `14` companies, `460` panel rows) to the frontend. |
| 7 | Frontend Transparency (`VERIFIED_GENUINE` vs `PARTIALLY_VERIFIED`, Nulls, Reported vs Calculated) | **FAIL** | **Positive (`PASS` on numeric rendering):** `api.ts` (`formatPct`, `formatNum`, `formatInr`) and `ui.tsx` (`ReturnValue`) render `null`/`undefined`/`NaN` explicitly as `'Unavailable'` rather than `0.00%`. **Failures:** Frontend types (`types.ts`) and API responses (`services.py:507,580,650`) omit `verification_status`, `authenticity_status`, `source_authenticity_status`, `metric_confidence_summary`, and `reported_vs_calculated_notes`, so the UI cannot distinguish `VERIFIED_GENUINE`, `PARTIALLY_VERIFIED`, or reported vs calculated metrics. |
| 8 | IDFC Issuer History & Constituent Membership Representation | **FAIL** *(frontend/constituent wiring)* / **PASS** *(upstream DB)* | `fundamental_observations` and `issuer_history` in `research_bank_genuine.duckdb` accurately record `IDFC Bank Limited` (`Q3_FY2016`–`Q2_FY2019`, 12 rows, pre-merger effective `2018-12-18`) and `IDFC First Bank Limited` (`32` rows thereafter), and `constituent_history` marks `8` post-`2020-03-19` `effective_to = NULL` rows as `PARTIALLY_VERIFIED`. However, `services.py` omits `fundamental_observations.bank_name` and `constituent_history.authenticity_status`, `BankExplorerPage.tsx:224` shows only static `companies.company_name` (`IDFC First Bank Ltd.`), `ProvenanceReportPage.tsx:100` hardcodes `` `data/processed/research_bank.duckdb` ``, and `ProvenanceReportPage.tsx:151-156` renders any `effective_to === null` constituent row as a green `Active` badge without flagging unverified post-2020 intervals. Moreover, running `ConstituentManager` against genuine `constituent_history` would drop pre-2000 incumbents (`HDFCBANK.NS`, `ICICIBANK.NS`, `SBIN.NS`, `BANKBARODA.NS`) that have no rows in the post-2000 inclusion log. |
| 9 | Automated Test Suite | **PASS** *(with scope caveat)* | `python -m pytest -v` passes **`31 passed, 2 warnings` in `8.25s`**, but integration tests in `tests/integration/test_api_and_db.py` exercise the fixture DB/API (`research_bank.duckdb`) rather than end-to-end genuine serving. |

---

## 1. End-to-End Data Flow Trace

```mermaid
flowchart LR
  subgraph S1["Phase 3 Genuine Upstream (Verified & Isolated)"]
    F1["Official Exchange Filings<br/>(NSE XBRL / Reg 33 PDFs / Results API)"]
    R1["fundamentals_raw_line_items.csv<br/>(20,502 rows) + Manifest (1,349 rows)"]
    C1["bank_fundamentals_quarterly.csv (708 rows)<br/>bank_fundamentals_annual.csv (155 rows)<br/>issuer_history.csv (28 rows)"]
    G1["research_bank_genuine.duckdb<br/>companies: 15 | prices: 80,779 | benchmarks: 4,729<br/>fundamental_observations: 708 (699 VERIFIED, 9 PARTIALLY_VERIFIED)<br/>research_observations: 0 | experiments: 0"]
    F1 --> R1 --> C1 --> G1
  end

  subgraph S2["Downstream Research Pipeline (Currently Disconnected from Genuine DB)"]
    P1["scripts/run_analysis.py --mode genuine<br/>(Not executed against genuine DB -> 0 rows;<br/>hardcodes VERIFIED_GENUINE & 2025-09-30 cutoff)"]
    G1 -. "Not yet populated" .-> P1
  end

  subgraph S3["Active Runtime Path Served to UI Today (FIXTURE DATA)"]
    X1["research_bank.duckdb (Default in DuckDBManager & main.py:43)<br/>companies: 14 | fundamental_observations: 616 (FIXTURE_INGESTION)<br/>research_observations: 460 | prices: 40,194 | benchmarks: 5,742"]
    J1["Static Fixture Reports<br/>reports/generated/results.json (n=460)<br/>reports/tables/*.csv | provenance_registry.json"]
    A1["FastAPI Backend (app/api/main.py & services.py)<br/>Drops verification_status, metric_confidence_summary,<br/>reported_vs_calculated_notes, bank_name.<br/>POST /predict injects hardcoded sector_means on missing inputs"]
    U1["React 18 Frontend (frontend/src/pages/*)<br/>Displays 'Unavailable' for nulls, but no verification badges,<br/>no reported vs calculated notes, and green 'Active' on NULL effective_to"]
    X1 --> A1 --> U1
    J1 --> A1
  end
```

### Stage-by-Stage Observations

1. **Original Filings → Raw Line Items → Quarterly CSV (`PASS`):**
   - `provenance/fundamentals_source_manifest.csv` tracks `1,349` source documents across the 15-bank universe (`AUBANK` through `YESBANK`).
   - `fundamentals/fundamentals_raw_line_items.csv` stores `20,502` extracted raw line items, feeding `fundamentals/bank_fundamentals_quarterly.csv` (`708` rows, `49` columns) and `fundamentals/bank_fundamentals_annual.csv` (`155` rows).
   - Separate classification tables exist at `fundamentals/universe_classification.csv` and `fundamentals/nifty_bank_verified_history.csv`.
2. **Quarterly CSV → Genuine DuckDB (`PASS` with `roa=0.0` anomaly noted below):**
   - `data/processed/research_bank_genuine.duckdb` contains exact row parity with Phase 3 deliverables:
     - `fundamental_observations`: `708` (`699` `verification_status='VERIFIED'` / `authenticity_status='VERIFIED_GENUINE'`, `9` `verification_status='PARTIALLY_VERIFIED'` / `authenticity_status='PARTIALLY_VERIFIED'`; all `708` have `source_authenticity_status='VERIFIED_GENUINE'`).
     - `bank_fundamentals_annual`: `155`
     - `fundamentals_raw_line_items`: `20,502`
     - `fundamentals_source_manifest`: `1,349`
     - `issuer_history`: `28`
     - `constituent_history`: `14`
     - `companies`: `15` (all 15 active banks `1995-02-01`/`2018-03-27` onward)
     - `prices`: `80,779` (`1996-01-01` to `2026-12-04`)
     - `benchmarks`: `4,729` (`^NSEBANK`, `2007-09-17` to `2026-12-04`)
     - `research_observations`: **`0`** | `experiments`: **`0`**
3. **Genuine DuckDB → Feature Engineering (`WARNING` — Unexecuted & Script Gaps):**
   - `scripts/run_analysis.py` supports `--mode genuine`, passing `strict_missing=True` to `FeatureBuilder` (`run_analysis.py:161-165`), which writes `research_observations` to `research_bank_genuine.duckdb` and `data/processed/research_observations_genuine.parquet`.
   - However, it has not been executed on `research_bank_genuine.duckdb` (`0` rows in `research_observations`).
4. **DuckDB → Backend API (`FAIL` — Wired to Fixture DB & Static Reports):**
   - `app/data/storage/duckdb.py:16` sets `def __init__(self, db_path: str = "data/processed/research_bank.duckdb", read_only: bool = False):`.
   - `app/api/main.py:43` instantiates `db = DuckDBManager(read_only=True)` without reading `settings.data.genuine_database_path`. Consequently, every `/api/overview`, `/api/fundamentals`, `/api/banks`, `/api/screener`, `/api/statistics/*`, `/api/econometrics/*`, `/api/portfolio/*`, and `/api/provenance` call reads `data/processed/research_bank.duckdb` (`14` companies, `616` `FIXTURE_INGESTION` fundamentals, `460` `research_observations`, `40,194` prices, `5,742` benchmarks).
   - Static endpoints in `app/api/main.py` lines `323`, `332`, `356`, `389`, `420`, `434`, `464`, `541`, `553`, and `757` hardcode fixture paths (`reports/generated/results.json`, `reports/tables/*.csv`, `reports/data_quality_report.json`, and `data/metadata/provenance_registry.json`).
   - `app/api/services.py` SQL queries (`lines 507, 580, 650`) select `r.*` from `research_observations` joined only to `f.publication_date, f.effective_date, f.source AS raw_source`, omitting `verification_status`, `authenticity_status`, `source_authenticity_status`, `metric_confidence_summary`, `reported_vs_calculated_notes`, and `bank_name`.

---

## 2. Missing-Value Propagation Audit (The 9 `PARTIALLY_VERIFIED` Observations)

Querying `research_bank_genuine.duckdb` (`fundamental_observations WHERE verification_status = 'PARTIALLY_VERIFIED'`) confirms exactly 9 rows:

| Symbol | Fiscal Period | Source | `roa` | `roe` | `nim` | `gnpa_ratio` | `nnpa_ratio` | `crar` | `casa_ratio` | `credit_deposit_ratio` | `verification_status` | `source_authenticity_status` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `BANDHANBNK.NS` | `Q1_FY2021` | `NSE_XBRL_REG33` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `IDFCFIRSTB.NS` | `Q2_FY2020` | `NSE_RESULTS_API` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `YESBANK.NS` | `Q2_FY2021` | `NSE_XBRL_REG33` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `YESBANK.NS` | `Q3_FY2021` | `NSE_XBRL_REG33` | **`0.0`** | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `YESBANK.NS` | `Q4_FY2021` | `NSE_XBRL_REG33` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `YESBANK.NS` | `Q1_FY2022` | `NSE_XBRL_REG33` | **`0.0`** | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `YESBANK.NS` | `Q2_FY2022` | `NSE_XBRL_REG33` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `YESBANK.NS` | `Q4_FY2022` | `NSE_XBRL_REG33` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |
| `YESBANK.NS` | `Q2_FY2023` | `NSE_XBRL_REG33` | **`0.0`** | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `NaN` | `96.14` | `PARTIALLY_VERIFIED` | `VERIFIED_GENUINE` |

### Findings Across Each Layer

1. **CSV & Genuine DuckDB (`PASS` for `gnpa_ratio`, `nnpa_ratio`, `crar`; `WARNING` for `YESBANK` `ROA = 0.0`):**
   - Across all 9 rows, `gnpa_ratio`, `nnpa_ratio`, `crar`, `roe`, and `nim` are strictly preserved as `NaN` in `fundamentals/bank_fundamentals_quarterly.csv` and `NULL` in `research_bank_genuine.duckdb`. Across all `708` genuine rows, structural missingness is extensive and preserved: `nnpa_ratio` (`10/708` NULL), `gnpa_ratio` (`196/708` NULL), `crar` (`254/708` NULL), `roa` (`270/708` NULL), `nim` (`543/708` NULL), `credit_deposit_ratio` (`550/708` NULL), `casa_ratio` (`558/708` NULL), `roe` (`574/708` NULL), `book_value_per_share` (`602/708` NULL), `cet1_ratio` (`604/708` NULL), `tier1_ratio` (`695/708` NULL).
   - **Anomaly Detected (`ROA = 0.0`):** In both `fundamentals/bank_fundamentals_quarterly.csv` (`ROA == 0.0`) and `research_bank_genuine.duckdb` (`roa == 0.0`), 6 `YESBANK.NS` XBRL rows carry `0.0`: 3 `PARTIALLY_VERIFIED` (`Q3_FY2021`, `Q1_FY2022`, `Q2_FY2023`) and 3 `VERIFIED` (`Q4_FY2023`, `Q2_FY2024`, `Q3_FY2024`). Downstream `FeatureBuilder`, `services.py`, and React cannot distinguish an XBRL zero placeholder from a literal `0.00%` ROA.
2. **`FeatureBuilder` (`app/features/builder.py` — `PASS` when `strict_missing=True`, `FAIL` when `strict_missing=False`):**
   - `strict_missing=False` (the **function default** in `compute_composite_f_score` line `25` and `build_features_for_panel` line `100`):
     - Line `34`: `series = sub[col].fillna(sub[col].median())` replaces `NaN` with the entire dataframe median for that column.
     - Lines `128–131`: fills missing `eps_growth_yoy` with `12.5`, `loan_growth_yoy` with `10.2`, `deposit_growth_yoy` with `11.0`.
     - Lines `153–155`: synthesizes `pb_ratio = (bvps * 0.15).round(2)` and `pe_ratio = (eps_num * 1.2).round(2)` when `close_price` is absent.
   - `strict_missing=True` (used by `scripts/run_analysis.py --mode genuine`): preserves `np.nan` everywhere (`growth`, `pb_ratio`, `pe_ratio`, and per-factor z-scores) and requires `valid_signal_count >= 3` per `as_of_date` cross-section to compute `composite_f_score`.
3. **Econometric & Portfolio Modules (`PASS` — NaN-safe dropping):**
   - `PortfolioSortingEngine` (`app/portfolio/sorting.py:21`): drops rows missing `factor_col` or `return_col` per formation date (`valid = sub.dropna(subset=[factor_col, return_col])`).
   - `DescriptiveAnalyzer` (`app/econometrics/descriptive.py:21`), `CorrelationAnalyzer` (`app/econometrics/correlation.py:19`), `MulticollinearityAnalyzer` (`app/econometrics/multicollinearity.py:11`), and `PanelEconometricEngine` (`app/econometrics/models.py:55`): drop incomplete rows rather than imputing `0` or medians. Note that `CorrelationAnalyzer` and `PanelEconometricEngine` use listwise deletion (`dropna()` across all variables), so sparse variables in the 708-row genuine dataset (`roe` 574 NULL, `nim` 543 NULL, `casa_ratio` 558 NULL) would shrink the regression/correlation complete-case sample drastically unless variable subsets are handled carefully.
4. **Backend API Silent Fallbacks (`FAIL`):**
   - **`POST /predict` (`app/api/main.py:650-708`):** Defines hardcoded fixture `sector_means = {"roa": 1.3467, "nim": 3.8791, "nnpa_ratio": 1.3075, "crar": 17.0378, "casa_ratio": 45.6314}` and line `659-660` sets `else: final_inputs[var] = sector_means[var]`, replacing any missing (`None`) user/bank ratio—including `nnpa_ratio` or `crar` from `PARTIALLY_VERIFIED` quarters—with hardcoded fixture averages. Lines `697-703` also standardize z-scores using hardcoded fixture `(mean, std)` constants (`nnpa_ratio: (1.3075, 1.0205)`, `crar: (17.0378, 2.0726)`, etc.).
   - **`compute_market_overview` (`app/api/services.py:232`):** `ew_daily_ret = daily_rets_stocks.mean(axis=1).fillna(0.0)` replaces days with all-NaN cross-sectional returns with `0.0`.
   - **Chart & tone helpers (`frontend/src/pages/*.tsx`):** Numeric tables/KPIs display `'Unavailable'`, while UI color tone and bar fill checks use `(val ?? 0) >= 0` strictly for styling without printing `0` text. Note `StockScreenerPage.tsx:180` exports `null` cells as `""` in CSV downloads.

---

## 3. Feature Engineering Inventory

The inventory below documents every banking fundamental, derived growth/valuation ratio, composite score, and return metric across `fundamentals/bank_fundamentals_quarterly.csv` (`reported_vs_calculated_notes`), `config/variables.yaml`, `app/features/builder.py`, and `app/returns/calculator.py`.

| Feature / Metric | Source Field (`fundamental_observations` / CSV) | Calculation Formula & Observed Scope | Reported vs Calculated | Missing-Data Behavior (`strict_missing=True` vs `False`) | Point-in-Time Respected? |
|---|---|---|---|---|---|
| **ROA** (`roa` / `ROA`) | Filing / XBRL (`ReturnOnAssets`) | Reported directly (`%`); on `63` rows derived from Reg-33 unannualized figure via `4 * Reg33_quarterly_unannualized_ROA` | Primarily Reported; `63` rows Calculated (annualized) | `270/708` NULL preserved; **6 `YESBANK` rows hold `0.0`** | Yes (`effective_date <= as_of_date`) |
| **ROE** (`roe` / `ROE`) | Filing / XBRL | Reported directly (`%`) | Reported | `574/708` NULL preserved | Yes |
| **NIM** (`nim` / `NIM`) | Filing / XBRL | Reported directly (`%`) | Reported | `543/708` NULL preserved | Yes |
| **GNPA Ratio** (`gnpa_ratio` / `gross_npa_ratio`) | Filing / XBRL (`GrossNPAToGrossAdvances`) | Reported directly (`%`, `% of Gross Advances`) | Reported | `196/708` NULL preserved | Yes |
| **NNPA Ratio** (`nnpa_ratio` / `net_npa_ratio`) | Filing / XBRL (`NetNPAToNetAdvances`) | Reported directly (`%`, `% of Net Advances`) | Reported | `10/708` NULL preserved | Yes |
| **CRAR** (`crar` / `capital_adequacy_ratio`) | Filing / XBRL (`CRAR`) | Reported directly (`%`, Basel III Total Capital Adequacy) | Reported | `254/708` NULL preserved | Yes |
| **Tier-1 / CET1 Ratios** (`tier1_ratio`, `cet1_ratio`) | Filing / XBRL | Reported directly (`%`) | Reported | `695/708` (`tier1`), `604/708` (`cet1`) NULL preserved | Yes |
| **CASA Ratio** (`casa_ratio` / `CASA_ratio`) | Filing / XBRL | Reported directly (`%`, `(CA + SA) / Total Deposits`) | Reported | `558/708` NULL preserved | Yes |
| **Credit-Deposit Ratio** (`credit_deposit_ratio`) | Derived or Reported (`advances`, `deposits`) | `total_advances / total_deposits * 100` where reported components exist (explicitly noted on `131+` rows via `reported_vs_calculated_notes`) | Hybrid (Reported or Calculated) | `550/708` NULL preserved | Yes |
| **NII & Cost-to-Income** (`net_interest_income`, `cost_to_income_ratio`) | Filing income statement items | `NII = interest_income - interest_expense`; `C/I = operating_expenses / (NII + other_income) * 100` | Calculated on majority of filings (documented in `reported_vs_calculated_notes`) | `cost_to_income_ratio`: `2/708` NULL | Yes |
| **Total Assets & BVPS** (`total_assets`, `book_value_per_share`) | Filing / XBRL balance sheet items | `total_assets` via reported or `XBRL_NetSegmentAssets(Segment+Unallocable)`; `BVPS = (Capital + ReservesAndSurplus) / (PaidUpCapital / FaceValue)` (`86+` rows) | Hybrid (Reported or XBRL/Balance-Sheet Calculated) | `279/708` (`total_assets`), `602/708` (`bvps`) NULL | Yes |
| **EPS Growth YoY** (`eps_growth_yoy`) | `eps` | `pct_change(periods=4) * 100` grouped by `symbol` sorted by `reporting_period_end` (`builder.py:118-123`) | Calculated | `strict_missing=True`: `NaN` when `<4` lag rows or either lag is missing. `False`: `.fillna(12.5)` | **Yes** (`shift(4)`), caveat: assumes contiguous quarters |
| **Loan Growth YoY** (`loan_growth_yoy`) | `advances` | `pct_change(periods=4) * 100` grouped by `symbol` (`builder.py:124`) | Calculated | `strict_missing=True`: `NaN` if `advances` missing (`534/708` NULL). `False`: `.fillna(10.2)` | Yes (contiguous-quarter caveat) |
| **Deposit Growth YoY** (`deposit_growth_yoy`) | `deposits` | `pct_change(periods=4) * 100` grouped by `symbol` (`builder.py:125`) | Calculated | `strict_missing=True`: `NaN` if `deposits` missing (`516/708` NULL). `False`: `.fillna(11.0)` | Yes (contiguous-quarter caveat) |
| **P/B Ratio** (`pb_ratio`) | `close_price` (`prices`), `book_value_per_share` | `close_price / bvps` where `bvps > 0` and `close_price` present (`builder.py:143-147`) | Calculated | `strict_missing=True`: `NaN` if `bvps <= 0` or either NULL. `False`: fallback `bvps * 0.15` | Yes (uses latest `trade_date <= as_of_date`) |
| **P/E Ratio** (`pe_ratio`) | `close_price` (`prices`), `eps` | Trailing 4-quarter `ttm_eps = eps.rolling(4, min_periods=4).sum()`; `close_price / ttm_eps` if `ttm_eps > 0` (`builder.py:134-152`) | Calculated | `strict_missing=True`: `NaN` if `<4` quarters, `ttm_eps <= 0`, or missing `close_price`. `False`: `eps * 1.2` | Yes (contiguous-quarter caveat) |
| **Composite F-Score** (`composite_f_score`) | `roa`, `nim`, `crar`, `casa_ratio`, `nnpa_ratio` | Cross-sectional `(z(ROA) + z(NIM) + z(CRAR) + z(CASA) - z(NNPA)) / valid_count` per `as_of_date` (`builder.py:10-58`) | Calculated | `strict_missing=True`: requires `>= 3` valid factors on date (if `std == 0`, `z = 0.0`), else `NaN`. `False`: `fillna(sub[col].median())` | **Yes when `strict_missing=True`**; **No** when `False` (uses whole-panel median) |
| **Forward & Excess Returns** (`future_*`, `excess_*`) | `prices.adj_close` & `benchmarks.close` (`^NSEBANK`) | `ReturnCalculator` (`calculator.py:12-84`): `t0` = first trading date `>= as_of_date`; `t1` = first trading date `>= as_of_date + DateOffset(months=3/6/12)` (no extrapolation beyond max price date); `excess = stock_ret - bench_ret` | Calculated | Returns `None` (`NaN`) if start/end trading date unavailable or initial price `<= 0` | **Yes** (realized only post-formation) |

---

## 4. Look-Ahead Bias & Temporal Alignment Audit

1. **NSE Exchange-Calendar Effective Date (`point_in_time.py` — `PASS`):**
   - `compute_effective_date` uses trading dates queried from genuine DuckDB `benchmarks`/`prices` (`load_nse_trading_calendar_from_duckdb`, never synthetic weekdays).
   - If `publication_timestamp` is present and falls on an NSE trading day **before `15:30:00` IST**, `effective_date = pub_date`; if `>= 15:30:00` IST or a non-trading day, `effective_date` advances to the strictly next valid trading session (`bisect_right`). When time of day is missing (`publication_timestamp is None`), it conservatively uses the strictly next trading session (`> publication_date`).
2. **Temporal Panel Filtering (`TemporalAlignmentEngine` in `app/fundamentals/temporal.py` — `PASS`):**
   - `filter_latest_available_fundamentals(fundamentals_df, prediction_date)` filters strictly on `effective_date <= prediction_date` (fallback `publication_date` if absent) and keeps the latest `reporting_period_end` (tie-broken by `effective_date`, `publication_date`, `ingestion_timestamp`).
   - `attach_point_in_time_prices` merges `close_price` using `pd.merge_asof(..., direction="backward")` on `trade_date <= as_of_date`.
3. **Downstream Leakage & Window Gaps (`WARNING`):**
   - **Global Median Leakage Risk (`builder.py:34`):** Because `strict_missing` defaults to `False` in `compute_composite_f_score` and `build_features_for_panel`, any caller omitting `strict_missing=True` imputes missing `ROA`/`NIM`/`CRAR`/`CASA`/`NNPA` using the median computed across **all dates** in `df` (leaking future ratios backward into earlier rebalance quarters).
   - **Hardcoded Backtest End Date (`scripts/run_analysis.py:135`):** `rebalance_dates = pd.date_range(start="2016-03-31", end="2025-09-30", freq="QE")` truncates quarters after `2025-09-30` even though `fundamental_observations` and `prices` extend through `Q2_FY2027` (`2026-12-04`).
   - **Frontend Price Cutoff (`services.py:592`):** `get_bank_detail` substitutes `"2026-01-01"` when `active_to` is `NULL` unless an explicit `end_date` is supplied, and `App.tsx:109` & `370` cap the UI date picker at `max="2026-01-01"`.

---

## 5. Database & Artifact Isolation Audit

- **Storage Isolation (`PASS`):**
  - `data/processed/research_bank_genuine.duckdb`: Contains **only** genuine data (`708` quarterly fundamentals, `155` annual rows, `20,502` raw line items, `1,349` source manifests, `28` issuer history rows, `15` companies, `80,779` prices, `4,729` benchmarks). Zero `FIXTURE_INGESTION` rows exist.
  - `data/processed/research_bank.duckdb`: Remains completely separate (`14` companies, `616` `FIXTURE_INGESTION` fundamentals, `460` `research_observations`, `40,194` prices, `5,742` benchmarks).
  - `app/data/ingestion/genuine_pipeline.py` and `scripts/run_analysis.py` invoke `enforce_mode_separation(mode, db_path)` to prevent cross-database writes.
- **Runtime Serving & Artifact Isolation (`FAIL`):**
  - `app/data/storage/duckdb.py:16` defaults to `"data/processed/research_bank.duckdb"`.
  - `app/api/main.py:43` creates `db = DuckDBManager(read_only=True)` without switching to `research_bank_genuine.duckdb`.
  - `app/api/main.py` serves static JSON/CSV files generated during the fixture run:
    - `reports/generated/results.json` (`total_observations: 460`)
    - `reports/data_quality_report.json` (`total_observations: 460`, `missing_values_by_column` all `0` except `6M`/`12M` forward returns)
    - `reports/tables/{descriptive_statistics,correlation_matrix,vif_results,regression_results,portfolio_results}.csv`
    - `data/metadata/provenance_registry.json` (single `CANONICAL_DUCKDB` entry pointing to `data/processed/research_observations.parquet`).
  - `scripts/run_analysis.py:171,191` (`--mode genuine`) also unconditionally writes `df_panel["authenticity_status"] = AUTHENTICITY_VERIFIED_GENUINE`, masking row-level `PARTIALLY_VERIFIED` status if run as-is.

---

## 6. Frontend Transparency Audit

Inspecting `frontend/src/api.ts`, `types.ts`, `components/ui.tsx`, `App.tsx`, and all 8 page components (`OverviewPage.tsx`, `MarketOverviewPage.tsx`, `FundamentalAnalysisPage.tsx`, `BankExplorerPage.tsx`, `StockScreenerPage.tsx`, `StatisticalResearchPage.tsx`, `PortfolioAnalysisPage.tsx`, `ProvenanceReportPage.tsx`):

| UI Transparency Requirement | Status | Observed Implementation Details |
|---|---|---|
| **Missing values not displayed as zero** | **PASS** | `api.ts` `formatPct`, `formatNum`, `formatInr`, and `ui.tsx` `ReturnValue` explicitly check `value === null \|\| value === undefined \|\| Number.isNaN(value)` and return `'Unavailable'` (`OverviewPage` and `ProvenanceReportPage` also use `'N/A'` / `'Unavailable'`). `(val ?? 0) >= 0` is used only to pick CSS colors (`positive`/`negative`), not rendered text. *(Caveat: if upstream `roa = 0.0` exists in `research_bank_genuine.duckdb` on 6 `YESBANK` rows, UI will display `0.00%`.)* |
| **Distinguish `VERIFIED_GENUINE` vs `PARTIALLY_VERIFIED`** | **FAIL** | `types.ts` (`FundamentalRow`, `BankDetailResponse`, `ScreenerResponse`) has no `verification_status`, `authenticity_status`, `source_authenticity_status`, or `metric_confidence_summary` fields, and `services.py` does not query or return them. No page renders verification badges per quarter or per metric. |
| **Distinguish Reported vs Calculated values** | **FAIL** | Neither `services.py` nor any frontend component surfaces `fundamental_observations.reported_vs_calculated_notes`, `unit_conversion_notes`, or `period_derivation_notes`. `FundamentalAnalysisPage.tsx` (`table` & `Definitions` tab) describes general banking formulas and displays `raw_source` (`line 322`, defaulting to `'FIXTURE_INGESTION'` at `line 114`), without indicating whether a specific quarter's NII, Cost/Income, ROA, CD ratio, or BVPS was filing-reported vs derived. |
| **Provenance page database label** | **FAIL** | `ProvenanceReportPage.tsx:100` hardcodes the text `data/processed/research_bank.duckdb` regardless of active backend database. |

---

## 7. IDFC Issuer History & NIFTY Bank Constituent Representation

1. **IDFC Bank → IDFC First Bank Historical Naming (`PASS` upstream / `FAIL` in downstream API & UI):**
   - **Genuine DuckDB (`fundamental_observations` & `issuer_history`):** Correctly assigns `IDFC Bank Limited` to the **12 pre-merger standalone rows** (`Q3_FY2016` / `2015-12-31` through `Q2_FY2019` / `2018-09-30`, reflecting demerger banking start `2015-10-01` and NSE/BSE listing `2015-11-06` before the `2018-12-18` Capital First amalgamation) and `IDFC First Bank Limited` to the **32 post-amalgamation rows** (`Q3_FY2019` / `2018-12-31` through `Q2_FY2027` / `2026-09-30`, noting corporate rename `2019-01-12` / NSE symbol change `2019-01-15` and reverse merger `2024-10-01`).
   - **Downstream Gap:** `app/api/services.py` does not select `fundamental_observations.bank_name` or join `issuer_history`. In `frontend/src/pages/BankExplorerPage.tsx:224`, the header displays static `companies.company_name` (`IDFC First Bank Ltd.`) across all historical periods (`2015–2026`) without indicating historical legal name continuity.
2. **Constituent History & Unverified Post-2020 Intervals (`FAIL` in UI & `ConstituentManager`):**
   - **Genuine DuckDB (`constituent_history`, `14` rows from `NSE_INDICES_INDEXINCLEXCL_XLS`, covering `2000-05-02` to `2020-03-19`):**
     - `6` closed historical intervals (`SYNDIBANK.NS`, `ANDHRABANK.NS`, `UNIONBANK.NS`, `CANBK.NS`, `IDBI.NS`, `YESBANK.NS`) carry `authenticity_status = 'VERIFIED_GENUINE'` with known `effective_to` exit dates.
     - `8` open intervals (`PNB.NS`, `AXISBANK.NS`, `KOTAKBANK.NS`, `INDUSINDBK.NS`, `FEDERALBNK.NS`, `IDFCFIRSTB.NS`, `RBLBANK.NS`, `BANDHANBNK.NS`) have `effective_to = NULL` and are explicitly flagged `authenticity_status = 'PARTIALLY_VERIFIED'` (`UNVERIFIED_POST_2020`).
     - Pre-`2000-05-02` initial constituents (`HDFCBANK.NS`, `ICICIBANK.NS`, `SBIN.NS`, `BANKBARODA.NS`) and post-`2020-03-19` additions (`AUBANK.NS`) are absent from `IndexInclExcl.xls` and separated in `fundamentals/universe_classification.csv` (`CURRENT_15_BANK_RESEARCH_UNIVERSE`).
   - **Downstream Failures:**
     - `ProvenanceReportPage.tsx:151-156` checks only `c.effective_to ? ... : <span className="badge badge-positive">Active</span>`, mislabeling all `8` unverified post-2020 intervals (`effective_to = NULL`) as green **`Active`** while ignoring `authenticity_status = 'PARTIALLY_VERIFIED'` (which `services.py` and `types.ts` do not return).
     - `ConstituentManager.is_eligible` (`app/universe/constituents.py`) + `scripts/run_analysis.py:130`: If run on `research_bank_genuine.duckdb`'s `constituent_history`, any bank absent from `IndexInclExcl.xls` (such as `HDFCBANK.NS`, `ICICIBANK.NS`, `SBIN.NS`, `BANKBARODA.NS`, `AUBANK.NS`) would be evaluated as non-eligible (`False`), while the `8` `PARTIALLY_VERIFIED` post-2020 rows with `effective_to = NULL` would be treated as active through the entire sample without flagging unverified post-2020 exit status.

---

## 8. Test Suite Verification

Executed read-only in `MINOR PROJECT`:

```text
python -m pytest -v
31 passed, 2 warnings in 8.25s
```

- All 31 tests across `tests/unit/`, `tests/temporal/`, and `tests/integration/` passed (`2` `scipy` `RuntimeWarning`s in `test_portfolio_sorting_with_transaction_costs` on near-identical synthetic arrays).
- **Important Scope Caveat:** Phase 3 unit tests (`test_phase3_fundamentals.py`, `test_genuine_migration.py`) directly validate Phase 3 CSV/DuckDB integrity, mode separation, missing-value preservation, and `FeatureBuilder(strict_missing=True)`. However, integration tests (`tests/integration/test_api_and_db.py`) execute FastAPI endpoints against the default fixture database (`research_bank.duckdb`) and therefore do not catch the `research_bank.duckdb` routing disconnect or missing `verification_status` fields on genuine Phase 3 data.

---

## Prioritized Remediation Recommendations (Out of Scope for This Read-Only Audit)

1. **Fix 6 `YESBANK.NS` XBRL `ROA = 0.0` placeholders** in upstream CSV/genuine DuckDB if the original XBRL filings omitted ROA (`<ReturnOnAssets>0.00</ReturnOnAssets>`).
2. **Switch default runtime routing (`DuckDBManager` / `app/api/main.py`)** via explicit mode/env configuration to `research_bank_genuine.duckdb`, and recompute genuine `research_observations` + dynamic analytics (`results.json`, tables, quality report) with `scripts/run_analysis.py --mode genuine` after fixing `run_analysis.py` end-date (`2026-12-04`), preserving row-level `verification_status`, and updating constituent eligibility logic for the 15-bank universe vs unverified post-2020 intervals.
3. **Eliminate silent fallbacks:** Remove `sector_means` substitution in `POST /predict` (`app/api/main.py:650-708`) — return an explicit validation/insufficient-metric error or `null` contribution when inputs are missing — and change `FeatureBuilder` defaults to `strict_missing=True`.
4. **Propagate provenance and verification fields to API & React UI:** Expose `verification_status`, `source_authenticity_status`, `metric_confidence_summary`, `reported_vs_calculated_notes`, `bank_name` (from `fundamental_observations` / `issuer_history`), and `constituent_history.authenticity_status` so the frontend displays per-row verification badges, historical IDFC naming, reported vs calculated badges, and an explicit `"Unverified Post-2020"` state instead of green `"Active"`.
