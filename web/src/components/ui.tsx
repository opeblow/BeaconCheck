import Link from "next/link";
import { API, authHeaders } from "@/lib/api";

export function StatusLine({ children, kind = "" }: { children: React.ReactNode; kind?: string }) {
  return <div className={`status-line ${kind}`} role="status"><span className="status-dot" aria-hidden="true" />{children}</div>;
}

export function FindingCard({ title, children, kind = "" }: { title: string; children: React.ReactNode; kind?: string }) {
  return <article className={`finding-card ${kind}`}><strong>{title}</strong><p className="small" style={{ margin: ".25rem 0 0" }}>{children}</p></article>;
}

export function ExportBar({ jobId, onReport }: { jobId: string; onReport: () => void }) {
  async function download(path: string, filename: string, label: string) {
    const response = await fetch(`${API}${path}`, { headers: authHeaders() });
    if (!response.ok) { window.alert(`${label} failed. Please retry.`); return; }
    const blob = await response.blob();
    const href = URL.createObjectURL(blob);
    const anchor = document.createElement("a"); anchor.href = href; anchor.download = filename; anchor.click(); URL.revokeObjectURL(href);
  }
  return <div className="export-bar" aria-label="Export options"><button onClick={() => void download(`/jobs/${jobId}/export.csv`, `beaconcheck-${jobId}.csv`, "CSV export")}>Download coordinates CSV</button><button onClick={onReport}>Download PDF report</button><button onClick={() => void download(`/jobs/${jobId}/computation.pdf`, `beaconcheck-${jobId}-computation.pdf`, "Computation sheet")}>Download computation sheet</button><Link href={`/review/${jobId}`}>Back to review</Link></div>;
}

export function StatePanel({ state, error, retry, children }: { state: string; error?: string; retry?: () => void; children?: React.ReactNode }) {
  if (state === "loading") return <section className="panel" aria-label="Loading state"><div className="eyebrow">Loading</div><div className="skeleton short" /><div className="skeleton wide" /><div className="skeleton wide" /></section>;
  if (state === "error") return <section className="error-box" role="alert"><strong>Something needs attention</strong><p>{error ?? "We could not load this screen. Check your connection and retry."}</p><button onClick={retry}>Try again</button></section>;
  if (state === "empty") return <section className="empty-state"><h2>Nothing here yet</h2><p className="muted">Start with a survey page or create your first saved job.</p>{children}</section>;
  return null;
}

export function PageHeading({ eyebrow, title, detail }: { eyebrow: string; title: string; detail: string }) {
  return <div className="page-head"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p className="muted">{detail}</p></div></div>;
}
