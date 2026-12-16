import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { fmt, Pill, useLoad } from "../components/ui";

export default function Incidents() {
  const nav = useNavigate();
  const [status, setStatus] = useState("open");
  const machines = useLoad(() => api.machines());
  const list = useLoad(() => api.incidents(status), [status]);
  const [form, setForm] = useState({ machine_id: "", fault_code: "", description: "" });
  const [busy, setBusy] = useState<string | number | null>(null);
  const [err, setErr] = useState("");
  const mName = (id: number) => machines.data?.find((m) => m.id === id)?.name ?? `#${id}`;

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy("create"); setErr("");
    try {
      const inc = await api.createIncident({ machine_id: +form.machine_id, description: form.description, fault_code: form.fault_code || undefined });
      setForm({ machine_id: form.machine_id, fault_code: "", description: "" });
      await draft(inc.id);
    } catch (e: any) { setErr(e.message); setBusy(null); }
  };

  const draft = async (id: number) => {
    setBusy(id);
    try { await api.draft(id); nav("/work-orders"); } catch (e: any) { setErr(e.message); } finally { setBusy(null); }
  };

  return (
    <>
      <div className="pagehead"><div><h1>Incidents</h1><div className="muted">Report a problem — the agent drafts a work order for supervisor approval.</div></div></div>
      <div className="grid g32">
        <div className="card">
          <div className="row" style={{ marginBottom: 10 }}>
            <h2 style={{ margin: 0 }}>Incident log</h2>
            <select className="auto" style={{ width: 140 }} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="open">Open</option><option value="resolved">Resolved</option><option value="all">All</option>
            </select>
          </div>
          <table>
            <thead><tr><th>Machine</th><th>Fault</th><th>Description</th><th>Started</th><th></th></tr></thead>
            <tbody>
              {(list.data || []).map((i) => (
                <tr key={i.id}>
                  <td><b>{mName(i.machine_id)}</b></td>
                  <td><Pill v={i.fault_code} /></td>
                  <td>{i.description}{i.resolution && <div className="small muted">Fix: {i.resolution}</div>}</td>
                  <td className="small">{fmt(i.started_at)}</td>
                  <td>{!i.resolved_at && <button disabled={busy === i.id} onClick={() => draft(i.id)}>{busy === i.id ? "Drafting…" : "Draft WO"}</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {list.data?.length === 0 && <div className="muted">Nothing here.</div>}
        </div>
        <form className="card stack" onSubmit={create}>
          <h2>Report new incident</h2>
          <div><label>Machine</label>
            <select required value={form.machine_id} onChange={(e) => setForm({ ...form, machine_id: e.target.value })}>
              <option value="">Select…</option>
              {machines.data?.map((m) => <option key={m.id} value={m.id}>{m.name} · {m.type}</option>)}
            </select>
          </div>
          <div><label>Fault code (optional)</label><input placeholder="e.g. E-217" value={form.fault_code} onChange={(e) => setForm({ ...form, fault_code: e.target.value })} /></div>
          <div><label>What's happening?</label><textarea required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Spindle overload alarm, chatter marks on finishing pass" /></div>
          {err && <div className="err">{err}</div>}
          <button className="accent" disabled={busy === "create"}>{busy === "create" ? "Agent drafting work order…" : "Report + draft work order"}</button>
        </form>
      </div>
    </>
  );
}
