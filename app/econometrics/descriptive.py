import pandas as pd
import numpy as np
from scipy import stats
from typing import List, Dict, Any

class DescriptiveAnalyzer:
    """Computes comprehensive summary statistics for fundamental ratios."""

    def summarize_variables(
        self,
        df: pd.DataFrame,
        variables: List[str]
    ) -> pd.DataFrame:
        """Returns descriptive statistics table for specified variables."""
        records = []

        for var in variables:
            if var not in df.columns:
                continue

            series = df[var].dropna()
            if series.empty:
                continue

            records.append({
                "Variable": var,
                "Count": len(series),
                "Mean": float(np.round(series.mean(), 4)),
                "Std Dev": float(np.round(series.std(), 4)),
                "Min": float(np.round(series.min(), 4)),
                "Q25 (25%)": float(np.round(series.quantile(0.25), 4)),
                "Median": float(np.round(series.median(), 4)),
                "Q75 (75%)": float(np.round(series.quantile(0.75), 4)),
                "Max": float(np.round(series.max(), 4)),
                "Skewness": float(np.round(stats.skew(series), 4)),
                "Kurtosis": float(np.round(stats.kurtosis(series), 4))
            })

        return pd.DataFrame(records)
