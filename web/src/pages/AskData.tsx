import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";

const EXAMPLES = ["Top 5 machines by downtime", "Most common faults last 90 days", "MTTR by machine", "Incidents per month trend", "Work orders by status", "Highest risk machines"];

export default function AskData() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const ask = async (question: string) => {
    setQ(question); setBusy(true);
    try { setRes(await api.ask(question)); } catch (e: any) { setRes({ ok: false, error: e.message }); } finally { setBusy(false); }
  };

  const rows = res?.ok ? res.rows.map((r: any[]) => Object.fromEntries(res.columns.map((c: string, i: number) => [c, r[i]]))) : [];
  const chart = res?.chart;

  return (
    <>
      <div className="pagehead"><div><h1>Ask your data</h1><div className="muted">Plain-language questions → read-only SQL (allowed tables only, row limit, timeout).</div></div></div>
      <form className="card row" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Which machines had the most downtime in the last 30 days?" />
        <button className="primary auto" disabled={busy || q.length < 3}>{busy ? "…" : "Ask"}</button>
      </form>
      <div className="row" style={{ flexWrap: "wrap", justifyContent: "flex-start", margin: "10px 0 14px" }}>
        {EXAMPLES.map((e) => <button key={e} className="auto" onClick={() => ask(e)}>{e}</button>)}
      </div>
      {res && !res.ok && <div className="card err">{res.error}{res.sql && <pre className="sql">{res.sql}</pre>}</div>}
      {res?.ok && (
        <div className="grid g2">
          <div className="card">
            <h2>{res.explanation}</h2>
            {chart && chart.type !== "table" && rows.length > 0 && (
              <ResponsiveContainer width="100%" height={280}>
                {chart.type === "line" ? (
                  <LineChart data={rows}><CartesianGrid stroke="#eceee9" vertical={false} /><XAxis dataKey={chart.x} fontSize={11} /><YAxis fontSize={11} width={40} /><Tooltip /><Line dataKey={chart.y} stroke="#e8a317" strokeWidth={2.5} /></LineChart>
                ) : (
                  <BarChart data={rows}><CartesianGrid stroke="#eceee9" vertical={false} /><XAxis dataKey={chart.x} fontSize={11} /><YAxis fontSize={11} width={40} /><Tooltip /><Bar dataKey={chart.y} fill="#17201d" radius={[3, 3, 0, 0]} /></BarChart>
                )}
              </ResponsiveContainer>
            )}
            <div className="small muted" style={{ marginTop: 6 }}>mode: {res.mode} · {res.latency_ms} ms</div>
          </div>
          <div className="card">
            <h2>SQL that ran</h2>
            <pre className="sql">{res.sql}</pre>
            <table>
              <thead><tr>{res.columns.map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>{res.rows.slice(0, 50).map((r: any[], i: number) => <tr key={i}>{r.map((v, j) => <td key={j}>{String(v)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>
      )}
    </>
  );
}
