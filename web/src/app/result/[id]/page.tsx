"use client";

import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, screenState } from "@/lib/api";
import { ExportBar, FindingCard, PageHeading, StatePanel, StatusLine } from "@/components/ui";

type Point = [number, number];
type Finding = { id: string; kind: string; severity: string; message: string; evidence: Record<string, number | string> };
type JobResult = { job: { tolerance: number; tolerance_source: string }; result: { payload: { misclosure_n_m: number; misclosure_e_m: number; linear_misclosure_m: number; precision_denominator: number | string; tolerance_denominator: number; passes_tolerance: boolean; area_m2: number; total_length_m: number; adjusted_points_ne_m: Point[]; raw_points_ne_m: Point[]; engine_version: string } } | null; findings: Finding[] };

const demoPayload = { misclosure_n_m: -0.7, misclosure_e_m: 1.1, linear_misclosure_m: 1.3038, precision_denominator: 306.8, tolerance_denominator: 5000, passes_tolerance: false, area_m2: 9988, total_length_m: 400, adjusted_points_ne_m: [[0, 0], [99.825, 0.275], [99.65, 100.45], [0.175, 100.725], [0, 0]] as Point[], raw_points_ne_m: [[0, 0], [100, 0], [100, 100], [1, 101], [0.3, -0.7]] as Point[], engine_version: "0.1.0" };

function pointPath(points: Point[], project: (point: Point) => [number, number]) {
  return points.map((point, index) => `${index ? "L" : "M"} ${project(point)[0]} ${project(point)[1]}`).join(" ");
}

function TraversePlot({ raw, adjusted }: { raw: Point[]; adjusted: Point[] }) {
  const geometry = useMemo(() => {
    const end = raw[raw.length - 1] ?? [0, 0];
    const vectorEnd: Point = [end[0] - end[0] * 25, end[1] - end[1] * 25];
    const all = [...raw, ...adjusted, [0, 0] as Point, vectorEnd];
    const ns = all.map((p) => p[0]); const es = all.map((p) => p[1]);
    const minN = Math.min(...ns); const maxN = Math.max(...ns); const minE = Math.min(...es); const maxE = Math.max(...es);
    const span = Math.max(maxN - minN, maxE - minE, 1);
    const project = ([north, east]: Point): [number, number] => [35 + (east - minE) / span * 530, 315 - (north - minN) / span * 270];
    return { project, vectorEnd };
  }, [raw, adjusted]);
  const vectorStart = raw[raw.length - 1] ?? [0, 0];
  const origin = geometry.project(vectorStart); const tip = geometry.project(geometry.vectorEnd);
  return <svg className="plot" viewBox="0 0 600 360" role="img" aria-label="Vector traverse plot showing raw legs, adjusted traverse, and exaggerated misclosure vector">
    <path d={pointPath(raw, geometry.project)} fill="none" stroke="#858783" strokeWidth="1.4" />
    <path d={pointPath(adjusted, geometry.project)} fill="none" stroke="#181a19" strokeWidth="2.5" />
    <line x1={origin[0]} y1={origin[1]} x2={tip[0]} y2={tip[1]} stroke="#a33d12" strokeWidth="3" markerEnd="url(#arrow)" />
    <defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0,0 L7,3.5 L0,7 z" fill="#a33d12" /></marker></defs>
    {adjusted.map((point, i) => { const [x, y] = geometry.project(point); return <g key={i}><circle cx={x} cy={y} r="3" fill="#181a19" /><text className="plot-label" x={x + 5} y={y - 5}>{`P${i + 1}`}</text></g>; })}
    <g className="plot-label"><line x1="390" y1="26" x2="420" y2="26" stroke="#858783" strokeWidth="2" /><text x="427" y="30">Raw</text><line x1="470" y1="26" x2="500" y2="26" stroke="#181a19" strokeWidth="3" /><text x="507" y="30">Adjusted</text></g>
  </svg>;
}

export default function ResultPage() {
  const params = useParams<{ id: string }>();
  const jobId = params.id;
  const [state, setState] = useState("loading");
  const [data, setData] = useState<JobResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function load() {
    setState("loading"); setError("");
    try { setData(await api<JobResult>(`/jobs/${jobId}`)); setState("full"); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load the result."); setState("error"); }
  }
  useEffect(() => {
    const requested = screenState();
    if (requested === "full") { setData({ job: { tolerance: 5000, tolerance_source: "PRD Section 6 configurable default" }, result: { payload: demoPayload }, findings: [{ id: "closure", kind: "closure", severity: "fail", message: "Precision does not meet the configured tolerance.", evidence: {} }, { id: "candidate", kind: "blunder_candidate", severity: "uncertain", message: "Possible distance booking slip on leg 3.", evidence: { leg_index: 2, correction_type: "distance" } }] }); setState("full"); return; }
    if (requested === "empty") { setState("empty"); return; }
    if (requested === "error") { setError("The result is not available. Reopen the job review and compute again."); setState("error"); return; }
    if (requested === "loading") { setState("loading"); return; }
    void load();
  }, [jobId]);
  async function apply(finding: Finding) {
    setBusy(true); setError("");
    try { await api(`/jobs/${jobId}/corrections`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ leg_index: finding.evidence.leg_index, correction_type: finding.evidence.correction_type }) }); setMessage("Correction applied. Traverse recomputed from confirmed legs."); await load(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Correction could not be applied."); }
    finally { setBusy(false); }
  }
  async function report() {
    setBusy(true);
    try { const { API, authHeaders } = await import("@/lib/api"); const response = await fetch(`${API}/jobs/${jobId}/report`, { method: "POST", headers: authHeaders() }); if (!response.ok) throw new Error((await response.json()).detail ?? "Report could not be generated."); const url = URL.createObjectURL(await response.blob()); const a = document.createElement("a"); a.href = url; a.download = `beaconcheck-${jobId}.pdf`; a.click(); URL.revokeObjectURL(url); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Report could not be generated."); }
    finally { setBusy(false); }
  }

  const result = data?.result?.payload;
  return <>
    <PageHeading eyebrow="Result · deterministic engine" title="BeaconCheck result." detail="Every displayed number records its confirmed inputs, tolerance, and engine version." />
    {state === "loading" && <StatePanel state="loading" />}
    {state === "empty" && <StatePanel state="empty">Confirm a traverse before computing a result.</StatePanel>}
    {state === "error" && <StatePanel state="error" error={error} retry={() => void load()} />}
    {state === "full" && !result && <div className="error-box" role="alert">This job has not been computed yet. Confirm all readings before running the engine.</div>}
    {state === "full" && result && <div className="stack">
      {message && <StatusLine kind="pass">{message}</StatusLine>}{error && <div className="error-box" role="alert">{error}</div>}
      <StatusLine kind={result.passes_tolerance ? "pass" : "fail"}>{result.passes_tolerance ? "Precision meets the configured tolerance." : "Precision does not meet the configured tolerance."} · Engine {result.engine_version}</StatusLine>
      <section className="panel"><div className="panel-title"><div><div className="eyebrow">Plan view · bearing and distance traverse</div><h2>Raw and adjusted linework</h2></div><span className="badge">North ↑ · East →</span></div>
        <TraversePlot raw={result.raw_points_ne_m} adjusted={result.adjusted_points_ne_m} />
        <p className="small muted">Raw traverse: thin grey. Adjusted traverse: ink. Orange misclosure vector is exaggerated ×25 for visibility; it does not represent its true plotted length. Beacons are labelled by traverse order.</p>
      </section>
      <section className="result-metrics" aria-label="Computed traverse numbers">
        <div className="metric"><div className="metric-label">Linear misclosure</div><div className="metric-value">{result.linear_misclosure_m.toFixed(3)} m</div></div>
        <div className="metric"><div className="metric-label">Precision ratio</div><div className="metric-value">1:{result.precision_denominator}</div></div>
        <div className="metric"><div className="metric-label">Area</div><div className="metric-value">{result.area_m2.toFixed(2)} m²</div></div>
        <div className="metric"><div className="metric-label">Total length</div><div className="metric-value">{result.total_length_m.toFixed(2)} m</div></div>
      </section>
      <section className="panel"><div className="eyebrow">Numbers and source</div><div className="table-wrap"><table><tbody>
        <tr><th>Northing misclosure</th><td className="numeric">{result.misclosure_n_m.toFixed(3)} m</td></tr>
        <tr><th>Easting misclosure</th><td className="numeric">{result.misclosure_e_m.toFixed(3)} m</td></tr>
        <tr><th>Configured tolerance</th><td className="numeric">1:{result.tolerance_denominator} · {data?.job.tolerance_source}</td></tr>
        <tr><th>Computation method</th><td>Bowditch adjustment · Engine {result.engine_version}</td></tr>
      </tbody></table></div></section>
      <section className="panel"><div className="eyebrow">Findings</div><div className="findings">{data?.findings.map((item) => <FindingCard key={item.id} title={item.kind === "closure" ? "Closure check" : item.kind === "blunder_candidate" ? "Possible booking slip" : item.kind === "verify_stated_area" ? "Stated area comparison" : item.kind === "verify_coordinate_system" ? "Coordinate-system plausibility" : "Internal consistency"} kind={item.severity === "fail" ? "fail" : item.severity === "uncertain" ? "uncertain" : ""}>{item.message}{item.kind === "blunder_candidate" && <span> <button disabled={busy} onClick={() => void apply(item)}>Apply correction and recompute</button></span>}</FindingCard>)}</div></section>
      <ExportBar jobId={jobId} onReport={() => void report()} />
    </div>}
  </>;
}
