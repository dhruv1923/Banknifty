import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Briefcase, Play, RotateCcw, Sliders } from 'lucide-react';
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
import { fetchApi, formatNum, formatPct, postApi } from '../api';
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
  CustomPortfolioResponse,
  DateRange,
  PortfolioAnalysisResponse,
  PortfolioStrategySummary,
  RebalanceLogEntry,
  StrategyBacktestResponse,
} from '../types';

type PortfolioTab = 'overview' | 'custom' | 'strategy';

const FACTOR_OPTIONS = [
  { value: 'composite_f_score', label: 'Composite F-Score' },
  { value: 'roa', label: 'Return on Assets (ROA)' },
  { value: 'roe', label: 'Return on Equity (ROE)' },
  { value: 'nim', label: 'Net Interest Margin (NIM)' },
  { value: 'nnpa_ratio', label: 'Net NPA Ratio' },
  { value: 'gnpa_ratio', label: 'Gross NPA Ratio' },
  { value: 'provision_coverage_ratio', label: 'Provision Coverage (PCR)' },
  { value: 'crar', label: 'Capital Adequacy (CRAR)' },
  { value: 'casa_ratio', label: 'CASA Deposit Ratio' },
  { value: 'cost_to_income_ratio', label: 'Cost-to-Income Ratio' },
  { value: 'loan_growth_yoy', label: 'Loan Growth YoY (%)' },
  { value: 'deposit_growth_yoy', label: 'Deposit Growth YoY (%)' },
  { value: 'pb_ratio', label: 'Price-to-Book (P/B)' },
  { value: 'pe_ratio', label: 'Price-to-Earnings (P/E)' },
];

const FREQUENCY_HORIZON_MAP: Record<string, string> = {
  quarterly: '3m',
  semi_annual: '6m',
  annual: '12m',
};

function PerformanceSummaryTable({
  rows,
  title,
  marPct,
  costBps,
}: {
  rows: PortfolioStrategySummary[];
  title: string;
  marPct: number;
  costBps: number;
}) {
  return (
    <div className="panel">
      <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
        <span>{title}</span>
        <InfoIcon termKey="sortino_ratio" />
      </h3>
      <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: '0.3rem' }}>
        Net of {costBps} bps/unit traded &bull; Sortino uses MAR = {marPct.toFixed(2)}% p.a. (annualized downside deviation across all periods).
      </p>
      <PermanentExplanation termKey="gross_vs_net_return" />
      <div className="table-wrap" style={{ marginTop: '0.65rem' }}>
        <table className="data-table">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              <th scope="col">Strategy</th>
              <th scope="col"><TermLabel label="Net Cum." termKey="gross_vs_net_return" /></th>
              <th scope="col"><TermLabel label="Gross Cum." termKey="gross_vs_net_return" /></th>
              <th scope="col"><TermLabel label="Cost Drag" termKey="cost_drag" /></th>
              <th scope="col"><TermLabel label="Net CAGR" termKey="cagr" /></th>
              <th scope="col"><TermLabel label="Volatility" termKey="volatility" /></th>
              <th scope="col"><TermLabel label="Downside Dev" termKey="downside_deviation" /></th>
              <th scope="col"><TermLabel label="Sharpe" termKey="sharpe_ratio" /></th>
              <th scope="col"><TermLabel label="Sortino" termKey="sortino_ratio" /></th>
              <th scope="col"><TermLabel label="Max DD" termKey="max_drawdown" /></th>
              <th scope="col"><TermLabel label="vs Benchmark" termKey="excess_return" /></th>
              <th scope="col"><TermLabel label="Turnover" termKey="portfolio_turnover" /></th>
              <th scope="col"><TermLabel label="Win Rate (W/L)" termKey="win_rate" /></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.id}>
                <td style={{ fontWeight: 700 }}>{s.name}</td>
                <td><ReturnValue value={s.cumulative_return_pct} /></td>
                <td className="mono">{formatPct(s.gross_cumulative_return_pct, 2, true)}</td>
                <td className="mono">{formatPct(s.total_cost_drag_pct, 2)}</td>
                <td><ReturnValue value={s.annualized_return_pct} /></td>
                <td className="mono">{formatPct(s.volatility_pct)}</td>
                <td className="mono">{formatPct(s.downside_deviation_pct)}</td>
                <td className="mono" style={{ fontWeight: 700 }}>{formatNum(s.sharpe_ratio, 3)}</td>
                <td
                  className="mono"
                  style={{ fontWeight: 700 }}
                  title={s.sortino_status || undefined}
                >
                  {formatNum(s.sortino_ratio, 3)}
                </td>
                <td><ReturnValue value={s.max_drawdown_pct} /></td>
                <td><ReturnValue value={s.benchmark_excess_cumulative_pct} /></td>
                <td className="mono">{formatPct(s.avg_rebalance_turnover_pct)}</td>
                <td className="mono">
                  {s.win_rate_pct !== null && s.win_rate_pct !== undefined
                    ? `${s.win_rate_pct.toFixed(1)}% (${s.winning_periods ?? 0}/${s.losing_periods ?? 0})`
                    : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RebalanceLogTable({ log, title }: { log: RebalanceLogEntry[]; title: string }) {
  if (!log || log.length === 0) return null;
  return (
    <div className="panel">
      <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
        <span>{title}</span>
        <InfoIcon termKey="rebalance_log" />
      </h3>
      <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: '0.3rem' }}>
        Periodic rebalance snapshots showing portfolio holdings, one-way turnover, transaction cost drag, and gross vs net returns.
      </p>
      <PermanentExplanation termKey="rebalance_log" />
      <div className="table-wrap" style={{ maxHeight: 340, overflowY: 'auto', marginTop: '0.6rem' }}>
        <table className="data-table">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              <th scope="col"><TermLabel label="Date" termKey="effective_date" /></th>
              <th scope="col"><TermLabel label="Period" termKey="reporting_period" /></th>
              <th scope="col">Holdings</th>
              <th scope="col"><TermLabel label="Turnover" termKey="portfolio_turnover" /></th>
              <th scope="col"><TermLabel label="Cost Drag" termKey="cost_drag" /></th>
              <th scope="col"><TermLabel label="Gross Ret" termKey="gross_vs_net_return" /></th>
              <th scope="col"><TermLabel label="Net Ret" termKey="gross_vs_net_return" /></th>
              <th scope="col"><TermLabel label="Benchmark" termKey="benchmark_selection" /></th>
              <th scope="col"><TermLabel label="Active" termKey="excess_return" /></th>
            </tr>
          </thead>
          <tbody>
            {log.map((row) => (
              <tr key={row.date}>
                <td className="mono">{row.date}</td>
                <td className="mono">{row.reporting_period}</td>
                <td style={{ fontSize: '0.75rem', textAlign: 'left' }} title={row.holdings}>
                  {row.holdings_count} ({row.holdings.replace(/\.NS/g, '')})
                </td>
                <td className="mono">{row.turnover_pct.toFixed(2)}%</td>
                <td className="mono">{row.cost_drag_pct.toFixed(3)}%</td>
                <td><ReturnValue value={row.gross_return_pct} /></td>
                <td><ReturnValue value={row.net_return_pct} /></td>
                <td><ReturnValue value={row.benchmark_return_pct} /></td>
                <td><ReturnValue value={row.active_return_pct} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function PortfolioAnalysisPage({ dateRange }: { dateRange: DateRange }) {
  const [activeTab, setActiveTab] = useState<PortfolioTab>('overview');
  const [universeBanks, setUniverseBanks] = useState<Array<{ symbol: string; company_name: string }>>([]);

  // Tab 1: Overview & Factor Terciles
  const [factor, setFactor] = useState<string>('composite_f_score');
  const [costBps, setCostBps] = useState<number>(0);
  const [marPct, setMarPct] = useState<string>('6.5');
  const [data, setData] = useState<PortfolioAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Tab 2: Custom Weighted Portfolio
  const [customWeights, setCustomWeights] = useState<Record<string, string>>({
    'HDFCBANK.NS': '40',
    'ICICIBANK.NS': '35',
    'SBIN.NS': '25',
  });
  const [normalizeWeights, setNormalizeWeights] = useState<boolean>(false);
  const [rebalanceMode, setRebalanceMode] = useState<'quarterly' | 'buy_and_hold'>('quarterly');
  const [missingPolicy, setMissingPolicy] = useState<'strict' | 'renormalize_available'>('strict');
  const [customBenchmark, setCustomBenchmark] = useState<'^NSEBANK' | '^NSEI'>('^NSEBANK');
  const [customCostBps, setCustomCostBps] = useState<number>(10);
  const [customMarPct, setCustomMarPct] = useState<string>('6.5');
  const [customResult, setCustomResult] = useState<CustomPortfolioResponse | null>(null);
  const [customLoading, setCustomLoading] = useState(false);
  const [customError, setCustomError] = useState<string | null>(null);

  // Tab 3: Strategy Builder
  const [strategyName, setStrategyName] = useState<string>('Quality Bank Top-Tercile');
  const [stratFactor, setStratFactor] = useState<string>('composite_f_score');
  const [stratDirection, setStratDirection] = useState<'auto' | 'highest_first' | 'lowest_first'>('auto');
  const [stratFrequency, setStratFrequency] = useState<'quarterly' | 'semi_annual' | 'annual'>('quarterly');
  const [stratHorizon, setStratHorizon] = useState<'3m' | '6m' | '12m'>('3m');
  const [stratQuantiles, setStratQuantiles] = useState<number>(3);
  const [stratSelectedQ, setStratSelectedQ] = useState<number>(3);
  const [stratWeighting, setStratWeighting] = useState<'equal' | 'custom'>('equal');
  const [stratBenchmark, setStratBenchmark] = useState<'^NSEBANK' | '^NSEI'>('^NSEBANK');
  const [stratCostBps, setStratCostBps] = useState<number>(10);
  const [stratMarPct, setStratMarPct] = useState<string>('6.5');
  const [stratSymbols, setStratSymbols] = useState<string[]>([]);
  const [stratResult, setStratResult] = useState<StrategyBacktestResponse | null>(null);
  const [stratLoading, setStratLoading] = useState(false);
  const [stratError, setStratError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchApi<Array<{ symbol: string; company_name: string }>>('/universe')
      .then((rows) => {
        if (active) setUniverseBanks(rows);
      })
      .catch(() => {
        if (active) setUniverseBanks([]);
      });
    return () => {
      active = false;
    };
  }, []);

  // Tab 1 loader
  const loadPortfolio = useCallback(async () => {
    const parsedMar = Number(marPct);
    if (!Number.isFinite(parsedMar) || parsedMar <= -100) {
      setData(null);
      setError('MAR (%) must be a finite percentage strictly greater than -100%.');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    setData(null);
    try {
      const res = await fetchApi<PortfolioAnalysisResponse>('/portfolio/analysis', {
        factor,
        transaction_cost_bps: costBps,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
        mar_pct: parsedMar,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load portfolio analysis');
    } finally {
      setLoading(false);
    }
  }, [factor, costBps, marPct, dateRange.startDate, dateRange.endDate]);

  useEffect(() => {
    loadPortfolio();
  }, [loadPortfolio]);

  // Clear stale results when global dateRange changes
  useEffect(() => {
    setCustomResult(null);
    setStratResult(null);
  }, [dateRange.startDate, dateRange.endDate]);

  // Custom Portfolio calculations & validation
  const totalWeightPct = useMemo(() => {
    return Object.values(customWeights).reduce((acc, raw) => {
      const n = Number(raw);
      return acc + (Number.isFinite(n) ? n : 0);
    }, 0);
  }, [customWeights]);

  const validateAndBuildWeights = useCallback((): { ok: boolean; weights?: Record<string, number>; message?: string } => {
    const entries = Object.entries(customWeights);
    if (entries.length === 0) {
      return { ok: false, message: 'Select at least one bank and assign a positive weight.' };
    }
    const parsed: Record<string, number> = {};
    for (const [sym, raw] of entries) {
      if (raw.trim() === '') {
        return { ok: false, message: `Enter a numeric weight (%) for ${sym.replace('.NS', '')}.` };
      }
      const val = Number(raw);
      if (!Number.isFinite(val)) {
        return { ok: false, message: `Weight for ${sym} must be a finite number.` };
      }
      if (val < 0) {
        return { ok: false, message: `Negative weight (${val}%) for ${sym} is not allowed (long-only portfolios only).` };
      }
      parsed[sym] = val;
    }
    const sum = Object.values(parsed).reduce((a, b) => a + b, 0);
    if (sum <= 1e-9) {
      return { ok: false, message: 'All weights are zero; total portfolio weight must be positive.' };
    }
    if (!normalizeWeights && Math.abs(sum - 100.0) > 0.01) {
      return {
        ok: false,
        message: `Weights currently sum to ${sum.toFixed(2)}%. Adjust weights to 100.00% or enable explicit normalization.`,
      };
    }
    return { ok: true, weights: parsed };
  }, [customWeights, normalizeWeights]);

  const runCustomPortfolio = useCallback(async () => {
    setCustomError(null);
    setCustomResult(null);
    const check = validateAndBuildWeights();
    if (!check.ok || !check.weights) {
      setCustomError(check.message || 'Invalid portfolio weights.');
      return;
    }
    const marVal = Number(customMarPct);
    if (!Number.isFinite(marVal) || marVal <= -100) {
      setCustomError('MAR (%) must be finite and greater than -100%.');
      return;
    }
    setCustomLoading(true);
    try {
      const res = await postApi<CustomPortfolioResponse>('/portfolio/custom', {
        weights_pct: check.weights,
        normalize_weights: normalizeWeights,
        rebalance_mode: rebalanceMode,
        missing_return_policy: missingPolicy,
        transaction_cost_bps: customCostBps,
        mar_pct: marVal,
        benchmark_symbol: customBenchmark,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
      });
      setCustomResult(res);
    } catch (err) {
      setCustomError(err instanceof Error ? err.message : 'Failed to backtest custom portfolio');
    } finally {
      setCustomLoading(false);
    }
  }, [
    validateAndBuildWeights,
    normalizeWeights,
    rebalanceMode,
    missingPolicy,
    customCostBps,
    customMarPct,
    customBenchmark,
    dateRange.startDate,
    dateRange.endDate,
  ]);

  const runStrategyBuilder = useCallback(async () => {
    setStratError(null);
    setStratResult(null);
    if (!strategyName.trim()) {
      setStratError('Strategy name cannot be empty.');
      return;
    }
    const marVal = Number(stratMarPct);
    if (!Number.isFinite(marVal) || marVal <= -100) {
      setStratError('MAR (%) must be finite and greater than -100%.');
      return;
    }
    if (stratSymbols.length > 0 && stratSymbols.length < stratQuantiles) {
      setStratError(`Selected universe (${stratSymbols.length} banks) is smaller than ${stratQuantiles} quantiles.`);
      return;
    }

    let customPayload: Record<string, number> | undefined;
    if (stratWeighting === 'custom') {
      const check = validateAndBuildWeights();
      if (!check.ok || !check.weights) {
        setStratError(`Custom Weighting Error: ${check.message || 'Invalid weights'}`);
        return;
      }
      customPayload = check.weights;
    }

    setStratLoading(true);
    try {
      const res = await postApi<StrategyBacktestResponse>('/portfolio/strategy', {
        strategy_name: strategyName.trim(),
        symbols: stratSymbols.length > 0 ? stratSymbols : undefined,
        start_date: dateRange.startDate,
        end_date: dateRange.endDate,
        rebalance_frequency: stratFrequency,
        return_horizon: stratHorizon,
        ranking_factor: stratFactor,
        ranking_direction: stratDirection,
        num_quantiles: stratQuantiles,
        selected_quantile: stratSelectedQ,
        position_mode: 'long_only',
        weighting_scheme: stratWeighting,
        custom_weights_pct: customPayload,
        normalize_weights: normalizeWeights,
        benchmark_symbol: stratBenchmark,
        transaction_cost_bps: stratCostBps,
        mar_pct: marVal,
      });
      setStratResult(res);
    } catch (err) {
      setStratError(err instanceof Error ? err.message : 'Failed to execute strategy backtest');
    } finally {
      setStratLoading(false);
    }
  }, [
    strategyName,
    stratSymbols,
    dateRange.startDate,
    dateRange.endDate,
    stratFrequency,
    stratHorizon,
    stratFactor,
    stratDirection,
    stratQuantiles,
    stratSelectedQ,
    stratWeighting,
    validateAndBuildWeights,
    normalizeWeights,
    stratBenchmark,
    stratCostBps,
    stratMarPct,
  ]);

  const toggleCustomBank = (sym: string) => {
    setCustomResult(null);
    setCustomError(null);
    setCustomWeights((prev) => {
      const next = { ...prev };
      if (sym in next) {
        delete next[sym];
      } else {
        next[sym] = '10';
      }
      return next;
    });
  };

  const setEqualWeightsForSelected = () => {
    setCustomResult(null);
    setCustomError(null);
    const keys = Object.keys(customWeights);
    if (keys.length === 0) return;
    const eq = (100 / keys.length).toFixed(2);
    const updated: Record<string, string> = {};
    keys.forEach((k, idx) => {
      if (idx === keys.length - 1) {
        const rem = 100 - Number(eq) * (keys.length - 1);
        updated[k] = rem.toFixed(2);
      } else {
        updated[k] = eq;
      }
    });
    setCustomWeights(updated);
  };

  const ew = data?.strategies_summary.find((s) => s.id === 'Equal_Weighted');
  const t3 = data?.strategies_summary.find((s) => s.id === 'Tercile_3');
  const bm = data?.strategies_summary.find((s) => s.id === 'Benchmark_NSEBANK');

  const customMain = customResult?.strategies_summary.find((s) => s.id === 'Custom_Portfolio');
  const customEw = customResult?.strategies_summary.find((s) => s.id === 'Equal_Weight_Matched');
  const customBm = customResult?.strategies_summary.find((s) => s.id === 'Benchmark');

  const stratMain = stratResult?.strategies_summary.find((s) => s.id === 'Selected_Strategy');
  const stratEw = stratResult?.strategies_summary.find((s) => s.id === 'Equal_Weight_Universe');
  const stratBm = stratResult?.strategies_summary.find((s) => s.id === 'Benchmark');

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Workspace Mode Switcher */}
      <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
        <div>
          <h2 style={{ fontSize: '1.1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
            <Briefcase size={17} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
            Portfolio Analytics, Custom Weighting &amp; Strategy Builder
          </h2>
          <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
            Long-only empirical portfolio simulation with Sortino risk metrics, explicit MAR assumptions, and turnover-driven costs.
          </p>
        </div>

        <div role="tablist" aria-label="Portfolio mode" style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'overview'}
            className="btn-tab"
            onClick={() => setActiveTab('overview')}
          >
            Equal-Weight &amp; Factor Terciles
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'custom'}
            className="btn-tab"
            onClick={() => setActiveTab('custom')}
          >
            Custom Weighted Portfolio
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'strategy'}
            className="btn-tab"
            onClick={() => setActiveTab('strategy')}
          >
            Strategy Builder
          </button>
        </div>
      </div>

      {/* =================================================================== */}
      {/* TAB 1: EQUAL-WEIGHT & FACTOR TERCILES (DEFAULT VIEW)                 */}
      {/* =================================================================== */}
      {activeTab === 'overview' && (
        <>
          <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '0.85rem' }}>
              <div className="field-group">
                <label htmlFor="port-factor" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Sorting Fundamental Factor</span>
                  <InfoIcon termKey={factor} />
                </label>
                <select
                  id="port-factor"
                  className="select"
                  value={factor}
                  onChange={(e) => setFactor(e.target.value)}
                >
                  {FACTOR_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="port-cost" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Transaction Cost Assumption</span>
                  <InfoIcon termKey="cost_drag" />
                </label>
                <select
                  id="port-cost"
                  className="select"
                  value={costBps}
                  onChange={(e) => setCostBps(Number(e.target.value))}
                >
                  <option value={0}>0 bps (Gross Frictionless)</option>
                  <option value={10}>10 bps per unit traded</option>
                  <option value={25}>25 bps per unit traded</option>
                  <option value={50}>50 bps per unit traded</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="port-mar" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Sortino Annual MAR (%)</span>
                  <InfoIcon termKey="mar" />
                </label>
                <input
                  id="port-mar"
                  type="number"
                  step="0.5"
                  className="input mono"
                  value={marPct}
                  onChange={(e) => setMarPct(e.target.value)}
                />
              </div>
            </div>
          </div>

          {loading ? (
            <LoadingState message="Computing equal-weighted and factor-sorted portfolio backtests..." />
          ) : error ? (
            <ErrorState message={error} onRetry={loadPortfolio} />
          ) : !data || data.cumulative_series.length === 0 ? (
            <EmptyState
              title="No portfolio periods available"
              description="Expand the date range to evaluate quarterly rebalanced banking portfolios."
            />
          ) : (
            <>
              <div className="kpi-grid">
                <KpiCard
                  label="Equal-Weight Net Return"
                  value={formatPct(ew?.cumulative_return_pct, 2, true)}
                  subtext={`Sharpe: ${formatNum(ew?.sharpe_ratio, 3)} | Sortino: ${formatNum(ew?.sortino_ratio, 3)}`}
                  tone={(ew?.cumulative_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
                  helpKey="equal_weight_basket"
                />
                <KpiCard
                  label="Top Factor Tercile (T3)"
                  value={formatPct(t3?.cumulative_return_pct, 2, true)}
                  subtext={`Sharpe: ${formatNum(t3?.sharpe_ratio, 3)} | Sortino: ${formatNum(t3?.sortino_ratio, 3)}`}
                  tone={(t3?.cumulative_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
                  helpKey="factor_sorting"
                />
                <KpiCard
                  label="NIFTY Bank Benchmark"
                  value={formatPct(bm?.cumulative_return_pct, 2, true)}
                  subtext={`CAGR: ${formatPct(bm?.annualized_return_pct, 2, true)} | Sortino: ${formatNum(bm?.sortino_ratio, 3)}`}
                  tone="accent"
                  helpKey="nifty_bank"
                />
                <KpiCard
                  label="Downside Risk (T3 / EW)"
                  value={formatPct(t3?.max_drawdown_pct)}
                  subtext={`Downside Dev T3: ${formatPct(t3?.downside_deviation_pct)} | MAR: ${data.mar_annual_pct ?? Number(marPct)}%`}
                  tone="negative"
                  helpKey="downside_deviation"
                />
              </div>

              <div className="grid-2">
                <AccessibleChart
                  title="Historical Cumulative Return Curves (Base = 100)"
                  helpKey="normalized_index_100"
                  description="Quarterly compounded growth of INR 100 across Equal-Weighted, Factor Tercile, and Benchmark portfolios."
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
                  helpKey="max_drawdown"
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

              <PerformanceSummaryTable
                rows={data.strategies_summary}
                title="Portfolio Performance, Sortino & Trade Risk Summary (Quarterly Rebalanced)"
                marPct={data.mar_annual_pct ?? Number(marPct)}
                costBps={data.transaction_cost_bps}
              />

              <div className="panel">
                <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <span>12-Month Forward Excess Return Tercile Sort (PortfolioSortingEngine)</span>
                  <InfoIcon termKey="hac_newey_west" />
                </h3>
                {data.tercile_12m_excess_sort?.summary && data.tercile_12m_excess_sort.summary.length > 0 ? (
                  <>
                    <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
                      Cross-sectional 12M excess returns over ^NSEBANK across {data.tercile_12m_excess_sort.num_periods} formation dates.
                      {data.tercile_12m_excess_sort.inference?.method ? ` Spread inference: ${data.tercile_12m_excess_sort.inference.method}.` : ''}
                    </p>
                    <PermanentExplanation termKey="long_short_spread" />
                    <div className="table-wrap" style={{ marginTop: '0.65rem' }}>
                      <table className="data-table">
                        <caption className="sr-only">12-month forward excess return tercile sorting summary</caption>
                        <thead>
                          <tr>
                            <th scope="col"><TermLabel label="Tercile Group" termKey="factor_sorting" /></th>
                            <th scope="col"><TermLabel label="Mean Excess Return" termKey="excess_12m_return" /></th>
                            <th scope="col"><TermLabel label="Std Dev" termKey="volatility" /></th>
                            <th scope="col"><TermLabel label="Return / Vol" termKey="sharpe_ratio" /></th>
                            <th scope="col">Min Period</th>
                            <th scope="col">Max Period</th>
                            <th scope="col"><TermLabel label="Spread t-Stat (p-Val)" termKey="hac_newey_west" /></th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.tercile_12m_excess_sort.summary.map((row) => (
                            <tr key={row.Portfolio}>
                              <td style={{ fontWeight: 700 }}>{row.Portfolio.replace(/_/g, ' ')}</td>
                              <td><ReturnValue value={row.Mean_Return !== null && row.Mean_Return !== undefined ? row.Mean_Return * 100 : null} /></td>
                              <td className="mono">{formatPct(row.Std_Dev !== null && row.Std_Dev !== undefined ? row.Std_Dev * 100 : null)}</td>
                              <td className="mono">{formatNum(row.Sharpe_Ratio, 3)}</td>
                              <td><ReturnValue value={row.Min_Return !== null && row.Min_Return !== undefined ? row.Min_Return * 100 : null} /></td>
                              <td><ReturnValue value={row.Max_Return !== null && row.Max_Return !== undefined ? row.Max_Return * 100 : null} /></td>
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
                    12-month forward excess returns are not yet realized for this selected date window. Widen the date range to evaluate 12M forward tercile sorting.
                  </p>
                )}
              </div>
            </>
          )}
        </>
      )}

      {/* =================================================================== */}
      {/* TAB 2: CUSTOM WEIGHTED PORTFOLIO                                    */}
      {/* =================================================================== */}
      {activeTab === 'custom' && (
        <>
          <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '0.85rem' }}>
              <div>
                <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <span>Custom Bank Selection &amp; Long-Only Weight Allocation</span>
                  <InfoIcon termKey="custom_weights" />
                </h3>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  Short selling is disabled. Weights must sum to 100.00% unless explicit normalization is enabled.
                </p>
              </div>
              <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', alignItems: 'center' }}>
                <span className={`badge ${Math.abs(totalWeightPct - 100) <= 0.01 ? 'badge-positive' : 'badge-accent'}`}>
                  Total Weight: {totalWeightPct.toFixed(2)}%
                </span>
                <button type="button" className="btn-tab" onClick={setEqualWeightsForSelected}>
                  Equalize Selected
                </button>
                <button
                  type="button"
                  className="btn-tab"
                  onClick={() => {
                    setCustomResult(null);
                    setCustomError(null);
                    setCustomWeights({ 'HDFCBANK.NS': '40', 'ICICIBANK.NS': '35', 'SBIN.NS': '25' });
                  }}
                >
                  <RotateCcw size={13} aria-hidden="true" /> Reset Preset
                </button>
              </div>
            </div>

            {/* Bank Picker Pills */}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', marginBottom: '0.9rem' }}>
              {universeBanks.map((bank) => {
                const selected = bank.symbol in customWeights;
                return (
                  <button
                    key={bank.symbol}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => toggleCustomBank(bank.symbol)}
                    className={`badge ${selected ? 'badge-positive' : ''}`}
                    style={{ cursor: 'pointer', border: '1px solid var(--border)', opacity: selected ? 1 : 0.65 }}
                    title={bank.company_name}
                  >
                    {bank.symbol.replace('.NS', '')}
                  </button>
                );
              })}
            </div>

            {/* Weight Inputs */}
            {Object.keys(customWeights).length > 0 && (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.65rem', marginBottom: '0.9rem' }}>
                {Object.entries(customWeights).map(([sym, val]) => (
                  <div key={sym} className="field-group">
                    <label htmlFor={`cw-${sym}`} className="field-label">{sym.replace('.NS', '')} Weight (%)</label>
                    <input
                      id={`cw-${sym}`}
                      type="number"
                      step="1"
                      className="input mono"
                      value={val}
                      onChange={(e) => {
                        const v = e.target.value;
                        setCustomResult(null);
                        setCustomError(null);
                        setCustomWeights((prev) => ({ ...prev, [sym]: v }));
                      }}
                    />
                  </div>
                ))}
              </div>
            )}

            {/* Execution Options */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(185px, 1fr))', gap: '0.8rem', marginBottom: '0.9rem' }}>
              <div className="field-group">
                <label htmlFor="cw-rebalance" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Rebalancing Mode</span>
                  <InfoIcon termKey="rebalancing_frequency" />
                </label>
                <select
                  id="cw-rebalance"
                  className="select"
                  value={rebalanceMode}
                  onChange={(e) => {
                    setCustomResult(null);
                    setRebalanceMode(e.target.value as 'quarterly' | 'buy_and_hold');
                  }}
                >
                  <option value="quarterly">Quarterly Target Rebalance</option>
                  <option value="buy_and_hold">Buy &amp; Hold (Drifting Weights)</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="cw-missing" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Missing Return Handling</span>
                  <InfoIcon termKey="missing_return_policy" />
                </label>
                <select
                  id="cw-missing"
                  className="select"
                  value={missingPolicy}
                  onChange={(e) => {
                    setCustomResult(null);
                    setMissingPolicy(e.target.value as 'strict' | 'renormalize_available');
                  }}
                >
                  <option value="strict">Strict (Skip Incomplete Quarters)</option>
                  <option value="renormalize_available">Renormalize Available Constituents</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="cw-bm" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Benchmark</span>
                  <InfoIcon termKey="benchmark_selection" />
                </label>
                <select
                  id="cw-bm"
                  className="select"
                  value={customBenchmark}
                  onChange={(e) => {
                    setCustomResult(null);
                    setCustomBenchmark(e.target.value as '^NSEBANK' | '^NSEI');
                  }}
                >
                  <option value="^NSEBANK">NIFTY Bank (^NSEBANK)</option>
                  <option value="^NSEI">NIFTY 50 (^NSEI)</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="cw-cost" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Transaction Cost (bps)</span>
                  <InfoIcon termKey="cost_drag" />
                </label>
                <input
                  id="cw-cost"
                  type="number"
                  min={0}
                  max={200}
                  step="5"
                  className="input mono"
                  value={customCostBps}
                  onChange={(e) => {
                    setCustomResult(null);
                    setCustomCostBps(Number(e.target.value));
                  }}
                />
              </div>

              <div className="field-group">
                <label htmlFor="cw-mar" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Sortino Annual MAR (%)</span>
                  <InfoIcon termKey="mar" />
                </label>
                <input
                  id="cw-mar"
                  type="number"
                  step="0.5"
                  className="input mono"
                  value={customMarPct}
                  onChange={(e) => {
                    setCustomResult(null);
                    setCustomMarPct(e.target.value);
                  }}
                />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem', fontSize: '0.84rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={normalizeWeights}
                  onChange={(e) => {
                    setCustomResult(null);
                    setCustomError(null);
                    setNormalizeWeights(e.target.checked);
                  }}
                  style={{ width: 16, height: 16 }}
                />
                Explicitly normalize positive weights to 100% if sum &ne; 100%
              </label>

              <button type="button" className="btn btn-primary" onClick={runCustomPortfolio} disabled={customLoading}>
                <Play size={14} aria-hidden="true" />
                {customLoading ? 'Calculating...' : 'Run Custom Portfolio'}
              </button>
            </div>
          </div>

          {customLoading && <LoadingState message="Backtesting custom weighted portfolio..." />}
          {customError && <ErrorState message={customError} onRetry={runCustomPortfolio} />}

          {!customLoading && !customError && customResult && !customResult.estimable && (
            <EmptyState
              title="Custom Portfolio Has No Estimable Periods"
              description={customResult.message || 'Try widening the date range or switching missing return policy to renormalize available constituents.'}
            />
          )}

          {!customLoading && !customError && customResult && customResult.estimable && (
            <>
              {customResult.weights_normalized && (
                <div className="panel" style={{ padding: '0.7rem 1rem', borderLeft: '4px solid var(--accent)' }}>
                  <strong>Explicit Weight Normalization Applied:</strong> Submitted weights summed to{' '}
                  <span className="mono">{customResult.submitted_weight_sum_pct.toFixed(2)}%</span> and were explicitly scaled to 100.00%.
                </div>
              )}

              <div className="kpi-grid">
                <KpiCard
                  label="Custom Portfolio Net Return"
                  value={formatPct(customMain?.cumulative_return_pct, 2, true)}
                  subtext={`Gross: ${formatPct(customMain?.gross_cumulative_return_pct, 2, true)} | Cost Drag: ${formatPct(customMain?.total_cost_drag_pct)}`}
                  tone={(customMain?.cumulative_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
                  helpKey="gross_vs_net_return"
                />
                <KpiCard
                  label="Risk-Adjusted Ratios"
                  value={`Sortino ${formatNum(customMain?.sortino_ratio, 3)}`}
                  subtext={`Sharpe: ${formatNum(customMain?.sharpe_ratio, 3)} | Downside Dev: ${formatPct(customMain?.downside_deviation_pct)} (MAR ${customResult.mar_annual_pct}%)`}
                  tone="accent"
                  helpKey="sortino_ratio"
                />
                <KpiCard
                  label="Equal-Weight (Same Banks)"
                  value={formatPct(customEw?.cumulative_return_pct, 2, true)}
                  subtext={`vs Custom Spread: ${formatPct(
                    customMain?.cumulative_return_pct !== null && customEw?.cumulative_return_pct !== null &&
                      customMain?.cumulative_return_pct !== undefined && customEw?.cumulative_return_pct !== undefined
                      ? customMain.cumulative_return_pct - customEw.cumulative_return_pct
                      : null,
                    2,
                    true
                  )}`}
                  helpKey="equal_weight_basket"
                />
                <KpiCard
                  label={`vs ${customResult.benchmark_symbol}`}
                  value={formatPct(customMain?.benchmark_excess_cumulative_pct, 2, true)}
                  subtext={`Benchmark: ${formatPct(customBm?.cumulative_return_pct, 2, true)} | Max DD: ${formatPct(customMain?.max_drawdown_pct)}`}
                  tone={(customMain?.benchmark_excess_cumulative_pct ?? 0) >= 0 ? 'positive' : 'negative'}
                  helpKey="excess_return"
                />
              </div>

              <div className="grid-2">
                <AccessibleChart
                  title="Custom Weighted Portfolio Wealth Curves (Base = 100)"
                  helpKey="normalized_index_100"
                  description="Net vs Gross custom portfolio cumulative growth compared to equal weight and benchmark."
                  height={300}
                  tableData={customResult.cumulative_series}
                  tableColumns={[
                    { key: 'reporting_period', label: 'Period' },
                    { key: 'custom_net_idx', label: 'Custom Net' },
                    { key: 'custom_gross_idx', label: 'Custom Gross' },
                    { key: 'equal_weight_idx', label: 'Equal Weight' },
                    { key: 'benchmark_idx', label: 'Benchmark' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={customResult.cumulative_series} margin={{ top: 8, right: 14, left: 4, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={24} />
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
                      <Line type="monotone" dataKey="custom_net_idx" name="Custom Net" stroke="#14b8a6" strokeWidth={2.3} dot={false} />
                      <Line type="monotone" dataKey="custom_gross_idx" name="Custom Gross" stroke="#2dd4bf" strokeWidth={1.6} strokeDasharray="4 4" dot={false} />
                      <Line type="monotone" dataKey="equal_weight_idx" name="Equal-Weight Matched" stroke="#38bdf8" strokeWidth={1.9} dot={false} />
                      <Line type="monotone" dataKey="benchmark_idx" name={customResult.benchmark_symbol} stroke="#94a3b8" strokeWidth={1.8} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </AccessibleChart>

                <AccessibleChart
                  title="Custom Portfolio Drawdown (%)"
                  helpKey="max_drawdown"
                  description="Peak-to-trough percentage drawdown across evaluated quarters."
                  height={300}
                  tableData={customResult.cumulative_series}
                  tableColumns={[
                    { key: 'reporting_period', label: 'Period' },
                    { key: 'custom_drawdown_pct', label: 'Custom Net DD (%)' },
                    { key: 'ew_drawdown_pct', label: 'Equal Weight DD (%)' },
                    { key: 'bm_drawdown_pct', label: 'Benchmark DD (%)' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={customResult.cumulative_series} margin={{ top: 8, right: 14, left: 0, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={24} />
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
                      <Area type="monotone" dataKey="custom_drawdown_pct" name="Custom Net DD (%)" stroke="#14b8a6" fill="rgba(20,184,166,0.18)" strokeWidth={2} />
                      <Line type="monotone" dataKey="bm_drawdown_pct" name={`${customResult.benchmark_symbol} DD (%)`} stroke="#fb7185" strokeWidth={1.8} strokeDasharray="5 3" dot={false} />
                    </AreaChart>
                  </ResponsiveContainer>
                </AccessibleChart>
              </div>

              <PerformanceSummaryTable
                rows={customResult.strategies_summary}
                title={`Custom Portfolio Performance (${customResult.num_periods} Quarters, ${customResult.rebalance_mode})`}
                marPct={customResult.mar_annual_pct}
                costBps={customResult.transaction_cost_bps}
              />

              {/* Constituent Exposure & Attribution */}
              <div className="panel">
                <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.2rem', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <span>Constituent Weights, Drift &amp; Quarterly Contribution</span>
                  <InfoIcon termKey="custom_weights" />
                </h3>
                <PermanentExplanation termKey="custom_weights" />
                <div className="table-wrap" style={{ marginTop: '0.6rem' }}>
                  <table className="data-table">
                    <caption className="sr-only">Custom portfolio constituent weights and return contribution</caption>
                    <thead>
                      <tr>
                        <th scope="col">Bank</th>
                        <th scope="col"><TermLabel label="Target Weight" termKey="custom_weights" /></th>
                        <th scope="col"><TermLabel label="Avg Realized Weight" termKey="rebalancing_frequency" /></th>
                        <th scope="col"><TermLabel label="Final Drifted Weight" termKey="rebalancing_frequency" /></th>
                        <th scope="col">Quarters Held</th>
                        <th scope="col"><TermLabel label="Avg Quarterly Return" termKey="period_return" /></th>
                        <th scope="col"><TermLabel label="Avg Contribution" termKey="custom_weights" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {customResult.constituent_exposures.map((c) => (
                        <tr key={c.symbol}>
                          <td style={{ fontWeight: 700 }}>{c.symbol.replace('.NS', '')}</td>
                          <td className="mono">{c.target_weight_pct.toFixed(2)}%</td>
                          <td className="mono">{formatPct(c.avg_realized_weight_pct)}</td>
                          <td className="mono">{formatPct(c.final_drifted_weight_pct)}</td>
                          <td className="mono">{c.periods_held}</td>
                          <td><ReturnValue value={c.avg_quarterly_return_pct} /></td>
                          <td><ReturnValue value={c.avg_quarterly_contribution_pct} digits={3} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {customResult.skipped_periods.length > 0 && (
                  <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.65rem' }}>
                    Transparent Missing-Data Log: {customResult.skipped_periods.length} quarter(s) skipped due to missing constituent/benchmark returns (never filled with zeros).
                  </p>
                )}
              </div>

              <RebalanceLogTable log={customResult.rebalance_log} title="Quarterly Custom Portfolio Rebalance & Trade Log" />
            </>
          )}
        </>
      )}

      {/* =================================================================== */}
      {/* TAB 3: CONFIGURABLE STRATEGY BUILDER                                */}
      {/* =================================================================== */}
      {activeTab === 'strategy' && (
        <>
          <div className="panel" style={{ borderLeft: '4px solid var(--accent)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '0.85rem' }}>
              <div>
                <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <Sliders size={16} style={{ color: 'var(--accent-text)' }} aria-hidden="true" />
                  <span>Point-in-Time Portfolio Strategy Builder</span>
                  <InfoIcon termKey="lookahead_bias_control" />
                </h3>
                <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  Ranks banks strictly on point-in-time formation snapshots with non-overlapping holding horizons (monthly/daily rebalancing and short selling are unsupported).
                </p>
              </div>
              <span className="badge badge-positive">Position Mode: Long-Only</span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: '0.8rem', marginBottom: '0.9rem' }}>
              <div className="field-group">
                <label htmlFor="sb-name" className="field-label">Strategy Name</label>
                <input
                  id="sb-name"
                  type="text"
                  className="input"
                  value={strategyName}
                  onChange={(e) => {
                    setStratResult(null);
                    setStrategyName(e.target.value);
                  }}
                />
              </div>

              <div className="field-group">
                <label htmlFor="sb-factor" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Ranking Factor</span>
                  <InfoIcon termKey={stratFactor} />
                </label>
                <select
                  id="sb-factor"
                  className="select"
                  value={stratFactor}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratFactor(e.target.value);
                  }}
                >
                  {FACTOR_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-dir" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Ranking Direction</span>
                  <InfoIcon termKey="ranking_direction" />
                </label>
                <select
                  id="sb-dir"
                  className="select"
                  value={stratDirection}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratDirection(e.target.value as 'auto' | 'highest_first' | 'lowest_first');
                  }}
                >
                  <option value="auto">Auto (Domain Quality Convention)</option>
                  <option value="highest_first">Highest Values Ranked Last / Top Quantile</option>
                  <option value="lowest_first">Lowest Values Ranked Last / Top Quantile</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-freq" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Rebalance Frequency</span>
                  <InfoIcon termKey="rebalancing_frequency" />
                </label>
                <select
                  id="sb-freq"
                  className="select"
                  value={stratFrequency}
                  onChange={(e) => {
                    const nextFreq = e.target.value as 'quarterly' | 'semi_annual' | 'annual';
                    setStratResult(null);
                    setStratFrequency(nextFreq);
                    setStratHorizon(FREQUENCY_HORIZON_MAP[nextFreq] as '3m' | '6m' | '12m');
                  }}
                >
                  <option value="quarterly">Quarterly (3M Horizon)</option>
                  <option value="semi_annual">Semi-Annual (6M Horizon)</option>
                  <option value="annual">Annual (12M Horizon)</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-horizon" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Aligned Return Horizon</span>
                  <InfoIcon termKey="return_horizon" />
                </label>
                <select
                  id="sb-horizon"
                  className="select"
                  value={stratHorizon}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratHorizon(e.target.value as '3m' | '6m' | '12m');
                  }}
                >
                  <option value="3m">3 Months (Quarterly)</option>
                  <option value="6m">6 Months (Semi-Annual)</option>
                  <option value="12m">12 Months (Annual)</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-quantiles" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Portfolio Quantiles</span>
                  <InfoIcon termKey="quantile_config" />
                </label>
                <select
                  id="sb-quantiles"
                  className="select"
                  value={stratQuantiles}
                  onChange={(e) => {
                    const q = Number(e.target.value);
                    setStratResult(null);
                    setStratQuantiles(q);
                    setStratSelectedQ(q);
                  }}
                >
                  <option value={2}>2 Halves</option>
                  <option value={3}>3 Terciles</option>
                  <option value={4}>4 Quartiles</option>
                  <option value={5}>5 Quintiles</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-target-q" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Long-Only Bucket</span>
                  <InfoIcon termKey="quantile_config" />
                </label>
                <select
                  id="sb-target-q"
                  className="select"
                  value={stratSelectedQ}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratSelectedQ(Number(e.target.value));
                  }}
                >
                  {Array.from({ length: stratQuantiles }, (_, i) => i + 1).map((q) => (
                    <option key={q} value={q}>
                      Quantile {q} of {stratQuantiles} {q === stratQuantiles ? '(Top Quality)' : q === 1 ? '(Bottom)' : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-weight" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Weighting Scheme</span>
                  <InfoIcon termKey="weighting_scheme" />
                </label>
                <select
                  id="sb-weight"
                  className="select"
                  value={stratWeighting}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratWeighting(e.target.value as 'equal' | 'custom');
                  }}
                >
                  <option value="equal">Equal-Weighted inside Quantile</option>
                  <option value="custom">Custom Weights (Renormalized per Quantile)</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-bm" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Benchmark</span>
                  <InfoIcon termKey="benchmark_selection" />
                </label>
                <select
                  id="sb-bm"
                  className="select"
                  value={stratBenchmark}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratBenchmark(e.target.value as '^NSEBANK' | '^NSEI');
                  }}
                >
                  <option value="^NSEBANK">NIFTY Bank (^NSEBANK)</option>
                  <option value="^NSEI">NIFTY 50 (^NSEI)</option>
                </select>
              </div>

              <div className="field-group">
                <label htmlFor="sb-cost" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Transaction Cost (bps)</span>
                  <InfoIcon termKey="cost_drag" />
                </label>
                <input
                  id="sb-cost"
                  type="number"
                  min={0}
                  max={200}
                  step="5"
                  className="input mono"
                  value={stratCostBps}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratCostBps(Number(e.target.value));
                  }}
                />
              </div>

              <div className="field-group">
                <label htmlFor="sb-mar" className="field-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.28rem' }}>
                  <span>Sortino Annual MAR (%)</span>
                  <InfoIcon termKey="mar" />
                </label>
                <input
                  id="sb-mar"
                  type="number"
                  step="0.5"
                  className="input mono"
                  value={stratMarPct}
                  onChange={(e) => {
                    setStratResult(null);
                    setStratMarPct(e.target.value);
                  }}
                />
              </div>
            </div>

            {/* Optional Universe Filter */}
            {universeBanks.length > 0 && (
              <div style={{ marginBottom: '0.9rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                  <span className="field-label" style={{ marginBottom: 0 }}>
                    Strategy Universe ({stratSymbols.length === 0 ? `All ${universeBanks.length} Banks` : `${stratSymbols.length} Selected`})
                  </span>
                  {stratSymbols.length > 0 && (
                    <button
                      type="button"
                      className="btn-tab"
                      onClick={() => {
                        setStratResult(null);
                        setStratSymbols([]);
                      }}
                    >
                      All Banks
                    </button>
                  )}
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
                  {universeBanks.map((b) => {
                    const active = stratSymbols.includes(b.symbol);
                    return (
                      <button
                        key={b.symbol}
                        type="button"
                        aria-pressed={active}
                        onClick={() => {
                          setStratResult(null);
                          setStratSymbols((prev) =>
                            prev.includes(b.symbol) ? prev.filter((x) => x !== b.symbol) : [...prev, b.symbol]
                          );
                        }}
                        className={`badge ${active ? 'badge-positive' : ''}`}
                        style={{ cursor: 'pointer', border: '1px solid var(--border)', opacity: stratSymbols.length === 0 || active ? 1 : 0.6 }}
                      >
                        {b.symbol.replace('.NS', '')}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button type="button" className="btn btn-primary" onClick={runStrategyBuilder} disabled={stratLoading}>
                <Play size={14} aria-hidden="true" />
                {stratLoading ? 'Simulating Strategy...' : 'Execute Strategy Backtest'}
              </button>
            </div>
          </div>

          {stratLoading && <LoadingState message="Simulating configurable point-in-time strategy..." />}
          {stratError && <ErrorState message={stratError} onRetry={runStrategyBuilder} />}

          {!stratLoading && !stratError && stratResult && !stratResult.estimable && (
            <EmptyState
              title="Strategy Cannot Be Estimated on Selected Window"
              description={stratResult.message || 'Widen the date range or reduce quantiles / include more banks.'}
            />
          )}

          {!stratLoading && !stratError && stratResult && stratResult.estimable && (
            <>
              <div className="kpi-grid">
                <KpiCard
                  label={`${stratResult.config.strategy_name} Net Return`}
                  value={formatPct(stratMain?.cumulative_return_pct, 2, true)}
                  subtext={`Gross: ${formatPct(stratMain?.gross_cumulative_return_pct, 2, true)} | Cost Drag: ${formatPct(stratMain?.total_cost_drag_pct)}`}
                  tone={(stratMain?.cumulative_return_pct ?? 0) >= 0 ? 'positive' : 'negative'}
                  helpKey="gross_vs_net_return"
                />
                <KpiCard
                  label="Risk-Adjusted Ratios"
                  value={`Sortino ${formatNum(stratMain?.sortino_ratio, 3)}`}
                  subtext={`Sharpe: ${formatNum(stratMain?.sharpe_ratio, 3)} | Downside Dev: ${formatPct(stratMain?.downside_deviation_pct)} (MAR ${stratResult.config.mar_annual_pct}%)`}
                  tone="accent"
                  helpKey="sortino_ratio"
                />
                <KpiCard
                  label={`vs ${stratResult.config.benchmark_symbol}`}
                  value={formatPct(stratMain?.benchmark_excess_cumulative_pct, 2, true)}
                  subtext={`Benchmark: ${formatPct(stratBm?.cumulative_return_pct, 2, true)} | Equal-Weight: ${formatPct(stratEw?.cumulative_return_pct, 2, true)}`}
                  tone={(stratMain?.benchmark_excess_cumulative_pct ?? 0) >= 0 ? 'positive' : 'negative'}
                  helpKey="excess_return"
                />
                <KpiCard
                  label="Rebalances & Turnover"
                  value={`${stratResult.num_rebalances} Periods`}
                  subtext={`Avg Turnover: ${formatPct(stratMain?.avg_rebalance_turnover_pct)} | Win Rate: ${formatPct(stratMain?.win_rate_pct)}`}
                  helpKey="portfolio_turnover"
                />
              </div>

              <div className="grid-2">
                <AccessibleChart
                  title="Strategy Cumulative Return Curves (Base = 100)"
                  helpKey="normalized_index_100"
                  description="Net vs Gross simulated strategy performance against Equal-Weight Universe and Benchmark."
                  height={300}
                  tableData={stratResult.cumulative_series}
                  tableColumns={[
                    { key: 'reporting_period', label: 'Period' },
                    { key: 'strategy_net_idx', label: 'Strategy Net' },
                    { key: 'strategy_gross_idx', label: 'Strategy Gross' },
                    { key: 'equal_weight_idx', label: 'Equal Weight' },
                    { key: 'benchmark_idx', label: 'Benchmark' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={stratResult.cumulative_series} margin={{ top: 8, right: 14, left: 4, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={24} />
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
                      <Line type="monotone" dataKey="strategy_net_idx" name="Strategy Net" stroke="#14b8a6" strokeWidth={2.3} dot={false} />
                      <Line type="monotone" dataKey="strategy_gross_idx" name="Strategy Gross" stroke="#2dd4bf" strokeWidth={1.6} strokeDasharray="4 4" dot={false} />
                      <Line type="monotone" dataKey="equal_weight_idx" name="Equal-Weight Universe" stroke="#38bdf8" strokeWidth={1.9} dot={false} />
                      <Line type="monotone" dataKey="benchmark_idx" name={stratResult.config.benchmark_symbol} stroke="#94a3b8" strokeWidth={1.8} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </AccessibleChart>

                <AccessibleChart
                  title="Strategy Drawdown Profile (%)"
                  helpKey="max_drawdown"
                  description="Peak-to-trough percentage drawdown across rebalance periods."
                  height={300}
                  tableData={stratResult.cumulative_series}
                  tableColumns={[
                    { key: 'reporting_period', label: 'Period' },
                    { key: 'strategy_drawdown_pct', label: 'Strategy DD (%)' },
                    { key: 'ew_drawdown_pct', label: 'Equal Weight DD (%)' },
                    { key: 'bm_drawdown_pct', label: 'Benchmark DD (%)' },
                  ]}
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={stratResult.cumulative_series} margin={{ top: 8, right: 14, left: 0, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis dataKey="reporting_period" stroke="var(--chart-axis)" fontSize={11} minTickGap={24} />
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
                      <Area type="monotone" dataKey="strategy_drawdown_pct" name="Strategy DD (%)" stroke="#14b8a6" fill="rgba(20,184,166,0.18)" strokeWidth={2} />
                      <Line type="monotone" dataKey="bm_drawdown_pct" name={`${stratResult.config.benchmark_symbol} DD (%)`} stroke="#fb7185" strokeWidth={1.8} strokeDasharray="5 3" dot={false} />
                    </AreaChart>
                  </ResponsiveContainer>
                </AccessibleChart>
              </div>

              <PerformanceSummaryTable
                rows={stratResult.strategies_summary}
                title={`Strategy vs Benchmark Summary (${stratResult.config.rebalance_frequency}, ${stratResult.config.return_horizon} horizon)`}
                marPct={stratResult.config.mar_annual_pct}
                costBps={stratResult.config.transaction_cost_bps}
              />

              <PerformanceSummaryTable
                rows={stratResult.quantile_summary}
                title={`All Quantiles Breakdown (Q1–Q${stratResult.config.num_quantiles} on ${stratResult.config.ranking_factor})`}
                marPct={stratResult.config.mar_annual_pct}
                costBps={stratResult.config.transaction_cost_bps}
              />

              {/* Constituent Exposures */}
              <div className="panel">
                <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.75rem' }}>
                  Bank Exposure Across Strategy Rebalances
                </h3>
                <div className="table-wrap">
                  <table className="data-table">
                    <caption className="sr-only">Strategy constituent holding frequency and average weights</caption>
                    <thead>
                      <tr>
                        <th scope="col">Bank</th>
                        <th scope="col">Periods Held</th>
                        <th scope="col">Holding Frequency</th>
                        <th scope="col">Avg Weight When Held</th>
                        <th scope="col">Avg Period Return</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stratResult.constituent_exposures.map((c) => (
                        <tr key={c.symbol}>
                          <td style={{ fontWeight: 700 }}>{c.symbol.replace('.NS', '')}</td>
                          <td className="mono">{c.periods_held}</td>
                          <td className="mono">{c.holding_frequency_pct.toFixed(1)}%</td>
                          <td className="mono">{c.avg_weight_when_held_pct.toFixed(2)}%</td>
                          <td><ReturnValue value={c.avg_period_return_pct} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <RebalanceLogTable log={stratResult.rebalance_log} title="Strategy Rebalance & Holdings Log" />
            </>
          )}
        </>
      )}
    </div>
  );
}
