from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.maintenance_agent import run_agent
from app.api.schemas import DraftIn, IncidentIn, IncidentOut, ResolveIn, ReviewIn, StatusIn, WorkOrderOut
from app.core.deps import ROLE_RANK, audit, get_current_user, require_role
from app.db.models import Incident, Machine, User, WorkOrder, utcnow
from app.db.session import get_db

router = APIRouter(tags=["incidents & work orders"])


@router.post("/incidents", response_model=IncidentOut, status_code=201)
def create_incident(body: IncidentIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not db.get(Machine, body.machine_id):
        raise HTTPException(404, "Machine not found")
    inc = Incident(machine_id=body.machine_id, description=body.description,
                   fault_code=body.fault_code.strip().upper() or "UNKNOWN", reported_by=user.id, source="manual")
    db.add(inc)
    db.flush()
    audit(db, user, "incident_created", incident_id=inc.id)
    db.commit()
    return inc


@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(status: str = Query("all", pattern="^(all|open|resolved)$"), machine_id: int | None = None,
                   limit: int = Query(100, le=500), db: Session = Depends(get_db),
                   _: User = Depends(get_current_user)):
    q = select(Incident).order_by(Incident.started_at.desc()).limit(limit)
    if status == "open":
        q = q.where(Incident.resolved_at.is_(None))
    elif status == "resolved":
        q = q.where(Incident.resolved_at.is_not(None))
    if machine_id:
        q = q.where(Incident.machine_id == machine_id)
    return db.execute(q).scalars().all()


@router.post("/incidents/{incident_id}/resolve", response_model=IncidentOut)
def resolve_incident(incident_id: int, body: ResolveIn, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if inc.resolved_at:
        raise HTTPException(409, "Already resolved")
    inc.resolved_at, inc.resolution = utcnow(), body.resolution
    audit(db, user, "incident_resolved", incident_id=inc.id)
    db.commit()
    return inc


# ---------------- Work orders ----------------

@router.post("/work-orders/draft", response_model=WorkOrderOut, status_code=201)
def draft_work_order(body: DraftIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inc = db.get(Incident, body.incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    state = run_agent(db, inc.id)
    draft = state["draft"] | {"agent_trace": state.get("trace", [])}
    wo = WorkOrder(incident_id=inc.id, draft=draft, status="pending_approval", created_by=user.id)
    db.add(wo)
    db.flush()
    audit(db, user, "work_order_drafted", work_order_id=wo.id, incident_id=inc.id)
    db.commit()
    return wo


@router.get("/work-orders", response_model=list[WorkOrderOut])
def list_work_orders(status: str | None = None, limit: int = Query(100, le=500),
                     db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = select(WorkOrder).order_by(WorkOrder.created_at.desc()).limit(limit)
    if status:
        q = q.where(WorkOrder.status == status)
    return db.execute(q).scalars().all()


@router.get("/work-orders/{wo_id}", response_model=WorkOrderOut)
def get_work_order(wo_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    wo = db.get(WorkOrder, wo_id)
    if not wo:
        raise HTTPException(404, "Work order not found")
    return wo


def _review(wo_id: int, new_status: str, body: ReviewIn | None, db: Session, user: User) -> WorkOrder:
    body = body or ReviewIn()
    wo = db.get(WorkOrder, wo_id)
    if not wo:
        raise HTTPException(404, "Work order not found")
    if wo.status != "pending_approval":
        raise HTTPException(409, f"Work order is '{wo.status}', not pending approval")
    wo.status, wo.approved_by, wo.review_note = new_status, user.id, body.note
    audit(db, user, f"work_order_{new_status}", work_order_id=wo.id, note=body.note)
    db.commit()
    return wo


@router.post("/work-orders/{wo_id}/approve", response_model=WorkOrderOut)
def approve(wo_id: int, body: ReviewIn | None = None, db: Session = Depends(get_db),
            user: User = Depends(require_role("supervisor"))):
    return _review(wo_id, "approved", body, db, user)


@router.post("/work-orders/{wo_id}/reject", response_model=WorkOrderOut)
def reject(wo_id: int, body: ReviewIn | None = None, db: Session = Depends(get_db),
           user: User = Depends(require_role("supervisor"))):
    return _review(wo_id, "rejected", body, db, user)


ALLOWED_TRANSITIONS = {"approved": {"in_progress", "done"}, "in_progress": {"done"}}


@router.post("/work-orders/{wo_id}/status", response_model=WorkOrderOut)
def update_status(wo_id: int, body: StatusIn, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    wo = db.get(WorkOrder, wo_id)
    if not wo:
        raise HTTPException(404, "Work order not found")
    if body.status not in ALLOWED_TRANSITIONS.get(wo.status, set()):
        raise HTTPException(409, f"Cannot move from '{wo.status}' to '{body.status}' (approval required first)")
    wo.status = body.status
    if body.status == "done":
        inc = db.get(Incident, wo.incident_id)
        if inc and not inc.resolved_at:
            inc.resolved_at = utcnow()
            inc.resolution = body.resolution or "; ".join(wo.draft.get("steps", [])[:3]) or "Completed per work order"
    audit(db, user, "work_order_status", work_order_id=wo.id, status=body.status,
          is_supervisor=ROLE_RANK[user.role] >= 2)
    db.commit()
    return wo
