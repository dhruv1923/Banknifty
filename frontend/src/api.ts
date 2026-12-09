const API_BASE = '/api';

function parseErrorDetail(body: unknown, fallbackStatus: number): string {
  const b = body as { detail?: unknown } | null;
  if (!b?.detail) return `HTTP ${fallbackStatus}`;
  if (typeof b.detail === 'string') return b.detail;
  if (Array.isArray(b.detail)) {
    return b.detail
      .map((item) => {
        if (typeof item === 'string') return item;
        const obj = item as { loc?: unknown[]; msg?: string };
        const loc = Array.isArray(obj.loc) ? obj.loc.slice(1).join('.') : '';
        return loc ? `${loc}: ${obj.msg || 'Invalid value'}` : obj.msg || JSON.stringify(item);
      })
      .join('; ');
  }
  return String(b.detail);
}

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
      detail = parseErrorDetail(body, res.status);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export async function postApi<T>(path: string, payload: unknown): Promise<T> {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  const res = await fetch(url.toString(), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = parseErrorDetail(body, res.status);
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
    excess_3m_return: '3M Excess Return',
    excess_6m_return: '6M Excess Return',
    excess_12m_return: '12M Excess Return',
  };
  return map[key] || key;
}
