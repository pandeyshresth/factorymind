import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import type { Role } from "./api";
import "./styles.css";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Copilot from "./pages/Copilot";
import Incidents from "./pages/Incidents";
import WorkOrders from "./pages/WorkOrders";
import AskData from "./pages/AskData";
import Documents from "./pages/Documents";
import Machines from "./pages/Machines";

const NAV: { to: string; label: string; min: Role }[] = [
  { to: "/", label: "Dashboard", min: "supervisor" },
  { to: "/copilot", label: "Copilot", min: "technician" },
  { to: "/incidents", label: "Incidents", min: "technician" },
  { to: "/work-orders", label: "Work orders", min: "technician" },
  { to: "/machines", label: "Machine risk", min: "technician" },
  { to: "/ask", label: "Ask your data", min: "supervisor" },
  { to: "/documents", label: "Manuals", min: "technician" },
];

function Shell() {
  const { user, loading, logout, can } = useAuth();
  if (loading) return <div className="center muted">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return (
    <div className="shell">
      <aside className="side">
        <div className="brand"><span className="logo">◆</span> FactoryMind</div>
        <nav>
          {NAV.filter((n) => can(n.min)).map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>{n.label}</NavLink>
          ))}
        </nav>
        <div className="who">
          <div>{user.name}</div>
          <div className="role">{user.role}</div>
          <button className="link" onClick={logout}>Log out</button>
        </div>
      </aside>
      <main className="content"><Outlet /></main>
    </div>
  );
}

function Guard({ min, children }: { min: Role; children: React.ReactElement }) {
  const { can } = useAuth();
  return can(min) ? children : <Navigate to="/copilot" replace />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Shell />}>
            <Route path="/" element={<Guard min="supervisor"><Dashboard /></Guard>} />
            <Route path="/copilot" element={<Copilot />} />
            <Route path="/incidents" element={<Incidents />} />
            <Route path="/work-orders" element={<WorkOrders />} />
            <Route path="/machines" element={<Machines />} />
            <Route path="/ask" element={<Guard min="supervisor"><AskData /></Guard>} />
            <Route path="/documents" element={<Documents />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </React.StrictMode>,
);
