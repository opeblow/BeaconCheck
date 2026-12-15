"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { API, api, authHeaders, screenState } from "@/lib/api";
import { PageHeading, StatePanel, StatusLine } from "@/components/ui";

type Field = { id: string; path: string; consensus_value: string | number | null; uncertain: number; bbox: number[] | null; confirmed_by_user: number };
type JobData = { job: { status: string; tolerance: number; tolerance_source: string }; fields: Field[]; legs: unknown[]; result: unknown };

const demoFields: Field[] = Array.from({ length: 8 }, (_, i) => ({
  id: `demo-${i}`, path: `legs.${Math.floor(i / 2)}.${i % 2 ? "distance_m" : "bearing_dms"}`,
  consensus_value: i % 2 ? 100 : ["0d00'00\"", "90d00'00\"", "180d00'00\"", "270d00'00\""][Math.floor(i / 2)],
  uncertain: i === 3 ? 1 : 0, bbox: [24 + (i % 2) * 150, 52 + Math.floor(i / 2) * 32, 90, 22], confirmed_by_user: 0,
}));

export default function ReviewPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const jobId = params.id;
  const [state, setState] = useState("loading");
  const [data, setData] = useState<JobData | null>(null);
  const [fields, setFields] = useState<Field[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [image, setImage] = useState("");
  const [imageSize, setImageSize] = useState<[number, number]>([1, 1]);
  const [active, setActive] = useState("");
  const [view, setView] = useState("scan");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const demo = state === "full";
  async function load() {
    setState("loading"); setError("");
    try {
      const result = await api<JobData>(`/jobs/${jobId}`);
      setData(result); setFields(result.fields);
      setValues(Object.fromEntries(result.fields.map((f) => [f.id, String(f.consensus_value ?? "")])))
      const response = await fetch(`${API}/jobs/${jobId}/image`, { headers: authHeaders() });
      if (response.ok) setImage(URL.createObjectURL(await response.blob()));
      setState("full");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load this review."); setState("error"); }
  }
  useEffect(() => {
    const requested = screenState();
    if (requested === "full") { setFields(demoFields); setValues(Object.fromEntries(demoFields.map((f) => [f.id, String(f.consensus_value)]))); setState("full"); return; }
    if (requested === "empty") { setState("empty"); return; }
    if (requested === "error") { setState("error"); setError("The job could not be opened. Check its saved status and try again."); return; }
    if (requested === "loading") { setState("loading"); return; }
    void load();
  }, [jobId]);
  useEffect(() => () => { if (image) URL.revokeObjectURL(image); }, [image]);

  const ordered = useMemo(() => [...fields].sort((a, b) => Number(b.uncertain) - Number(a.uncertain) || a.path.localeCompare(b.path)), [fields]);
  const hasUncertain = ordered.some((field) => Boolean(field.uncertain));
  const allConfirmed = ordered.length > 0 && ordered.every((field) => Boolean(field.confirmed_by_user));
  function updateValue(id: string, value: string) { setValues((previous) => ({ ...previous, [id]: value })); }
  async function confirmField(field: Field) {
    setBusy(true); setError("");
    const current = values[field.id];
    const numeric = field.path.endsWith("distance_m");
    try {
      await api(`/jobs/${jobId}/fields/${field.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ value: numeric ? Number(current) : current, confirm: true }) });
      setFields((previous) => previous.map((item) => item.id === field.id ? { ...item, consensus_value: numeric ? Number(current) : current, uncertain: 0, confirmed_by_user: 1 } : item));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "This value could not be saved."); }
    finally { setBusy(false); }
  }
  async function confirmAll() {
    setBusy(true); setError("");
    try { for (const field of ordered) await api(`/jobs/${jobId}/fields/${field.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ value: field.path.endsWith("distance_m") ? Number(values[field.id]) : values[field.id], confirm: true }) }); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Some values could not be saved."); }
    finally { setBusy(false); }
  }
  async function compute() {
    setBusy(true); setError("");
    try { await api(`/jobs/${jobId}/compute`, { method: "POST" }); router.push(`/result/${jobId}`); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "The confirmed traverse could not be computed."); }
    finally { setBusy(false); }
  }

  return <>
    <PageHeading eyebrow="Review · source remains beside the values" title="Check each reading." detail="Select a cell to locate it on the scan. Uncertain cells are listed first and need your review." />
    {state === "loading" && <StatePanel state="loading" />}
    {state === "empty" && <StatePanel state="empty"><Link href="/">Choose a survey page</Link></StatePanel>}
    {state === "error" && <StatePanel state="error" error={error} retry={() => void load()} />}
    {state === "full" && <>
      {error && <div className="error-box" role="alert">{error}</div>}
      <StatusLine>{demo ? "Review fixture · values shown for layout review only." : `Job ${jobId} · tolerance 1:${data?.job.tolerance ?? 5000} · ${data?.job.tolerance_source ?? "PRD Section 6"}`}</StatusLine>
      <div className="mobile-tabs segmented" role="group" aria-label="Review view"><button aria-pressed={view === "scan"} onClick={() => setView("scan")}>Scan</button><button aria-pressed={view === "table"} onClick={() => setView("table")}>Table</button></div>
      <div className="review-layout" data-view={view}>
        <section className="panel viewer-panel"><div className="panel-title"><div><div className="eyebrow">Original scan · bounding boxes map to source</div><h2>Source page</h2></div><span className="badge">{fields.length} values located</span></div>
          <div className="viewer" aria-label="Scan with extracted value overlays">
            {image && <img src={image} alt="Uploaded survey field book scan" onLoad={(event) => setImageSize([event.currentTarget.naturalWidth, event.currentTarget.naturalHeight])} />}
            {!image && <div className="scan-placeholder" aria-label="Development review page illustration"><strong>FIELD BOOK</strong><span>BEARING / DISTANCE · PAGE 04</span><hr />{Array.from({ length: 7 }, (_, i) => <div className="scan-placeholder-row" key={i}><span>{i + 1}</span><span>0{i}° 00′ 00″</span><span>100.00 m</span></div>)}</div>}
            {fields.map((field) => field.bbox && <button key={field.id} className={`overlay-box ${active === field.id ? "active" : ""}`} aria-label={`Source region for ${field.path}`} onClick={() => setActive(field.id)} style={{ left: `${field.bbox[0] / imageSize[0] * 100}%`, top: `${field.bbox[1] / imageSize[1] * 100}%`, width: `${field.bbox[2] / imageSize[0] * 100}%`, height: `${field.bbox[3] / imageSize[1] * 100}%` }}><span>{field.path.endsWith("bearing_dms") ? "BRG" : "DIST"}</span></button>)}
          </div>
          <p className="small muted" style={{ marginTop: ".65rem", marginBottom: 0 }}>Every box is linked to a value. Selecting a table cell highlights its source area.</p>
        </section>
        <section className="panel table-panel"><div className="panel-title"><div><div className="eyebrow">Editable review table</div><h2>Bearings and distances</h2></div><span className="badge uncertain">{ordered.filter((f) => f.uncertain).length} uncertain</span></div>
          <p className="small muted">Keyboard: Tab through cells and buttons; arrow down moves to the next value.</p>
          <div className="table-wrap"><table><thead><tr><th>Leg / field</th><th>Reading</th><th>Check</th></tr></thead><tbody>{ordered.map((field, index) => <tr key={field.id} className={field.uncertain ? "uncertain-row" : ""} onClick={() => setActive(field.id)}>
            <th scope="row">{field.path.replace("legs.", "Leg ").replace(".bearing_dms", " · Bearing").replace(".distance_m", " · Distance")}</th>
            <td><div className="cell-editor"><input aria-label={`Edit ${field.path}`} data-field-index={index} value={values[field.id] ?? ""} onFocus={() => setActive(field.id)} onChange={(e) => updateValue(field.id, e.target.value)} onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); document.querySelector<HTMLInputElement>(`[data-field-index="${index + 1}"]`)?.focus(); } }} /><button type="button" aria-label={`Confirm ${field.path}`} onClick={(e) => { e.stopPropagation(); void confirmField(field); }} disabled={busy}>{field.confirmed_by_user ? "Confirmed" : "Confirm"}</button></div></td>
            <td>{field.uncertain ? <span className="badge uncertain">Uncertain · inspect</span> : field.confirmed_by_user ? <span className="badge pass">Confirmed</span> : <span className="badge">Needs review</span>}</td>
          </tr>)}</tbody></table></div>
          <div className="actions" style={{ marginTop: "1rem" }}><button className="primary" onClick={() => void confirmAll()} disabled={busy || hasUncertain || allConfirmed} title={hasUncertain ? "Resolve each uncertain cell before confirming all." : undefined}>Confirm all values</button><button onClick={() => void compute()} disabled={busy || !allConfirmed}>Compute confirmed traverse</button></div>
          {hasUncertain && <p className="small muted">Confirm all is disabled while any uncertain cell remains. Inspect and confirm those cells one at a time.</p>}
          {allConfirmed && <StatusLine kind="pass">All values are confirmed. The engine can now compute the traverse.</StatusLine>}
          {error && <p className="error-box" role="alert">{error}</p>}
        </section>
      </div>
    </>}
  </>;
}
