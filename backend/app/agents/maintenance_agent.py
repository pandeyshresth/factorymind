"""LangGraph maintenance agent.

Graph:  load_incident -> check_history -> search_manual -> diagnose -> draft_work_order -> END

The agent only creates a DRAFT. The work order stays `pending_approval` until a supervisor
calls `/work-orders/{id}/approve` (human-in-the-loop). The agent never takes a final action
on its own; this is a core safety rule of the project.
"""
import re
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Incident, Machine
from app.llm import client as llm
from app.rag.answer import answer_question
from app.rag.embeddings import STOPWORDS, tokenize


class AgentState(TypedDict, total=False):
    incident_id: int
    machine: dict
    incident: dict
    history: list[dict]
    manual: dict
    diagnosis: dict
    draft: dict
    trace: list[str]


def _overlap(a: str, b: str) -> float:
    ta = {t for t in tokenize(a) if t not in STOPWORDS}
    tb = {t for t in tokenize(b) if t not in STOPWORDS}
    return len(ta & tb) / max(1, len(ta | tb))


def build_graph(db: Session):
    def load_incident(state: AgentState) -> AgentState:
        inc = db.get(Incident, state["incident_id"])
        if inc is None:
            raise ValueError("incident not found")
        m = db.get(Machine, inc.machine_id)
        return {
            "incident": {"id": inc.id, "fault_code": inc.fault_code, "description": inc.description},
            "machine": {"id": m.id, "name": m.name, "type": m.type, "location": m.location},
            "trace": ["load_incident"],
        }

    def check_history(state: AgentState) -> AgentState:
        inc, m = state["incident"], state["machine"]
        rows = db.execute(
            select(Incident, Machine).join(Machine, Machine.id == Incident.machine_id)
            .where(Machine.type == m["type"], Incident.resolved_at.is_not(None),
                   Incident.id != inc["id"], Incident.resolution.is_not(None))
            .order_by(Incident.started_at.desc()).limit(300)
        ).all()
        scored = []
        for i, mm in rows:
            score = _overlap(inc["description"], f"{i.description} {i.resolution}")
            if i.fault_code == inc["fault_code"] and inc["fault_code"] != "UNKNOWN":
                score += 0.5
            if score > 0.08:
                mins = (i.resolved_at - i.started_at).total_seconds() / 60
                scored.append((score, {"incident_id": i.id, "machine": mm.name, "fault_code": i.fault_code,
                                       "description": i.description, "resolution": i.resolution,
                                       "repair_minutes": round(mins)}))
        scored.sort(key=lambda x: -x[0])
        uniq, seen = [], set()
        for _, h in scored:  # avoid showing the same fix repeatedly
            if h["resolution"] not in seen:
                uniq.append(h)
                seen.add(h["resolution"])
        return {"history": uniq[:3], "trace": state["trace"] + ["check_history"]}

    def search_manual(state: AgentState) -> AgentState:
        inc, m = state["incident"], state["machine"]
        q = f"{inc['fault_code']} {inc['description']}".replace("UNKNOWN", "").strip()
        res = answer_question(db, q, machine_type=m["type"])
        return {"manual": res, "trace": state["trace"] + ["search_manual"]}

    def diagnose(state: AgentState) -> AgentState:
        inc, manual, history = state["incident"], state["manual"], state["history"]
        if llm.available() and not manual["refused"]:
            try:
                hist_txt = "\n".join(f"- {h['fault_code']}: {h['description']} -> fixed by: {h['resolution']}"
                                     for h in history) or "none"
                d = llm.complete_json(
                    "You are a maintenance engineer. Using ONLY the manual answer and past repairs given, "
                    "produce JSON: {\"likely_causes\": [str], \"steps\": [str], \"parts\": [str], "
                    "\"estimated_minutes\": int, \"confidence\": \"low|medium|high\"}. Keep [n] citations in steps.",
                    f"Fault: {inc['fault_code']} — {inc['description']}\n\nManual answer:\n{manual['answer']}"
                    f"\n\nPast repairs:\n{hist_txt}",
                    kind="agent",
                )
                return {"diagnosis": d, "trace": state["trace"] + ["diagnose(llm)"]}
            except llm.LLMError:
                pass
        # Offline/rule-based diagnosis
        steps = []
        if not manual["refused"]:
            steps = [re.sub(r"^-\s*", "", line).strip() for line in manual["answer"].split("\n")
                     if line.strip().startswith("-") and "Safety:" not in line]
        causes = [f"Same fix worked before: {h['resolution']} (incident #{h['incident_id']})" for h in history[:2]]
        if not manual["refused"] and (m := re.search(r"Likely causes?:\s*(.+)", manual["answer"])):
            causes.insert(0, f"Manual: {m.group(1).strip()}")
        texts = steps + [h["resolution"] for h in history]
        # Part numbers such as "VM-CF-20" or "HP-SK-200" (not fault codes such as E-217)
        parts = sorted({p for s in texts for p in re.findall(r"\b[A-Z]{2,}-[A-Z]{2,}-\d+\b", s)})
        est = round(sum(h["repair_minutes"] for h in history) / len(history)) if history else 60
        conf = "high" if steps and history else "medium" if (steps or history) else "low"
        return {"diagnosis": {"likely_causes": causes or ["Unknown — needs expert inspection"],
                              "steps": steps or [h["resolution"] for h in history] or
                              ["Inspect machine with supervisor; no matching manual section found."],
                              "parts": parts, "estimated_minutes": est, "confidence": conf},
                "trace": state["trace"] + ["diagnose(rule)"]}

    def draft_work_order(state: AgentState) -> AgentState:
        inc, m, d, manual = state["incident"], state["machine"], state["diagnosis"], state["manual"]
        draft: dict[str, Any] = {
            "title": f"[{inc['fault_code']}] {m['name']} — {inc['description'][:60]}",
            "machine": m,
            "summary": inc["description"],
            "likely_causes": d.get("likely_causes", []),
            "steps": d.get("steps", []),
            "parts": d.get("parts", []),
            "estimated_minutes": d.get("estimated_minutes", 60),
            "confidence": d.get("confidence", "low"),
            "safety_warning": manual.get("safety_warning"),
            "citations": manual.get("citations", []),
            "similar_incidents": state["history"],
            "needs_expert": manual["refused"] and not state["history"],
            "generated_by": "FactoryMind agent (draft — requires supervisor approval)",
        }
        return {"draft": draft, "trace": state["trace"] + ["draft_work_order"]}

    g = StateGraph(AgentState)
    for name, fn in [("load_incident", load_incident), ("check_history", check_history),
                     ("search_manual", search_manual), ("diagnose", diagnose),
                     ("draft_work_order", draft_work_order)]:
        g.add_node(name, fn)
    g.set_entry_point("load_incident")
    g.add_edge("load_incident", "check_history")
    g.add_edge("check_history", "search_manual")
    g.add_edge("search_manual", "diagnose")
    g.add_edge("diagnose", "draft_work_order")
    g.add_edge("draft_work_order", END)
    return g.compile()


def run_agent(db: Session, incident_id: int) -> AgentState:
    return build_graph(db).invoke({"incident_id": incident_id, "trace": []})
