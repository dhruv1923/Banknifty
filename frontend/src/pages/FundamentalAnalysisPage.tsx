import React, { useEffect, useMemo, useState } from 'react';
import { BookOpen, Layers, ShieldAlert } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fetchApi, formatPct, formatVarLabel } from '../api';
import { InfoIcon, PermanentExplanation, TermLabel } from '../components/HelpTooltip';
import { getGlossaryEntry } from '../data/glossary';
import { AccessibleChart, EmptyState, ErrorState, LoadingState } from '../components/ui';
import type { DateRange, FundamentalDefinition, FundamentalsPanelResponse } from '../types';

type RatioGroup = 'profitability' | 'asset_quality' | 'capital' | 'efficiency';

const COMPARE_METRICS = [
  { id: 'roe', label: 'ROE (%)', higherIsBetter: true },
  { id: 'roa', label: 'ROA (%)', higherIsBetter: true },
  { id: 'nim', label: 'NIM (%)', higherIsBetter: true },
  { id: 'gnpa_ratio', label: 'Gross NPA (%)', higherIsBetter: false },
  { id: 'nnpa_ratio', label: 'Net NPA (%)', higherIsBetter: false },
  { id: 'casa_ratio', label: 'CASA Ratio (%)', higherIsBetter: true },
  { id: 'crar', label: 'CRAR (%)', higherIsBetter: true },
  { id: 'cost_to_income_ratio', label: 'Cost-to-Income (%)', higherIsBetter: false },
] as const;

export function FundamentalAnalysisPage({
  dateRange,
  onSelectBank,
}: {
  dateRange: DateRange;
  onSelectBank: (symbol: string) => void;
}) {
  const [panel, setPanel] = useState<FundamentalsPanelResponse | null>(null);
  const [definitions, setDefinitions] = useState<FundamentalDefinition[]>([]);
  const [trendGroup, setTrendGroup] = useState<RatioGroup>('profitability');
  const [compareMetric, setCompareMetric] = useState<string>('roe');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [pRes, dRes] = await Promise.all([
        fetchApi<FundamentalsPanelResponse>('/fundamentals/panel', {
          start_date: dateRange.startDate,
          end_date: dateRange.endDate,
        }),
        fetchApi<FundamentalDefinition[]>('/fundamentals/definitions'),
      ]);
      setPanel(pRes);
      setDefinitions(dRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load fundamental analysis');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [dateRange.startDate, dateRange.endDate]);

  const compareChartData = useMemo(() => {
    if (!panel) return [];
    return [...panel.latest_by_bank]
      .map((row) => ({
        symbol: row.symbol.replace('.NS', ''),
        fullSymbol: row.symbol,
        company_name: row.company_name || row.symbol,
        reporting_period: row.reporting_period,
        value: row[compareMetric as keyof typeof row] as number | null,
        is_active: row.is_active,
      }))
      .sort((a, b) => (b.value ?? -999) - (a.value ?? -999));
  }, [panel, compareMetric]);

  if (loading) return <LoadingState message="Loading banking fundamental ratios, historical trends, and definitions..." />;
  if (error) return <ErrorState message={error} onRetry={loadData} />;
  if (!panel || panel.sector_timeseries.length === 0) {
    return (
      <EmptyState
        title="No fundamental observations in selected range"
        description="Expand the date range to inspect quarterly banking ratios across NIFTY Bank constituents."
      />
    );
  }

  const metricMeta = COMPARE_METRICS.find((m) => m.id === compareMetric) || COMPARE_METRICS[0];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Provenance & Scope Summary */}
      <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap' }}>
          <div>
            <h2 style={{ fontSize: '1.1rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
              <span>Fundamental Banking Ratio Analysis</span>
              <InfoIcon termKey="unavailable_metric" />
            </h2>
            <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
              Evaluates all 8 core banking ratios (ROE, ROA, NIM, Gross NPA, Net NPA, CASA, CRAR, Cost-to-Income) with point-in-time reporting
              periods. Missing values are explicitly marked as <strong>Unavailable</strong>.
            </p>
            <PermanentExplanation termKey="effective_date" />
          </div>
          <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
            <span className="badge badge-accent">{panel.sector_timeseries.length} Quarters</span>
            <span className="badge">{panel.latest_by_bank.length} Banks Tracked</span>
            <span className="badge" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
              <span>Source: {panel.latest_by_bank[0]?.raw_source || 'FIXTURE_INGESTION'}</span>
              <InfoIcon termKey="provenance_mode" />
            </span>
          </div>
        </div>
      </div>

      {/* Historical Ratio Trends & Bank-wise Comparison */}
      <div className="grid-2">
        <AccessibleChart
          title="Historical Sector Ratio Trends (Quarterly Cross-Sectional Mean)"
          helpKey={
            trendGroup === 'profitability'
              ? 'roe'
              : trendGroup === 'asset_quality'
              ? 'gnpa_ratio'
              : trendGroup === 'capital'
              ? 'crar'
              : 'cost_to_income_ratio'
          }
          description="Select a ratio category to inspect sector-wide banking fundamentals over time."
          height={310}
          tableData={panel.sector_timeseries}
          tableColumns={[
            { key: 'reporting_period', label: 'Period' },
            { key: 'as_of_date', label: 'Effective Date' },
            { key: 'avg_roe', label: 'ROE (%)' },
            { key: 'avg_roa', label: 'ROA (%)' },
            { key: 'avg_nim', label: 'NIM (%)' },
            { key: 'avg_gnpa', label: 'GNPA (%)' },
            { key: 'avg_nnpa', label: 'NNPA (%)' },
            { key: 'avg_casa', label: 'CASA (%)' },
            { key: 'avg_crar', label: 'CRAR (%)' },
            { key: 'avg_cost_to_income', label: 'Cost/Inc (%)' },
          ]}
          headerActions={
            <div role="tablist" aria-label="Fundamental ratio category" style={{ display: 'flex', gap: '0.2rem', flexWrap: 'wrap' }}>
              {[
                { id: 'profitability', label: 'Profitability' },
                { id: 'asset_quality', label: 'Asset Quality' },
                { id: 'capital', label: 'Capital & CASA' },
                { id: 'efficiency', label: 'Cost/Income' },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={trendGroup === t.id}
                  className="btn-tab"
                  onClick={() => setTrendGroup(t.id as RatioGroup)}
                >
                  {t.label}
                </button>
              ))}
            </div>
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={panel.sector_timeseries} margin={{ top: 8, right: 14, left: 0, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={26} />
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
              {trendGroup === 'profitability' && (
                <>
                  <Line type="monotone" dataKey="avg_roe" name="ROE (%)" stroke="#14b8a6" strokeWidth={2.2} dot={false} />
                  <Line type="monotone" dataKey="avg_nim" name="NIM (%)" stroke="#38bdf8" strokeWidth={2} strokeDasharray="6 3" dot={false} />
                  <Line type="monotone" dataKey="avg_roa" name="ROA (%)" stroke="#a78bfa" strokeWidth={2} strokeDasharray="2 2" dot={false} />
                </>
              )}
              {trendGroup === 'asset_quality' && (
                <>
                  <Line type="monotone" dataKey="avg_gnpa" name="Gross NPA (%)" stroke="#fb7185" strokeWidth={2.2} dot={false} />
                  <Line type="monotone" dataKey="avg_nnpa" name="Net NPA (%)" stroke="#f59e0b" strokeWidth={2} strokeDasharray="6 3" dot={false} />
                </>
              )}
              {trendGroup === 'capital' && (
                <>
                  <Line type="monotone" dataKey="avg_casa" name="CASA Ratio (%)" stroke="#38bdf8" strokeWidth={2.2} dot={false} />
                  <Line type="monotone" dataKey="avg_crar" name="CRAR (%)" stroke="#14b8a6" strokeWidth={2} strokeDasharray="6 3" dot={false} />
                </>
              )}
              {trendGroup === 'efficiency' && (
                <Line type="monotone" dataKey="avg_cost_to_income" name="Cost-to-Income (%)" stroke="#f59e0b" strokeWidth={2.2} dot={false} />
              )}
            </LineChart>
          </ResponsiveContainer>
        </AccessibleChart>

        <AccessibleChart
          title={`Bank-Wise Comparison: ${metricMeta.label}`}
          helpKey={compareMetric}
          description="Latest available observation per bank within the selected date window (sorted descending)."
          height={310}
          tableData={compareChartData}
          tableColumns={[
            { key: 'symbol', label: 'Bank' },
            { key: 'reporting_period', label: 'Reporting Period' },
            { key: 'value', label: metricMeta.label },
          ]}
          headerActions={
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
              <label htmlFor="compare-ratio-select" className="sr-only">Select ratio for bank comparison</label>
              <select
                id="compare-ratio-select"
                className="select"
                style={{ minHeight: 32, fontSize: '0.8rem', padding: '0.25rem 0.5rem' }}
                value={compareMetric}
                onChange={(e) => setCompareMetric(e.target.value)}
              >
                {COMPARE_METRICS.map((m) => (
                  <option key={m.id} value={m.id}>{m.label}</option>
                ))}
              </select>
            </div>
          }
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={compareChartData} margin={{ top: 8, right: 14, left: 0, bottom: 24 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
              <XAxis dataKey="symbol" stroke="var(--chart-axis)" fontSize={10} angle={-30} textAnchor="end" interval={0} height={52} />
              <YAxis stroke="var(--chart-axis)" fontSize={11} unit="%" />
              <Tooltip
                formatter={(val: unknown) => [val === null ? 'Unavailable' : `${Number(val).toFixed(2)}%`, metricMeta.label]}
                contentStyle={{
                  background: 'var(--chart-tooltip-bg)',
                  border: '1px solid var(--chart-tooltip-border)',
                  borderRadius: 8,
                  color: 'var(--text-primary)',
                  fontSize: '0.82rem',
                }}
              />
              <Bar dataKey="value" name={metricMeta.label} radius={[4, 4, 0, 0]}>
                {compareChartData.map((entry, idx) => (
                  <Cell
                    key={idx}
                    fill={!entry.is_active ? '#f59e0b' : metricMeta.higherIsBetter ? '#14b8a6' : '#38bdf8'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </AccessibleChart>
      </div>

      {/* Latest Bank-Wise Ratios Matrix */}
      <div className="panel">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem', flexWrap: 'wrap', gap: '0.5rem' }}>
          <div>
            <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <Layers size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
              <span>Latest Bank-Wise Fundamental Ratios &amp; Reporting Periods</span>
              <InfoIcon termKey="effective_date" />
            </h3>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Displays each bank&apos;s latest point-in-time snapshot within the date range. Click any ticker to inspect full history.
            </p>
          </div>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <caption className="sr-only">Latest fundamental financial ratios for all NIFTY Bank constituents</caption>
            <thead>
              <tr>
                <th scope="col">Bank</th>
                <th scope="col"><TermLabel label="Period" termKey="reporting_period" /></th>
                <th scope="col"><TermLabel label="Effective Date" termKey="effective_date" /></th>
                <th scope="col"><TermLabel label="ROE" termKey="roe" /></th>
                <th scope="col"><TermLabel label="ROA" termKey="roa" /></th>
                <th scope="col"><TermLabel label="NIM" termKey="nim" /></th>
                <th scope="col"><TermLabel label="Gross NPA" termKey="gnpa_ratio" /></th>
                <th scope="col"><TermLabel label="Net NPA" termKey="nnpa_ratio" /></th>
                <th scope="col"><TermLabel label="CASA" termKey="casa_ratio" /></th>
                <th scope="col"><TermLabel label="CRAR" termKey="crar" /></th>
                <th scope="col"><TermLabel label="Cost/Income" termKey="cost_to_income_ratio" /></th>
                <th scope="col"><TermLabel label="Provenance" termKey="provenance_mode" /></th>
              </tr>
            </thead>
            <tbody>
              {panel.latest_by_bank.map((row) => (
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
                      }}
                    >
                      {row.symbol.replace('.NS', '')}
                    </button>
                    <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>
                      {row.company_name} {!row.is_active ? '(Excluded)' : ''}
                    </div>
                  </td>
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
                    <span className="badge">{row.raw_source || 'Unavailable'}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Calculation Definitions */}
      <div className="panel">
        <div style={{ marginBottom: '0.85rem' }}>
          <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
            <BookOpen size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
            Financial Ratio Calculation Definitions & Economic Interpretation
          </h3>
          <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
            Canonical variable definitions loaded from project configuration (`config/variables.yaml`).
          </p>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <caption className="sr-only">Financial ratio calculation definitions and formulas</caption>
            <thead>
              <tr>
                <th scope="col">Metric</th>
                <th scope="col">Category</th>
                <th scope="col">Definition</th>
                <th scope="col">Formula</th>
                <th scope="col">Expected Return Signal</th>
              </tr>
            </thead>
            <tbody>
              {definitions.map((d) => (
                <tr key={d.variable_id}>
                  <td style={{ fontWeight: 700, color: 'var(--text-primary)' }}>
                    <span className="term-label-wrap">
                      <span>{d.display_name}</span>
                      {getGlossaryEntry(d.variable_id) && <InfoIcon termKey={d.variable_id} />}
                    </span>
                  </td>
                  <td style={{ textAlign: 'left' }}><span className="badge">{d.category}</span></td>
                  <td style={{ textAlign: 'left', whiteSpace: 'normal', minWidth: 220 }}>{d.definition}</td>
                  <td className="mono" style={{ textAlign: 'left', fontSize: '0.78rem', whiteSpace: 'normal', minWidth: 180 }}>{d.formula}</td>
                  <td style={{ textAlign: 'left' }}>
                    <span
                      className={`badge ${
                        d.expected_direction === 'positive'
                          ? 'badge-positive'
                          : d.expected_direction === 'negative'
                          ? 'badge-negative'
                          : 'badge-warning'
                      }`}
                    >
                      {d.expected_direction.toUpperCase()}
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
