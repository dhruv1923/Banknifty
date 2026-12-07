# Data Dictionary

## Canonical Research Observations Schema (`research_observations`)

| Variable Field | Type | Description | Unit / Format |
| :--- | :--- | :--- | :--- |
| `observation_id` | VARCHAR | Primary key hash (`symbol_asofdate`) | String |
| `symbol` | VARCHAR | NSE Stock Ticker Symbol | e.g. `HDFCBANK`, `SBIN` |
| `as_of_date` | DATE | Information availability decision date | `YYYY-MM-DD` |
| `reporting_period` | VARCHAR | Fiscal quarter or annual period | e.g. `Q1_FY2022` |
| `roa` | DOUBLE | Return on Assets | Percentage (%) |
| `roe` | DOUBLE | Return on Equity | Percentage (%) |
| `nim` | DOUBLE | Net Interest Margin | Percentage (%) |
| `gnpa_ratio` | DOUBLE | Gross NPA Ratio | Percentage (%) |
| `nnpa_ratio` | DOUBLE | Net NPA Ratio | Percentage (%) |
| `provision_coverage_ratio` | DOUBLE | Provision Coverage Ratio | Percentage (%) |
| `crar` | DOUBLE | Capital to Risk-Weighted Assets Ratio | Percentage (%) |
| `casa_ratio` | DOUBLE | Current & Savings Account Ratio | Percentage (%) |
| `cost_to_income_ratio` | DOUBLE | Operating Expense to Net Operating Income | Percentage (%) |
| `eps_growth_yoy` | DOUBLE | Year-over-Year Earnings Growth | Percentage (%) |
| `pb_ratio` | DOUBLE | Price-to-Book Ratio | Multiple |
| `pe_ratio` | DOUBLE | Price-to-Earnings Ratio | Multiple |
| `composite_f_score` | DOUBLE | Standardized Equal-Weighted Score | Z-Score |
| `future_3m_return` | DOUBLE | 3-Month Forward Total Stock Return | Decimal (0.10 = 10%) |
| `future_6m_return` | DOUBLE | 6-Month Forward Total Stock Return | Decimal |
| `future_12m_return` | DOUBLE | 12-Month Forward Total Stock Return | Decimal |
| `excess_12m_return` | DOUBLE | 12M Return minus Benchmark Return | Decimal |
| `constituent_status` | BOOLEAN | Point-in-time constituent status | True / False |
