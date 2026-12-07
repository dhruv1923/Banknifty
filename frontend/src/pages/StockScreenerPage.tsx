import React, { useEffect, useState } from 'react';
import { Download, Filter, RotateCcw } from 'lucide-react';
import { fetchApi, formatNum, formatPct } from '../api';
import { EmptyState, ErrorState, LoadingState, ReturnValue } from '../components/ui';
import type { BankFundamentalRow } from '../types';

interface ScreenerResponse {
  total_universe: number;
  matched_count: number;
  bounds: Record<string, { min: number; max: number }>;
  results: BankFundamentalRow[];
}

export function StockScreenerPage({ onSelectBank }: { onSelectBank: (symbol: string) => void }) {
  const [minRoe, setMinRoe] = useState<string>('');
  const [minRoa, setMinRoa] = useState<string>('');
  const [minNim, setMinNim] = useState<string>('');
  const [maxGnpa, setMaxGnpa] = useState<string>('');
  const [maxNnpa, setMaxNnpa] = useState<string>('');
  const [minCrar, setMinCrar] = useState<string>('');
  const [minCasa, setMinCasa] = useState<string>('');
  const [maxCostInc, setMaxCostInc] = useState<string>('');
  const [activeOnly, setActiveOnly] = useState<boolean>(false);
  const [sortBy, setSortBy] = useState<string>('composite_f_score');
  const [sortDir, setSortDir] = useState<'desc' | 'asc'>('desc');

  const [data, setData] = useState<ScreenerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runScreener = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchApi<ScreenerResponse>('/screener', {
        min_roe: minRoe,
        min_roa: minRoa,
        min_nim: minNim,
        max_gnpa: maxGnpa,
        max_nnpa: maxNnpa,
        min_crar: minCrar,
        min_casa: minCasa,
        max_cost_to_income: maxCostInc,
        active_only: activeOnly,
        sort_by: sortBy,
        sort_dir: sortDir,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Screener request failed');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runScreener();
  }, [minRoe, minRoa, minNim, maxGnpa, maxNnpa, minCrar, minCasa, maxCostInc, activeOnly, sortBy, sortDir]);

  const resetFilters = () => {
    setMinRoe('');
    setMinRoa('');
    setMinNim('');
    setMaxGnpa('');
    setMaxNnpa('');
    setMinCrar('');
    setMinCasa('');
    setMaxCostInc('');
    setActiveOnly(false);
    setSortBy('composite_f_score');
    setSortDir('desc');
  };

  const exportCsv = () => {
    if (!data || data.results.length === 0) return;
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
      'CRAR (%)',
      'CASA (%)',
      'Cost-to-Income (%)',
      'Composite F-Score',
    ];
    const rows = data.results.map((r) => [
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
      r.crar ?? '',
      r.casa_ratio ?? '',
      r.cost_to_income_ratio ?? '',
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
              Fundamental Stock Screener
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Filter NIFTY Bank constituents using their latest available point-in-time ratios, rank results, and export to CSV.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button type="button" className="btn" onClick={resetFilters}>
              <RotateCcw size={15} aria-hidden="true" />
              Reset Filters
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!data || data.results.length === 0}
              onClick={exportCsv}
            >
              <Download size={15} aria-hidden="true" />
              Export CSV
            </button>
          </div>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
            gap: '0.85rem',
          }}
        >
          <div className="field-group">
            <label htmlFor="scr-min-roe" className="field-label">Min ROE (%)</label>
            <input
              id="scr-min-roe"
              type="number"
              step="0.5"
              className="input mono"
              placeholder={data?.bounds?.roe ? `${data.bounds.roe.min} – ${data.bounds.roe.max}` : 'e.g. 12'}
              value={minRoe}
              onChange={(e) => setMinRoe(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-min-roa" className="field-label">Min ROA (%)</label>
            <input
              id="scr-min-roa"
              type="number"
              step="0.1"
              className="input mono"
              placeholder={data?.bounds?.roa ? `${data.bounds.roa.min} – ${data.bounds.roa.max}` : 'e.g. 1.0'}
              value={minRoa}
              onChange={(e) => setMinRoa(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-min-nim" className="field-label">Min NIM (%)</label>
            <input
              id="scr-min-nim"
              type="number"
              step="0.1"
              className="input mono"
              placeholder={data?.bounds?.nim ? `${data.bounds.nim.min} – ${data.bounds.nim.max}` : 'e.g. 3.0'}
              value={minNim}
              onChange={(e) => setMinNim(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-max-gnpa" className="field-label">Max Gross NPA (%)</label>
            <input
              id="scr-max-gnpa"
              type="number"
              step="0.25"
              className="input mono"
              placeholder={data?.bounds?.gnpa_ratio ? `${data.bounds.gnpa_ratio.min} – ${data.bounds.gnpa_ratio.max}` : 'e.g. 4.0'}
              value={maxGnpa}
              onChange={(e) => setMaxGnpa(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-max-nnpa" className="field-label">Max Net NPA (%)</label>
            <input
              id="scr-max-nnpa"
              type="number"
              step="0.1"
              className="input mono"
              placeholder={data?.bounds?.nnpa_ratio ? `${data.bounds.nnpa_ratio.min} – ${data.bounds.nnpa_ratio.max}` : 'e.g. 1.5'}
              value={maxNnpa}
              onChange={(e) => setMaxNnpa(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-min-crar" className="field-label">Min CRAR (%)</label>
            <input
              id="scr-min-crar"
              type="number"
              step="0.5"
              className="input mono"
              placeholder="e.g. 15.0"
              value={minCrar}
              onChange={(e) => setMinCrar(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-min-casa" className="field-label">Min CASA (%)</label>
            <input
              id="scr-min-casa"
              type="number"
              step="1"
              className="input mono"
              placeholder="e.g. 40.0"
              value={minCasa}
              onChange={(e) => setMinCasa(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-max-ci" className="field-label">Max Cost/Income (%)</label>
            <input
              id="scr-max-ci"
              type="number"
              step="1"
              className="input mono"
              placeholder="e.g. 52.0"
              value={maxCostInc}
              onChange={(e) => setMaxCostInc(e.target.value)}
            />
          </div>

          <div className="field-group">
            <label htmlFor="scr-sort-by" className="field-label">Rank By</label>
            <select
              id="scr-sort-by"
              className="select"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
            >
              <option value="composite_f_score">Composite F-Score</option>
              <option value="roe">ROE (%)</option>
              <option value="roa">ROA (%)</option>
              <option value="nim">NIM (%)</option>
              <option value="gnpa_ratio">Gross NPA (%)</option>
              <option value="nnpa_ratio">Net NPA (%)</option>
              <option value="crar">CRAR (%)</option>
              <option value="casa_ratio">CASA (%)</option>
              <option value="cost_to_income_ratio">Cost-to-Income (%)</option>
            </select>
          </div>

          <div className="field-group">
            <label htmlFor="scr-sort-dir" className="field-label">Order</label>
            <select
              id="scr-sort-dir"
              className="select"
              value={sortDir}
              onChange={(e) => setSortDir(e.target.value as 'desc' | 'asc')}
            >
              <option value="desc">Highest First</option>
              <option value="asc">Lowest First</option>
            </select>
          </div>
        </div>

        <div style={{ marginTop: '0.85rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.85rem', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={activeOnly}
              onChange={(e) => setActiveOnly(e.target.checked)}
              style={{ width: 16, height: 16 }}
            />
            Show active NIFTY Bank constituents only (exclude historical removals)
          </label>
          {data && (
            <div role="status" aria-live="polite" className="badge badge-accent">
              Showing {data.matched_count} of {data.total_universe} banks
            </div>
          )}
        </div>
      </form>

      {/* Results Table */}
      {loading && <LoadingState message="Screening constituent banks..." />}
      {error && <ErrorState message={error} onRetry={runScreener} />}
      {!loading && !error && data && data.results.length === 0 && (
        <EmptyState
          title="No banks match all active filters"
          description="Relax one or more ratio thresholds or reset filters to inspect the full NIFTY Bank universe."
        />
      )}
      {!loading && !error && data && data.results.length > 0 && (
        <div className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Fundamental stock screener ranked results</caption>
              <thead>
                <tr>
                  <th scope="col">Rank</th>
                  <th scope="col">Bank</th>
                  <th scope="col">Period</th>
                  <th scope="col">F-Score</th>
                  <th scope="col">ROE</th>
                  <th scope="col">ROA</th>
                  <th scope="col">NIM</th>
                  <th scope="col">Gross NPA</th>
                  <th scope="col">Net NPA</th>
                  <th scope="col">CRAR</th>
                  <th scope="col">CASA</th>
                  <th scope="col">Cost/Inc</th>
                  <th scope="col">Status</th>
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
                    <td className="mono">{row.reporting_period}</td>
                    <td>
                      <ReturnValue value={row.composite_f_score} digits={3} suffix="" />
                    </td>
                    <td className="mono">{formatPct(row.roe)}</td>
                    <td className="mono">{formatPct(row.roa)}</td>
                    <td className="mono">{formatPct(row.nim)}</td>
                    <td className="mono">{formatPct(row.gnpa_ratio)}</td>
                    <td className="mono">{formatPct(row.nnpa_ratio)}</td>
                    <td className="mono">{formatPct(row.crar)}</td>
                    <td className="mono">{formatPct(row.casa_ratio)}</td>
                    <td className="mono">{formatPct(row.cost_to_income_ratio)}</td>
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
      )}
    </div>
  );
}
