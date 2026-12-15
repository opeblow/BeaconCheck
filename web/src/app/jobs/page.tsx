"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, screenState } from "@/lib/api";
import { PageHeading, StatePanel } from "@/components/ui";

type Job = { id: string; mode: string; status: string; tolerance: number; tolerance_source: string; created_at: string; error?: string };

export default function JobsPage() {
  const [state, setState] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function load() {
    setBusy(true); setError("");
    try { setJobs((await api<{ jobs: Job[] }>(`/jobs?q=${encodeURIComponent(query)}`)).jobs); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load jobs."); }
    finally { setBusy(false); }
  }
  useEffect(() => { setState(screenState()); if (localStorage.getItem("traverse_session")) void load(); }, []);
  async function remove(id: string) {
    if (!window.confirm("Delete this job, its scan, and every derived value? This cannot be undone.")) return;
    try { await api(`/jobs/${id}`, { method: "DELETE" }); setJobs((prev) => prev.filter((job) => job.id !== id)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "The job could not be deleted."); }
  }
  const sample: Job[] = [{ id: "6a1ce04c-649a-44b8-b186-3f1d991bd577", mode: "surveyor", status: "computed", tolerance: 5000, tolerance_source: "PRD Section 6", created_at: "Today" }, { id: "019bad32-9246-49cc-87bb-fd0a9a632113", mode: "verify", status: "review", tolerance: 5000, tolerance_source: "PRD Section 6", created_at: "Yesterday" }];
  return <>
    <PageHeading eyebrow="Saved work" title="Jobs" detail="Search, reopen, or remove a saved traverse and its private scan." />
    {state === "loading" && <StatePanel state="loading" />}
    {(state === "error" || error) && <StatePanel state="error" error={error || "The job service could not be reached."} retry={() => void load()} />}
    {state !== "loading" && state !== "error" && <section className="panel">
      <form className="actions" onSubmit={(e) => { e.preventDefault(); void load(); }}><label className="field-label" style={{ flex: 1 }}>Search jobs<input type="search" placeholder="Job ID or status" value={query} onChange={(e) => setQuery(e.target.value)} /></label><button disabled={busy}>{busy ? "Searching…" : "Search"}</button></form>
      {jobs.length === 0 && state !== "full" ? <div className="empty-state" style={{ marginTop: "1rem" }}><h2>No saved jobs</h2><p className="muted">Jobs you create will be listed here. Search by status or job ID.</p><Link href="/">Create a job</Link></div> : <div style={{ marginTop: "1rem" }}>{(state === "full" ? sample : jobs).map((job) => <div className="job-row" key={job.id}><div><div className="job-id">{job.id}</div><div className="small muted">{job.created_at} · 1:{job.tolerance} · {job.tolerance_source}</div></div><span>{job.mode}</span><span className="badge job-status">{job.status}</span><div className="actions job-action"><Link href={job.status === "computed" ? `/result/${job.id}` : `/review/${job.id}`}>Open</Link>{state !== "full" && <button onClick={() => void remove(job.id)}>Delete</button>}</div></div>)}</div>}
    </section>}
  </>;
}
