import { useRef, useState } from "react";
import { api, type ChatAnswer } from "../api";
import { AnswerText, Citations, useLoad } from "../components/ui";

interface Turn { q: string; a?: ChatAnswer; err?: string }

const EXAMPLES = ["Spindle overload alarm E-217, what should I do?", "Press not reaching tonnage", "Conveyor belt slipping under load", "machine garam ho rahi hai"];

export default function Copilot() {
  const machines = useLoad(() => api.machines());
  const [machineId, setMachineId] = useState<number | "">("");
  const [q, setQ] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  const ask = async (question: string) => {
    if (!question.trim()) return;
    setBusy(true); setQ("");
    setTurns((t) => [...t, { q: question }]);
    try {
      const a = await api.chat(question, machineId || undefined);
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e: any) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, err: e.message } : x)));
    } finally {
      setBusy(false);
      setTimeout(() => end.current?.scrollIntoView({ behavior: "smooth" }), 50);
    }
  };

  return (
    <>
      <div className="pagehead">
        <div><h1>Maintenance copilot</h1><div className="muted">Answers come only from uploaded manuals, with page citations.</div></div>
        <select style={{ width: 240 }} value={machineId} onChange={(e) => setMachineId(e.target.value ? +e.target.value : "")}>
          <option value="">All machines</option>
          {machines.data?.map((m) => <option key={m.id} value={m.id}>{m.name} · {m.type}</option>)}
        </select>
      </div>

      <div className="chat">
        {!turns.length && (
          <div className="card">
            <div className="muted" style={{ marginBottom: 8 }}>Try:</div>
            <div className="row" style={{ flexWrap: "wrap", justifyContent: "flex-start" }}>
              {EXAMPLES.map((e) => <button key={e} className="auto" onClick={() => ask(e)}>{e}</button>)}
            </div>
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className="stack">
            <div className="msg q">{t.q}</div>
            {t.err && <div className="err">{t.err}</div>}
            {!t.a && !t.err && <div className="msg a muted">Searching manuals…</div>}
            {t.a && (
              <div className="msg a" style={{ whiteSpace: "normal" }}>
                <AnswerText text={t.a.answer} />
                {t.a.safety_warning && <div className="safety">⚠ {t.a.safety_warning}</div>}
                <Citations items={t.a.citations} />
                <div className="small muted" style={{ marginTop: 8 }}>mode: {t.a.mode}</div>
              </div>
            )}
          </div>
        ))}
        <div ref={end} />
      </div>

      <form className="row card" style={{ marginTop: 16, position: "sticky", bottom: 16 }} onSubmit={(e) => { e.preventDefault(); ask(q); }}>
        <input placeholder="Describe the problem (English / Hinglish)…" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="primary auto" disabled={busy || !q.trim()}>{busy ? "…" : "Ask"}</button>
      </form>
    </>
  );
}
