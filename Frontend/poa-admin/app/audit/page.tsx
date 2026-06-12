"use client";

import { useEffect, useState, useCallback } from "react";
import { api, AuditLogEntry, Pagination } from "@/lib/api";

const LEVEL_COLORS: Record<string, string> = {
  info:    "bg-blue-100 text-blue-700",
  warning: "bg-yellow-100 text-yellow-700",
  error:   "bg-red-100 text-red-700",
};

const EVENTS = [
  "JOB_CREATED", "JOB_STARTED", "JOB_COMPLETED", "JOB_FAILED",
  "SCRAPING_STARTED", "OCR_STARTED", "AI_ANALYSIS_STARTED",
  "NFC_GENERATED", "WRITEBACK_COMPLETED", "BILLING_CREATED",
];

export default function AuditPage() {
  const [logs, setLogs]             = useState<AuditLogEntry[]>([]);
  const [pagination, setPagination] = useState<Pagination | null>(null);
  const [loading, setLoading]       = useState(true);
  const [error, setError]           = useState("");

  const [eventFilter, setEventFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [jobIdFilter, setJobIdFilter] = useState("");
  const [jobIdInput, setJobIdInput]   = useState("");
  const [page, setPage] = useState(1);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.auditLogs({
        event:  eventFilter || undefined,
        level:  levelFilter || undefined,
        job_id: jobIdFilter || undefined,
        page,
        per_page: 50,
      });
      setLogs(res.data.logs);
      setPagination(res.data.pagination);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [eventFilter, levelFilter, jobIdFilter, page]);

  useEffect(() => { load(); }, [load]);

  function clearFilters() {
    setEventFilter("");
    setLevelFilter("");
    setJobIdFilter("");
    setJobIdInput("");
    setPage(1);
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Audit Log</h1>
        <p className="text-gray-500 text-sm mt-1">Pipeline events and system activity</p>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3 items-end">
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Event</label>
          <select
            value={eventFilter}
            onChange={(e) => { setEventFilter(e.target.value); setPage(1); }}
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]/30"
          >
            <option value="">All events</option>
            {EVENTS.map((ev) => (
              <option key={ev} value={ev}>{ev}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Level</label>
          <select
            value={levelFilter}
            onChange={(e) => { setLevelFilter(e.target.value); setPage(1); }}
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]/30"
          >
            <option value="">All levels</option>
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="error">Error</option>
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Job ID</label>
          <form
            onSubmit={(e) => { e.preventDefault(); setJobIdFilter(jobIdInput.trim()); setPage(1); }}
            className="flex gap-1"
          >
            <input
              value={jobIdInput}
              onChange={(e) => setJobIdInput(e.target.value)}
              placeholder="Paste job ID..."
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-64 focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]/30"
            />
            <button type="submit" className="px-3 py-2 text-sm bg-[#1a3c5e] text-white rounded-lg hover:bg-[#14304d]">
              Filter
            </button>
          </form>
        </div>
        {(eventFilter || levelFilter || jobIdFilter) && (
          <button
            onClick={clearFilters}
            className="px-3 py-2 text-sm text-gray-500 hover:text-gray-800 border border-gray-300 rounded-lg"
          >
            Clear
          </button>
        )}
      </div>

      {/* Log table */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
          <h2 className="font-semibold text-gray-800">Events</h2>
          {pagination && (
            <span className="text-sm text-gray-500">{pagination.total} entries</span>
          )}
        </div>

        {loading && (
          <div className="px-5 py-8 text-center text-gray-400 text-sm">Loading...</div>
        )}
        {error && !loading && (
          <div className="px-5 py-6 text-center text-red-500 text-sm">{error}</div>
        )}
        {!loading && !error && logs.length === 0 && (
          <div className="px-5 py-8 text-center text-gray-400 text-sm">No audit log entries found.</div>
        )}
        {!loading && !error && logs.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500 uppercase">
                <tr>
                  <th className="text-left px-5 py-3">Time</th>
                  <th className="text-left px-5 py-3">Level</th>
                  <th className="text-left px-5 py-3">Event</th>
                  <th className="text-left px-5 py-3">Message</th>
                  <th className="text-left px-5 py-3">Job ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {logs.map((lg) => (
                  <tr key={lg.id} className="hover:bg-gray-50">
                    <td className="px-5 py-3 text-xs text-gray-500 whitespace-nowrap">
                      {new Date(lg.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3">
                      <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${LEVEL_COLORS[lg.level] ?? "bg-gray-100 text-gray-600"}`}>
                        {lg.level}
                      </span>
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-gray-700">{lg.event}</td>
                    <td className="px-5 py-3 text-gray-700 max-w-sm truncate" title={lg.message}>
                      {lg.message}
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-gray-400">
                      {lg.job_id ? (
                        <a href={`/jobs/${lg.job_id}`} className="text-[#1a3c5e] hover:underline">
                          {lg.job_id.substring(0, 8)}…
                        </a>
                      ) : "—"}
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
