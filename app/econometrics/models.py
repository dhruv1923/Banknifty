import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm

from app.core.exceptions import EconometricError
from app.core.logging import logger

try:
    from linearmodels.panel import PanelOLS
    _HAS_LINEARMODELS = True
except ImportError:
    PanelOLS = None
    _HAS_LINEARMODELS = False

ALLOWED_MODEL_TYPES = {"pooled_ols", "bank_fe", "time_fe", "twoway_fe"}
ALLOWED_COV_TYPES = {"clustered", "robust", "unadjusted"}
_STD_EPS = 1e-12


def _cov_label(cov_type: str, engine: str) -> str:
    if cov_type == "clustered":
        return "bank_clustered"
    if cov_type == "robust":
        return "HC3" if engine == "statsmodels_lsdv" else "HC1_white"
    return "classical_ols"


def _validate_finite_regression_outputs(
    coef_records: List[Dict[str, Any]],
    r_squared: float,
    f_stat: Optional[float],
    f_pval: Optional[float],
) -> None:
    if not math.isfinite(r_squared):
        raise EconometricError("Estimated R-squared is non-finite.")
    if f_stat is not None and not math.isfinite(f_stat):
        raise EconometricError("Estimated F-statistic is non-finite.")
    if f_pval is not None and (not math.isfinite(f_pval) or f_pval < 0.0 or f_pval > 1.0):
        raise EconometricError(f"Estimated F p-value ({f_pval}) is invalid.")
    for c in coef_records:
        for k in ("coefficient", "std_err", "t_stat", "p_value", "ci_lower", "ci_upper"):
            v = c.get(k)
            if v is None or not math.isfinite(float(v)):
                raise EconometricError(f"Non-finite '{k}' encountered for predictor '{c.get('variable')}'.")
        if c["std_err"] <= 0.0:
            raise EconometricError(f"Non-positive standard error encountered for predictor '{c.get('variable')}'.")
        if c["p_value"] < 0.0 or c["p_value"] > 1.0:
            raise EconometricError(f"Invalid p-value ({c['p_value']}) for predictor '{c.get('variable')}'.")


class PanelEconometricEngine:
    """Estimates panel regressions (Pooled OLS, Bank FE, Time FE, Two-Way FE) with robust SEs."""

    @staticmethod
    def available_engine() -> str:
        return "linearmodels_panel_ols" if _HAS_LINEARMODELS else "statsmodels_lsdv"

    def _prepare_panel_data(
        self,
        panel_df: pd.DataFrame,
        dependent_var: str,
        predictors: List[str],
        model_type: str,
        cov_type: str,
    ) -> pd.DataFrame:
        if model_type not in ALLOWED_MODEL_TYPES:
            raise EconometricError(f"Unsupported model_type '{model_type}'. Allowed: {sorted(ALLOWED_MODEL_TYPES)}.")
        if cov_type not in ALLOWED_COV_TYPES:
            raise EconometricError(f"Unsupported cov_type '{cov_type}'. Allowed: {sorted(ALLOWED_COV_TYPES)}.")
        if not predictors:
            raise EconometricError("At least one predictor is required.")

        required_cols = [dependent_var] + list(predictors) + ["symbol", "as_of_date"]
        missing_cols = [c for c in required_cols if c not in panel_df.columns]
        if missing_cols:
            raise EconometricError(f"Missing required column(s): {missing_cols}.")

        df = panel_df[required_cols].copy()
        for col in [dependent_var] + list(predictors):
            df[col] = pd.to_numeric(df[col], errors="coerce").replace([np.inf, -np.inf], np.nan)
        df = df.dropna(subset=required_cols)

        if df.empty or len(df) < 10:
            raise EconometricError(f"Insufficient observations ({len(df)}) for panel estimation (minimum 10 required).")

        df["as_of_date"] = pd.to_datetime(df["as_of_date"])

        if float(df[dependent_var].std(ddof=1)) <= _STD_EPS:
            raise EconometricError(f"Dependent variable '{dependent_var}' has zero variance.")

        for p in predictors:
            if float(df[p].std(ddof=1)) <= _STD_EPS:
                raise EconometricError(f"Predictor '{p}' has zero variance (constant) in the selected sample.")

        num_entities = int(df["symbol"].nunique())
        if cov_type == "clustered" and num_entities < 2:
            raise EconometricError("Bank-clustered standard errors require at least 2 distinct entities.")

        return df

    def fit_model(
        self,
        panel_df: pd.DataFrame,
        dependent_var: str,
        predictors: List[str],
        model_type: str = "twoway_fe",
        cov_type: str = "clustered",
        use_linearmodels: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Estimates specified panel regression model.
        model_type options: 'pooled_ols', 'bank_fe', 'time_fe', 'twoway_fe'
        cov_type options: 'clustered' (by Bank entity), 'robust' (HC3 in statsmodels), 'unadjusted'
        """
        df = self._prepare_panel_data(panel_df, dependent_var, predictors, model_type, cov_type)
        entity_effects = model_type in ["bank_fe", "twoway_fe"]
        time_effects = model_type in ["time_fe", "twoway_fe"]

        should_use_lm = _HAS_LINEARMODELS if use_linearmodels is None else (use_linearmodels and _HAS_LINEARMODELS)
        if should_use_lm:
            return self._fit_with_linearmodels(df, dependent_var, predictors, model_type, cov_type, entity_effects, time_effects)
        return self._fit_with_statsmodels(df, dependent_var, predictors, model_type, cov_type, entity_effects, time_effects)

    def _fit_with_linearmodels(
        self,
        df: pd.DataFrame,
        dependent_var: str,
        predictors: List[str],
        model_type: str,
        cov_type: str,
        entity_effects: bool,
        time_effects: bool,
    ) -> Dict[str, Any]:
        panel = df.set_index(["symbol", "as_of_date"])
        y = panel[dependent_var].astype(float)
        X = panel[predictors].astype(float)
        X = sm.add_constant(X, has_constant="add") if model_type == "pooled_ols" else X

        try:
            mod = PanelOLS(
                dependent=y,
                exog=X,
                entity_effects=entity_effects,
                time_effects=time_effects,
                drop_absorbed=False,
            )
            if cov_type == "clustered":
                res = mod.fit(cov_type="clustered", cluster_entity=True)
            elif cov_type == "robust":
                res = mod.fit(cov_type="robust")
            else:
                res = mod.fit(cov_type="unadjusted")

            if res.df_resid < 2:
                raise EconometricError(f"Insufficient residual degrees of freedom ({res.df_resid}) for estimation.")

            conf = res.conf_int()
            coef_records = []
            for var in res.params.index:
                coef_records.append({
                    "variable": str(var),
                    "coefficient": float(np.round(res.params[var], 6)),
                    "std_err": float(np.round(res.std_errors[var], 6)),
                    "t_stat": float(np.round(res.tstats[var], 4)),
                    "p_value": float(np.round(res.pvalues[var], 6)),
                    "ci_lower": float(np.round(conf.loc[var].iloc[0], 6)),
                    "ci_upper": float(np.round(conf.loc[var].iloc[1], 6)),
                })

            r_sq_within = float(np.round(res.rsquared_within, 4)) if hasattr(res, "rsquared_within") else float(np.round(res.rsquared, 4))
            r_sq_overall = float(np.round(res.rsquared_overall, 4)) if hasattr(res, "rsquared_overall") else float(np.round(res.rsquared, 4))
            r_sq_primary = float(np.round(res.rsquared, 4))

            ent_means = df.groupby("symbol")[predictors + [dependent_var]].mean()
            y_hat_ent = sum(float(res.params[p]) * ent_means[p] for p in predictors if p in res.params.index)
            if len(ent_means) > 2 and ent_means[dependent_var].std() > _STD_EPS and y_hat_ent.std() > _STD_EPS:
                corr_b = float(np.corrcoef(ent_means[dependent_var], y_hat_ent)[0, 1])
                r_sq_between = round(corr_b ** 2, 4)
            else:
                r_sq_between = None

            f_stat = float(np.round(res.f_statistic.stat, 4)) if hasattr(res, "f_statistic") else None
            f_pval = float(np.round(res.f_statistic.pval, 6)) if hasattr(res, "f_statistic") else None
            _validate_finite_regression_outputs(coef_records, r_sq_primary, f_stat, f_pval)

            return {
                "estimable": True,
                "engine": "linearmodels_panel_ols",
                "model_type": model_type,
                "dependent_variable": dependent_var,
                "cov_type": cov_type,
                "se_method": _cov_label(cov_type, "linearmodels_panel_ols"),
                "nobs": int(res.nobs),
                "num_entities": int(res.entity_info.total),
                "df_resid": int(res.df_resid),
                "r_squared": r_sq_primary,
                "r_squared_type": "overall" if model_type == "pooled_ols" else "within",
                "r_squared_within": r_sq_within,
                "r_squared_overall": r_sq_overall,
                "r_squared_between": r_sq_between,
                "adj_r_squared": None,
                "f_statistic": f_stat,
                "f_pvalue": f_pval,
                "coefficients": coef_records,
            }
        except EconometricError:
            raise
        except Exception as e:
            logger.error(f"Panel econometric estimation failed: {str(e)}")
            raise EconometricError(f"Failed to fit model {model_type}: {str(e)}")

    def _build_lsdv_design(
        self,
        df: pd.DataFrame,
        predictors: List[str],
        entity_effects: bool,
        time_effects: bool,
        drop_first: bool = True,
    ) -> Tuple[pd.DataFrame, List[pd.DataFrame]]:
        design_parts: List[pd.DataFrame] = [df[predictors].astype(float)]
        fe_parts: List[pd.DataFrame] = []

        if entity_effects:
            ent_d = pd.get_dummies(df["symbol"], prefix="fe_ent", drop_first=drop_first, dtype=float)
            if not ent_d.empty:
                design_parts.append(ent_d)
                fe_parts.append(ent_d)

        if time_effects:
            time_d = pd.get_dummies(df["as_of_date"].dt.strftime("%Y-%m-%d"), prefix="fe_time", drop_first=drop_first, dtype=float)
            if not time_d.empty:
                design_parts.append(time_d)
                fe_parts.append(time_d)

        if drop_first:
            X_full = sm.add_constant(pd.concat(design_parts, axis=1), has_constant="add")
        else:
            X_full = pd.concat(design_parts, axis=1)
        return X_full, fe_parts

    def _fit_with_statsmodels(
        self,
        df: pd.DataFrame,
        dependent_var: str,
        predictors: List[str],
        model_type: str,
        cov_type: str,
        entity_effects: bool,
        time_effects: bool,
    ) -> Dict[str, Any]:
        """Exact LSDV (Least Squares Dummy Variables) estimation via statsmodels."""
        try:
            y = df[dependent_var].astype(float)
            X_full, fe_parts = self._build_lsdv_design(df, predictors, entity_effects, time_effects, drop_first=True)

            nobs = int(len(df))
            k_cols = int(X_full.shape[1])
            df_resid = nobs - k_cols
            if df_resid < 2:
                raise EconometricError(
                    f"Insufficient residual degrees of freedom (N={nobs}, params={k_cols}, df_resid={df_resid})."
                )

            # Check full column rank on standardized matrix to detect collinear/absorbed regressors
            X_vals = X_full.to_numpy(dtype=float)
            col_norms = np.linalg.norm(X_vals, axis=0)
            col_norms = np.where(col_norms > _STD_EPS, col_norms, 1.0)
            rank = int(np.linalg.matrix_rank(X_vals / col_norms))
            if rank < k_cols:
                raise EconometricError(
                    f"Singular or collinear design matrix for {model_type} (rank={rank} < {k_cols} columns). "
                    "Remove collinear or fixed-effect-absorbed predictors."
                )

            ols_mod = sm.OLS(y, X_full)
            if cov_type == "clustered":
                res = ols_mod.fit(cov_type="cluster", cov_kwds={"groups": df["symbol"]})
            elif cov_type == "robust":
                res = ols_mod.fit(cov_type="HC3")
            else:
                res = ols_mod.fit()

            # Compute Within-R2 (Frisch-Waugh-Lovell) and Overall-R2 explicitly
            ss_res = float(np.sum(res.resid ** 2))
            ss_tot_overall = float(np.sum((y - y.mean()) ** 2))
            r_squared_overall = 1.0 - (ss_res / ss_tot_overall) if ss_tot_overall > 0 else 0.0

            if entity_effects or time_effects:
                fe_only = sm.add_constant(pd.concat(fe_parts, axis=1), has_constant="add") if fe_parts else sm.add_constant(pd.DataFrame(index=df.index))
                y_resid = sm.OLS(y, fe_only).fit().resid
                ss_tot_within = float(np.sum(y_resid ** 2))
                r_squared_within = 1.0 - (ss_res / ss_tot_within) if ss_tot_within > 0 else 0.0
                r_sq_primary = r_squared_within
                r_sq_type = "within"
            else:
                r_squared_within = r_squared_overall
                r_sq_primary = float(res.rsquared)
                r_sq_type = "overall"

            # Between R2 (squared correlation of entity means)
            ent_means = df.groupby("symbol")[predictors + [dependent_var]].mean()
            y_hat_ent = sum(float(res.params[p]) * ent_means[p] for p in predictors if p in res.params.index)
            if len(ent_means) > 2 and ent_means[dependent_var].std() > _STD_EPS and y_hat_ent.std() > _STD_EPS:
                corr_b = float(np.corrcoef(ent_means[dependent_var], y_hat_ent)[0, 1])
                r_sq_between = round(corr_b ** 2, 4)
            else:
                r_sq_between = None

            keep_vars = list(predictors) if model_type != "pooled_ols" else ["const"] + list(predictors)
            keep_vars = [v for v in keep_vars if v in res.params.index]

            conf = res.conf_int()
            coef_records = []
            for v in keep_vars:
                coef_records.append({
                    "variable": v,
                    "coefficient": float(np.round(res.params[v], 6)),
                    "std_err": float(np.round(res.bse[v], 6)),
                    "t_stat": float(np.round(res.tvalues[v], 4)),
                    "p_value": float(np.round(res.pvalues[v], 6)),
                    "ci_lower": float(np.round(conf.loc[v, 0], 6)),
                    "ci_upper": float(np.round(conf.loc[v, 1], 6)),
                })

            f_stat_val: Optional[float] = None
            f_pval_val: Optional[float] = None
            pred_only = [p for p in predictors if p in res.params.index]
            if pred_only:
                R = np.zeros((len(pred_only), len(res.params)))
                for i, p in enumerate(pred_only):
                    R[i, res.params.index.get_loc(p)] = 1.0
                ft = res.f_test(R)
                f_stat_val = float(np.round(np.asarray(ft.fvalue).item(), 4))
                f_pval_val = float(np.round(np.asarray(ft.pvalue).item(), 6))

            _validate_finite_regression_outputs(coef_records, r_sq_primary, f_stat_val, f_pval_val)

            logger.info(f"Model {model_type} estimated via statsmodels LSDV (N={int(res.nobs)}, {r_sq_type}_R2={r_sq_primary:.4f})")
            return {
                "estimable": True,
                "engine": "statsmodels_lsdv",
                "model_type": model_type,
                "dependent_variable": dependent_var,
                "cov_type": cov_type,
                "se_method": _cov_label(cov_type, "statsmodels_lsdv"),
                "nobs": int(res.nobs),
                "num_entities": int(df["symbol"].nunique()),
                "df_resid": int(res.df_resid),
                "r_squared": float(np.round(r_sq_primary, 4)),
                "r_squared_type": r_sq_type,
                "r_squared_within": float(np.round(r_squared_within, 4)),
                "r_squared_overall": float(np.round(r_squared_overall, 4)),
                "r_squared_between": r_sq_between,
                "adj_r_squared": float(np.round(res.rsquared_adj, 4)),
                "f_statistic": f_stat_val,
                "f_pvalue": f_pval_val,
                "coefficients": coef_records,
            }
        except EconometricError:
            raise
        except Exception as e:
            logger.error(f"Statsmodels panel estimation failed: {str(e)}")
            raise EconometricError(f"Failed to fit model {model_type}: {str(e)}")

    def fit_and_predict(
        self,
        panel_df: pd.DataFrame,
        dependent_var: str,
        predictors: List[str],
        input_values: Dict[str, float],
        symbol: Optional[str] = None,
        as_of_date: Optional[str] = None,
        model_type: str = "bank_fe",
        cov_type: str = "clustered",
    ) -> Dict[str, Any]:
        """
        Estimates the specified linear panel model via OLS/LSDV and produces a statistically valid
        prediction with exact conditional-mean confidence interval (z^T V z) and future-observation
        prediction interval (z^T V z + sigma^2), strictly rejecting unidentifiable fixed effects.
        """
        df = self._prepare_panel_data(panel_df, dependent_var, predictors, model_type, cov_type)
        entity_effects = model_type in ["bank_fe", "twoway_fe"]
        time_effects = model_type in ["time_fe", "twoway_fe"]

        known_symbols = set(df["symbol"].astype(str).unique())
        known_dates = set(df["as_of_date"].dt.strftime("%Y-%m-%d").unique())

        if entity_effects and (not symbol or symbol not in known_symbols):
            return {
                "prediction_available": False,
                "prediction_type": "unsupported_unseen_entity",
                "unavailable_reason": (
                    f"Cannot compute a '{model_type}' prediction for '{symbol}' because its bank fixed effect "
                    "(alpha_i) was not estimated in the training panel. Use model_type='pooled_ols' with complete inputs."
                ),
            }

        target_dt_str: Optional[str] = None
        if time_effects:
            if not as_of_date:
                return {
                    "prediction_available": False,
                    "prediction_type": "unsupported_future_time_effect",
                    "unavailable_reason": (
                        "Two-way/time fixed effects cannot forecast an unspecified or future period because the "
                        "period time fixed effect (gamma_t) is unidentifiable out-of-sample. Provide an in-sample "
                        "'as_of_date' for an in-sample fitted value, or use 'bank_fe' / 'pooled_ols'."
                    ),
                }
            try:
                target_dt_str = pd.to_datetime(as_of_date).strftime("%Y-%m-%d")
            except Exception:
                return {
                    "prediction_available": False,
                    "prediction_type": "invalid_date",
                    "unavailable_reason": f"Invalid as_of_date '{as_of_date}'. Expected YYYY-MM-DD.",
                }
            if target_dt_str not in known_dates:
                return {
                    "prediction_available": False,
                    "prediction_type": "unsupported_future_time_effect",
                    "unavailable_reason": (
                        f"Time fixed effect for '{target_dt_str}' cannot be estimated because that period is not "
                        "present in the training panel. Use model_type='bank_fe' (known bank) or 'pooled_ols'."
                    ),
                }

        for p in predictors:
            val = input_values.get(p)
            if val is None or not math.isfinite(float(val)):
                return {
                    "prediction_available": False,
                    "prediction_type": "missing_predictors",
                    "unavailable_reason": f"Predictor '{p}' is missing or non-finite; cannot fabricate inputs.",
                }

        y = df[dependent_var].astype(float)
        X_full, _ = self._build_lsdv_design(df, predictors, entity_effects, time_effects, drop_first=True)

        nobs = int(len(df))
        k_cols = int(X_full.shape[1])
        df_resid = nobs - k_cols
        if df_resid < 2:
            raise EconometricError(f"Insufficient residual degrees of freedom (df_resid={df_resid}).")

        X_vals = X_full.to_numpy(dtype=float)
        col_norms = np.linalg.norm(X_vals, axis=0)
        col_norms = np.where(col_norms > _STD_EPS, col_norms, 1.0)
        if int(np.linalg.matrix_rank(X_vals / col_norms)) < k_cols:
            raise EconometricError(f"Singular or collinear design matrix for '{model_type}'.")

        ols_mod = sm.OLS(y, X_full)
        if cov_type == "clustered":
            res = ols_mod.fit(cov_type="cluster", cov_kwds={"groups": df["symbol"]})
        elif cov_type == "robust":
            res = ols_mod.fit(cov_type="HC3")
        else:
            res = ols_mod.fit()

        # Construct exact aligned design vector z_new in X_full column order
        z = pd.Series(0.0, index=X_full.columns, dtype=float)
        if "const" in z.index:
            z["const"] = 1.0
        for p in predictors:
            z[p] = float(input_values[p])
        if entity_effects and symbol:
            ent_col = f"fe_ent_{symbol}"
            if ent_col in z.index:
                z[ent_col] = 1.0
        if time_effects and target_dt_str:
            time_col = f"fe_time_{target_dt_str}"
            if time_col in z.index:
                z[time_col] = 1.0

        z_vec = z.to_numpy(dtype=float)
        beta_vec = res.params.to_numpy(dtype=float)
        cov_mat = res.cov_params().to_numpy(dtype=float)

        y_hat = float(z_vec @ beta_vec)
        var_mean = float(z_vec @ cov_mat @ z_vec)
        sigma2 = float(np.sum(res.resid ** 2) / df_resid)
        var_pred = var_mean + sigma2

        if not (math.isfinite(y_hat) and math.isfinite(var_mean) and var_mean >= 0.0 and math.isfinite(var_pred) and var_pred >= 0.0):
            raise EconometricError("Prediction variance or point estimate is non-finite or negative.")

        se_mean = math.sqrt(var_mean)
        se_pred = math.sqrt(var_pred)

        # Use cluster-adjusted degrees of freedom (G - 1) when clustered, else df_resid
        ci_df = int(df["symbol"].nunique() - 1) if cov_type == "clustered" else int(df_resid)
        ci_df = max(ci_df, 1)
        t_crit = float(stats.t.ppf(0.975, df=ci_df))

        ci_lower = y_hat - t_crit * se_mean
        ci_upper = y_hat + t_crit * se_mean
        pi_lower = y_hat - t_crit * se_pred
        pi_upper = y_hat + t_crit * se_pred

        if model_type == "twoway_fe":
            pred_type = "in_sample_fitted_twoway_fe"
        elif model_type == "bank_fe":
            pred_type = "bank_fe_conditional_mean"
        elif symbol and symbol in known_symbols:
            pred_type = "pooled_ols_conditional_mean"
        else:
            pred_type = "pooled_ols_out_of_sample_mean"

        # Decompose contributions including intercept / bank FE / time FE
        intercept_contrib = float(res.params["const"]) if "const" in res.params.index else 0.0
        entity_fe_contrib = float(res.params[f"fe_ent_{symbol}"]) if (entity_effects and symbol and f"fe_ent_{symbol}" in res.params.index) else 0.0
        time_fe_contrib = float(res.params[f"fe_time_{target_dt_str}"]) if (time_effects and target_dt_str and f"fe_time_{target_dt_str}" in res.params.index) else 0.0

        summary = self._fit_with_statsmodels(df, dependent_var, predictors, model_type, cov_type, entity_effects, time_effects)

        return {
            "prediction_available": True,
            "prediction_type": pred_type,
            "predicted_value": y_hat,
            "mean_se": se_mean,
            "prediction_se": se_pred,
            "t_critical": t_crit,
            "ci_df": ci_df,
            "confidence_interval": (ci_lower, ci_upper),
            "prediction_interval": (pi_lower, pi_upper),
            "intercept_and_fe_contribution": intercept_contrib + entity_fe_contrib + time_fe_contrib,
            "entity_fixed_effect": (intercept_contrib + entity_fe_contrib) if entity_effects else None,
            "time_fixed_effect": time_fe_contrib if time_effects else None,
            "model_summary": summary,
        }
