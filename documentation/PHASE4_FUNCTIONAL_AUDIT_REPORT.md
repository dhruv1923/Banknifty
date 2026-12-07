# BANKQUANT — Phase 4 Comprehensive Functional Audit Report

**Audit Date:** 2026-12-07  
**Target Workspace:** `C:\Users\Dell\OneDrive\Desktop\MINOR PROJECT\MINOR PROJECT`  
**Audit Scope:** Read-only end-to-end functional, API, mathematical, statistical, backtesting, and frontend verification (no production code, schemas, CSVs, or DuckDB databases were modified).

---

## Classification Legend

- **PASS**: Feature was tested empirically and behaved correctly.
- **PARTIAL**: Feature works in core/happy-path scenarios, but some behavior is incomplete, inconsistent, or mathematically/functionally flawed.
- **FAIL**: Feature is broken, exposes raw internal errors, or produces demonstrably incorrect results.
- **NOT IMPLEMENTED**: Required functionality does not exist in the codebase.
- **NOT TESTED**: Insufficient runtime evidence to establish functionality (e.g., live browser DOM/click/visual rendering could not be executed because `chrome_devtools` MCP, Playwright, and Selenium are unavailable in this environment).

---

## Section 1 — Executive Summary

BANKQUANT is a full-stack quantitative banking research platform built on **FastAPI + DuckDB** (`app/api/main.py`, `app/api/services.py`) and **React 18 + TypeScript + Vite + Recharts** (`frontend/src/`). Across backend unit/integration testing (`python -m pytest -v`: **31/31 passed**), production frontend compilation (`tsc && vite build`: **exit code 0**), live Vite `/api` proxy testing (`31/31` HTTP requests against `http://127.0.0.1:3000/api/*` and `127.0.0.1:8000`), and controlled mathematical/statistical validation scripts, the application demonstrates a solid core architecture for point-in-time panel filtering, stock screening, panel regression, and quarterly tercile backtesting.

However, the audit identified **material functional, mathematical, statistical, and state-synchronization defects** as well as **unimplemented capabilities** that prevent BANKQUANT from being considered fully ready for rigorous empirical research without remediation:

1. **Broken Max Drawdown Formula for Early Peaks** (`_compute_price_metrics` and `_compute_return_series_metrics` in `app/api/services.py`): Drawdown is computed from `(1 + r).cumprod()` without prepending initial capital `1.0`. When an asset or portfolio peaks at day 0 / period 0 and drops in period 1 (e.g., `[100, 80, 90]`), `max_drawdown_pct` returns **`0.0%` instead of `-20.0%`**.
2. **Corrupted Valuation Multiples & Look-Ahead Imputation in Active DuckDB Panel** (`scripts/run_analysis.py` + `app/features/builder.py`): In fixture mode (the active `research_bank.duckdb` served by the API), `run_analysis.py` passes `prices_df=None` to `FeatureBuilder.build_features_for_panel(..., strict_missing=False)`. Consequently, `pb_ratio` is computed as `bvps * 0.15` (e.g., `30.91` instead of `425.98 / 206.07 = 2.07`) and `pe_ratio` as `eps * 1.2`, while missing `eps_growth_yoy` is hardcoded to `12.5%` and `composite_f_score` uses full-sample median imputation (distributional look-ahead).
3. **Statistically Invalid `/predict` Endpoint** (`app/api/main.py`): The `POST /predict` endpoint multiplies un-demeaned raw inputs by Two-Way Fixed Effects (`twoway_fe`) slope coefficients while dropping entity fixed effects ($\alpha_i$), time fixed effects ($\gamma_t$), and intercept—producing nonsensical point predictions (e.g., `-6.10%` `BEARISH` for a healthy bank profile) and inflated confidence intervals (`[-96.48%, +84.28%]` via `sqrt(sum((se * x)^2))`), alongside hardcoded fixture sector means and a 5-factor z-score inconsistent with the 6-factor `composite_f_score`. Furthermore, `/predict` is completely disconnected from the frontend UI.
4. **Precomputed vs. Live Econometric Engine Mismatch** (`app/api/main.py` vs `app/econometrics/models.py`): `linearmodels` is not installed in the active Python 3.12 environment, so live `/econometrics/regression` calls fall back to `statsmodels` LSDV, whereas the default no-filter call serves stale `reports/generated/results.json` (generated with `linearmodels`). For the exact same Two-Way FE specification, default vs. explicit filtered requests return different standard errors (`0.039647` vs `0.041095`), p-values (`0.002128` vs `0.002841`), FDR q-values (`0.01064` vs `0.014205`), Between $R^2$ (`0.8108` vs `0.0983`), and F-statistics (`4.8401` vs `11.1537`).
5. **Missing Functional Modules & Controls**: Live Chrome UI rendering/clicking could not be tested (`NOT TESTED` for browser DOM checks). Additionally, several audited requirements are **NOT IMPLEMENTED**: custom portfolio weight allocation/validation, Sortino ratio, stock-name search & pagination in the Screener, quarterly-vs-annual view switching in Fundamentals/Bank Explorer, and a configurable Strategy Builder (entry/exit rules, technical indicators, slippage, out-of-sample split, win-rate/trade stats). Also, `research_bank_genuine.duckdb` has `0` rows in `research_observations` and is not wired into the API.

---

## Section 2 — Feature-by-Feature Assessment

### Summary Classification Table (Functional Areas & Sub-Features)

| Area | Sub-Feature / Capability | Classification | Evidence Summary |
| :--- | :--- | :--- | :--- |
| **A. Overview Dashboard** | API data aggregation & KPI endpoints | **PARTIAL** | `/dataset/summary`, `/market/overview`, `/fundamentals/panel`, `/data-quality` return valid metrics; however, `/econometrics/regression` ignores the selected `dateRange` on `OverviewPage.tsx`. |
| **A. Overview Dashboard** | Date range filtering (`2016–25`, `1Y`, etc.) | **PARTIAL** | Market & fundamental KPIs update across `2016–25` vs `1Y`, but the Two-Way FE Regression KPI card in `OverviewPage.tsx` (line 74) omits `dateRange` parameters. |
| **A. Overview Dashboard** | Bank rankings order (`sortedPerformers`) | **PASS** | `OverviewPage.tsx` sorts constituents by `period_return_pct` descending; verified against `/market/overview` payload. |
| **A. Overview Dashboard** | Charts, tooltips, responsive layout, nav clicks | **NOT TESTED** | Verified `tsc && vite build` (0 errors) and CSS breakpoints (`1120px`, `900px`), but live Chrome DOM/chart/responsive rendering could not run (`chrome_devtools` MCP unavailable). |
| **B. Fundamental Analysis & Bank Explorer** | Bank selection & detail API (`/banks/{sym}/detail`) | **PARTIAL** | Works for active (`HDFCBANK.NS`) and excluded (`YESBANK.NS`) banks; however, when `dateRange` exceeds `active_to` (e.g., `YESBANK.NS` in `1Y` `2025-2026`), `get_bank_detail` still returns 262 price rows post-exclusion while `fundamentals_history` is empty (`0`). |
| **B. Fundamental Analysis & Bank Explorer** | Quarterly & annual view switching | **NOT IMPLEMENTED** | Only quarterly observations (`research_observations`) are served. `bank_fundamentals_annual.csv` is neither ingested into `research_bank.duckdb` nor exposed via any API or UI toggle. |
| **B. Fundamental Analysis & Bank Explorer** | Fundamental ratio formulas & definitions | **PARTIAL** | `config/variables.yaml` definitions match canonical banking formulas and Phase 3 CSV NII identity checks pass (`max diff = 7.28e-12`); however, active DB `pb_ratio` (`bvps * 0.15`) and `pe_ratio` (`eps * 1.2`) are invalid placeholders, and fixture `fiscal_period` labels misalign with Indian FY (`2015-06-30` labeled `Q1_FY2015` instead of `Q1_FY2016`). |
| **B. Fundamental Analysis & Bank Explorer** | Growth calculations (`eps_growth_yoy`, etc.) | **PARTIAL** | 4-row `shift(4)` YoY formula is accurate on contiguous quarterly series when `prev > 0`, but fixture DB imputes missing initial 4 quarters with `12.5%` / `10.2%` / `11.0%` (`strict_missing=False`), and `shift(4)` silently misaligns if any intermediate quarter is missing. |
| **B. Fundamental Analysis & Bank Explorer** | Historical issuer labels & dates | **PARTIAL** | `issuer_history` table (`28` rows) exists only in `research_bank_genuine.duckdb`, not in active `research_bank.duckdb` or the Bank Explorer UI. `constituent_history` dates (`active_from`/`active_to`) are displayed. |
| **C. Stock Screener** | Multi-criteria metric filters & `active_only` | **PASS** | `/screener` accurately filters simultaneously on `min_roe`, `max_nnpa`, `min_crar`, `active_only`, etc. Verified empty results (`min_roe=99` -> `matched_count=0`). |
| **C. Stock Screener** | Sorting (`sort_by`, `sort_dir`) & ranking | **PARTIAL** | Ascending/descending sorting and 1-based ranking work for valid columns; however, invalid `sort_by` or `sort_dir` silently fall back to defaults without 400/422 error, and UI exposes only 8 of 13 backend filter parameters (`max_roe`, `max_roa`, `max_nim`, `min_gnpa`, `min_nnpa` omitted). |
| **C. Stock Screener** | Search by bank name / ticker | **NOT IMPLEMENTED** | Neither `StockScreenerPage.tsx` nor `/screener` provides a bank-name or ticker search input. |
| **C. Stock Screener** | Pagination | **NOT IMPLEMENTED** | No pagination implemented (all 14 universe banks return in one payload). |
| **C. Stock Screener** | Filter reset & CSV export | **PARTIAL** | Logic verified in `StockScreenerPage.tsx` (`resetFilters`, `exportCsv` Blob download), and `/screener` API consistency verified; browser download trigger not observed in live Chrome (`NOT TESTED` in DOM). |
| **D. Portfolio Analysis** | Equal-weight & factor-tercile construction | **PASS** | Quarterly non-overlapping `future_3m_return` equal-weight and factor-tercile portfolios execute cleanly across factors (`composite_f_score`, `roa`, `nnpa_ratio` inverted). |
| **D. Portfolio Analysis** | Custom bank selection, weights & normalization | **NOT IMPLEMENTED** | Users cannot select custom constituent baskets or assign/normalize custom weights; all portfolios are equal-weighted within universe or tercile. |
| **D. Portfolio Analysis** | Cumulative return, volatility, annualization, Sharpe | **PASS** | Verified on controlled 4-quarter input (`cum=15.12%`, `CAGR=15.12%`, `vol=13.50%`, `Sharpe=0.638` with `Rf=6.5%`). |
| **D. Portfolio Analysis** | Maximum drawdown calculation | **FAIL** | `_compute_return_series_metrics` and `_compute_price_metrics` omit initial `1.0` peak, reporting `0.0%` drawdown when period 1 is negative (e.g., `[-0.20, +0.125]` -> `0.0%` instead of `-20.0%`). (Inline `peak_ew = 100.0` in `compute_portfolio_analysis` tracks curve DD correctly, creating internal inconsistency.) |
| **D. Portfolio Analysis** | Sortino ratio | **NOT IMPLEMENTED** | Neither backend nor frontend computes Sortino ratio. |
| **D. Portfolio Analysis** | Transaction cost handling | **PARTIAL** | Monotonically reduces returns (`0 -> 50 bps` lowers EW cumulative return from `153.07%` to `109.07%`), but deducts full `bps` on 100% of portfolio every quarter without turnover calculation. |
| **E. Statistical Research** | Descriptive statistics (`/statistics/descriptive`) | **PARTIAL** | API matches DuckDB `research_observations` (`roa` mean `1.3467`), but endpoint serves static CSV only (ignores `dateRange`) and constant inputs emit `NaN` skewness/kurtosis with `RuntimeWarning`. |
| **E. Statistical Research** | Correlation matrices & p-values | **PARTIAL** | Live Pearson & Spearman `r` and `p` match `scipy.stats`; however, listwise `dropna()` across all 14 columns causes `/statistics/correlation` to return `nobs=0, variables=[]` on `1Y` (`2025-01-01..2026-01-01`) because `future_12m_return` is NULL. Heatmap matrix has no graphical color-scale chart (only conditional cell styling). |
| **E. Statistical Research** | Panel regressions, R², SEs, CIs, FDR | **PARTIAL** | `statsmodels` LSDV fallback matches `linearmodels` point estimates and clustered SEs (`nnpa_ratio` $\beta=-0.122647, p=0.002841$); however, default `/econometrics/regression` serves stale `results.json` with different SEs/F-stat (`4.8401` vs `11.1537`), and `StatisticalResearchPage` VIF & Subperiod tables stay static when controls change. |
| **E. Statistical Research** | Multicollinearity diagnostics (VIF) | **PARTIAL** | Works on full-sample predictors (`VIF < 5`); constant column yields `VIF=0.0` and collinear columns yield `Infinity`. `/statistics/vif` is static, though non-default `/econometrics/regression` embeds live `vif`. |
| **F. Strategy & Backtesting Engine** | Strategy creation, entry/exit, indicators, slippage, OOS, win-rate | **NOT IMPLEMENTED** | Only fixed quarterly fundamental tercile sorting (`compute_portfolio_analysis`, `PortfolioSortingEngine`) exists; no rule-based strategy builder, technical indicators, slippage, OOS split, or trade win-rate stats exist. |
| **F. Strategy & Backtesting Engine** | Look-ahead bias & statistical validity of backtest | **PARTIAL** | `TemporalAlignmentEngine` enforces `effective_date <= as_of_date`, and `ReturnCalculator` computes forward returns strictly $t \to t+h$. However, `PortfolioSortingEngine` runs a 1-sample t-test on overlapping 12M quarterly returns without HAC/Newey-West correction, and `composite_f_score` in active DB used full-sample median imputation (`strict_missing=False`). |
| **Additional: Market Overview** | Benchmark & stock price comparison, date filters | **PARTIAL** | `/market/overview` and `/market/prices` work cleanly across date windows; suffers from `_compute_price_metrics` day-0 peak drawdown bug and floating-point Sharpe blowup (`8.49e13`) on near-zero-volatility synthetic inputs. |
| **Additional: Provenance & Report** | Data sources, quality scorecard, constituent history, HTML paper | **PARTIAL** | `/data-sources`, `/constituents/history`, `/data-quality`, `/provenance`, and `/reports/paper` return HTTP 200; however, `research_report.html` contains hardcoded prose findings (e.g., claiming `CRAR` is statistically significant at 5% when live `crar` `p = 0.962`). |
| **Additional: Prediction Engine** | `POST /predict`, `/predict/banks`, `/predict/bank-history` | **FAIL** | Econometrically invalid prediction (applies `twoway_fe` slopes without fixed effects or intercept), invalid SE formula, hardcoded fixture means, 5-vs-6 factor score mismatch, and unused in frontend. |

---

## Section 3 — Frontend Interaction Audit

> [!IMPORTANT]
> **Testing Limitation Disclosure**: The `chrome_devtools` MCP server, Playwright, and Selenium are not available in this session's environment (confirmed via subagent `48eaca50-548c-4705-8924-c0da29addf78` and Python/Node environment check). Therefore, live browser DOM click simulation, Recharts SVG tooltip hover inspection, and visual layout checks at desktop/mobile viewports are classified **`NOT TESTED`**. All frontend findings below are backed by: (a) `tsc && vite build` compilation (`dist/` built cleanly in 1m 33s with 0 TypeScript errors), (b) live HTTP serving from `http://127.0.0.1:3000/` and `31` live requests through the Vite `/api/*` proxy to FastAPI `127.0.0.1:8000`, and (c) static inspection of React event handlers and API bindings in `frontend/src/`.

| Page / Component | Interactive Control | Implementation & Live API Binding Verification | Classification |
| :--- | :--- | :--- | :--- |
| **App Shell (`App.tsx`)** | Sidebar navigation (`NAV_ITEMS`, 8 pages) | State-based `activePage` switching (`handleSelectNav`); no unexpected page reloads. Not clicked in live Chrome DOM. | **NOT TESTED** |
| **App Shell (`App.tsx`)** | Theme toggle (`Light` / `Dark`) | Toggles `data-theme` attribute & `localStorage`; CSS tokens defined in `index.css`. Not clicked in live Chrome DOM. | **NOT TESTED** |
| **App Shell (`App.tsx`)** | Sidebar collapse / mobile drawer | `sidebarCollapsed` & `mobileMenuOpen` state + `Escape` key listener. Breakpoints at `1120px` and `900px` in `index.css`. | **NOT TESTED** |
| **App Shell (`App.tsx`)** | Global date presets (`2016–25`, `2022+`, `3Y`, `1Y`) & date inputs | Verified `dateRange` propagates to `/market/overview`, `/fundamentals/panel`, `/banks/{sym}/detail`, `/statistics/correlation`, `/econometrics/regression`, `/portfolio/analysis`. **Defect**: `OverviewPage` regression call and `StatisticalResearchPage` VIF/robustness calls omit `dateRange`. | **PARTIAL** |
| **Overview (`OverviewPage.tsx`)** | Navigation buttons (`Panel Econometrics`, `Explore Banks`, etc.) | Calls `onNavigate(...)` callback. Not clicked in live Chrome DOM. | **NOT TESTED** |
| **Overview (`OverviewPage.tsx`)** | `AccessibleChart` `Data Table` toggle (`ui.tsx`) | Toggles `showTable` state and renders `<table>` up to `120` rows. Not clicked in live Chrome DOM. | **NOT TESTED** |
| **Market Overview (`MarketOverviewPage.tsx`)** | `Monthly` / `Daily` return tabs | Switches `returnFreq` between `data.monthly_returns` (`120` rows) and `data.daily_returns` (`90` rows). Live API data verified. | **NOT TESTED** |
| **Market Overview (`MarketOverviewPage.tsx`)** | Multi-stock toggle pills (max 6) | Triggers `/market/prices?symbols=...`; live proxy returned 200 with normalized `_idx` series. | **PARTIAL** |
| **Fundamentals (`FundamentalAnalysisPage.tsx`)** | Ratio group tabs & `#compare-ratio-select` dropdown | Switches `trendGroup` and `compareMetric` client-side over `panel.sector_timeseries` and `panel.latest_by_bank`. | **NOT TESTED** |
| **Bank Explorer (`BankExplorerPage.tsx`)** | `Single Bank Profile` / `Compare Multiple Banks` tabs & `#explorer-bank-select` | Triggers `/banks/{symbol}/detail` or `/market/prices`; live proxy verified for `HDFCBANK.NS` and `YESBANK.NS`. **Defect**: `YESBANK.NS` under `1Y` (`2025-2026`) returns 262 post-exclusion price days with empty fundamentals. | **PARTIAL** |
| **Stock Screener (`StockScreenerPage.tsx`)** | 8 numeric filter inputs, `activeOnly`, `sortBy`, `sortDir` | All state changes trigger `/screener` via `useEffect`; live API matches UI params. **Gaps**: No bank-name search input, no pagination, 5 backend filter bounds (`max_roe`, etc.) not exposed in UI. | **PARTIAL** |
| **Stock Screener (`StockScreenerPage.tsx`)** | `Reset Filters` & `Export CSV` buttons | `resetFilters` clears all state; `exportCsv` builds client-side Blob CSV. Not clicked in live Chrome DOM. | **NOT TESTED** |
| **Statistical Research (`StatisticalResearchPage.tsx`)** | Model, Horizon, SE Covariance selects & Pearson/Spearman tabs | Live proxy verified for `pooled_ols`/`bank_fe`/`twoway_fe`, `3M`/`6M`/`12M`, `clustered`/`robust`/`unadjusted`, `pearson`/`spearman`. **Defects**: VIF & Subperiod tables remain static (`results.json`/CSV) when filters change; `1Y` correlation returns `nobs=0` rendering an empty matrix. | **PARTIAL** |
| **Portfolio Analysis (`PortfolioAnalysisPage.tsx`)** | Factor select (`8` options) & Transaction Cost select (`0/10/25/50 bps`) | Triggers `/portfolio/analysis`; verified live proxy returns updated curves & metrics across factors and bps. | **PASS** |
| **Provenance & Report (`ProvenanceReportPage.tsx`)** | `/api/reports/paper` iframe & `Open Full Report` link | Live proxy `GET /api/reports/paper` returned HTTP 200 (`4,258` chars HTML). **Defect**: HTML report prose contains hardcoded inaccurate claims (`CRAR` significant at 5%). | **PARTIAL** |

---

## Section 4 — Backend API Audit

All endpoints in `app/api/main.py` were tested via `TestClient` (55 requests including edge cases) and `31` requests through the live Vite `/api` proxy (`http://127.0.0.1:3000/api/*` -> `127.0.0.1:8000`).

| Endpoint & Method | Purpose | Request Params Tested | Response Structure | Test Result & Status | Identified Issue |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET /health` | Health probe | None | `{status, system, version}` | **PASS** (200, 25ms) | None |
| `GET /universe` | List 14 bank master records | None | `List[dict]` (14 items) | **PASS** (200, 8ms) | Reads fixture DB (`14` banks); `CANBK.NS` in genuine DB is absent. |
| `GET /constituents/history` | Point-in-time index membership | None | `List[dict]` (14 items) | **PASS** (200, 7ms) | None |
| `GET /dataset/summary` | Panel counts, dates, sources | None | `{total_observations, unique_banks, ...}` | **PASS** (200, 13ms) | On DB failure, returns HTTP 200 `{status: "NOT_INITIALIZED"}` instead of 503. |
| `GET /dataset/observations` | Raw panel rows with filters | `symbol`, `start_date`, `end_date`, `limit` (1..5000); `limit=0` | `List[dict]` | **PASS** (200 valid; 422 on `limit=0`) | Invalid date strings trigger HTTP 500 exposing raw DuckDB `Conversion Error`. |
| `GET /dataset/timeseries` | Quarterly sector averages | `start_date`, `end_date`; `start_date=not-a-date` | `List[dict]` (39 rows) | **FAIL** (200 `[]` on invalid date) | Swallows DuckDB date parse error and silently returns `[]` with HTTP 200 instead of 400/422. |
| `GET /market/overview` | Benchmarks, EW basket, returns, constituents | `start_date`, `end_date`, future window, inverted dates, `bad-date` | `{available_range, selected_range, benchmarks, ...}` | **FAIL** (500 on `bad-date`) | Exposes raw DuckDB exception string in HTTP 500 `detail`; day-0 drawdown & near-zero vol Sharpe bugs in `_compute_price_metrics`. |
| `GET /market/prices` | Normalized multi-stock comparison | `symbols`, `start_date`, `end_date`, `include_benchmark`; empty & fake symbols | `{symbols, resolution, series}` | **PASS** (200) | None |
| `GET /fundamentals/definitions` | Ratio metadata from YAML | None | `List[dict]` (13 items) | **PASS** (200) | None |
| `GET /fundamentals/panel` | Latest bank snapshot & sector TS | `start_date`, `end_date`, `symbols`, `include_observations` | `{latest_by_bank, sector_timeseries, observations}` | **PASS** (200) | Active DB `pb_ratio`/`pe_ratio` & `fiscal_period` labels are defective (from pipeline). |
| `GET /banks/{symbol}/detail` | Single-bank profile, history, prices | `HDFCBANK.NS`, `YESBANK.NS` (full & `1Y`), `NONEXISTENT.NS` | `{company, constituent_history, ...}` | **PARTIAL** (200 / 404) | Does not cap `eff_end` at `company.active_to`, returning post-exclusion prices for `YESBANK.NS` in `1Y` window. |
| `GET /screener` | Multi-filter screening & ranking | `min_roe`, `max_nnpa`, `active_only`, `sort_by`, `sort_dir`, `min_roe=abc`, `min_roe=20&max_roe=5`, `sort_by=invalid` | `{total_universe, matched_count, bounds, results}` | **PARTIAL** (200 / 422) | Invalid `sort_by`/`sort_dir` silently fall back to defaults instead of returning 422. |
| `GET /statistics/descriptive` | Summary stats table | None | `List[dict]` (10 rows) | **PARTIAL** (200) | Reads static `reports/tables/descriptive_statistics.csv`; ignores date filters. |
| `GET /statistics/vif` | VIF multicollinearity table | None | `List[dict]` (5 rows) | **PARTIAL** (200) | Reads static `reports/tables/vif_results.csv`; ignores predictors/date filters. |
| `GET /statistics/correlation` | Live Pearson / Spearman matrix | `method=pearson\|spearman\|kendall`, `start_date`, `end_date` | `{method, nobs, variables, matrix, pvalues}` | **PARTIAL** (200 / 422) | Listwise `dropna()` produces `nobs=0, variables=[]` on `2025` dates where `future_12m_return` is NULL. |
| `GET /econometrics/regression` | Panel regression (OLS / FE) | `model_type`, `dependent_var`, `cov_type`, `predictors`, dates | `{model_type, nobs, r_squared, coefficients, vif}` | **PARTIAL** (200) | Default no-param request returns stale `results.json` (`linearmodels`) while filtered requests run `statsmodels` LSDV, giving inconsistent SEs/F-stats; invalid `model_type`/`cov_type` silently fall back. |
| `GET /econometrics/robustness` | FDR & subperiod robustness | None | `{fdr_adjusted_pvalues, subperiods}` | **PARTIAL** (200) | Reads static `results.json` only; ignores current model/horizon/date filters. |
| `GET /portfolio/results` | Static precomputed 12M sort | None | `{factor_col, summary, period_returns}` | **PARTIAL** (200) | Reads static `results.json`; unused by frontend. |
| `GET /portfolio/analysis` | Quarterly & 12M factor portfolios | `factor`, `transaction_cost_bps` (`0..200`, `500`), dates, `invalid_factor` | `{factor_col, strategies_summary, cumulative_series, ...}` | **PARTIAL** (200 / 422) | Invalid `factor` silently falls back; `_compute_return_series_metrics` has day-0 drawdown bug; 100% quarterly turnover cost assumption. |
| `GET /data-quality` | Quality audit scorecard | None | `{status, quality_score, ...}` | **PASS** (200) | Reads static `reports/data_quality_report.json`. |
| `GET /data-sources` | Active DuckDB metadata | None | `List[dict]` (4 items) | **PASS** (200) | Accurately reports active `FIXTURE_INGESTION` counts. |
| `GET /provenance` | SHA-256 dataset registry | None | `dict` | **PASS** (200) | Reads `data/metadata/provenance_registry.json`. |
| `GET /predict/banks` | Latest row per bank | None | `List[dict]` (14 items) | **PASS** (200) | Unused by frontend. |
| `GET /predict/bank-history/{symbol}` | Historical panel per bank | `HDFCBANK.NS`, `FAKE.NS` | `List[dict]` (39 / 0) | **PASS** (200) | Unused by frontend. |
| `POST /predict` | 12M excess return prediction | `HDFCBANK.NS` default, custom stressed, `FAKE.NS` | `{symbol, prediction, inputs_used, z_scores, ...}` | **FAIL** (200) | Mathematically invalid FE prediction (drops $\alpha_i, \gamma_t$), invalid SE formula, hardcoded fixture means, inconsistent 5-factor `composite_f_score`; accepts nonexistent `FAKE.NS` with HTTP 200. |
| `GET /reports/paper` | HTML research report | None | `text/html` (4,258 bytes) | **PARTIAL** (200) | Contains hardcoded inaccurate claims (e.g., `CRAR` significant at 5%). |

---

## Section 5 — Financial Formula Validation

| # | Formula & Metric | Implementation Location | Test Inputs | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Period & Annualized Return** $(P_T/P_0 - 1)$, $(1+R)^{252/N}-1$ | `_compute_price_metrics` (`app/api/services.py:72-110`) | 253 daily prices growing at $(1.21)^{1/252}-1$ from `100.0` to `121.0` | `period_return_pct = 21.0`, `annualized_return_pct = 21.0` | `period_return_pct = 21.0`, `annualized_return_pct = 21.0` | **PASS** |
| 2 | **Sharpe Ratio (Near-Zero Volatility Guard)** | `_compute_price_metrics` (`app/api/services.py:94-95`) | Same 253 constant-growth prices (`daily_ret.std() ~ 1e-17 > 0`) | `volatility_pct = 0.0`, `sharpe_ratio = None` | `volatility_pct = 0.0`, `sharpe_ratio = 84918783535513.75` | **FAIL** |
| 3 | **Sharpe Ratio (Exact Zero Vol / Constant Price)** | `_compute_price_metrics` (`app/api/services.py:72-110`) | Constant prices `[100, 100, 100, 100]` | `period_return_pct = 0.0`, `volatility_pct = 0.0`, `sharpe_ratio = None` | `period_return_pct = 0.0`, `volatility_pct = 0.0`, `sharpe_ratio = None` | **PASS** |
| 4 | **Max Drawdown (Peak on Day 0)** | `_compute_price_metrics` (`app/api/services.py:97-100`) | Prices `[100.0, 80.0, 90.0]` | `max_drawdown_pct = -20.0` | `max_drawdown_pct = 0.0` (`(1+r).cumprod()` omits initial `1.0`) | **FAIL** |
| 5 | **Max Drawdown (First Period Return Negative)** | `_compute_return_series_metrics` (`app/api/services.py:124-132`) | Period returns `[-0.20, +0.125]` | `max_drawdown_pct = -20.0` | `max_drawdown_pct = 0.0` | **FAIL** |
| 6 | **Quarterly Return Series Metrics (CAGR, Vol, Sharpe, DD)** | `_compute_return_series_metrics` (`app/api/services.py:113-140`) | 4 quarterly returns `[0.10, -0.05, 0.08, 0.02]`, `rf=0.065` | `cum=15.12%`, `CAGR=15.12%`, `vol=13.50%`, `Sharpe=0.638`, `DD=-5.0%` | `cum=15.12%`, `CAGR=15.12%`, `vol=13.5%`, `Sharpe=0.638`, `DD=-5.0%` | **PASS** |
| 7 | **Forward & Excess Returns** | `ReturnCalculator.compute_forward_returns_for_row` (`app/returns/calculator.py:33-84`) | `TEST` `[100, 110, 120, 150]`, `^NSEBANK` `[1000, 1050, 1100, 1200]` | `3m=0.1, 6m=0.2, 12m=0.5, excess_12m=0.3` | `3m=0.1, 6m=0.2, 12m=0.5, excess_12m=0.3` | **PASS** |
| 8 | **Forward Returns Stale-Price Edge Case** | `ReturnCalculator._get_price_on_or_after` (`app/returns/calculator.py:19-25`) | `as_of=2023-03-31`, first price on `2023-09-29` (`100.0`) | Missing/stale `None` (no price near $t_0$) | `future_3m_return = 0.0` (`p0` and `p_3m` both resolve to `2023-09-29`) | **FAIL** |
| 9 | **YoY Growth Rates** | `FeatureBuilder.build_features_for_panel` (`app/features/builder.py:116-135`) | `eps` `[10, 12, 14, 14, 15]` (`strict_missing=True`) | Row 4 `eps_growth_yoy = 50.0%` | `50.0%` (`strict_missing=False` fills rows 0–3 with hardcoded `12.5%`) | **PARTIAL** |
| 10 | **P/B & P/E Ratios (Strict Mode vs Active DB)** | `FeatureBuilder.build_features_for_panel` (`app/features/builder.py:138-158`) & `scripts/run_analysis.py:163` | Controlled `price=150, bvps=60, ttm_eps=55`; Active DB `HDFCBANK` `2016-03-31` (`price=425.98, bvps=206.07`) | Controlled `PB=2.5, PE=2.73`; Active DB `PB=2.07` | Controlled `PASS` (`2.5, 2.73`); **Active DB `FAIL`** (`pb_ratio=30.91 = 206.07*0.15`, `pe_ratio=25.24 = 21.03*1.2`) | **FAIL** |
| 11 | **Indian FY Labeling Convention** | `app/fundamentals/indian_fy.py` vs `app/data/fixtures.py:88-109` | `2015-06-30` (`Q1`) | `Q1_FY2016` (`indian_fy.py`) | `Q1_FY2015` in active DuckDB `fundamental_observations` & `research_observations` | **FAIL** |
| 12 | **Phase 3 Genuine NII & Ratio Identities** | `scripts/build_phase3_datasets.py:540-578` | `fundamentals/bank_fundamentals_quarterly.csv` (708 rows) | `II - IE == NII` | `max |II - IE - NII| = 7.28e-12` | **PASS** |

---

## Section 6 — Statistical Validation

| Method / Module | Location | Verification Executed | Findings & Issues | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Descriptive Statistics** | `app/econometrics/descriptive.py` | Compared `/statistics/descriptive` `roa` mean (`1.3467`) vs DuckDB `research_observations` (`1.3467`); tested constant column `[5, 5, 5]` and NaN `[1, NaN, 3]`. | Exact match on active dataset; constant input emits `RuntimeWarning` and returns `Skewness=NaN, Kurtosis=NaN`. Endpoint serves static CSV regardless of frontend `dateRange`. | **PARTIAL** |
| **Correlation Analysis** | `app/econometrics/correlation.py` & `app/api/services.py:713-755` | Tested Pearson & Spearman on full sample (`nobs=424`), `1Y` (`2025`), constant column, and missing values. | Matches `scipy.stats.pearsonr`/`spearmanr`. However, listwise `dropna()` across all 14 variables drops all 2025 rows (`nobs=0`) because `future_12m_return` is NULL, breaking correlation on `1Y` window even for fundamentals and `3M` returns. Constant column emits `ConstantInputWarning` and `NaN`. | **PARTIAL** |
| **Panel Econometric Models** | `app/econometrics/models.py` & `app/api/main.py:371-415` | Tested all 12 combinations (`pooled_ols`, `bank_fe`, `time_fe`, `twoway_fe` $\times$ `clustered`, `robust`, `unadjusted`) and compared `results.json` vs live fallback. | `linearmodels` is not installed in the active environment; live requests run `statsmodels` LSDV fallback (`twoway_fe`, `N=424`, Within $R^2=0.0614$, `nnpa_ratio` $\beta=-0.122647, SE=0.041095, p=0.002841, F=11.1537$). Default `/econometrics/regression` serves stale `results.json` (`SE=0.039647, p=0.002128, R2_between=0.8108, F=4.8401`), creating inconsistency on the exact same model. | **PARTIAL** |
| **Multicollinearity (VIF)** | `app/econometrics/multicollinearity.py` | Tested active predictors (`VIF` 1.65–4.02, all `< 5.0`) + synthetic collinear/constant columns. | Accurate on full-rank predictors; exact collinear predictors yield `Infinity` (with `divide by zero` warning), constant column yields `VIF=0.0`. `/statistics/vif` endpoint is static CSV; `StatisticalResearchPage` ignores `regData.vif` when switching back to default. | **PARTIAL** |
| **FDR & Subperiod Robustness** | `app/econometrics/robustness.py` | Checked `apply_fdr_correction` (BH) and `run_subperiod_analysis` live vs `results.json`. | BH adjustment works correctly on live regression calls. However, `/econometrics/robustness` serves static `results.json` (`linearmodels` values like `r_squared_between = -9.5884` in Pre-COVID vs `0.1177` live `statsmodels`) and ignores user-selected `model_type`/`horizon`/`cov_type`. | **PARTIAL** |
| **Prediction Inference** | `POST /predict` (`app/api/main.py:616-752`) | Tested default `HDFCBANK.NS`, stressed inputs, and `FAKE.NS`. | **Methodologically invalid**: applies `twoway_fe` slopes to un-demeaned inputs without $\alpha_i$ or $\gamma_t$ (`-6.10%` predicted for healthy inputs), computes SE as $\sqrt{\sum (SE_k x_k)^2}$ (`CI [-96.48%, +84.28%]`), uses hardcoded fixture means, and computes a 5-factor `composite_f_score` that disagrees with the 6-factor score in DuckDB. | **FAIL** |

---

## Section 7 — Backtesting Validation

### 1. Quarterly Factor-Sorted Portfolio Engine (`compute_portfolio_analysis`, `app/api/services.py:829-973`)
- **Mechanics Tested**: Sorts eligible constituents each quarter (`39` quarters, `2016-03-31` to `2025-09-30`) into terciles (`pd.qcut(..., q=3)`) using point-in-time `research_observations`, holds non-overlapping `future_3m_return`, compounds equity curve from `100.0`, and deducts `transaction_cost_bps / 10000.0` per quarter.
- **Factor & Cost Sensitivity Verified**:
  - Changing factor changes T3 cumulative return (`composite_f_score`: `+102.67%`, `roa`: `+166.11%`, `nnpa_ratio` inverted: `+203.25%`).
  - Increasing cost (`0 -> 10 -> 25 -> 50 bps`) monotonically reduces EW cumulative return (`153.07% -> 143.61% -> 130.05% -> 109.07%`) and T3 return (`102.67% -> 95.04% -> 84.12% -> 67.22%`).
- **Identified Issues**:
  - **Drawdown Bug**: `strategies_summary` calls `_compute_return_series_metrics`, which misses period-0 drops from `100.0`, whereas `cumulative_series` tracks `peak_ew = 100.0` inline—causing summary max drawdown and drawdown chart series to diverge if period 1 is negative.
  - **100% Quarterly Turnover Cost Assumption**: Deducts full `transaction_cost_bps` every quarter on Equal-Weight and Tercile portfolios regardless of actual constituent turnover.
  - **Arbitrary Tie-Breaking**: `rank(method="first")` assigns identical factor scores to different terciles by DataFrame row order.

### 2. 12M Excess Return Tercile Sort (`PortfolioSortingEngine.run_portfolio_sort`, `app/portfolio/sorting.py`)
- **Controlled Test**: Verified exact return averaging and `50 bps` (`0.005`) subtraction on a 2-period, 3-stock panel (`T1=-0.055`, `T2=0.07`, `T3=0.245`, `Spread=0.30`).
- **Identified Issues**:
  - **Overlapping-Return t-Test Bias**: Evaluates quarterly-rebalanced **12-month** forward returns (`36` overlapping windows) using IID `scipy.stats.ttest_1samp` without Newey-West / Hansen-Hodrick HAC standard errors, inflating statistical significance.
  - **Misnamed Metric**: Computes `Mean_Return / Std_Dev` (Information Ratio on `excess_12m_return`, without subtracting `Rf`) under key `"Sharpe_Ratio"`.

### 3. Missing Backtesting & Strategy Engine Capabilities
- **NOT IMPLEMENTED**: Custom strategy creation UI/API, entry/exit rule conditions, technical indicators, slippage modeling, custom rebalancing schedules, custom portfolio weights/validation, Sortino ratio, out-of-sample split configuration, and win-rate / trade-level statistics.

---

## Section 8 — Stability and Error Handling

- **Startup & Builds**: FastAPI (`uvicorn`) started cleanly on `127.0.0.1:8000`; Vite dev server started cleanly on `127.0.0.1:3000`; `tsc && vite build` passed with 0 errors. (Note: on Windows PowerShell with restricted execution policy, `npm.ps1` is blocked, requiring `npm.cmd`).
- **Invalid Inputs & Stack/DB Error Exposure**:
  - `GET /market/overview?start_date=bad-date` returns **HTTP 500** exposing internal DuckDB error: `Conversion Error: invalid date field format: "bad-date", expected format is (YYYY-MM-DD)`.
  - `GET /dataset/timeseries?start_date=not-a-date` catches the exception, logs an error, and returns **HTTP 200 `[]`** silently.
  - `GET /screener?sort_by=invalid_col&sort_dir=invalid`, `GET /econometrics/regression?model_type=invalid_model`, and `GET /portfolio/analysis?factor=invalid_factor` silently ignore invalid parameter values and fall back to defaults instead of returning `422`.
  - `POST /predict` with nonexistent ticker `FAKE.NS` returns **HTTP 200** with hardcoded sector means instead of `404`.
- **Empty & Edge Windows**:
  - `GET /econometrics/regression` on `2025-01-01..2026-01-01` (12M horizon) gracefully returns `insufficient_data: true`.
  - `GET /statistics/correlation` on `2025-01-01..2026-01-01` returns `nobs: 0, variables: []`.
  - `GET /banks/NONEXISTENT.NS/detail` properly returns **HTTP 404**.
- **Test Execution Quirk**: Running bare `pytest -v` fails collection (`7 errors`, `ModuleNotFoundError: No module named 'app'`) because the editable package is not installed on the global `pytest` path; `python -m pytest -v` succeeds.
- **Browser Console / Visual Runtime Errors**: `NOT TESTED` (Chrome DevTools MCP / Playwright unavailable).

---

## Section 9 — Existing Automated Tests

| Test Command / Script | Outcome | Details & Warnings |
| :--- | :--- | :--- |
| `pytest -v` (bare CLI) | **FAIL (Collection Error)** | `7 errors during collection` — `ModuleNotFoundError: No module named 'app'`. |
| `python -m pytest -v` | **PASS (31 passed)** | `31 passed in 37.44s` across `tests/integration/`, `tests/temporal/`, and `tests/unit/`. **2 warnings**: `RuntimeWarning: Precision loss occurred in moment calculation due to catastrophic cancellation` in `test_portfolio_sorting_with_transaction_costs`. |
| `npm.cmd run build` (`tsc && vite build`) | **PASS** | `0` TypeScript errors; Vite production bundle built (`2067 modules transformed`, `dist/` generated). |
| Isolated Audit Scripts (`scratch/audit_api_and_math.py`, `audit_live_http_and_contracts.py`, `audit_edge_cases.py`) | **COMPLETED** | Verified 55 `TestClient` calls, 31 live Vite `/api` proxy calls, DuckDB read-only schema/data inspection (`research_bank.duckdb` & `research_bank_genuine.duckdb`), and controlled math/stat/backtest edge cases. |

---

## Section 10 — Issues and Recommended Fixes (Prioritized by Severity)

### Critical Severity
1. **Broken P/B, P/E, and Look-Ahead Imputation in Active Panel** (`scripts/run_analysis.py:161-165`, `app/features/builder.py:30-40, 128-158`): Passing `prices_df=None` and `strict_missing=False` in fixture mode replaces `pb_ratio` with `bvps * 0.15`, `pe_ratio` with `eps * 1.2`, missing YoY growth with constants (`12.5`), and `composite_f_score` with full-sample median imputation. **Fix**: Always supply `prices_df=df_prices` and `strict_missing=True`, and re-run the pipeline.
2. **Broken Max Drawdown Formula for Period-0 Peaks** (`app/api/services.py:97-100, 124-132`): `_compute_price_metrics` and `_compute_return_series_metrics` omit initial capital `1.0` before computing `cum.cummax()`, returning `0.0%` drawdown when an initial drop occurs. **Fix**: Prepend `1.0` to the cumulative wealth series (`pd.concat([pd.Series([1.0]), (1.0 + r).cumprod()])`) before computing `cummax()`.
3. **Econometrically Invalid `POST /predict` Endpoint** (`app/api/main.py:616-752`): Multiplies un-demeaned inputs by Two-Way FE slopes without fixed effects/intercept, uses an invalid SE sum-of-squares formula, hardcodes fixture sector means, computes a 5-factor `composite_f_score` inconsistent with DuckDB's 6-factor score, and returns 200 for nonexistent symbols. **Fix**: Either replace with a valid Pooled/Cross-Sectional model including intercept and full covariance matrix $x^T \hat{\Sigma} x$ (plus 404 on unknown symbol) or deprecate/remove the unused endpoint.

### High Severity
4. **Precomputed vs. Live Regression Mismatch** (`app/api/main.py:381-401`, `app/econometrics/models.py:8-13`): `linearmodels` is missing from the Python environment, causing default `/econometrics/regression` (`results.json` from `linearmodels`) to disagree with filtered live `/econometrics/regression` (`statsmodels` LSDV) on SEs, p-values, FDR q-values, Between $R^2$, and F-stat. **Fix**: Install `linearmodels` in `pyproject.toml`/env or regenerate `results.json` using the unified engine and remove the diverging cache shortcut (or key cache strictly to matching engine).
5. **Static VIF & Subperiod Robustness Tables in UI** (`frontend/src/pages/StatisticalResearchPage.tsx:93-100`, `app/api/main.py:321-336, 418-425`): Changing `modelType`, `horizon`, `covType`, or `dateRange` does not update the Subperiod Robustness table (and switching back to defaults reverts VIF to static CSV). **Fix**: Parameterize `/statistics/vif` and `/econometrics/robustness` (or return dynamic subperiods/VIF from `/econometrics/regression`).
6. **Floating-Point Sharpe Ratio Blowup (`8.49e13`)** (`app/api/services.py:94-95`): Near-zero float noise in `daily_ret.std()` passes `ann_vol > 0` and explodes Sharpe ratio. **Fix**: Guard with `ann_vol > 1e-8` (and same in `_compute_return_series_metrics`).
7. **Raw DuckDB Exceptions Exposed / Silent Empty Swallowing on Bad Dates** (`app/api/main.py:139-181, 188-197`, `app/api/services.py:143-152`): Invalid date strings cause HTTP 500 with DuckDB error text on `/market/overview` and silent `[]` on `/dataset/timeseries`. **Fix**: Validate `YYYY-MM-DD` date inputs via FastAPI/Pydantic and return HTTP 422 cleanly; reject `start_date > end_date`.

### Medium Severity
8. **Correlation `nobs=0` on Narrow Windows with Null Forward Returns** (`app/econometrics/correlation.py:18-19`): Listwise `dropna()` across all 14 variables drops every 2025 observation because `future_12m_return` is NULL. **Fix**: Use pairwise complete observations (`df[[v1, v2]].dropna()`) or exclude unrealized return columns when computing correlation matrices.
9. **Indian FY Labeling Mismatch in Fixture Data** (`app/data/fixtures.py:88-109` vs `app/fundamentals/indian_fy.py`): `2015-06-30` is labeled `Q1_FY2015` instead of `Q1_FY2016`, ordering `Q3_FY2015` after `Q4_FY2015`. **Fix**: Use `format_indian_fy_quarter()` in `fixtures.py`.
10. **`BankExplorerPage` Post-Exclusion Dates on Excluded Banks** (`app/api/services.py:590-594`): `/banks/YESBANK.NS/detail` ignores `active_to` (`2020-03-27`) when `end_date` is supplied, showing post-exclusion price metrics alongside empty fundamentals in `1Y` mode. **Fix**: Cap `eff_end` at `min(end_date, active_to)` or flag post-exclusion pricing explicitly.
11. **Overlapping 12M Return t-Test & Turnover Assumptions in Backtesting** (`app/portfolio/sorting.py:63-66`, `app/api/services.py:897-900`): `PortfolioSortingEngine` uses IID t-test on overlapping 12M returns without HAC/Newey-West SEs, and `compute_portfolio_analysis` charges 100% quarterly turnover costs. **Fix**: Apply Newey-West HAC SEs (`lag=3` or `4`) and compute actual portfolio weight turnover between rebalances.
12. **Overview Regression KPI Ignores Date Filter & Paper HTML Has Hardcoded Claims** (`frontend/src/pages/OverviewPage.tsx:74`, `app/reporting/report_generator.py:112`): `OverviewPage` omits `dateRange` on `/econometrics/regression`, and `research_report.html` hardcodes prose claiming `CRAR` is significant at 5% (`p = 0.962` in data). **Fix**: Pass `dateRange` and template dynamic coefficient findings in `report_generator.py`.
13. **Genuine DB Panel Unbuilt & Unwired** (`data/processed/research_bank_genuine.duckdb`): Genuine DB has `research_observations = 0` and is not served by `app/api/main.py`. **Fix**: Build genuine `research_observations` via `run_analysis.py --mode genuine` (once `constituent_history` is populated) and expose mode selection if intended.

### Low Severity / Missing Scope
14. **Silent Fallback on Invalid Query Enums** (`/screener`, `/econometrics/regression`, `/portfolio/analysis`): Invalid `sort_by`, `model_type`, `cov_type`, or `factor` silently fall back instead of raising HTTP 422.
15. **Missing Requested Features**: Bank-name search, 5 unused bound inputs, & pagination in Stock Screener; Quarterly/Annual toggle in Fundamentals/Bank Explorer; Custom portfolio weights, Sortino ratio, and configurable Strategy/Backtesting engine; `ReturnCalculator` stale-price max-lag guard; constant-column guard in `DescriptiveAnalyzer`; bare `pytest` path setup (`pip install -e .`).

---

## Section 11 — Final Functional Readiness Assessment

**Verdict: NOT READY for rigorous empirical financial research without targeted remediation (Condition: PARTIAL / PROTOTYPE-GRADE).**

While the application builds cleanly, runs its existing 31 `pytest` checks without errors, and serves a responsive API and UI structure for market overview, screening, panel regression, and quarterly factor-tercile comparison, **five blocking defects prevent trustworthy research output**:
1. Active DuckDB `pb_ratio` and `pe_ratio` are synthetic constants (`bvps * 0.15`, `eps * 1.2`) and `composite_f_score` leaks future cross-sectional medians (`strict_missing=False`).
2. `_compute_price_metrics` and `_compute_return_series_metrics` systematically under-report `max_drawdown_pct` (`0.0%`) whenever a peak occurs at period 0.
3. Default vs. live `/econometrics/regression` results diverge due to missing `linearmodels` vs. stale `results.json`.
4. `POST /predict` produces mathematically invalid Fixed Effects forecasts and confidence intervals.
5. Required capabilities—including custom portfolio weighting, Sortino ratio, annual vs. quarterly switching, screener bank search, configurable backtesting strategies, and live Chrome UI validation—are either unimplemented or untested.
