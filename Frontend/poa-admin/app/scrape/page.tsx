"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

const COUNTIES = [
  "Atascosa","Bexar","Brewster","Collin","Comal","Dallas","Ellis",
  "Guadalupe","Harris","Hays","Kendall","Medina","Nueces",
  "San Patricio","Tarrant","Travis","Webb","Williamson",
];

type Field = {
  key: string;
  label: string;
  placeholder: string;
  required: boolean;
  type?: string;
};

const FIELDS: Field[] = [
  { key: "homeowner_name",        label: "Owner Name",        placeholder: "John Doe",                      required: true },
  { key: "property_address",      label: "Property Address",  placeholder: "123 Main St, City, TX 78000",   required: true },
  { key: "file_number",           label: "File Number",       placeholder: "GF 26.1234",                    required: true },
  { key: "matter_id",             label: "Matter ID",         placeholder: "POA-2026-12345",                required: true },
  { key: "account_id",            label: "Account ID",        placeholder: "ACC-001",                       required: true },
  { key: "responsible_user_email",label: "Notify Email",      placeholder: "user@example.com (optional)",   required: false, type: "email" },
];

export default function ScrapePage() {
  const router = useRouter();

  const [form, setForm] = useState<Record<string, string>>({
    homeowner_name: "",
    property_address: "",
    county: "",
    file_number: "",
    matter_id: "",
    account_id: "",
    responsible_user_email: "",
  });

  const [submitting, setSubmitting] = useState(false);
  const [error, setError]           = useState("");

  const set = (key: string, value: string) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    if (!form.county) {
      setError("Please select a county.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.scrape({
        homeowner_name:         form.homeowner_name,
        property_address:       form.property_address,
        county:                 form.county,
        file_number:            form.file_number,
        matter_id:              form.matter_id,
        account_id:             form.account_id,
        responsible_user_email: form.responsible_user_email || undefined,
      });
      router.push(`/jobs/${res.data.job_id}`);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to submit search.");
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-2xl">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-800">New Search</h1>
        <p className="text-sm text-slate-500 mt-1">
          Manually trigger a county record search. You will be redirected to the job detail page once queued.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-5">

        {/* County selector */}
        <div>
          <label className="block text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">
            County <span className="text-red-500">*</span>
          </label>
          <select
            required
            value={form.county}
            onChange={(e) => set("county", e.target.value)}
            className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]/30"
          >
            <option value="">Select county…</option>
            {COUNTIES.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>

        {/* Text fields */}
        {FIELDS.map(({ key, label, placeholder, required, type }) => (
          <div key={key}>
            <label className="block text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">
              {label} {required && <span className="text-red-500">*</span>}
            </label>
            <input
              type={type ?? "text"}
              required={required}
              value={form[key]}
              onChange={(e) => set(key, e.target.value)}
              placeholder={placeholder}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-800 placeholder-slate-300 focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]/30"
            />
          </div>
        ))}

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg px-4 py-3">
            {error}
          </div>
        )}

        <div className="flex items-center gap-3 pt-2">
          <button
            type="submit"
            disabled={submitting}
            className="bg-[#1a3c5e] text-white px-6 py-2.5 rounded-lg text-sm font-medium hover:bg-[#15304e] disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {submitting ? "Submitting…" : "Start Search"}
          </button>
          <button
            type="button"
            onClick={() => router.push("/")}
            className="text-sm text-slate-500 hover:text-slate-700"
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
