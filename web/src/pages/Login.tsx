import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";

const DEMO = [
  ["supervisor@factorymind.local", "Super@12345"],
  ["tech@factorymind.local", "Tech@12345"],
  ["admin@factorymind.local", "Admin@12345"],
];

export default function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to={user.role === "technician" ? "/copilot" : "/"} replace />;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try { await login(email, password); nav("/"); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="login card">
      <h1><span className="logo">◆</span> FactoryMind</h1>
      <p className="muted" style={{ marginTop: 0 }}>AI maintenance copilot + analytics</p>
      <form className="stack" onSubmit={submit}>
        <div><label>Email</label><input value={email} onChange={(e) => setEmail(e.target.value)} autoFocus /></div>
        <div><label>Password</label><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
        {err && <div className="err">{err}</div>}
        <button className="primary" disabled={busy || !email || !password}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      <div className="hint">
        Demo users (seed data) — click to fill:<br />
        {DEMO.map(([e, p]) => (
          <div key={e}><code onClick={() => { setEmail(e); setPassword(p); }}>{e}</code></div>
        ))}
      </div>
    </div>
  );
}
