import Link from "next/link";

export default function Navbar() {
  return (
    <nav className="bg-[#1a3c5e] text-white px-6 py-3 flex items-center justify-between">
      <Link href="/" className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-md bg-white/20 flex items-center justify-center">
          <span className="font-bold text-sm">PT</span>
        </div>
        <span className="font-semibold tracking-wide">POA Title</span>
        <span className="text-white/50 text-sm">Admin</span>
      </Link>
      <div className="flex items-center gap-6 text-sm text-white/80">
        <Link href="/" className="hover:text-white transition-colors">Dashboard</Link>
        <Link href="/scrapers" className="hover:text-white transition-colors">Scrapers</Link>
        <Link href="/billing" className="hover:text-white transition-colors">Billing</Link>
        <Link href="/audit" className="hover:text-white transition-colors">Audit Log</Link>
        <a
          href="http://localhost:8000/api/docs"
          target="_blank"
          rel="noopener noreferrer"
          className="hover:text-white transition-colors"
        >
          API Docs
        </a>
      </div>
    </nav>
  );
}
