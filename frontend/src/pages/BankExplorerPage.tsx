import React, { useEffect, useMemo, useState } from 'react';
import { Building2, GitCompare, TrendingUp } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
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
import type {
  BankDetailResponse,
  BankFundamentalRow,
  DateRange,
  FundamentalsPanelResponse,
} from '../types';

export function BankExplorerPage({
  dateRange,
  initialSymbol,
}: {
  dateRange: DateRange;
  initialSymbol: string;
}) {
  const [mode, setMode] = useState<'single' | 'compare'>('single');
  const [allBanks, setAllBanks] = useState<BankFundamentalRow[]>([]);
  const [selectedSymbol, setSelectedSymbol] = useState<string>(initialSymbol || 'HDFCBANK.NS');
  const [compareSymbols, setCompareSymbols] = useState<string[]>(['HDFCBANK.NS', 'ICICIBANK.NS', 'SBIN.NS']);
  const [bankDetail, setBankDetail] = useState<BankDetailResponse | null>(null);
  const [comparePrices, setComparePrices] = useState<Array<Record<string, string | number | null>>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initialSymbol) {
      setSelectedSymbol(initialSymbol);
    }
  }, [initialSymbol]);

  const loadUniversePanel = async () => {
    try {
      const res = await fetchApi<FundamentalsPanelResponse>('/fundamentals/panel');
      setAllBanks(res.latest_by_bank);
    } catch {
      // handled by detail error if offline
    }
  };

  const loadDetail = async (sym: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchApi<BankDetailResponse>(`/banks/${encodeURIComponent(sym)}/detail`, {
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      });
      setBankDetail(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load bank detail');
    } finally {
      setLoading(false);
    }
  };

  const loadComparePrices = async (syms: string[]) => {
    if (syms.length === 0) {
      setComparePrices([]);
      return;
    }
    try {
      const res = await fetchApi<{ series: Array<Record<string, string | number | null>> }>('/market/prices', {
        symbols: syms.join(','),
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
        include_benchmark: true,
      });
      setComparePrices(res.series);
    } catch {
      setComparePrices([]);
    }
  };

  useEffect(() => {
    loadUniversePanel();
  }, []);

  useEffect(() => {
    if (mode === 'single') {
      loadDetail(selectedSymbol);
    }
  }, [mode, selectedSymbol, dateRange.startDate, dateRange.endDate]);

  useEffect(() => {
    if (mode === 'compare') {
      loadComparePrices(compareSymbols);
    }
  }, [mode, compareSymbols, dateRange.startDate, dateRange.endDate]);

  const toggleCompareBank = (sym: string) => {
    setCompareSymbols((prev) => {
      if (prev.includes(sym)) {
        return prev.length > 1 ? prev.filter((s) => s !== sym) : prev;
      }
      if (prev.length >= 5) return [...prev.slice(1), sym];
      return [...prev, sym];
    });
  };

  const comparedRows = useMemo(
    () => allBanks.filter((b) => compareSymbols.includes(b.symbol)),
    [allBanks, compareSymbols]
  );

  const profitabilityChartData = useMemo(
    () =>
      comparedRows.map((b) => ({
        bank: b.symbol.replace('.NS', ''),
        ROE: b.roe,
        ROA: b.roa,
        NIM: b.nim,
      })),
    [comparedRows]
  );

  const qualityEfficiencyData = useMemo(
    () =>
      comparedRows.map((b) => ({
        bank: b.symbol.replace('.NS', ''),
        'Gross NPA': b.gnpa_ratio,
        'Net NPA': b.nnpa_ratio,
        'Cost/Income': b.cost_to_income_ratio,
      })),
    [comparedRows]
  );

  const colors = ['#14b8a6', '#38bdf8', '#f59e0b', '#a78bfa', '#fb7185'];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Top Controls Bar */}
      <div
        className="panel"
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '1rem',
          flexWrap: 'wrap',
        }}
      >
        <div role="tablist" aria-label="Explorer mode" style={{ display: 'flex', gap: '0.35rem' }}>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'single'}
            className="btn-tab"
            onClick={() => setMode('single')}
          >
            <Building2 size={15} style={{ marginRight: 6, verticalAlign: 'text-bottom' }} aria-hidden="true" />
            Single Bank Profile
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'compare'}
            className="btn-tab"
            onClick={() => setMode('compare')}
          >
            <GitCompare size={15} style={{ marginRight: 6, verticalAlign: 'text-bottom' }} aria-hidden="true" />
            Compare Multiple Banks ({compareSymbols.length})
          </button>
        </div>

        {mode === 'single' && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <label htmlFor="explorer-bank-select" className="field-label" style={{ margin: 0 }}>
              Select Bank
            </label>
            <select
              id="explorer-bank-select"
              className="select"
              value={selectedSymbol}
              onChange={(e) => setSelectedSymbol(e.target.value)}
            >
              {(allBanks.length > 0 ? allBanks : [{ symbol: selectedSymbol, company_name: selectedSymbol }]).map((b) => (
                <option key={b.symbol} value={b.symbol}>
                  {b.symbol.replace('.NS', '')} — {b.company_name || b.symbol}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* SINGLE BANK VIEW */}
      {mode === 'single' && (
        <>
          {loading && <LoadingState message={`Loading ${selectedSymbol} fundamentals and price history...`} />}
          {error && <ErrorState message={error} onRetry={() => loadDetail(selectedSymbol)} />}
          {!loading && !error && !bankDetail && (
            <EmptyState title="Bank not found" description="Select another constituent ticker." />
          )}
          {!loading && !error && bankDetail && (
            <>
              {/* Identity Banner */}
              <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <h2 style={{ fontSize: '1.2rem', fontWeight: 700 }}>
                        {bankDetail.company.company_name} ({bankDetail.company.symbol})
                      </h2>
                      <span className={`badge ${bankDetail.company.active_to ? 'badge-warning' : 'badge-positive'}`}>
                        {bankDetail.company.active_to ? `Excluded ${bankDetail.company.active_to.slice(0, 10)}` : 'Active Constituent'}
                      </span>
                    </div>
                    <p style={{ fontSize: '0.83rem', color: 'var(--text-muted)', marginTop: '0.2rem', display: 'flex', alignItems: 'center', gap: '0.35rem', flexWrap: 'wrap' }}>
                      <span>
                        ISIN: <span className="mono">{bankDetail.company.isin || 'N/A'}</span> &bull; Index Tenure:{' '}
                        <span className="mono">{bankDetail.company.active_from.slice(0, 10)}</span> &rarr;{' '}
                        <span className="mono">{bankDetail.company.active_to ? bankDetail.company.active_to.slice(0, 10) : 'Present'}</span>
                      </span>
                      <InfoIcon termKey="isin" />
                    </p>
                  </div>
                  {bankDetail.latest_fundamentals && (
                    <div>
                      <div className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                        <span>Latest Reported Quarter</span>
                        <InfoIcon termKey="reporting_period" />
                      </div>
                      <div className="mono" style={{ fontWeight: 700, color: 'var(--accent-text)' }}>
                        {bankDetail.latest_fundamentals.reporting_period} ({bankDetail.latest_fundamentals.as_of_date})
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* KPI Strip */}
              <div className="kpi-grid">
                <KpiCard
                  label="Latest Close Price"
                  value={formatInr(bankDetail.price_metrics.end_price)}
                  subtext={`Window Return: ${formatPct(bankDetail.price_metrics.period_return_pct, 2, true)}`}
                  tone={(bankDetail.price_metrics.period_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
                  icon={<TrendingUp size={18} />}
                  helpKey="latest_close_price"
                />
                <KpiCard
                  label="ROE / ROA"
                  value={`${formatPct(bankDetail.latest_fundamentals?.roe)} / ${formatPct(bankDetail.latest_fundamentals?.roa)}`}
                  subtext={`NIM: ${formatPct(bankDetail.latest_fundamentals?.nim)}`}
                  tone="accent"
                  helpKey="roe"
                  helpSummary="Latest reported Return on Equity, Return on Assets, and Net Interest Margin."
                />
                <KpiCard
                  label="Gross NPA / Net NPA"
                  value={`${formatPct(bankDetail.latest_fundamentals?.gnpa_ratio)} / ${formatPct(bankDetail.latest_fundamentals?.nnpa_ratio)}`}
                  subtext={`PCR: ${formatPct(bankDetail.latest_fundamentals?.provision_coverage_ratio)}`}
                  tone="neutral"
                  helpKey="gnpa_ratio"
                  helpSummary="Shows stressed assets (GNPA, NNPA) alongside provision coverage buffer (PCR)."
                />
                <KpiCard
                  label="CRAR / CASA / Cost-Inc"
                  value={`${formatPct(bankDetail.latest_fundamentals?.crar)} / ${formatPct(bankDetail.latest_fundamentals?.casa_ratio)}`}
                  subtext={`Cost-to-Income: ${formatPct(bankDetail.latest_fundamentals?.cost_to_income_ratio)}`}
                  tone="neutral"
                  helpKey="crar"
                  helpSummary="Summarizes regulatory capital adequacy (CRAR), low-cost deposit share (CASA), and operating cost ratio."
                />
              </div>

              {/* Charts */}
              <div className="grid-2">
                <AccessibleChart
                  title={`${bankDetail.company.symbol.replace('.NS', '')} vs NIFTY Bank (Base = 100)`}
                  helpKey="normalized_index_100"
                  description={`Normalized historical price performance within constituent tenure (${bankDetail.price_resolution} frequency).`}
                  summary={`Period return: ${formatPct(bankDetail.price_metrics.period_return_pct, 2, true)}, Volatility: ${formatPct(bankDetail.price_metrics.volatility_pct)}, Max Drawdown: ${formatPct(bankDetail.price_metrics.max_drawdown_pct)}.`}
                  height={300}
                  tableData={bankDetail.price_series}
                  tableColumns={[
                    { key: 'date', label: 'Date' },
                    { key: `${bankDetail.company.symbol}_price`, label: 'Price (INR)' },
                    { key: `${bankDetail.company.symbol}_idx`, label: 'Stock (Base 100)' },
                    { key: '^NSEBANK_idx', label: 'NIFTY Bank (Base 100)' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={bankDetail.price_series} margin={{ top: 8, right: 14, left: 4, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="date" stroke="var(--chart-axis)" fontSize={11} minTickGap={28} />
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
                      <Line
                        type="monotone"
                        dataKey={`${bankDetail.company.symbol}_idx`}
                        name={bankDetail.company.symbol.replace('.NS', '')}
                        stroke="#14b8a6"
                        strokeWidth={2.2}
                        dot={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="^NSEBANK_idx"
                        name="NIFTY Bank (^NSEBANK)"
                        stroke="#94a3b8"
                        strokeWidth={1.8}
                        strokeDasharray="6 3"
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </AccessibleChart>

                <AccessibleChart
                  title="Quarterly Fundamental Ratio Trajectory"
                  helpKey="roa"
                  description="Historical ROA (%), NIM (%), and Net NPA (%) across reported quarters."
                  height={300}
                  tableData={bankDetail.fundamentals_history}
                  tableColumns={[
                    { key: 'reporting_period', label: 'Period' },
                    { key: 'roa', label: 'ROA (%)' },
                    { key: 'nim', label: 'NIM (%)' },
                    { key: 'nnpa_ratio', label: 'Net NPA (%)' },
                    { key: 'roe', label: 'ROE (%)' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={bankDetail.fundamentals_history} margin={{ top: 8, right: 14, left: 0, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={24} />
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
                      <Legend verticalAlign="top" height={30} />
                      <Line type="monotone" dataKey="nim" name="NIM (%)" stroke="#38bdf8" strokeWidth={2} dot={false} />
                      <Line type="monotone" dataKey="roa" name="ROA (%)" stroke="#14b8a6" strokeWidth={2} strokeDasharray="6 3" dot={false} />
                      <Line type="monotone" dataKey="nnpa_ratio" name="Net NPA (%)" stroke="#fb7185" strokeWidth={2} strokeDasharray="2 2" dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </AccessibleChart>
              </div>

              {/* Historical Fundamentals Table */}
              <div className="panel">
                <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <span>Historical Quarterly Fundamental Filings ({bankDetail.fundamentals_history.length} Quarters)</span>
                  <InfoIcon termKey="effective_date" />
                </h3>
                <PermanentExplanation termKey="excess_12m_return" className="mb-2" />
                <div className="table-wrap" style={{ maxHeight: 360, overflowY: 'auto', marginTop: '0.6rem' }}>
                  <table className="data-table">
                    <caption className="sr-only">Historical fundamental ratios for {bankDetail.company.company_name}</caption>
                    <thead>
                      <tr>
                        <th scope="col"><TermLabel label="Period" termKey="reporting_period" /></th>
                        <th scope="col"><TermLabel label="Effective Date" termKey="effective_date" /></th>
                        <th scope="col"><TermLabel label="ROE" termKey="roe" /></th>
                        <th scope="col"><TermLabel label="ROA" termKey="roa" /></th>
                        <th scope="col"><TermLabel label="NIM" termKey="nim" /></th>
                        <th scope="col"><TermLabel label="GNPA" termKey="gnpa_ratio" /></th>
                        <th scope="col"><TermLabel label="NNPA" termKey="nnpa_ratio" /></th>
                        <th scope="col"><TermLabel label="CASA" termKey="casa_ratio" /></th>
                        <th scope="col"><TermLabel label="CRAR" termKey="crar" /></th>
                        <th scope="col"><TermLabel label="Cost/Inc" termKey="cost_to_income_ratio" /></th>
                        <th scope="col"><TermLabel label="12M Excess Ret" termKey="excess_12m_return" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {[...bankDetail.fundamentals_history].reverse().map((row) => (
                        <tr key={row.as_of_date}>
                          <td className="mono">{row.reporting_period}</td>
                          <td className="mono">{row.as_of_date}</td>
                          <td className="mono">{formatPct(row.roe)}</td>
                          <td className="mono">{formatPct(row.roa)}</td>
                          <td className="mono">{formatPct(row.nim)}</td>
                          <td className="mono">{formatPct(row.gnpa_ratio)}</td>
                          <td className="mono">{formatPct(row.nnpa_ratio)}</td>
                          <td className="mono">{formatPct(row.casa_ratio)}</td>
                          <td className="mono">{formatPct(row.crar)}</td>
                          <td className="mono">{formatPct(row.cost_to_income_ratio)}</td>
                          <td>
                            <ReturnValue
                              value={row.excess_12m_return !== null && row.excess_12m_return !== undefined ? row.excess_12m_return * 100 : null}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </>
      )}

      {/* MULTI-BANK COMPARISON VIEW */}
      {mode === 'compare' && (
        <>
          <div className="panel">
            <div style={{ marginBottom: '0.65rem' }}>
              <h2 style={{ fontSize: '1.05rem', fontWeight: 700 }}>Select Banks to Compare (up to 5)</h2>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                Compare profitability, asset quality, capital adequacy, operational efficiency, and historical stock performance side-by-side.
              </p>
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }} role="group" aria-label="Banks to compare">
              {allBanks.map((b) => {
                const selected = compareSymbols.includes(b.symbol);
                return (
                  <button
                    key={b.symbol}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => toggleCompareBank(b.symbol)}
                    className={`btn-tab ${selected ? 'active' : ''}`}
                    style={{ border: '1px solid var(--border-color)' }}
                  >
                    {b.symbol.replace('.NS', '')}
                    {!b.is_active ? ' (Excl.)' : ''}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid-2">
            <AccessibleChart
              title="Profitability Comparison (ROE, ROA, NIM)"
              helpKey="roe"
              description="Latest available profitability ratios for selected banking peers."
              height={290}
              tableData={profitabilityChartData}
              tableColumns={[
                { key: 'bank', label: 'Bank' },
                { key: 'ROE', label: 'ROE (%)' },
                { key: 'ROA', label: 'ROA (%)' },
                { key: 'NIM', label: 'NIM (%)' },
              ]}
            >
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={profitabilityChartData} margin={{ top: 8, right: 14, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                  <XAxis dataKey="bank" stroke="var(--chart-axis)" fontSize={11} />
                  <YAxis stroke="var(--chart-axis)" fontSize={11} unit="%" />
                  <Tooltip
                    contentStyle={{
                      background: 'var(--chart-tooltip-bg)',
                      border: '1px solid var(--chart-tooltip-border)',
                      borderRadius: 8,
                      color: 'var(--text-primary)',
                    }}
                  />
                  <Legend verticalAlign="top" height={30} />
                  <Bar dataKey="ROE" fill="#14b8a6" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="NIM" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="ROA" fill="#a78bfa" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </AccessibleChart>

            <AccessibleChart
              title="Asset Quality & Efficiency (GNPA, NNPA, Cost/Income)"
              helpKey="gnpa_ratio"
              description="Lower values indicate stronger asset quality and higher operating efficiency."
              height={290}
              tableData={qualityEfficiencyData}
              tableColumns={[
                { key: 'bank', label: 'Bank' },
                { key: 'Gross NPA', label: 'Gross NPA (%)' },
                { key: 'Net NPA', label: 'Net NPA (%)' },
                { key: 'Cost/Income', label: 'Cost/Income (%)' },
              ]}
            >
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={qualityEfficiencyData} margin={{ top: 8, right: 14, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                  <XAxis dataKey="bank" stroke="var(--chart-axis)" fontSize={11} />
                  <YAxis stroke="var(--chart-axis)" fontSize={11} unit="%" />
                  <Tooltip
                    contentStyle={{
                      background: 'var(--chart-tooltip-bg)',
                      border: '1px solid var(--chart-tooltip-border)',
                      borderRadius: 8,
                      color: 'var(--text-primary)',
                    }}
                  />
                  <Legend verticalAlign="top" height={30} />
                  <Bar dataKey="Gross NPA" fill="#fb7185" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Net NPA" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Cost/Income" fill="#64748b" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </AccessibleChart>
          </div>

          <AccessibleChart
            title="Normalized Price Performance Comparison vs NIFTY Bank (Base = 100)"
            helpKey="normalized_index_100"
            description={`Price trajectory over ${dateRange.startDate} to ${dateRange.endDate}.`}
            height={300}
            tableData={comparePrices}
            tableColumns={[
              { key: 'date', label: 'Date' },
              { key: '^NSEBANK_idx', label: 'NIFTY Bank' },
              ...compareSymbols.map((s) => ({ key: `${s}_idx`, label: s.replace('.NS', '') })),
            ]}
          >
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={comparePrices} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                <XAxis dataKey="date" stroke="var(--chart-axis)" fontSize={11} minTickGap={28} />
                <YAxis stroke="var(--chart-axis)" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    background: 'var(--chart-tooltip-bg)',
                    border: '1px solid var(--chart-tooltip-border)',
                    borderRadius: 8,
                    color: 'var(--text-primary)',
                  }}
                />
                <Legend verticalAlign="top" height={30} />
                <Line type="monotone" dataKey="^NSEBANK_idx" name="NIFTY Bank" stroke="#94a3b8" strokeWidth={1.8} strokeDasharray="5 3" dot={false} />
                {compareSymbols.map((sym, idx) => (
                  <Line
                    key={sym}
                    type="monotone"
                    dataKey={`${sym}_idx`}
                    name={sym.replace('.NS', '')}
                    stroke={colors[idx % colors.length]}
                    strokeWidth={2}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </AccessibleChart>

          {/* Side-by-Side Comparison Matrix */}
          <div className="panel">
            <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
              <span>Side-by-Side Fundamental Comparison Matrix</span>
              <InfoIcon termKey="composite_f_score" />
            </h3>
            <PermanentExplanation termKey="composite_f_score" />
            <div className="table-wrap" style={{ marginTop: '0.65rem' }}>
              <table className="data-table">
                <caption className="sr-only">Side-by-side bank comparison table</caption>
                <thead>
                  <tr>
                    <th scope="col">Metric</th>
                    {comparedRows.map((b) => (
                      <th scope="col" key={b.symbol}>{b.symbol.replace('.NS', '')}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td><TermLabel label="Reporting Period" termKey="reporting_period" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{b.reporting_period}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="ROE (%)" termKey="roe" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.roe)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="ROA (%)" termKey="roa" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.roa)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="NIM (%)" termKey="nim" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.nim)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="Gross NPA (%)" termKey="gnpa_ratio" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.gnpa_ratio)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="Net NPA (%)" termKey="nnpa_ratio" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.nnpa_ratio)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="CASA Ratio (%)" termKey="casa_ratio" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.casa_ratio)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="CRAR (%)" termKey="crar" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.crar)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="Cost-to-Income (%)" termKey="cost_to_income_ratio" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatPct(b.cost_to_income_ratio)}</td>)}
                  </tr>
                  <tr>
                    <td><TermLabel label="Composite F-Score" termKey="composite_f_score" /></td>
                    {comparedRows.map((b) => <td key={b.symbol} className="mono">{formatNum(b.composite_f_score, 3)}</td>)}
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
