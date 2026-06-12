"use client";

import { useEffect, useState, useCallback } from "react";
import { api, BillingRecord, MonthlyBreakdown, BillingSummary, Pagination } from "@/lib/api";

const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

export default function BillingPage() {
  const [records, setRecords]   = useState<BillingRecord[]>([]);
  const [summary, setSummary]   = useState<BillingSummary | null>(null);
  const [monthly, setMonthly]   = useState<MonthlyBreakdown[]>([]);
  const [pagination, setPagination] = useState<Pagination | null>(null);
  const [loading, setLoading]   = useState(true);
  const [error, setError]       = useState("");

  const [yearFilter, setYearFilter]   = useState("");
  const [monthFilter, setMonthFilter] = useState("");
  const [page, setPage] = useState(1);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.billing({
        year:  yearFilter  ? Number(yearFilter)  : undefined,
        month: monthFilter ? Number(monthFilter) : undefined,
        page,
        per_page: 25,
      });
      setRecords(res.data.records);
      setSummary(res.data.summary);
      setMonthly(res.data.monthly_breakdown);
      setPagination(res.data.pagination);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [yearFilter, monthFilter, page]);

  useEffect(() => { load(); }, [load]);

  const currentYear = new Date().getFullYear();

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Billing</h1>
        <p className="text-gray-500 text-sm mt-1">Search charges billed to your account</p>
      </div>

      {/* Summary cards */}
      {summary && (
        <div className="grid grid-cols-2 gap-4">
          <div className="bg-white rounded-xl border border-gray-200 p-5">
            <div className="text-xs font-medium text-gray-500 uppercase tracking-wide">Total Searches</div>
            <div className="mt-1 text-3xl font-bold text-[#1a3c5e]">{summary.total_searches.toLocaleString()}</div>
          </div>
          <div className="bg-white rounded-xl border border-gray-200 p-5">
            <div className="text-xs font-medium text-gray-500 uppercase tracking-wide">Total Billed</div>
            <div className="mt-1 text-3xl font-bold text-[#1a3c5e]">${summary.total_usd.toFixed(2)}</div>
          </div>
        </div>
      )}

      {/* Monthly breakdown */}
      {monthly.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
          <div className="px-5 py-4 border-b border-gray-100">
            <h2 className="font-semibold text-gray-800">Monthly Breakdown</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500 uppercase">
                <tr>
                  <th className="text-left px-5 py-3">Month</th>
                  <th className="text-right px-5 py-3">Searches</th>
                  <th className="text-right px-5 py-3">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {monthly.map((m) => (
                  <tr key={`${m.year}-${m.month}`} className="hover:bg-gray-50">
                    <td className="px-5 py-3 font-medium text-gray-800">
                      {MONTHS[m.month - 1]} {m.year}
                    </td>
                    <td className="px-5 py-3 text-right text-gray-600">{m.count}</td>
                    <td className="px-5 py-3 text-right font-medium text-[#1a3c5e]">${m.total_usd.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap gap-3 items-end">
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Year</label>
          <select
            value={yearFilter}
            onChange={(e) => { setYearFilter(e.target.value); setPage(1); }}
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]/30"
          >
            <option value="">All years</option>
            {[currentYear, currentYear - 1, currentYear - 2].map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Month</label>
          <select
            value={monthFilter}
            onChange={(e) => { setMonthFilter(e.target.value); setPage(1); }}
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]/30"
          >
            <option value="">All months</option>
            {MONTHS.map((name, i) => (
              <option key={i + 1} value={i + 1}>{name}</option>
            ))}
          </select>
        </div>
        {(yearFilter || monthFilter) && (
          <button
            onClick={() => { setYearFilter(""); setMonthFilter(""); setPage(1); }}
            className="px-3 py-2 text-sm text-gray-500 hover:text-gray-800 border border-gray-300 rounded-lg"
          >
            Clear
          </button>
        )}
      </div>

      {/* Records table */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
          <h2 className="font-semibold text-gray-800">Charge History</h2>
          {pagination && (
            <span className="text-sm text-gray-500">{pagination.total} records</span>
          )}
        </div>

        {loading && (
          <div className="px-5 py-8 text-center text-gray-400 text-sm">Loading...</div>
        )}
        {error && !loading && (
          <div className="px-5 py-6 text-center text-red-500 text-sm">{error}</div>
        )}
        {!loading && !error && records.length === 0 && (
          <div className="px-5 py-8 text-center text-gray-400 text-sm">No billing records found.</div>
        )}
        {!loading && !error && records.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500 uppercase">
                <tr>
                  <th className="text-left px-5 py-3">Reference</th>
                  <th className="text-left px-5 py-3">County</th>
                  <th className="text-left px-5 py-3">Lien Type</th>
                  <th className="text-right px-5 py-3">Amount</th>
                  <th className="text-left px-5 py-3">Billed At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {records.map((r) => (
                  <tr key={r.id} className="hover:bg-gray-50">
                    <td className="px-5 py-3 font-mono text-xs text-[#1a3c5e]">{r.reference_id}</td>
                    <td className="px-5 py-3 text-gray-700">{r.county}</td>
                    <td className="px-5 py-3 text-gray-500 text-xs">{r.lien_type ?? "—"}</td>
                    <td className="px-5 py-3 text-right font-medium text-gray-800">${r.amount_usd.toFixed(2)}</td>
                    <td className="px-5 py-3 text-gray-500 text-xs">
                      {new Date(r.billed_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {pagination && pagination.pages > 1 && (
          <div className="px-5 py-4 border-t border-gray-100 flex items-center justify-between text-sm text-gray-600">
            <span>Page {pagination.page} of {pagination.pages}</span>
            <div className="flex gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="px-3 py-1 rounded border border-gray-300 disabled:opacity-40 hover:bg-gray-50"
              >
                Previous
              </button>
              <button
                disabled={page >= pagination.pages}
                onClick={() => setPage((p) => p + 1)}
                className="px-3 py-1 rounded border border-gray-300 disabled:opacity-40 hover:bg-gray-50"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
