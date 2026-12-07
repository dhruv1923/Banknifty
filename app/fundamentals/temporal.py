from datetime import date
import pandas as pd
from typing import Optional, List
from app.core.exceptions import LookAheadError, SurvivorshipError
from app.universe.constituents import ConstituentManager
from app.core.logging import logger

class TemporalAlignmentEngine:
    """Enforces point-in-time information availability and constituent eligibility."""

    def __init__(self, constituent_manager: ConstituentManager):
        self.constituent_mgr = constituent_manager

    def validate_no_lookahead(self, effective_date: date, prediction_date: date) -> None:
        """Raises LookAheadError if effective_date > prediction_date."""
        if effective_date > prediction_date:
            raise LookAheadError(
                f"Look-Ahead Bias Contamination: Fundamental effective date ({effective_date}) "
                f"is after prediction date ({prediction_date})."
            )

    def filter_latest_available_fundamentals(
        self,
        fundamentals_df: pd.DataFrame,
        prediction_date: pd.Timestamp
    ) -> pd.DataFrame:
        """
        Returns only the latest fundamental observation for each bank 
        where effective_date <= prediction_date.
        """
        df = fundamentals_df.copy()
        df['effective_date'] = pd.to_datetime(df['effective_date'])
        pred_dt = pd.to_datetime(prediction_date)

        # Enforce temporal cutoff
        available = df[df['effective_date'] <= pred_dt].copy()

        if available.empty:
            return pd.DataFrame()

        # Sort by symbol and effective_date descending to get latest available
        available = available.sort_values(['symbol', 'effective_date'], ascending=[True, False])
        latest_df = available.groupby('symbol').first().reset_index()
        
        # Verify no lookahead leak
        for _, row in latest_df.iterrows():
            eff = pd.to_datetime(row['effective_date']).date()
            p_date = pred_dt.date()
            self.validate_no_lookahead(eff, p_date)

        return latest_df

    def get_point_in_time_panel_universe(
        self,
        fundamentals_df: pd.DataFrame,
        as_of_date: pd.Timestamp
    ) -> pd.DataFrame:
        """
        Retrieves the exact cross-section of eligible constituents on as_of_date
        with their latest legally available fundamental ratios.
        """
        as_of_dt = pd.to_datetime(as_of_date)
        eligible_symbols = self.constituent_mgr.get_eligible_symbols(as_of_dt)

        # Get latest point-in-time fundamentals
        latest_fund = self.filter_latest_available_fundamentals(fundamentals_df, as_of_dt)

        if latest_fund.empty:
            return pd.DataFrame()

        # Filter only eligible point-in-time constituents
        pit_panel = latest_fund[latest_fund['symbol'].isin(eligible_symbols)].copy()
        pit_panel['as_of_date'] = as_of_dt.date()
        pit_panel['constituent_status'] = True

        logger.info(
            f"Point-In-Time Universe for {as_of_dt.date()}: "
            f"{len(pit_panel)} active constituents selected out of {len(eligible_symbols)} eligible symbols."
        )
        return pit_panel
