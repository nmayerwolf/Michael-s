"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useView } from "./ViewProvider";

const NAV = [
  { href: "/", label: "Overview", match: (p: string) => p === "/" },
  { href: "/agriculture", label: "Agriculture", match: (p: string) => p === "/agriculture" },
  { href: "/energy", label: "Energy", match: (p: string) => p === "/energy" },
  { href: "/metals", label: "Metals", match: (p: string) => p === "/metals" },
  { href: "/track-record", label: "Track record", match: (p: string) => p === "/track-record" },
];

export function Header() {
  const path = usePathname() ?? "/";
  const { mode, setMode } = useView();
  return (
    <header className="header">
      <div className="wrap">
        <Link href="/" className="brand">
          <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
            <rect width="28" height="28" rx="7" fill="#1F6B4F" />
            <path d="M6 19l5-6 4 3 7-9" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          Commodity Intelligence
        </Link>
        <nav className="nav" aria-label="Main">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={n.match(path) ? "page" : undefined}>
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="toggle" role="group" aria-label="View">
          <button type="button" aria-pressed={mode === "simple"} onClick={() => setMode("simple")}>
            Simple
          </button>
          <button type="button" aria-pressed={mode === "pro"} onClick={() => setMode("pro")}>
            Professional
          </button>
        </div>
      </div>
    </header>
  );
}
