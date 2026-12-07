import pandas as pd
import numpy as np
from statsmodels.stats.outliers_influence import variance_inflation_factor
from typing import List

class MulticollinearityAnalyzer:
    """Computes Variance Inflation Factor (VIF) and Tolerance to test multicollinearity."""

    def compute_vif(self, df: pd.DataFrame, predictors: List[str]) -> pd.DataFrame:
        valid_predictors = [p for p in predictors if p in df.columns]
        sub = df[valid_predictors].dropna()

        if sub.empty or len(valid_predictors) < 2:
            return pd.DataFrame()

        # Add constant for VIF calculation
        X = sub.assign(const=1.0)

        vif_records = []
        for i, col in enumerate(valid_predictors):
            col_idx = X.columns.get_loc(col)
            try:
                val = variance_inflation_factor(X.values, col_idx)
                tolerance = 1.0 / val if val > 0 else 0.0
            except Exception:
                val, tolerance = np.nan, np.nan

            vif_records.append({
                "Predictor": col,
                "VIF": float(np.round(val, 4)) if not np.isnan(val) else None,
                "Tolerance": float(np.round(tolerance, 4)) if not np.isnan(tolerance) else None,
                "Flagged_High_Multicollinearity": bool(val > 5.0) if not np.isnan(val) else False
            })

        return pd.DataFrame(vif_records)
