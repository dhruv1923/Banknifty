import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { BarChart3, RotateCcw, ShieldCheck } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fetchApi, formatNum, formatVarLabel } from '../api';
import { InfoIcon, PermanentExplanation, TermLabel } from '../components/HelpTooltip';
import { getGlossaryEntry } from '../data/glossary';
import { AccessibleChart, EmptyState, ErrorState, KpiCard, LoadingState } from '../components/ui';
import type {
  CorrelationResponse,
  DateRange,
  DescriptiveStatRow,
  RegressionResponse,
  RobustnessResponse,
  VifRow,
} from '../types';

const DEFAULT_PREDICTORS = ['roa', 'nim', 'nnpa_ratio', 'crar', 'casa_ratio'];
const ALL_PREDICTOR_OPTIONS = [
  'roa',
  'roe',
  'nim',
  'gnpa_ratio',
  'nnpa_ratio',
  'provision_coverage_ratio',
  'crar',
  'casa_ratio',
  'cost_to_income_ratio',
  'composite_f_score',
];

const MODEL_LABELS: Record<string, string> = {
  twoway_fe: 'Two-Way FE',
  bank_fe: 'Bank FE',
  time_fe: 'Time FE',
  pooled_ols: 'Pooled OLS',
};

export function StatisticalResearchPage({ dateRange }: { dateRange: DateRange }) {
  const [corrMethod, setCorrMethod] = useState<'pearson' | 'spearman'>('pearson');
  const [modelType, setModelType] = useState<string>('twoway_fe');
  const [horizon, setHorizon] = useState<string>('excess_12m_return');
  const [covType, setCovType] = useState<string>('clustered');
  const [selectedPredictors, setSelectedPredictors] = useState<string[]>(DEFAULT_PREDICTORS);
  const [selectedSymbols, setSelectedSymbols] = useState<string[]>([]);
  const [universeBanks, setUniverseBanks] = useState<Array<{ symbol: string; company_name: string }>>([]);

  const [corrData, setCorrData] = useState<CorrelationResponse | null>(null);
  const [descData, setDescData] = useState<DescriptiveStatRow[] | null>(null);
  const [regData, setRegData] = useState<RegressionResponse | null>(null);
  const [vifData, setVifData] = useState<VifRow[]>([]);
  const [robustness, setRobustness] = useState<RobustnessResponse | null>(null);

  const [loadingReg, setLoadingReg] = useState(true);
  const [loadingDesc, setLoadingDesc] = useState(true);
  const [loadingCorr, setLoadingCorr] = useState(true);

  const [regError, setRegError] = useState<string | null>(null);
  const [descError, setDescError] = useState<string | null>(null);
  const [corrError, setCorrError] = useState<string | null>(null);

  const symbolsParam = useMemo(
    () => (selectedSymbols.length > 0 ? selectedSymbols.join(',') : undefined),
    [selectedSymbols]
  );
  const predictorsParam = useMemo(
    () => selectedPredictors.join(','),
    [selectedPredictors]
  );

  useEffect(() => {
    let active = true;
    fetchApi<Array<{ symbol: string; company_name: string }>>('/universe')
      .then((rows) => {
        if (active) setUniverseBanks(rows);
      })
      .catch(() => {
        if (active) setUniverseBanks([]);
      });
    return () => {
      active = false;
    };
  }, []);

  const loadDescriptive = useCallback(async () => {
    setLoadingDesc(true);
    setDescError(null);
    setDescData(null);
    try {
      const res = await fetchApi<DescriptiveStatRow[]>('/statistics/descriptive', {
        include_returns: true,
        symbols: symbolsParam,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      });
      setDescData(res);
    } catch (err) {
      setDescError(err instanceof Error ? err.message : 'Failed to compute descriptive statistics');
    } finally {
      setLoadingDesc(false);
    }
  }, [symbolsParam, dateRange.startDate, dateRange.endDate]);

  const loadCorrelation = useCallback(async () => {
    setLoadingCorr(true);
    setCorrError(null);
    setCorrData(null);
    try {
      const res = await fetchApi<CorrelationResponse>('/statistics/correlation', {
        method: corrMethod,
        include_returns: true,
        symbols: symbolsParam,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      });
      setCorrData(res);
    } catch (err) {
      setCorrError(err instanceof Error ? err.message : 'Failed to compute correlations');
    } finally {
      setLoadingCorr(false);
    }
  }, [corrMethod, symbolsParam, dateRange.startDate, dateRange.endDate]);

  const loadRegression = useCallback(async () => {
    setLoadingReg(true);
    setRegError(null);
    setRegData(null);
    setVifData([]);
    setRobustness(null);
    try {
      const regParams = {
        model_type: modelType,
        dependent_var: horizon,
        cov_type: covType,
        predictors: predictorsParam,
        symbols: symbolsParam,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      };

      const vifParams = {
        predictors: predictorsParam,
        dependent_var: horizon,
        symbols: symbolsParam,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      };

      const [rRes, vRes, robRes] = await Promise.all([
        fetchApi<RegressionResponse>('/econometrics/regression', regParams),
        fetchApi<VifRow[]>('/statistics/vif', vifParams),
        fetchApi<RobustnessResponse>('/econometrics/robustness', regParams),
      ]);
      setRegData(rRes);
      setVifData(vRes);
      setRobustness(robRes);
    } catch (err) {
      setRegError(err instanceof Error ? err.message : 'Failed to estimate panel regression');
    } finally {
      setLoadingReg(false);
    }
  }, [modelType, horizon, covType, predictorsParam, symbolsParam, dateRange.startDate, dateRange.endDate]);

  useEffect(() => {
    loadDescriptive();
  }, [loadDescriptive]);

  useEffect(() => {
    loadCorrelation();
  }, [loadCorrelation]);

  useEffect(() => {
    loadRegression();
  }, [loadRegression]);

  const togglePredictor = (pred: string) => {
    setSelectedPredictors((prev) => {
      if (prev.includes(pred)) {
        if (prev.length <= 1) return prev;
        return prev.filter((p) => p !== pred);
      }
      return [...prev, pred];
    });
  };

  const toggleSymbol = (sym: string) => {
    setSelectedSymbols((prev) =>
      prev.includes(sym) ? prev.filter((s) => s !== sym) : [...prev, sym]
    );
  };

  const vifRows = vifData.length > 0 ? vifData : regData?.vif || [];
  const highVifCount = vifRows.filter((v) => v.Flagged_High_Multicollinearity).length;

  // Determine the best non-null return variable for the correlation bar chart
  // so shorter horizons (like 1Y where 12M forward returns are unrealized) remain informative.
  const activeCorrReturnVar = useMemo(() => {
    if (!corrData || corrData.variables.length === 0) return 'excess_12m_return';
    const candidates = [
      horizon,
      'excess_12m_return',
      'future_12m_return',
      'excess_6m_return',
      'future_6m_return',
      'excess_3m_return',
      'future_3m_return',
    ].filter((v) => corrData.variables.includes(v));

    for (const candidate of candidates) {
      const hasValidPair = corrData.matrix.some(
        (m) => !String(m.variable).includes('return') && m[candidate] !== null && m[candidate] !== undefined
      );
      if (hasValidPair) return candidate;
    }
    return candidates[0] || 'excess_12m_return';
  }, [corrData, horizon]);

  const returnCorrSummary = useMemo(() => {
    return (corrData?.variables || [])
      .filter((v) => !v.includes('return'))
      .map((v) => {
        const row = corrData?.matrix.find((m) => m.variable === v);
        const pRow = corrData?.pvalues.find((m) => m.variable === v);
        const cRow = corrData?.pair_counts?.find((m) => m.variable === v);
        return {
          variable: formatVarLabel(v),
          corr: row ? (row[activeCorrReturnVar] as number | null) : null,
          pval: pRow ? (pRow[activeCorrReturnVar] as number | null) : null,
          pair_n: cRow ? (cRow[activeCorrReturnVar] as number | null) : null,
        };
      });
  }, [corrData, activeCorrReturnVar]);

  const corrReturnHasData = returnCorrSummary.some((item) => item.corr !== null);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Regression Specification Controls */}
      <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap', marginBottom: '0.9rem' }}>
          <div>
            <h2 style={{ fontSize: '1.1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <BarChart3 size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
              Econometric & Statistical Research Engine
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
              Dynamic point-in-time panel estimation, summary statistics, pairwise correlations, VIF diagnostics, and regime robustness.
            </p>
          </div>
          <span className="badge badge-positive">
            <ShieldCheck size={13} aria-hidden="true" />
            Effective Date &le; Formation Date Enforced
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '0.85rem', marginBottom: '0.9rem' }}>
          <div className="field-group">
            <label htmlFor="reg-model-type" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
              <span>Econometric Model</span>
              <InfoIcon termKey="panel_model_type" />
            </label>
            <select
              id="reg-model-type"
              className="select"
              value={modelType}
              onChange={(e) => setModelType(e.target.value)}
            >
              <option value="twoway_fe">Two-Way Fixed Effects (Bank + Time)</option>
              <option value="bank_fe">Bank Fixed Effects (Within)</option>
              <option value="time_fe">Time Fixed Effects (Cross-Sectional)</option>
              <option value="pooled_ols">Pooled OLS Regression</option>
            </select>
          </div>

          <div className="field-group">
            <label htmlFor="reg-horizon" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
              <span>Subsequent Return Horizon</span>
              <InfoIcon termKey="return_horizon" />
            </label>
            <select
              id="reg-horizon"
              className="select"
              value={horizon}
              onChange={(e) => setHorizon(e.target.value)}
            >
              <option value="excess_12m_return">12M Benchmark-Excess Return</option>
              <option value="future_12m_return">12M Total Return</option>
              <option value="excess_6m_return">6M Benchmark-Excess Return</option>
              <option value="future_6m_return">6M Total Return</option>
              <option value="excess_3m_return">3M Benchmark-Excess Return</option>
              <option value="future_3m_return">3M Total Return</option>
            </select>
          </div>

          <div className="field-group">
            <label htmlFor="reg-cov-type" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
              <span>Standard Error Covariance</span>
              <InfoIcon termKey="se_covariance" />
            </label>
            <select
              id="reg-cov-type"
              className="select"
              value={covType}
              onChange={(e) => setCovType(e.target.value)}
            >
              <option value="clustered">Bank-Clustered Robust SE</option>
              <option value="robust">Heteroskedasticity-Consistent (HC3)</option>
              <option value="unadjusted">Classical OLS Standard Errors</option>
            </select>
          </div>
        </div>

        {/* Predictor Selection */}
        <div style={{ marginBottom: '0.85rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem', gap: '0.5rem', flexWrap: 'wrap' }}>
            <span className="field-label" style={{ marginBottom: 0, display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
              <span>Regression &amp; VIF Predictors ({selectedPredictors.length} selected)</span>
              <InfoIcon termKey="vif_tolerance" />
            </span>
            <button
              type="button"
              className="btn-tab"
              onClick={() => setSelectedPredictors(DEFAULT_PREDICTORS)}
              style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.75rem' }}
            >
              <RotateCcw size={12} aria-hidden="true" /> Reset Default 5
            </button>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
            {ALL_PREDICTOR_OPTIONS.map((pred) => {
              const active = selectedPredictors.includes(pred);
              return (
                <button
                  key={pred}
                  type="button"
                  aria-pressed={active}
                  onClick={() => togglePredictor(pred)}
                  className={`badge ${active ? 'badge-accent' : ''}`}
                  style={{
                    cursor: 'pointer',
                    border: '1px solid var(--border)',
                    opacity: active ? 1 : 0.65,
                  }}
                >
                  {formatVarLabel(pred).replace(' (%)', '')}
                </button>
              );
            })}
          </div>
        </div>

        {/* Bank Subset Filter */}
        {universeBanks.length > 0 && (
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem', gap: '0.5rem', flexWrap: 'wrap' }}>
              <span className="field-label" style={{ marginBottom: 0 }}>
                Bank Filter ({selectedSymbols.length === 0 ? `All ${universeBanks.length} Banks` : `${selectedSymbols.length} Selected`})
              </span>
              {selectedSymbols.length > 0 && (
                <button
                  type="button"
                  className="btn-tab"
                  onClick={() => setSelectedSymbols([])}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.75rem' }}
                >
                  <RotateCcw size={12} aria-hidden="true" /> All Banks
                </button>
              )}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
              {universeBanks.map((bank) => {
                const active = selectedSymbols.includes(bank.symbol);
                return (
                  <button
                    key={bank.symbol}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleSymbol(bank.symbol)}
                    className={`badge ${active ? 'badge-positive' : ''}`}
                    style={{
                      cursor: 'pointer',
                      border: '1px solid var(--border)',
                      opacity: selectedSymbols.length === 0 || active ? 1 : 0.6,
                    }}
                    title={bank.company_name}
                  >
                    {bank.symbol.replace('.NS', '')}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {regError && <ErrorState message={regError} onRetry={loadRegression} />}

      {/* Regression KPIs & Table */}
      {loadingReg ? (
        <LoadingState message="Estimating panel regression coefficients and robust standard errors..." />
      ) : regData?.insufficient_data ? (
        <EmptyState
          title="Insufficient Observations for Panel Estimation"
          description={regData.message || 'Widen the date range, include more banks, or select a shorter return horizon (e.g. 3M) to run panel estimation.'}
        />
      ) : (
        regData && (
          <>
            <div className="kpi-grid">
              <KpiCard
                label="Observations / Entities"
                value={`${regData.nobs} obs`}
                subtext={`${regData.num_entities} NIFTY Bank constituent${regData.num_entities === 1 ? '' : 's'}`}
                helpKey="panel_model_type"
                helpSummary="Total complete bank-quarter panel observations entering regression estimation."
              />
              <KpiCard
                label={regData.r_squared_type === 'overall' || regData.model_type === 'pooled_ols' ? 'Overall R-Squared' : 'Within R-Squared'}
                value={regData.r_squared !== null && regData.r_squared !== undefined ? `${(regData.r_squared * 100).toFixed(2)}%` : 'Unavailable'}
                subtext={
                  regData.r_squared_between !== null
                    ? `Between R²: ${(regData.r_squared_between * 100).toFixed(2)}%`
                    : 'Model goodness of fit'
                }
                tone="accent"
                helpKey="within_r2"
              />
              <KpiCard
                label="Joint F-Statistic"
                value={regData.f_statistic !== null ? regData.f_statistic.toFixed(3) : 'Unavailable'}
                subtext={regData.f_pvalue !== null ? `Model p-value: ${regData.f_pvalue.toFixed(6)}` : ''}
                tone={regData.f_pvalue !== null && regData.f_pvalue < 0.05 ? 'positive' : 'neutral'}
                helpKey="f_statistic"
              />
              <KpiCard
                label="Significant Predictors (5%)"
                value={String(regData.coefficients.filter((c) => c.variable !== 'const' && c.p_value < 0.05).length)}
                subtext={
                  highVifCount > 0
                    ? `${highVifCount} predictor(s) show high VIF (>5)`
                    : 'All estimated VIF < 5.0'
                }
                helpKey="p_value"
              />
            </div>

            <div className="grid-asymmetric">
              <div className="panel">
                <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <span>Regression Coefficient Estimates ({regData.model_type.toUpperCase()})</span>
                  <InfoIcon termKey="regression_beta" />
                </h3>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
                  Dependent variable: <span className="mono">{regData.dependent_variable}</span> &bull; Covariance:{' '}
                  <span className="mono">{regData.se_method || regData.cov_type}</span>
                  {regData.engine ? (
                    <>
                      {' '}&bull; Engine: <span className="mono">{regData.engine}</span>
                    </>
                  ) : null}
                </p>
                <PermanentExplanation termKey="regression_beta" />
                <div className="table-wrap" style={{ marginTop: '0.65rem' }}>
                  <table className="data-table">
                    <caption className="sr-only">Panel regression coefficients, standard errors, p-values, and FDR q-values</caption>
                    <thead>
                      <tr>
                        <th scope="col">Regressor</th>
                        <th scope="col"><TermLabel label="Beta (β)" termKey="regression_beta" /></th>
                        <th scope="col"><TermLabel label="Std Error" termKey="std_error" /></th>
                        <th scope="col"><TermLabel label="t-Stat" termKey="t_statistic" /></th>
                        <th scope="col"><TermLabel label="p-Value" termKey="p_value" /></th>
                        <th scope="col"><TermLabel label="FDR q-Val" termKey="fdr_q_value" /></th>
                        <th scope="col"><TermLabel label="95% CI" termKey="confidence_interval_95" /></th>
                        <th scope="col"><TermLabel label="Inference" termKey="p_value" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {regData.coefficients.map((c) => (
                        <tr key={c.variable}>
                          <td style={{ fontWeight: 700 }}>
                            <span className="term-label-wrap">
                              <span>{formatVarLabel(c.variable)}</span>
                              {getGlossaryEntry(c.variable) && <InfoIcon termKey={c.variable} />}
                            </span>
                          </td>
                          <td
                            className="mono"
                            style={{
                              color: c.coefficient >= 0 ? 'var(--positive)' : 'var(--negative)',
                              fontWeight: 700,
                            }}
                          >
                            {c.coefficient >= 0 ? '+' : ''}
                            {c.coefficient.toFixed(4)}
                          </td>
                          <td className="mono">{c.std_err.toFixed(4)}</td>
                          <td className="mono">{c.t_stat.toFixed(2)}</td>
                          <td className="mono" style={{ fontWeight: c.p_value < 0.05 ? 700 : 400 }}>
                            {c.p_value.toFixed(4)}
                          </td>
                          <td className="mono">
                            {c.fdr_q_value !== null && c.fdr_q_value !== undefined ? c.fdr_q_value.toFixed(4) : '—'}
                          </td>
                          <td className="mono" style={{ fontSize: '0.78rem' }}>
                            [{c.ci_lower.toFixed(3)}, {c.ci_upper.toFixed(3)}]
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                c.p_value < 0.01 ? 'badge-positive' : c.p_value < 0.05 ? 'badge-accent' : 'badge'
                              }`}
                            >
                              {c.p_value < 0.01 ? 'p < 0.01 ***' : c.p_value < 0.05 ? 'p < 0.05 **' : 'Not Sig.'}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <AccessibleChart
                title="Regressor Coefficient Magnitude (β)"
                helpKey="regression_beta"
                description="Horizontal comparison of estimated slope coefficients; teal bars denote statistical significance at p < 0.05."
                height={270}
                tableData={regData.coefficients}
                tableColumns={[
                  { key: 'variable', label: 'Variable' },
                  { key: 'coefficient', label: 'Beta' },
                  { key: 'p_value', label: 'p-Value' },
                ]}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={regData.coefficients
                      .filter((c) => c.variable !== 'const')
                      .map((c) => ({ ...c, label: formatVarLabel(c.variable) }))}
                    layout="vertical"
                    margin={{ top: 8, right: 20, left: 10, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                    <XAxis type="number" stroke="var(--chart-axis)" fontSize={11} />
                    <YAxis type="category" dataKey="label" stroke="var(--chart-axis)" fontSize={11} width={110} />
                    <Tooltip
                      formatter={(val: unknown) => [Number(val).toFixed(4), 'Coefficient (β)']}
                      contentStyle={{
                        background: 'var(--chart-tooltip-bg)',
                        border: '1px solid var(--chart-tooltip-border)',
                        borderRadius: 8,
                        color: 'var(--text-primary)',
                      }}
                    />
                    <ReferenceLine x={0} stroke="var(--text-muted)" />
                    <Bar dataKey="coefficient" radius={[0, 4, 4, 0]}>
                      {regData.coefficients
                        .filter((c) => c.variable !== 'const')
                        .map((c, idx) => (
                          <Cell key={idx} fill={c.p_value < 0.05 ? '#14b8a6' : c.coefficient < 0 ? '#fb7185' : '#38bdf8'} />
                        ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </AccessibleChart>
            </div>
          </>
        )
      )}

      {/* Dynamic Descriptive Statistics */}
      <div className="panel">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.85rem' }}>
          <div>
            <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
              <span>Descriptive Statistics ({dateRange.startDate} to {dateRange.endDate})</span>
              <InfoIcon termKey="descriptive_stats" />
            </h3>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              Sample moments across selected banks and dates (sample Std Dev with ddof=1; excess Fisher Kurtosis).
            </p>
          </div>
          <span className="badge badge-accent">
            {selectedSymbols.length === 0 ? 'All Selected Universe' : `${selectedSymbols.length} Bank(s)`}
          </span>
        </div>

        {descError && <ErrorState message={descError} onRetry={loadDescriptive} />}

        {loadingDesc ? (
          <LoadingState message="Computing descriptive statistics..." />
        ) : descData && descData.length > 0 ? (
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Dynamic descriptive statistics for selected bank-quarter observations</caption>
              <thead>
                <tr>
                  <th scope="col">Variable</th>
                  <th scope="col"><TermLabel label="Count" termKey="descriptive_stats" /></th>
                  <th scope="col"><TermLabel label="Missing" termKey="unavailable_metric" /></th>
                  <th scope="col"><TermLabel label="Mean" termKey="descriptive_stats" /></th>
                  <th scope="col"><TermLabel label="Std Dev" termKey="descriptive_stats" /></th>
                  <th scope="col">Min</th>
                  <th scope="col">Q25</th>
                  <th scope="col">Median</th>
                  <th scope="col">Q75</th>
                  <th scope="col">Max</th>
                  <th scope="col"><TermLabel label="Skewness" termKey="skewness_kurtosis" /></th>
                  <th scope="col"><TermLabel label="Kurtosis" termKey="skewness_kurtosis" /></th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {descData.map((row) => (
                  <tr key={row.Variable}>
                    <td style={{ fontWeight: 700 }}>
                      <span className="term-label-wrap">
                        <span>{formatVarLabel(row.Variable)}</span>
                        {getGlossaryEntry(row.Variable) && <InfoIcon termKey={row.Variable} />}
                      </span>
                    </td>
                    <td className="mono">{row.Count}</td>
                    <td className="mono">{row.Missing}</td>
                    <td className="mono">{row.Mean !== null ? row.Mean.toFixed(3) : '—'}</td>
                    <td className="mono">{row['Std Dev'] !== null ? row['Std Dev'].toFixed(3) : '—'}</td>
                    <td className="mono">{row.Min !== null ? row.Min.toFixed(3) : '—'}</td>
                    <td className="mono">{row['Q25 (25%)'] !== null ? row['Q25 (25%)'].toFixed(3) : '—'}</td>
                    <td className="mono">{row.Median !== null ? row.Median.toFixed(3) : '—'}</td>
                    <td className="mono">{row['Q75 (75%)'] !== null ? row['Q75 (75%)'].toFixed(3) : '—'}</td>
                    <td className="mono">{row.Max !== null ? row.Max.toFixed(3) : '—'}</td>
                    <td className="mono">{row.Skewness !== null ? row.Skewness.toFixed(3) : '—'}</td>
                    <td className="mono">{row.Kurtosis !== null ? row.Kurtosis.toFixed(3) : '—'}</td>
                    <td>
                      <span
                        className={`badge ${
                          row.Count === 0
                            ? 'badge-negative'
                            : row.Status === 'OK'
                            ? 'badge-positive'
                            : 'badge-accent'
                        }`}
                      >
                        {row.Status || (row.Count > 0 ? 'OK' : 'No data')}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          !descError && (
            <EmptyState
              title="No Descriptive Statistics Available"
              description="No observations matched the active bank and date filters."
            />
          )
        )}
      </div>

      {/* Correlation Section (Pairwise Pearson & Spearman) */}
      <div className="panel">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '0.75rem',
            marginBottom: '0.9rem',
          }}
        >
          <div>
            <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
              <span>Pairwise Correlation Matrix ({corrMethod === 'pearson' ? 'Pearson Linear' : 'Spearman Rank'})</span>
              <InfoIcon termKey="correlation_matrix" />
            </h3>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              Pairwise complete correlations across ratios and forward returns ({corrData?.nobs ?? 0} filtered rows; complete-all-variables = {corrData?.complete_cases ?? 0}).
            </p>
            <PermanentExplanation termKey="correlation_matrix" />
          </div>
          <div role="tablist" aria-label="Correlation method" style={{ display: 'flex', gap: '0.3rem' }}>
            <button
              type="button"
              role="tab"
              aria-selected={corrMethod === 'pearson'}
              className="btn-tab"
              onClick={() => setCorrMethod('pearson')}
            >
              Pearson (r)
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={corrMethod === 'spearman'}
              className="btn-tab"
              onClick={() => setCorrMethod('spearman')}
            >
              Spearman (&rho;)
            </button>
          </div>
        </div>

        {corrError && <ErrorState message={corrError} onRetry={loadCorrelation} />}

        {loadingCorr ? (
          <LoadingState message="Computing pairwise correlation matrix..." />
        ) : corrData && corrData.nobs > 0 ? (
          <>
            {/* Quick Fundamental vs Realized Forward Return Bar */}
            {corrReturnHasData ? (
              <div style={{ marginBottom: '1rem' }}>
                <AccessibleChart
                  title={`${corrMethod === 'pearson' ? 'Pearson' : 'Spearman'} Correlation with ${formatVarLabel(activeCorrReturnVar)}`}
                  description={
                    activeCorrReturnVar !== horizon
                      ? `Displayed against ${formatVarLabel(activeCorrReturnVar)} because ${formatVarLabel(horizon)} lacks realized forward observations in this date window.`
                      : `Bivariate correlation between each banking ratio and ${formatVarLabel(activeCorrReturnVar)}.`
                  }
                  height={230}
                  tableData={returnCorrSummary}
                  tableColumns={[
                    { key: 'variable', label: 'Fundamental Ratio' },
                    { key: 'corr', label: `${corrMethod === 'pearson' ? 'Pearson r' : 'Spearman ρ'}` },
                    { key: 'pval', label: 'p-Value' },
                    { key: 'pair_n', label: 'Pair Obs' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={returnCorrSummary} margin={{ top: 8, right: 14, left: 0, bottom: 24 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="variable" stroke="var(--chart-axis)" fontSize={10} angle={-22} textAnchor="end" interval={0} height={54} />
                      <YAxis stroke="var(--chart-axis)" fontSize={11} domain={[-1, 1]} />
                      <Tooltip
                        formatter={(val: unknown) => [
                          val !== null && val !== undefined ? Number(val).toFixed(4) : 'Unavailable',
                          corrMethod === 'pearson' ? 'Pearson r' : 'Spearman ρ',
                        ]}
                        contentStyle={{
                          background: 'var(--chart-tooltip-bg)',
                          border: '1px solid var(--chart-tooltip-border)',
                          borderRadius: 8,
                          color: 'var(--text-primary)',
                        }}
                      />
                      <ReferenceLine y={0} stroke="var(--text-muted)" />
                      <Bar dataKey="corr" radius={[3, 3, 0, 0]}>
                        {returnCorrSummary.map((item, idx) => (
                          <Cell key={idx} fill={(item.corr ?? 0) >= 0 ? '#14b8a6' : '#fb7185'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </AccessibleChart>
              </div>
            ) : (
              <div style={{ marginBottom: '0.85rem', fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                Forward return correlations require at least 3 non-constant paired observations; fundamental-vs-fundamental pairs remain shown below.
              </div>
            )}

            {/* Full Pairwise Correlation Table */}
            <div className="table-wrap">
              <table className="data-table">
                <caption className="sr-only">Full pairwise correlation matrix with pairwise observation counts</caption>
                <thead>
                  <tr>
                    <th scope="col">Variable</th>
                    {corrData.variables.map((v) => (
                      <th scope="col" key={v}>{formatVarLabel(v).replace(' (%)', '')}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {corrData.matrix.map((row) => {
                    const varKey = String(row.variable);
                    const pRow = corrData.pvalues.find((p) => String(p.variable) === varKey);
                    const countRow = corrData.pair_counts?.find((c) => String(c.variable) === varKey);
                    return (
                      <tr key={varKey}>
                        <td style={{ fontWeight: 700 }}>{formatVarLabel(varKey)}</td>
                        {corrData.variables.map((colVar) => {
                          const val = row[colVar] as number | null;
                          const pVal = pRow ? (pRow[colVar] as number | null) : null;
                          const pairCnt = countRow ? (countRow[colVar] as number | null) : null;
                          const strongPos = val !== null && val >= 0.6 && colVar !== varKey;
                          const strongNeg = val !== null && val <= -0.6;
                          return (
                            <td
                              key={colVar}
                              className="mono"
                              title={`n=${pairCnt ?? '—'}${pVal !== null ? `, p=${pVal.toFixed(4)}` : ''}`}
                              style={{
                                fontWeight: strongPos || strongNeg ? 700 : 400,
                                color: strongPos
                                  ? 'var(--positive)'
                                  : strongNeg
                                  ? 'var(--negative)'
                                  : 'var(--text-primary)',
                                background: strongPos
                                  ? 'var(--positive-bg)'
                                  : strongNeg
                                  ? 'var(--negative-bg)'
                                  : undefined,
                              }}
                            >
                              {val !== null ? (
                                <span>
                                  {val.toFixed(2)}
                                  {pairCnt !== null && pairCnt < corrData.nobs ? (
                                    <span style={{ display: 'block', fontSize: '0.68rem', color: 'var(--text-muted)' }}>
                                      n={pairCnt}
                                    </span>
                                  ) : null}
                                </span>
                              ) : (
                                <span style={{ color: 'var(--text-muted)' }}>
                                  —
                                  {pairCnt !== null ? (
                                    <span style={{ display: 'block', fontSize: '0.68rem' }}>n={pairCnt}</span>
                                  ) : null}
                                </span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          !corrError && (
            <EmptyState
              title="No Observations in Selected Correlation Filter"
              description="Widen the date range or include additional banks to compute pairwise correlations."
            />
          )
        )}
      </div>

      {/* VIF & Subperiod Robustness */}
      <div className="grid-2">
        <div className="panel">
          <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.25rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
            <span>Multicollinearity Diagnostics (VIF)</span>
            <InfoIcon termKey="vif_tolerance" />
          </h3>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
            Aligned to selected predictors, bank filter, and return horizon; VIF &lt; 5.0 indicates low collinearity.
          </p>
          <PermanentExplanation termKey="vif_tolerance" />
          {vifRows.length > 0 ? (
            <div className="table-wrap" style={{ marginTop: '0.65rem' }}>
              <table className="data-table">
                <caption className="sr-only">Variance Inflation Factor diagnostics</caption>
                <thead>
                  <tr>
                    <th scope="col">Predictor</th>
                    <th scope="col"><TermLabel label="VIF" termKey="vif_tolerance" /></th>
                    <th scope="col"><TermLabel label="Tolerance" termKey="vif_tolerance" /></th>
                    <th scope="col">Obs</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {vifRows.map((v) => {
                    const isInfinite = v.VIF === null && v.Tolerance === 0;
                    return (
                      <tr key={v.Predictor}>
                        <td style={{ fontWeight: 700 }}>
                          <span className="term-label-wrap">
                            <span>{formatVarLabel(v.Predictor)}</span>
                            {getGlossaryEntry(v.Predictor) && <InfoIcon termKey={v.Predictor} />}
                          </span>
                        </td>
                        <td className="mono">{isInfinite ? '∞' : formatNum(v.VIF, 3)}</td>
                        <td className="mono">{formatNum(v.Tolerance, 3)}</td>
                        <td className="mono">{v.Nobs ?? '—'}</td>
                        <td>
                          <span
                            className={`badge ${
                              v.Flagged_High_Multicollinearity
                                ? 'badge-negative'
                                : v.Estimable === false
                                ? 'badge-accent'
                                : 'badge-positive'
                            }`}
                          >
                            {v.Status || (v.Flagged_High_Multicollinearity ? 'High VIF (>5)' : 'Pass (<5)')}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              title="VIF Requires >= 2 Predictors"
              description="Select at least two predictors above to compute multicollinearity diagnostics."
            />
          )}
        </div>

        <div className="panel">
          <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.25rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
            <span>Subperiod Regime Robustness ({MODEL_LABELS[modelType] || modelType})</span>
            <InfoIcon termKey="subperiod_robustness" />
          </h3>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
            Evaluates <span className="mono">{horizon}</span> across Pre-COVID (2016–19), COVID (2020–21), and Post-COVID (2022+) with <span className="mono">{covType}</span> SEs.
          </p>
          <PermanentExplanation termKey="subperiod_robustness" />
          <div className="table-wrap" style={{ marginTop: '0.65rem' }}>
            <table className="data-table">
              <caption className="sr-only">Subperiod robustness regression summary</caption>
              <thead>
                <tr>
                  <th scope="col">Regime</th>
                  <th scope="col">Window</th>
                  <th scope="col">Obs (Banks)</th>
                  <th scope="col"><TermLabel label="R²" termKey="within_r2" /></th>
                  <th scope="col"><TermLabel label="F-Stat" termKey="f_statistic" /></th>
                  <th scope="col"><TermLabel label="F p-Value" termKey="p_value" /></th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(robustness?.subperiods || {}).map(([name, info]) => {
                  const windowLabel =
                    info.start_date && info.end_date
                      ? `${info.start_date}..${info.end_date}`
                      : info.start_date || info.end_date || '—';
                  const estimable = info.estimable !== false && !info.error && info.r_squared !== null && info.r_squared !== undefined;
                  return (
                    <tr key={name} title={info.error || undefined}>
                      <td style={{ fontWeight: 700 }}>{info.label || name.replace(/_/g, ' ')}</td>
                      <td className="mono" style={{ fontSize: '0.75rem' }}>{windowLabel}</td>
                      <td className="mono">
                        {info.nobs ?? 0} ({info.num_entities ?? 0})
                      </td>
                      <td className="mono">
                        {info.r_squared !== null && info.r_squared !== undefined ? `${(info.r_squared * 100).toFixed(2)}%` : 'Unavailable'}
                      </td>
                      <td className="mono">
                        {info.f_statistic !== null && info.f_statistic !== undefined ? info.f_statistic.toFixed(3) : '—'}
                      </td>
                      <td className="mono">
                        {info.f_pvalue !== null && info.f_pvalue !== undefined ? info.f_pvalue.toFixed(4) : '—'}
                      </td>
                      <td>
                        <span className={`badge ${estimable ? 'badge-positive' : 'badge-accent'}`}>
                          {info.status || (estimable ? 'Estimated' : 'Unavailable')}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
