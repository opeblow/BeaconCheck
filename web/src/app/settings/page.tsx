"use client";

import { useEffect, useState } from "react";
import { api, screenState } from "@/lib/api";
import { PageHeading, StatePanel, StatusLine } from "@/components/ui";

export default function SettingsPage() {
  const [state, setState] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    setState(screenState());
    if (localStorage.getItem("traverse_session")) void api<{ email: string }>("/auth/me").then((user) => setEmail(user.email)).catch(() => setError("Sign in again to manage account data."));
  }, []);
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
      <section className="panel"><div className="eyebrow">Tolerance preset</div><h2>Default traverse tolerance</h2><div className="settings-row"><strong>Configured default</strong><span className="mono">1:5000</span></div><div className="tolerance-source"><strong>Source</strong><p className="small" style={{ margin: ".35rem 0 0" }}>PRD Section 6 configurable default. It is not a legal-compliance claim. Every report records the configured tolerance and its source.</p></div><div className="settings-row"><strong>Unconfirmed candidate</strong><span className="mono">1:3000 · Kogi State, Nigeria</span></div><p className="small muted">Survey Law (Chapter S-17; KGSL No. 1 of 1991; Cap R10), Survey Regulations, Part II, Regulation 3. Candidate only; not enabled by default. <a href="https://ingranigeria.org/wp-content/uploads/filr/1209/SURVEY%20LAW.pdf#page=16">Source PDF, page 16</a>.</p><label className="field-label">Units<select aria-label="Units"><option>Metres</option></select></label><button style={{ marginTop: ".75rem" }} onClick={() => { localStorage.setItem("tolerance", "5000"); setSaved(true); }}>Save defaults</button>{saved && <StatusLine kind="pass">Default saved for this device.</StatusLine>}</section>
      <section className="panel"><div className="eyebrow">Data control</div><h2>Delete account and data</h2><p className="muted">This removes saved jobs, uploaded images, reports, and derived values.</p><button onClick={() => void deleteAccount()}>Delete account and all data</button></section>
    </div>}
  </>;
}
