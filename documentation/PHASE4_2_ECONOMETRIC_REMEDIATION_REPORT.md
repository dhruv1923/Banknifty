# BANKQUANT — Phase 4.2 Econometric Correctness and Statistical Methodology Remediation Report

**Remediation Date:** 2026-12-08  
**Target Workspace:** `C:\Users\Dell\OneDrive\Desktop\MINOR PROJECT\MINOR PROJECT`  
**Reference Audit:** [PHASE4_FUNCTIONAL_AUDIT_REPORT.md](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/PHASE4_FUNCTIONAL_AUDIT_REPORT.md)

---

## 1. Executive Summary & Remediation Status

Phase 4.2 remediated the core econometric and statistical inference defects identified in the Phase 4 functional audit while strictly preserving all DuckDB databases, Parquet files, CSV datasets, and provenance manifests:

| Task | Scope | Status |
| :--- | :--- | :--- |
| **Task A** | Regression engine consistency, rank/singularity/DOF guards, explicit engine & R² labeling | **Fixed** |
| **Task B** | `POST /predict` fixed-effects & OLS methodology, conditional-mean CI vs. prediction interval PI, 6-factor z-scores | **Fixed** |
| **Task C** | HAC / Newey-West inference for overlapping 12M/6M portfolio returns in `PortfolioSortingEngine` | **Fixed** |
| **Task D** | Finite, range, DOF, and non-fabricated statistical output validation | **Fixed** |
| **Task E** | Frontend TypeScript types & UI labels (`StatisticalResearchPage`, `PortfolioAnalysisPage`, `OverviewPage`) | **Fixed (Build Verified; Live Browser DOM Not Tested)** |
| **Out of Scope** | Static `/statistics/vif` & `/econometrics/robustness`, `/statistics/descriptive`, `results.json` regeneration, Screener, Strategy Builder, Genuine DB | **Not Fixed (Deferred per Section 10)** |

---

## 2. Original Issues & Root Causes

1. **Precomputed vs. Live Regression Mismatch (`app/api/main.py`, `app/econometrics/models.py`)**:
   - *Root Cause*: `linearmodels` is not installed in the active Python 3.12 environment (`_HAS_LINEARMODELS = False`), forcing all live `/econometrics/regression` queries through the `statsmodels` LSDV fallback, whereas the default no-parameter route served stale `reports/generated/results.json` (previously generated with `linearmodels`). Consequently, default vs. explicit filtered Two-Way FE calls returned different SEs (`0.039647` vs `0.041095`), p-values (`0.002128` vs `0.002841`), FDR q-values (`0.01064` vs `0.014205`), Between $R^2$ (`0.8108` vs `0.0983`), and F-statistics (`4.8401` vs `11.1537`), and lacked `vif` on default calls. Additionally, `_fit_with_statsmodels` lacked rank-deficiency, absorbed-regressor, single-cluster, and `df_resid` checks, and `services.py` returned a fabricated `r_squared: 0.0` on insufficient data and silently fell back on invalid enum values.
2. **Invalid `POST /predict` Methodology (`app/api/main.py`)**:
   - *Root Cause*: `POST /predict` read `twoway_fe` slopes from `results.json`, multiplied un-demeaned raw inputs by $\hat{\beta}_{\text{FE}}$ while omitting entity fixed effects ($\alpha_i$), time fixed effects ($\gamma_t$), and intercept; computed an ad-hoc $\sqrt{\sum (SE_k x_k)^2}$ SE ignoring $\text{Cov}(\hat{\theta})$ and $\hat{\sigma}^2$; used hardcoded fixture sector means (`"roa": 1.3467`, etc.) even for unknown banks; and computed a 5-factor `composite_f_score` inconsistent with the canonical 6-factor score.
3. **IID t-Test on Overlapping 12M Returns (`app/portfolio/sorting.py`)**:
   - *Root Cause*: `PortfolioSortingEngine.run_portfolio_sort` applied `scipy.stats.ttest_1samp` to quarterly-rebalanced 12-month forward excess returns (`excess_12m_return`), treating 36 overlapping windows (9-month overlap, MA(3) serial dependence) as IID observations.

---

## 3. Files Inspected & Modified

### Files Inspected
- [app/api/main.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/main.py)
- [app/api/services.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/services.py)
- [app/econometrics/models.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/econometrics/models.py)
- [app/econometrics/robustness.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/econometrics/robustness.py)
- [app/portfolio/sorting.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/sorting.py)
- [frontend/src/types.ts](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/types.ts)
- [frontend/src/pages/StatisticalResearchPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StatisticalResearchPage.tsx)
- [frontend/src/pages/PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx)
- [frontend/src/pages/OverviewPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/OverviewPage.tsx)

### Files Modified / Created
- Modified: [app/econometrics/models.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/econometrics/models.py) — Explicit `model_type`/`cov_type` validation, zero-variance / single-cluster / `df_resid < 2` / matrix-rank singularity guards, finite output checks, unified `r_squared_type` / `r_squared_within` / `r_squared_overall` / `r_squared_between` / `engine` / `se_method` reporting, and `fit_and_predict(...)`.
- Modified: [app/api/services.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/services.py) — Strict enum validation and `EconometricError` handling (`estimable: False`, `r_squared: None`) in `compute_regression_analysis`; added `predict_bank_return(...)`.
- Modified: [app/api/main.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/api/main.py) — Removed stale `results.json` shortcut on `GET /econometrics/regression` so default and filtered calls execute the identical live pipeline; returned HTTP 422 on invalid specification enums; updated `POST /predict` (`PredictionRequest` with `ConfigDict(protected_namespaces=())`, `model_type`, `as_of_date`, `cov_type`) to delegate to `predict_bank_return(...)`.
- Modified: [app/portfolio/sorting.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/app/portfolio/sorting.py) — Added `infer_holding_months`, `infer_observation_interval_months`, `determine_hac_lags`, and `compute_mean_inference` using Newey-West Bartlett HAC with `use_correction=True` and `use_t=True`.
- Modified: [frontend/src/types.ts](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/types.ts), [StatisticalResearchPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/StatisticalResearchPage.tsx), [PortfolioAnalysisPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/PortfolioAnalysisPage.tsx), [OverviewPage.tsx](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/frontend/src/pages/OverviewPage.tsx) — Dynamic `Overall R-Squared` vs. `Within R-Squared` card label, explicit `se_method` & `engine` display, null-safe `r_squared` guard, and display of HAC inference method in 12M tercile sort summary.
- Created: [tests/unit/test_phase4_2_econometrics.py](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/tests/unit/test_phase4_2_econometrics.py) — 8 comprehensive econometric, prediction, and HAC unit/integration tests.
- Created: [documentation/PHASE4_2_ECONOMETRIC_REMEDIATION_REPORT.md](file:///C:/Users/Dell/OneDrive/Desktop/MINOR%20PROJECT/MINOR%20PROJECT/documentation/PHASE4_2_ECONOMETRIC_REMEDIATION_REPORT.md) — This report.

---

## 4. Methodologies Selected & Rationale

### A. Regression Engine Consistency (`app/econometrics/models.py`, `app/api/main.py`)
- **Canonical Active Engine**: `statsmodels` Least Squares Dummy Variables (`engine = "statsmodels_lsdv"`), since `linearmodels` is absent in the runtime environment. Rather than silently serving stale `results.json` (`linearmodels`) on default calls, `GET /econometrics/regression` now executes `compute_regression_analysis` uniformly for all parameter combinations.
- **Exact Consistency Observed**:
  - `GET /econometrics/regression` and `GET /econometrics/regression?model_type=twoway_fe&dependent_var=excess_12m_return&cov_type=clustered` both return: `engine="statsmodels_lsdv"`, `nobs=424`, `r_squared=0.0614` (`r_squared_type="within"`), `r_squared_between=0.0983`, `f_statistic=11.1537`, `nnpa_ratio` ($\beta=-0.122647, SE=0.041095, t=-2.9845, p=0.002841, q_{\text{FDR}}=0.014205$), plus live `vif`.
- **Singularity & Estimability Guards**: Standardized design matrices check `np.linalg.matrix_rank(X / col_norms) == k_cols` and `df_resid >= 2`, raising `EconometricError` on collinear, FE-absorbed, constant, or under-identified specifications (mapped cleanly to `estimable: False, insufficient_data: True` in the API).

### B. `POST /predict` Methodology & Limitations (`app/econometrics/models.py`, `app/api/services.py`)
- **Distinction of Prediction Types**:
  - **`bank_fe` (Default, `prediction_type="bank_fe_conditional_mean"`)**: Fits $y_{it} = \alpha_i + X_{it}\beta + \varepsilon_{it}$ live on `research_observations` via LSDV. Valid for **known banks** in the training panel (explicitly incorporating $\hat{\alpha}_i$); explicitly returns `prediction_available: False` (`unsupported_unseen_entity`) for unknown banks.
  - **`twoway_fe` (`prediction_type="in_sample_fitted_twoway_fe"`)**: Valid **only** when both `symbol` and an in-sample `as_of_date` exist in the training panel ($\hat{y}_{it} = \hat{\alpha}_i + \hat{\gamma}_t + X_{it}\hat{\beta}$). Omitted or out-of-sample future `as_of_date` explicitly returns `prediction_available: False` (`unsupported_future_time_effect`) because $\gamma_t$ cannot be estimated out-of-sample.
  - **`pooled_ols` (`prediction_type="pooled_ols_conditional_mean"` / `"pooled_ols_out_of_sample_mean"`)**: Supports both known banks and unseen banks when all 5 predictors are supplied; rejects missing predictors without falling back to hardcoded fixture means.
- **Exact Intervals**:
  - **95% Confidence Interval (Conditional Mean)**: $\hat{y} \pm t_{0.975, \text{df}} \cdot \sqrt{z^T \hat{V}_{\theta} z}$
  - **95% Prediction Interval (Future Observation)**: $\hat{y} \pm t_{0.975, \text{df}} \cdot \sqrt{z^T \hat{V}_{\theta} z + \hat{\sigma}^2}$
  - Where $\hat{V}_{\theta}$ uses the selected covariance estimator (`clustered` with $\text{df} = G - 1 = 13$, `HC3` or classical with $\text{df} = \text{df}_{\text{resid}}$).
  - *Verified on live DuckDB (`HDFCBANK.NS`, `roa=1.8, nnpa_ratio=0.4`)*: `predicted_excess_12m_return = -0.198046` (`-19.8%`), `entity_fixed_effect = -0.110571`, `mean_se = 0.043873` (95% CI `[-29.28%, -10.33%]`), `prediction_se = 0.394726` (95% PI `[-105.08%, +65.47%]`), 6-factor `composite_f_score` computed dynamically from live panel statistics.
- **Limitation**: `POST /predict` currently assumes linear additive panel relationships and uses the 5 canonical regression predictors (`roa`, `nim`, `nnpa_ratio`, `crar`, `casa_ratio`); it is not yet wired to a frontend UI page.

### C. HAC / Newey-West Overlapping Return Inference (`app/portfolio/sorting.py`)
- **Overlap & Lag Rationale**: When forward holding horizon is $H$ months and consecutive formation dates are spaced $\Delta m$ months apart, consecutive returns overlap across $L = \max(0, \lceil H / \Delta m \rceil - 1)$ periods (Hansen–Hodrick / Newey–West MA($L$) error structure):
  - `12M` returns sampled quarterly (`3M`): $L = 3$ lags (`Newey-West HAC (lag=3, Bartlett, small-sample)`).
  - `6M` returns sampled quarterly (`3M`): $L = 1$ lag.
  - `3M` returns sampled quarterly (`3M`): $L = 0$ (IID non-overlapping t-test).
  - `12M` returns sampled monthly (`1M`): $L = 11$ lags.
- **Estimator & Small-Sample Guard**: Uses `sm.OLS(s, ones).fit(cov_type="HAC", cov_kwds={"maxlags": L, "use_correction": True}, use_t=True)`. When $L > 0$ and $n < \max(5, L + 2)$ or variance $\le 10^{-10}$, inference explicitly returns `Inference_Available = False`, `T_Statistic = None`, `P_Value = None` instead of falling back to IID.
- **Live DuckDB Result (`Spread_T3_T1`, 36 quarters)**: `Mean_Return = 0.0029`, `Std_Error = 0.051545`, `T_Statistic = 0.0553`, `P_Value = 0.956213` (`Newey-West HAC (lag=3, Bartlett, small-sample)`).

---

## 5. Independent Mathematical Cross-Checks & Test Results

- **`tests/unit/test_phase4_2_econometrics.py`**:
  - Cross-checked `fit_and_predict` (`twoway_fe`, `unadjusted`) against `statsmodels.OLS.get_prediction(...).summary_frame()`: exact agreement to `< 1e-9` (`predicted_value`, `mean_se`) and `< 1e-6` (`mean_ci_lower`, `obs_ci_lower`).
  - Cross-checked `compute_mean_inference` (`hac_lags=3`) on an MA(3) overlapping series against an independent pure-NumPy Bartlett-kernel implementation (`_ref_newey_west_mean`): `std_err` matched within `1e-5`, `t_stat` within `1e-3`, `p_val` within `1e-5`. Confirmed `HAC SE > IID SE` under positive serial correlation and `HAC SE < IID SE` under negative serial correlation.
- **Full Backend Test Suite (`python -m pytest -v`)**:
  - **51 passed, 0 failed, 0 warnings** in `21.87s` (31 existing + 12 Phase 4.1 + 8 Phase 4.2 tests).
- **Frontend Build (`npm.cmd run build` — `tsc && vite build`)**:
  - **Passed** (exit code 0, `2067` modules transformed).
  - *Note*: Live Chrome browser DOM interactions were **Not Tested** in Phase 4.2 (`chrome_devtools` MCP unavailable).

---

## 6. API Contract Changes

- **`GET /econometrics/regression`**:
  - Now returns HTTP `422` (instead of silent fallback) on unsupported `model_type`, `dependent_var`, or `cov_type`.
  - Additive metadata fields: `estimable`, `engine`, `se_method`, `df_resid`, `r_squared_type`, `r_squared_within`, `r_squared_overall`, `adj_r_squared`. On `insufficient_data: True`, `r_squared` is `null` rather than `0.0`.
- **`POST /predict`**:
  - Optional request fields added: `model_type` (default `"bank_fe"`), `as_of_date` (`None`), `cov_type` (default `"clustered"`).
  - Additive response fields: `prediction_available`, `prediction_type`, `unavailable_reason`, `prediction.prediction_interval`, `prediction.mean_se`, `prediction.intercept_and_fe_contribution`, `prediction.entity_fixed_effect`, `prediction.time_fixed_effect`, `composite_f_score_factors`. When unavailable, predicted values and intervals are `null`.
- **`GET /portfolio/analysis` (`tercile_12m_excess_sort`)**:
  - Additive `inference` metadata object and per-summary-row `Std_Error`, `Inference_Available`, `Inference_Method`, `HAC_Lags` fields.

---

## 7. Protected-File SHA-256 Verification

All 13 protected database, Parquet, CSV, and provenance files matched identically before and after Phase 4.2:

| File | Size (bytes) | SHA-256 Hash | Status |
| :--- | ---: | :--- | :--- |
| `data/processed/research_bank.duckdb` | 8,663,040 | `D4D3CC90EF0E7EEAC2E12F8E6C8F9FDE0B556C146A5FAB67BF39BDAAF907D139` | UNCHANGED |
| `data/processed/research_bank_genuine.duckdb` | 27,275,264 | `BB2DC909876BA1B71B84C358C8ED6A06B99851E164B688F9824DE1A88B1A39C8` | UNCHANGED |
| `data/processed/research_observations.parquet` | 143,097 | `BA9F9C32CFBC90D78AF988C21F48FE701E4BC233D1983A0877FE233866A3EF58` | UNCHANGED |
| `data/metadata/provenance_registry.json` | 485 | `1629CC66C26D7471FFDEA064149FDE544D54BB97D4E2788673CEDD33DAA5E42B` | UNCHANGED |
| `data/metadata/provenance_registry_genuine.json` | 6,008 | `444C98E016567DBE0DE38E66251A9A1C89254F02824BD2503462C0D14B628086` | UNCHANGED |
| `fundamentals/bank_fundamentals_annual.csv` | 73,879 | `ADDA88AD85BC571515A1C059AA73B3B61EE3351292A800B1C74DFE3FDDD14727` | UNCHANGED |
| `fundamentals/bank_fundamentals_quarterly.csv` | 668,263 | `F2B405437AF694EFBE5DFAC7DBC6063AB4145A3ED33921450935B44505513CB0` | UNCHANGED |
| `fundamentals/fundamentals_raw_line_items.csv` | 6,360,338 | `DF80D3587D63D7528C53399FE9BBC0F73061B7FF2D16AE57F7011B0F5C1DBCBE` | UNCHANGED |
| `fundamentals/issuer_history.csv` | 9,115 | `5E413CE1DCB9D3492770A6B879D73BC7F9FAFC0C11B084CA8522DEED44AD15EF` | UNCHANGED |
| `fundamentals/nifty_bank_verified_history.csv` | 3,653 | `8C4543F5E059C7F7A96CB482A059D51566696E568D01F035F4CF9E3263E69EEA` | UNCHANGED |
| `fundamentals/universe_classification.csv` | 7,776 | `5E30C73BDC82B6F15F945B98AA8FFFE66D40E477CEA6D7DBEB69762B4463E3B9` | UNCHANGED |
| `provenance/fundamentals_source_manifest.csv` | 565,733 | `287E7B368B86F1A39C57A5D9CC70DC94AF20932F2CA47DFBF97D243F5749440A` | UNCHANGED |
| `provenance/phase3_audit_summary.json` | 27,518 | `A1040ABC98985793C8756E26361CCAA41C524B12E8F343379F10443DC642A0A6` | UNCHANGED |

---

## 8. Remaining Limitations (Deferred to Subsequent Phases)

- `GET /statistics/descriptive`, `GET /statistics/vif`, and `GET /econometrics/robustness` still read static precomputed files (`reports/tables/*.csv`, `reports/generated/results.json`) and ignore dynamic filter parameters.
- Active `research_bank.duckdb` still retains fixture `pb_ratio`/`pe_ratio`/`composite_f_score` artifacts from prior pipeline runs (untouched per data-protection rules).
- `linearmodels` remains absent in the local Python environment (all live models run consistently via `statsmodels_lsdv`).
- Stock Screener search/pagination, custom portfolio weight UI, Sortino ratio, configurable strategy builder, genuine DB integration, and live Chrome DOM testing remain out of scope for Phase 4.2.
