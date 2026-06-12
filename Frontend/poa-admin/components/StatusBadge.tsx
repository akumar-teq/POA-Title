const COLORS: Record<string, string> = {
  QUEUED:          "bg-slate-100 text-slate-700",
  PROCESSING:      "bg-blue-100 text-blue-700",
  SCRAPING:        "bg-blue-100 text-blue-700",
  OCR_PROCESSING:  "bg-violet-100 text-violet-700",
  AI_ANALYSIS:     "bg-purple-100 text-purple-700",
  GENERATING_NFC:  "bg-yellow-100 text-yellow-700",
  WRITING_BACK:    "bg-orange-100 text-orange-700",
  COMPLETED:       "bg-green-100 text-green-700",
  FAILED:          "bg-red-100 text-red-700",
  RETRYING:        "bg-amber-100 text-amber-700",
};

export default function StatusBadge({ status }: { status: string }) {
  const cls = COLORS[status] ?? "bg-gray-100 text-gray-700";
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${cls}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}
