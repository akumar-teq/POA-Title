"use client";

import { useEffect, useState, useCallback } from "react";
import { api, ScraperInfo, ScraperTestResult } from "@/lib/api";

const BATCH_COLORS: Record<string, string> = {
  "Week 2": "bg-blue-100 text-blue-700",
  "Week 3": "bg-purple-100 text-purple-700",
  "Week 4": "bg-indigo-100 text-indigo-700",
};

type TestState = "idle" | "testing" | "ok" | "fail";

interface TestEntry {
  state: TestState;
  result: ScraperTestResult | null;
}

export default function ScrapersPage() {
  const [scrapers, setScrapers] = useState<ScraperInfo[]>([]);
  const [loading, setLoading]   = useState(true);
  const [error, setError]       = useState("");
  const [tests, setTests]       = useState<Record<string, TestEntry>>({});
  const [testingAll, setTestingAll] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.scrapers();
      setScrapers(res.data.scrapers);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function testOne(countyKey: string) {
    setTests((prev) => ({ ...prev, [countyKey]: { state: "testing", result: null } }));
    try {
      const res = await api.testScraper(countyKey);
      setTests((prev) => ({
        ...prev,
        [countyKey]: { state: res.data.reachable ? "ok" : "fail", result: res.data },
      }));
    } catch {
      setTests((prev) => ({
        ...prev,
        [countyKey]: { state: "fail", result: null },
      }));
    }
  }

  async function testAll() {
    setTestingAll(true);
    await Promise.all(scrapers.map((s) => testOne(s.county_key)));
    setTestingAll(false);
  }

  const reachable  = Object.values(tests).filter((t) => t.state === "ok").length;
  const unreachable = Object.values(tests).filter((t) => t.state === "fail").length;
  const tested     = reachable + unreachable;

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">County Scrapers</h1>
          <p className="text-gray-500 text-sm mt-1">
            All 18 Texas county public records portals — view job stats and test portal connectivity
          </p>
        </div>
        <button
          onClick={testAll}
          disabled={testingAll || loading || scrapers.length === 0}
          className="flex items-center gap-2 px-4 py-2 bg-[#1a3c5e] text-white text-sm font-medium rounded-lg hover:bg-[#14304d] disabled:opacity-50"
        >
          {testingAll ? (
            <>
              <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              Testing all…
            </>
          ) : "Test All Portals"}
        </button>
      </div>

      {/* Summary strip — only shown after testing */}
      {tested > 0 && (
        <div className="flex gap-4">
          <div className="bg-green-50 border border-green-200 rounded-lg px-4 py-3 flex items-center gap-3">
            <span className="w-2.5 h-2.5 rounded-full bg-green-500" />
            <span className="text-sm font-medium text-green-700">{reachable} Reachable</span>
          </div>
          <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 flex items-center gap-3">
            <span className="w-2.5 h-2.5 rounded-full bg-red-500" />
            <span className="text-sm font-medium text-red-700">{unreachable} Unreachable</span>
          </div>
          <div className="bg-gray-50 border border-gray-200 rounded-lg px-4 py-3 flex items-center gap-3">
            <span className="text-sm text-gray-500">{tested} of {scrapers.length} tested</span>
          </div>
        </div>
      )}

      {/* Table */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
          <h2 className="font-semibold text-gray-800">Registered Scrapers</h2>
          {!loading && (
            <span className="text-sm text-gray-500">{scrapers.length} counties</span>
          )}
        </div>

        {loading && (
          <div className="px-5 py-10 text-center text-gray-400 text-sm">Loading scrapers…</div>
        )}
        {error && !loading && (
          <div className="px-5 py-8 text-center text-red-500 text-sm">{error}</div>
        )}

        {!loading && !error && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500 uppercase tracking-wide">
                <tr>
                  <th className="text-left px-5 py-3">County</th>
                  <th className="text-left px-5 py-3">Batch</th>
                  <th className="text-left px-5 py-3">Portal URL</th>
                  <th className="text-right px-5 py-3">Total Jobs</th>
                  <th className="text-right px-5 py-3">Completed</th>
                  <th className="text-right px-5 py-3">Failed</th>
                  <th className="text-left px-5 py-3">Last Run</th>
                  <th className="text-left px-5 py-3">Portal Status</th>
                  <th className="text-left px-5 py-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {scrapers.map((s) => {
                  const t = tests[s.county_key];
                  return (
                    <tr key={s.county_key} className="hover:bg-gray-50">
                      {/* County */}
                      <td className="px-5 py-3 font-semibold text-gray-800">{s.county}</td>

                      {/* Batch */}
                      <td className="px-5 py-3">
                        <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${BATCH_COLORS[s.batch] ?? "bg-gray-100 text-gray-600"}`}>
                          {s.batch}
                        </span>
                      </td>

                      {/* Portal URL */}
                      <td className="px-5 py-3">
                        <a
                          href={s.base_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-[#1a3c5e] hover:underline text-xs font-mono"
                        >
                          {s.base_url.replace("https://", "")}
                        </a>
                      </td>

                      {/* Stats */}
                      <td className="px-5 py-3 text-right text-gray-700">{s.total_jobs}</td>
                      <td className="px-5 py-3 text-right text-green-600 font-medium">{s.completed_jobs}</td>
                      <td className="px-5 py-3 text-right">
                        <span className={s.failed_jobs > 0 ? "text-red-600 font-medium" : "text-gray-400"}>
                          {s.failed_jobs}
                        </span>
                      </td>

                      {/* Last Run */}
                      <td className="px-5 py-3 text-xs text-gray-400">
                        {s.last_run_at ? new Date(s.last_run_at).toLocaleDateString() : "Never"}
                      </td>

                      {/* Portal Status */}
                      <td className="px-5 py-3">
                        {!t || t.state === "idle" ? (
                          <span className="text-xs text-gray-400">—</span>
                        ) : t.state === "testing" ? (
                          <span className="flex items-center gap-1.5 text-xs text-gray-500">
                            <span className="w-3 h-3 border-2 border-gray-300 border-t-gray-600 rounded-full animate-spin" />
                            Testing…
                          </span>
                        ) : t.state === "ok" ? (
                          <span className="flex items-center gap-1.5">
                            <span className="w-2 h-2 rounded-full bg-green-500" />
                            <span className="text-xs text-green-600 font-medium">
                              Online
                              {t.result && <span className="text-gray-400 font-normal ml-1">({t.result.response_ms}ms)</span>}
                            </span>
                          </span>
                        ) : (
                          <span className="flex items-center gap-1.5" title={t.result?.error ?? ""}>
                            <span className="w-2 h-2 rounded-full bg-red-500" />
                            <span className="text-xs text-red-600 font-medium">Offline</span>
                          </span>
                        )}
                      </td>

                      {/* Action */}
                      <td className="px-5 py-3">
                        <button
                          onClick={() => testOne(s.county_key)}
                          disabled={t?.state === "testing"}
                          className="px-3 py-1 text-xs border border-[#1a3c5e] text-[#1a3c5e] rounded hover:bg-[#1a3c5e] hover:text-white transition-colors disabled:opacity-40"
                        >
                          {t?.state === "testing" ? "Testing…" : "Test"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Legend */}
      <div className="text-xs text-gray-400 space-y-1">
        <p><strong>Batch</strong> = which development week the scraper was built</p>
        <p><strong>Test</strong> = sends a HEAD request to the county portal to verify it is reachable from this server</p>
        <p><strong>Total Jobs</strong> = all jobs submitted for that county under your API key</p>
      </div>
    </div>
  );
}
