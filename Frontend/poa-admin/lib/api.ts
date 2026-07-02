import { getToken, clearAuth, type AuthUser } from "@/lib/auth";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const res = await fetch(`${BASE}/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (res.status === 401) {
    clearAuth();
    if (typeof window !== "undefined") window.location.href = "/login";
    throw new Error("Session expired. Please log in again.");
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  return res.json() as Promise<T>;
}

// ── Types ─────────────────────────────────────────────────────────────────────

export interface JobRow {
  id: string;
  reference_id: string;
  status: string;
  county: string;
  matter_id: string;
  file_number: string;
  homeowner_name: string;
  property_address: string;
  lien_type: string | null;
  is_qualifying_lien: boolean | null;
  has_nfc: boolean;
  queued_at: string | null;
  completed_at: string | null;
}

export interface JobDetail extends JobRow {
  applega_firm_id: string;
  account_id: string;
  attempts: number;
  last_error: string | null;
  nfc_path: string | null;
  has_documents: boolean;
  started_at: string | null;
  created_at: string | null;
}

export interface Lienholder {
  id: string;
  lienholder_name: string;
  lender: string;
  trustee: string;
  lien_type: string;
  loan_amount: number;
  recording_date: string;
  instrument_number: string | null;
  send_letter: boolean;
  primary: boolean;
  vestee: boolean;
  applega_synced: boolean;
  applega_lienholder_id: string | null;
}

export interface LienResult {
  id: string;
  document_type: string;
  lien_type: string;
  grantor: string;
  grantee: string;
  lender: string;
  loan_amount: number;
  recording_date: string;
  instrument_number: string | null;
  confidence: number;
  model_used: string | null;
  input_tokens: number;
  output_tokens: number;
}

export interface Stats {
  total: number;
  completed: number;
  failed: number;
  active: number;
  by_status: Record<string, number>;
}

export interface Pagination {
  page: number;
  per_page: number;
  total: number;
  pages: number;
}

export interface BillingRecord {
  id: string;
  job_id: string;
  reference_id: string;
  county: string;
  lien_type: string | null;
  amount_usd: number;
  billed_at: string;
  week_number: number;
  year: number;
}

export interface MonthlyBreakdown {
  year: number;
  month: number;
  count: number;
  total_usd: number;
}

export interface BillingSummary {
  total_searches: number;
  total_usd: number;
}

export interface ScraperInfo {
  county_key: string;
  county: string;
  base_url: string;
  batch: string;
  total_jobs: number;
  completed_jobs: number;
  failed_jobs: number;
  last_run_at: string | null;
}

export interface ScraperTestResult {
  county: string;
  base_url: string;
  reachable: boolean;
  status_code: number | null;
  response_ms: number;
  error: string | null;
}

export interface AuditLogEntry {
  id: string;
  job_id: string | null;
  event: string;
  level: string;
  message: string;
  meta: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

// ── API calls ─────────────────────────────────────────────────────────────────

export const api = {
  login: async (email: string, password: string) => {
    const form = new URLSearchParams();
    form.set("username", email);
    form.set("password", password);
    const res = await fetch(`${BASE}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString(),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({})) as { detail?: string };
      throw new Error(data.detail ?? `Login failed (${res.status})`);
    }
    return res.json() as Promise<{
      success: boolean;
      data: { access_token: string; token_type: string; user: AuthUser };
    }>;
  },

  me: () =>
    apiFetch<{ success: boolean; data: AuthUser & { last_login_at: string | null } }>("/auth/me"),

  stats: () =>
    apiFetch<{ success: boolean; data: Stats }>("/admin/stats"),

  jobs: (params: {
    page?: number;
    per_page?: number;
    status?: string;
    county?: string;
    search?: string;
  }) => {
    const q = new URLSearchParams();
    if (params.page)     q.set("page",     String(params.page));
    if (params.per_page) q.set("per_page", String(params.per_page));
    if (params.status)   q.set("status",   params.status);
    if (params.county)   q.set("county",   params.county);
    if (params.search)   q.set("search",   params.search);
    return apiFetch<{
      success: boolean;
      data: { jobs: JobRow[]; pagination: Pagination };
    }>(`/admin/jobs?${q}`);
  },

  jobDetail: (id: string) =>
    apiFetch<{
      success: boolean;
      data: { job: JobDetail; lienholders: Lienholder[]; lien_results: LienResult[] };
    }>(`/admin/jobs/${id}`),

  nfcUrl: (id: string) => `${BASE}/api/v1/admin/jobs/${id}/nfc`,
  documentsUrl: (id: string) => `${BASE}/api/v1/admin/jobs/${id}/documents`,

  billing: (params: { year?: number; month?: number; page?: number; per_page?: number }) => {
    const q = new URLSearchParams();
    if (params.year)     q.set("year",     String(params.year));
    if (params.month)    q.set("month",    String(params.month));
    if (params.page)     q.set("page",     String(params.page));
    if (params.per_page) q.set("per_page", String(params.per_page));
    return apiFetch<{
      success: boolean;
      data: {
        records: BillingRecord[];
        summary: BillingSummary;
        monthly_breakdown: MonthlyBreakdown[];
        pagination: Pagination;
      };
    }>(`/cms/billing?${q}`);
  },

  scrape: (body: {
    homeowner_name: string;
    property_address: string;
    county: string;
    file_number: string;
    matter_id: string;
    account_id: string;
    responsible_user_email?: string;
  }) =>
    apiFetch<{ success: boolean; data: { job_id: string; reference_id: string; status: string } }>(
      "/admin/scrape",
      { method: "POST", body: JSON.stringify(body) },
    ),

  scrapers: () =>
    apiFetch<{ success: boolean; data: { scrapers: ScraperInfo[]; total: number } }>("/admin/scrapers"),

  testScraper: (countyKey: string) =>
    apiFetch<{ success: boolean; data: ScraperTestResult }>(`/admin/scrapers/${countyKey}/test`),

  auditLogs: (params: { event?: string; level?: string; job_id?: string; page?: number; per_page?: number }) => {
    const q = new URLSearchParams();
    if (params.event)    q.set("event",    params.event);
    if (params.level)    q.set("level",    params.level);
    if (params.job_id)   q.set("job_id",   params.job_id);
    if (params.page)     q.set("page",     String(params.page));
    if (params.per_page) q.set("per_page", String(params.per_page));
    return apiFetch<{
      success: boolean;
      data: { logs: AuditLogEntry[]; pagination: Pagination };
    }>(`/cms/audit-logs?${q}`);
  },
};
