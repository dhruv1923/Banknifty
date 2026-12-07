import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional
from app.core.logging import logger

class PortfolioSortingEngine:
    """Executes point-in-time factor quantile portfolio sorting and spread performance evaluation."""

    def run_portfolio_sort(
        self,
        panel_df: pd.DataFrame,
        factor_col: str,
        return_col: str = "excess_12m_return",
        num_quantiles: int = 3,
        transaction_cost_bps: float = 0.0
    ) -> Dict[str, Any]:
        """
        Sorts constituents into quantiles (terciles by default) at each rebalance period.
        """
        df = panel_df.dropna(subset=[factor_col, return_col, 'as_of_date']).copy()

        if df.empty:
            return {"error": "Empty panel for portfolio sorting."}

        rebalance_dates = df['as_of_date'].unique()
        portfolio_returns = {f"Tercile_{i+1}": [] for i in range(num_quantiles)}
        dates_list = []

        cost_factor = (transaction_cost_bps / 10000.0)

        for dt in sorted(rebalance_dates):
            sub = df[df['as_of_date'] == dt].copy()
            if len(sub) < num_quantiles:
                continue

            # Rank factor values
            sub['quantile'] = pd.qcut(sub[factor_col].rank(method='first'), q=num_quantiles, labels=False) + 1
            dates_list.append(str(dt))

            for q in range(1, num_quantiles + 1):
                q_sub = sub[sub['quantile'] == q]
                avg_ret = q_sub[return_col].mean() - cost_factor
                portfolio_returns[f"Tercile_{q}"].append(float(np.round(avg_ret, 6)))

        # Convert to DataFrame
        ret_df = pd.DataFrame(portfolio_returns, index=dates_list)
        
        # Calculate Long-Short Spread (Top Tercile minus Bottom Tercile)
        top_col = f"Tercile_{num_quantiles}"
        bot_col = "Tercile_1"
        ret_df["Spread_T3_T1"] = ret_df[top_col] - ret_df[bot_col]

        # Summary Metrics
        summary_records = []
        for col in ret_df.columns:
            s = ret_df[col]
            ann_mean = s.mean()
            ann_std = s.std()
            sharpe = (ann_mean / ann_std) if ann_std > 0 else 0.0
            
            # T-test for spread significance
            t_stat, p_val = (0.0, 1.0)
            if col == "Spread_T3_T1" and len(s) > 1:
                from scipy import stats
                res = stats.ttest_1samp(s, 0.0)
                t_stat, p_val = res.statistic, res.pvalue

            summary_records.append({
                "Portfolio": col,
                "Mean_Return": float(np.round(ann_mean, 4)),
                "Std_Dev": float(np.round(ann_std, 4)),
                "Sharpe_Ratio": float(np.round(sharpe, 4)),
                "Min_Return": float(np.round(s.min(), 4)),
                "Max_Return": float(np.round(s.max(), 4)),
                "T_Statistic": float(np.round(t_stat, 4)) if col == "Spread_T3_T1" else None,
                "P_Value": float(np.round(p_val, 6)) if col == "Spread_T3_T1" else None
            })

        return {
            "factor_col": factor_col,
            "return_col": return_col,
            "num_quantiles": num_quantiles,
            "num_periods": len(dates_list),
            "summary": pd.DataFrame(summary_records).to_dict(orient="records"),
            "period_returns": ret_df.to_dict()
        }
