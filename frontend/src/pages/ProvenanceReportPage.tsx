import React, { useEffect, useState } from 'react';
import { Database, ExternalLink, FileText, ShieldCheck } from 'lucide-react';
import { fetchApi } from '../api';
import { InfoIcon, PermanentExplanation, TermLabel } from '../components/HelpTooltip';
import { ErrorState, KpiCard, LoadingState } from '../components/ui';
import type { DataSourceItem } from '../types';

interface ConstituentHistoryRow {
  membership_id: string;
  symbol: string;
  company_name: string;
  index_name: string;
  effective_from: string;
  effective_to: string | null;
  source: string;
  source_reference?: string;
}

interface DataQualityReport {
  status: string;
  quality_score: number;
  total_observations: number;
  duplicate_observations: number;
  anomalies_detected: string[];
}

export function ProvenanceReportPage() {
  const [sources, setSources] = useState<DataSourceItem[]>([]);
  const [history, setHistory] = useState<ConstituentHistoryRow[]>([]);
  const [quality, setQuality] = useState<DataQualityReport | null>(null);
  const [provenance, setProvenance] = useState<Record<string, { content_hash?: string; retrieved_at?: string; row_count?: number }>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [sRes, hRes, qRes, pRes] = await Promise.all([
        fetchApi<DataSourceItem[]>('/data-sources'),
        fetchApi<ConstituentHistoryRow[]>('/constituents/history'),
        fetchApi<DataQualityReport>('/data-quality'),
        fetchApi<Record<string, { content_hash?: string; retrieved_at?: string; row_count?: number }>>('/provenance'),
      ]);
      setSources(sRes);
      setHistory(hRes);
      setQuality(qRes);
      setProvenance(pRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load provenance & audit records');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  if (loading) return <LoadingState message="Loading data provenance, constituent history, and research report..." />;
  if (error) return <ErrorState message={error} onRetry={loadAll} />;

  const provEntries = Object.values(provenance);
  const latestProv = provEntries[0];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Quality Audit Strip */}
      <div className="kpi-grid">
        <KpiCard
          label="Data Quality Score"
          value={quality ? `${quality.quality_score.toFixed(1)} / 100` : 'Unavailable'}
          subtext={`Audit Status: ${quality?.status ?? 'Unknown'}`}
          tone="positive"
          icon={<ShieldCheck size={18} />}
          helpKey="data_quality_score"
        />
        <KpiCard
          label="Duplicate Keys"
          value={quality ? String(quality.duplicate_observations) : 'Unavailable'}
          subtext="Primary key: (symbol, as_of_date)"
          icon={<Database size={18} />}
          helpKey="duplicate_keys"
        />
        <KpiCard
          label="Anomalies Flagged"
          value={quality ? String(quality.anomalies_detected.length) : 'Unavailable'}
          subtext="CRAR < 0 or GNPA > 100% checks"
          helpKey="anomalies_flagged"
        />
        <KpiCard
          label="Panel SHA-256 Digest"
          value={latestProv?.content_hash ? `${latestProv.content_hash.slice(0, 12)}...` : 'N/A'}
          subtext={latestProv?.row_count ? `${latestProv.row_count} hashed observations` : 'Provenance registry'}
          helpKey="panel_sha256"
        />
      </div>

      {/* Data Sources & Honest Provenance */}
      <div className="panel">
        <h2 style={{ fontSize: '1.05rem', fontWeight: 700, marginBottom: '0.25rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
          <span>Active Dataset Provenance &amp; Ingestion Adapters</span>
          <InfoIcon termKey="provenance_mode" />
        </h2>
        <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
          Reflects the exact active records stored in DuckDB (`data/processed/research_bank.duckdb`) alongside available ingestion adapters.
        </p>
        <PermanentExplanation termKey="lookahead_bias_control" />
        <div className="grid-2" style={{ marginTop: '0.75rem' }}>
          {sources.map((src) => (
            <div key={src.id} className="panel" style={{ background: 'var(--bg-subtle)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem', marginBottom: '0.4rem' }}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: '0.96rem' }}>{src.name}</div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{src.provider}</div>
                </div>
                <span className="badge badge-accent">{src.status}</span>
              </div>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginBottom: '0.6rem' }}>{src.scope}</p>
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                <strong>Bias Control <InfoIcon termKey="lookahead_bias_control" />:</strong> {src.bias_mitigation}
              </div>
              <div className="mono" style={{ fontSize: '0.76rem', color: 'var(--accent-text)', marginTop: '0.45rem' }}>
                {src.records}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Point-in-Time Constituent History */}
      <div className="panel">
        <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.25rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
          <span>Point-in-Time NIFTY Bank Constituent Membership History ({history.length} Banks)</span>
          <InfoIcon termKey="survivorship_bias_control" />
        </h3>
        <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: '0.75rem' }}>
          Tracks inclusions (IDFC First, Bandhan, AU Bank) and exclusions (Yes Bank, RBL Bank) to prevent survivorship bias.
        </p>
        <div className="table-wrap">
          <table className="data-table">
            <caption className="sr-only">NIFTY Bank point-in-time constituent membership history</caption>
            <thead>
              <tr>
                <th scope="col">Ticker</th>
                <th scope="col">Company Name</th>
                <th scope="col"><TermLabel label="Effective From" termKey="isin" /></th>
                <th scope="col"><TermLabel label="Effective To" termKey="isin" /></th>
                <th scope="col">Reference</th>
                <th scope="col"><TermLabel label="Status" termKey="constituent_status" /></th>
              </tr>
            </thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.membership_id}>
                  <td className="mono" style={{ fontWeight: 700 }}>{h.symbol}</td>
                  <td style={{ textAlign: 'left' }}>{h.company_name}</td>
                  <td className="mono">{h.effective_from.slice(0, 10)}</td>
                  <td className="mono">{h.effective_to ? h.effective_to.slice(0, 10) : 'Active'}</td>
                  <td className="mono" style={{ fontSize: '0.78rem' }}>{h.source_reference || h.source}</td>
                  <td>
                    <span className={`badge ${h.effective_to ? 'badge-warning' : 'badge-positive'}`}>
                      {h.effective_to ? 'Excluded' : 'Active'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Research Paper Preview */}
      <div className="panel">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem', flexWrap: 'wrap', gap: '0.5rem' }}>
          <div>
            <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <FileText size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
              Generated Empirical Research Report
            </h3>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              HTML manuscript generated by `ResearchReportGenerator`.
            </p>
          </div>
          <a
            href="/api/reports/paper"
            target="_blank"
            rel="noreferrer"
            className="btn"
            style={{ textDecoration: 'none' }}
          >
            <ExternalLink size={15} aria-hidden="true" />
            Open Full Report
          </a>
        </div>
        <iframe
          src="/api/reports/paper"
          title="BANKQUANT Empirical Research Report"
          style={{
            width: '100%',
            height: 560,
            border: '1px solid var(--border-color)',
            borderRadius: 8,
            background: '#ffffff',
          }}
        />
      </div>
    </div>
  );
}
