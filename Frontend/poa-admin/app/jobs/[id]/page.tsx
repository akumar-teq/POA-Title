"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, JobDetail, Lienholder, LienResult } from "@/lib/api";
import { getToken } from "@/lib/auth";
import StatusBadge from "@/components/StatusBadge";

async function downloadPdf(fetchUrl: string, filename: string) {
  const res = await fetch(fetchUrl, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  if (!res.ok) {
    alert("Failed to download PDF.");
    return;
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function InfoRow({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="grid grid-cols-3 gap-2 py-2 border-b border-slate-100 last:border-0">
      <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide col-span-1">{label}</span>
      <span className="text-sm text-slate-800 col-span-2">{value || "—"}</span>
    </div>
  );
}

function FlagPill({ active, label }: { active: boolean; label: string }) {
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${
      active ? "bg-green-100 text-green-700" : "bg-slate-100 text-slate-400"
    }`}>
      {active ? "✓" : "✗"} {label}
    </span>
  );
}

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob]             = useState<JobDetail | null>(null);
  const [lienholders, setLienholders] = useState<Lienholder[]>([]);
  const [lienResults, setLienResults] = useState<LienResult[]>([]);
  const [loading, setLoading]     = useState(true);
  const [error, setError]         = useState("");

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    api.jobDetail(id)
      .then((res) => {
        setJob(res.data.job);
        setLienholders(res.data.lienholders);
        setLienResults(res.data.lien_results);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div className="text-slate-400 py-12 text-center">Loading…</div>;
  if (error)   return <div className="text-red-600 py-12 text-center">{error}</div>;
  if (!job)    return null;

  return (
    <div className="max-w-5xl">
      {/* Back link */}
      <Link href="/" className="text-sm text-slate-500 hover:text-[#1a3c5e] mb-4 inline-block">
        ← Back to Dashboard
      </Link>

      {/* Header */}
      <div className="flex items-start justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">{job.file_number}</h1>
          <p className="text-sm text-slate-500 font-mono mt-1">{job.reference_id}</p>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge status={job.status} />
          {job.has_nfc && (
            <button
              onClick={() => downloadPdf(api.nfcUrl(job.id), `NFC_${job.matter_id}.pdf`)}
              className="bg-[#1a3c5e] text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-[#15304e]"
            >
              Download NFC PDF
            </button>
          )}
          {job.has_documents && (
            <button
              onClick={() => downloadPdf(api.documentsUrl(job.id), `DOCUMENTS_${job.matter_id}.pdf`)}
              className="bg-emerald-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-emerald-700"
            >
              Download Documents PDF
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Property info */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-bold text-slate-700 uppercase tracking-wide mb-3">Property</h2>
          <InfoRow label="Owner"    value={job.homeowner_name} />
          <InfoRow label="Address"  value={job.property_address} />
          <InfoRow label="County"   value={`${job.county} County, TX`} />
          <InfoRow label="Firm File #" value={job.matter_id} />
          <InfoRow label="Account"  value={job.account_id} />
        </div>

        {/* Job metadata */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-bold text-slate-700 uppercase tracking-wide mb-3">Job Info</h2>
          <InfoRow label="Status"     value={job.status.replace(/_/g, " ")} />
          <InfoRow label="Lien Type"  value={job.lien_type?.replace(/_/g, " ") ?? "—"} />
          <InfoRow label="Qualifying" value={job.is_qualifying_lien === null ? "—" : job.is_qualifying_lien ? "Yes" : "No"} />
          <InfoRow label="Attempts"   value={String(job.attempts)} />
          <InfoRow label="Queued"     value={job.queued_at ? new Date(job.queued_at).toLocaleString() : "—"} />
          <InfoRow label="Completed"  value={job.completed_at ? new Date(job.completed_at).toLocaleString() : "—"} />
          {job.last_error && (
            <div className="mt-3 p-3 bg-red-50 rounded-lg text-xs text-red-700 border border-red-200">
              <span className="font-semibold">Last error:</span> {job.last_error}
            </div>
          )}
        </div>
      </div>

      {/* Lienholders */}
      {lienholders.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden mb-6">
          <div className="px-5 py-4 border-b border-slate-200">
            <h2 className="font-bold text-slate-700">
              Lienholders
              <span className="ml-2 text-xs font-normal bg-slate-100 text-slate-500 px-2 py-0.5 rounded-full">
                {lienholders.length}
              </span>
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500 uppercase tracking-wide">
                <tr>
                  {["Lender","Lien Type","Amount","Recording Date","Instrument #","Flags","Applega"].map((h) => (
                    <th key={h} className="px-4 py-2 text-left whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {lienholders.map((lh) => (
                  <tr key={lh.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-medium">{lh.lender || lh.lienholder_name}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{lh.lien_type}</td>
                    <td className="px-4 py-3 text-xs">
                      {lh.loan_amount ? `$${lh.loan_amount.toLocaleString()}` : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{lh.recording_date || "—"}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">{lh.instrument_number || "—"}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        <FlagPill active={lh.send_letter} label="Letter" />
                        <FlagPill active={lh.primary}     label="Primary" />
                        <FlagPill active={lh.vestee}      label="Vestee" />
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {lh.applega_synced
                        ? <span className="text-green-600 font-medium">Synced</span>
                        : <span className="text-slate-400">Pending</span>
                      }
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* AI Extraction Results */}
      {lienResults.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200">
            <h2 className="font-bold text-slate-700">
              AI Extraction Results
              <span className="ml-2 text-xs font-normal bg-slate-100 text-slate-500 px-2 py-0.5 rounded-full">
                {lienResults.length} doc{lienResults.length > 1 ? "s" : ""}
              </span>
            </h2>
          </div>
          <div className="divide-y divide-slate-100">
            {lienResults.map((lr, i) => (
              <div key={lr.id} className="px-5 py-4">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-xs font-semibold text-slate-500 uppercase">
                    Doc {i + 1} — {lr.document_type}
                  </span>
                  <div className="flex items-center gap-3 text-xs text-slate-400">
                    <span>Confidence: <strong className={lr.confidence >= 0.8 ? "text-green-600" : "text-amber-500"}>{(lr.confidence * 100).toFixed(0)}%</strong></span>
                    <span>Tokens: {lr.input_tokens + lr.output_tokens}</span>
                    <span className="font-mono">{lr.model_used}</span>
                  </div>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
                  {[
                    ["Lien Type",   lr.lien_type],
                    ["Lender",      lr.lender],
                    ["Grantor",     lr.grantor],
                    ["Amount",      lr.loan_amount ? `$${lr.loan_amount.toLocaleString()}` : "—"],
                    ["Recording",   lr.recording_date],
                    ["Instrument #",lr.instrument_number ?? "—"],
                  ].map(([k, v]) => (
                    <div key={k}>
                      <p className="text-xs text-slate-400 mb-0.5">{k}</p>
                      <p className="text-slate-700 text-xs font-medium">{v || "—"}</p>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {lienholders.length === 0 && lienResults.length === 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-400 text-sm">
          No lien data yet — pipeline may still be processing.
        </div>
      )}
    </div>
  );
}
