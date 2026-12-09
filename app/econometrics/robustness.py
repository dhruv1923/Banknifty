import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional
from statsmodels.stats.multitest import multipletests
from scipy.stats.mstats import winsorize
from app.core.exceptions import EconometricError
from app.econometrics.models import PanelEconometricEngine


SUBPERIOD_DEFINITIONS = [
    ("Pre_COVID_2016_2019", "Pre-COVID (2016-2019)", None, "2019-12-31"),
    ("COVID_2020_2021", "COVID (2020-2021)", "2020-01-01", "2021-12-31"),
    ("Post_COVID_2022_Present", "Post-COVID (2022+)", "2022-01-01", None),
]


class RobustnessSuite:
    """Executes multi-horizon, subperiod regime, winsorization, and FDR multiple-testing corrections."""

    def apply_fdr_correction(self, p_values: List[float], alpha: float = 0.05) -> Dict[str, Any]:
        """Applies Benjamini-Hochberg False Discovery Rate (FDR) adjustment."""
        if not p_values:
            return {"reject": [], "pvals_corrected": []}

        reject, pvals_corrected, _, _ = multipletests(p_values, alpha=alpha, method="fdr_bh")
        return {
            "reject": [bool(r) for r in reject],
            "pvals_corrected": [float(np.round(p, 6)) for p in pvals_corrected],
        }

    def winsorize_panel(self, df: pd.DataFrame, variables: List[str], limits: tuple = (0.01, 0.01)) -> pd.DataFrame:
        """Winsorizes specified numerical columns at specified percentile limits."""
        win_df = df.copy()
        for var in variables:
            if var in win_df.columns:
                valid_mask = win_df[var].notna()
                if valid_mask.sum() > 10:
                    win_df.loc[valid_mask, var] = winsorize(win_df.loc[valid_mask, var], limits=limits)
        return win_df

    def run_subperiod_analysis(
        self,
        panel_df: pd.DataFrame,
        dependent_var: str,
        predictors: List[str],
        model_type: str = "twoway_fe",
        cov_type: str = "clustered",
        min_obs: int = 10,
    ) -> Dict[str, Any]:
        """Runs panel regressions across Pre-COVID, COVID, and Post-COVID regimes using the selected model spec."""
        df = panel_df.copy()
        if not df.empty and "as_of_date" in df.columns:
            df["as_of_date"] = pd.to_datetime(df["as_of_date"])

        engine = PanelEconometricEngine()
        subperiod_results: Dict[str, Any] = {}

        for r_name, label, r_start, r_end in SUBPERIOD_DEFINITIONS:
            if df.empty or "as_of_date" not in df.columns:
                r_df = df.iloc[0:0]
            else:
                mask = pd.Series(True, index=df.index)
                if r_start is not None:
                    mask &= df["as_of_date"] >= pd.Timestamp(r_start)
                if r_end is not None:
                    mask &= df["as_of_date"] <= pd.Timestamp(r_end)
                r_df = df[mask]

            required_cols = [c for c in ["symbol", "as_of_date", dependent_var] + list(predictors) if c in r_df.columns]
            valid_df = r_df.dropna(subset=required_cols) if not r_df.empty and len(required_cols) == 3 + len(predictors) else r_df.iloc[0:0]
            nobs = int(len(valid_df))
            num_entities = int(valid_df["symbol"].nunique()) if not valid_df.empty else (int(r_df["symbol"].nunique()) if not r_df.empty else 0)
            actual_start = valid_df["as_of_date"].min().strftime("%Y-%m-%d") if not valid_df.empty else (
                r_df["as_of_date"].min().strftime("%Y-%m-%d") if not r_df.empty else r_start
            )
            actual_end = valid_df["as_of_date"].max().strftime("%Y-%m-%d") if not valid_df.empty else (
                r_df["as_of_date"].max().strftime("%Y-%m-%d") if not r_df.empty else r_end
            )

            base_meta: Dict[str, Any] = {
                "regime": r_name,
                "label": label,
                "regime_start": r_start,
                "regime_end": r_end,
                "start_date": actual_start,
                "end_date": actual_end,
                "model_type": model_type,
                "dependent_variable": dependent_var,
                "cov_type": cov_type,
                "total_rows": int(len(r_df)),
                "nobs": nobs,
                "num_entities": num_entities,
            }

            if r_df.empty:
                subperiod_results[r_name] = {
                    **base_meta,
                    "estimable": False,
                    "status": "No observations in date filter",
                    "r_squared": None,
                    "f_statistic": None,
                    "f_pvalue": None,
                    "coefficients": [],
                    "error": "No observations fall within this regime for the selected filters.",
                }
                continue

            if nobs < min_obs:
                subperiod_results[r_name] = {
                    **base_meta,
                    "estimable": False,
                    "status": f"Insufficient observations (n={nobs})",
                    "r_squared": None,
                    "f_statistic": None,
                    "f_pvalue": None,
                    "coefficients": [],
                    "error": f"Only {nobs} complete observations available in {label} (minimum {min_obs} required).",
                }
                continue

            try:
                res = engine.fit_model(
                    r_df,
                    dependent_var,
                    predictors,
                    model_type=model_type,
                    cov_type=cov_type,
                )
                coefs = res.get("coefficients", [])
                pred_coefs = [c for c in coefs if c.get("variable") != "const"]
                if pred_coefs:
                    fdr = self.apply_fdr_correction([c["p_value"] for c in pred_coefs])
                    for c, q, rej in zip(pred_coefs, fdr["pvals_corrected"], fdr["reject"]):
                        c["fdr_q_value"] = q
                        c["fdr_significant"] = rej

                subperiod_results[r_name] = {
                    **base_meta,
                    **res,
                    "estimable": True,
                    "status": "Estimated",
                }
            except (EconometricError, ValueError) as e:
                subperiod_results[r_name] = {
                    **base_meta,
                    "estimable": False,
                    "status": "Not estimable",
                    "r_squared": None,
                    "f_statistic": None,
                    "f_pvalue": None,
                    "coefficients": [],
                    "error": str(e),
                }
            except Exception as e:
                subperiod_results[r_name] = {
                    **base_meta,
                    "estimable": False,
                    "status": "Estimation failed",
                    "r_squared": None,
                    "f_statistic": None,
                    "f_pvalue": None,
                    "coefficients": [],
                    "error": str(e),
                }

        return subperiod_results
