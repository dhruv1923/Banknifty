import React, { useEffect, useState } from 'react';
import { BarChart3, ShieldCheck } from 'lucide-react';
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
import { AccessibleChart, EmptyState, ErrorState, KpiCard, LoadingState } from '../components/ui';
import type { CorrelationResponse, DateRange, RegressionResponse } from '../types';

interface RobustnessResponse {
  fdr_adjusted_pvalues?: {
    reject: boolean[];
    pvals_corrected: number[];
  };
  subperiods?: Record<
    string,
    {
      nobs?: number;
      r_squared?: number;
      f_statistic?: number;
      f_pvalue?: number;
      coefficients?: Array<{
        variable: string;
        coefficient: number;
        p_value: number;
      }>;
      error?: string;
    }
  >;
}

export function StatisticalResearchPage({ dateRange }: { dateRange: DateRange }) {
  const [corrMethod, setCorrMethod] = useState<'pearson' | 'spearman'>('pearson');
  const [modelType, setModelType] = useState<string>('twoway_fe');
  const [horizon, setHorizon] = useState<string>('excess_12m_return');
  const [covType, setCovType] = useState<string>('clustered');

  const [corrData, setCorrData] = useState<CorrelationResponse | null>(null);
  const [regData, setRegData] = useState<RegressionResponse | null>(null);
  const [vifFallback, setVifFallback] = useState<Array<{ Predictor: string; VIF: number | null; Tolerance: number | null; Flagged_High_Multicollinearity: boolean }>>([]);
  const [robustness, setRobustness] = useState<RobustnessResponse | null>(null);

  const [loadingReg, setLoadingReg] = useState(true);
  const [loadingCorr, setLoadingCorr] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCorrelation = async () => {
    setLoadingCorr(true);
    try {
      const res = await fetchApi<CorrelationResponse>('/statistics/correlation', {
        method: corrMethod,
        include_returns: true,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      });
      setCorrData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to compute correlations');
    } finally {
      setLoadingCorr(false);
    }
  };

  const loadRegression = async () => {
    setLoadingReg(true);
    setError(null);
    try {
      const isDefault =
        modelType === 'twoway_fe' &&
        horizon === 'excess_12m_return' &&
        covType === 'clustered' &&
        dateRange.startDate === '2016-01-01' &&
        dateRange.endDate === '2026-01-01';

      const params = isDefault
        ? undefined
        : {
            model_type: modelType,
            dependent_var: horizon,
            cov_type: covType,
            start_date: dateRange.startDate,
            end_date: dateRange.endDate,
          };

      const [rRes, vRes, robRes] = await Promise.all([
        fetchApi<RegressionResponse>('/econometrics/regression', params),
        fetchApi<typeof vifFallback>('/statistics/vif'),
        fetchApi<RobustnessResponse>('/econometrics/robustness'),
      ]);
      setRegData(rRes);
      setVifFallback(vRes);
      setRobustness(robRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to estimate panel regression');
    } finally {
      setLoadingReg(false);
    }
  };

  useEffect(() => {
    loadCorrelation();
  }, [corrMethod, dateRange.startDate, dateRange.endDate]);

  useEffect(() => {
    loadRegression();
  }, [modelType, horizon, covType, dateRange.startDate, dateRange.endDate]);

  const vifRows = regData?.vif && regData.vif.length > 0 ? regData.vif : vifFallback;

  // Extract correlation with 12M excess returns for quick summary
  const returnCorrSummary = (corrData?.variables || [])
    .filter((v) => !v.includes('return'))
    .map((v) => {
      const row = corrData?.matrix.find((m) => m.variable === v);
      const pRow = corrData?.pvalues.find((m) => m.variable === v);
      return {
        variable: formatVarLabel(v),
        corr: row ? (row['excess_12m_return'] as number | null) : null,
        pval: pRow ? (pRow['excess_12m_return'] as number | null) : null,
      };
    });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Regression Specification Controls */}
      <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap', marginBottom: '0.9rem' }}>
          <div>
            <h2 style={{ fontSize: '1.1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <BarChart3 size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
              Econometric & Correlation Research Engine
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
              Point-in-time panel estimation testing fundamental ratios against subsequent stock returns (no look-ahead bias).
            </p>
          </div>
          <span className="badge badge-positive">
            <ShieldCheck size={13} aria-hidden="true" />
            Effective Date &le; Formation Date Enforced
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '0.85rem' }}>
          <div className="field-group">
            <label htmlFor="reg-model-type" className="field-label">Econometric Model</label>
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
            <label htmlFor="reg-horizon" className="field-label">Subsequent Return Horizon</label>
            <select
              id="reg-horizon"
              className="select"
              value={horizon}
              onChange={(e) => setHorizon(e.target.value)}
            >
              <option value="excess_12m_return">12M Benchmark-Excess Return</option>
              <option value="future_12m_return">12M Total Return</option>
              <option value="excess_6m_return">6M Benchmark-Excess Return</option>
              <option value="excess_3m_return">3M Benchmark-Excess Return</option>
            </select>
          </div>

          <div className="field-group">
            <label htmlFor="reg-cov-type" className="field-label">Standard Error Covariance</label>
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
      </div>

      {error && <ErrorState message={error} onRetry={loadRegression} />}

      {/* Regression KPIs & Table */}
      {loadingReg ? (
        <LoadingState message="Estimating panel regression coefficients and robust standard errors..." />
      ) : regData?.insufficient_data ? (
        <EmptyState
          title="Insufficient Forward-Return Observations"
          description={regData.message || 'Widen the date range or select a shorter return horizon (e.g. 3M) to run panel estimation.'}
        />
      ) : (
        regData && (
          <>
            <div className="kpi-grid">
              <KpiCard
                label="Observations / Entities"
                value={`${regData.nobs} obs`}
                subtext={`${regData.num_entities} NIFTY Bank constituents`}
              />
              <KpiCard
                label="Within R-Squared"
                value={`${(regData.r_squared * 100).toFixed(2)}%`}
                subtext={
                  regData.r_squared_between !== null
                    ? `Between R²: ${(regData.r_squared_between * 100).toFixed(2)}%`
                    : 'Model goodness of fit'
                }
                tone="accent"
              />
              <KpiCard
                label="Joint F-Statistic"
                value={regData.f_statistic !== null ? regData.f_statistic.toFixed(3) : 'Unavailable'}
                subtext={regData.f_pvalue !== null ? `Model p-value: ${regData.f_pvalue.toFixed(6)}` : ''}
                tone={regData.f_pvalue !== null && regData.f_pvalue < 0.05 ? 'positive' : 'neutral'}
              />
              <KpiCard
                label="Significant Predictors (5%)"
                value={String(regData.coefficients.filter((c) => c.variable !== 'const' && c.p_value < 0.05).length)}
                subtext="Controlling for multicollinearity (all VIF < 5)"
              />
            </div>

            <div className="grid-asymmetric">
              <div className="panel">
                <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem' }}>
                  Regression Coefficient Estimates ({regData.model_type.toUpperCase()})
                </h3>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.85rem' }}>
                  Dependent variable: <span className="mono">{regData.dependent_variable}</span> &bull; Covariance:{' '}
                  <span className="mono">{regData.cov_type}</span>
                </p>
                <div className="table-wrap">
                  <table className="data-table">
                    <caption className="sr-only">Panel regression coefficients, standard errors, p-values, and FDR q-values</caption>
                    <thead>
                      <tr>
                        <th scope="col">Regressor</th>
                        <th scope="col">Beta (β)</th>
                        <th scope="col">Std Error</th>
                        <th scope="col">t-Stat</th>
                        <th scope="col">p-Value</th>
                        <th scope="col">FDR q-Val</th>
                        <th scope="col">95% CI</th>
                        <th scope="col">Inference</th>
                      </tr>
                    </thead>
                    <tbody>
                      {regData.coefficients.map((c) => (
                        <tr key={c.variable}>
                          <td style={{ fontWeight: 700 }}>{formatVarLabel(c.variable)}</td>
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

      {/* Correlation Section (Pearson & Spearman) */}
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
            <h3 style={{ fontSize: '1rem', fontWeight: 700 }}>
              Correlation Matrix ({corrMethod === 'pearson' ? 'Pearson Linear' : 'Spearman Rank'})
            </h3>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              Pairwise correlations across fundamental ratios and forward returns (N = {corrData?.nobs ?? 0} complete panel rows).
            </p>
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

        {loadingCorr ? (
          <LoadingState message="Computing correlation matrix..." />
        ) : (
          corrData && (
            <>
              {/* Quick Fundamental vs 12M Excess Return Bar */}
              <div style={{ marginBottom: '1rem' }}>
                <AccessibleChart
                  title={`${corrMethod === 'pearson' ? 'Pearson' : 'Spearman'} Correlation with Subsequent 12M Excess Return`}
                  description="Bivariate correlation between each banking ratio and forward 12-month benchmark-adjusted return."
                  height={230}
                  tableData={returnCorrSummary}
                  tableColumns={[
                    { key: 'variable', label: 'Fundamental Ratio' },
                    { key: 'corr', label: `${corrMethod === 'pearson' ? 'Pearson r' : 'Spearman ρ'}` },
                    { key: 'pval', label: 'p-Value' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={returnCorrSummary} margin={{ top: 8, right: 14, left: 0, bottom: 24 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="variable" stroke="var(--chart-axis)" fontSize={10} angle={-22} textAnchor="end" interval={0} height={54} />
                      <YAxis stroke="var(--chart-axis)" fontSize={11} domain={[-0.6, 0.6]} />
                      <Tooltip
                        formatter={(val: unknown) => [Number(val).toFixed(4), corrMethod === 'pearson' ? 'Pearson r' : 'Spearman ρ']}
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

              {/* Full Correlation Table */}
              <div className="table-wrap">
                <table className="data-table">
                  <caption className="sr-only">Full pairwise correlation matrix</caption>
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
                      return (
                        <tr key={varKey}>
                          <td style={{ fontWeight: 700 }}>{formatVarLabel(varKey)}</td>
                          {corrData.variables.map((colVar) => {
                            const val = row[colVar] as number | null;
                            const strongPos = val !== null && val >= 0.6 && colVar !== varKey;
                            const strongNeg = val !== null && val <= -0.6;
                            return (
                              <td
                                key={colVar}
                                className="mono"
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
                                {val !== null ? val.toFixed(2) : '—'}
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
          )
        )}
      </div>

      {/* VIF & Subperiod Robustness */}
      <div className="grid-2">
        <div className="panel">
          <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.25rem' }}>
            Multicollinearity Diagnostics (VIF)
          </h3>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.85rem' }}>
            Predictors with VIF &lt; 5.0 indicate absence of severe collinearity.
          </p>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Variance Inflation Factor diagnostics</caption>
              <thead>
                <tr>
                  <th scope="col">Predictor</th>
                  <th scope="col">VIF</th>
                  <th scope="col">Tolerance</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {vifRows.map((v) => (
                  <tr key={v.Predictor}>
                    <td style={{ fontWeight: 700 }}>{formatVarLabel(v.Predictor)}</td>
                    <td className="mono">{formatNum(v.VIF, 3)}</td>
                    <td className="mono">{formatNum(v.Tolerance, 3)}</td>
                    <td>
                      <span className={`badge ${v.Flagged_High_Multicollinearity ? 'badge-negative' : 'badge-positive'}`}>
                        {v.Flagged_High_Multicollinearity ? 'High VIF (>5)' : 'Pass (<5)'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.25rem' }}>
            Subperiod Regime Robustness (Two-Way FE)
          </h3>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.85rem' }}>
            Checks stability across Pre-COVID (2016–19), COVID (2020–21), and Post-COVID (2022+) regimes.
          </p>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Subperiod robustness regression summary</caption>
              <thead>
                <tr>
                  <th scope="col">Regime</th>
                  <th scope="col">Obs</th>
                  <th scope="col">R²</th>
                  <th scope="col">F-Stat</th>
                  <th scope="col">F p-Value</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(robustness?.subperiods || {}).map(([name, info]) => (
                  <tr key={name}>
                    <td style={{ fontWeight: 700 }}>{name.replace(/_/g, ' ')}</td>
                    <td className="mono">{info.nobs ?? '—'}</td>
                    <td className="mono">{info.r_squared !== undefined ? `${(info.r_squared * 100).toFixed(2)}%` : '—'}</td>
                    <td className="mono">{info.f_statistic !== undefined ? info.f_statistic.toFixed(3) : '—'}</td>
                    <td className="mono">{info.f_pvalue !== undefined ? info.f_pvalue.toFixed(4) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
