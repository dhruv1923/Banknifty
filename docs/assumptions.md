# Empirical Assumptions

1. **Information Availability Lag**:
   - Quarterly financial statements are assumed to become actionable on their official publication date (`publication_date`).
   - If publication date is missing in raw source, a conservative 45-day lag post quarter-end is enforced.

2. **Market Execution Price**:
   - Portfolio rebalances occur at the market Close price of the effective information date $t$.
   - Forward returns $R_{i, t \to t+h}$ are calculated from $P_{i, t}$ to $P_{i, t+h}$.

3. **Corporate Actions**:
   - All historical stock prices use Split- and Dividend-Adjusted Close prices (`adj_close_price`).

4. **Benchmark Deflator**:
   - Excess returns are calculated relative to the buy-and-hold benchmark return of NIFTY Bank (`^NSEBANK`).
