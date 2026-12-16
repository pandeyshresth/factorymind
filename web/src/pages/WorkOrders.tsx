import { useState } from "react";
import { api, type WorkOrder } from "../api";
import { useAuth } from "../auth";
import { Citations, fmt, Pill, useLoad } from "../components/ui";

const FILTERS = ["pending_approval", "approved", "in_progress", "done", "rejected", ""];

export default function WorkOrders() {
  const [status, setStatus] = useState("pending_approval");
  const list = useLoad(() => api.workOrders(status || undefined), [status]);
  const [open, setOpen] = useState<WorkOrder | null>(null);

  return (
    <>
      <div className="pagehead">
        <div><h1>Work orders</h1><div className="muted">AI drafts never execute on their own — a supervisor must approve.</div></div>
        <div className="row" style={{ flexWrap: "wrap" }}>
          {FILTERS.map((f) => (
            <button key={f || "all"} className={`auto ${status === f ? "primary" : ""}`} onClick={() => setStatus(f)}>{f ? f.replace(/_/g, " ") : "all"}</button>
          ))}
        </div>
      </div>
      <div className="card">
        <table>
          <thead><tr><th>#</th><th>Title</th><th>Status</th><th>Confidence</th><th>Created</th></tr></thead>
          <tbody>
            {(list.data || []).map((w) => (
              <tr key={w.id} className="click" onClick={() => setOpen(w)}>
                <td>{w.id}</td><td>{w.draft.title || `Incident #${w.incident_id}`}</td>
                <td><Pill v={w.status} /></td><td>{w.draft.confidence && <Pill v={w.draft.confidence} />}</td>
                <td className="small">{fmt(w.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {list.data?.length === 0 && <div className="muted" style={{ padding: 10 }}>No work orders with this status.</div>}
      </div>
      {open && <Detail wo={open} onClose={() => setOpen(null)} onChange={(w) => { setOpen(w); list.reload(); }} />}
    </>
  );
}

function Detail({ wo, onClose, onChange }: { wo: WorkOrder; onClose: () => void; onChange: (w: WorkOrder) => void }) {
  const { can } = useAuth();
  const [note, setNote] = useState("");
  const [resolution, setResolution] = useState("");
  const [err, setErr] = useState("");
  const d = wo.draft;
  const act = async (fn: () => Promise<WorkOrder>) => { setErr(""); try { onChange(await fn()); } catch (e: any) { setErr(e.message); } };

  return (
    <div className="drawer">
      <div className="row"><h2 style={{ margin: 0 }}>WO #{wo.id}</h2><button className="auto" onClick={onClose}>Close</button></div>
      <div style={{ margin: "8px 0" }}><Pill v={wo.status} /> {d.confidence && <Pill v={d.confidence} />} {d.needs_expert && <Pill v="bad" />}</div>
      <h1 style={{ fontSize: 18 }}>{d.title}</h1>
      <div className="muted small">Est. {d.estimated_minutes} min · created {fmt(wo.created_at)}</div>
      {d.safety_warning && <div className="safety">⚠ {d.safety_warning}</div>}

      <div className="section-title">Likely causes</div>
      <ul>{d.likely_causes?.map((c, i) => <li key={i}>{c}</li>)}</ul>
      <div className="section-title">Steps</div>
      <ol>{d.steps?.map((s, i) => <li key={i}>{s}</li>)}</ol>
      {!!d.parts?.length && (<><div className="section-title">Parts</div><div>{d.parts.join(", ")}</div></>)}
      {!!d.similar_incidents?.length && (
        <>
          <div className="section-title">Similar past repairs</div>
          <ul>{d.similar_incidents.map((h) => <li key={h.incident_id}>{h.machine} [{h.fault_code}] — {h.resolution} <span className="muted">({h.repair_minutes} min)</span></li>)}</ul>
        </>
      )}
      <div className="section-title">Sources</div>
      <Citations items={d.citations || []} />
      {d.agent_trace && <div className="small muted" style={{ marginTop: 10 }}>Agent path: {d.agent_trace.join(" → ")}</div>}
      {wo.review_note && <div className="note" style={{ marginTop: 10 }}>Review note: {wo.review_note}</div>}

      <div className="stack" style={{ marginTop: 18, borderTop: "1px solid var(--line)", paddingTop: 14 }}>
        {wo.status === "pending_approval" && can("supervisor") && (
          <>
            <input placeholder="Note for technician (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
            <div className="row">
              <button className="accent" onClick={() => act(() => api.approve(wo.id, note || undefined))}>Approve</button>
              <button className="danger" onClick={() => act(() => api.reject(wo.id, note || undefined))}>Reject</button>
            </div>
          </>
        )}
        {wo.status === "pending_approval" && !can("supervisor") && <div className="muted">Waiting for supervisor approval.</div>}
        {wo.status === "approved" && <button className="primary" onClick={() => act(() => api.setStatus(wo.id, "in_progress"))}>Start work</button>}
        {(wo.status === "approved" || wo.status === "in_progress") && (
          <>
            <input placeholder="What did you actually do? (saved to repair history)" value={resolution} onChange={(e) => setResolution(e.target.value)} />
            <button className="accent" onClick={() => act(() => api.setStatus(wo.id, "done", resolution || undefined))}>Mark done</button>
          </>
        )}
        {err && <div className="err">{err}</div>}
      </div>
    </div>
  );
}
