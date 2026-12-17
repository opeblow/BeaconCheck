"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { API, api, authHeaders, screenState } from "@/lib/api";
import { PageHeading, StatePanel, StatusLine } from "@/components/ui";

type Job = { id: string; status: string; mode: string; created_at: string; tolerance: number };

export default function HomePage() {
  const router = useRouter();
  const [state, setState] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authMode, setAuthMode] = useState<"register" | "login">("register");
  const [signedIn, setSignedIn] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState("surveyor");
  const [statedArea, setStatedArea] = useState("");
  const [epsg, setEpsg] = useState("");
  const [startEasting, setStartEasting] = useState("");
  const [startNorthing, setStartNorthing] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [tolerance, setTolerance] = useState(5000);
  const [toleranceSource, setToleranceSource] = useState("PRD Section 6 configurable default; not a legal-compliance claim");
  const input = useRef<HTMLInputElement>(null);

  async function loadJobs() {
    if (!localStorage.getItem("traverse_session")) return;
    try {
      const data = await api<{ jobs: Job[] }>("/jobs");
      setJobs(data.jobs.slice(0, 5));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load recent jobs."); }
  }
  useEffect(() => {
    setState(screenState());
    setSignedIn(Boolean(localStorage.getItem("traverse_session")));
    const savedTolerance = Number(localStorage.getItem("tolerance"));
    if (Number.isInteger(savedTolerance) && savedTolerance >= 100 && savedTolerance <= 100000) setTolerance(savedTolerance);
    const savedSource = localStorage.getItem("tolerance_source");
    if (savedSource) setToleranceSource(savedSource);
    void loadJobs();
  }, []);

  async function submitAuth(event: React.FormEvent) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      const result = await api<{ token: string }>(`/auth/${authMode === "register" ? "register" : "login"}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }),
      });
      localStorage.setItem("traverse_session", result.token);
      window.dispatchEvent(new Event("traverse-auth"));
      setSignedIn(true); await loadJobs();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not authenticate."); }
    finally { setBusy(false); }
  }

  async function startJob(event: React.FormEvent) {
    event.preventDefault();
    setError(""); setMessage("");
    if (!file) { setError("Choose a scan image before continuing."); return; }
    if (!signedIn) { setError("Sign in or create an account before uploading a private job."); return; }
    setBusy(true); setMessage("Creating a private job…");
    try {
      const verification = mode === "verify" ? {
        stated_area_m2: statedArea ? Number(statedArea) : null,
        coordinate_system_epsg: epsg ? Number(epsg) : null,
        start_easting_m: startEasting ? Number(startEasting) : null,
        start_northing_m: startNorthing ? Number(startNorthing) : null,
      } : {};
      const job = await api<{ id: string; upload_url: string; upload_token: string }>("/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode, tolerance, tolerance_source: toleranceSource, ...verification }) });
      const upload = await fetch(`${API}${job.upload_url}`, { method: "PUT", body: file, headers: { ...authHeaders(), "X-Upload-Token": job.upload_token, "Content-Type": file.type || "image/png", "X-Filename": file.name } });
      if (!upload.ok) { const body = await upload.json().catch(() => ({})); throw new Error(body.detail ?? `Upload failed (${upload.status}).`); }
      setMessage("Reading the page and checking agreement…");
      const extraction = await fetch(`${API}/jobs/${job.id}/extract`, { method: "POST", headers: authHeaders() });
      if (!extraction.ok) { const body = await extraction.json().catch(() => ({})); throw new Error(body.detail ?? `Extraction failed (${extraction.status}).`); }
      const events = await extraction.text();
      if (events.includes("event: error")) {
        const block = events.split("event: error").pop() ?? "";
        const detail = block.split("data:")[1]?.trim() ?? "Extraction failed. No values were accepted.";
        throw new Error(JSON.parse(detail).message ?? "Extraction failed. No values were accepted.");
      }
      router.push(`/review/${job.id}`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "The job could not be started."); setMessage(""); }
    finally { setBusy(false); }
  }

  const full = state === "full";
  if (state === "loading") return <><PageHeading eyebrow="Survey computation" title="Your field book, checked." detail="Read, review, then compute with a deterministic traverse engine."/><StatePanel state="loading"/></>;
  return (
    <>
      <PageHeading eyebrow="Survey computation · Nigeria" title="Your field book, checked." detail="Read every value against its source. Compute only after you confirm the traverse." />
      {state === "error" && <StatePanel state="error" error="The BeaconCheck API is not responding. Your scan has not been uploaded." retry={() => location.reload()} />}
      {error && <div className="error-box" role="alert">{error}</div>}
      <div className="grid-2">
        <form className="stack" onSubmit={startJob}>
          <section className="panel">
            <div className="panel-title"><div><div className="eyebrow">01 · Choose a mode</div><h2>What are you checking?</h2></div></div>
            <div className="segmented" role="group" aria-label="Job mode">
              <button type="button" aria-pressed={mode === "surveyor"} onClick={() => setMode("surveyor")}>Surveyor</button>
              <button type="button" aria-pressed={mode === "verify"} onClick={() => setMode("verify")}>Verify</button>
            </div>
            <p className="small muted" style={{ marginTop: ".75rem", marginBottom: 0 }}>{mode === "surveyor" ? "Closure, adjusted coordinates and possible booking slips." : "Independent checks and a report checklist for charting."}</p>
            {mode === "verify" && <div className="stack" style={{ marginTop: ".8rem"}}>
              <label className="field-label">Stated parcel area (m²)<input inputMode="decimal" type="number" min="0" step="any" value={statedArea} onChange={(event) => setStatedArea(event.target.value)} /></label>
              <label className="field-label">Coordinate system EPSG code<input inputMode="numeric" type="number" min="1" step="1" placeholder="Optional" value={epsg} onChange={(event) => setEpsg(event.target.value)} /></label>
              <label className="field-label">Start easting (m)<input inputMode="decimal" type="number" step="any" placeholder="Optional" value={startEasting} onChange={(event) => setStartEasting(event.target.value)} /></label>
              <label className="field-label">Start northing (m)<input inputMode="decimal" type="number" step="any" placeholder="Optional" value={startNorthing} onChange={(event) => setStartNorthing(event.target.value)} /></label>
              <p className="small muted">Coordinate plausibility can only be checked when EPSG and both start coordinates are supplied.</p>
            </div>}
          </section>
          <section className="panel">
            <div className="eyebrow">02 · Add a page</div><h2>Photograph or choose a scan</h2>
            <div className={`dropzone ${dragging ? "dragging" : ""}`} onDragOver={(e) => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={(e) => { e.preventDefault(); setDragging(false); setFile(e.dataTransfer.files[0] ?? null); }}>
              <p><strong>Drop a scan image here</strong></p><p className="muted small">PNG, JPEG, TIFF, or BMP · up to 20 MiB</p>
              <label className="field-label" style={{ textAlign: "left" }}>Choose scan image<input ref={input} type="file" accept="image/png,image/jpeg,image/tiff,image/bmp" capture="environment" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
              {file && <StatusLine kind="pass">Selected: {file.name} · {(file.size / 1024).toFixed(0)} KB</StatusLine>}
            </div>
            {message && <StatusLine>{message}</StatusLine>}
            <div className="actions" style={{ marginTop: "1rem" }}><button className="primary" disabled={busy || !file}>{busy ? "Working…" : "Upload and read page"}</button><span className="small muted">Your image stays private to this account.</span></div>
          </section>
        </form>
        <div className="stack">
          {!signedIn && !full && <section className="panel">
            <div className="eyebrow">Private workspace</div><h2>{authMode === "register" ? "Create your account" : "Welcome back"}</h2>
            <form className="stack" onSubmit={submitAuth}>
              <label className="field-label">Email address<input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              <label className="field-label">Password<input type="password" autoComplete={authMode === "register" ? "new-password" : "current-password"} minLength={12} required value={password} onChange={(e) => setPassword(e.target.value)} /><span className="small muted">At least 12 characters.</span></label>
              <button className="primary" disabled={busy}>{busy ? "Please wait…" : authMode === "register" ? "Create account" : "Sign in"}</button>
            </form>
            <button type="button" style={{ marginTop: ".7rem" }} onClick={() => setAuthMode(authMode === "register" ? "login" : "register")}>{authMode === "register" ? "I already have an account" : "Create an account"}</button>
          </section>}
          {(signedIn || full) && <section className="panel">
            <div className="panel-title"><div><div className="eyebrow">Recent work</div><h2>Your jobs</h2></div><Link href="/jobs">View all</Link></div>
            {jobs.length === 0 && !full ? <div className="empty-state"><p>No saved jobs yet.</p><p className="small muted">Your completed and in-progress work will appear here.</p></div> : <div>{(full ? [{ id: "e14c8f10-3b5f-4f73-9851-8d7e19e2e41a", status: "review", mode: "surveyor", created_at: "Today", tolerance: 5000 }] : jobs).map((job) => <div className="job-row" key={job.id}><span className="job-id">{job.id.slice(0, 12)}…</span><span>{job.mode}</span><span className="badge">{job.status}</span><Link className="job-action" href={job.status === "computed" ? `/result/${job.id}` : `/review/${job.id}`}>Open</Link></div>)}</div>}
          </section>}
          <section className="panel"><div className="eyebrow">Configured tolerance</div><div className="metric-value">1:{tolerance}</div><p className="small muted" style={{ marginBottom: 0 }}>{toleranceSource}</p></section>
        </div>
      </div>
    </>
  );
}
