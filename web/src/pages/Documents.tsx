import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { fmt, Pill, useLoad } from "../components/ui";

export default function Documents() {
  const { can } = useAuth();
  const docs = useLoad(() => api.documents());
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [mtype, setMtype] = useState("general");
  const [msg, setMsg] = useState("");

  const upload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setMsg("Uploading…");
    try {
      await api.upload(file, title, mtype);
      setMsg("Uploaded — processing in background (chunking + embeddings).");
      setFile(null); setTitle("");
      setTimeout(docs.reload, 1500);
    } catch (e: any) { setMsg(e.message); }
  };

  return (
    <>
      <div className="pagehead"><div><h1>Manuals</h1><div className="muted">Knowledge base used by the copilot.</div></div></div>
      <div className={can("admin") ? "grid g32" : ""}>
        <div className="card">
          <table>
            <thead><tr><th>Title</th><th>Machine type</th><th>Status</th><th>Uploaded</th>{can("admin") && <th></th>}</tr></thead>
            <tbody>
              {(docs.data || []).map((d) => (
                <tr key={d.id}>
                  <td><b>{d.title}</b><div className="small muted">{d.filename}</div>{d.error && <div className="small" style={{ color: "var(--warn)" }}>{d.error}</div>}</td>
                  <td>{d.machine_type}</td><td><Pill v={d.status === "ready" ? "ok" : d.status === "failed" ? "bad" : "pending_approval"} /> {d.status}</td>
                  <td className="small">{fmt(d.created_at)}</td>
                  {can("admin") && <td><button className="danger" onClick={() => confirm(`Delete "${d.title}"?`) && api.deleteDoc(d.id).then(docs.reload)}>Delete</button></td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {can("admin") && (
          <form className="card stack" onSubmit={upload}>
            <h2>Upload manual</h2>
            <div><label>File (.pdf, .md, .txt — max 30 MB)</label><input type="file" accept=".pdf,.md,.txt" onChange={(e) => setFile(e.target.files?.[0] || null)} /></div>
            <div><label>Title</label><input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="VM-500 Service Manual" /></div>
            <div><label>Machine type</label><input value={mtype} onChange={(e) => setMtype(e.target.value)} placeholder="cnc_mill / hydraulic_press / general" /></div>
            <button className="accent" disabled={!file}>Upload</button>
            {msg && <div className="small muted">{msg}</div>}
            <div className="small muted">Check the manual's licence/terms before uploading. Embedded instructions inside documents are stripped (prompt-injection guard).</div>
          </form>
        )}
      </div>
    </>
  );
}
