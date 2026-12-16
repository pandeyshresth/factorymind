import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bar, CartesianGrid, ComposedChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { fmt, Pill, RiskBar, useLoad } from "../components/ui";

export default function Dashboard() {
  const [days, setDays] = useState(90);
  const nav = useNavigate();
  const d = useLoad(() => api.downtime(days), [days]);
  const risk = useLoad(() => api.risk());
  const alerts = useLoad(() => api.alerts());
  const [busy, setBusy] = useState<number | null>(null);

  const toWO = async (id: number) => {
    setBusy(id);
    try { await api.alertToWO(id); nav("/work-orders"); } finally { setBusy(null); }
  };

  const f = d.data?.fleet;
  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Plant overview</h1>
          <span className="note">Repair logs are synthetic / simulated sensor stream (demo data)</span>
        </div>
        <select style={{ width: 160 }} value={days} onChange={(e) => setDays(+e.target.value)}>
          {[30, 90, 180].map((x) => <option key={x} value={x}>Last {x} days</option>)}
        </select>
      </div>
      {d.error && <div className="err">{d.error}</div>}

      <div className="grid g4">
        <Kpi label="MTTR" value={f?.mttr_hours != null ? `${f.mttr_hours} h` : "—"} sub="mean time to repair" />
        <Kpi label="MTBF" value={f?.mtbf_hours != null ? `${f.mtbf_hours} h` : "—"} sub="mean time between failures" />
        <Kpi label="Availability" value={f ? `${f.availability_pct}%` : "—"} sub={`${f?.downtime_hours ?? "—"} h downtime`} />
        <Kpi label="Failures" value={f?.failures ?? "—"} sub={`${f?.open_incidents ?? 0} open incidents`} />
      </div>

      <div className="grid g32" style={{ marginTop: 14 }}>
        <div className="card">
          <h2>Downtime per week</h2>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={d.data?.series || []}>
              <CartesianGrid stroke="#eceee9" vertical={false} />
              <XAxis dataKey="period" fontSize={11} tickMargin={6} />
              <YAxis fontSize={11} unit="h" width={40} />
              <Tooltip />
              <Line type="monotone" dataKey="downtime_hours" name="Downtime (h)" stroke="#e8a317" strokeWidth={2.5} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="card">
          <h2>Pareto — downtime by fault code</h2>
          <ResponsiveContainer width="100%" height={240}>
            <ComposedChart data={(d.data?.pareto || []).slice(0, 8)}>
              <CartesianGrid stroke="#eceee9" vertical={false} />
              <XAxis dataKey="fault_code" fontSize={11} />
              <YAxis yAxisId="h" fontSize={11} unit="h" width={36} />
              <YAxis yAxisId="p" orientation="right" fontSize={11} unit="%" domain={[0, 100]} width={36} />
              <Tooltip />
              <Bar yAxisId="h" dataKey="downtime_hours" name="Downtime (h)" fill="#17201d" radius={[3, 3, 0, 0]} />
              <Line yAxisId="p" dataKey="cumulative_pct" name="Cumulative %" stroke="#e8a317" strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid g2" style={{ marginTop: 14 }}>
        <div className="card">
          <h2>Failure risk (latest prediction)</h2>
          <table>
            <thead><tr><th>Machine</th><th>Risk</th><th>Top reasons (SHAP)</th></tr></thead>
            <tbody>
              {(risk.data || []).map((r) => (
                <tr key={r.machine_id} className="click" onClick={() => nav(`/machines?m=${r.machine_id}`)}>
                  <td><b>{r.name}</b><div className="small muted">{r.location}</div></td>
                  <td style={{ width: 150 }}><RiskBar risk={r.risk} /></td>
                  <td className="small">{r.top_factors.slice(0, 2).map((x) => x.label).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="card">
          <h2>Open alerts</h2>
          {!alerts.data?.length && <div className="muted">No open alerts.</div>}
          <div className="stack">
            {(alerts.data || []).slice(0, 6).map((a) => (
              <div key={a.id} style={{ borderBottom: "1px solid var(--line)", paddingBottom: 10 }}>
                <div className="row"><b className="auto">{a.machine}</b><span className="auto"><Pill v={a.kind} /></span><span className="small muted">{fmt(a.ts)}</span></div>
                <div style={{ fontSize: 13.5, margin: "4px 0 6px" }}>{a.message}</div>
                <div className="row" style={{ justifyContent: "flex-start" }}>
                  <button className="accent auto" disabled={busy === a.id} onClick={() => toWO(a.id)}>{busy === a.id ? "Agent working…" : "Create work order"}</button>
                  <button className="auto" onClick={() => api.ackAlert(a.id).then(alerts.reload)}>Dismiss</button>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card" style={{ marginTop: 14 }}>
        <h2>Reliability by machine</h2>
        <table>
          <thead><tr><th>Machine</th><th>Type</th><th className="num">Failures</th><th className="num">MTTR (h)</th><th className="num">MTBF (h)</th><th className="num">Downtime (h)</th><th className="num">Availability</th></tr></thead>
          <tbody>
            {(d.data?.machines || []).map((m: any) => (
              <tr key={m.machine_id}><td><b>{m.name}</b></td><td>{m.type}</td><td className="num">{m.failures}</td><td className="num">{m.mttr_hours ?? "—"}</td><td className="num">{m.mtbf_hours ?? "—"}</td><td className="num">{m.downtime_hours}</td><td className="num">{m.availability_pct}%</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Kpi({ label, value, sub }: { label: string; value: React.ReactNode; sub: string }) {
  return <div className="card kpi"><div className="label">{label}</div><div className="value">{value}</div><div className="sub">{sub}</div></div>;
}
