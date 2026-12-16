import { useEffect, useState } from "react";
import type { Citation } from "../api";

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    fn().then((d) => alive && (setData(d), setError(null))).catch((e) => alive && setError(String(e.message || e)));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, reload: () => setTick((t) => t + 1) };
}

export function riskColor(r: number | null) {
  if (r == null) return "#c5cbc6";
  return r >= 0.6 ? "var(--bad)" : r >= 0.3 ? "var(--warn)" : "var(--ok)";
}

export function RiskBar({ risk }: { risk: number | null }) {
  return (
    <div className="row" style={{ gap: 8 }}>
      <div className="riskbar"><div style={{ width: `${Math.round((risk ?? 0) * 100)}%`, background: riskColor(risk) }} /></div>
      <span className="auto num" style={{ width: 40 }}>{risk == null ? "—" : `${Math.round(risk * 100)}%`}</span>
    </div>
  );
}

export function Citations({ items }: { items: Citation[] }) {
  if (!items?.length) return null;
  return (
    <div style={{ marginTop: 10 }}>
      {items.map((c) => (
        <details key={c.chunk_id} className="cite">
          <summary>[{c.n}] {c.title} — p.{c.page}{c.section ? ` · ${c.section}` : ""}</summary>
          <div className="muted" style={{ marginTop: 6, whiteSpace: "pre-wrap" }}>{c.snippet}…</div>
        </details>
      ))}
    </div>
  );
}

export const fmt = (iso?: string | null) => (iso ? new Date(iso + (iso.endsWith("Z") ? "" : "Z")).toLocaleString() : "—");
export const Pill = ({ v }: { v: string }) => <span className={`pill ${v}`}>{v.replace(/_/g, " ")}</span>;

// LLM/offline answers me halka markdown hota hai: **bold** aur "- " bullets
export function AnswerText({ text }: { text: string }) {
  return (
    <div>
      {text.split("\n").map((line, i) => {
        const parts = line.split(/\*\*(.+?)\*\*/g).map((p, j) => (j % 2 ? <b key={j}>{p}</b> : p));
        return line.trim().startsWith("- ")
          ? <div key={i} style={{ paddingLeft: 14, textIndent: -10 }}>• {parts.map((p) => (typeof p === "string" ? p.replace(/^\s*-\s/, "") : p))}</div>
          : <div key={i}>{parts}</div>;
      })}
    </div>
  );
}
