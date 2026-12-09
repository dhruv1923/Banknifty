# BANKQUANT — Phase 4.4 Stock Screener, Custom Portfolio Analysis & Strategy Builder Report

## 1. Executive Summary

Phase 4.4 implemented the missing interactive research capabilities in the Stock Screener, Portfolio Analytics, and Strategy Builder modules without modifying any historical datasets, DuckDB files, CSV inputs, or provenance registries. All calculations execute live against read-only DuckDB tables (`research_observations`, `companies`, `benchmarks`) using documented long-only weighting, compounding, point-in-time sorting, turnover-driven transaction cost modeling, and Sortino downside risk metrics.

**Protected Data Integrity**: All 13 protected DuckDB, Parquet, CSV, and provenance files retained exact original byte sizes and SHA-256 hashes before and after remediation (Section 10).

---

## 2. Original Missing Features & Root Causes

| Feature Area | Original Gap / Defect | Root Cause | Phase 4.4 Solution |
| :--- | :--- | :--- | :--- |
| Stock Screener Search | No text search input or API query | `screen_banks` & `GET /screener` had no `search` filter across `symbol` or `company_name` | Added case-insensitive `search` across `symbol`, ticker prefix, and `company_name` |
| Numerical Filter Bounds | Only 8 partial thresholds (e.g. CRAR/CASA min-only; Cost/Income max-only; no Loan/Deposit growth, P/B, P/E, PCR, F-Score bounds; no `min > max` validation) | Incomplete filter rules in `services.py` and partial form inputs in `StockScreenerPage.tsx` | Added complete finite `min_*`/`max_*` pairs across all 14 available metrics, `min <= max` HTTP `422` validation, optional `as_of_date`, and active-filter chips |
| Screener Pagination | Returned full unpaginated slice without page controls | No `page`/`page_size` slicing or UI page navigation | Added deterministic sorting + backend pagination (`page`, `page_size`, `total_pages`, `has_next`, `has_prev`, `out_of_range`) and UI controls |
| Custom Portfolio Weights | Equal-weighted and factor-sorted terciles only | No custom bank weight endpoint, weight validator, or allocation UI | Added `POST /portfolio/custom`, weight validation (long-only, finite, non-zero, strict `100%` or explicit normalization), drift/turnover tracking, and custom tab UI |
| Sortino Ratio | Only Sharpe ratio was computed | `app/portfolio/analytics.py` had no downside deviation or MAR computation | Added `compute_sortino_metrics` integrated into `compute_return_series_metrics` and `compute_price_metrics` with configurable MAR |
| Configurable Strategy Builder | Only fixed quarterly 3-tercile `composite_f_score`/factor sort | No configurable strategy backtest endpoint or builder UI | Added `POST /portfolio/strategy` supporting factor, direction, rebalance cadence/horizon, quantiles `2..5`, weighting scheme, bank universe, benchmark, MAR, and cost bps |
| Performance & Trade Statistics | Missing gross vs net breakdown, cost drag, downside deviation, win/loss counts, exposures, rebalance log | Limited summary columns on `strategies_summary` | Enriched summary metrics and added `constituent_exposures` and `rebalance_log` |

---

## 3. Files Inspected & Modified

### Files Inspected (Read-Only Analysis)
- `app/portfolio/analytics.py`
- `app/portfolio/sorting.py`
- `app/api/main.py`
- `app/api/services.py`
- `frontend/src/pages/StockScreenerPage.tsx`
- `frontend/src/pages/PortfolioAnalysisPage.tsx`
- `frontend/src/api.ts`
- `frontend/src/types.ts`
- `tests/unit/test_phase4_1_financial_math.py`

### Files Modified / Created
- [analytics.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/analytics.py): Added `compute_sortino_metrics`; integrated Sortino, downside deviation, and MAR into `compute_return_series_metrics` and `compute_price_metrics`.
- [services.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/services.py): Upgraded `screen_banks` and `compute_portfolio_analysis`; added `compute_custom_portfolio_analysis`, `compute_strategy_backtest`, `_validate_bound`, `_resolve_mar_annual`, `_validate_custom_weights`, `_compute_benchmark_period_returns`, and `_build_strategy_metrics_entry`.
- [main.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/main.py): Upgraded `GET /screener` and `GET /portfolio/analysis`; added `POST /portfolio/custom` (`CustomPortfolioRequest`) and `POST /portfolio/strategy` (`StrategyBacktestRequest`) with HTTP `422` validation.
- [api.ts](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/api.ts): Added `postApi` and structured Pydantic/FastAPI error detail parsing.
- [types.ts](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/types.ts): Updated `BankFundamentalRow`, `PortfolioAnalysisResponse`; added `ScreenerResponse`, `PortfolioStrategySummary`, `RebalanceLogEntry`, `CustomPortfolioResponse`, `StrategyBacktestResponse`.
- [StockScreenerPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StockScreenerPage.tsx): Added search bar + independent clear, snapshot `as_of_date`, 14 metric min/max bound cards with per-metric clear, client + server validation, active filter pills, and full pagination controls.
- [PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx): Added 3-mode tab workspace (Overview & Terciles, Custom Weighted Portfolio, Configurable Strategy Builder), Sortino/MAR displays, Gross vs Net comparisons, constituent exposure tables, and rebalance logs.
- [test_phase4_4_screener_portfolio.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/tests/unit/test_phase4_4_screener_portfolio.py): Dedicated automated unit and API test suite for Phase 4.4.

---

## 4. Screener & Pagination Methodology

- **Observation Selection**: Queries `research_observations` joined with `companies` (`WHERE r.as_of_date <= ?` when `as_of_date` is provided), taking `ROW_NUMBER() OVER (PARTITION BY r.symbol ORDER BY r.as_of_date DESC) = 1` per constituent so each bank reflects its latest valid point-in-time filing as of the cutoff.
- **Metrics Exposed (`14`)**: `roe`, `roa`, `nim`, `gnpa_ratio`, `nnpa_ratio`, `provision_coverage_ratio`, `crar`, `casa_ratio`, `cost_to_income_ratio`, `loan_growth_yoy`, `deposit_growth_yoy`, `pb_ratio`, `pe_ratio`, `composite_f_score` (zero fabricated metrics).
- **Missing-Value Safeguard**: Rows with `NULL` metric values are excluded from matching any active bound on that column (`notna() & >= low` / `<= high`) rather than silently coerced to `0.0`.
- **Pagination Methodology**:
  - Sorts deterministically using `[sort_by, "symbol"]` with `na_position="last"` and assigns global `rank = 1..matched_count` *before* slicing `[start_idx : end_idx]`.
  - Validates `page >= 1` and `1 <= page_size <= 100` (HTTP `422` otherwise). Out-of-range pages (`page > total_pages > 0`) safely return empty `results: []` and `out_of_range: true` without duplicating prior-page rows.
  - UI automatically resets `page` to `1` on any search, bound, cutoff date, sort, or `page_size` change.

---

## 5. Sortino Ratio & MAR Convention

Implemented in `compute_sortino_metrics` ([analytics.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/analytics.py)):

1. **Periodic MAR**: $\text{MAR}_p = (1 + \text{MAR}_{\text{annual}})^{1/P} - 1$, defaulting to `risk_free_rate_annual` (`6.50%` p.a.), configurable via `mar_pct` (`> -100%`).
2. **Target Downside Deviation** (Sortino & van der Meer convention across all $N$ finite periods):
   $$DD_p = \sqrt{\frac{1}{N} \sum_{t=1}^{N} \min\left(0,\ r_t - \text{MAR}_p\right)^2}, \qquad DD_{\text{annual}} = DD_p \cdot \sqrt{P}$$
3. **Annualized Sortino Ratio**:
   $$\text{Sortino} = \frac{\frac{1}{N}\sum_{t=1}^{N}(r_t - \text{MAR}_p)}{DD_p} \cdot \sqrt{P}$$
4. **Edge-Case Handling**:
   - Fewer than `2` finite observations $\rightarrow$ `sortino_ratio = None`, `downside_deviation_pct = None` (`UNAVAILABLE_INSUFFICIENT_OBS`).
   - Zero or near-zero downside deviation ($DD_p \le 10^{-10}$, e.g. all returns $\ge \text{MAR}_p$) $\rightarrow$ `downside_deviation_pct = 0.0`, `sortino_ratio = None` (`UNAVAILABLE_ZERO_DOWNSIDE_DEVIATION`); never returns large placeholder constants.

---

## 6. Custom Portfolio Weighting & Strategy Builder Methodology

### 6.1 Custom Portfolio (`POST /portfolio/custom`)
- **Long-Only Validation**: Rejects negative weights, non-finite weights, empty dictionaries, unrecognized bank symbols, and all-zero allocations with HTTP `422`.
- **Sum / Normalization Rule**: Requires submitted weights to sum to `100.00%` (`±0.01%`) when `normalize_weights=false`; when `normalize_weights=true`, scales weights cleanly via `normalize_portfolio_weights` and discloses both `submitted_weights_pct` and normalized `effective_weights_pct`.
- **Missing Return Policies**:
  - `strict` (default): Skips any quarter where any held constituent or benchmark lacks a valid realized return, recording it in `skipped_periods` (no silent zero fill).
  - `renormalize_available`: Drops missing constituents for that period and renormalizes active weights cleanly while logging `renormalized_periods`.
- **Rebalancing & Cost Model**: Supports `"quarterly"` target rebalancing (charges `traded_notional * bps / 10000` using `compute_rebalance_turnover` against drifted end-of-period weights) and `"buy_and_hold"` (charges `1.0 * cost_rate` at initial entry, zero subsequent voluntary turnover as weights drift).

### 6.2 Configurable Strategy Builder (`POST /portfolio/strategy`)
- **Point-in-Time Safeguard**: Ranks constituents strictly using `as_of_date` snapshot values on each rebalance date and compounds realized non-overlapping forward returns (`future_3m_return`, `future_6m_return`, `future_12m_return`).
- **Cadence Integrity**: Supports `quarterly` (`3m`), `semi_annual` (`6m`), and `annual` (`12m`) non-overlapping cadences. Unsupported frequencies (e.g., `monthly`, `daily`), mismatched overlapping cadence pairs (`quarterly` + `12m`), and `long_short` / short selling are explicitly rejected with HTTP `422`.
- **Quantiles & Weighting**: Supports `num_quantiles` `2..5`, arbitrary `selected_quantile` `1..Q`, `equal` or renormalized `custom` intra-quantile weights, optional bank universe filter, `^NSEBANK` or `^NSEI` aligned benchmarks, and full gross/net/exposure/rebalance telemetry.

---

## 7. Feature Implementation Classification

| Feature | Classification | Notes |
| :--- | :--- | :--- |
| Stock Screener Search (name/ticker, case-insensitive) | **Fully implemented** | Verified by API tests and UI integration |
| Numerical Filter Bounds (14 metrics + validation) | **Fully implemented** | Min/max validation (`422`), missing-value safe, snapshot date filter |
| Screener Pagination (backend slice + UI controls) | **Fully implemented** | Deterministic tie-broken sort before slice, `First/Prev/Next/Last` |
| Custom Portfolio Weights (long-only + drift + turnover) | **Fully implemented** | Short selling deliberately unsupported and rejected (`422`) |
| Sortino Ratio & Configurable MAR | **Fully implemented** | Cross-checked against independent formulas & edge cases |
| Configurable Strategy Builder | **Fully implemented** (supported long-only quarterly/semi-annual/annual) | Monthly/daily rebalancing & short selling explicitly disallowed (`422`) |
| Performance & Trade Statistics | **Fully implemented** (periodic rebalance logs) | Tick/order-level execution logs N/A for periodic panel simulation; clearly presented as rebalance logs |
| Live Headless Browser DOM Execution | **Not tested** | Browser automation tool unavailable in session; frontend verified via `tsc` + `vite build` + live API tests |

---

## 8. Verification Results

- **Phase 4.4 Suite**: `python -m pytest tests/unit/test_phase4_4_screener_portfolio.py -v` — **7 passed in 27.26s** (`0` failures, `0` skipped).
- **Full Backend Suite**: `python -m pytest -v` — **68 passed in 39.97s** (`0` failures, `0` skipped).
- **Frontend Production Build**: `npm.cmd run build` (`tsc && vite build`) — **exit code 0** (`✓ built in 24.10s`).

---

## 9. Remaining Limitations

1. Because `research_observations` stores quarterly point-in-time fundamental snapshots (`39` quarters), intra-month or daily rebalancing and short-selling remain intentionally unsupported in Strategy Builder / Custom Portfolio.
2. Live browser DOM click verification on a running Vite dev server was not executed; TypeScript type safety, Vite production bundling, and backend HTTP contract/validation tests verified end-to-end compatibility.

---

## 10. Protected File SHA-256 Verification

Verified identical before and after Phase 4.4 edits via `Get-FileHash -Algorithm SHA256`:

| File Path | Size (bytes) | SHA-256 Hash |
| :--- | ---: | :--- |
| `data\processed\research_bank.duckdb` | 8,663,040 | `D4D3CC90EF0E7EEAC2E12F8E6C8F9FDE0B556C146A5FAB67BF39BDAAF907D139` |
| `data\processed\research_bank_genuine.duckdb` | 27,275,264 | `BB2DC909876BA1B71B84C358C8ED6A06B99851E164B688F9824DE1A88B1A39C8` |
| `data\processed\research_observations.parquet` | 143,097 | `BA9F9C32CFBC90D78AF988C21F48FE701E4BC233D1983A0877FE233866A3EF58` |
| `data\metadata\provenance_registry.json` | 485 | `1629CC66C26D7471FFDEA064149FDE544D54BB97D4E2788673CEDD33DAA5E42B` |
| `data\metadata\provenance_registry_genuine.json` | 6,008 | `444C98E016567DBE0DE38E66251A9A1C89254F02824BD2503462C0D14B628086` |
| `fundamentals\bank_fundamentals_annual.csv` | 73,879 | `ADDA88AD85BC571515A1C059AA73B3B61EE3351292A800B1C74DFE3FDDD14727` |
| `fundamentals\bank_fundamentals_quarterly.csv` | 668,263 | `F2B405437AF694EFBE5DFAC7DBC6063AB4145A3ED33921450935B44505513CB0` |
| `fundamentals\fundamentals_raw_line_items.csv` | 6,360,338 | `DF80D3587D63D7528C53399FE9BBC0F73061B7FF2D16AE57F7011B0F5C1DBCBE` |
| `fundamentals\issuer_history.csv` | 9,115 | `5E413CE1DCB9D3492770A6B879D73BC7F9FAFC0C11B084CA8522DEED44AD15EF` |
| `fundamentals\nifty_bank_verified_history.csv` | 3,653 | `8C4543F5E059C7F7A96CB482A059D51566696E568D01F035F4CF9E3263E69EEA` |
| `fundamentals\universe_classification.csv` | 7,776 | `5E30C73BDC82B6F15F945B98AA8FFFE66D40E477CEA6D7DBEB69762B4463E3B9` |
| `provenance\fundamentals_source_manifest.csv` | 565,733 | `287E7B368B86F1A39C57A5D9CC70DC94AF20932F2CA47DFBF97D243F5749440A` |
| `provenance\phase3_audit_summary.json` | 27,518 | `A1040ABC98985793C8756E26361CCAA41C524B12E8F343379F10443DC642A0A6` |
