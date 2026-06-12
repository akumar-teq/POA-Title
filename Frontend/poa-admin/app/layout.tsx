import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import Navbar from "@/components/Navbar";
import ApiKeyGate from "@/components/ApiKeyGate";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "POA Title — Admin",
  description: "POA Title automated lien search admin dashboard",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full">
      <body className={`${inter.className} min-h-full bg-slate-50 text-slate-800`}>
        <ApiKeyGate>
          <Navbar />
          <main className="max-w-7xl mx-auto px-4 sm:px-6 py-8">
            {children}
          </main>
        </ApiKeyGate>
      </body>
    </html>
  );
}
