# BANKQUANT — Fundamental Financial Ratios and Subsequent Stock Returns (NIFTY Bank)

An empirical financial research and banking equity analysis platform investigating whether fundamental financial ratios predict subsequent stock returns across NIFTY Bank constituents (`2016–2026`).

---

## 1. Technology Stack

- **Analytical Core & Econometrics**: Python `>=3.12`, Pandas, NumPy, SciPy, Statsmodels (`linearmodels` optional with exact `statsmodels` LSDV fallback)
- **Storage Engine**: DuckDB (`data/processed/research_bank.duckdb`) + Apache Parquet (`data/processed/research_observations.parquet`)
- **Backend API**: FastAPI + Uvicorn + Pydantic
- **Frontend Terminal**: React 18, TypeScript, Vite, Recharts, Lucide Icons

---

## 2. Implemented Modules

| Module | Route / Navigation | Key Capabilities |
| :--- | :--- | :--- |
| **Executive Overview** | Dashboard | Market KPIs (`^NSEBANK`, Equal-Weight basket), sector fundamental snapshot, Two-Way FE regression highlights, audit score. |
| **1. Market Overview** | Market Overview | `^NSEBANK` vs `^NSEI` vs Equal-Weight index trajectory, monthly & daily returns, multi-stock comparison (Base = 100), constituent performance table, date-range filtering. |
| **2. Fundamental Analysis** | Fundamentals | Historical & bank-wise comparison across ROE, ROA, NIM, Gross NPA, Net NPA, CASA, CRAR, and Cost-to-Income; reporting periods, provenance, and ratio formulas from `config/variables.yaml`. |
| **3. Bank Explorer & Comparison** | Bank Explorer | Single-bank deep dive (price vs `^NSEBANK`, quarterly fundamentals history) and multi-bank side-by-side comparison across profitability, asset quality, efficiency, and price. |
| **4. Fundamental Stock Screener** | Stock Screener | Multi-criteria filtering across ROE, ROA, NIM, GNPA, NNPA, CRAR, CASA, Cost-to-Income, active-constituent filter, ranking, and **CSV export**. |
| **5. Statistical Research** | Statistical Research | Live Pearson & Spearman correlation matrices with p-values, Pooled OLS / Bank FE / Time FE / Two-Way FE panel regressions, bank-clustered & HC3 SEs, R², F-stat, VIF diagnostics, BH FDR q-values, and subperiod robustness. |
| **6. Portfolio Analysis** | Portfolio Analysis | Non-overlapping quarterly rebalanced Equal-Weighted & Factor Tercile portfolios vs `^NSEBANK`, cumulative return curves, drawdown profile, Sharpe ratio, max drawdown, and transaction cost assumptions (0–50 bps). |
| **Provenance & Report** | Provenance & Report | Active data source lineage, point-in-time constituent history (`Yes Bank`, `RBL Bank` exclusions tracked), Data Quality scorecard, and generated HTML academic report. |

---

## 3. Installation & Setup

### Prerequisites
- Python `>=3.12`
- Node.js `>=18` and npm

### Backend Setup
```bash
cd "MINOR PROJECT"
pip install -e .[dev]
```

### Frontend Setup
```bash
cd "MINOR PROJECT/frontend"
npm install
```

---

## 4. Running the Application

### Option A: Run Backend & Frontend Locally (Development)
1. **Start the FastAPI backend** (from `MINOR PROJECT/`):
   ```bash
   python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
   ```
2. **Start the React + Vite frontend** (from `MINOR PROJECT/frontend/`):
   ```bash
   npm run dev
   ```
   Open [http://localhost:3000](http://localhost:3000). Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

### Option B: Re-run the Empirical Research Pipeline
```bash
cd "MINOR PROJECT"
python scripts/run_analysis.py
```
This rebuilds `data/processed/research_bank.duckdb`, `data/processed/research_observations.parquet`, `reports/tables/*.csv`, `reports/data_quality_report.*`, and `reports/generated/results.json`.

### Running Tests & Type Checks
```bash
# Backend unit, temporal, and API/DuckDB integration tests
cd "MINOR PROJECT"
python -m pytest -v

# Frontend TypeScript check & production build
cd "MINOR PROJECT/frontend"
npm run build
```

---

## 5. Financial Methodology & Anti-Bias Controls

Full methodological notes are maintained in [docs/methodology.md](docs/methodology.md), [docs/assumptions.md](docs/assumptions.md), [docs/data_dictionary.md](docs/data_dictionary.md), and [docs/research_protocol.md](docs/research_protocol.md).

1. **Point-in-Time Alignment (No Look-Ahead Bias)**: `TemporalAlignmentEngine` enforces `effective_date <= as_of_date` before forming quarterly portfolios or estimating forward returns (`future_3m_return`, `future_6m_return`, `future_12m_return`).
2. **Survivorship Bias Mitigation**: `ConstituentManager` tracks historical NIFTY Bank inclusions (`IDFCFIRSTB.NS`, `BANDHANBNK.NS`, `AUBANK.NS`) and exclusions (`YESBANK.NS`, `RBLBANK.NS`) across `2016–2026`.
3. **Banking Fundamental Ratios**:
   - **ROE** (`Net Profit / Shareholders Equity * 100`), **ROA** (`Net Profit / Total Assets * 100`), **NIM** (`NII / Average Earning Assets * 100`)
   - **Gross NPA Ratio** (`Gross NPA / Gross Advances * 100`), **Net NPA Ratio** (`Net NPA / Net Advances * 100`)
   - **CASA Ratio** (`(CASA Deposits / Total Deposits) * 100`), **CRAR** (`Total Capital / RWA * 100`), **Cost-to-Income** (`Operating Expenses / Net Operating Income * 100`)
4. **Portfolio Risk Metrics**: Cumulative returns compound non-overlapping quarterly returns; Sharpe ratio uses `risk_free_rate_annual = 6.5%` from `config/settings.yaml`; Maximum Drawdown measures worst peak-to-trough decline.

---

## 6. Accessibility & UI Design

- **Themes**: Dark Mode (deep navy/charcoal with teal accent) and Light Mode (white/cool slate with high-contrast teal accent).
- **WCAG 2.2 AA Measures**: Skip-to-main-content link, visible `:focus-visible` rings, semantic landmarks and heading hierarchy, `<label>` associations on all inputs, `prefers-reduced-motion` support, non-color-only return badges (`+`/`-` signs and directional arrows), distinct line dash patterns, and an interactive **Data Table** toggle on every chart.

---

## 7. Known Limitations & Future Enhancements

- **Active Dataset Provenance**: The bundled DuckDB database (`data/processed/research_bank.duckdb`) currently stores the deterministic simulated fixture panel (`FIXTURE_INGESTION`, `SEED=42`) matching the NIFTY Bank schema (`460` quarterly bank observations, `40,194` stock price rows, `5,742` benchmark rows). Live exchange/regulatory ingestion adapters (`YahooFinanceProvider`, `CSVDataProvider`) are implemented in `app/data/ingestion/providers/` for connecting real historical CSV/API feeds.
- **Deferred Features**: Random Forest / ML return prediction models, mean-variance portfolio optimization, live streaming quotes, and multi-user authentication are intentionally out of scope for this submission.
- **Browser Visual Verification**: Live Chrome DevTools automated screenshot capture requires remote debugging enabled in Chrome; backend API contracts and production frontend build are verified via `pytest` and `tsc`/`vite build`.
