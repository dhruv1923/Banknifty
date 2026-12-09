export type PageId =
  | 'overview'
  | 'market'
  | 'fundamentals'
  | 'explorer'
  | 'screener'
  | 'research'
  | 'portfolio'
  | 'provenance';

export interface DateRange {
  startDate: string;
  endDate: string;
}

export interface DatasetSummary {
  total_observations: number;
  unique_banks: number;
  unique_quarters?: number;
  sample_start: string;
  sample_end: string;
  data_sources?: string[];
  is_fixture_dataset?: boolean;
  variables_available?: string[];
}

export interface BenchmarkMetric {
  symbol: string;
  name: string;
  period_return_pct: number | null;
  annualized_return_pct: number | null;
  volatility_pct: number | null;
  max_drawdown_pct: number | null;
  sharpe_ratio: number | null;
  start_price: number | null;
  end_price: number | null;
  trading_days?: number;
  latest_date?: string;
}

export interface ConstituentMarketRow {
  symbol: string;
  company_name: string;
  active_from: string;
  active_to: string | null;
  is_active: boolean;
  data_available: boolean;
  start_date_actual?: string;
  end_date_actual?: string;
  start_price: number | null;
  end_price: number | null;
  period_return_pct: number | null;
  annualized_return_pct: number | null;
  volatility_pct: number | null;
  max_drawdown_pct: number | null;
  sharpe_ratio: number | null;
  benchmark_excess_pct: number | null;
}

export interface MarketOverviewResponse {
  available_range: { min_date: string; max_date: string };
  selected_range: { start_date: string; end_date: string };
  resolution: string;
  benchmarks: Record<string, BenchmarkMetric>;
  performance_series: Array<{
    date: string;
    nifty_bank_close: number;
    nifty_bank_idx: number;
    nifty_50_idx: number | null;
    ew_bank_idx: number;
  }>;
  monthly_returns: Array<{
    month: string;
    date: string;
    nifty_bank_return_pct: number | null;
    nifty_50_return_pct: number | null;
    ew_bank_return_pct: number | null;
  }>;
  daily_returns: Array<{
    date: string;
    nifty_bank_daily_pct: number | null;
    nifty_50_daily_pct: number | null;
    ew_bank_daily_pct: number | null;
  }>;
  constituents: ConstituentMarketRow[];
}

export interface FundamentalDefinition {
  category: string;
  variable_id: string;
  display_name: string;
  definition: string;
  formula: string;
  unit: string;
  frequency: string;
  expected_direction: string;
  higher_is_favorable: boolean | null;
}

export interface BankFundamentalRow {
  observation_id?: string;
  symbol: string;
  company_name?: string;
  active_from?: string;
  active_to?: string | null;
  is_active?: boolean;
  as_of_date: string;
  reporting_period: string;
  publication_date?: string | null;
  effective_date?: string | null;
  raw_source?: string | null;
  roa: number | null;
  roe: number | null;
  nim: number | null;
  gnpa_ratio: number | null;
  nnpa_ratio: number | null;
  provision_coverage_ratio: number | null;
  crar: number | null;
  casa_ratio: number | null;
  cost_to_income_ratio: number | null;
  loan_growth_yoy?: number | null;
  deposit_growth_yoy?: number | null;
  composite_f_score: number | null;
  pb_ratio?: number | null;
  pe_ratio?: number | null;
  future_3m_return: number | null;
  future_6m_return: number | null;
  future_12m_return: number | null;
  excess_12m_return: number | null;
  rank?: number;
}

export interface SectorTimeseriesRow {
  as_of_date: string;
  reporting_period: string;
  bank_count: number;
  avg_roa: number | null;
  avg_roe: number | null;
  avg_nim: number | null;
  avg_gnpa: number | null;
  avg_nnpa: number | null;
  avg_casa: number | null;
  avg_crar: number | null;
  avg_cost_to_income: number | null;
  avg_pcr?: number | null;
  avg_composite_score: number | null;
  avg_future_12m_return: number | null;
  avg_excess_12m_return: number | null;
}

export interface FundamentalsPanelResponse {
  latest_by_bank: BankFundamentalRow[];
  sector_timeseries: SectorTimeseriesRow[];
  observations: BankFundamentalRow[];
}

export interface BankDetailResponse {
  company: {
    company_id: string;
    symbol: string;
    isin?: string;
    company_name: string;
    sector: string;
    industry: string;
    active_from: string;
    active_to: string | null;
  };
  constituent_history: Array<{
    effective_from: string;
    effective_to: string | null;
    inclusion_date: string;
    exclusion_date: string | null;
    source: string;
    source_reference?: string;
  }>;
  fundamentals_history: BankFundamentalRow[];
  latest_fundamentals: BankFundamentalRow | null;
  price_metrics: {
    period_return_pct: number | null;
    annualized_return_pct: number | null;
    volatility_pct: number | null;
    max_drawdown_pct: number | null;
    sharpe_ratio: number | null;
    start_price: number | null;
    end_price: number | null;
  };
  price_series: Array<Record<string, string | number | null>>;
  price_resolution: string;
}

export interface RegressionCoefficient {
  variable: string;
  coefficient: number;
  std_err: number;
  t_stat: number;
  p_value: number;
  ci_lower: number;
  ci_upper: number;
  fdr_q_value?: number | null;
  fdr_significant?: boolean;
}

export interface VifRow {
  Predictor: string;
  VIF: number | null;
  Tolerance: number | null;
  Flagged_High_Multicollinearity: boolean;
  Nobs?: number;
  Estimable?: boolean;
  Status?: string;
}

export interface DescriptiveStatRow {
  Variable: string;
  Count: number;
  Missing: number;
  Mean: number | null;
  'Std Dev': number | null;
  Min: number | null;
  'Q25 (25%)': number | null;
  Median: number | null;
  'Q75 (75%)': number | null;
  Max: number | null;
  Skewness: number | null;
  Kurtosis: number | null;
  Status?: string;
  Entities?: number;
}

export interface SubperiodResult {
  regime?: string;
  label?: string;
  start_date?: string | null;
  end_date?: string | null;
  model_type?: string;
  dependent_variable?: string;
  cov_type?: string;
  total_rows?: number;
  nobs?: number;
  num_entities?: number;
  estimable?: boolean;
  status?: string;
  r_squared?: number | null;
  r_squared_type?: string;
  f_statistic?: number | null;
  f_pvalue?: number | null;
  coefficients?: RegressionCoefficient[];
  error?: string;
}

export interface RobustnessResponse {
  model_type?: string;
  dependent_variable?: string;
  cov_type?: string;
  predictors?: string[];
  start_date?: string | null;
  end_date?: string | null;
  symbols?: string[] | null;
  total_filtered_rows?: number;
  fdr_adjusted_pvalues?: {
    reject: boolean[];
    pvals_corrected: number[];
  };
  subperiods?: Record<string, SubperiodResult>;
}

export interface RegressionResponse {
  estimable?: boolean;
  insufficient_data?: boolean;
  message?: string;
  engine?: string;
  model_type: string;
  dependent_variable: string;
  cov_type: string;
  se_method?: string;
  nobs: number;
  num_entities: number;
  df_resid?: number;
  r_squared: number | null;
  r_squared_type?: string;
  r_squared_within?: number | null;
  r_squared_overall?: number | null;
  r_squared_between: number | null;
  adj_r_squared?: number | null;
  f_statistic: number | null;
  f_pvalue: number | null;
  coefficients: RegressionCoefficient[];
  vif?: VifRow[];
}

export interface CorrelationResponse {
  method: 'pearson' | 'spearman';
  start_date?: string | null;
  end_date?: string | null;
  symbols?: string[] | null;
  nobs: number;
  complete_cases?: number;
  variables: string[];
  matrix: Array<Record<string, string | number | null>>;
  pvalues: Array<Record<string, string | number | null>>;
  pair_counts?: Array<Record<string, string | number | null>>;
}

export interface ScreenerResponse {
  total_universe: number;
  matched_count: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
  out_of_range?: boolean;
  observation_date_max?: string | null;
  active_filters?: string[];
  pagination?: {
    page: number;
    page_size: number;
    matched_count: number;
    total_pages: number;
    has_next: boolean;
    has_prev: boolean;
    out_of_range: boolean;
    start_index: number;
    end_index: number;
  };
  bounds: Record<string, { min: number; max: number }>;
  results: BankFundamentalRow[];
}

export interface PortfolioStrategySummary {
  id: string;
  name: string;
  cumulative_return_pct: number | null;
  annualized_return_pct: number | null;
  gross_cumulative_return_pct?: number | null;
  gross_annualized_return_pct?: number | null;
  total_cost_drag_pct?: number | null;
  benchmark_excess_cumulative_pct?: number | null;
  benchmark_excess_cagr_pct?: number | null;
  volatility_pct: number | null;
  downside_deviation_pct?: number | null;
  sharpe_ratio: number | null;
  sortino_ratio?: number | null;
  mar_annual_pct?: number | null;
  sortino_status?: string | null;
  max_drawdown_pct: number | null;
  avg_rebalance_turnover_pct?: number | null;
  num_rebalances?: number;
  winning_periods?: number;
  losing_periods?: number;
  win_rate_pct?: number | null;
}

export interface PortfolioAnalysisResponse {
  factor_col: string;
  signal_inverted: boolean;
  transaction_cost_bps: number;
  risk_free_rate_annual_pct: number;
  mar_annual_pct?: number;
  num_quarters: number;
  strategies_summary: PortfolioStrategySummary[];
  cumulative_series: Array<{
    date: string;
    reporting_period: string;
    equal_weight_idx: number;
    tercile_3_idx: number;
    tercile_2_idx: number;
    tercile_1_idx: number;
    benchmark_idx: number;
    ew_drawdown_pct: number;
    t3_drawdown_pct: number;
    bm_drawdown_pct: number;
  }>;
  tercile_12m_excess_sort: {
    error?: string;
    num_periods?: number;
    inference?: {
      method: string | null;
      inference_available: boolean;
      hac_lags: number;
      holding_months: number | null;
      observation_interval_months: number | null;
      lag_rationale: string;
    };
    summary?: Array<{
      Portfolio: string;
      Mean_Return: number | null;
      Std_Dev: number | null;
      Sharpe_Ratio: number | null;
      Min_Return: number | null;
      Max_Return: number | null;
      Std_Error?: number | null;
      T_Statistic: number | null;
      P_Value: number | null;
      Inference_Available?: boolean | null;
      Inference_Method?: string | null;
      HAC_Lags?: number | null;
    }>;
  };
}

export interface RebalanceLogEntry {
  date: string;
  reporting_period: string;
  holdings_count: number;
  holdings: string;
  turnover_pct: number;
  traded_notional_pct: number;
  cost_drag_pct: number;
  gross_return_pct: number;
  net_return_pct: number;
  benchmark_return_pct: number;
  active_return_pct: number;
}

export interface CustomPortfolioResponse {
  estimable: boolean;
  message?: string;
  submitted_weights_pct: Record<string, number>;
  submitted_weight_sum_pct: number;
  effective_weights_pct: Record<string, number>;
  weights_normalized: boolean;
  rebalance_mode: 'quarterly' | 'buy_and_hold';
  missing_return_policy: 'strict' | 'renormalize_available';
  benchmark_symbol: string;
  transaction_cost_bps: number;
  risk_free_rate_annual_pct: number;
  mar_annual_pct: number;
  num_periods: number;
  skipped_periods: Array<{ date: string; reporting_period: string; reason: string; missing_symbols?: string[] }>;
  renormalized_periods: Array<{ date: string; reporting_period: string; missing_symbols: string[]; active_count: number }>;
  strategies_summary: PortfolioStrategySummary[];
  cumulative_series: Array<{
    date: string;
    reporting_period: string;
    custom_net_idx: number;
    custom_gross_idx: number;
    equal_weight_idx: number;
    benchmark_idx: number;
    custom_drawdown_pct: number;
    ew_drawdown_pct: number;
    bm_drawdown_pct: number;
  }>;
  constituent_exposures: Array<{
    symbol: string;
    target_weight_pct: number;
    avg_realized_weight_pct: number | null;
    final_drifted_weight_pct: number | null;
    periods_held: number;
    avg_quarterly_return_pct: number | null;
    avg_quarterly_contribution_pct: number | null;
  }>;
  rebalance_log: RebalanceLogEntry[];
}

export interface StrategyBacktestResponse {
  estimable: boolean;
  message?: string;
  config: {
    strategy_name: string;
    symbols: string[] | null;
    start_date: string | null;
    end_date: string | null;
    rebalance_frequency: string;
    return_horizon: string;
    ranking_factor: string;
    ranking_direction: string;
    signal_inverted: boolean;
    num_quantiles: number;
    selected_quantile: number;
    position_mode: string;
    weighting_scheme: string;
    weights_normalized: boolean;
    benchmark_symbol: string;
    transaction_cost_bps: number;
    mar_annual_pct: number;
  };
  num_rebalances: number;
  skipped_periods: Array<{ date: string; reporting_period: string; reason: string }>;
  strategies_summary: PortfolioStrategySummary[];
  quantile_summary: PortfolioStrategySummary[];
  cumulative_series: Array<{
    date: string;
    reporting_period: string;
    strategy_net_idx: number;
    strategy_gross_idx: number;
    equal_weight_idx: number;
    benchmark_idx: number;
    strategy_drawdown_pct: number;
    ew_drawdown_pct: number;
    bm_drawdown_pct: number;
  }>;
  constituent_exposures: Array<{
    symbol: string;
    periods_held: number;
    holding_frequency_pct: number;
    avg_weight_when_held_pct: number;
    avg_period_return_pct: number;
  }>;
  rebalance_log: RebalanceLogEntry[];
}

export interface DataSourceItem {
  id: string;
  name: string;
  provider: string;
  scope: string;
  frequency: string;
  format: string;
  bias_mitigation: string;
  status: string;
  records: string;
  confidence: number;
}
