# BANKQUANT — Phase 4.1 Mathematical Correctness and Financial Calculation Remediation Report

**Remediation Date:** 2026-12-08  
**Target Workspace:** `C:\Users\Dell\OneDrive\Desktop\MINOR PROJECT\MINOR PROJECT`  
**Reference Audit:** [PHASE4_FUNCTIONAL_AUDIT_REPORT.md](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/PHASE4_FUNCTIONAL_AUDIT_REPORT.md)

---

## A. Executive Summary

Phase 4.1 remediated the mathematical and financial calculation defects identified during the Phase 4 functional audit while strictly preserving all DuckDB databases, CSV datasets, schemas, and provenance files:

1. **Maximum Drawdown Baseline Fixed**: Both price-based (`_compute_price_metrics`) and return-based (`_compute_return_series_metrics`) metrics now anchor cumulative wealth at an initial `1.0` baseline via [analytics.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/analytics.py), accurately capturing immediate first-period losses (e.g., `[100, 80, 90]` and `[-0.20, +0.125]` both yield `-20.0%` instead of `0.0%`).
2. **Sharpe Ratio & Near-Zero Volatility Fixed**: Eliminated the `8.49e13` floating-point Sharpe blowup, switched to compounding-consistent periodic risk-free rate conversion ($r_{f,p} = (1 + r_{f,\text{annual}})^{1/P} - 1$) and periodic excess-return annualization ($\frac{\overline{r_t - r_{f,p}}}{\sigma} \sqrt{P}$), and explicitly return `None` (`Unavailable` in UI) when `len < 2` or volatility $\le 10^{-10}$.
3. **Portfolio Return Alignment & Missing-Day Integrity**: Created shared validation/normalization helpers (`normalize_portfolio_weights`, `compute_weighted_portfolio_return`) that refuse to convert missing asset returns into `0.0`, and fixed `get_market_overview` so `pct_change(fill_method=None)` and `ew_daily_ret_raw.dropna()` never fabricate `0.0%` returns on missing stock trading days.
4. **Turnover-Based Transaction Costs**: Replaced the hardcoded 100% quarterly turnover deduction in `compute_portfolio_analysis` with explicit end-of-quarter weight-drift (`drift_weights`) and one-way turnover (`compute_rebalance_turnover`), eliminating double-counting of buys/sells and charging `traded_notional * (bps / 10000)`. Added `cost_mode` (`"cohort_roundtrip"` vs `"rebalance_turnover"`) and zero-variance guards to `PortfolioSortingEngine`.
5. **Stale-Price Lag Safeguard**: Added configurable `max_lag_days: int = 10`, non-positive/non-finite price rejection, and strict `dt_end > dt_start` guards to `ReturnCalculator`.
6. **Frontend Null-Safe Metric Formatting**: Updated `PortfolioAnalysisPage.tsx` and `types.ts` so `null` (`Unavailable`) `Std_Dev` / `Sharpe_Ratio` values in the 12M sort table never cause `.toFixed(...)` runtime crashes.

**Remaining Out-of-Scope Issues**: Econometric regression engine mismatch (`linearmodels` vs `statsmodels` fallback), `POST /predict` fixed-effects & CI defects, fixture `pb_ratio`/`pe_ratio`/`composite_f_score` pipeline imputation, HAC/Newey-West SEs in 12M overlapping sorts, and missing UI features remain deferred to subsequent phases per Section 11 scope restrictions.

---

## B. Defect Register

| ID | Original File & Function | Original Behavior | Root Cause | Correction | Severity |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **D1** | `app/api/services.py` (`_compute_price_metrics`, `_compute_return_series_metrics`) | Reported `max_drawdown_pct = 0.0` when period 1 was negative (e.g. `[100, 80, 90]`). | `cum = (1 + r).cumprod()` lacked initial `1.0` wealth baseline before `.cummax()`. | Anchored wealth at `1.0` (`compute_max_drawdown_from_returns`, `compute_max_drawdown_from_prices`). | **Critical** |
| **D2** | `app/api/services.py` (`_compute_price_metrics`, `_compute_return_series_metrics`) | Produced `sharpe_ratio = 8.49e13` on constant-growth float64 prices; used CAGR minus annual Rf even on 2-day windows; returned `0.0` vol on 1 return. | Float64 std jitter (`~1e-16`) passed `ann_vol > 0`; short-window CAGR clipped at `-100%`. | Added `VOLATILITY_EPSILON = 1e-10`, periodic excess return over $r_{f,p} = (1+r_f)^{1/P}-1$, and `None` when undefined (`len < 2` or zero vol). | **High** |
| **D3** | `app/api/services.py` (`get_market_overview`) | Silently filled missing trading days with `0.0` returns via `pct_change()` default padding and `.fillna(0.0)`. | Default `fill_method='pad'` and blind `.fillna(0.0)` masked missing days as `0%` returns. | Used `pct_change(fill_method=None)`, anchored baseline `100.0` at initial date only, and dropped all-`NaN` dates. | **High** |
| **D4** | `app/api/services.py` (`compute_portfolio_analysis`), `app/portfolio/sorting.py` (`PortfolioSortingEngine`) | Hardcoded 100% quarterly turnover cost (`r - bps/10000`) regardless of actual constituent changes; `PortfolioSortingEngine` returned `0.0` Sharpe on zero variance and emitted SciPy precision warnings. | No weight-drift or turnover tracking; unguarded `ttest_1samp` on constant spread. | Implemented `drift_weights` + `compute_rebalance_turnover` in `compute_portfolio_analysis`, added `cost_mode` (`cohort_roundtrip` / `rebalance_turnover`) and `VOLATILITY_EPSILON` guards in `PortfolioSortingEngine`. | **Medium** |
| **D5** | `app/returns/calculator.py` (`ReturnCalculator`) | Matched prices arbitrarily months after `target_date` (creating fake `0.0%` returns when `p0` and `p_3m` resolved to same stale row) and accepted `0` prices. | `_get_price_on_or_after` had no maximum lag cutoff or `dt_end > dt_start` check. | Added `max_lag_days: int = 10`, non-positive/non-finite price rejection, and `dt_end > dt_start` enforcement. | **High** |
| **D6** | `frontend/src/pages/PortfolioAnalysisPage.tsx`, `frontend/src/types.ts` | Called `row.Sharpe_Ratio.toFixed(3)` and `(row.Std_Dev * 100).toFixed(2)` directly without null checks. | Assumed non-null numeric types even when single-period sorts yield undefined std/Sharpe. | Updated `types.ts` to `number \| null` and formatted via `formatPct` / `formatNum` (`Unavailable`). | **Medium** |

---

## C. Mathematical Validation

All formulas are implemented in [analytics.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/analytics.py) and cross-checked in [test_phase4_1_financial_math.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/tests/unit/test_phase4_1_financial_math.py) against independent reference calculations:

1. **Maximum Drawdown**:
   $$W_0 = 1.0, \quad W_t = \prod_{k=1}^{t}(1 + r_k), \quad \text{Peak}_t = \max_{0 \le s \le t} W_s, \quad \text{MDD} = \min_{0 \le t \le T} \left(\frac{W_t}{\text{Peak}_t} - 1\right)$$
   - *Verified example*: `rets = [-0.20, +0.125]` $\implies W = [1.0, 0.80, 0.90]$, $\text{Peak} = [1.0, 1.0, 1.0]$ $\implies \text{MDD} = -0.20$ (`-20.0%`).
2. **Annualized Sharpe Ratio**:
   $$r_{f,p} = (1 + r_{f,\text{annual}})^{1/P} - 1, \quad e_t = r_t - r_{f,p}, \quad \text{Sharpe} = \frac{\bar{e}}{s_e}\sqrt{P}$$
   where $P = 252$ (daily prices) or $P = 4$ (quarterly returns), $s_e$ uses `ddof=1`, and $\text{Sharpe} = \text{None}$ if $n < 2$ or $s_e \le 10^{-10}$.
   - *Verified example*: `q_rets = [0.10, -0.05, 0.08, 0.02]`, $r_f = 0.065$, $P = 4$ $\implies r_{f,q} = 0.015868$, $\bar{e} = 0.021632$, $s_e = 0.067515$, $\text{Sharpe} = \frac{0.021632}{0.067515} \times 2 = 0.641$.
3. **Portfolio Weight Drift & Rebalance Turnover**:
   - End-of-period drifted weight: $w_{i,t^-} = \frac{w_{i,t-1}(1 + r_{i,t-1})}{\sum_j w_{j,t-1}(1 + r_{j,t-1})}$.
   - Initial buy-in ($t=0$): $\text{TO}_0 = \text{TradedNotional}_0 = \sum_i |w_{i,0}| = 1.0$.
   - Subsequent rebalance ($t > 0$): $\text{TradedNotional}_t = \sum_i |w_{i,t} - w_{i,t^-}|$ (buys + sells once each), $\text{TO}_t^{\text{one-way}} = \frac{1}{2}\text{TradedNotional}_t$.
   - Net return: $R_{p,t}^{\text{net}} = \sum_i w_{i,t} r_{i,t} - \text{TradedNotional}_t \cdot \frac{\text{bps}}{10000}$.
   - *Verified live DuckDB impact*: On the 39-quarter `composite_f_score` backtest at `50 bps`, Equal-Weighted average rebalance turnover is `6.13%` (net cumulative return `146.20%` vs gross `153.07%`), whereas Top Tercile (`Tercile_3`) has `58.09%` average turnover (net `62.08%` vs gross `102.67%`).

---

## D. Edge-Case Testing

| Test Case | Controlled Inputs | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| Immediate first-period loss (price & return) | `[100, 80, 90]` & `[-0.20, 0.125]` | `max_drawdown_pct = -20.0%` | `-20.0%` | **PASS** |
| Gain then loss / multiple peaks | `[0.20, -0.25, 0.20]` & `[100, 120, 102, 130, 91, 110]` | `-25.0%` & `-30.0%` | `-25.0%` & `-30.0%` | **PASS** |
| Continuous gains & flat series | `[100, 110, 121, 133.1]` & `[0.0, 0.0, 0.0]` | `0.0%` DD; `None` Sharpe | `0.0%` DD; `None` Sharpe | **PASS** |
| Empty & single observation | `[]` & `[125.0]` / `[-0.15]` | `None` (empty); `-15.0%` DD, `None` vol/Sharpe | Matches expected | **PASS** |
| Missing prices & large negative returns | `[100, NaN, 80, 90]` & `[-0.90, 0.50]` | `-20.0%` DD & `-90.0%` DD | `-20.0%` & `-90.0%` | **PASS** |
| Near-zero float64 compounding volatility | 253 daily prices growing at $1.21^{1/252}-1$ | `vol = 0.0%`, `sharpe = None` | `vol = 0.0%`, `sharpe = None` | **PASS** |
| $R_f >$ portfolio return & NaN/Inf filtering | `[0.01, 0.012, 0.008, 0.01]` ($R_f=8\%$) & `[0.05, NaN, Inf, -0.02, 0.04]` | Negative Sharpe & exact filtered Sharpe | Matches independent ref | **PASS** |
| Missing asset return in weighted portfolio | `w={A:0.2,B:0.3,C:0.5}`, `r={A:0.1,B:NaN,C:0.04}` | `None` (no silent `0.0` fill); renormalized if enabled | `None` / `0.057143` | **PASS** |
| Missing trading day in EW market overview | 2 banks, no stock prices on `2024-01-03` | `ew_bank_daily_pct = None` (not `0.0`) | `None` | **PASS** |
| Weight drift & 100% swap turnover | `w0=[0.5,0.5]`, `r=[0.2,0.0]`; swap `[1,0]->[0,1]` | Rebalance TO `1/22`; swap TO `1.0`, notional `2.0` | Matches expected | **PASS** |
| Stale price beyond `max_lag_days=10` | `as_of=2023-03-31`, first price `2023-09-29` | `None` across 3M/6M/12M | `None` | **PASS** |
| Zero / non-positive price in `ReturnCalculator` | `p0 = 0.0` on `2023-03-31` | `None` | `None` | **PASS** |

---

## E. Modified and Created Files

1. **Created**: [app/portfolio/analytics.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/analytics.py) — Shared weight normalization, weighted return, weight drift, turnover, max drawdown, Sharpe/volatility, and price metrics module.
2. **Modified**: [app/api/services.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/services.py) — Delegated `_compute_price_metrics` and `_compute_return_series_metrics` to `analytics.py`, removed silent missing-day `0.0` return fill in `get_market_overview`, and implemented drifted-weight turnover transaction costs in `compute_portfolio_analysis`.
3. **Modified**: [app/portfolio/sorting.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/sorting.py) — Added `cost_mode` (`"cohort_roundtrip"` / `"rebalance_turnover"`), explicit `None` Sharpe/t-stat handling on zero-variance/single-period series, eliminating SciPy precision warnings.
4. **Modified**: [app/returns/calculator.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/returns/calculator.py) — Enforced `max_lag_days: int = 10`, non-positive/non-finite price rejection, and `dt_end > dt_start`.
5. **Modified**: [frontend/src/types.ts](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/types.ts) & [frontend/src/pages/PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx) — Null-safe rendering for `Std_Dev` and `Sharpe_Ratio` in the 12M sort summary table.
6. **Created**: [tests/unit/test_phase4_1_financial_math.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/tests/unit/test_phase4_1_financial_math.py) — 12 independent mathematical unit tests.
7. **Created**: [documentation/PHASE4_1_MATHEMATICAL_REMEDIATION_REPORT.md](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/PHASE4_1_MATHEMATICAL_REMEDIATION_REPORT.md) — This remediation report.

---

## F. Regression Testing

- **`python -m pytest tests/unit/test_phase4_1_financial_math.py -v`**: **12 passed, 0 warnings** (`95.68s`).
- **`python -m pytest -v` (Full Suite)**: **43 passed, 0 warnings** (`79.58s`) — all 31 existing unit, temporal, and API/DuckDB integration tests plus all 12 new Phase 4.1 tests pass cleanly.
- **`npm.cmd run build` (`tsc && vite build`)**: **Passed** (exit code 0, verified after TypeScript/TSX updates).
- **Live API Contract Check (`TestClient`)**: `/market/overview` and `/portfolio/analysis` (`0 bps` and `50 bps`) return strict RFC-8259 JSON with expected keys plus additive `avg_rebalance_turnover_pct` and `ew_turnover_pct`/`t3_turnover_pct`.

---

## G. Data Protection Verification

SHA-256 checksums of all protected files in `data/processed/`, `data/metadata/`, `fundamentals/`, and `provenance/` were verified before and after remediation with **100% byte-for-byte identity**:

- `research_bank.duckdb` (`8,663,040` bytes): `D4D3CC90EF0E7EEAC2E12F8E6C8F9FDE0B556C146A5FAB67BF39BDAAF907D139` — UNCHANGED
- `research_bank_genuine.duckdb` (`27,275,264` bytes): `BB2DC909876BA1B71B84C358C8ED6A06B99851E164B688F9824DE1A88B1A39C8` — UNCHANGED
- `research_observations.parquet` (`143,097` bytes): `BA9F9C32CFBC90D78AF988C21F48FE701E4BC233D1983A0877FE233866A3EF58` — UNCHANGED
- `provenance_registry.json`, `provenance_registry_genuine.json`, `fundamentals/*.csv`, `provenance/*` — ALL UNCHANGED

---

## H. Remaining Issues (Deferred to Later Phases)

1. **Econometric Engine Divergence**: `linearmodels` is not installed in the active environment; default `/econometrics/regression` (`results.json`) differs from live `statsmodels` LSDV fallback.
2. **`POST /predict` Methodology**: Applies Two-Way FE slopes without fixed effects/intercept, invalid SE formula, hardcoded means, and 5-vs-6 factor mismatch.
3. **Pipeline Imputation & Valuation Ratios**: Fixture `research_observations` still holds legacy `pb_ratio`/`pe_ratio` placeholders (`bvps * 0.15`, `eps * 1.2`), `strict_missing=False` median-imputed `composite_f_score`, and misaligned `Q1_FY2015` fixture labels (databases intentionally untouched in Phase 4.1).
4. **Overlapping 12M Return Inference**: `PortfolioSortingEngine` t-test on overlapping quarterly 12M returns lacks Newey-West/HAC SEs.
5. **UI / Feature Scope**: Static VIF & Subperiod tables on `StatisticalResearchPage`, `OverviewPage` date-range omission, Screener search/pagination, custom portfolio weight UI, Sortino ratio, configurable strategy builder, genuine DB integration, and live Chrome browser DOM testing.
