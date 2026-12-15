"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { API, token } from "@/lib/api";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [fixture, setFixture] = useState(false);
  const [email, setEmail] = useState("");
  useEffect(() => {
    fetch(`${API}/health`).then((r) => r.json()).then((health) => setFixture(Boolean(health.development_fixture_active))).catch(() => setFixture(false));
    const session = token();
    if (session) fetch(`${API}/auth/me`, { headers: { Authorization: `Bearer ${session}` } }).then((r) => r.ok ? r.json() : null).then((user) => setEmail(user?.email ?? "")).catch(() => setEmail(""));
    const refreshAuth = () => {
      const current = token();
      if (!current) { setEmail(""); return; }
      fetch(`${API}/auth/me`, { headers: { Authorization: `Bearer ${current}` } }).then((r) => r.ok ? r.json() : null).then((user) => setEmail(user?.email ?? "")).catch(() => setEmail(""));
    };
    window.addEventListener("traverse-auth", refreshAuth);
    return () => window.removeEventListener("traverse-auth", refreshAuth);
  }, []);
  const links = [["Home", "/"], ["Jobs", "/jobs"], ["Settings", "/settings"]];
  return (
    <div className="shell">
      {fixture && <div className="fixture-banner" role="status">Development fixture: not a real model result</div>}
      <header className="topbar">
        <div className="topbar-inner">
          <Link className="brand" href="/"><span className="brand-mark" aria-hidden="true">▰</span>Traverse</Link>
          <nav className="nav" aria-label="Main navigation">
            {links.map(([label, href]) => <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}>{label}</Link>)}
          </nav>
          {email && <><span className="user-label">{email}</span><button className="sign-out" onClick={() => { localStorage.removeItem("traverse_session"); setEmail(""); window.dispatchEvent(new Event("traverse-auth")); }}>Sign out</button></>}
        </div>
      </header>
      <main className="main">{children}<footer className="footer-note">Computed values come from the deterministic traverse engine. Reports identify the tolerance and its source. This tool cannot confirm registration, ownership, overlaps, or authenticity.</footer></main>
    </div>
  );
}
