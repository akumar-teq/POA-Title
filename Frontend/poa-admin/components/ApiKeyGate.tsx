"use client";
import { useState, useEffect } from "react";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function validateKey(apiKey: string): Promise<{ ok: boolean; error: string }> {
  try {
    const res = await fetch(`${BASE}/api/v1/admin/stats`, {
      headers: { "x-api-key": apiKey },
    });
    if (res.ok) return { ok: true, error: "" };
    if (res.status === 401 || res.status === 403)
      return { ok: false, error: "Invalid API key — please check and try again." };
    return { ok: false, error: `Server error (${res.status}) — try again.` };
  } catch {
    return { ok: false, error: "Cannot reach backend at " + BASE + " — is the server running?" };
  }
}

export default function ApiKeyGate({ children }: { children: React.ReactNode }) {
  const [key, setKey]         = useState("");
  const [input, setInput]     = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState("");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    setKey(localStorage.getItem("poa_api_key") ?? "");
  }, []);

  const signIn = async () => {
    const trimmed = input.trim();
    if (!trimmed) return;
    setLoading(true);
    setError("");
    const result = await validateKey(trimmed);
    setLoading(false);
    if (result.ok) {
      localStorage.setItem("poa_api_key", trimmed);
      setKey(trimmed);
    } else {
      setError(result.error);
    }
  };

  if (!mounted) return null;

  if (!key) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="bg-white rounded-2xl shadow-lg p-8 w-full max-w-md">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 rounded-lg bg-[#1a3c5e] flex items-center justify-center">
              <span className="text-white font-bold text-sm">PT</span>
            </div>
            <div>
              <h1 className="text-lg font-bold text-slate-800">POA Title</h1>
              <p className="text-xs text-slate-500">Admin Dashboard</p>
            </div>
          </div>
          <p className="text-sm text-slate-600 mb-4">
            Enter your tenant API key to access the dashboard.
          </p>
          <input
            type="password"
            className={`w-full border rounded-lg px-3 py-2 text-sm mb-2 focus:outline-none focus:ring-2 focus:ring-[#1a3c5e] ${
              error ? "border-red-400" : "border-slate-300"
            }`}
            placeholder="x-api-key"
            value={input}
            onChange={(e) => { setInput(e.target.value); setError(""); }}
            onKeyDown={(e) => e.key === "Enter" && signIn()}
            disabled={loading}
          />
          {error && (
            <p className="text-xs text-red-600 mb-3">{error}</p>
          )}
          <button
            onClick={signIn}
            disabled={loading || !input.trim()}
            className="w-full bg-[#1a3c5e] text-white rounded-lg py-2 text-sm font-medium hover:bg-[#15304e] transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loading ? "Verifying…" : "Sign In"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <>
      {children}
      <button
        onClick={() => { localStorage.removeItem("poa_api_key"); setKey(""); }}
        className="fixed bottom-4 right-4 text-xs text-slate-400 hover:text-slate-600"
      >
        Sign out
      </button>
    </>
  );
}
