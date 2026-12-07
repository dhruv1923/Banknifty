import pandas as pd
import numpy as np
from scipy import stats
from typing import List, Dict, Tuple

class CorrelationAnalyzer:
    """Computes Pearson & Spearman correlations with p-values and significance markers."""

    def compute_correlation_matrix(
        self,
        df: pd.DataFrame,
        variables: List[str],
        method: str = "pearson"
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Returns (corr_matrix, pvalue_matrix).
        """
        valid_vars = [v for v in variables if v in df.columns]
        sub = df[valid_vars].dropna()

        n = len(valid_vars)
        corr_matrix = pd.DataFrame(index=valid_vars, columns=valid_vars, dtype=float)
        p_matrix = pd.DataFrame(index=valid_vars, columns=valid_vars, dtype=float)

        for i in range(n):
            for j in range(n):
                v1, v2 = valid_vars[i], valid_vars[j]
                if method == "pearson":
                    r, p = stats.pearsonr(sub[v1], sub[v2])
                else:
                    r, p = stats.spearmanr(sub[v1], sub[v2])
                    
                corr_matrix.loc[v1, v2] = float(np.round(r, 4))
                p_matrix.loc[v1, v2] = float(np.round(p, 4))

        return corr_matrix, p_matrix
