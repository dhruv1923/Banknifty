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

export interface RegressionResponse {
  insufficient_data?: boolean;
  message?: string;
  model_type: string;
  dependent_variable: string;
  cov_type: string;
  nobs: number;
  num_entities: number;
  r_squared: number;
  r_squared_between: number | null;
  f_statistic: number | null;
  f_pvalue: number | null;
  coefficients: RegressionCoefficient[];
  vif?: Array<{
    Predictor: string;
    VIF: number | null;
    Tolerance: number | null;
    Flagged_High_Multicollinearity: boolean;
  }>;
}

export interface CorrelationResponse {
  method: 'pearson' | 'spearman';
  nobs: number;
  variables: string[];
  matrix: Array<Record<string, string | number | null>>;
  pvalues: Array<Record<string, string | number | null>>;
}

export interface PortfolioAnalysisResponse {
  factor_col: string;
  signal_inverted: boolean;
  transaction_cost_bps: number;
  risk_free_rate_annual_pct: number;
  num_quarters: number;
  strategies_summary: Array<{
    id: string;
    name: string;
    cumulative_return_pct: number | null;
    annualized_return_pct: number | null;
    volatility_pct: number | null;
    sharpe_ratio: number | null;
    max_drawdown_pct: number | null;
  }>;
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
    summary?: Array<{
      Portfolio: string;
      Mean_Return: number;
      Std_Dev: number;
      Sharpe_Ratio: number;
      Min_Return: number;
      Max_Return: number;
      T_Statistic: number | null;
      P_Value: number | null;
    }>;
  };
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
