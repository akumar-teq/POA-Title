"use client";
import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api, JobRow, Stats, Pagination } from "@/lib/api";
import StatusBadge from "@/components/StatusBadge";

const STATUSES = [
  "QUEUED","PROCESSING","SCRAPING","OCR_PROCESSING","AI_ANALYSIS",
  "GENERATING_NFC","WRITING_BACK","COMPLETED","FAILED","RETRYING",
];

export default function Dashboard() {
  const [stats, setStats]           = useState<Stats | null>(null);
  const [jobs, setJobs]             = useState<JobRow[]>([]);
  const [pagination, setPagination] = useState<Pagination | null>(null);
  const [loading, setLoading]       = useState(true);
  const [error, setError]           = useState("");

  const [page, setPage]           = useState(1);
  const [status, setStatus]       = useState("");
  const [county, setCounty]       = useState("");
  const [search, setSearch]       = useState("");
  const [searchInput, setSearchInput] = useState("");

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [statsRes, jobsRes] = await Promise.all([
        api.stats(),
        api.jobs({ page, status: status || undefined, county: county || undefined, search: search || undefined }),
      ]);
      setStats(statsRes.data);
      setJobs(jobsRes.data.jobs);
      setPagination(jobsRes.data.pagination);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  }, [page, status, county, search]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setSearch(searchInput);
  };

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-800 mb-6">Dashboard</h1>

      {/* Stats cards */}
      {stats && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-8">
          {[
            { label: "Total Jobs",  value: stats.total,     color: "text-slate-700" },
            { label: "Completed",   value: stats.completed, color: "text-green-600" },
            { label: "Active",      value: stats.active,    color: "text-blue-600"  },
            { label: "Failed",      value: stats.failed,    color: "text-red-600"   },
          ].map(({ label, value, color }) => (
            <div key={label} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
              <p className="text-xs text-slate-500 uppercase tracking-wide mb-1">{label}</p>
              <p className={`text-3xl font-bold ${color}`}>{value}</p>
            </div>
          ))}
        </div>
      )}

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 mb-4 flex flex-wrap gap-3 items-end shadow-sm">
        <form onSubmit={handleSearch} className="flex gap-2 flex-1 min-w-[200px]">
          <input
            className="flex-1 border border-slate-300 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]"
            placeholder="Search by owner, matter ID, file #..."
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
          />
          <button
            type="submit"
            className="bg-[#1a3c5e] text-white px-4 py-1.5 rounded-lg text-sm font-medium hover:bg-[#15304e]"
          >
            Search
          </button>
        </form>
        <select
          className="border border-slate-300 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]"
          value={status}
          onChange={(e) => { setStatus(e.target.value); setPage(1); }}
        >
          <option value="">All Statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
        </select>
        <input
          className="border border-slate-300 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3c5e] w-36"
          placeholder="County..."
          value={county}
          onChange={(e) => { setCounty(e.target.value); setPage(1); }}
        />
        {(status || county || search) && (
          <button
            onClick={() => { setStatus(""); setCounty(""); setSearch(""); setSearchInput(""); setPage(1); }}
            className="text-xs text-slate-400 hover:text-slate-600"
          >
            Clear filters
          </button>
        )}
      </div>

      {/* Jobs table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {error && (
          <div className="p-4 bg-red-50 text-red-700 text-sm border-b border-red-200">{error}</div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                {["Reference ID","Matter ID","Owner","County","Status","Lien Type","NFC","Queued"].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wide whitespace-nowrap">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-400">Loading...</td></tr>
              ) : jobs.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-400">No jobs found</td></tr>
              ) : (
                jobs.map((job) => (
                  <tr key={job.id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{job.reference_id}</td>
                    <td className="px-4 py-3">
                      <Link href={`/jobs/${job.id}`} className="text-[#1a3c5e] hover:underline font-medium">
                        {job.file_number}
                      </Link>
                    </td>
                    <td className="px-4 py-3 max-w-[160px] truncate">{job.homeowner_name}</td>
                    <td className="px-4 py-3 text-slate-600">{job.county}</td>
                    <td className="px-4 py-3"><StatusBadge status={job.status} /></td>
                    <td className="px-4 py-3 text-slate-600 text-xs">
                      {job.lien_type?.replace(/_/g, " ") ?? "—"}
                    </td>
                    <td className="px-4 py-3">
                      {job.has_nfc
                        ? <span className="text-xs text-green-600 font-medium">Ready</span>
                        : <span className="text-slate-300 text-xs">—</span>
                      }
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400 whitespace-nowrap">
                      {job.queued_at ? new Date(job.queued_at).toLocaleDateString() : "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {pagination && pagination.pages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-200">
            <p className="text-xs text-slate-500">
              Showing {((page - 1) * pagination.per_page) + 1}–{Math.min(page * pagination.per_page, pagination.total)} of {pagination.total} jobs
            </p>
            <div className="flex gap-2">
              <button
                disabled={page === 1}
                onClick={() => setPage(p => p - 1)}
                className="px-3 py-1 text-xs rounded-lg border border-slate-300 disabled:opacity-40 hover:bg-slate-50"
              >
                Previous
              </button>
              <button
                disabled={page >= pagination.pages}
                onClick={() => setPage(p => p + 1)}
                className="px-3 py-1 text-xs rounded-lg border border-slate-300 disabled:opacity-40 hover:bg-slate-50"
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
