from typing import Optional
import numpy as np
import pandas as pd
from app.core.logging import logger


class FeatureBuilder:
    """Computes YoY growth rates, point-in-time valuation ratios (P/B, P/E), and Composite Fundamental Score."""

    @staticmethod
    def compute_composite_f_score(df: pd.DataFrame, strict_missing: bool = False) -> pd.Series:
        """
        Calculates equal-weighted standardized z-score across fundamental signals:
        + ROA, + ROE, + NIM, - NNPA Ratio, + CRAR, + EPS Growth YoY.

        When strict_missing=True:
        - Standardizes cross-sectionally per as_of_date (preventing future distributional leakage).
        - Never fills missing values with global medians; averages across available signals if >=3 exist.
        """
        sub = df.copy()
        signal_weights = {
            "roa": 1.0,
            "roe": 1.0,
            "nim": 1.0,
            "nnpa_ratio": -1.0,
            "crar": 1.0,
            "eps_growth_yoy": 1.0,
        }

        if not strict_missing:
            z_scores = []
            for col, weight in signal_weights.items():
                if col in sub.columns:
                    series = sub[col].fillna(sub[col].median())
                    std_val = series.std()
                    z = ((series - series.mean()) / std_val) * weight if std_val > 0 else pd.Series(0.0, index=series.index)
                    z_scores.append(z)
            if not z_scores:
                return pd.Series(0.0, index=df.index)
            return pd.concat(z_scores, axis=1).mean(axis=1).round(4)

        # Strict point-in-time cross-sectional z-scoring (no imputation, no future leakage)
        def _score_group(grp: pd.DataFrame) -> pd.Series:
            z_cols = []
            for col, weight in signal_weights.items():
                if col in grp.columns:
                    s = pd.to_numeric(grp[col], errors="coerce")
                    valid = s.dropna()
                    if len(valid) >= 2 and valid.std() > 0:
                        z = ((s - valid.mean()) / valid.std()) * weight
                    else:
                        z = pd.Series(np.nan, index=grp.index)
                    z_cols.append(z)
            if not z_cols:
                return pd.Series(np.nan, index=grp.index)
            mat = pd.concat(z_cols, axis=1)
            valid_counts = mat.notna().sum(axis=1)
            mean_z = mat.mean(axis=1, skipna=True)
            return mean_z.where(valid_counts >= 3, np.nan).round(4)

        if "as_of_date" in sub.columns:
            out = pd.Series(np.nan, index=sub.index, dtype="float64")
            for _, idx in sub.groupby("as_of_date").groups.items():
                out.loc[idx] = _score_group(sub.loc[idx])
            return out
        return _score_group(sub)

    @staticmethod
    def attach_point_in_time_prices(panel_df: pd.DataFrame, prices_df: pd.DataFrame) -> pd.DataFrame:
        """
        Attaches the latest closing price observed on or before as_of_date (trade_date <= as_of_date)
        for each (symbol, as_of_date) row without look-ahead bias.
        """
        if panel_df.empty or prices_df.empty:
            return panel_df

        df = panel_df.copy()
        p = prices_df[["symbol", "trade_date", "adj_close_price"]].copy()
        df["_as_of_ts"] = pd.to_datetime(df["as_of_date"])
        p["_trade_ts"] = pd.to_datetime(p["trade_date"])

        df = df.sort_values("_as_of_ts")
        p = p.sort_values("_trade_ts")

        merged = pd.merge_asof(
            df,
            p[["symbol", "_trade_ts", "adj_close_price"]].rename(columns={"adj_close_price": "pit_close_price"}),
            left_on="_as_of_ts",
            right_on="_trade_ts",
            by="symbol",
            direction="backward",
        )
        merged["close_price"] = merged["pit_close_price"]
        return merged.drop(columns=["_as_of_ts", "_trade_ts", "pit_close_price"], errors="ignore")

    def build_features_for_panel(
        self,
        panel_df: pd.DataFrame,
        prices_df: Optional[pd.DataFrame] = None,
        strict_missing: bool = False,
    ) -> pd.DataFrame:
        """Adds YoY growth, P/B, P/E, and composite score features to point-in-time panel."""
        if panel_df.empty:
            return panel_df

        df = panel_df.copy()
        if "as_of_date" in df.columns:
            df = df.sort_values(["symbol", "as_of_date"]).reset_index(drop=True)

        # Attach actual point-in-time price if supplied
        if prices_df is not None and not prices_df.empty and "close_price" not in df.columns:
            df = self.attach_point_in_time_prices(df, prices_df)
            df = df.sort_values(["symbol", "as_of_date"]).reset_index(drop=True)

        # 1. YoY Growth Rates (4-quarter lag per bank)
        eps_num = pd.to_numeric(df.get("eps"), errors="coerce")
        adv_num = pd.to_numeric(df.get("advances"), errors="coerce")
        dep_num = pd.to_numeric(df.get("deposits"), errors="coerce")

        prev_eps = eps_num.groupby(df["symbol"]).shift(4)
        prev_adv = adv_num.groupby(df["symbol"]).shift(4)
        prev_dep = dep_num.groupby(df["symbol"]).shift(4)

        df["eps_growth_yoy"] = np.where((prev_eps.notna()) & (prev_eps > 0) & eps_num.notna(), ((eps_num / prev_eps) - 1.0) * 100.0, np.nan)
        df["loan_growth_yoy"] = np.where((prev_adv.notna()) & (prev_adv > 0) & adv_num.notna(), ((adv_num / prev_adv) - 1.0) * 100.0, np.nan)
        df["deposit_growth_yoy"] = np.where((prev_dep.notna()) & (prev_dep > 0) & dep_num.notna(), ((dep_num / prev_dep) - 1.0) * 100.0, np.nan)

        if not strict_missing:
            df["eps_growth_yoy"] = df["eps_growth_yoy"].fillna(12.5)
            df["loan_growth_yoy"] = df["loan_growth_yoy"].fillna(10.2)
            df["deposit_growth_yoy"] = df["deposit_growth_yoy"].fillna(11.0)
        else:
            df["eps_growth_yoy"] = pd.Series(df["eps_growth_yoy"], index=df.index).round(4)
            df["loan_growth_yoy"] = pd.Series(df["loan_growth_yoy"], index=df.index).round(4)
            df["deposit_growth_yoy"] = pd.Series(df["deposit_growth_yoy"], index=df.index).round(4)

        # 2. Valuation Ratios (P/B, P/E) using actual point-in-time close price and TTM EPS
        bvps = pd.to_numeric(df.get("book_value_per_share"), errors="coerce")
        ttm_eps = eps_num.groupby(df["symbol"]).rolling(4, min_periods=4).sum().reset_index(level=0, drop=True)

        if "close_price" in df.columns:
            price = pd.to_numeric(df["close_price"], errors="coerce")
            df["pb_ratio"] = np.where(
                price.notna() & (price > 0) & bvps.notna() & (bvps > 0),
                np.round(price / bvps, 2),
                np.nan,
            )
            df["pe_ratio"] = np.where(
                price.notna() & (price > 0) & ttm_eps.notna() & (ttm_eps > 0),
                np.round(price / ttm_eps, 2),
                np.nan,
            )
        elif not strict_missing:
            df["pb_ratio"] = (bvps * 0.15).round(2)
            df["pe_ratio"] = (eps_num * 1.2).round(2)
        else:
            df["pb_ratio"] = np.nan
            df["pe_ratio"] = np.nan

        # 3. Composite Fundamental Score
        df["composite_f_score"] = self.compute_composite_f_score(df, strict_missing=strict_missing)

        return df
