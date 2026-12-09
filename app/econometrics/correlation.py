import pandas as pd
import numpy as np
from scipy import stats
from typing import List, Tuple


class CorrelationAnalyzer:
    """Computes pairwise Pearson & Spearman correlations with p-values and sample counts."""

    def compute_correlation_matrix_with_counts(
        self,
        df: pd.DataFrame,
        variables: List[str],
        method: str = "pearson",
        min_obs: int = 3,
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Returns (corr_matrix, pvalue_matrix, pair_count_matrix) using pairwise complete observations."""
        valid_vars = [v for v in dict.fromkeys(variables) if v in df.columns]
        corr_matrix = pd.DataFrame(index=valid_vars, columns=valid_vars, dtype=float)
        p_matrix = pd.DataFrame(index=valid_vars, columns=valid_vars, dtype=float)
        count_matrix = pd.DataFrame(0, index=valid_vars, columns=valid_vars, dtype=int)

        if not valid_vars:
            return corr_matrix, p_matrix, count_matrix

        numeric_df = pd.DataFrame(
            {
                v: pd.to_numeric(df[v], errors="coerce").replace([np.inf, -np.inf], np.nan)
                for v in valid_vars
            },
            index=df.index,
        )

        use_spearman = method == "spearman"
        n = len(valid_vars)

        for i in range(n):
            v1 = valid_vars[i]
            s1 = numeric_df[v1].dropna()
            cnt_self = int(len(s1))
            count_matrix.loc[v1, v1] = cnt_self

            if cnt_self >= min_obs and float(s1.std(ddof=1)) > 1e-12:
                corr_matrix.loc[v1, v1] = 1.0
                p_matrix.loc[v1, v1] = 0.0
            else:
                corr_matrix.loc[v1, v1] = np.nan
                p_matrix.loc[v1, v1] = np.nan

            for j in range(i + 1, n):
                v2 = valid_vars[j]
                pair = numeric_df[[v1, v2]].dropna()
                cnt = int(len(pair))
                count_matrix.loc[v1, v2] = cnt
                count_matrix.loc[v2, v1] = cnt

                if cnt < min_obs:
                    r_val, p_val = np.nan, np.nan
                else:
                    x = pair[v1].to_numpy(dtype=float)
                    y = pair[v2].to_numpy(dtype=float)
                    if float(np.std(x, ddof=1)) <= 1e-12 or float(np.std(y, ddof=1)) <= 1e-12:
                        r_val, p_val = np.nan, np.nan
                    else:
                        if use_spearman:
                            r_raw, p_raw = stats.spearmanr(x, y)
                        else:
                            r_raw, p_raw = stats.pearsonr(x, y)
                        if np.isfinite(r_raw) and np.isfinite(p_raw):
                            r_val = float(np.round(float(r_raw), 4))
                            p_val = float(np.round(float(p_raw), 4))
                        else:
                            r_val, p_val = np.nan, np.nan

                corr_matrix.loc[v1, v2] = r_val
                corr_matrix.loc[v2, v1] = r_val
                p_matrix.loc[v1, v2] = p_val
                p_matrix.loc[v2, v1] = p_val

        return corr_matrix, p_matrix, count_matrix

    def compute_correlation_matrix(
        self,
        df: pd.DataFrame,
        variables: List[str],
        method: str = "pearson",
        min_obs: int = 3,
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Returns (corr_matrix, pvalue_matrix) using pairwise complete observations."""
        corr_matrix, p_matrix, _ = self.compute_correlation_matrix_with_counts(
            df=df,
            variables=variables,
            method=method,
            min_obs=min_obs,
        )
        return corr_matrix, p_matrix
