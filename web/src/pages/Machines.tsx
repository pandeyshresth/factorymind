import { useSearchParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { RiskBar, useLoad } from "../components/ui";

export default function Machines() {
  const [sp, setSp] = useSearchParams();
  const risk = useLoad(() => api.risk());
  const model = useLoad(() => api.model());
  const selected = Number(sp.get("m")) || risk.data?.[0]?.machine_id || 0;
  const detail = useLoad(() => (selected ? api.machineRisk(selected) : Promise.resolve(null)), [selected]);
  const thr = model.data?.threshold ?? 0.6;
  const hist = (detail.data?.history || []).map((h: any) => ({ t: new Date(h.ts + "Z").toLocaleString([], { day: "2-digit", hour: "2-digit", minute: "2-digit" }), risk: +(h.risk * 100).toFixed(1) }));
  const factors = detail.data?.latest?.top_factors || [];
  const xgb = model.data?.test?.xgboost;
  const lr = model.data?.test?.logistic_regression;

  return (
    <>
      <div className="pagehead"><div><h1>Machine risk</h1><div className="muted">XGBoost failure-risk score on the (simulated) sensor stream, explained with SHAP.</div></div></div>
      <div className="grid g32">
        <div className="stack">
          <div className="card">
            <h2>Risk over time — {risk.data?.find((r) => r.machine_id === selected)?.name}</h2>
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={hist}>
                <CartesianGrid stroke="#eceee9" vertical={false} />
                <XAxis dataKey="t" fontSize={10} minTickGap={40} />
                <YAxis fontSize={11} unit="%" domain={[0, 100]} width={42} />
                <Tooltip />
                <ReferenceLine y={thr * 100} stroke="#c2412d" strokeDasharray="4 4" label={{ value: "model decision threshold", fontSize: 10, fill: "#c2412d", position: "insideTopRight" }} />
                <Line dataKey="risk" stroke="#17201d" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="card">
            <h2>Why? Top factors pushing risk up (latest reading)</h2>
            {factors.length ? (
              <ResponsiveContainer width="100%" height={60 + factors.length * 34}>
                <BarChart data={factors} layout="vertical" margin={{ left: 30 }}>
                  <XAxis type="number" fontSize={11} />
                  <YAxis type="category" dataKey="label" width={210} fontSize={12} />
                  <Tooltip formatter={(v: any, _n: any, p: any) => [`${v} (value ${p.payload.value})`, "SHAP"]} />
                  <Bar dataKey="shap" fill="#e8a317" radius={[0, 3, 3, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : <div className="muted">Nothing is pushing risk up right now.</div>}
            {detail.data?.latest_reading && (
              <div className="small muted">Latest: torque {detail.data.latest_reading.torque} Nm · {detail.data.latest_reading.rpm} rpm · tool wear {detail.data.latest_reading.tool_wear} min · process {detail.data.latest_reading.process_temp} K</div>
            )}
          </div>
        </div>
        <div className="stack">
          <div className="card">
            <h2>Machines</h2>
            <table><tbody>
              {(risk.data || []).map((r) => (
                <tr key={r.machine_id} className="click" style={r.machine_id === selected ? { background: "#fbf6e8" } : {}} onClick={() => setSp({ m: String(r.machine_id) })}>
                  <td><b>{r.name}</b></td><td style={{ width: 150 }}><RiskBar risk={r.risk} /></td>
                </tr>
              ))}
            </tbody></table>
          </div>
          {model.data && (
            <div className="card small">
              <h2>Model card</h2>
              <div>Version <b>{model.data.model_version}</b> · data: {model.data.data_source}</div>
              <div>{model.data.rows} rows, failures {model.data.failure_rate_pct}% (imbalanced)</div>
              <table style={{ marginTop: 8 }}>
                <thead><tr><th>Test set</th><th className="num">Precision</th><th className="num">Recall</th><th className="num">F1</th><th className="num">PR-AUC</th></tr></thead>
                <tbody>
                  <tr><td>Logistic (baseline)</td><td className="num">{lr?.precision}</td><td className="num">{lr?.recall}</td><td className="num">{lr?.f1}</td><td className="num">{lr?.pr_auc}</td></tr>
                  <tr><td><b>XGBoost</b></td><td className="num">{xgb?.precision}</td><td className="num">{xgb?.recall}</td><td className="num">{xgb?.f1}</td><td className="num">{xgb?.pr_auc}</td></tr>
                </tbody>
              </table>
              <div className="muted" style={{ marginTop: 8 }}>"Always predict no failure" would already be {(model.data.test.always_no_failure_accuracy * 100).toFixed(1)}% accurate — that's why we report recall / PR-AUC, not accuracy.</div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
