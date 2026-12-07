const API_BASE = '/api';

export async function fetchApi<T>(path: string, params?: Record<string, string | number | boolean | undefined | null>): Promise<T> {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  if (params) {
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== '') {
        url.searchParams.set(key, String(val));
      }
    });
  }
  const res = await fetch(url.toString());
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function formatPct(val: number | null | undefined, digits = 2, showSign = false): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'Unavailable';
  const sign = showSign && val > 0 ? '+' : '';
  return `${sign}${val.toFixed(digits)}%`;
}

export function formatNum(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'Unavailable';
  return val.toFixed(digits);
}

export function formatInr(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'Unavailable';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(val);
}

export function formatVarLabel(key: string): string {
  const map: Record<string, string> = {
    roa: 'ROA (%)',
    roe: 'ROE (%)',
    nim: 'NIM (%)',
    gnpa_ratio: 'Gross NPA (%)',
    nnpa_ratio: 'Net NPA (%)',
    provision_coverage_ratio: 'PCR (%)',
    crar: 'CRAR (%)',
    casa_ratio: 'CASA (%)',
    cost_to_income_ratio: 'Cost/Income (%)',
    composite_f_score: 'Composite F-Score',
    future_3m_return: '3M Return',
    future_6m_return: '6M Return',
    future_12m_return: '12M Return',
    excess_12m_return: '12M Excess Return',
  };
  return map[key] || key;
}
