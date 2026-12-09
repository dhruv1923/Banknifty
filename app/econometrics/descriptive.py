import pandas as pd
import numpy as np
from scipy import stats
from typing import List


class DescriptiveAnalyzer:
    """Computes summary statistics for fundamental ratios and return series.

    Conventions:
        - `Std Dev`: Sample standard deviation (`ddof=1`), `None` if `Count < 2`.
        - `Skewness`: Sample skewness (`scipy.stats.skew`), `None` if `Count < 3` or zero variance.
        - `Kurtosis`: Excess Fisher kurtosis (`scipy.stats.kurtosis`, `fisher=True`), `None` if `Count < 3` or zero variance.
    """

    def summarize_variables(
        self,
        df: pd.DataFrame,
        variables: List[str],
        include_unavailable: bool = True,
    ) -> pd.DataFrame:
        """Returns descriptive statistics table for specified variables."""
        records = []
        total_rows = int(len(df))

        for var in variables:
            if var not in df.columns:
                continue

            numeric_col = pd.to_numeric(df[var], errors="coerce").replace([np.inf, -np.inf], np.nan)
            series = numeric_col.dropna()
            count = int(len(series))
            missing = int(total_rows - count)

            if count == 0:
                if include_unavailable:
                    records.append({
                        "Variable": var,
                        "Count": 0,
                        "Missing": missing,
                        "Mean": None,
                        "Std Dev": None,
                        "Min": None,
                        "Q25 (25%)": None,
                        "Median": None,
                        "Q75 (75%)": None,
                        "Max": None,
                        "Skewness": None,
                        "Kurtosis": None,
                        "Status": "No valid observations",
                    })
                continue

            std_raw = float(series.std(ddof=1)) if count >= 2 else None
            is_constant = std_raw is not None and np.isclose(std_raw, 0.0, atol=1e-12)

            if count >= 3 and not is_constant:
                skew_val = float(stats.skew(series))
                kurt_val = float(stats.kurtosis(series))
                skew_out = float(np.round(skew_val, 4)) if np.isfinite(skew_val) else None
                kurt_out = float(np.round(kurt_val, 4)) if np.isfinite(kurt_val) else None
            else:
                skew_out = None
                kurt_out = None

            if count == 1:
                status = "Single observation"
            elif is_constant:
                status = "Constant (zero variance)"
            elif count < 3:
                status = "Limited sample (n < 3)"
            elif missing > 0:
                status = "Partial coverage"
            else:
                status = "OK"

            records.append({
                "Variable": var,
                "Count": count,
                "Missing": missing,
                "Mean": float(np.round(series.mean(), 4)),
                "Std Dev": float(np.round(std_raw, 4)) if std_raw is not None and np.isfinite(std_raw) else None,
                "Min": float(np.round(series.min(), 4)),
                "Q25 (25%)": float(np.round(series.quantile(0.25), 4)),
                "Median": float(np.round(series.median(), 4)),
                "Q75 (75%)": float(np.round(series.quantile(0.75), 4)),
                "Max": float(np.round(series.max(), 4)),
                "Skewness": skew_out,
                "Kurtosis": kurt_out,
                "Status": status,
            })

        return pd.DataFrame(records)
