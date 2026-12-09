import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Download, Filter, RotateCcw, Search, X } from 'lucide-react';
import { fetchApi, formatNum, formatPct } from '../api';
import { InfoIcon, PermanentExplanation, TermLabel } from '../components/HelpTooltip';
import { EmptyState, ErrorState, LoadingState, ReturnValue } from '../components/ui';
import type { ScreenerResponse } from '../types';

interface MetricBoundSpec {
  key: string;
  label: string;
  minParam: string;
  maxParam: string;
  step: string;
}

const METRIC_BOUNDS: MetricBoundSpec[] = [
  { key: 'roe', label: 'ROE (%)', minParam: 'min_roe', maxParam: 'max_roe', step: '0.5' },
  { key: 'roa', label: 'ROA (%)', minParam: 'min_roa', maxParam: 'max_roa', step: '0.1' },
  { key: 'nim', label: 'NIM (%)', minParam: 'min_nim', maxParam: 'max_nim', step: '0.1' },
  { key: 'gnpa_ratio', label: 'Gross NPA (%)', minParam: 'min_gnpa', maxParam: 'max_gnpa', step: '0.25' },
  { key: 'nnpa_ratio', label: 'Net NPA (%)', minParam: 'min_nnpa', maxParam: 'max_nnpa', step: '0.1' },
  { key: 'provision_coverage_ratio', label: 'PCR (%)', minParam: 'min_pcr', maxParam: 'max_pcr', step: '1' },
  { key: 'crar', label: 'CRAR (%)', minParam: 'min_crar', maxParam: 'max_crar', step: '0.5' },
  { key: 'casa_ratio', label: 'CASA (%)', minParam: 'min_casa', maxParam: 'max_casa', step: '1' },
  { key: 'cost_to_income_ratio', label: 'Cost/Income (%)', minParam: 'min_cost_to_income', maxParam: 'max_cost_to_income', step: '1' },
  { key: 'loan_growth_yoy', label: 'Loan Growth YoY (%)', minParam: 'min_loan_growth', maxParam: 'max_loan_growth', step: '1' },
  { key: 'deposit_growth_yoy', label: 'Deposit Growth YoY (%)', minParam: 'min_deposit_growth', maxParam: 'max_deposit_growth', step: '1' },
  { key: 'pb_ratio', label: 'P/B Ratio', minParam: 'min_pb', maxParam: 'max_pb', step: '0.2' },
  { key: 'pe_ratio', label: 'P/E Ratio', minParam: 'min_pe', maxParam: 'max_pe', step: '1' },
  { key: 'composite_f_score', label: 'Composite F-Score', minParam: 'min_f_score', maxParam: 'max_f_score', step: '0.05' },
];

export function StockScreenerPage({ onSelectBank }: { onSelectBank: (symbol: string) => void }) {
  const [search, setSearch] = useState<string>('');
  const [asOfDate, setAsOfDate] = useState<string>('');
  const [boundValues, setBoundValues] = useState<Record<string, { min: string; max: string }>>({});
  const [activeOnly, setActiveOnly] = useState<boolean>(false);
  const [sortBy, setSortBy] = useState<string>('composite_f_score');
  const [sortDir, setSortDir] = useState<'desc' | 'asc'>('desc');
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(10);

  const [data, setData] = useState<ScreenerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const validationError = useMemo(() => {
    for (const spec of METRIC_BOUNDS) {
      const entry = boundValues[spec.key];
      if (!entry) continue;
      const minStr = entry.min.trim();
      const maxStr = entry.max.trim();
      if (minStr !== '' && maxStr !== '') {
        const minN = Number(minStr);
        const maxN = Number(maxStr);
        if (!Number.isFinite(minN) || !Number.isFinite(maxN)) {
          return `${spec.label} bounds must be valid numbers.`;
        }
        if (minN > maxN) {
          return `Invalid bounds for ${spec.label}: Min (${minN}) cannot be greater than Max (${maxN}).`;
        }
      }
    }
    return null;
  }, [boundValues]);

  const buildQueryParams = useCallback(
    (overridePage?: number, overridePageSize?: number) => {
      const params: Record<string, string | number | boolean> = {
        active_only: activeOnly,
        sort_by: sortBy,
        sort_dir: sortDir,
        page: overridePage ?? page,
        page_size: overridePageSize ?? pageSize,
      };
      if (search.trim() !== '') params.search = search.trim();
      if (asOfDate.trim() !== '') params.as_of_date = asOfDate.trim();
      for (const spec of METRIC_BOUNDS) {
        const entry = boundValues[spec.key];
        if (!entry) continue;
        if (entry.min.trim() !== '') params[spec.minParam] = entry.min.trim();
        if (entry.max.trim() !== '') params[spec.maxParam] = entry.max.trim();
      }
      return params;
    },
    [search, asOfDate, boundValues, activeOnly, sortBy, sortDir, page, pageSize]
  );

  const runScreener = useCallback(async () => {
    if (validationError) {
      setData(null);
      setError(validationError);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    setData(null);
    try {
      const res = await fetchApi<ScreenerResponse>('/screener', buildQueryParams());
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Screener request failed');
    } finally {
      setLoading(false);
    }
  }, [buildQueryParams, validationError]);

  useEffect(() => {
    runScreener();
  }, [runScreener]);

  const updateBound = (key: string, side: 'min' | 'max', value: string) => {
    setBoundValues((prev) => {
      const curr = prev[key] || { min: '', max: '' };
      return {
        ...prev,
        [key]: { ...curr, [side]: value },
      };
    });
    setPage(1);
  };

  const clearMetricBound = (key: string) => {
    setBoundValues((prev) => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
    setPage(1);
  };

  const resetFilters = () => {
    setSearch('');
    setAsOfDate('');
    setBoundValues({});
    setActiveOnly(false);
    setSortBy('composite_f_score');
    setSortDir('desc');
    setPage(1);
    setPageSize(10);
  };

  const exportCsv = async () => {
    if (!data || data.matched_count === 0) return;
    let exportRows = data.results;
    if (data.matched_count > data.results.length) {
      try {
        const allRes = await fetchApi<ScreenerResponse>('/screener', buildQueryParams(1, 100));
        exportRows = allRes.results;
      } catch {
        exportRows = data.results;
      }
    }
    const headers = [
      'Rank',
      'Symbol',
      'Company Name',
      'Status',
      'Reporting Period',
      'Effective Date',
      'ROE (%)',
      'ROA (%)',
      'NIM (%)',
      'Gross NPA (%)',
      'Net NPA (%)',
      'PCR (%)',
      'CRAR (%)',
      'CASA (%)',
      'Cost-to-Income (%)',
      'Loan Growth YoY (%)',
      'Deposit Growth YoY (%)',
      'P/B',
      'P/E',
      'Composite F-Score',
    ];
    const rows = exportRows.map((r) => [
      r.rank ?? '',
      r.symbol,
      `"${(r.company_name || '').replace(/"/g, '""')}"`,
      r.is_active ? 'Active' : 'Excluded',
      r.reporting_period,
      r.as_of_date,
      r.roe ?? '',
      r.roa ?? '',
      r.nim ?? '',
      r.gnpa_ratio ?? '',
      r.nnpa_ratio ?? '',
      r.provision_coverage_ratio ?? '',
      r.crar ?? '',
      r.casa_ratio ?? '',
      r.cost_to_income_ratio ?? '',
      r.loan_growth_yoy ?? '',
      r.deposit_growth_yoy ?? '',
      r.pb_ratio ?? '',
      r.pe_ratio ?? '',
      r.composite_f_score ?? '',
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'bankquant_screener_results.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  const totalPages = data?.total_pages ?? 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Filter Controls */}
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          runScreener();
        }}
        aria-label="Fundamental stock screener filters"
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.75rem' }}>
          <div>
            <h2 style={{ fontSize: '1.1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <Filter size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
              <span>Fundamental Stock Screener</span>
              <InfoIcon termKey="screener_snapshot" />
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Search by bank or ticker, set point-in-time min/max bounds, paginate results, and export matched banks.
            </p>
            <PermanentExplanation termKey="metric_bounds_filter" />
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button type="button" className="btn" onClick={resetFilters}>
              <RotateCcw size={15} aria-hidden="true" />
              Reset All Filters
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!data || data.matched_count === 0}
              onClick={exportCsv}
            >
              <Download size={15} aria-hidden="true" />
              Export CSV
            </button>
          </div>
        </div>

        {/* Search, Snapshot Date, Sort, Page Size */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))',
            gap: '0.85rem',
            marginBottom: '1rem',
          }}
        >
          <div className="field-group" style={{ gridColumn: 'span 2' }}>
            <label htmlFor="scr-search" className="field-label">Search Bank Name or Ticker</label>
            <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
              <div style={{ position: 'relative', flex: 1 }}>
                <Search
                  size={14}
                  aria-hidden="true"
                  style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }}
                />
                <input
                  id="scr-search"
                  type="text"
                  className="input"
                  style={{ paddingLeft: '2rem', width: '100%' }}
                  placeholder="e.g. HDFC, SBIN, Kotak, Axis..."
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                />
              </div>
              {search && (
                <button
                  type="button"
                  className="btn-tab"
                  aria-label="Clear search"
                  onClick={() => {
                    setSearch('');
                    setPage(1);
                  }}
                >
                  <X size={13} aria-hidden="true" /> Clear
                </button>
              )}
            </div>
          </div>

          <div className="field-group">
            <label htmlFor="scr-as-of" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
              <span>Observation Cutoff Date</span>
              <InfoIcon termKey="screener_snapshot" />
            </label>
            <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
              <input
                id="scr-as-of"
                type="date"
                className="input mono"
                value={asOfDate}
                onChange={(e) => {
                  setAsOfDate(e.target.value);
                  setPage(1);
                }}
              />
              {asOfDate && (
                <button
                  type="button"
                  className="btn-tab"
                  aria-label="Clear observation date"
                  onClick={() => {
                    setAsOfDate('');
                    setPage(1);
                  }}
                >
                  <X size={13} aria-hidden="true" />
                </button>
              )}
            </div>
          </div>

          <div className="field-group">
            <label htmlFor="scr-sort-by" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
              <span>Rank / Sort By</span>
              <InfoIcon termKey="screener_rank" />
            </label>
            <select
              id="scr-sort-by"
              className="select"
              value={sortBy}
              onChange={(e) => {
                setSortBy(e.target.value);
                setPage(1);
              }}
            >
              <option value="composite_f_score">Composite F-Score</option>
              <option value="roe">ROE (%)</option>
              <option value="roa">ROA (%)</option>
              <option value="nim">NIM (%)</option>
              <option value="gnpa_ratio">Gross NPA (%)</option>
              <option value="nnpa_ratio">Net NPA (%)</option>
              <option value="provision_coverage_ratio">PCR (%)</option>
              <option value="crar">CRAR (%)</option>
              <option value="casa_ratio">CASA (%)</option>
              <option value="cost_to_income_ratio">Cost-to-Income (%)</option>
              <option value="loan_growth_yoy">Loan Growth YoY (%)</option>
              <option value="deposit_growth_yoy">Deposit Growth YoY (%)</option>
              <option value="pb_ratio">P/B Ratio</option>
              <option value="pe_ratio">P/E Ratio</option>
              <option value="symbol">Ticker Symbol</option>
              <option value="company_name">Company Name</option>
            </select>
          </div>

          <div className="field-group">
            <label htmlFor="scr-sort-dir" className="field-label">Order</label>
            <select
              id="scr-sort-dir"
              className="select"
              value={sortDir}
              onChange={(e) => {
                setSortDir(e.target.value as 'desc' | 'asc');
                setPage(1);
              }}
            >
              <option value="desc">Descending</option>
              <option value="asc">Ascending</option>
            </select>
          </div>
        </div>

        {/* Min / Max Numerical Filter Bounds across Available Metrics */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(225px, 1fr))',
            gap: '0.7rem',
          }}
        >
          {METRIC_BOUNDS.map((spec) => {
            const val = boundValues[spec.key] || { min: '', max: '' };
            const universeB = data?.bounds?.[spec.key];
            const hasVal = val.min !== '' || val.max !== '';
            return (
              <div
                key={spec.key}
                style={{
                  minWidth: 0,
                  border: '1px solid var(--border)',
                  borderRadius: 8,
                  padding: '0.55rem 0.65rem',
                  background: hasVal ? 'rgba(56, 189, 248, 0.05)' : undefined,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem', gap: '0.35rem' }}>
                  <span className="field-label" style={{ marginBottom: 0, display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                    <span>{spec.label}</span>
                    <InfoIcon termKey={spec.key} />
                  </span>
                  {hasVal ? (
                    <button
                      type="button"
                      className="btn-tab"
                      style={{ fontSize: '0.7rem', padding: '0.1rem 0.4rem' }}
                      onClick={() => clearMetricBound(spec.key)}
                    >
                      Clear
                    </button>
                  ) : universeB ? (
                    <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>
                      {universeB.min}–{universeB.max}
                    </span>
                  ) : null}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)', gap: '0.4rem' }}>
                  <input
                    id={`scr-min-${spec.key}`}
                    aria-label={`Min ${spec.label}`}
                    type="number"
                    step={spec.step}
                    className="input mono"
                    style={{ width: '100%', minWidth: 0 }}
                    placeholder="Min"
                    value={val.min}
                    onChange={(e) => updateBound(spec.key, 'min', e.target.value)}
                  />
                  <input
                    id={`scr-max-${spec.key}`}
                    aria-label={`Max ${spec.label}`}
                    type="number"
                    step={spec.step}
                    className="input mono"
                    style={{ width: '100%', minWidth: 0 }}
                    placeholder="Max"
                    value={val.max}
                    onChange={(e) => updateBound(spec.key, 'max', e.target.value)}
                  />
                </div>
              </div>
            );
          })}
        </div>

        {/* Active Filters & Universe Status */}
        <div style={{ marginTop: '0.9rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.85rem', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={activeOnly}
              onChange={(e) => {
                setActiveOnly(e.target.checked);
                setPage(1);
              }}
              style={{ width: 16, height: 16 }}
            />
            <span>Show active NIFTY Bank constituents only (exclude historical removals)</span>
            <InfoIcon termKey="screener_active_only" />
          </label>
          {data && (
            <div role="status" aria-live="polite" className="badge badge-accent">
              Matched {data.matched_count} of {data.total_universe} banks
              {data.observation_date_max ? ` (Snapshot: ${data.observation_date_max})` : ''}
            </div>
          )}
        </div>

        {data?.active_filters && data.active_filters.length > 0 && (
          <div style={{ marginTop: '0.65rem', display: 'flex', flexWrap: 'wrap', gap: '0.4rem', alignItems: 'center' }}>
            <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)', fontWeight: 600 }}>Active Filters:</span>
            {data.active_filters.map((f, idx) => (
              <span key={idx} className="badge badge-accent" style={{ fontSize: '0.75rem' }}>
                {f}
              </span>
            ))}
          </div>
        )}
      </form>

      {/* Results Table + Pagination */}
      {loading && <LoadingState message="Screening constituent banks..." />}
      {error && <ErrorState message={error} onRetry={runScreener} />}
      {!loading && !error && data && data.results.length === 0 && (
        <EmptyState
          title="No banks match all active filters"
          description={
            data.out_of_range
              ? `Requested page ${data.page} exceeds total pages (${data.total_pages}). Return to page 1.`
              : 'Relax search keywords or numerical thresholds, or reset filters to inspect the NIFTY Bank universe.'
          }
        />
      )}
      {!loading && !error && data && data.results.length > 0 && (
        <div className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Fundamental stock screener ranked results</caption>
              <thead>
                <tr>
                  <th scope="col"><TermLabel label="Rank" termKey="screener_rank" /></th>
                  <th scope="col">Bank</th>
                  <th scope="col"><TermLabel label="As Of" termKey="effective_date" /></th>
                  <th scope="col"><TermLabel label="F-Score" termKey="composite_f_score" /></th>
                  <th scope="col"><TermLabel label="ROE" termKey="roe" /></th>
                  <th scope="col"><TermLabel label="ROA" termKey="roa" /></th>
                  <th scope="col"><TermLabel label="NIM" termKey="nim" /></th>
                  <th scope="col"><TermLabel label="GNPA" termKey="gnpa_ratio" /></th>
                  <th scope="col"><TermLabel label="NNPA" termKey="nnpa_ratio" /></th>
                  <th scope="col"><TermLabel label="PCR" termKey="provision_coverage_ratio" /></th>
                  <th scope="col"><TermLabel label="CRAR" termKey="crar" /></th>
                  <th scope="col"><TermLabel label="CASA" termKey="casa_ratio" /></th>
                  <th scope="col"><TermLabel label="Cost/Inc" termKey="cost_to_income_ratio" /></th>
                  <th scope="col"><TermLabel label="Loan YoY" termKey="loan_growth_yoy" /></th>
                  <th scope="col"><TermLabel label="Dep YoY" termKey="deposit_growth_yoy" /></th>
                  <th scope="col"><TermLabel label="P/B" termKey="pb_ratio" /></th>
                  <th scope="col"><TermLabel label="P/E" termKey="pe_ratio" /></th>
                  <th scope="col"><TermLabel label="Status" termKey="constituent_status" /></th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <tr key={row.symbol}>
                    <td className="mono" style={{ textAlign: 'left', fontWeight: 700 }}>#{row.rank}</td>
                    <td style={{ textAlign: 'left' }}>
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
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>{row.company_name}</div>
                    </td>
                    <td className="mono" style={{ fontSize: '0.76rem' }}>
                      <div>{row.reporting_period}</div>
                      <div style={{ color: 'var(--text-muted)' }}>{row.as_of_date ? String(row.as_of_date).slice(0, 10) : '—'}</div>
                    </td>
                    <td>
                      <ReturnValue value={row.composite_f_score} digits={3} suffix="" />
                    </td>
                    <td className="mono">{formatPct(row.roe)}</td>
                    <td className="mono">{formatPct(row.roa)}</td>
                    <td className="mono">{formatPct(row.nim)}</td>
                    <td className="mono">{formatPct(row.gnpa_ratio)}</td>
                    <td className="mono">{formatPct(row.nnpa_ratio)}</td>
                    <td className="mono">{formatPct(row.provision_coverage_ratio)}</td>
                    <td className="mono">{formatPct(row.crar)}</td>
                    <td className="mono">{formatPct(row.casa_ratio)}</td>
                    <td className="mono">{formatPct(row.cost_to_income_ratio)}</td>
                    <td className="mono">{formatPct(row.loan_growth_yoy)}</td>
                    <td className="mono">{formatPct(row.deposit_growth_yoy)}</td>
                    <td className="mono">{formatNum(row.pb_ratio, 2)}</td>
                    <td className="mono">{formatNum(row.pe_ratio, 2)}</td>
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

          {/* Pagination Controls */}
          <div
            style={{
              marginTop: '1rem',
              paddingTop: '0.85rem',
              borderTop: '1px solid var(--border)',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '0.75rem',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
              <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                Showing {data.pagination?.start_index ?? 1}–{data.pagination?.end_index ?? data.results.length} of{' '}
                <strong>{data.matched_count}</strong> matched banks
              </span>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.8rem' }}>
                <span>Rows/page:</span>
                <select
                  aria-label="Screener rows per page"
                  className="select"
                  style={{ width: 'auto', padding: '0.25rem 0.5rem' }}
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                >
                  <option value={5}>5</option>
                  <option value={10}>10</option>
                  <option value={14}>14</option>
                  <option value={25}>25</option>
                </select>
              </label>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
              <button
                type="button"
                className="btn-tab"
                disabled={!data.has_prev}
                onClick={() => setPage(1)}
                aria-label="First page"
              >
                <ChevronsLeft size={14} aria-hidden="true" /> First
              </button>
              <button
                type="button"
                className="btn-tab"
                disabled={!data.has_prev}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                aria-label="Previous page"
              >
                <ChevronLeft size={14} aria-hidden="true" /> Prev
              </button>
              <span className="mono" style={{ fontSize: '0.82rem', padding: '0 0.5rem' }}>
                Page {data.page} of {totalPages}
              </span>
              <button
                type="button"
                className="btn-tab"
                disabled={!data.has_next}
                onClick={() => setPage((p) => (totalPages > 0 ? Math.min(totalPages, p + 1) : p + 1))}
                aria-label="Next page"
              >
                Next <ChevronRight size={14} aria-hidden="true" />
              </button>
              <button
                type="button"
                className="btn-tab"
                disabled={!data.has_next || totalPages === 0}
                onClick={() => setPage(totalPages)}
                aria-label="Last page"
              >
                Last <ChevronsRight size={14} aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
