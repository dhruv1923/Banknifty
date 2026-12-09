# BANKQUANT — Comprehensive Contextual Help & Information Icons Implementation Report (Option C)

**Date**: 2026-12-09  
**Mode**: Read-Only Research UI / Documentation Enhancement (Option C)  
**Scope**: Complete frontend contextual help system (`ⓘ` interactive popovers + permanent concise single-sentence explanations underneath KPIs, section headings, and major outputs) across all 8 BANKQUANT modules.

---

## 1. Executive Summary

BANKQUANT now implements **Option C** contextual help end-to-end across all **8 application pages** (`11` view states/tabs) and global controls:

1. **Interactive `ⓘ` Information Icons (`InfoIcon` / `TermLabel`)**: Rendered **323 total icon instances** across all inspected page/tab views, backed by **80 verified definitions** in [`glossary.ts`](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/data/glossary.ts), of which **76 unique `data-help-key` triggers** were exercised directly in live headless Chrome (with the remaining keys active via `<PermanentExplanation>` notes or dynamic factor dropdown switching).
2. **Permanent Single-Sentence Explanations (`PermanentExplanation` / `KpiCard`)**: Rendered **51 concise single-sentence explanatory notes** beneath KPI cards, section headings, regression outputs, correlation tables, VIF tables, robustness summaries, rebalance logs, and screener controls so core concepts are immediately readable at a glance without hovering or clicking.
3. **Zero Clipping & Multi-Device Interaction**: Popovers render through `ReactDOM.createPortal(..., document.body)` with `position: fixed` viewport clamping in [`HelpTooltip.tsx`](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/components/HelpTooltip.tsx), guaranteeing `0` clipped popovers inside horizontally scrollable `.table-wrap` containers or near viewport edges across desktop (`1440×900`), tablet (`768×1024`), and mobile (`390×844`) viewports in both Dark and Light themes.
4. **Full Verification**:
   - Production build (`npm.cmd run build`): **PASS** (`tsc && vite build`, exit code `0`)
   - Backend test suite (`python -m pytest -v`): **68/68 PASS** (`0` backend/methodology changes)
   - Contextual Help Playwright E2E suite: **76/76 unique interactive keys verified PASS** (`0` empty popovers, `0` clipped popovers, `0` console/page/network errors, `0` horizontal overflow)
   - Phase 4.4.1 Browser Regression suite: **23/23 PASS**
   - Protected dataset & database SHA-256 verification: **17/17 core files verified byte-for-byte identical (`0` mismatches)**

---

## 2. Contextual Help Architecture & Files Modified

| Artifact / Source File | Purpose |
| :--- | :--- |
| [glossary.ts](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/data/glossary.ts) | Centralized typed terminology and factor repository (`80` entries) storing `term`, `category`, `shortText` (1-sentence permanent text), `meaning`, neutral `interpretation` (including ranking direction rules), and verified `formula`. |
| [HelpTooltip.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/components/HelpTooltip.tsx) | Implements `<InfoIcon />`, `<TermLabel />`, and `<PermanentExplanation />` with React Portal fixed viewport positioning, hover preview + click pinning (desktop), tap toggle + close button (mobile/tablet), `Escape` and outside-click dismissal, single-open-popover coordination, and ARIA accessibility attributes. |
| [ui.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/components/ui.tsx) | Enhanced `<KpiCard />` with `helpKey` (adds inline `<InfoIcon />`) and automatic/custom 1-sentence permanent explanation subtext (`helpSummary`), plus `<AccessibleChart />` with `helpKey` beside chart headings. |
| [index.css](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/index.css) | Added theme-aware styling (`.help-icon-btn`, `.help-popover`, `.help-permanent-note`, `.term-label-wrap`) bound to CSS custom properties for crisp Dark and Light theme legibility. |
| [App.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/App.tsx) | Added `analysis_date_range` `<InfoIcon />` beside global date range presets & pickers in the persistent topbar. |
| [OverviewPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/OverviewPage.tsx) | Added help icons and permanent explanations across Provenance/Audit badges, all 4 KPIs, all 3 charts, and `Constituent Performance Leaders` table columns. |
| [MarketOverviewPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/MarketOverviewPage.tsx) | Added help across benchmark KPIs, Base-100 comparison charts, and constituent performance table (`Tenure Window`, `Start/End Price`, `Period Return`, `CAGR`, `Excess vs ^NSEBANK`, `Volatility`, `Max DD`, `Status`). |
| [FundamentalAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/FundamentalAnalysisPage.tsx) | Added context-sensitive `helpKey` tied dynamically to the selected chart ratio & trend tab, permanent effective-date explanation, and icons on all 8+ table ratio headers and definition rows. |
| [BankExplorerPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/BankExplorerPage.tsx) | Added help for ISIN/tenure, Latest Reported Quarter, all 4 bank KPIs, Single-Bank and Multi-Bank comparison charts, Historical Filings table headers, and Side-by-Side Comparison Matrix rows (including `Composite F-Score`). |
| [StockScreenerPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StockScreenerPage.tsx) | Added help on Snapshot Date, Rank/Sort selector, Active Constituents toggle, all 14 Min/Max filter bounds, permanent filter explanation, and all 17 table headers (`Rank`, `F-Score`, profitability, NPA, capital, efficiency, YoY growth, `P/B`, `P/E`, `Status`). |
| [StatisticalResearchPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StatisticalResearchPage.tsx) | Added help across Model/Horizon/Covariance selectors, Predictor picker, Regression KPIs, Coefficient table headers (`Beta`, `Std Error`, `t-Stat`, `p-Value`, `FDR q-Val`, `95% CI`, `Inference`), Regressor rows, Descriptive Stats headers & variable rows, Correlation Matrix, VIF/Tolerance, and Subperiod Regime Robustness. |
| [PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx) | Added dynamic factor help on selector dropdowns, Transaction Cost, MAR, Custom Weighting controls, Rebalance Mode, Missing Return Policy, Benchmark selector, Strategy Builder direction/quantile/horizon/weighting selectors, shared `PerformanceSummaryTable`, `RebalanceLogTable`, `Constituent Weights & Drift` table, HAC Tercile Sort table, and all KPIs/charts across all 3 tabs. |
| [ProvenanceReportPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/ProvenanceReportPage.tsx) | Added help across Data Quality Score, Duplicate Keys, Flagged Anomalies, Panel SHA-256 Digest, Ingestion Provenance cards (`Bias Control`), and Point-in-Time Membership History headers (`Effective From/To`, `Status`). |

---

## 3. Complete Terminology & Factor Inventory (80 Verified Entries)

Every technical definition and factor formula was verified directly against project configuration ([`variables.yaml`](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/config/variables.yaml)) and backend code ([`builder.py`](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/features/builder.py), [`sorting.py`](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/sorting.py), [`services.py`](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/services.py)) before writing explanations.

### A. Banking Fundamentals, Growth, Valuation & Composite Factors (15 Factors)

| Key | Display Term | Category | Implemented Ranking Direction (`auto`) | Verification Notes |
| :--- | :--- | :--- | :--- | :--- |
| `roe` | Return on Equity (ROE) | Profitability Factor | Highest First | `Net Profit / Shareholders' Equity × 100` (notes leverage sensitivity) |
| `roa` | Return on Assets (ROA) | Profitability Factor | Highest First | `Net Profit / Total Assets × 100` |
| `nim` | Net Interest Margin (NIM) | Profitability Factor | Highest First | `NII / Average Earning Assets × 100` (notes credit-risk trade-off) |
| `gnpa_ratio` | Gross NPA Ratio | Asset Quality Factor | **Lowest First (Inverted)** | `Gross NPA / Gross Advances × 100`; inverted in `_DEFAULT_INVERTED_FACTORS` |
| `nnpa_ratio` | Net NPA Ratio | Asset Quality Factor | **Lowest First (Inverted)** | `Net NPA / Net Advances × 100`; inverted in `_DEFAULT_INVERTED_FACTORS` |
| `provision_coverage_ratio` | Provision Coverage Ratio (PCR) | Asset Quality Factor | Highest First | `Total Provisions / Gross NPA × 100` |
| `crar` | Capital Adequacy Ratio (CRAR) | Capital & Solvency Factor | Highest First | `Total Regulatory Capital / Risk-Weighted Assets × 100` |
| `casa_ratio` | CASA Deposit Ratio | Liquidity & Funding Factor | Highest First | `(Current + Savings Deposits) / Total Deposits × 100` |
| `cost_to_income_ratio` | Cost-to-Income Ratio | Operational Efficiency | **Lowest First (Inverted)** | `Operating Expenses / Net Operating Income × 100`; inverted in `_DEFAULT_INVERTED_FACTORS` |
| `eps_growth_yoy` | EPS Growth (YoY) | Growth Factor | Signal in F-Score | `(EPS_t / EPS_{t-4} - 1) × 100` when `EPS_{t-4} > 0` |
| `loan_growth_yoy` | Loan Growth (YoY) | Growth Factor | Highest First | `(Advances_t / Advances_{t-4} - 1) × 100` |
| `deposit_growth_yoy` | Deposit Growth (YoY) | Growth Factor | Highest First | `(Deposits_t / Deposits_{t-4} - 1) × 100` |
| `pb_ratio` | Price-to-Book Ratio (P/B) | Valuation Factor | Highest First (`auto`; override to `lowest_first` for value) | `Point-in-Time Close Price / BVPS` (neutral context-dependent framing) |
| `pe_ratio` | Price-to-Earnings Ratio (P/E) | Valuation Factor | Highest First (`auto`; override to `lowest_first` for value) | `Point-in-Time Close Price / TTM EPS` when TTM EPS > 0 |
| `composite_f_score` | Composite F-Score | Composite Quality Factor | Highest First | Cross-sectional z-score mean at each `as_of_date`: `(+ROA, +ROE, +NIM, -NNPA, +CRAR, +EPS_Growth_YoY)` (requires ≥3 valid signals under strict PIT scoring) |

### B. Market Benchmarks, Returns & Risk-Adjusted Performance (15 Terms)

- Benchmarks & Indexing: `nifty_bank`, `nifty_50`, `equal_weight_basket`, `benchmark_selection`, `normalized_index_100`, `latest_close_price`
- Return Metrics: `period_return`, `cagr`, `excess_return`, `excess_12m_return`, `periodic_returns`
- Risk & Tail Ratios: `volatility`, `downside_deviation`, `mar`, `sharpe_ratio`, `sortino_ratio`, `max_drawdown`

### C. Portfolio Analytics, Custom Weighting & Strategy Builder (14 Terms)

- Sorting & Inference: `factor_sorting`, `long_short_spread`, `hac_newey_west` (`lag = max(0, ceil(horizon / spacing) - 1)`)
- Portfolio Execution & Accounting: `gross_vs_net_return`, `cost_drag`, `portfolio_turnover`, `win_rate`, `custom_weights`, `rebalancing_frequency`, `missing_return_policy`
- Strategy Config & Audit: `ranking_factor`, `ranking_direction`, `quantile_config`, `weighting_scheme`, `rebalance_log`

### D. Statistical & Econometric Methodology (15 Terms)

- Specification: `panel_model_type`, `return_horizon`, `se_covariance`
- Estimates & Inference: `regression_beta` (explicitly noting association ≠ causation), `std_error`, `t_statistic`, `p_value` (distinguishing statistical significance from economic magnitude), `fdr_q_value` (Benjamini-Hochberg), `confidence_interval_95`
- Goodness of Fit & Diagnostics: `within_r2` (`Within`, `Overall`, `Between`), `f_statistic`, `descriptive_stats` (sample `ddof=1` SD), `skewness_kurtosis` (excess Fisher kurtosis), `correlation_matrix` (pairwise-complete with per-pair `n`), `vif_tolerance` (`VIF_j = 1/(1 - R²_j)`, `Tolerance = 1/VIF`, `∞` for exact collinearity), `subperiod_robustness`

### E. Screener, Data Provenance & Governance (14 Terms)

- `screener_snapshot`, `metric_bounds_filter`, `screener_active_only`, `screener_rank`
- `data_quality_score`, `duplicate_keys`, `anomalies_flagged`, `panel_sha256`, `provenance_mode`
- `survivorship_bias_control`, `lookahead_bias_control`, `effective_date`, `reporting_period`, `isin`, `constituent_status`, `unavailable_metric`, `analysis_date_range`

**Terminology Confidence Check**: All **80 entries** were explained accurately from verified source code and domain conventions. **0 terms** required speculative or invented formulas (the codebase does not compute an Altman Z-score; z-scores exist strictly inside cross-sectional `composite_f_score` standardization).

---

## 4. Per-Page & Per-Tab Icon / Permanent Explanation Audit

Measured directly via Playwright DOM inspection across all 11 rendered page/tab views on Desktop (`1440×900`):

| Page / View State | Rendered `ⓘ` Icons | Rendered Permanent Notes | Empty Notes | Horizontal Overflow |
| :--- | ---: | ---: | ---: | :---: |
| **Overview (`Dashboard`)** | 15 | 5 | 0 | No (`1440px`) |
| **Market Overview** | 17 | 5 | 0 | No (`1440px`) |
| **Fundamentals** | 30 | 1 | 0 | No (`1440px`) |
| **Bank Explorer (Single Profile)** | 21 | 5 | 0 | No (`1440px`) |
| **Bank Explorer (Compare Mode)** | 15 | 1 | 0 | No (`1440px`) |
| **Stock Screener** | 35 | 1 | 0 | No (`1440px`) |
| **Statistical Research** | 54 | 8 | 0 | No (`1440px`) |
| **Portfolio Analysis (Factor Terciles)** | 29 | 6 | 0 | No (`1440px`) |
| **Portfolio Analysis (Custom Weighted)** | 41 | 7 | 0 | No (`1440px`) |
| **Portfolio Analysis (Strategy Builder)** | 53 | 7 | 0 | No (`1440px`) |
| **Provenance & Report** | 13 | 5 | 0 | No (`1440px`) |
| **Total Across Inspected Views** | **323** | **51** | **0** | **0 views** |

- **Unique interactive `data-help-key` icons triggered and verified in Chrome**: **76 / 76** (100% populated, `0` empty tooltips, `0` clipped popovers).
- **Visual defect spotted & fixed during audit**: First inspection caught KPI label flex-wrapping leaving an orphan `ⓘ` icon below `Latest Sector ROA / Net NPA`; updated [`KpiCard`](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/components/ui.tsx#L53-L61) to inline `InfoIcon` directly alongside label copy (`01_overview_help_popover_dark.png`).

---

## 5. Accessibility, Theme & Responsive Testing Results

| Test Dimension | Tested Method | Observed Outcome | Status |
| :--- | :--- | :--- | :---: |
| **Desktop Hover (`1440×900`)** | Playwright `.hover()` on `nifty_bank` | Opens portal tooltip without shifting layout (`+130ms` hover bridge) | **PASS** |
| **Desktop Click & Outside Click** | Click icon -> click header `h1` | Pins popover cleanly; outside click dismisses (`dialog` count `-> 0`) | **PASS** |
| **Keyboard Accessibility** | `Tab`/`focus()` + `Enter` -> `Escape` | Opens on Enter, ARIA dialog role active, dismisses cleanly on `Escape` | **PASS** |
| **Table Scroll Container Clamping** | Click right-most `P/E` header icon in Screener table | Portal fixed positioning clamped cleanly at `[left: 1120, right: 1432]` inside `1440px` viewport | **PASS** |
| **Light & Dark Theme Contrast** | Tested Dark default + Light theme toggle | Both themes use `--bg-elevated`, `--border-strong`, `--text-primary/secondary` (`0` illegible elements) | **PASS** |
| **Tablet Touch (`768×1024`)** | Playwright `has_touch=True` `.tap()` + outside tap | Opens on tap (`clipped: false`), outside tap dismisses, `scrollWidth === 768` (`0px` overflow) | **PASS** |
| **Mobile Touch (`390×844`)** | Playwright `has_touch=True` `.tap()` + close `×` tap | Opens clamped (`clipped: false`), `×` dismisses cleanly, `scrollWidth === 390` (`0px` overflow) | **PASS** |
| **Runtime Stability** | Full crawl across all 11 views + interactive clicks | `0` console errors, `0` uncaught `pageerror`, `0` failed network requests | **PASS** |

---

## 6. Automated Regression Test & Build Verification

### A. Frontend Production Build
Command: `npm.cmd run build` (`tsc && vite build`) inside `MINOR PROJECT/frontend`
- **Result**: **PASS** (Exit code `0`, `2,069` modules transformed cleanly in `1m 03s`, output `dist/assets/index-V4CmRCm8.css` and `dist/assets/index-BL_4q4oe.js`).

### B. Backend Test Suite
Command: `python -m pytest -v` inside `MINOR PROJECT`
- **Result**: **68 passed, 0 failed** in `304.25s` (all Phase 4.1, 4.2, 4.3, 4.4, temporal, integration, and unit tests intact).

### C. Phase 4.4.1 Playwright Browser Regression Suite
Executed against live FastAPI (`127.0.0.1:8000`) + Vite (`127.0.0.1:3000`):
- **Result**: **23/23 PASS, 0 FAIL, 0 page errors, 0 unexpected console errors, 0 unexpected network failures** (`SETUP-01`, `SCR-01`..`SCR-10`, `PORT-01`..`PORT-06`, `STRAT-01`..`STRAT-02`, `REG-01`..`REG-04`).
- *(Harness note: An initial regression run flagged two asynchronous refetch timing waits in the test script itself (`PORT-01` reading MAR before `/portfolio/analysis` returned and `REG-03` reading the old 460-row count before `1Y` `/statistics/correlation` finished). Adding explicit `.wait_for` for the updated `"MAR: 12%"` and `"36 filtered rows"` DOM text confirmed zero actual UI regressions — `23/23 PASS`.)*

---

## 7. Protected File SHA-256 Verification

All 17 core protected DuckDB databases, Parquet panels, backups, metadata registries, historical benchmarks, extracted fundamentals, and provenance manifests were hashed after all code edits, builds, and browser tests and compared against pre-phase hashes: **0 mismatches**.

| Protected File Path | Size (bytes) | Pre-Phase SHA-256 | Post-Implementation SHA-256 | Status |
| :--- | ---: | :--- | :--- | :---: |
| `data\processed\research_bank.duckdb` | 8,663,040 | `D4D3CC90EF0E7EEAC2E12F8E6C8F9FDE0B556C146A5FAB67BF39BDAAF907D139` | `D4D3CC90EF0E7EEAC2E12F8E6C8F9FDE0B556C146A5FAB67BF39BDAAF907D139` | MATCH |
| `data\processed\research_bank_genuine.duckdb` | 27,275,264 | `BB2DC909876BA1B71B84C358C8ED6A06B99851E164B688F9824DE1A88B1A39C8` | `BB2DC909876BA1B71B84C358C8ED6A06B99851E164B688F9824DE1A88B1A39C8` | MATCH |
| `data\processed\research_observations.parquet` | 143,097 | `BA9F9C32CFBC90D78AF988C21F48FE701E4BC233D1983A0877FE233866A3EF58` | `BA9F9C32CFBC90D78AF988C21F48FE701E4BC233D1983A0877FE233866A3EF58` | MATCH |
| `data\processed\backups\pre_remediation_phase3\research_bank_genuine.duckdb` | 27,275,264 | `6AF5361625524FA23B846228DA40F0A27321E3DE86F8A2ADE55937D9D7445308` | `6AF5361625524FA23B846228DA40F0A27321E3DE86F8A2ADE55937D9D7445308` | MATCH |
| `data\processed\backups\research_bank_genuine_pre_phase3.duckdb` | 13,119,488 | `3E0A4D7C04A6410C4AF8B4E33591FA22C7331470E106FD668A8DE4FE722AD4F3` | `3E0A4D7C04A6410C4AF8B4E33591FA22C7331470E106FD668A8DE4FE722AD4F3` | MATCH |
| `data\metadata\provenance_registry.json` | 485 | `1629CC66C26D7471FFDEA064149FDE544D54BB97D4E2788673CEDD33DAA5E42B` | `1629CC66C26D7471FFDEA064149FDE544D54BB97D4E2788673CEDD33DAA5E42B` | MATCH |
| `data\metadata\provenance_registry_genuine.json` | 6,008 | `444C98E016567DBE0DE38E66251A9A1C89254F02824BD2503462C0D14B628086` | `444C98E016567DBE0DE38E66251A9A1C89254F02824BD2503462C0D14B628086` | MATCH |
| `data\raw\benchmarks\yahoo_benchmarks_1995-01-01_2026-12-06.csv` | 1,092,170 | `B32F18EE90220B9B5AF23D4721C34B3DE7CF0775D46910A15C3FDC43C5E95C61` | `B32F18EE90220B9B5AF23D4721C34B3DE7CF0775D46910A15C3FDC43C5E95C61` | MATCH |
| `data\raw\benchmarks\yahoo_benchmarks_2024-01-01_2026-01-01.csv` | 114,246 | `6C3377C3FAF90466052003918230D77F4C5BBE2278319C438472360FF252BB4A` | `6C3377C3FAF90466052003918230D77F4C5BBE2278319C438472360FF252BB4A` | MATCH |
| `fundamentals\bank_fundamentals_annual.csv` | 73,879 | `ADDA88AD85BC571515A1C059AA73B3B61EE3351292A800B1C74DFE3FDDD14727` | `ADDA88AD85BC571515A1C059AA73B3B61EE3351292A800B1C74DFE3FDDD14727` | MATCH |
| `fundamentals\bank_fundamentals_quarterly.csv` | 668,263 | `F2B405437AF694EFBE5DFAC7DBC6063AB4145A3ED33921450935B44505513CB0` | `F2B405437AF694EFBE5DFAC7DBC6063AB4145A3ED33921450935B44505513CB0` | MATCH |
| `fundamentals\fundamentals_raw_line_items.csv` | 6,360,338 | `DF80D3587D63D7528C53399FE9BBC0F73061B7FF2D16AE57F7011B0F5C1DBCBE` | `DF80D3587D63D7528C53399FE9BBC0F73061B7FF2D16AE57F7011B0F5C1DBCBE` | MATCH |
| `fundamentals\issuer_history.csv` | 9,115 | `5E413CE1DCB9D3492770A6B879D73BC7F9FAFC0C11B084CA8522DEED44AD15EF` | `5E413CE1DCB9D3492770A6B879D73BC7F9FAFC0C11B084CA8522DEED44AD15EF` | MATCH |
| `fundamentals\nifty_bank_verified_history.csv` | 3,653 | `8C4543F5E059C7F7A96CB482A059D51566696E568D01F035F4CF9E3263E69EEA` | `8C4543F5E059C7F7A96CB482A059D51566696E568D01F035F4CF9E3263E69EEA` | MATCH |
| `fundamentals\universe_classification.csv` | 7,776 | `5E30C73BDC82B6F15F945B98AA8FFFE66D40E477CEA6D7DBEB69762B4463E3B9` | `5E30C73BDC82B6F15F945B98AA8FFFE66D40E477CEA6D7DBEB69762B4463E3B9` | MATCH |
| `provenance\fundamentals_source_manifest.csv` | 565,733 | `287E7B368B86F1A39C57A5D9CC70DC94AF20932F2CA47DFBF97D243F5749440A` | `287E7B368B86F1A39C57A5D9CC70DC94AF20932F2CA47DFBF97D243F5749440A` | MATCH |
| `provenance\phase3_audit_summary.json` | 27,518 | `A1040ABC98985793C8756E26361CCAA41C524B12E8F343379F10443DC642A0A6` | `A1040ABC98985793C8756E26361CCAA41C524B12E8F343379F10443DC642A0A6` | MATCH |

---

## 8. Captured Browser Verification Screenshots

All **13 live Chromium screenshots** capturing permanent explanations, `ⓘ` popovers, Light/Dark themes, scrolled table headers, and Tablet/Mobile tap states are saved in `documentation/screenshots/contextual_help/`:

- [01_overview_help_popover_dark.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/01_overview_help_popover_dark.png) — Overview KPI cards with permanent explanations & pinned `Within / Overall / Between R²` popover (Dark theme)
- [02_market_overview_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/02_market_overview_help.png) — Market Overview KPIs, Base-100 chart & `Max DD` popover
- [03_fundamentals_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/03_fundamentals_help.png) — Fundamentals page ratios & `Gross NPA Ratio` popover
- [04_bank_explorer_single_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/04_bank_explorer_single_help.png) — Bank Explorer historical table headers & `12M Excess Return` popover
- [05_stock_screener_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/05_stock_screener_help.png) — Stock Screener filter bounds, permanent explanation & `Composite F-Score` popover
- [06_screener_light_theme_popover.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/06_screener_light_theme_popover.png) — Stock Screener **Light theme** & viewport-clamped `P/E` table header popover (unclipped inside `.table-wrap`)
- [07_statistical_research_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/07_statistical_research_help.png) — Statistical Research `VIF & Tolerance` popover alongside dynamic tables
- [08_portfolio_terciles_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/08_portfolio_terciles_help.png) — Portfolio Analysis `PerformanceSummaryTable` & `Sortino Ratio` formula popover
- [09_portfolio_custom_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/09_portfolio_custom_help.png) — Custom Weighted Portfolio controls & `Custom Long-Only Weights` popover
- [10_portfolio_strategy_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/10_portfolio_strategy_help.png) — Strategy Builder parameters & `Ranking Direction` (`auto` rule) popover
- [11_provenance_help.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/11_provenance_help.png) — Data Provenance quality audit cards & `Survivorship Bias Control` popover
- [12_tablet_768_tap_popover.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/12_tablet_768_tap_popover.png) — Tablet (`768×1024`) touch tap popover with zero horizontal overflow
- [13_mobile_390_tap_popover.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/contextual_help/13_mobile_390_tap_popover.png) — Mobile (`390×844`) touch tap popover with zero horizontal overflow and close `×` button
