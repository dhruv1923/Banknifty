import pandas as pd
import numpy as np
from typing import List


class MulticollinearityAnalyzer:
    """Computes Variance Inflation Factor (VIF) and Tolerance to test multicollinearity."""

    def compute_vif(
        self,
        df: pd.DataFrame,
        predictors: List[str],
        collinearity_threshold: float = 5.0,
    ) -> pd.DataFrame:
        valid_predictors = [p for p in dict.fromkeys(predictors) if p in df.columns]
        if not valid_predictors:
            return pd.DataFrame()

        work = pd.DataFrame(
            {
                p: pd.to_numeric(df[p], errors="coerce").replace([np.inf, -np.inf], np.nan)
                for p in valid_predictors
            },
            index=df.index,
        )
        sub = work.dropna()
        nobs = int(len(sub))

        if len(valid_predictors) < 2:
            return pd.DataFrame([
                {
                    "Predictor": col,
                    "VIF": None,
                    "Tolerance": None,
                    "Flagged_High_Multicollinearity": False,
                    "Nobs": nobs,
                    "Estimable": False,
                    "Status": "Requires at least 2 predictors",
                }
                for col in valid_predictors
            ])

        if nobs == 0:
            return pd.DataFrame([
                {
                    "Predictor": col,
                    "VIF": None,
                    "Tolerance": None,
                    "Flagged_High_Multicollinearity": False,
                    "Nobs": 0,
                    "Estimable": False,
                    "Status": "No complete observations",
                }
                for col in valid_predictors
            ])

        non_constant_cols = [
            col for col in valid_predictors
            if float(sub[col].std(ddof=1)) > 1e-12 if nobs >= 2
        ]

        if nobs <= len(non_constant_cols) + 1:
            return pd.DataFrame([
                {
                    "Predictor": col,
                    "VIF": None,
                    "Tolerance": None,
                    "Flagged_High_Multicollinearity": False,
                    "Nobs": nobs,
                    "Estimable": False,
                    "Status": f"Insufficient observations (n={nobs}, min={len(non_constant_cols) + 2})",
                }
                for col in valid_predictors
            ])

        vif_records = []
        for col in valid_predictors:
            y = sub[col].to_numpy(dtype=float)
            tss = float(np.sum((y - np.mean(y)) ** 2))
            if tss <= 1e-12:
                vif_records.append({
                    "Predictor": col,
                    "VIF": None,
                    "Tolerance": None,
                    "Flagged_High_Multicollinearity": False,
                    "Nobs": nobs,
                    "Estimable": False,
                    "Status": "Constant predictor (VIF undefined)",
                })
                continue

            other_cols = [c for c in non_constant_cols if c != col]
            if not other_cols:
                vif_records.append({
                    "Predictor": col,
                    "VIF": 1.0,
                    "Tolerance": 1.0,
                    "Flagged_High_Multicollinearity": False,
                    "Nobs": nobs,
                    "Estimable": True,
                    "Status": f"Pass (<{collinearity_threshold:g})",
                })
                continue

            X_others = np.column_stack([np.ones(nobs, dtype=float), sub[other_cols].to_numpy(dtype=float)])
            beta, _, _, _ = np.linalg.lstsq(X_others, y, rcond=None)
            resid = y - X_others @ beta
            rss = float(np.sum(resid ** 2))
            r_squared = max(0.0, min(1.0, 1.0 - (rss / tss)))
            one_minus_r2 = 1.0 - r_squared

            if one_minus_r2 <= 1e-12:
                vif_records.append({
                    "Predictor": col,
                    "VIF": None,
                    "Tolerance": 0.0,
                    "Flagged_High_Multicollinearity": True,
                    "Nobs": nobs,
                    "Estimable": False,
                    "Status": "Perfect collinearity (VIF infinite)",
                })
                continue

            val = 1.0 / one_minus_r2
            tolerance = one_minus_r2
            flagged = bool(val > collinearity_threshold)
            vif_records.append({
                "Predictor": col,
                "VIF": float(np.round(val, 4)),
                "Tolerance": float(np.round(tolerance, 4)),
                "Flagged_High_Multicollinearity": flagged,
                "Nobs": nobs,
                "Estimable": True,
                "Status": f"High VIF (>{collinearity_threshold:g})" if flagged else f"Pass (<{collinearity_threshold:g})",
            })

        return pd.DataFrame(vif_records)
