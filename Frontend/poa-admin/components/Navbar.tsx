"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getUser, clearAuth } from "@/lib/auth";

export default function Navbar() {
  const router = useRouter();
  const user   = getUser();

  const handleLogout = () => {
    clearAuth();
    router.push("/login");
  };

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
        <Link href="/"         className="hover:text-white transition-colors">Dashboard</Link>
        <Link href="/scrape"   className="hover:text-white transition-colors">New Search</Link>
        <Link href="/scrapers" className="hover:text-white transition-colors">Scrapers</Link>
        <Link href="/billing"  className="hover:text-white transition-colors">Billing</Link>
        <Link href="/audit"    className="hover:text-white transition-colors">Audit Log</Link>
        <a
          href="http://localhost:8000/api/docs"
          target="_blank"
          rel="noopener noreferrer"
          className="hover:text-white transition-colors"
        >
          API Docs
        </a>

        {user && (
          <div className="flex items-center gap-3 border-l border-white/20 pl-5 ml-1">
            <div className="text-right">
              <p className="text-white text-xs font-medium leading-none">{user.name}</p>
              <p className="text-white/50 text-xs leading-none mt-0.5">{user.role}</p>
            </div>
            <button
              onClick={handleLogout}
              className="bg-white/10 hover:bg-white/20 text-white text-xs px-3 py-1.5 rounded-md transition-colors"
            >
              Sign out
            </button>
          </div>
        )}
      </div>
    </nav>
  );
}
