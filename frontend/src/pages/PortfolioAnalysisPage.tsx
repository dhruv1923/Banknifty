import React, { useEffect, useState } from 'react';
import { Briefcase } from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fetchApi, formatNum, formatPct } from '../api';
import {
  AccessibleChart,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  ReturnValue,
} from '../components/ui';
import type { DateRange, PortfolioAnalysisResponse } from '../types';

export function PortfolioAnalysisPage({ dateRange }: { dateRange: DateRange }) {
  const [factor, setFactor] = useState<string>('composite_f_score');
  const [costBps, setCostBps] = useState<number>(0);
  const [data, setData] = useState<PortfolioAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadPortfolio = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchApi<PortfolioAnalysisResponse>('/portfolio/analysis', {
        factor,
        transaction_cost_bps: costBps,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load portfolio analysis');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPortfolio();
  }, [factor, costBps, dateRange.startDate, dateRange.endDate]);

  if (loading) return <LoadingState message="Computing equal-weighted and factor-sorted portfolio backtests..." />;
  if (error) return <ErrorState message={error} onRetry={loadPortfolio} />;
  if (!data || data.cumulative_series.length === 0) {
    return (
      <EmptyState
        title="No portfolio periods available"
        description="Expand the date range to evaluate quarterly rebalanced banking portfolios."
      />
    );
  }

  const ew = data.strategies_summary.find((s) => s.id === 'Equal_Weighted');
  const t3 = data.strategies_summary.find((s) => s.id === 'Tercile_3');
  const bm = data.strategies_summary.find((s) => s.id === 'Benchmark_NSEBANK');

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Controls */}
      <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap', marginBottom: '0.85rem' }}>
          <div>
            <h2 style={{ fontSize: '1.1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <Briefcase size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
              Portfolio Analysis: Equal-Weighted vs Fundamental Factor Terciles
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
              Quarterly point-in-time rebalanced portfolios across {data.num_quarters} non-overlapping quarters (Rf = {data.risk_free_rate_annual_pct}% p.a.).
            </p>
          </div>
          <span className="badge badge-accent">
            Cost Assumption: {data.transaction_cost_bps} bps / rebalance
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.85rem' }}>
          <div className="field-group">
            <label htmlFor="port-factor" className="field-label">Sorting Fundamental Factor</label>
            <select
              id="port-factor"
              className="select"
              value={factor}
              onChange={(e) => setFactor(e.target.value)}
            >
              <option value="composite_f_score">Composite F-Score</option>
              <option value="roa">Return on Assets (ROA)</option>
              <option value="roe">Return on Equity (ROE)</option>
              <option value="nim">Net Interest Margin (NIM)</option>
              <option value="nnpa_ratio">Net NPA Ratio (Lower = Higher Quality)</option>
              <option value="gnpa_ratio">Gross NPA Ratio (Lower = Higher Quality)</option>
              <option value="crar">Capital Adequacy (CRAR)</option>
              <option value="casa_ratio">CASA Deposit Ratio</option>
            </select>
          </div>

          <div className="field-group">
            <label htmlFor="port-cost" className="field-label">Transaction Cost Assumption</label>
            <select
              id="port-cost"
              className="select"
              value={costBps}
              onChange={(e) => setCostBps(Number(e.target.value))}
            >
              <option value={0}>0 bps (Gross Frictionless)</option>
              <option value={10}>10 bps per quarter</option>
              <option value={25}>25 bps per quarter</option>
              <option value={50}>50 bps per quarter</option>
            </select>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="kpi-grid">
        <KpiCard
          label="Equal-Weight Cumulative Return"
          value={formatPct(ew?.cumulative_return_pct, 2, true)}
          subtext={`CAGR: ${formatPct(ew?.annualized_return_pct, 2, true)} | Sharpe: ${formatNum(ew?.sharpe_ratio, 3)}`}
          tone={(ew?.cumulative_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
        />
        <KpiCard
          label="Top Factor Tercile (T3)"
          value={formatPct(t3?.cumulative_return_pct, 2, true)}
          subtext={`CAGR: ${formatPct(t3?.annualized_return_pct, 2, true)} | Sharpe: ${formatNum(t3?.sharpe_ratio, 3)}`}
          tone={(t3?.cumulative_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
        />
        <KpiCard
          label="NIFTY Bank Benchmark"
          value={formatPct(bm?.cumulative_return_pct, 2, true)}
          subtext={`CAGR: ${formatPct(bm?.annualized_return_pct, 2, true)} | Max DD: ${formatPct(bm?.max_drawdown_pct)}`}
          tone="accent"
        />
        <KpiCard
          label="Top Tercile Max Drawdown"
          value={formatPct(t3?.max_drawdown_pct)}
          subtext={`Equal-Weight Max DD: ${formatPct(ew?.max_drawdown_pct)}`}
          tone="negative"
        />
      </div>

      {/* Cumulative Return & Drawdown Charts */}
      <div className="grid-2">
        <AccessibleChart
          title="Historical Cumulative Return Curves (Base = 100)"
          description="Quarterly compounded growth of INR 100 across Equal-Weighted, Factor Tercile, and Benchmark portfolios."
          summary={`Top Tercile ended at ${data.cumulative_series[data.cumulative_series.length - 1]?.tercile_3_idx.toFixed(1)}, Equal-Weight at ${data.cumulative_series[data.cumulative_series.length - 1]?.equal_weight_idx.toFixed(1)}, vs NIFTY Bank at ${data.cumulative_series[data.cumulative_series.length - 1]?.benchmark_idx.toFixed(1)}.`}
          height={310}
          tableData={data.cumulative_series}
          tableColumns={[
            { key: 'reporting_period', label: 'Period' },
            { key: 'equal_weight_idx', label: 'Equal Weight' },
            { key: 'tercile_3_idx', label: 'Top Tercile (T3)' },
            { key: 'tercile_1_idx', label: 'Bottom Tercile (T1)' },
            { key: 'benchmark_idx', label: 'NIFTY Bank' },
          ]}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data.cumulative_series} margin={{ top: 8, right: 14, left: 4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={26} />
              <YAxis stroke="var(--chart-axis)" fontSize={11} />
              <Tooltip
                contentStyle={{
                  background: 'var(--chart-tooltip-bg)',
                  border: '1px solid var(--chart-tooltip-border)',
                  borderRadius: 8,
                  color: 'var(--text-primary)',
                }}
              />
              <Legend verticalAlign="top" height={32} />
              <Line type="monotone" dataKey="tercile_3_idx" name="Top Factor Tercile (T3)" stroke="#14b8a6" strokeWidth={2.2} dot={false} />
              <Line type="monotone" dataKey="equal_weight_idx" name="Equal-Weighted Banks" stroke="#38bdf8" strokeWidth={2} strokeDasharray="6 3" dot={false} />
              <Line type="monotone" dataKey="tercile_1_idx" name="Bottom Factor Tercile (T1)" stroke="#fb7185" strokeWidth={1.8} strokeDasharray="2 2" dot={false} />
              <Line type="monotone" dataKey="benchmark_idx" name="NIFTY Bank (^NSEBANK)" stroke="#94a3b8" strokeWidth={1.8} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </AccessibleChart>

        <AccessibleChart
          title="Portfolio Drawdown Profile (%)"
          description="Peak-to-trough percentage drawdown across quarterly rebalance dates."
          height={310}
          tableData={data.cumulative_series}
          tableColumns={[
            { key: 'reporting_period', label: 'Period' },
            { key: 'ew_drawdown_pct', label: 'Equal Weight DD (%)' },
            { key: 't3_drawdown_pct', label: 'Top Tercile DD (%)' },
            { key: 'bm_drawdown_pct', label: 'Benchmark DD (%)' },
          ]}
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data.cumulative_series} margin={{ top: 8, right: 14, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={26} />
              <YAxis stroke="var(--chart-axis)" fontSize={11} unit="%" />
              <Tooltip
                contentStyle={{
                  background: 'var(--chart-tooltip-bg)',
                  border: '1px solid var(--chart-tooltip-border)',
                  borderRadius: 8,
                  color: 'var(--text-primary)',
                }}
              />
              <Legend verticalAlign="top" height={32} />
              <ReferenceLine y={0} stroke="var(--text-muted)" />
              <Area type="monotone" dataKey="t3_drawdown_pct" name="Top Tercile DD (%)" stroke="#14b8a6" fill="rgba(20,184,166,0.16)" strokeWidth={2} />
              <Area type="monotone" dataKey="ew_drawdown_pct" name="Equal-Weight DD (%)" stroke="#38bdf8" fill="rgba(56,189,248,0.1)" strokeWidth={1.8} />
              <Line type="monotone" dataKey="bm_drawdown_pct" name="NIFTY Bank DD (%)" stroke="#fb7185" strokeWidth={1.8} strokeDasharray="5 3" dot={false} />
            </AreaChart>
          </ResponsiveContainer>
        </AccessibleChart>
      </div>

      {/* Strategy Metrics Table */}
      <div className="panel">
        <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.75rem' }}>
          Portfolio Performance & Risk Summary (Quarterly Rebalanced, Net of {data.transaction_cost_bps} bps)
        </h3>
        <div className="table-wrap">
          <table className="data-table">
            <caption className="sr-only">Portfolio strategy performance and risk summary</caption>
            <thead>
              <tr>
                <th scope="col">Portfolio Strategy</th>
                <th scope="col">Cumulative Return</th>
                <th scope="col">Annualized (CAGR)</th>
                <th scope="col">Annualized Volatility</th>
                <th scope="col">Sharpe Ratio</th>
                <th scope="col">Max Drawdown</th>
              </tr>
            </thead>
            <tbody>
              {data.strategies_summary.map((s) => (
                <tr key={s.id}>
                  <td style={{ fontWeight: 700 }}>{s.name}</td>
                  <td><ReturnValue value={s.cumulative_return_pct} /></td>
                  <td><ReturnValue value={s.annualized_return_pct} /></td>
                  <td className="mono">{formatPct(s.volatility_pct)}</td>
                  <td className="mono" style={{ fontWeight: 700 }}>{formatNum(s.sharpe_ratio, 3)}</td>
                  <td><ReturnValue value={s.max_drawdown_pct} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 12M Excess Return Tercile Sort */}
      <div className="panel">
        <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem' }}>
          12-Month Forward Excess Return Tercile Sort (PortfolioSortingEngine)
        </h3>
        {data.tercile_12m_excess_sort?.summary && data.tercile_12m_excess_sort.summary.length > 0 ? (
          <>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.75rem' }}>
              Cross-sectional 12M excess returns over ^NSEBANK across {data.tercile_12m_excess_sort.num_periods} formation dates.
            </p>
            <div className="table-wrap">
              <table className="data-table">
                <caption className="sr-only">12-month forward excess return tercile sorting summary</caption>
                <thead>
                  <tr>
                    <th scope="col">Tercile Group</th>
                    <th scope="col">Mean Excess Return</th>
                    <th scope="col">Std Dev</th>
                    <th scope="col">Return / Vol</th>
                    <th scope="col">Min Period</th>
                    <th scope="col">Max Period</th>
                    <th scope="col">Spread t-Stat (p-Val)</th>
                  </tr>
                </thead>
                <tbody>
                  {data.tercile_12m_excess_sort.summary.map((row) => (
                    <tr key={row.Portfolio}>
                      <td style={{ fontWeight: 700 }}>{row.Portfolio.replace(/_/g, ' ')}</td>
                      <td><ReturnValue value={row.Mean_Return * 100} /></td>
                      <td className="mono">{(row.Std_Dev * 100).toFixed(2)}%</td>
                      <td className="mono">{row.Sharpe_Ratio.toFixed(3)}</td>
                      <td><ReturnValue value={row.Min_Return * 100} /></td>
                      <td><ReturnValue value={row.Max_Return * 100} /></td>
                      <td className="mono">
                        {row.T_Statistic !== null && row.P_Value !== null
                          ? `${row.T_Statistic.toFixed(3)} (p=${row.P_Value.toFixed(4)})`
                          : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)', marginTop: '0.35rem' }}>
            12-month forward excess returns are not yet realized for this selected date window. Widen the date range (e.g. 2022+ or 2016–25) to evaluate 12M forward tercile sorting.
          </p>
        )}
      </div>
    </div>
  );
}
