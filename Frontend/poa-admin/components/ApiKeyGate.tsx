"use client";
import { useState, useEffect } from "react";

export default function ApiKeyGate({ children }: { children: React.ReactNode }) {
  const [key, setKey]       = useState("");
  const [input, setInput]   = useState("");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    setKey(localStorage.getItem("poa_api_key") ?? "");
  }, []);

  const save = () => {
    localStorage.setItem("poa_api_key", input.trim());
    setKey(input.trim());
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
            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm mb-3 focus:outline-none focus:ring-2 focus:ring-[#1a3c5e]"
            placeholder="x-api-key"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && save()}
          />
          <button
            onClick={save}
            className="w-full bg-[#1a3c5e] text-white rounded-lg py-2 text-sm font-medium hover:bg-[#15304e] transition-colors"
          >
            Sign In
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
