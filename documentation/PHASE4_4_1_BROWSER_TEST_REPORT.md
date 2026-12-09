# BANKQUANT — Phase 4.4.1 Real Browser Functional Testing & Remediation Report

## 1. Browser & Automation Technology Used

- **Browser Automation Framework**: Python Playwright (`playwright-1.65.3`, synchronous Chromium API), installed after explicit user approval because no pre-existing Playwright/Selenium installation was present and the Antigravity `browser` subagent lacked an active `chrome_devtools` MCP connection.
- **Browser Engine**: Existing locally installed Google Chrome (`C:\Program Files\Google\Chrome\Application\chrome.exe`) launched in headless mode (`--disable-gpu --no-sandbox --disable-dev-shm-usage --disable-extensions`).
- **Execution Viewports**:
  - Desktop: `1440 x 900`
  - Tablet: `768 x 1024`
- **Test Harness**: Isolated Playwright verification script executed against the live FastAPI + Vite servers (output logged to JSON without modifying any production database).

---

## 2. Live Frontend & Backend URLs

| Service | Command | Live URL | Port |
| :--- | :--- | :--- | ---: |
| FastAPI Backend (`uvicorn 0.30.6`) | `python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000` | `http://127.0.0.1:8000` | `8000` |
| Vite React Frontend (`vite 5.4.21`) | `npm.cmd run dev -- --port 3000 --host 127.0.0.1` | `http://127.0.0.1:3000/` | `3000` |
| Vite API Proxy | `/api/*` $\rightarrow$ `http://127.0.0.1:8000/*` | Configured in [vite.config.ts](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/vite.config.ts) | `3000` $\rightarrow$ `8000` |

---

## 3. Screens Tested

1. **Dashboard (Overview)** ([OverviewPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/OverviewPage.tsx))
2. **Stock Screener** ([StockScreenerPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StockScreenerPage.tsx))
3. **Portfolio Analysis — Overview & Factor Terciles** ([PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx))
4. **Portfolio Analysis — Custom Weighted Portfolio** ([PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx))
5. **Portfolio Analysis — Strategy Builder** ([PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx))
6. **Bank Explorer** ([BankExplorerPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/BankExplorerPage.tsx))
7. **Statistical Research** ([StatisticalResearchPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StatisticalResearchPage.tsx))

---

## 4. Test Cases Executed & Final Status Summary

All **23** automated real-browser scenarios executed cleanly (`23 PASS`, `0 FAIL`, `0 PARTIAL`, `0 BLOCKED`, `0 NOT TESTED` across the executed checks below):

| ID | Area | Status | Observed Browser Outcome | Screenshot |
| :--- | :--- | :--- | :--- | :--- |
| `SETUP-01` | Startup & Connectivity | **PASS** | Loaded `http://127.0.0.1:3000/`, sidebar badge showed `API Ready`, Overview KPIs & charts rendered | [01_overview_loaded.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/01_overview_loaded.png) |
| `SCR-01` | Stock Screener Initial Load | **PASS** | `Matched 14 of 14 banks (Snapshot: 2025-09-30)`, page rows = `10` | — |
| `SCR-02` | Search by Bank Name | **PASS** | `"State Bank"` filtered table to `1` row (`SBIN`, `State Bank of India`) | — |
| `SCR-03` | Clear Search Independently | **PASS** | Clicking Clear button restored `Matched 14 of 14 banks` | — |
| `SCR-04` | Case-Insensitive Search | **PASS** | `"hdfc"` and `"HDFC"` produced identical `['HDFCBANK']` result | — |
| `SCR-05` | Unknown Bank Search Empty State | **PASS** | `"ZZZUNKNOWNBANK"` rendered EmptyState `"No banks match all active filters"` with `0` rows | — |
| `SCR-06` | Search + Numerical Filter & Clear | **PASS** | `Min ROE=12` + `"hdfc"` $\rightarrow$ `Matched 1 of 14`; clearing search kept `Min ROE=12` (`10 of 14`) | [02_screener_search_combined.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/02_screener_search_combined.png) |
| `SCR-07` | Numerical Bounds (Min/Max/Simultaneous) | **PASS** | Min-only (`ROE>=14` $\rightarrow$ `10`), Max-only (`GNPA<=3.5` $\rightarrow$ `10`), `ROE 10..20` (`9`), simultaneous `ROE/ROA/NIM/GNPA/NNPA/CRAR/CASA` (`10`) & `Loan Growth/Deposit Growth/P/B/P/E/F-Score` (`4`) filtered cleanly | [03_screener_numerical_bounds.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/03_screener_numerical_bounds.png) |
| `SCR-08` | Invalid `Min > Max` Validation | **PASS** | `Min ROE=20, Max ROE=10` displayed alert `"Invalid bounds for ROE (%): Min (20) cannot be greater than Max (10)."` and cleared stale rows (`0`) | — |
| `SCR-09` | Pagination Navigation & Rank Stability | **PASS** | `rows/page=5` spanned Page 1 (`#1..#5`), Page 2 (`#6..#10`), Page 3 (`#11..#14`) with `14` unique tickers, Prev/First verified | [04_screener_pagination_page2.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/04_screener_pagination_page2.png) |
| `SCR-10` | Sort & Filter Reset Page to 1 | **PASS** | Changing sort direction or search while on Page 2 reset indicator cleanly to `Page 1 of ...` | — |
| `PORT-01` | Overview Sortino & MAR Controls | **PASS** | Switching `#port-mar` between `0`, `6.5`, and `12` recalculated Sortino Ratio & updated MAR badge | — |
| `PORT-02` | Custom Portfolio Valid `100%` & Metrics | **PASS** | `40/35/25` weights rendered Net/Gross Cum, Cost Drag, CAGR, Volatility, Downside Dev, Sharpe, Sortino, Max DD, Benchmark Excess, Turnover, Win Rate | [05_custom_portfolio_valid.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/05_custom_portfolio_valid.png) |
| `PORT-03` | Custom Weights $\neq 100\%$ Rejection | **PASS** | `50/35/25` (`110.00%`) displayed validation alert and cleared stale result tables | — |
| `PORT-04` | Explicit Weight Normalization | **PASS** | Checking explicit normalization scaled `110.00%` to `100.00%` (`45.45% / 31.82% / 22.73%`) and displayed normalization disclosure banner | [06_custom_portfolio_normalized.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/06_custom_portfolio_normalized.png) |
| `PORT-05` | Negative / Zero / Empty Weights | **PASS** | Rejected `-10%`, `0/0/0`, and blank weights with distinct inline explanation messages | — |
| `PORT-06` | Buy & Hold Drift + Missing Return Policy | **PASS** | `buy_and_hold` showed `100.00%` initial turnover and `0.00%` thereafter; `strict` on `HDFCBANK+AUBANK` skipped `20` quarters cleanly (`renormalize_available` ran `39` quarters) | — |
| `STRAT-01` | Strategy Builder Execution (`Q/SA/Annual`, Custom, `^NSEI`, Cost/MAR) | **PASS** | Executed Quarterly (`39` rebalances from `2016-03-31`), Semi-Annual (`19`), Annual (`9`), `^NSEI`, `25 bps`, `MAR=8%`, Q1–Q4 summary, custom quantile weighting, exposures & logs | [07_strategy_builder_results.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/07_strategy_builder_results.png) |
| `STRAT-02` | Strategy Builder Validation (`422` & Client) | **PASS** | Mismatched `quarterly` + `12m` horizon triggered HTTP `422` alert; empty strategy name rejected cleanly | — |
| `REG-01` | Overview Date Filter Regression | **PASS** | Switching `2016–25` $\rightarrow$ `1Y` (`2025-01-01..2026-01-01`) updated KPIs (`+34.77%` BM, `+12.03%` EW, `3` quarters) & charts | [08_overview_date_filter.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/08_overview_date_filter.png) |
| `REG-02` | Bank Explorer Selection & Date Filter | **PASS** | Switched `HDFCBANK.NS` $\rightarrow$ `SBIN.NS` (`State Bank of India`), `3Y` date filter updated price & KPI metrics | [09_bank_explorer.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/09_bank_explorer.png) |
| `REG-03` | Statistical Research (`1Y` & Model Switch) | **PASS** | `1Y` filter rendered Descriptive Stats (`36` rows), Pairwise Correlations (`n=36`/`n=24`), unavailable `12M` states; `Pooled OLS` updated Regression & Subperiod Robustness headers/estimates | [10_statistical_research_1y.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/10_statistical_research_1y.png) |
| `REG-04` | Browser Refresh & Tablet (`768x1024`) Layout | **PASS** | Full `page.reload()` recovered Overview cleanly; `0px` horizontal overflow on both Overview & Screener at `768x1024` | [11_tablet_responsive.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/11_tablet_responsive.png) |

### Scope Notes on Additional Items
- **Invalid Date Input on Topbar**: Date inputs in [App.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/App.tsx) use native `<input type="date">` with `min`/`max` constraints (`2015-01-01`..`endDate` / `startDate`..`2026-01-01`) and ignore empty strings, preventing reversed dates from the UI; direct invalid dates are rejected by backend HTTP `422` tests in [test_phase4_3_research_features.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/tests/unit/test_phase4_3_research_features.py) and [test_phase4_4_screener_portfolio.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/tests/unit/test_phase4_4_screener_portfolio.py).
- **Unknown Bank Selection via UI**: Custom Portfolio & Strategy Builder bank pickers strictly render buttons fetched from `/universe`, preventing invalid ticker typos from the UI (backend unknown-symbol `422` rejection verified in pytest).
- **Null Metric Filtering in Live Universe**: All `14` banks in the latest DuckDB snapshot have non-null values for the `14` screener metrics; transparent `NULL` exclusion under numerical bounds is verified via isolated unit test `test_screener_numerical_bounds_validation_and_missing_values`.

---

## 5. Screenshots of Key Verified Workflows

- **Overview & `1Y` Filter**: [01_overview_loaded.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/01_overview_loaded.png), [08_overview_date_filter.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/08_overview_date_filter.png)
- **Stock Screener (Search, Bounds, Pagination, Tablet)**: [02_screener_search_combined.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/02_screener_search_combined.png), [03_screener_numerical_bounds.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/03_screener_numerical_bounds.png), [04_screener_pagination_page2.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/04_screener_pagination_page2.png), [11_tablet_responsive.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/11_tablet_responsive.png)
- **Custom Portfolio & Explicit Normalization**: [05_custom_portfolio_valid.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/05_custom_portfolio_valid.png), [06_custom_portfolio_normalized.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/06_custom_portfolio_normalized.png)
- **Strategy Builder**: [07_strategy_builder_results.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/07_strategy_builder_results.png)
- **Bank Explorer & Statistical Research (`1Y`)**: [09_bank_explorer.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/09_bank_explorer.png), [10_statistical_research_1y.png](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/screenshots/phase4_4_1/10_statistical_research_1y.png)

---

## 6. Defects Found, Fixed & Retested

### Defect 1 — Stock Screener Min/Max Input Overlap (`FAIL` $\rightarrow$ Fixed & `PASS`)
- **Reproduction**: Navigate to Stock Screener on `1440x900` or `768x1024`; observe `Min`/`Max` `<input type="number">` fields inside `METRIC_BOUNDS` grid cards.
- **Observed Defect**: HTML `<input type="number">` default intrinsic width forced the two-column `1fr 1fr` box to overflow the right border of each card (`Max` boxes overlapped neighboring metric cards). Also `<select>` elements inside `.field-group` grids pushed grid tracks without `min-width: 0`.
- **Root Cause**: Missing `min-width: 0` / `max-width: 100%` on `.field-group`, `.input`, and `.select` in [index.css](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/index.css), plus missing `minmax(0, 1fr)` / `width: '100%'` on the metric bound inputs in [StockScreenerPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StockScreenerPage.tsx).
- **Fix Applied**: Added `min-width: 0` to `.field-group`, `min-width: 0; max-width: 100%; box-sizing: border-box` to `.input, .select`, and `width: 100%` to `.field-group > .input, .field-group > .select` in [index.css](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/index.css); updated `StockScreenerPage.tsx` metric grid boxes to `minmax(0, 1fr)` with `width: '100%', minWidth: 0` and truncated `as_of_date` display to `YYYY-MM-DD`.
- **Retest**: Visually confirmed clean alignment on both desktop (`04_screener_pagination_page2.png`) and tablet (`11_tablet_responsive.png`) with `0px` horizontal overflow.

### Defect 2 — Missing Favicon `404` Console Error (`FAIL` $\rightarrow$ Fixed & `PASS`)
- **Reproduction**: Open `http://127.0.0.1:3000/` in Chrome with DevTools console logging enabled.
- **Observed Defect**: Browser logged `Failed to load resource: the server responded with a status of 404 (Not Found)` for `http://127.0.0.1:3000/favicon.ico`.
- **Root Cause**: [index.html](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/index.html) omitted an icon declaration.
- **Fix Applied**: Added `<link rel="icon" href="data:," />` in [index.html](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/index.html).
- **Retest**: `unexpected_console_errors = []` (`0`) across all `23` test cases.

### Defect 3 — Overview Page Stale Metrics Window During Date Filter Transition (`FAIL` $\rightarrow$ Fixed & `PASS`)
- **Reproduction**: On Dashboard, switch date preset from `2016–25` to `1Y` (`2025-01-01..2026-01-01`) while prior metrics were visible.
- **Observed Defect**: Prior `2016-01-01..2026-01-01` KPIs & chart descriptions stayed visible concurrently with the `01/01/2025` header until the async response completed, and lacked stale-request cancellation + `aria-busy` marker on [LoadingState](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/components/ui.tsx).
- **Fix Applied**: Added stale-cancellation guard and `setMarket(null); setFundamentals(null);` at the start of `loadAll` in [OverviewPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/OverviewPage.tsx), plus `aria-busy="true"` on `LoadingState` in [ui.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/components/ui.tsx).
- **Retest**: `REG-01` passed (`08_overview_date_filter.png` confirmed `2025-01-01 to 2026-01-01` range and updated KPIs).

---

## 7. Browser Console Errors & Network Requests (Final Run)

- **Uncaught JavaScript Page Errors (`pageerror`)**: `0`
- **Unexpected Browser Console Errors**: `0`
- **Unexpected Failed Network Requests (`>= 400`)**: `0`
- **Intentional Expected Negative Validation Request**: `POST http://127.0.0.1:3000/api/portfolio/strategy` $\rightarrow$ `422 Unprocessable Entity` during `STRAT-02` (verifying invalid mismatched cadence rejection).

---

## 8. Post-Fix Automated Regression Checks & Build

- **Full Backend Test Suite**: `python -m pytest -v` $\rightarrow$ **68 passed in 43.27s** (`0` failures, `0` skipped), covering Phases 4.1, 4.2, 4.3, 4.4, temporal guards, survivorship, and API integration.
- **Frontend Production Build**: `npm.cmd run build` (`tsc && vite build`) $\rightarrow$ **exit code 0** (`2067` modules transformed; `✓ built in 27.86s`).

---

## 9. Remaining Limitations

1. Browser automation used locally installed Chrome via Python Playwright (`playwright-1.65.3`) rather than `@playwright/test` or the external `chrome_devtools` MCP server (which was disconnected in this environment).
2. Recharts SVG line-drawing animation (`1500ms` default) animates progressively right after mount; functional correctness of plotted series is invariant and verified once animation finishes.
3. Temporary Playwright harness artifacts (`browser_e2e_phase4_4_1.py` and `browser_test_results.json`) remain isolated inside the agent `scratch/` directory outside the repository source tree.

---

## 10. Before-and-After SHA-256 Protected File Verification

Automated full-tree verification across `data/`, `fundamentals/`, and `provenance/` checked **2,702 protected files** before browser testing and again after all fixes and final `pytest` / `npm.cmd run build` runs:

- **Total Protected Files Checked**: `2,702` (both DuckDB databases, two pre-Phase-3 backup DuckDBs, Parquet file, Yahoo benchmark CSVs & response JSONs, BSE/NSE announcements/corporate actions/PDF filings, fundamentals CSVs, and provenance/audit manifests)
- **Mismatches Found**: **`0`**

Exact hashes for core databases, processed outputs, benchmarks, fundamentals, and provenance manifests:

| File Path | Size (bytes) | Pre-Test SHA-256 | Post-Test SHA-256 |
| :--- | ---: | :--- | :--- |
| `data\processed\research_bank.duckdb` | 8,663,040 | `D4D3CC90EF0E7EEAC2E12F8E6C8F9FDE0B556C146A5FAB67BF39BDAAF907D139` | `D4D3CC90EF0E7EEAC2E12F8E6C8F9FDE0B556C146A5FAB67BF39BDAAF907D139` |
| `data\processed\research_bank_genuine.duckdb` | 27,275,264 | `BB2DC909876BA1B71B84C358C8ED6A06B99851E164B688F9824DE1A88B1A39C8` | `BB2DC909876BA1B71B84C358C8ED6A06B99851E164B688F9824DE1A88B1A39C8` |
| `data\processed\research_observations.parquet` | 143,097 | `BA9F9C32CFBC90D78AF988C21F48FE701E4BC233D1983A0877FE233866A3EF58` | `BA9F9C32CFBC90D78AF988C21F48FE701E4BC233D1983A0877FE233866A3EF58` |
| `data\processed\backups\pre_remediation_phase3\research_bank_genuine.duckdb` | 27,275,264 | `6AF5361625524FA23B846228DA40F0A27321E3DE86F8A2ADE55937D9D7445308` | `6AF5361625524FA23B846228DA40F0A27321E3DE86F8A2ADE55937D9D7445308` |
| `data\processed\backups\research_bank_genuine_pre_phase3.duckdb` | 13,119,488 | `3E0A4D7C04A6410C4AF8B4E33591FA22C7331470E106FD668A8DE4FE722AD4F3` | `3E0A4D7C04A6410C4AF8B4E33591FA22C7331470E106FD668A8DE4FE722AD4F3` |
| `data\metadata\provenance_registry.json` | 485 | `1629CC66C26D7471FFDEA064149FDE544D54BB97D4E2788673CEDD33DAA5E42B` | `1629CC66C26D7471FFDEA064149FDE544D54BB97D4E2788673CEDD33DAA5E42B` |
| `data\metadata\provenance_registry_genuine.json` | 6,008 | `444C98E016567DBE0DE38E66251A9A1C89254F02824BD2503462C0D14B628086` | `444C98E016567DBE0DE38E66251A9A1C89254F02824BD2503462C0D14B628086` |
| `data\raw\benchmarks\yahoo_benchmarks_1995-01-01_2026-12-06.csv` | 1,092,170 | `B32F18EE90220B9B5AF23D4721C34B3DE7CF0775D46910A15C3FDC43C5E95C61` | `B32F18EE90220B9B5AF23D4721C34B3DE7CF0775D46910A15C3FDC43C5E95C61` |
| `data\raw\benchmarks\yahoo_benchmarks_2024-01-01_2026-01-01.csv` | 114,246 | `6C3377C3FAF90466052003918230D77F4C5BBE2278319C438472360FF252BB4A` | `6C3377C3FAF90466052003918230D77F4C5BBE2278319C438472360FF252BB4A` |
| `fundamentals\bank_fundamentals_annual.csv` | 73,879 | `ADDA88AD85BC571515A1C059AA73B3B61EE3351292A800B1C74DFE3FDDD14727` | `ADDA88AD85BC571515A1C059AA73B3B61EE3351292A800B1C74DFE3FDDD14727` |
| `fundamentals\bank_fundamentals_quarterly.csv` | 668,263 | `F2B405437AF694EFBE5DFAC7DBC6063AB4145A3ED33921450935B44505513CB0` | `F2B405437AF694EFBE5DFAC7DBC6063AB4145A3ED33921450935B44505513CB0` |
| `fundamentals\fundamentals_raw_line_items.csv` | 6,360,338 | `DF80D3587D63D7528C53399FE9BBC0F73061B7FF2D16AE57F7011B0F5C1DBCBE` | `DF80D3587D63D7528C53399FE9BBC0F73061B7FF2D16AE57F7011B0F5C1DBCBE` |
| `fundamentals\issuer_history.csv` | 9,115 | `5E413CE1DCB9D3492770A6B879D73BC7F9FAFC0C11B084CA8522DEED44AD15EF` | `5E413CE1DCB9D3492770A6B879D73BC7F9FAFC0C11B084CA8522DEED44AD15EF` |
| `fundamentals\nifty_bank_verified_history.csv` | 3,653 | `8C4543F5E059C7F7A96CB482A059D51566696E568D01F035F4CF9E3263E69EEA` | `8C4543F5E059C7F7A96CB482A059D51566696E568D01F035F4CF9E3263E69EEA` |
| `fundamentals\universe_classification.csv` | 7,776 | `5E30C73BDC82B6F15F945B98AA8FFFE66D40E477CEA6D7DBEB69762B4463E3B9` | `5E30C73BDC82B6F15F945B98AA8FFFE66D40E477CEA6D7DBEB69762B4463E3B9` |
| `provenance\fundamentals_source_manifest.csv` | 565,733 | `287E7B368B86F1A39C57A5D9CC70DC94AF20932F2CA47DFBF97D243F5749440A` | `287E7B368B86F1A39C57A5D9CC70DC94AF20932F2CA47DFBF97D243F5749440A` |
| `provenance\phase3_audit_summary.json` | 27,518 | `A1040ABC98985793C8756E26361CCAA41C524B12E8F343379F10443DC642A0A6` | `A1040ABC98985793C8756E26361CCAA41C524B12E8F343379F10443DC642A0A6` |
