export interface GlossaryEntry {
  key: string;
  term: string;
  category: string;
  /** Concise single-sentence permanent explanation shown under headings, KPI cards, and major outputs. */
  shortText: string;
  /** Detailed plain-English explanation displayed in the contextual help popover. */
  meaning: string;
  /** Neutral economic/statistical interpretation, ranking direction, or methodological caveats. */
  interpretation: string;
  /** Verified formula or implemented methodology rule (never invented). */
  formula?: string;
}

export const GLOSSARY: Record<string, GlossaryEntry> = {
  // ===== 1. CORE BANKING FUNDAMENTAL RATIOS =====
  roe: {
    key: 'roe',
    term: 'Return on Equity (ROE)',
    category: 'Profitability Factor',
    shortText: 'Measures net profit generated as a percentage of shareholders’ equity.',
    meaning: 'Shows how much bottom-line profit a bank earns for each rupee of shareholders’ equity.',
    interpretation:
      'Higher ROE can indicate strong capital efficiency, but high financial leverage can also inflate ROE without improving underlying asset returns. Ranked Highest First by default in strategy sorting.',
    formula: 'Net Profit / Shareholders’ Equity × 100 (%)',
  },
  roa: {
    key: 'roa',
    term: 'Return on Assets (ROA)',
    category: 'Profitability Factor',
    shortText: 'Measures net profit generated relative to total balance-sheet assets.',
    meaning: 'Evaluates how profitably a bank uses its total asset base, independent of equity leverage.',
    interpretation:
      'Higher ROA generally reflects stronger core banking profitability and asset productivity without distortion from capital structure. Ranked Highest First by default.',
    formula: 'Net Profit / Total Assets × 100 (%)',
  },
  nim: {
    key: 'nim',
    term: 'Net Interest Margin (NIM)',
    category: 'Profitability Factor',
    shortText: 'Measures net interest income earned relative to average interest-earning assets.',
    meaning: 'Captures the spread between interest earned on loans/investments and interest paid on deposits and borrowings.',
    interpretation:
      'Higher NIM suggests stronger lending pricing power or low-cost funding, though taking riskier loans can widen margins temporarily before credit losses appear. Ranked Highest First by default.',
    formula: 'Net Interest Income / Average Earning Assets × 100 (%)',
  },
  gnpa_ratio: {
    key: 'gnpa_ratio',
    term: 'Gross Non-Performing Assets (Gross NPA)',
    category: 'Asset Quality Factor',
    shortText: 'Represents gross non-performing loans as a percentage of gross advances.',
    meaning: 'Measures the share of total loans whose interest or principal is overdue beyond regulatory thresholds, before deducting provisions.',
    interpretation:
      'Lower values generally indicate cleaner loan underwriting and fewer stressed assets. Higher GNPA signals elevated credit stress. Ranked Lowest First by default (`auto` inverts signal).',
    formula: 'Gross NPA / Gross Advances × 100 (%)',
  },
  nnpa_ratio: {
    key: 'nnpa_ratio',
    term: 'Net Non-Performing Assets (Net NPA)',
    category: 'Asset Quality Factor',
    shortText: 'Represents residual non-performing loans after provisions as a share of net advances.',
    meaning: 'Shows unprovided problem loans remaining on the balance sheet relative to net advances.',
    interpretation:
      'Lower Net NPA indicates either low gross defaults or strong loan-loss provisioning buffers against future capital erosion. Ranked Lowest First by default (`auto` inverts signal).',
    formula: 'Net NPA / Net Advances × 100 (%)',
  },
  provision_coverage_ratio: {
    key: 'provision_coverage_ratio',
    term: 'Provision Coverage Ratio (PCR)',
    category: 'Asset Quality Factor',
    shortText: 'Measures loan-loss provisions held as a percentage of gross non-performing assets.',
    meaning: 'Indicates the extent to which identified bad loans are already buffered by accumulated provisions.',
    interpretation:
      'Higher PCR provides greater protection against unexpected credit write-downs, though very high PCR in isolation may reflect conservative provisioning against legacy stress. Ranked Highest First by default.',
    formula: 'Total Provisions / Gross NPA × 100 (%)',
  },
  crar: {
    key: 'crar',
    term: 'Capital Adequacy Ratio (CRAR / CAR)',
    category: 'Capital & Solvency Factor',
    shortText: 'Measures regulatory capital held against risk-weighted assets.',
    meaning: 'Shows a bank’s capital cushion (Tier 1 + Tier 2 capital) relative to the risk profile of its loans and exposures.',
    interpretation:
      'Higher CRAR indicates stronger loss-absorption capacity and compliance with Basel/RBI capital norms, though excessive idle capital can weigh on ROE. Ranked Highest First by default.',
    formula: 'Total Regulatory Capital / Risk-Weighted Assets × 100 (%)',
  },
  casa_ratio: {
    key: 'casa_ratio',
    term: 'CASA Deposit Ratio',
    category: 'Liquidity & Funding Factor',
    shortText: 'Measures low-cost current and savings deposits as a percentage of total deposits.',
    meaning: 'Reflects the share of a bank’s deposit base held in low-interest or zero-interest current and savings accounts.',
    interpretation:
      'Higher CASA ratios usually lower overall cost of funds and support deposit stability, especially when interest rates rise. Ranked Highest First by default.',
    formula: '(Current Deposits + Savings Deposits) / Total Deposits × 100 (%)',
  },
  cost_to_income_ratio: {
    key: 'cost_to_income_ratio',
    term: 'Cost-to-Income Ratio',
    category: 'Operational Efficiency Factor',
    shortText: 'Measures operating expenses as a percentage of net operating income.',
    meaning: 'Evaluates how much operating cost (staff, branches, technology) is required to generate each rupee of net operating revenue.',
    interpretation:
      'Lower ratios generally indicate tighter operating efficiency, though elevated spending can sometimes reflect branch or digital growth investments. Ranked Lowest First by default (`auto` inverts signal).',
    formula: 'Operating Expenses / Net Operating Income × 100 (%)',
  },

  // ===== 2. GROWTH, VALUATION & COMPOSITE FACTORS =====
  eps_growth_yoy: {
    key: 'eps_growth_yoy',
    term: 'EPS Growth (YoY)',
    category: 'Growth Factor',
    shortText: 'Measures four-quarter year-over-year percentage growth in earnings per share.',
    meaning: 'Compares latest quarterly EPS against the same quarter one year earlier (4-quarter lag) when prior EPS is positive.',
    interpretation:
      'Higher EPS growth signals expanding bottom-line earnings momentum, though low base effects or one-off gains can distort single-quarter spikes. Used as an equally weighted signal in Composite F-Score.',
    formula: '(EPS_t / EPS_{t-4} − 1) × 100 (%) when EPS_{t-4} > 0',
  },
  loan_growth_yoy: {
    key: 'loan_growth_yoy',
    term: 'Loan Growth (YoY)',
    category: 'Growth Factor',
    shortText: 'Measures four-quarter year-over-year percentage expansion in bank advances.',
    meaning: 'Tracks year-over-year expansion in a bank’s loan book over four quarters.',
    interpretation:
      'Strong loan growth expands earning assets and revenue potential, but rapid credit expansion without underwriting discipline can elevate future NPAs. Ranked Highest First by default.',
    formula: '(Advances_t / Advances_{t-4} − 1) × 100 (%)',
  },
  deposit_growth_yoy: {
    key: 'deposit_growth_yoy',
    term: 'Deposit Growth (YoY)',
    category: 'Growth Factor',
    shortText: 'Measures four-quarter year-over-year percentage growth in customer deposits.',
    meaning: 'Measures how fast a bank is growing its primary deposit funding franchise compared with four quarters earlier.',
    interpretation:
      'Healthy deposit growth supports sustainable loan expansion without excessive reliance on costlier wholesale borrowing. Ranked Highest First by default.',
    formula: '(Deposits_t / Deposits_{t-4} − 1) × 100 (%)',
  },
  pb_ratio: {
    key: 'pb_ratio',
    term: 'Price-to-Book Ratio (P/B)',
    category: 'Valuation Factor',
    shortText: 'Compares point-in-time market share price to book value per share.',
    meaning: 'Divides the closing share price observed on or before the snapshot date by book value per share.',
    interpretation:
      'Lower P/B may reflect value pricing or weak ROE/asset-quality expectations; higher P/B often reflects premium profitability expectations or richer valuation. Ranked Highest First under `auto`; select Lowest First for value tilts.',
    formula: 'Point-in-Time Close Price / Book Value per Share (x)',
  },
  pe_ratio: {
    key: 'pe_ratio',
    term: 'Price-to-Earnings Ratio (P/E)',
    category: 'Valuation Factor',
    shortText: 'Compares point-in-time share price to trailing twelve-month earnings per share.',
    meaning: 'Divides the closing share price observed on or before the snapshot date by the rolling four-quarter sum of EPS (when positive).',
    interpretation:
      'Context-dependent valuation multiple: lower P/E can indicate cheap valuation or cyclical peak earnings, while higher P/E reflects growth expectations or depressed earnings. Ranked Highest First under `auto`; select Lowest First for value tilts.',
    formula: 'Point-in-Time Close Price / TTM EPS (x) when TTM EPS > 0',
  },
  composite_f_score: {
    key: 'composite_f_score',
    term: 'Composite F-Score',
    category: 'Composite Quality Factor',
    shortText: 'Equal-weighted cross-sectional z-score across ROA, ROE, NIM, inverted Net NPA, CRAR, and YoY EPS growth.',
    meaning: 'Standardizes six bank fundamentals within each cross-sectional date (no future distributional leakage) and averages available z-scores when at least 3 signals exist.',
    interpretation:
      'Positive values denote above-peer composite fundamental strength on that date; negative values denote below-peer scores. Ranked Highest First by default.',
    formula: 'Mean of cross-sectional z-scores: (+ROA, +ROE, +NIM, −NNPA, +CRAR, +EPS Growth YoY)',
  },

  // ===== 3. MARKET BENCHMARKS, PRICE & RETURN METRICS =====
  nifty_bank: {
    key: 'nifty_bank',
    term: 'NIFTY Bank (^NSEBANK)',
    category: 'Market Benchmark',
    shortText: 'Tracks performance of the official banking sector benchmark index over the selected window.',
    meaning: 'Represents the primary Indian banking equity benchmark used to compare constituent performance and compute excess returns.',
    interpretation:
      'Serves as the baseline sector reference; positive constituent excess return means a bank outperformed the sector index over the same aligned dates.',
  },
  nifty_50: {
    key: 'nifty_50',
    term: 'NIFTY 50 (^NSEI)',
    category: 'Broad Market Benchmark',
    shortText: 'Tracks the broad Indian large-cap equity benchmark over the active date range.',
    meaning: 'Broad market reference index used to contrast banking sector cycles against overall equity market performance.',
    interpretation:
      'Comparing NIFTY Bank against NIFTY 50 highlights banking-specific outperformance or sector stress relative to the wider market.',
  },
  equal_weight_basket: {
    key: 'equal_weight_basket',
    term: 'Equal-Weight Bank Basket',
    category: 'Portfolio Benchmark',
    shortText: 'Measures equal-weighted performance across active banking constituents rebalanced consistently.',
    meaning: 'Gives every active bank constituent equal starting weight rather than weighting by market capitalization.',
    interpretation:
      'Contrasting equal-weight basket returns with capitalization-weighted ^NSEBANK reveals whether performance was broad-based or driven by mega-cap banks.',
  },
  normalized_index_100: {
    key: 'normalized_index_100',
    term: 'Normalized Index (Base = 100)',
    category: 'Time-Series Normalization',
    shortText: 'Rebases all plotted price series to 100 at the start of the active window for fair comparison.',
    meaning: 'Scales different price levels onto a common starting value of 100 so percentage growth trajectories can be compared directly.',
    interpretation:
      'An index value of 145 represents a +45% cumulative gain since the start date, regardless of absolute rupee share price.',
    formula: '(Price_t / Price_start) × 100',
  },
  period_return: {
    key: 'period_return',
    term: 'Period Total Return',
    category: 'Return Metric',
    shortText: 'Measures cumulative realized percentage price change between the window start and end dates.',
    meaning: 'Captures total realized compound growth over the selected historical date window.',
    interpretation:
      'Reflects historical realized performance over the exact selected dates and does not represent expected future returns.',
    formula: '(End Value / Start Value − 1) × 100 (%)',
  },
  cagr: {
    key: 'cagr',
    term: 'Annualized Return / CAGR',
    category: 'Return Metric',
    shortText: 'Converts cumulative period return into an equivalent constant annual compounding rate.',
    meaning: 'Compound Annual Growth Rate normalizes returns across different window lengths onto a standardized per-year basis.',
    interpretation:
      'Enables fair comparison across banks with different tenure lengths, though short windows (< 1 year) make annualized rates noisy.',
    formula: '((1 + Cumulative Return)^(252 or 365 / Span) − 1) × 100 (%)',
  },
  excess_return: {
    key: 'excess_return',
    term: 'Excess Return vs Benchmark',
    category: 'Relative Performance',
    shortText: 'Measures realized return difference between a bank or strategy and the chosen benchmark.',
    meaning: 'Subtracts the benchmark’s return over the exact matching holding window from the stock or portfolio return.',
    interpretation:
      'Positive excess return indicates historical outperformance relative to the benchmark; negative indicates underperformance.',
    formula: 'Asset Return − Benchmark Return (%)',
  },
  excess_12m_return: {
    key: 'excess_12m_return',
    term: 'Subsequent 12M Excess Return',
    category: 'Forward Return Target',
    shortText: 'Measures forward 12-month stock return minus matching ^NSEBANK return after the filing date.',
    meaning: 'Evaluates future 12-month stock outperformance starting strictly after the point-in-time effective date (`as_of_date`).',
    interpretation:
      'Positive values denote post-filing outperformance relative to NIFTY Bank, aligned strictly to avoid look-ahead bias.',
  },
  volatility: {
    key: 'volatility',
    term: 'Annualized Volatility (σ)',
    category: 'Risk Metric',
    shortText: 'Measures annualized standard deviation of periodic returns.',
    meaning: 'Quantifies total return dispersion above and below the mean return on an annualized basis.',
    interpretation:
      'Higher volatility means wider price swings and higher total return uncertainty; unlike downside deviation, it penalizes upside gains identically to losses.',
    formula: 'Sample Std Dev(r) × √PeriodsPerYear × 100 (%)',
  },
  downside_deviation: {
    key: 'downside_deviation',
    term: 'Annualized Downside Deviation',
    category: 'Downside Risk Metric',
    shortText: 'Measures annualized volatility strictly of return shortfalls below the Minimum Acceptable Return (MAR).',
    meaning: 'Replaces upside dispersion with zero shortfall so only negative deviations below MAR contribute to risk.',
    interpretation:
      'Lower downside deviation indicates fewer or shallower shortfalls below your target threshold; if no returns fall below MAR, Sortino becomes unavailable.',
    formula: '√(mean(min(0, r_t − MAR_periodic)²)) × √PeriodsPerYear × 100 (%)',
  },
  mar: {
    key: 'mar',
    term: 'Minimum Acceptable Return (MAR)',
    category: 'Risk Threshold',
    shortText: 'Annual return hurdle below which portfolio periods count as downside shortfalls.',
    meaning: 'Sets the annualized threshold (converted to periodic frequency) against which Sortino Ratio measures excess return and downside risk.',
    interpretation:
      'Raising MAR increases measured downside deviation and lowers Sortino Ratio because larger returns are required to avoid being counted as shortfalls.',
  },
  sharpe_ratio: {
    key: 'sharpe_ratio',
    term: 'Sharpe Ratio',
    category: 'Risk-Adjusted Performance',
    shortText: 'Measures annualized excess return per unit of total return volatility.',
    meaning: 'Evaluates how much historical return above the risk-free baseline was achieved per percentage point of total annualized volatility.',
    interpretation:
      'Higher Sharpe indicates better historical risk-adjusted efficiency; reported as Unavailable when volatility is zero/near-zero or observations are insufficient.',
    formula: 'Annualized Excess Return / Annualized Volatility',
  },
  sortino_ratio: {
    key: 'sortino_ratio',
    term: 'Sortino Ratio',
    category: 'Downside Risk-Adjusted Performance',
    shortText: 'Measures annualized excess return over MAR per unit of annualized downside deviation.',
    meaning: 'Refines the Sharpe Ratio by penalizing only harmful downside volatility below the Minimum Acceptable Return rather than upside rallies.',
    interpretation:
      'Higher Sortino indicates stronger return per unit of downside shortfall risk; reported as Unavailable when downside deviation is zero/near-zero.',
    formula: '(Annualized Portfolio Return − MAR) / Annualized Downside Deviation',
  },
  max_drawdown: {
    key: 'max_drawdown',
    term: 'Maximum Drawdown (Max DD)',
    category: 'Tail Risk Metric',
    shortText: 'Shows the largest percentage peak-to-trough decline measured from the initial 1.0 wealth baseline.',
    meaning: 'Tracks cumulative wealth starting at 1.0 and identifies the worst percentage loss suffered from any historical peak before a new high.',
    interpretation:
      'More negative values (e.g. -45%) indicate deeper historical capital losses; 0% occurs only if wealth never declines below any prior peak or initial baseline.',
    formula: 'min((Wealth_t / RunningMax(1.0, Wealth_0..t)) − 1) × 100 (%)',
  },

  // ===== 4. PORTFOLIO ANALYTICS, CUSTOM PORTFOLIO & STRATEGY BUILDER =====
  factor_sorting: {
    key: 'factor_sorting',
    term: 'Cross-Sectional Factor Sorting',
    category: 'Portfolio Methodology',
    shortText: 'Ranks active banks at each rebalance date on point-in-time fundamentals to form quantile portfolios.',
    meaning: 'Groups eligible constituents into equal-weighted quantiles (e.g., Tercile 1 Lowest through Tercile 3 Highest) using only data known at the rebalance date.',
    interpretation:
      'Tests whether historical cross-sectional differences in a banking fundamental correspond to subsequent portfolio return spreads.',
  },
  long_short_spread: {
    key: 'long_short_spread',
    term: 'Top-Minus-Bottom Spread (T3 − T1)',
    category: 'Factor Spread',
    shortText: 'Measures the return difference between the highest-ranked portfolio and lowest-ranked portfolio.',
    meaning: 'Computed at each rebalance cohort as Top Quantile return minus Bottom Quantile return.',
    interpretation:
      'Tests factor monotonicity across top and bottom groups; evaluated statistically using Newey-West HAC inference when return horizons overlap.',
  },
  hac_newey_west: {
    key: 'hac_newey_west',
    term: 'Newey-West HAC Inference',
    category: 'Time-Series Inference',
    shortText: 'Adjusts standard errors for autocorrelation caused by overlapping forward return windows.',
    meaning: 'Applies a Bartlett-kernel Heteroskedasticity and Autocorrelation Consistent (HAC) covariance estimator using lag = max(0, ceil(horizon / spacing) − 1).',
    interpretation:
      'Prevents artificially small p-values when multi-quarter return horizons (e.g., 12M returns sampled every 3M -> MA(3) lag) overlap; requires sufficient observations.',
  },
  gross_vs_net_return: {
    key: 'gross_vs_net_return',
    term: 'Gross vs Net Return',
    category: 'Performance Accounting',
    shortText: 'Separates pre-cost portfolio returns from realized returns after deducting modeled transaction costs.',
    meaning: 'Gross return reflects pure price compounding; Net return subtracts transaction-cost drag computed from actual rebalance turnover and bps cost rate.',
    interpretation:
      'Comparing Gross against Net reveals how much of a strategy’s edge is eroded by frequent rebalancing turnover.',
  },
  cost_drag: {
    key: 'cost_drag',
    term: 'Transaction Cost Drag',
    category: 'Execution Cost',
    shortText: 'Measures cumulative return reduction caused by modeled one-way trading costs.',
    meaning: 'Computed as Gross Cumulative Return minus Net Cumulative Return across all rebalance dates.',
    interpretation:
      'Higher turnover strategies and higher basis-point assumptions widen cost drag proportionally.',
  },
  portfolio_turnover: {
    key: 'portfolio_turnover',
    term: 'Rebalance Turnover',
    category: 'Execution Metric',
    shortText: 'Measures total traded weight across all constituents at each rebalance event.',
    meaning: 'Defined as ∑|w_target − w_prev| at rebalance boundaries (1.0 at initial portfolio formation).',
    interpretation:
      'Shows trading intensity: a 1.00 turnover (100% two-way weight change sum) incurs 1.0 × (bps / 10,000) transaction cost impact.',
    formula: '∑ |w_target,i − w_pre_rebalance,i|',
  },
  win_rate: {
    key: 'win_rate',
    term: 'Period Win Rate (W/L)',
    category: 'Performance Consistency',
    shortText: 'Shows the percentage of portfolio periods with strictly positive net return.',
    meaning: 'Reports profitable period share alongside winning vs total period counts (e.g. W/L counts).',
    interpretation:
      'High win rate measures consistency across periods, though magnitude of wins vs losses (Sharpe/Sortino) also determines compounding.',
  },
  custom_weights: {
    key: 'custom_weights',
    term: 'Custom Long-Only Weights & Normalization',
    category: 'Portfolio Construction',
    shortText: 'Allocates user-specified non-negative weights across selected banks with explicit validation.',
    meaning: 'Allows exact weights summing to 100%, or optional explicit proportional scaling when Normalize Weights is enabled.',
    interpretation:
      'Prevents silent weight distortion: negative weights, zero totals, and non-100% sums (without normalization enabled) are rejected transparently.',
  },
  rebalancing_frequency: {
    key: 'rebalancing_frequency',
    term: 'Rebalancing Schedule',
    category: 'Strategy Config',
    shortText: 'Determines how often portfolio weights are reset to target allocations or re-ranked.',
    meaning: 'Controls whether weights drift naturally between quarterly/semi-annual/annual checkpoints or stay Buy & Hold after inception.',
    interpretation:
      'More frequent rebalancing keeps factor exposure fresh at the cost of potentially higher portfolio turnover and cost drag.',
  },
  missing_return_policy: {
    key: 'missing_return_policy',
    term: 'Missing Constituent Return Policy',
    category: 'Data Integrity Policy',
    shortText: 'Governs how periods with missing constituent market prices are handled without zero-filling.',
    meaning: 'Choose Exclude Missing (re-normalize active available constituents for that day/period) or Strict Require All (skip dates with any missing member).',
    interpretation:
      'Preserves mathematical validity by never silently substituting 0% return for missing trading data.',
  },
  ranking_factor: {
    key: 'ranking_factor',
    term: 'Strategy Ranking Factor',
    category: 'Strategy Config',
    shortText: 'Selects which point-in-time bank fundamental determines quantile membership at each rebalance.',
    meaning: 'Ranks eligible active banks solely using fundamental observations dated on or before each rebalance cutoff.',
    interpretation:
      'Ensures zero look-ahead leakage: banks only enter portfolios based on information already reported by that rebalance date.',
  },
  ranking_direction: {
    key: 'ranking_direction',
    term: 'Ranking Direction (`auto` / Highest / Lowest)',
    category: 'Strategy Config',
    shortText: 'Sets whether top-ranked buckets pick high or low values of the chosen factor.',
    meaning: 'Factor Default (`auto`) selects Highest First for profitability/growth/capital factors and Lowest First for GNPA, NNPA, and Cost-to-Income.',
    interpretation:
      'Allows explicit overrides—for instance testing Lowest First on P/B or P/E (value orientation) vs Highest First.',
  },
  quantile_config: {
    key: 'quantile_config',
    term: 'Quantile Count & Target Group',
    category: 'Strategy Config',
    shortText: 'Splits ranked constituents into equal-sized groups and selects which bucket the backtest holds.',
    meaning: 'Divides ranked banks into 2–5 quantiles at each rebalance; Target Group chooses whether to hold Q1, Q2, or the top quantile.',
    interpretation:
      'Larger quantile counts create more concentrated portfolios with fewer banks per bucket, requiring sufficient active banks on each date.',
  },
  weighting_scheme: {
    key: 'weighting_scheme',
    term: 'Constituent Weighting Scheme',
    category: 'Strategy Config',
    shortText: 'Chooses equal weighting within the selected quantile or user-supplied weights normalized across members.',
    meaning: 'Equal Weight assigns 1/N to each bank selected in the target quantile; Custom Weight scales user weights across active bucket members.',
    interpretation:
      'Shows how concentration vs diversification within the chosen factor group alters historical volatility and returns.',
  },
  rebalance_log: {
    key: 'rebalance_log',
    term: 'Rebalance Execution & Holdings Log',
    category: 'Backtest Audit Trail',
    shortText: 'Audits every historical rebalance date, selected constituents, traded turnover, and net period return.',
    meaning: 'Lists point-in-time constituent selection, turnover, transaction cost impact, gross return, and net return per rebalance period.',
    interpretation:
      'Enables full transparency to verify date alignment, constituent tenure eligibility, and look-ahead prevention.',
  },

  // ===== 5. STATISTICAL & ECONOMETRIC CONCEPTS =====
  panel_model_type: {
    key: 'panel_model_type',
    term: 'Panel Regression Specification',
    category: 'Econometrics',
    shortText: 'Controls whether unobserved bank-specific and/or time-period fixed effects are absorbed.',
    meaning: 'Choose Two-Way FE (bank + time effects), Bank FE, Time FE, or Pooled OLS with no fixed effects.',
    interpretation:
      'Fixed effects isolate within-bank or within-quarter variation from permanent bank differences and macro market cycles.',
  },
  return_horizon: {
    key: 'return_horizon',
    term: 'Subsequent Return Horizon',
    category: 'Dependent Variable',
    shortText: 'Selects which future return horizon (3M, 6M, or 12M raw or excess) serves as the regression target.',
    meaning: 'Maps point-in-time quarterly fundamentals to subsequent forward stock returns starting strictly after the filing date.',
    interpretation:
      'Longer horizons (12M) capture slower fundamental re-rating but create overlapping multi-quarter observation windows.',
  },
  se_covariance: {
    key: 'se_covariance',
    term: 'Standard Error Estimator',
    category: 'Statistical Inference',
    shortText: 'Determines how regression uncertainty and p-values account for heteroskedasticity or clustering.',
    meaning: 'Clustered SE groups residuals by bank; Robust (HC1) allows heteroskedasticity; Unadjusted assumes homoskedastic IID errors.',
    interpretation:
      'Robust or bank-clustered SEs are generally more conservative and appropriate in panel banking data than unadjusted IID SEs.',
  },
  regression_beta: {
    key: 'regression_beta',
    term: 'Regression Coefficient (β)',
    category: 'Econometric Estimate',
    shortText: 'Measures estimated partial association between a predictor and subsequent return holding other variables fixed.',
    meaning: 'Indicates expected change in the dependent return per 1-unit increase in that predictor within the specified fixed-effects model.',
    interpretation:
      'Represents conditional historical association, NOT causal proof; interpret alongside standard error, confidence interval, and scale of the predictor.',
  },
  std_error: {
    key: 'std_error',
    term: 'Standard Error (SE)',
    category: 'Statistical Inference',
    shortText: 'Measures estimation uncertainty around each regression coefficient (β).',
    meaning: 'Quantifies the expected sampling variability of the estimated β slope under the chosen covariance estimator.',
    interpretation:
      'Smaller standard errors relative to |β| yield larger t-statistics and tighter confidence intervals.',
  },
  t_statistic: {
    key: 't_statistic',
    term: 't-Statistic',
    category: 'Statistical Inference',
    shortText: 'Measures how many standard errors the estimated coefficient lies away from zero.',
    meaning: 'Computed as β / SE to test the null hypothesis that the true partial slope equals zero.',
    interpretation:
      'Larger |t| indicates stronger statistical evidence against a zero slope, though statistical precision depends on sample size and error clustering.',
    formula: 'β / SE',
  },
  p_value: {
    key: 'p_value',
    term: 'p-Value',
    category: 'Statistical Inference',
    shortText: 'Measures how compatible the observed t-statistic is with a null hypothesis of zero effect.',
    meaning: 'Probability of observing a test statistic at least as extreme as the estimate if the true partial coefficient were zero.',
    interpretation:
      'Low p-values (< 0.05) indicate statistical significance under model assumptions, which differs from economic magnitude or causal proof.',
  },
  fdr_q_value: {
    key: 'fdr_q_value',
    term: 'Benjamini-Hochberg FDR q-Value',
    category: 'Multiple-Testing Control',
    shortText: 'Controls the expected proportion of false discoveries when testing multiple predictors simultaneously.',
    meaning: 'Adjusts raw regression p-values for multiple hypothesis testing across all included predictors using Benjamini-Hochberg step-up.',
    interpretation:
      'A predictor with q < 0.10 survives multiple-testing control; raw p < 0.05 without low q may reflect data-mining luck.',
  },
  confidence_interval_95: {
    key: 'confidence_interval_95',
    term: '95% Confidence Interval (CI)',
    category: 'Statistical Inference',
    shortText: 'Gives the interval range around β consistent with the estimate at the 95% confidence level.',
    meaning: 'Constructed using the chosen standard error and reference t-distribution critical value.',
    interpretation:
      'Intervals excluding zero align with two-sided statistical significance at α = 0.05; wide intervals indicate high estimation uncertainty.',
  },
  within_r2: {
    key: 'within_r2',
    term: 'Within / Overall / Between R²',
    category: 'Model Fit',
    shortText: 'Measures the share of return variance explained by included predictors in each panel dimension.',
    meaning: 'Within R² captures variation after absorbing fixed effects; Overall R² reflects total panel fit; Between R² reflects cross-bank mean fit.',
    interpretation:
      'Forward equity return regressions typically exhibit low R² even when predictors are informative due to dominant market-wide noise.',
  },
  f_statistic: {
    key: 'f_statistic',
    term: 'Joint Model F-Statistic',
    category: 'Model Fit',
    shortText: 'Tests whether all slope predictors jointly have zero explanatory power in the model.',
    meaning: 'Evaluates overall joint significance of the slope vector against a restricted intercept/fixed-effects-only baseline.',
    interpretation:
      'Significant joint F-test suggests the predictor set collectively explains variation beyond fixed effects alone.',
  },
  descriptive_stats: {
    key: 'descriptive_stats',
    term: 'Dynamic Descriptive Statistics',
    category: 'Distributional Summary',
    shortText: 'Summarizes sample distribution, quartiles, missing counts, skewness, and excess kurtosis for filtered data.',
    meaning: 'Computed dynamically over valid non-null observations within the chosen date range and bank subset using sample std dev (ddof = 1).',
    interpretation:
      'Reveals skewness, extreme outliers, and missing observations before interpreting linear correlations or regressions.',
  },
  skewness_kurtosis: {
    key: 'skewness_kurtosis',
    term: 'Skewness & Excess Kurtosis',
    category: 'Distributional Shape',
    shortText: 'Measures distribution asymmetry (skewness) and tail heaviness relative to normal (excess kurtosis).',
    meaning: 'Skewness indicates left/right tail imbalance; Fisher excess kurtosis equals 0 for a normal distribution.',
    interpretation:
      'Strong skewness or high positive excess kurtosis signals heavy tails or outliers that can affect non-robust averages and OLS slopes.',
  },
  correlation_matrix: {
    key: 'correlation_matrix',
    term: 'Pairwise Correlation (Pearson r / Spearman ρ)',
    category: 'Association Diagnostic',
    shortText: 'Measures linear (Pearson) or rank-order (Spearman) co-movement using pairwise-complete observations.',
    meaning: 'Computes correlation separately for each pair with valid overlapping observations (`N`), avoiding empty matrices from listwise drops.',
    interpretation:
      'Correlation measures historical co-movement only—it does NOT imply causation; check pair sample size N when evaluating short ranges like 1Y.',
  },
  vif_tolerance: {
    key: 'vif_tolerance',
    term: 'Variance Inflation Factor (VIF) & Tolerance',
    category: 'Multicollinearity Diagnostic',
    shortText: 'Indicates how strongly each predictor is linearly explained by the other regression predictors.',
    meaning: 'Computed dynamically on the common complete predictor sample as 1 / (1 − R²_j); Tolerance equals 1 / VIF.',
    interpretation:
      'Higher VIF (often > 5 or 10) indicates collinear predictors that inflate standard errors and destabilize individual β estimates; ∞ denotes exact collinearity.',
    formula: 'VIF_j = 1 / (1 − R²_j) , Tolerance_j = 1 / VIF_j',
  },
  subperiod_robustness: {
    key: 'subperiod_robustness',
    term: 'Subperiod Regime Robustness',
    category: 'Stability Diagnostic',
    shortText: 'Re-estimates the chosen regression specification separately across market regimes to test parameter stability.',
    meaning: 'Splits observations into historical regimes (e.g., Pre-COVID, COVID, Post-COVID Recovery) using identical fixed-effects and SE settings.',
    interpretation:
      'Shows whether factor relationships hold consistently across macro cycles or reverse during credit stress regimes.',
  },

  // ===== 6. STOCK SCREENER & DATA PROVENANCE =====
  screener_snapshot: {
    key: 'screener_snapshot',
    term: 'Point-in-Time Screener Snapshot',
    category: 'Screener Methodology',
    shortText: 'Evaluates each bank using its latest reported quarter on or before the selected cutoff date.',
    meaning: 'Filters banks strictly using fundamentals available at `as_of_date` so historical screens do not leak future quarters.',
    interpretation:
      'Rows with unavailable/NULL values for an active numeric filter are excluded rather than silently coerced to zero.',
  },
  metric_bounds_filter: {
    key: 'metric_bounds_filter',
    term: 'Min / Max Numerical Bounds',
    category: 'Screener Filtering',
    shortText: 'Restricts screener results to banks with non-null reported ratios inside the chosen range.',
    meaning: 'Applies inclusive minimum and/or maximum bounds across profitability, asset quality, solvency, growth, valuation, and F-score.',
    interpretation:
      'Multiple bounds combine using logical AND; Min cannot exceed Max, and leaving inputs blank imposes no constraint.',
  },
  screener_active_only: {
    key: 'screener_active_only',
    term: 'Active NIFTY Bank Constituents Filter',
    category: 'Universe Control',
    shortText: 'Toggles between currently active index constituents and the full survivorship-bias-free panel.',
    meaning: 'When enabled, hides historically excluded banks (e.g., RBLBANK, YESBANK after index removal) from current screening.',
    interpretation:
      'Disable when conducting historical research to preserve survivorship-bias-free bank coverage.',
  },
  data_quality_score: {
    key: 'data_quality_score',
    term: 'Structural Data Quality Score',
    category: 'Data Integrity',
    shortText: 'Measures schema completeness, primary-key uniqueness, and point-in-time integrity checks.',
    meaning: 'Aggregates automated audit verification across observations, price alignment, and missing-key rules.',
    interpretation:
      'Confirms pipeline health and non-leakage alignment; distinct from fundamental financial quality of individual banks.',
  },
  survivorship_bias_control: {
    key: 'survivorship_bias_control',
    term: 'Survivorship Bias Control',
    category: 'Research Integrity',
    shortText: 'Includes banks removed from NIFTY Bank (such as YESBANK and RBLBANK) strictly during their historical tenure.',
    meaning: 'Prevents upward bias from studying only today’s surviving index winners by tracking exact inclusion and exclusion dates.',
    interpretation:
      'Excluded banks appear only within their active index membership window in historical tests and charts.',
  },
  lookahead_bias_control: {
    key: 'lookahead_bias_control',
    term: 'Point-in-Time / Look-Ahead Control',
    category: 'Research Integrity',
    shortText: 'Aligns every fundamental observation strictly to its public filing effective date (as_of_date).',
    meaning: 'Ensures portfolio sorts, screener snapshots, and forward returns never use financial results before they became publicly available.',
    interpretation:
      'Essential for realistic backtesting—returns begin strictly after each announcement/rebalance cutoff.',
  },
  panel_sha256: {
    key: 'panel_sha256',
    term: 'Panel SHA-256 Digest',
    category: 'Reproducibility',
    shortText: 'Cryptographic fingerprint uniquely identifying the active underlying panel dataset state.',
    meaning: 'Computes a deterministic SHA-256 hash over the served research dataset to verify immutability and reproducibility.',
    interpretation:
      'Identical digests confirm that analytics, regressions, and backtests ran against an unaltered dataset.',
  },
  provenance_mode: {
    key: 'provenance_mode',
    term: 'Active Dataset Provenance Mode',
    category: 'Data Source Governance',
    shortText: 'Identifies whether the active workspace serves the deterministic panel or public filings database.',
    meaning: 'Displays the origin, build mode, and ingestion scope of the active DuckDB panel.',
    interpretation:
      'Allows researchers to trace every number back to its underlying source registry.',
  },
  effective_date: {
    key: 'effective_date',
    term: 'Effective Filing Date (as_of_date)',
    category: 'Point-in-Time Timeline',
    shortText: 'Public availability date from which a reported quarter’s ratios are permitted in analysis.',
    meaning: 'Marks when quarterly financial results entered the point-in-time dataset rather than merely the fiscal quarter-end date.',
    interpretation:
      'Prevents premature trading or ranking on unannounced accounting numbers.',
  },
  isin: {
    key: 'isin',
    term: 'ISIN & Index Tenure',
    category: 'Security Reference',
    shortText: 'Unique International Securities Identification Number and verified NIFTY Bank inclusion dates.',
    meaning: 'Identifies the equity issue unambiguously across ticker changes and shows exact active index start/end dates.',
    interpretation:
      'Tracks continuous constituent identity across corporate events and index reconstitutions.',
  },
  unavailable_metric: {
    key: 'unavailable_metric',
    term: 'Unavailable / Missing Metric Policy',
    category: 'Missing-Data Transparency',
    shortText: 'Displays Unavailable when source data, denominator validity, or sample size cannot support a valid figure.',
    meaning: 'Preserves analytical integrity by refusing to fabricate values or silently coerce missing financial observations to zero.',
    interpretation:
      'Common when P/E encounters negative TTM earnings, volatility is zero, or short windows lack sufficient overlapping dates.',
  },
  analysis_date_range: {
    key: 'analysis_date_range',
    term: 'Global Analysis Date Window',
    category: 'Filter Control',
    shortText: 'Restricts charts, market comparisons, descriptive stats, and regressions to the selected start and end dates.',
    meaning: 'Synchronizes date bounds across Overview, Market Overview, Bank Explorer, and Statistical Research pages.',
    interpretation:
      'Shorter windows (such as 1Y) isolate recent conditions with fewer quarterly filings; wider windows cover full banking cycles.',
  },
  duplicate_keys: {
    key: 'duplicate_keys',
    term: 'Duplicate Panel Keys',
    category: 'Schema Integrity',
    shortText: 'Verifies uniqueness of every (symbol, as_of_date) observation pair across the database.',
    meaning: 'Scans the panel table to confirm no bank has conflicting duplicate fundamental records on the same effective date.',
    interpretation:
      'Zero duplicate keys prevents double-counting in panel regressions, averages, and portfolio sorts.',
  },
  anomalies_flagged: {
    key: 'anomalies_flagged',
    term: 'Flagged Financial Anomalies',
    category: 'Outlier Screening',
    shortText: 'Counts observations failing boundary or accounting consistency checks during ingestion audit.',
    meaning: 'Highlights extreme or potentially anomalous accounting ratios flagged by automated range validations.',
    interpretation:
      'Zero anomalies confirms all served observations passed range and structural audit gates.',
  },
  constituent_status: {
    key: 'constituent_status',
    term: 'Index Constituent Status (Active vs Excluded)',
    category: 'Universe Membership',
    shortText: 'Indicates whether a bank is currently an active NIFTY Bank member or historically excluded.',
    meaning: 'Tracks active vs excluded membership status relative to current NIFTY Bank index composition.',
    interpretation:
      'Excluded banks remain included within their historical tenure dates so backtests stay free of survivorship bias.',
  },
  reporting_period: {
    key: 'reporting_period',
    term: 'Fiscal Reporting Period',
    category: 'Accounting Timeline',
    shortText: 'Identifies the Indian fiscal quarter or financial year represented by each fundamental filing.',
    meaning: 'Maps filings to fiscal quarters (Q1 Apr–Jun, Q2 Jul–Sep, Q3 Oct–Dec, Q4 Jan–Mar) prior to announcement lag.',
    interpretation:
      'Paired with Effective Date (`as_of_date`) to ensure analysis never anticipates earnings before announcement.',
  },
  latest_close_price: {
    key: 'latest_close_price',
    term: 'Latest Adjusted Close Price (INR)',
    category: 'Market Pricing',
    shortText: 'Reports the latest closing share price adjusted for corporate actions within the selected window.',
    meaning: 'Uses dividend/split-adjusted closing prices in Indian Rupees (`₹`) aligned to the active analysis end date.',
    interpretation:
      'Adjusted close ensures price changes reflect economic returns rather than mechanical stock splits.',
  },
  periodic_returns: {
    key: 'periodic_returns',
    term: 'Periodic Index Returns',
    category: 'Market Return Series',
    shortText: 'Plots individual daily or monthly percentage index returns rather than cumulative wealth.',
    meaning: 'Displays single-period percentage swings in the NIFTY Bank index across time.',
    interpretation:
      'Highlights volatility clustering and extreme market sell-offs or relief rallies across cycles.',
  },
  benchmark_selection: {
    key: 'benchmark_selection',
    term: 'Comparison Benchmark Index',
    category: 'Benchmark Selection',
    shortText: 'Chooses either NIFTY Bank (^NSEBANK) or NIFTY 50 (^NSEI) to measure portfolio excess return.',
    meaning: 'Aligns benchmark dates identically to the portfolio observation dates before computing relative outperformance.',
    interpretation:
      'Compare against ^NSEBANK to isolate intra-sector bank selection skill, or ^NSEI to evaluate broader equity-market outperformance.',
  },
  screener_rank: {
    key: 'screener_rank',
    term: 'Screener Cross-Sectional Rank',
    category: 'Ranking Metric',
    shortText: 'Displays each bank’s sequential position within the full filtered and sorted screener result set.',
    meaning: 'Assigns rank #1, #2, … according to the active Sort column and ascending/descending order before pagination.',
    interpretation:
      'Remains stable across paginated pages so sorting order stays consistent from top to bottom.',
  },
};

export function getGlossaryEntry(key: string): GlossaryEntry | undefined {
  return GLOSSARY[key];
}
