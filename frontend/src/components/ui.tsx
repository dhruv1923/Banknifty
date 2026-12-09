import React, { useId, useState } from 'react';
import {
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  Info,
  Loader2,
  Minus,
  RefreshCw,
  Table as TableIcon,
} from 'lucide-react';
import { InfoIcon, PermanentExplanation } from './HelpTooltip';
import { getGlossaryEntry } from '../data/glossary';

export function KpiCard({
  label,
  value,
  subtext,
  tone = 'neutral',
  icon,
  helpKey,
  helpSummary,
}: {
  label: string;
  value: string;
  subtext?: string;
  tone?: 'neutral' | 'positive' | 'negative' | 'accent';
  icon?: React.ReactNode;
  helpKey?: string;
  helpSummary?: string | false;
}) {
  const valueColor =
    tone === 'positive'
      ? 'var(--positive)'
      : tone === 'negative'
      ? 'var(--negative)'
      : tone === 'accent'
      ? 'var(--accent-text)'
      : 'var(--text-primary)';

  const permanentNote =
    helpSummary === false
      ? undefined
      : typeof helpSummary === 'string'
      ? helpSummary
      : helpKey
      ? getGlossaryEntry(helpKey)?.shortText
      : undefined;

  return (
    <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem' }}>
        <span className="field-label" style={{ margin: 0, lineHeight: 1.4 }}>
          {label}
          {helpKey && (
            <span style={{ display: 'inline-flex', verticalAlign: 'middle', marginLeft: '0.28rem' }}>
              <InfoIcon termKey={helpKey} />
            </span>
          )}
        </span>
        {icon && <span style={{ color: 'var(--accent-text)', display: 'inline-flex', flexShrink: 0 }} aria-hidden="true">{icon}</span>}
      </div>
      <div className="mono" style={{ fontSize: '1.65rem', fontWeight: 700, color: valueColor, lineHeight: 1.2 }}>
        {value}
      </div>
      {subtext && (
        <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
          {subtext}
        </div>
      )}
      {permanentNote && <PermanentExplanation termKey={helpKey} text={permanentNote} />}
    </div>
  );
}

export function ReturnValue({
  value,
  digits = 2,
  suffix = '%',
}: {
  value: number | null | undefined;
  digits?: number;
  suffix?: string;
}) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return <span style={{ color: 'var(--text-muted)' }}>Unavailable</span>;
  }
  const isPos = value > 0;
  const isNeg = value < 0;
  const color = isPos ? 'var(--positive)' : isNeg ? 'var(--negative)' : 'var(--text-secondary)';
  const prefix = isPos ? '+' : '';

  return (
    <span
      className="mono"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '0.2rem',
        color,
        fontWeight: 600,
      }}
    >
      {isPos ? (
        <ArrowUpRight size={14} aria-hidden="true" />
      ) : isNeg ? (
        <ArrowDownRight size={14} aria-hidden="true" />
      ) : (
        <Minus size={12} aria-hidden="true" />
      )}
      <span>
        {prefix}
        {value.toFixed(digits)}
        {suffix}
      </span>
    </span>
  );
}

export function LoadingState({ message = 'Loading empirical dataset...' }: { message?: string }) {
  return (
    <div
      className="panel"
      role="status"
      aria-live="polite"
      aria-busy="true"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: '0.75rem',
        padding: '2.5rem 1.5rem',
        color: 'var(--text-secondary)',
      }}
    >
      <Loader2 size={20} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorState({
  title = 'Unable to load data',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      className="panel"
      role="alert"
      style={{
        borderColor: 'var(--negative-border)',
        background: 'var(--negative-bg)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '1rem',
        flexWrap: 'wrap',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem' }}>
        <AlertCircle size={20} style={{ color: 'var(--negative)', flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
        <div>
          <div style={{ fontWeight: 700, color: 'var(--text-primary)' }}>{title}</div>
          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginTop: '0.15rem' }}>{message}</div>
        </div>
      </div>
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          <RefreshCw size={15} aria-hidden="true" />
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div
      className="panel"
      role="status"
      style={{
        textAlign: 'center',
        padding: '2.25rem 1.5rem',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: '0.5rem',
      }}
    >
      <Info size={24} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
      <div style={{ fontWeight: 700, fontSize: '1rem' }}>{title}</div>
      <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)', maxWidth: 520 }}>{description}</p>
    </div>
  );
}

export interface TableColumn {
  key: string;
  label: string;
  format?: (val: unknown) => string;
}

export function AccessibleChart({
  title,
  description,
  summary,
  helpKey,
  height = 320,
  children,
  tableData,
  tableColumns,
  headerActions,
}: {
  title: string;
  description: string;
  summary?: string;
  helpKey?: string;
  height?: number;
  children: React.ReactNode;
  tableData?: ReadonlyArray<object>;
  tableColumns?: TableColumn[];
  headerActions?: React.ReactNode;
}) {
  const titleId = useId();
  const descId = useId();
  const [showTable, setShowTable] = useState(false);

  const hasTable = Boolean(tableData && tableData.length > 0 && tableColumns && tableColumns.length > 0);

  return (
    <figure className="panel" role="region" aria-labelledby={titleId} aria-describedby={descId} style={{ margin: 0 }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          gap: '0.75rem',
          flexWrap: 'wrap',
          marginBottom: '0.85rem',
        }}
      >
        <div>
          <h3
            id={titleId}
            style={{
              fontSize: '1rem',
              fontWeight: 700,
              color: 'var(--text-primary)',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.35rem',
              flexWrap: 'wrap',
            }}
          >
            <span>{title}</span>
            {helpKey && <InfoIcon termKey={helpKey} />}
          </h3>
          <p id={descId} style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
            {description}
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          {headerActions}
          {hasTable && (
            <button
              type="button"
              className="btn"
              style={{ minHeight: 32, padding: '0.25rem 0.65rem', fontSize: '0.78rem' }}
              aria-expanded={showTable}
              onClick={() => setShowTable((prev) => !prev)}
            >
              <TableIcon size={14} aria-hidden="true" />
              {showTable ? 'Show Chart' : 'Data Table'}
            </button>
          )}
        </div>
      </div>

      {summary && (
        <div
          style={{
            fontSize: '0.8rem',
            color: 'var(--text-secondary)',
            background: 'var(--bg-subtle)',
            borderLeft: '3px solid var(--accent)',
            padding: '0.45rem 0.75rem',
            borderRadius: '0 6px 6px 0',
            marginBottom: '0.85rem',
          }}
        >
          {summary}
        </div>
      )}

      {showTable && hasTable && tableData && tableColumns ? (
        <div className="table-wrap" style={{ maxHeight: height, overflowY: 'auto' }}>
          <table className="data-table">
            <caption className="sr-only">{title} — Equivalent Data Table</caption>
            <thead>
              <tr>
                {tableColumns.map((col) => (
                  <th key={col.key} scope="col">{col.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableData.slice(0, 120).map((row, idx) => (
                <tr key={idx}>
                  {tableColumns.map((col) => {
                    const raw = (row as Record<string, unknown>)[col.key];
                    const formatted = col.format ? col.format(raw) : raw === null || raw === undefined ? 'Unavailable' : String(raw);
                    return <td key={col.key} className={typeof raw === 'number' ? 'mono' : undefined}>{formatted}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ width: '100%', height }}>{children}</div>
      )}
    </figure>
  );
}
