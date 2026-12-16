// Small typed API client. The token is kept in localStorage (fine for a demo; use an httpOnly cookie in production).
const BASE = import.meta.env.VITE_API_URL || "/api";

export type Role = "technician" | "supervisor" | "admin";
export interface User { id: number; name: string; email: string; role: Role }
export interface Machine { id: number; name: string; type: string; location: string }
export interface Citation { n: number; doc_id: number; chunk_id: number; title: string; page: number; section: string; snippet: string }
export interface ChatAnswer { answer: string; citations: Citation[]; refused: boolean; safety_warning: string | null; mode: string }
export interface Incident { id: number; machine_id: number; fault_code: string; description: string; source: string; started_at: string; resolved_at: string | null; resolution: string | null }
export interface WorkOrder {
  id: number; incident_id: number; status: string; created_by: number | null; approved_by: number | null;
  review_note: string | null; created_at: string; updated_at: string;
  draft: {
    title?: string; summary?: string; likely_causes?: string[]; steps?: string[]; parts?: string[];
    estimated_minutes?: number; confidence?: string; safety_warning?: string | null; citations?: Citation[];
    similar_incidents?: { incident_id: number; machine: string; fault_code: string; resolution: string; repair_minutes: number }[];
    needs_expert?: boolean; agent_trace?: string[]; machine?: Machine;
  };
}
export interface Factor { feature: string; label: string; value: number; shap: number }
export interface RiskRow { machine_id: number; name: string; type: string; location: string; risk: number | null; top_factors: Factor[]; ts: string | null }
export interface Alert { id: number; machine_id: number; machine: string; ts: string; kind: string; message: string; acknowledged: boolean }

let token: string | null = localStorage.getItem("fm_token");

export function setToken(t: string | null) {
  token = t;
  if (t) localStorage.setItem("fm_token", t);
  else localStorage.removeItem("fm_token");
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(opts.headers as Record<string, string>) };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (opts.body && !(opts.body instanceof FormData) && !(opts.body instanceof URLSearchParams)) headers["Content-Type"] = "application/json";
  const res = await fetch(`${BASE}${path}`, { ...opts, headers });
  if (res.status === 401 && token) { setToken(null); window.location.href = "/login"; }
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* ignore */ }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const post = <T,>(p: string, body?: unknown) => req<T>(p, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  login: (email: string, password: string) =>
    req<{ access_token: string; user: User }>("/auth/login", { method: "POST", body: new URLSearchParams({ username: email, password }) }),
  me: () => req<User>("/auth/me"),
  health: () => req<{ llm_provider: string; llm_available: boolean }>("/health"),
  machines: () => req<Machine[]>("/machines"),
  chat: (question: string, machine_id?: number) => post<ChatAnswer>("/chat", { question, machine_id }),
  incidents: (status = "all") => req<Incident[]>(`/incidents?status=${status}`),
  createIncident: (b: { machine_id: number; description: string; fault_code?: string }) => post<Incident>("/incidents", b),
  workOrders: (status?: string) => req<WorkOrder[]>(`/work-orders${status ? `?status=${status}` : ""}`),
  draft: (incident_id: number) => post<WorkOrder>("/work-orders/draft", { incident_id }),
  approve: (id: number, note?: string) => post<WorkOrder>(`/work-orders/${id}/approve`, { note }),
  reject: (id: number, note?: string) => post<WorkOrder>(`/work-orders/${id}/reject`, { note }),
  setStatus: (id: number, status: string, resolution?: string) => post<WorkOrder>(`/work-orders/${id}/status`, { status, resolution }),
  downtime: (days: number) => req<any>(`/analytics/downtime?days=${days}`),
  ask: (question: string) => post<any>("/analytics/ask", { question }),
  risk: () => req<RiskRow[]>("/risk/overview"),
  machineRisk: (id: number) => req<any>(`/machines/${id}/risk?history=96`),
  model: () => req<any>("/ml/model"),
  alerts: () => req<Alert[]>("/alerts"),
  ackAlert: (id: number) => post(`/alerts/${id}/ack`),
  alertToWO: (id: number) => post<WorkOrder>(`/alerts/${id}/work-order`),
  documents: () => req<any[]>("/documents"),
  upload: (f: File, title: string, machine_type: string) => {
    const fd = new FormData(); fd.append("file", f); fd.append("title", title); fd.append("machine_type", machine_type);
    return req<any>("/documents", { method: "POST", body: fd });
  },
  deleteDoc: (id: number) => req<void>(`/documents/${id}`, { method: "DELETE" }),
};
