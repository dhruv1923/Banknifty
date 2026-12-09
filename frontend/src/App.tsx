import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Briefcase,
  Building2,
  ChevronLeft,
  ChevronRight,
  Database,
  Filter,
  LayoutDashboard,
  Menu,
  Moon,
  PieChart,
  Sun,
  TrendingUp,
  X,
  type LucideIcon,
} from 'lucide-react';
import { fetchApi } from './api';
import { InfoIcon } from './components/HelpTooltip';
import { BankExplorerPage } from './pages/BankExplorerPage';
import { FundamentalAnalysisPage } from './pages/FundamentalAnalysisPage';
import { MarketOverviewPage } from './pages/MarketOverviewPage';
import { OverviewPage } from './pages/OverviewPage';
import { PortfolioAnalysisPage } from './pages/PortfolioAnalysisPage';
import { ProvenanceReportPage } from './pages/ProvenanceReportPage';
import { StatisticalResearchPage } from './pages/StatisticalResearchPage';
import { StockScreenerPage } from './pages/StockScreenerPage';
import type { DateRange, PageId } from './types';

interface NavItem {
  id: PageId;
  label: string;
  subtitle: string;
  icon: LucideIcon;
  supportsDateRange: boolean;
}

const NAV_ITEMS: NavItem[] = [
  {
    id: 'overview',
    label: 'Dashboard',
    subtitle: 'Executive summary of NIFTY Bank market performance, fundamental quality, and econometric findings.',
    icon: LayoutDashboard,
    supportsDateRange: true,
  },
  {
    id: 'market',
    label: 'Market Overview',
    subtitle: 'NIFTY Bank index trajectory, daily & monthly returns, benchmark comparisons, and constituent returns.',
    icon: TrendingUp,
    supportsDateRange: true,
  },
  {
    id: 'fundamentals',
    label: 'Fundamentals',
    subtitle: 'Historical banking financial ratios (ROE, ROA, NIM, GNPA, NNPA, CASA, CRAR, Cost/Income) & definitions.',
    icon: PieChart,
    supportsDateRange: true,
  },
  {
    id: 'explorer',
    label: 'Bank Explorer',
    subtitle: 'Inspect individual constituent profiles and compare multiple banks across profitability, asset quality, and price.',
    icon: Building2,
    supportsDateRange: true,
  },
  {
    id: 'screener',
    label: 'Stock Screener',
    subtitle: 'Multi-criteria fundamental screening, ranking, and CSV export across NIFTY Bank constituents.',
    icon: Filter,
    supportsDateRange: false,
  },
  {
    id: 'research',
    label: 'Statistical Research',
    subtitle: 'Pearson & Spearman correlations, OLS & Fixed Effects panel regressions, VIF, and FDR robustness.',
    icon: BarChart3,
    supportsDateRange: true,
  },
  {
    id: 'portfolio',
    label: 'Portfolio Analysis',
    subtitle: 'Equal-weighted vs factor-sorted tercile portfolios, cumulative returns, Sharpe ratio, and max drawdown.',
    icon: Briefcase,
    supportsDateRange: true,
  },
  {
    id: 'provenance',
    label: 'Provenance & Report',
    subtitle: 'Data lineage, point-in-time constituent audit, quality checks, and generated academic manuscript.',
    icon: Database,
    supportsDateRange: false,
  },
];

export default function App() {
  const [activePage, setActivePage] = useState<PageId>('overview');
  const [selectedBank, setSelectedBank] = useState<string>('HDFCBANK.NS');
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    const saved = typeof window !== 'undefined' ? window.localStorage.getItem('bankquant-theme') : null;
    return saved === 'light' ? 'light' : 'dark';
  });
  const [dateRange, setDateRange] = useState<DateRange>({
    startDate: '2016-01-01',
    endDate: '2026-01-01',
  });
  const [apiOnline, setApiOnline] = useState<'checking' | 'online' | 'offline'>('checking');

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    window.localStorage.setItem('bankquant-theme', theme);
  }, [theme]);

  useEffect(() => {
    let mounted = true;
    fetchApi<{ status: string }>('/health')
      .then(() => {
        if (mounted) setApiOnline('online');
      })
      .catch(() => {
        if (mounted) setApiOnline('offline');
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && mobileMenuOpen) {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [mobileMenuOpen]);

  const currentNav = NAV_ITEMS.find((n) => n.id === activePage) || NAV_ITEMS[0];

  const handleOpenBank = (symbol: string) => {
    setSelectedBank(symbol);
    setActivePage('explorer');
  };

  const handleSelectNav = (id: PageId) => {
    setActivePage(id);
    setMobileMenuOpen(false);
  };

  const applyDatePreset = (preset: 'full' | 'post_covid' | '3y' | '1y') => {
    if (preset === 'full') setDateRange({ startDate: '2016-01-01', endDate: '2026-01-01' });
    else if (preset === 'post_covid') setDateRange({ startDate: '2022-01-01', endDate: '2026-01-01' });
    else if (preset === '3y') setDateRange({ startDate: '2023-01-01', endDate: '2026-01-01' });
    else setDateRange({ startDate: '2025-01-01', endDate: '2026-01-01' });
  };

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Mobile Backdrop */}
      <div
        className={`sidebar-backdrop ${mobileMenuOpen ? 'mobile-open' : ''}`}
        onClick={() => setMobileMenuOpen(false)}
        aria-hidden="true"
      />

      {/* Collapsible Sidebar */}
      <aside
        id="primary-sidebar"
        aria-label="Primary navigation"
        className={`sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${mobileMenuOpen ? 'mobile-open' : ''}`}
      >
        <div
          style={{
            padding: '1rem',
            borderBottom: '1px solid var(--border-color)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: sidebarCollapsed ? 'center' : 'space-between',
            gap: '0.5rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', minWidth: 0 }}>
            <div
              style={{
                width: 34,
                height: 34,
                borderRadius: 8,
                background: 'var(--accent-strong)',
                color: '#ffffff',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
              aria-hidden="true"
            >
              <Activity size={19} />
            </div>
            {!sidebarCollapsed && (
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 800, fontSize: '0.98rem', letterSpacing: '0.03em', color: 'var(--text-primary)' }}>
                  BANKQUANT
                </div>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  NIFTY Bank Terminal
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            className="btn"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!sidebarCollapsed}
            onClick={() => {
              if (mobileMenuOpen) setMobileMenuOpen(false);
              else setSidebarCollapsed((c) => !c);
            }}
            style={{ minHeight: 32, padding: '0.3rem', borderColor: 'transparent', background: 'transparent' }}
          >
            {mobileMenuOpen ? <X size={18} /> : sidebarCollapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
          </button>
        </div>

        <nav style={{ flex: 1, padding: '0.75rem 0.6rem', display: 'flex', flexDirection: 'column', gap: '0.25rem', overflowY: 'auto' }}>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={isActive ? 'page' : undefined}
                title={sidebarCollapsed ? item.label : undefined}
                onClick={() => handleSelectNav(item.id)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: sidebarCollapsed ? 'center' : 'flex-start',
                  gap: '0.7rem',
                  width: '100%',
                  minHeight: 40,
                  padding: sidebarCollapsed ? '0.5rem' : '0.55rem 0.75rem',
                  borderRadius: 7,
                  border: isActive ? '1px solid rgba(20, 184, 166, 0.35)' : '1px solid transparent',
                  background: isActive ? 'var(--accent-soft)' : 'transparent',
                  color: isActive ? 'var(--accent-text)' : 'var(--text-secondary)',
                  fontWeight: isActive ? 700 : 500,
                  fontSize: '0.86rem',
                  cursor: 'pointer',
                  textAlign: 'left',
                }}
              >
                <Icon size={17} />
                {!sidebarCollapsed && <span>{item.label}</span>}
              </button>
            );
          })}
        </nav>

        <div
          style={{
            padding: '0.85rem',
            borderTop: '1px solid var(--border-color)',
            fontSize: '0.74rem',
            color: 'var(--text-muted)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: sidebarCollapsed ? 'center' : 'space-between',
            gap: '0.5rem',
          }}
        >
          {!sidebarCollapsed && <span>DuckDB + FastAPI</span>}
          <span
            role="status"
            className={`badge ${apiOnline === 'online' ? 'badge-positive' : apiOnline === 'offline' ? 'badge-negative' : 'badge-warning'}`}
            style={{ fontSize: '0.68rem' }}
          >
            {apiOnline === 'online' ? 'API Ready' : apiOnline === 'offline' ? 'API Offline' : 'Connecting'}
          </span>
        </div>
      </aside>

      {/* Main Column */}
      <div className="main-column">
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', minWidth: 0 }}>
            <button
              type="button"
              className="btn mobile-menu-btn"
              aria-label="Open navigation menu"
              aria-controls="primary-sidebar"
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen(true)}
              style={{ minHeight: 36, padding: '0.4rem' }}
            >
              <Menu size={18} />
            </button>
            <div style={{ minWidth: 0 }}>
              <h1 style={{ fontSize: '1.12rem', fontWeight: 800, color: 'var(--text-primary)', lineHeight: 1.25 }}>
                {currentNav.label}
              </h1>
              <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                {currentNav.subtitle}
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
            {currentNav.supportsDateRange && (
              <div
                role="group"
                aria-label="Date range filter"
                style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}
              >
                <div style={{ display: 'flex', gap: '0.2rem' }}>
                  {[
                    { id: 'full', label: '2016–25' },
                    { id: 'post_covid', label: '2022+' },
                    { id: '3y', label: '3Y' },
                    { id: '1y', label: '1Y' },
                  ].map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className="btn-tab"
                      style={{ border: '1px solid var(--border-color)', minHeight: 32, padding: '0.2rem 0.55rem', fontSize: '0.75rem' }}
                      onClick={() => applyDatePreset(p.id as 'full' | 'post_covid' | '3y' | '1y')}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
                <label htmlFor="global-start-date" className="sr-only">Start date</label>
                <input
                  id="global-start-date"
                  type="date"
                  className="input mono"
                  style={{ minHeight: 34, padding: '0.2rem 0.45rem', fontSize: '0.78rem' }}
                  value={dateRange.startDate}
                  min="2015-01-01"
                  max={dateRange.endDate}
                  onChange={(e) => {
                    const v = e.target.value;
                    if (!v) return;
                    setDateRange((prev) => ({
                      startDate: v,
                      endDate: v > prev.endDate ? v : prev.endDate,
                    }));
                  }}
                />
                <span aria-hidden="true" style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>&rarr;</span>
                <label htmlFor="global-end-date" className="sr-only">End date</label>
                <input
                  id="global-end-date"
                  type="date"
                  className="input mono"
                  style={{ minHeight: 34, padding: '0.2rem 0.45rem', fontSize: '0.78rem' }}
                  value={dateRange.endDate}
                  min={dateRange.startDate}
                  max="2026-01-01"
                  onChange={(e) => {
                    const v = e.target.value;
                    if (!v) return;
                    setDateRange((prev) => ({
                      startDate: v < prev.startDate ? v : prev.startDate,
                      endDate: v,
                    }));
                  }}
                />
                <InfoIcon termKey="analysis_date_range" />
              </div>
            )}

            <button
              type="button"
              className="btn"
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
              aria-pressed={theme === 'light'}
              onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
              style={{ minHeight: 36, padding: '0.35rem 0.7rem' }}
            >
              {theme === 'dark' ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
              <span style={{ fontSize: '0.8rem' }}>{theme === 'dark' ? 'Light' : 'Dark'}</span>
            </button>
          </div>
        </header>

        <main id="main-content" className="page-content" tabIndex={-1}>
          {activePage === 'overview' && <OverviewPage dateRange={dateRange} onNavigate={setActivePage} />}
          {activePage === 'market' && <MarketOverviewPage dateRange={dateRange} onSelectBank={handleOpenBank} />}
          {activePage === 'fundamentals' && <FundamentalAnalysisPage dateRange={dateRange} onSelectBank={handleOpenBank} />}
          {activePage === 'explorer' && <BankExplorerPage dateRange={dateRange} initialSymbol={selectedBank} />}
          {activePage === 'screener' && <StockScreenerPage onSelectBank={handleOpenBank} />}
          {activePage === 'research' && <StatisticalResearchPage dateRange={dateRange} />}
          {activePage === 'portfolio' && <PortfolioAnalysisPage dateRange={dateRange} />}
          {activePage === 'provenance' && <ProvenanceReportPage />}
        </main>

        <footer
          style={{
            borderTop: '1px solid var(--border-color)',
            background: 'var(--bg-surface)',
            padding: '0.85rem 1.5rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '0.75rem',
            fontSize: '0.76rem',
            color: 'var(--text-muted)',
          }}
        >
          <span>BANKQUANT &bull; Fundamental Financial Ratios &amp; Subsequent Stock Returns (NIFTY Bank)</span>
          <span>Point-in-Time Non-Leakage Verified &bull; FastAPI + DuckDB + React 18</span>
        </footer>
      </div>
    </div>
  );
}
