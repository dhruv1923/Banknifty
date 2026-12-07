import re
from datetime import date
import pandas as pd

_FY_PATTERN = re.compile(r"^Q([1-4])_FY(\d{4})$")


def format_indian_fy_quarter(period_end: date) -> str:
    """
    Converts a calendar quarter-end date to Indian Financial Year notation.

    Indian FY runs April 1 to March 31:
    - Apr-Jun (Q1): e.g. 2024-06-30 -> Q1_FY2025
    - Jul-Sep (Q2): e.g. 2024-09-30 -> Q2_FY2025
    - Oct-Dec (Q3): e.g. 2024-12-31 -> Q3_FY2025
    - Jan-Mar (Q4): e.g. 2025-03-31 -> Q4_FY2025
    """
    dt = pd.to_datetime(period_end).date()
    m, y = dt.month, dt.year
    if m in (4, 5, 6):
        return f"Q1_FY{y + 1}"
    if m in (7, 8, 9):
        return f"Q2_FY{y + 1}"
    if m in (10, 11, 12):
        return f"Q3_FY{y + 1}"
    return f"Q4_FY{y}"


def parse_indian_fy_quarter(fiscal_period: str) -> tuple[int, int]:
    """Parses 'Q1_FY2025' -> (1, 2025). Raises ValueError on invalid format."""
    m = _FY_PATTERN.match(str(fiscal_period).strip())
    if not m:
        raise ValueError(f"Invalid Indian FY quarter format '{fiscal_period}'. Expected 'Q[1-4]_FYYYYY'.")
    return int(m.group(1)), int(m.group(2))


def validate_indian_fy_label(fiscal_period: str, period_end: date) -> bool:
    """Returns True iff fiscal_period matches the Indian FY quarter of period_end."""
    try:
        parse_indian_fy_quarter(fiscal_period)
    except ValueError:
        return False
    return fiscal_period.strip() == format_indian_fy_quarter(period_end)


def get_indian_fy_parts(period_end: date) -> tuple[str, str, str]:
    """
    Returns (fiscal_period, financial_year, quarter) for a quarter-end date.
    Example: 2024-06-30 -> ('Q1_FY2025', 'FY2025', 'Q1').
    """
    fiscal_period = format_indian_fy_quarter(period_end)
    q_num, fy_year = parse_indian_fy_quarter(fiscal_period)
    return fiscal_period, f"FY{fy_year}", f"Q{q_num}"


def expected_quarter_end_for_label(fiscal_period: str) -> date:
    """Returns the canonical calendar quarter-end date for an Indian FY label."""
    q_num, fy_year = parse_indian_fy_quarter(fiscal_period)
    if q_num == 1:
        return date(fy_year - 1, 6, 30)
    if q_num == 2:
        return date(fy_year - 1, 9, 30)
    if q_num == 3:
        return date(fy_year - 1, 12, 31)
    return date(fy_year, 3, 31)

