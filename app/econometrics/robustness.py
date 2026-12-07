import pandas as pd
import numpy as np
from typing import Dict, List, Any
from statsmodels.stats.multitest import multipletests
from scipy.stats.mstats import winsorize
from app.econometrics.models import PanelEconometricEngine
from app.core.logging import logger

class RobustnessSuite:
    """Executes multi-horizon, subperiod regime, winsorization, and FDR multiple-testing corrections."""

    def apply_fdr_correction(self, p_values: List[float], alpha: float = 0.05) -> Dict[str, Any]:
        """Applies Benjamini-Hochberg False Discovery Rate (FDR) adjustment."""
        if not p_values:
            return {"reject": [], "pvals_corrected": []}
            
        reject, pvals_corrected, _, _ = multipletests(p_values, alpha=alpha, method='fdr_bh')
        return {
            "reject": [bool(r) for r in reject],
            "pvals_corrected": [float(np.round(p, 6)) for p in pvals_corrected]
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
        predictors: List[str]
    ) -> Dict[str, Any]:
        """Runs panel regressions across Pre-COVID, COVID, and Post-COVID regimes."""
        df = panel_df.copy()
        df['as_of_date'] = pd.to_datetime(df['as_of_date'])

        regimes = {
            "Pre_COVID_2016_2019": df[df['as_of_date'] < "2020-01-01"],
            "COVID_2020_2021": df[(df['as_of_date'] >= "2020-01-01") & (df['as_of_date'] < "2022-01-01")],
            "Post_COVID_2022_Present": df[df['as_of_date'] >= "2022-01-01"]
        }

        engine = PanelEconometricEngine()
        subperiod_results = {}

        for r_name, r_df in regimes.items():
            if len(r_df) > 15:
                try:
                    res = engine.fit_model(r_df, dependent_var, predictors, model_type="twoway_fe")
                    subperiod_results[r_name] = res
                except Exception as e:
                    subperiod_results[r_name] = {"error": str(e)}

        return subperiod_results
