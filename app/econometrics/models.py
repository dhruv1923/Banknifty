import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional
import statsmodels.api as sm
from app.core.logging import logger
from app.core.exceptions import EconometricError

try:
    from linearmodels.panel import PanelOLS
    _HAS_LINEARMODELS = True
except ImportError:
    PanelOLS = None
    _HAS_LINEARMODELS = False


class PanelEconometricEngine:
    """Estimates panel regressions (Pooled OLS, Bank FE, Time FE, Two-Way FE) with robust SEs."""

    def fit_model(
        self,
        panel_df: pd.DataFrame,
        dependent_var: str,
        predictors: List[str],
        model_type: str = "twoway_fe",
        cov_type: str = "clustered"
    ) -> Dict[str, Any]:
        """
        Estimates specified panel regression model.
        model_type options: 'pooled_ols', 'bank_fe', 'time_fe', 'twoway_fe'
        cov_type options: 'clustered' (by Bank entity), 'robust' (HC3), 'unadjusted'
        """
        df = panel_df.copy()

        required_cols = [dependent_var] + predictors + ['symbol', 'as_of_date']
        df = df.dropna(subset=required_cols)

        if df.empty or len(df) < 10:
            raise EconometricError(f"Insufficient observations ({len(df)}) for panel estimation.")

        df['as_of_date'] = pd.to_datetime(df['as_of_date'])
        entity_effects = model_type in ["bank_fe", "twoway_fe"]
        time_effects = model_type in ["time_fe", "twoway_fe"]

        if _HAS_LINEARMODELS:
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
        panel = df.set_index(['symbol', 'as_of_date'])
        y = panel[dependent_var]
        X = panel[predictors]
        X = sm.add_constant(X) if model_type == "pooled_ols" else X

        try:
            mod = PanelOLS(
                dependent=y,
                exog=X,
                entity_effects=entity_effects,
                time_effects=time_effects,
                drop_absorbed=True
            )
            if cov_type == "clustered":
                res = mod.fit(cov_type='clustered', cluster_entity=True)
            elif cov_type == "robust":
                res = mod.fit(cov_type='robust')
            else:
                res = mod.fit(cov_type='unadjusted')

            coef_df = pd.DataFrame({
                "variable": res.params.index,
                "coefficient": res.params.values.round(6),
                "std_err": res.std_errors.values.round(6),
                "t_stat": res.tstats.values.round(4),
                "p_value": res.pvalues.values.round(6),
                "ci_lower": res.conf_int().iloc[:, 0].values.round(6),
                "ci_upper": res.conf_int().iloc[:, 1].values.round(6)
            })

            results_dict = {
                "model_type": model_type,
                "dependent_variable": dependent_var,
                "cov_type": cov_type,
                "nobs": int(res.nobs),
                "num_entities": int(res.entity_info.total),
                "r_squared": float(np.round(res.rsquared, 4)),
                "r_squared_between": float(np.round(res.rsquared_between, 4)) if hasattr(res, 'rsquared_between') else None,
                "f_statistic": float(np.round(res.f_statistic.stat, 4)) if hasattr(res, 'f_statistic') else None,
                "f_pvalue": float(np.round(res.f_statistic.pval, 6)) if hasattr(res, 'f_statistic') else None,
                "coefficients": coef_df.to_dict(orient="records")
            }
            logger.info(f"Model {model_type} estimated via PanelOLS (N={res.nobs}, R2={res.rsquared:.4f})")
            return results_dict
        except Exception as e:
            logger.error(f"Panel econometric estimation failed: {str(e)}")
            raise EconometricError(f"Failed to fit model {model_type}: {str(e)}")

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
        """Exact LSDV (Least Squares Dummy Variables) estimation via statsmodels when linearmodels is unavailable."""
        try:
            y = df[dependent_var].astype(float)
            design_parts = [df[predictors].astype(float)]
            dummy_cols: List[str] = []

            if entity_effects:
                ent_d = pd.get_dummies(df['symbol'], prefix='fe_ent', drop_first=True, dtype=float)
                dummy_cols.extend(ent_d.columns.tolist())
                design_parts.append(ent_d)

            if time_effects:
                time_d = pd.get_dummies(df['as_of_date'].dt.strftime('%Y-%m-%d'), prefix='fe_time', drop_first=True, dtype=float)
                dummy_cols.extend(time_d.columns.tolist())
                design_parts.append(time_d)

            X_full = sm.add_constant(pd.concat(design_parts, axis=1), has_constant='add')
            ols_mod = sm.OLS(y, X_full)

            if cov_type == "clustered":
                res = ols_mod.fit(cov_type='cluster', cov_kwds={'groups': df['symbol']})
            elif cov_type == "robust":
                res = ols_mod.fit(cov_type='HC3')
            else:
                res = ols_mod.fit()

            # Compute within-R2 when fixed effects are active (Frisch-Waugh-Lovell projection)
            if entity_effects or time_effects:
                fe_only = sm.add_constant(pd.concat(design_parts[1:], axis=1), has_constant='add')
                y_resid = sm.OLS(y, fe_only).fit().resid
                ss_tot_within = float(np.sum(y_resid ** 2))
                ss_res = float(np.sum(res.resid ** 2))
                r_squared_within = 1.0 - (ss_res / ss_tot_within) if ss_tot_within > 0 else 0.0
            else:
                r_squared_within = float(res.rsquared)

            # Between R2 (entity means)
            ent_means = df.groupby('symbol')[predictors + [dependent_var]].mean()
            y_hat_ent = sum(res.params[p] * ent_means[p] for p in predictors if p in res.params.index)
            if len(ent_means) > 2 and ent_means[dependent_var].std() > 0 and y_hat_ent.std() > 0:
                corr_b = float(np.corrcoef(ent_means[dependent_var], y_hat_ent)[0, 1])
                r_sq_between = round(corr_b ** 2, 4)
            else:
                r_sq_between = None

            # Joint Wald / F-test on the substantive predictors only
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

            f_stat_val = None
            f_pval_val = None
            try:
                pred_only = [p for p in predictors if p in res.params.index]
                if pred_only:
                    R = np.zeros((len(pred_only), len(res.params)))
                    for i, p in enumerate(pred_only):
                        R[i, res.params.index.get_loc(p)] = 1.0
                    ft = res.f_test(R)
                    f_stat_val = float(np.round(np.asarray(ft.fvalue).item(), 4))
                    f_pval_val = float(np.round(np.asarray(ft.pvalue).item(), 6))
            except Exception:
                f_stat_val = float(np.round(res.fvalue, 4)) if res.fvalue is not None else None
                f_pval_val = float(np.round(res.f_pvalue, 6)) if res.f_pvalue is not None else None

            logger.info(f"Model {model_type} estimated via statsmodels OLS fallback (N={int(res.nobs)}, R2={r_squared_within:.4f})")
            return {
                "model_type": model_type,
                "dependent_variable": dependent_var,
                "cov_type": cov_type,
                "nobs": int(res.nobs),
                "num_entities": int(df['symbol'].nunique()),
                "r_squared": float(np.round(r_squared_within, 4)),
                "r_squared_between": r_sq_between,
                "f_statistic": f_stat_val,
                "f_pvalue": f_pval_val,
                "coefficients": coef_records,
            }
        except Exception as e:
            logger.error(f"Statsmodels panel estimation failed: {str(e)}")
            raise EconometricError(f"Failed to fit model {model_type}: {str(e)}")
