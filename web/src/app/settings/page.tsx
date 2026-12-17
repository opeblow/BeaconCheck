"use client";

import { useEffect, useState } from "react";
import { api, screenState } from "@/lib/api";
import { PageHeading, StatePanel, StatusLine } from "@/components/ui";

export default function SettingsPage() {
  const [state, setState] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [tolerance, setTolerance] = useState("5000");
  const [toleranceSource, setToleranceSource] = useState("PRD Section 6 configurable default; not a legal-compliance claim");
  useEffect(() => {
    setState(screenState());
    const storedTolerance = localStorage.getItem("tolerance");
    const storedSource = localStorage.getItem("tolerance_source");
    if (storedTolerance) setTolerance(storedTolerance);
    if (storedSource) setToleranceSource(storedSource);
    if (localStorage.getItem("traverse_session")) void api<{ email: string }>("/auth/me").then((user) => setEmail(user.email)).catch(() => setError("Sign in again to manage account data."));
  }, []);
  function applyPreset(preset: string) {
    setSaved(false);
    if (preset === "3000") {
      setTolerance("3000");
      setToleranceSource("Kogi State Survey Law (KGSL No. 1 of 1991, Reg. 3) unconfirmed candidate");
    } else {
      setTolerance("5000");
      setToleranceSource("PRD Section 6 configurable default; not a legal-compliance claim");
    }
  }
  function saveDefaults() {
    const parsed = Number(tolerance);
    if (!Number.isInteger(parsed) || parsed < 100 || parsed > 100000) {
      setError("Tolerance denominator must be an integer between 100 and 100,000.");
      return;
    }
    setError("");
    localStorage.setItem("tolerance", String(parsed));
    localStorage.setItem("tolerance_source", toleranceSource.trim() || "source not supplied");
    setSaved(true);
  }
  async function deleteAccount() {
    if (!window.confirm("Delete your account, every job, every scan, and all derived data? This cannot be undone.")) return;
    try { await api("/account", { method: "DELETE" }); localStorage.removeItem("traverse_session"); location.assign("/"); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "The account could not be deleted."); }
  }
  return <>
    <PageHeading eyebrow="Account and defaults" title="Settings" detail="See which sources and limits are attached to every computation." />
    {state === "loading" && <StatePanel state="loading" />}
    {(state === "error" || error) && <StatePanel state="error" error={error || "Settings could not be loaded."} retry={() => location.reload()} />}
    {state === "empty" && <div className="empty-state"><h2>Account not signed in</h2><p>Sign in to manage saved jobs and delete account data. Your local tolerance preference remains available.</p></div>}
    {state !== "loading" && state !== "error" && <div className="stack">
      <section className="panel"><div className="eyebrow">Account</div><div className="settings-row"><strong>Email</strong><span>{state === "full" ? "surveyor@example.test" : email || "Not signed in"}</span></div><div className="settings-row"><strong>Authentication</strong><span>Argon2 password hash · signed session token · login rate limit</span></div></section>
      <section className="panel"><div className="eyebrow">Tolerance preset</div><h2>Default traverse tolerance</h2><div className="settings-row"><strong>Configured default</strong><span className="mono">1:{tolerance}</span></div><div className="tolerance-source"><strong>Source</strong><p className="small" style={{ margin: ".35rem 0 0" }}>{toleranceSource}</p></div><div className="actions" style={{ marginTop: ".75rem" }}><button type="button" onClick={() => applyPreset("5000")}>Use default 1:5000</button><button type="button" onClick={() => applyPreset("3000")}>Use Kogi candidate 1:3000</button></div><label className="field-label" style={{ marginTop: ".75rem" }}>Tolerance denominator (1:N)<input type="number" min={100} max={100000} step={1} value={tolerance} onChange={(e) => { setTolerance(e.target.value); setSaved(false); }} /></label><label className="field-label">Tolerance source<input type="text" value={toleranceSource} onChange={(e) => { setToleranceSource(e.target.value); setSaved(false); }} /></label><p className="small muted">Unconfirmed candidate: 1:3000 · Kogi State Survey Law (Chapter S-17; KGSL No. 1 of 1991; Cap R10), Survey Regulations, Part II, Regulation 3. Candidate only; not enabled by default. <a href="https://ingranigeria.org/wp-content/uploads/filr/1209/SURVEY%20LAW.pdf#page=16">Source PDF, page 16</a>.</p><label className="field-label">Units<select aria-label="Units"><option>Metres</option></select></label><button style={{ marginTop: ".75rem" }} onClick={saveDefaults}>Save defaults</button>{saved && <StatusLine kind="pass">Default saved for this device.</StatusLine>}</section>
      <section className="panel"><div className="eyebrow">Data control</div><h2>Delete account and data</h2><p className="muted">This removes saved jobs, uploaded images, reports, and derived values.</p><button onClick={() => void deleteAccount()}>Delete account and all data</button></section>
    </div>}
  </>;
}
