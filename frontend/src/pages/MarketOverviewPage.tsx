import React, { useEffect, useState } from 'react';
import { Activity, BarChart2, TrendingUp } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fetchApi, formatInr, formatNum, formatPct } from '../api';
import { InfoIcon, PermanentExplanation, TermLabel } from '../components/HelpTooltip';
import {
  AccessibleChart,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  ReturnValue,
} from '../components/ui';
import type { DateRange, MarketOverviewResponse } from '../types';

export function MarketOverviewPage({
  dateRange,
  onSelectBank,
}: {
  dateRange: DateRange;
  onSelectBank: (symbol: string) => void;
}) {
  const [data, setData] = useState<MarketOverviewResponse | null>(null);
  const [compSeries, setCompSeries] = useState<Array<Record<string, string | number | null>>>([]);
  const [selectedStocks, setSelectedStocks] = useState<string[]>([
    'HDFCBANK.NS',
    'ICICIBANK.NS',
    'SBIN.NS',
    'AXISBANK.NS',
  ]);
  const [returnFreq, setReturnFreq] = useState<'monthly' | 'daily'>('monthly');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadMarket = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchApi<MarketOverviewResponse>('/market/overview', {
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load market overview');
    } finally {
      setLoading(false);
    }
  };

  const loadStockComparison = async (syms: string[]) => {
    if (syms.length === 0) {
      setCompSeries([]);
      return;
    }
    try {
      const res = await fetchApi<{ series: Array<Record<string, string | number | null>> }>('/market/prices', {
        symbols: syms.join(','),
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
        include_benchmark: true,
      });
      setCompSeries(res.series);
    } catch {
      setCompSeries([]);
    }
  };

  useEffect(() => {
    loadMarket();
  }, [dateRange.startDate, dateRange.endDate]);

  useEffect(() => {
    loadStockComparison(selectedStocks);
  }, [selectedStocks, dateRange.startDate, dateRange.endDate]);

  const toggleStock = (sym: string) => {
    setSelectedStocks((prev) => {
      if (prev.includes(sym)) return prev.filter((s) => s !== sym);
      if (prev.length >= 6) return [...prev.slice(1), sym];
      return [...prev, sym];
    });
  };

  if (loading) return <LoadingState message="Loading NIFTY Bank market series, returns, and constituent prices..." />;
  if (error) return <ErrorState message={error} onRetry={loadMarket} />;
  if (!data || !data.benchmarks['^NSEBANK']) {
    return (
      <EmptyState
        title="No market data for selected range"
        description="Adjust the date range in the top toolbar to view historical NIFTY Bank prices and returns."
      />
    );
  }

  const niftyBank = data.benchmarks['^NSEBANK'];
  const nifty50 = data.benchmarks['^NSEI'];
  const ew = data.benchmarks['NIFTYBANK_EW'];

  const stockColors = ['#14b8a6', '#38bdf8', '#f59e0b', '#a78bfa', '#fb7185', '#34d399'];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="panel" style={{ borderLeft: '4px solid var(--accent)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
        <div>
          <h2 style={{ fontSize: '1.1rem', fontWeight: 700 }}>NIFTY Bank Market &amp; Benchmark Overview</h2>
          <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
            Historical index performance, daily and monthly return distributions, and point-in-time constituent returns ({data.selected_range.start_date} to {data.selected_range.end_date}).
          </p>
        </div>
        <span className="badge badge-accent">{data.constituents.length} Constituents Tracked</span>
      </div>

      {/* Benchmark KPIs */}
      <div className="kpi-grid">
        <KpiCard
          label="NIFTY Bank (^NSEBANK)"
          value={formatNum(niftyBank.end_price, 2)}
          subtext={`Return: ${formatPct(niftyBank.period_return_pct, 2, true)} | CAGR: ${formatPct(niftyBank.annualized_return_pct, 2, true)}`}
          tone={(niftyBank.period_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
          icon={<TrendingUp size={18} />}
          helpKey="nifty_bank"
        />
        <KpiCard
          label="NIFTY Bank Risk Profile"
          value={formatPct(niftyBank.volatility_pct)}
          subtext={`Max Drawdown: ${formatPct(niftyBank.max_drawdown_pct)} | Sharpe: ${formatNum(niftyBank.sharpe_ratio, 3)}`}
          tone="accent"
          icon={<Activity size={18} />}
          helpKey="volatility"
          helpSummary="Combines annualized return volatility, worst peak-to-trough drawdown, and Sharpe efficiency for ^NSEBANK."
        />
        <KpiCard
          label="Equal-Weight Bank Basket"
          value={formatPct(ew?.period_return_pct, 2, true)}
          subtext={`CAGR: ${formatPct(ew?.annualized_return_pct, 2, true)} | Sharpe: ${formatNum(ew?.sharpe_ratio, 3)}`}
          tone={(ew?.period_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
          icon={<BarChart2 size={18} />}
          helpKey="equal_weight_basket"
        />
        <KpiCard
          label="NIFTY 50 Benchmark (^NSEI)"
          value={nifty50 ? formatPct(nifty50.period_return_pct, 2, true) : 'Unavailable'}
          subtext={nifty50 ? `CAGR: ${formatPct(nifty50.annualized_return_pct, 2, true)} | Vol: ${formatPct(nifty50.volatility_pct)}` : 'Benchmark unavailable'}
          tone="neutral"
          helpKey="nifty_50"
        />
      </div>

      {/* Benchmark & Return Charts */}
      <div className="grid-2">
        <AccessibleChart
          title="NIFTY Bank Index & Benchmark Comparison (Base = 100)"
          helpKey="normalized_index_100"
          description={`Cumulative normalized performance of NIFTY Bank (^NSEBANK), Equal-Weight Bank Basket, and NIFTY 50 (${data.resolution} resolution).`}
          summary={`NIFTY Bank closed at ${formatNum(niftyBank.end_price, 2)} (${formatPct(niftyBank.period_return_pct, 2, true)}) vs NIFTY 50 ${formatPct(nifty50?.period_return_pct, 2, true)}.`}
          height={310}
          tableData={data.performance_series}
          tableColumns={[
            { key: 'date', label: 'Date' },
            { key: 'nifty_bank_close', label: 'NIFTY Bank Close' },
            { key: 'nifty_bank_idx', label: 'NIFTY Bank (Base 100)' },
            { key: 'ew_bank_idx', label: 'Equal-Weight Banks' },
            { key: 'nifty_50_idx', label: 'NIFTY 50 (Base 100)' },
          ]}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data.performance_series} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis dataKey="date" stroke="var(--chart-axis)" fontSize={11} minTickGap={30} />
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
          title={returnFreq === 'monthly' ? 'NIFTY Bank Monthly Returns (%)' : 'NIFTY Bank Daily Returns (Last 90 Sessions, %)'}
          description="Periodic percentage returns of ^NSEBANK across the selected window."
          summary={`Viewing ${returnFreq === 'monthly' ? `${data.monthly_returns.length} monthly` : `${data.daily_returns.length} recent daily`} return observations.`}
          height={310}
          tableData={returnFreq === 'monthly' ? data.monthly_returns : data.daily_returns}
          tableColumns={
            returnFreq === 'monthly'
              ? [
                  { key: 'month', label: 'Month' },
                  { key: 'nifty_bank_return_pct', label: 'NIFTY Bank (%)' },
                  { key: 'ew_bank_return_pct', label: 'Equal-Weight (%)' },
                  { key: 'nifty_50_return_pct', label: 'NIFTY 50 (%)' },
                ]
              : [
                  { key: 'date', label: 'Date' },
                  { key: 'nifty_bank_daily_pct', label: 'NIFTY Bank (%)' },
                  { key: 'ew_bank_daily_pct', label: 'Equal-Weight (%)' },
                  { key: 'nifty_50_daily_pct', label: 'NIFTY 50 (%)' },
                ]
          }
          headerActions={
            <div role="tablist" aria-label="Return frequency" style={{ display: 'flex', gap: '0.25rem' }}>
              <button
                type="button"
                role="tab"
                aria-selected={returnFreq === 'monthly'}
                className="btn-tab"
                onClick={() => setReturnFreq('monthly')}
              >
                Monthly
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={returnFreq === 'daily'}
                className="btn-tab"
                onClick={() => setReturnFreq('daily')}
              >
                Daily
              </button>
            </div>
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={(returnFreq === 'monthly' ? data.monthly_returns : data.daily_returns) as Array<Record<string, string | number | null>>}
              margin={{ top: 8, right: 12, left: 0, bottom: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis
                dataKey={returnFreq === 'monthly' ? 'month' : 'date'}
                stroke="var(--chart-axis)"
                fontSize={11}
                minTickGap={24}
              />
              <YAxis stroke="var(--chart-axis)" fontSize={11} unit="%" />
              <Tooltip
                formatter={(val: unknown) => [`${Number(val).toFixed(2)}%`, 'Return']}
                contentStyle={{
                  background: 'var(--chart-tooltip-bg)',
                  border: '1px solid var(--chart-tooltip-border)',
                  borderRadius: 8,
                  color: 'var(--text-primary)',
                  fontSize: '0.82rem',
                }}
              />
              <ReferenceLine y={0} stroke="var(--text-muted)" />
              <Bar
                dataKey={returnFreq === 'monthly' ? 'nifty_bank_return_pct' : 'nifty_bank_daily_pct'}
                name="NIFTY Bank Return (%)"
                radius={[2, 2, 0, 0]}
              >
                {(returnFreq === 'monthly' ? data.monthly_returns : data.daily_returns).map((row, idx) => {
                  const v =
                    returnFreq === 'monthly'
                      ? (row as MarketOverviewResponse['monthly_returns'][number]).nifty_bank_return_pct
                      : (row as MarketOverviewResponse['daily_returns'][number]).nifty_bank_daily_pct;
                  return <Cell key={idx} fill={(v ?? 0) >= 0 ? '#14b8a6' : '#fb7185'} />;
                })}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </AccessibleChart>
      </div>

      {/* Multi-Stock Price Performance Comparison */}
      <AccessibleChart
        title="Multi-Stock Historical Performance Comparison (Base = 100 vs ^NSEBANK)"
        helpKey="normalized_index_100"
        description="Select up to 6 banking stocks below to compare cumulative price performance against the NIFTY Bank benchmark."
        height={320}
        tableData={compSeries}
        tableColumns={[
          { key: 'date', label: 'Date' },
          { key: '^NSEBANK_idx', label: 'NIFTY Bank' },
          ...selectedStocks.map((s) => ({ key: `${s}_idx`, label: s.replace('.NS', '') })),
        ]}
        headerActions={
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }} role="group" aria-label="Select constituent stocks to plot">
            {data.constituents.map((c) => {
              const active = selectedStocks.includes(c.symbol);
              return (
                <button
                  key={c.symbol}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleStock(c.symbol)}
                  className={`btn-tab ${active ? 'active' : ''}`}
                  style={{
                    border: '1px solid var(--border-color)',
                    fontSize: '0.74rem',
                    padding: '0.2rem 0.55rem',
                    minHeight: 28,
                  }}
                >
                  {c.symbol.replace('.NS', '')}
                </button>
              );
            })}
          </div>
        }
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={compSeries} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
            <XAxis dataKey="date" stroke="var(--chart-axis)" fontSize={11} minTickGap={30} />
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
            <Legend verticalAlign="top" height={32} />
            <Line
              type="monotone"
              dataKey="^NSEBANK_idx"
              name="NIFTY Bank (^NSEBANK)"
              stroke="#94a3b8"
              strokeWidth={2}
              strokeDasharray="5 3"
              dot={false}
            />
            {selectedStocks.map((sym, idx) => (
              <Line
                key={sym}
                type="monotone"
                dataKey={`${sym}_idx`}
                name={sym.replace('.NS', '')}
                stroke={stockColors[idx % stockColors.length]}
                strokeWidth={2}
                dot={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </AccessibleChart>

      {/* Constituent Performance Table */}
      <div className="panel">
        <div style={{ marginBottom: '0.85rem' }}>
          <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
            <span>Constituent Stock Performance &amp; Point-in-Time Tenure</span>
            <InfoIcon termKey="survivorship_bias_control" />
          </h3>
          <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
            Returns and risk metrics are evaluated strictly within each constituent&apos;s active index membership window. Click any bank to open Bank Explorer.
          </p>
          <PermanentExplanation termKey="max_drawdown" />
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <caption className="sr-only">NIFTY Bank constituent stock performance table</caption>
            <thead>
              <tr>
                <th scope="col">Bank</th>
                <th scope="col"><TermLabel label="Tenure Window" termKey="isin" /></th>
                <th scope="col"><TermLabel label="Start Price" termKey="latest_close_price" /></th>
                <th scope="col"><TermLabel label="End Price" termKey="latest_close_price" /></th>
                <th scope="col"><TermLabel label="Period Return" termKey="period_return" /></th>
                <th scope="col"><TermLabel label="CAGR" termKey="cagr" /></th>
                <th scope="col"><TermLabel label="Excess vs ^NSEBANK" termKey="excess_return" /></th>
                <th scope="col"><TermLabel label="Volatility" termKey="volatility" /></th>
                <th scope="col"><TermLabel label="Max DD" termKey="max_drawdown" /></th>
                <th scope="col"><TermLabel label="Status" termKey="constituent_status" /></th>
              </tr>
            </thead>
            <tbody>
              {data.constituents.map((row) => (
                <tr key={row.symbol}>
                  <td>
                    <button
                      type="button"
                      onClick={() => onSelectBank(row.symbol)}
                      style={{
                        background: 'none',
                        border: 'none',
                        padding: 0,
                        color: 'var(--accent-text)',
                        fontWeight: 700,
                        cursor: 'pointer',
                        textAlign: 'left',
                      }}
                    >
                      {row.symbol.replace('.NS', '')}
                    </button>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{row.company_name}</div>
                  </td>
                  <td className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    {row.active_from} &rarr; {row.active_to || 'Present'}
                  </td>
                  <td className="mono">{formatInr(row.start_price)}</td>
                  <td className="mono">{formatInr(row.end_price)}</td>
                  <td><ReturnValue value={row.period_return_pct} /></td>
                  <td><ReturnValue value={row.annualized_return_pct} /></td>
                  <td><ReturnValue value={row.benchmark_excess_pct} /></td>
                  <td className="mono">{formatPct(row.volatility_pct)}</td>
                  <td><ReturnValue value={row.max_drawdown_pct} /></td>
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
    </div>
  );
}
