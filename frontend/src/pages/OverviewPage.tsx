import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowRight,
  BarChart3,
  Database,
  Layers,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
} from 'recharts';
import { fetchApi, formatPct, formatVarLabel } from '../api';
import { InfoIcon, PermanentExplanation, TermLabel } from '../components/HelpTooltip';
import {
  AccessibleChart,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  ReturnValue,
} from '../components/ui';
import type {
  DatasetSummary,
  DateRange,
  FundamentalsPanelResponse,
  MarketOverviewResponse,
  PageId,
  RegressionResponse,
} from '../types';

export function OverviewPage({
  dateRange,
  onNavigate,
}: {
  dateRange: DateRange;
  onNavigate: (page: PageId) => void;
}) {
  const [summary, setSummary] = useState<DatasetSummary | null>(null);
  const [market, setMarket] = useState<MarketOverviewResponse | null>(null);
  const [fundamentals, setFundamentals] = useState<FundamentalsPanelResponse | null>(null);
  const [regression, setRegression] = useState<RegressionResponse | null>(null);
  const [qualityScore, setQualityScore] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async (isCancelled?: () => boolean) => {
    setLoading(true);
    setError(null);
    setMarket(null);
    setFundamentals(null);
    try {
      const [sumRes, mktRes, fundRes, regRes, dqRes] = await Promise.all([
        fetchApi<DatasetSummary>('/dataset/summary'),
        fetchApi<MarketOverviewResponse>('/market/overview', {
          start_date: dateRange.startDate,
          end_date: dateRange.endDate,
        }),
        fetchApi<FundamentalsPanelResponse>('/fundamentals/panel', {
          start_date: dateRange.startDate,
          end_date: dateRange.endDate,
        }),
        fetchApi<RegressionResponse>('/econometrics/regression'),
        fetchApi<{ quality_score: number }>('/data-quality'),
      ]);
      if (isCancelled && isCancelled()) return;
      setSummary(sumRes);
      setMarket(mktRes);
      setFundamentals(fundRes);
      setRegression(regRes);
      setQualityScore(dqRes.quality_score ?? null);
    } catch (err) {
      if (isCancelled && isCancelled()) return;
      setError(err instanceof Error ? err.message : 'Failed to load dashboard overview');
    } finally {
      if (!isCancelled || !isCancelled()) {
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    let cancelled = false;
    loadAll(() => cancelled);
    return () => {
      cancelled = true;
    };
  }, [dateRange.startDate, dateRange.endDate]);

  if (loading) return <LoadingState message="Loading BANKQUANT market, fundamental, and econometric summary..." />;
  if (error) return <ErrorState message={error} onRetry={() => loadAll()} />;
  if (!summary || !market) return <EmptyState title="No overview data" description="Run the pipeline to populate DuckDB." />;

  const niftyBank = market.benchmarks['^NSEBANK'];
  const ewIndex = market.benchmarks['NIFTYBANK_EW'];
  const activeCount = market.constituents.filter((c) => c.is_active).length;

  const sigCoefs = (regression?.coefficients || []).filter((c) => c.p_value < 0.05);
  const latestSector = fundamentals?.sector_timeseries?.[fundamentals.sector_timeseries.length - 1];

  const sortedPerformers = [...market.constituents]
    .filter((c) => c.period_return_pct !== null)
    .sort((a, b) => (b.period_return_pct ?? -999) - (a.period_return_pct ?? -999))
    .slice(0, 6);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Provenance & Scope Banner */}
      <div
        className="panel"
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '1rem',
          flexWrap: 'wrap',
          borderLeft: '4px solid var(--accent)',
        }}
      >
        <div style={{ maxWidth: 820 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.3rem' }}>
            <span className="badge badge-accent">NIFTY Bank Equity Research</span>
            <span className="badge" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
              <span>{summary.is_fixture_dataset ? 'Deterministic Fixture Panel (SEED=42)' : 'Verified Market & Regulatory Panel'}</span>
              <InfoIcon termKey="provenance_mode" />
            </span>
            <span className="badge badge-positive" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
              <span>Audit Score: {qualityScore !== null ? `${qualityScore.toFixed(1)}/100` : 'Pending'}</span>
              <InfoIcon termKey="data_quality_score" />
            </span>
          </div>
          <h2 style={{ fontSize: '1.15rem', fontWeight: 700, color: 'var(--text-primary)' }}>
            Fundamental Financial Ratios and Subsequent Stock Returns
          </h2>
          <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
            Point-in-time panel of {summary.unique_banks} NIFTY Bank constituents ({activeCount} active,{' '}
            {summary.unique_banks - activeCount} historical exclusions) across {summary.total_observations} quarterly observations (
            {summary.sample_start} to {summary.sample_end}).
          </p>
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-primary" onClick={() => onNavigate('research')}>
            <BarChart3 size={16} aria-hidden="true" />
            Panel Econometrics
          </button>
          <button type="button" className="btn" onClick={() => onNavigate('explorer')}>
            Explore Banks
            <ArrowRight size={15} aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Sparingly Chosen High-Signal KPI Cards */}
      <div className="kpi-grid">
        <KpiCard
          label="NIFTY Bank (^NSEBANK)"
          value={niftyBank?.end_price !== null && niftyBank?.end_price !== undefined ? niftyBank.end_price.toLocaleString('en-IN') : 'Unavailable'}
          subtext={`Period Return: ${formatPct(niftyBank?.period_return_pct, 2, true)} | Vol: ${formatPct(niftyBank?.volatility_pct)}`}
          tone={(niftyBank?.period_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
          icon={<TrendingUp size={18} />}
          helpKey="nifty_bank"
        />
        <KpiCard
          label="Equal-Weight Bank Basket"
          value={formatPct(ewIndex?.period_return_pct, 2, true)}
          subtext={`CAGR: ${formatPct(ewIndex?.annualized_return_pct, 2, true)} | Max DD: ${formatPct(ewIndex?.max_drawdown_pct)}`}
          tone={(ewIndex?.period_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
          icon={<Activity size={18} />}
          helpKey="equal_weight_basket"
        />
        <KpiCard
          label="Latest Sector ROA / Net NPA"
          value={`${latestSector?.avg_roa?.toFixed(2) ?? 'N/A'}% / ${latestSector?.avg_nnpa?.toFixed(2) ?? 'N/A'}%`}
          subtext={`Reporting Period: ${latestSector?.reporting_period ?? 'N/A'} (${latestSector?.bank_count ?? 0} banks)`}
          tone="accent"
          icon={<Layers size={18} />}
          helpKey="roa"
          helpSummary="Cross-sectional sector mean Return on Assets vs Net NPA ratio for the latest reported quarter."
        />
        <KpiCard
          label="Two-Way FE Regression"
          value={regression && regression.r_squared !== null ? `R² = ${(regression.r_squared * 100).toFixed(2)}%` : 'Unavailable'}
          subtext={
            sigCoefs.length > 0
              ? `Significant at 5%: ${sigCoefs.map((c) => formatVarLabel(c.variable)).join(', ')} (N=${regression?.nobs})`
              : `N=${regression?.nobs ?? 0} | F-stat=${regression?.f_statistic ?? 'N/A'}`
          }
          tone="neutral"
          icon={<Database size={18} />}
          helpKey="within_r2"
        />
      </div>

      {/* Charts Row */}
      <div className="grid-asymmetric">
        <AccessibleChart
          title="NIFTY Bank vs Equal-Weight Constituents & NIFTY 50 (Base = 100)"
          helpKey="normalized_index_100"
          description={`Normalized cumulative index performance from ${market.selected_range.start_date} to ${market.selected_range.end_date} (${market.resolution} frequency).`}
          summary={`Over the selected window, NIFTY Bank returned ${formatPct(niftyBank?.period_return_pct, 2, true)} while the Equal-Weight constituent basket returned ${formatPct(ewIndex?.period_return_pct, 2, true)}.`}
          height={300}
          tableData={market.performance_series}
          tableColumns={[
            { key: 'date', label: 'Date' },
            { key: 'nifty_bank_idx', label: 'NIFTY Bank (Base 100)' },
            { key: 'ew_bank_idx', label: 'Equal-Weight Banks' },
            { key: 'nifty_50_idx', label: 'NIFTY 50 (Base 100)' },
          ]}
          headerActions={
            <button type="button" className="btn" style={{ minHeight: 32, padding: '0.25rem 0.65rem', fontSize: '0.78rem' }} onClick={() => onNavigate('market')}>
              Open Market Module
            </button>
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={market.performance_series} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis dataKey="date" stroke="var(--chart-axis)" fontSize={11} minTickGap={32} />
              <YAxis stroke="var(--chart-axis)" fontSize={11} />
              <Tooltip
                contentStyle={{
                  background: 'var(--chart-tooltip-bg)',
                  border: '1px solid var(--chart-tooltip-border)',
                  borderRadius: 8,
                  color: 'var(--text-primary)',
                  fontSize: '0.82rem',
                }}
              />
              <Legend verticalAlign="top" height={30} />
              <Line type="monotone" dataKey="nifty_bank_idx" name="NIFTY Bank (^NSEBANK)" stroke="#14b8a6" strokeWidth={2.2} dot={false} />
              <Line type="monotone" dataKey="ew_bank_idx" name="Equal-Weight Bank Basket" stroke="#38bdf8" strokeWidth={2} strokeDasharray="6 3" dot={false} />
              <Line type="monotone" dataKey="nifty_50_idx" name="NIFTY 50 (^NSEI)" stroke="#94a3b8" strokeWidth={1.6} strokeDasharray="2 2" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </AccessibleChart>

        <AccessibleChart
          title="Two-Way Fixed Effects Factor Estimates (β)"
          helpKey="regression_beta"
          description="Point estimates predicting 12-month forward excess stock returns with bank-clustered standard errors."
          summary={
            sigCoefs.length > 0
              ? `Statistically significant predictor(s) (p < 0.05): ${sigCoefs
                  .map((c) => `${formatVarLabel(c.variable)} (β=${c.coefficient.toFixed(4)}, p=${c.p_value.toFixed(4)})`)
                  .join('; ')}.`
              : 'No individual coefficient reaches 5% significance in this specification.'
          }
          height={300}
          tableData={(regression?.coefficients || []).map((c) => ({
            variable: formatVarLabel(c.variable),
            coefficient: c.coefficient,
            std_err: c.std_err,
            p_value: c.p_value,
          }))}
          tableColumns={[
            { key: 'variable', label: 'Factor' },
            { key: 'coefficient', label: 'Beta (β)' },
            { key: 'std_err', label: 'Std Error' },
            { key: 'p_value', label: 'p-Value' },
          ]}
          headerActions={
            <button type="button" className="btn" style={{ minHeight: 32, padding: '0.25rem 0.65rem', fontSize: '0.78rem' }} onClick={() => onNavigate('research')}>
              Full Models
            </button>
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={(regression?.coefficients || []).map((c) => ({
                ...c,
                label: formatVarLabel(c.variable),
              }))}
              layout="vertical"
              margin={{ top: 8, right: 20, left: 10, bottom: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis type="number" stroke="var(--chart-axis)" fontSize={11} />
              <YAxis type="category" dataKey="label" stroke="var(--chart-axis)" fontSize={11} width={115} />
              <Tooltip
                formatter={(val: unknown) => [Number(val).toFixed(4), 'Coefficient (β)']}
                contentStyle={{
                  background: 'var(--chart-tooltip-bg)',
                  border: '1px solid var(--chart-tooltip-border)',
                  borderRadius: 8,
                  color: 'var(--text-primary)',
                  fontSize: '0.82rem',
                }}
              />
              <ReferenceLine x={0} stroke="var(--text-muted)" />
              <Bar dataKey="coefficient" name="Beta Coefficient" radius={[0, 4, 4, 0]}>
                {(regression?.coefficients || []).map((entry, idx) => (
                  <Cell
                    key={idx}
                    fill={entry.p_value < 0.05 ? '#14b8a6' : entry.coefficient < 0 ? '#fb7185' : '#38bdf8'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </AccessibleChart>
      </div>

      {/* Bottom Row: Top Bank Performance Snapshot & Fundamental Trend */}
      <div className="grid-2">
        <div className="panel">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem' }}>
            <div>
              <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                <span>Constituent Performance Leaders</span>
                <InfoIcon termKey="period_return" />
              </h3>
              <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Top-performing banks in selected window ({market.selected_range.start_date} to {market.selected_range.end_date})
              </p>
              <PermanentExplanation termKey="excess_return" />
            </div>
            <button type="button" className="btn" style={{ minHeight: 32, fontSize: '0.78rem' }} onClick={() => onNavigate('screener')}>
              Open Screener
            </button>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Top performing NIFTY Bank constituents over selected period</caption>
              <thead>
                <tr>
                  <th scope="col">Bank</th>
                  <th scope="col"><TermLabel label="Period Return" termKey="period_return" /></th>
                  <th scope="col"><TermLabel label="Excess vs ^NSEBANK" termKey="excess_return" /></th>
                  <th scope="col"><TermLabel label="Volatility" termKey="volatility" /></th>
                  <th scope="col"><TermLabel label="Status" termKey="constituent_status" /></th>
                </tr>
              </thead>
              <tbody>
                {sortedPerformers.map((row) => (
                  <tr key={row.symbol}>
                    <td>
                      <div style={{ fontWeight: 700 }}>{row.symbol.replace('.NS', '')}</div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{row.company_name}</div>
                    </td>
                    <td><ReturnValue value={row.period_return_pct} /></td>
                    <td><ReturnValue value={row.benchmark_excess_pct} /></td>
                    <td className="mono">{formatPct(row.volatility_pct)}</td>
                    <td>
                      <span className={`badge ${row.is_active ? 'badge-positive' : 'badge-warning'}`}>
                        {row.is_active ? 'Active' : 'Excluded'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <AccessibleChart
          title="Sector Asset Quality & Profitability Trajectory"
          helpKey="nnpa_ratio"
          description="Quarterly cross-sectional mean Net NPA (%) and Return on Assets (%) across eligible constituents."
          summary={`Across ${fundamentals?.sector_timeseries.length ?? 0} quarters, latest mean ROA is ${latestSector?.avg_roa?.toFixed(2) ?? 'N/A'}% and mean Net NPA is ${latestSector?.avg_nnpa?.toFixed(2) ?? 'N/A'}%.`}
          height={265}
          tableData={fundamentals?.sector_timeseries || []}
          tableColumns={[
            { key: 'reporting_period', label: 'Quarter' },
            { key: 'avg_roa', label: 'Mean ROA (%)' },
            { key: 'avg_nnpa', label: 'Mean Net NPA (%)' },
            { key: 'avg_nim', label: 'Mean NIM (%)' },
          ]}
          headerActions={
            <button type="button" className="btn" style={{ minHeight: 32, padding: '0.25rem 0.65rem', fontSize: '0.78rem' }} onClick={() => onNavigate('fundamentals')}>
              All 8 Ratios
            </button>
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={fundamentals?.sector_timeseries || []} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={28} />
              <YAxis stroke="var(--chart-axis)" fontSize={11} unit="%" />
              <Tooltip
                contentStyle={{
                  background: 'var(--chart-tooltip-bg)',
                  border: '1px solid var(--chart-tooltip-border)',
                  borderRadius: 8,
                  color: 'var(--text-primary)',
                  fontSize: '0.82rem',
                }}
              />
              <Legend verticalAlign="top" height={28} />
              <Area type="monotone" dataKey="avg_nnpa" name="Mean Net NPA (%)" stroke="#fb7185" fill="rgba(244,63,94,0.16)" strokeWidth={2} />
              <Area type="monotone" dataKey="avg_roa" name="Mean ROA (%)" stroke="#14b8a6" fill="rgba(20,184,166,0.16)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </AccessibleChart>
      </div>
    </div>
  );
}
