from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.alerts import process_readings
from app.api.schemas import MachineOut, SensorBatch, WorkOrderOut
from app.core.deps import audit, get_current_user, require_role
from app.db.models import Alert, Incident, Machine, Prediction, SensorReading, User, WorkOrder, utcnow
from app.db.session import get_db
from app.ml import predict as ml

router = APIRouter(tags=["machines, sensors & alerts"])


@router.get("/machines", response_model=list[MachineOut])
def list_machines(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.execute(select(Machine).order_by(Machine.id)).scalars().all()


@router.post("/sensors/ingest")
def ingest(batch: SensorBatch, db: Session = Depends(get_db), user: User = Depends(require_role("supervisor"))):
    ids = {r.machine_id for r in batch.readings}
    found = set(db.execute(select(Machine.id).where(Machine.id.in_(ids))).scalars())
    if missing := ids - found:
        raise HTTPException(404, f"Unknown machine ids: {sorted(missing)}")
    rows = [SensorReading(**(r.model_dump() | {"ts": r.ts.replace(tzinfo=None) if r.ts else utcnow()}))
            for r in batch.readings]
    db.add_all(rows)
    return process_readings(db, rows)


@router.get("/machines/{machine_id}/risk")
def machine_risk(machine_id: int, history: int = Query(48, le=1000), db: Session = Depends(get_db),
                 _: User = Depends(get_current_user)):
    if not db.get(Machine, machine_id):
        raise HTTPException(404, "Machine not found")
    preds = db.execute(select(Prediction).where(Prediction.machine_id == machine_id)
                       .order_by(Prediction.ts.desc()).limit(history)).scalars().all()
    latest_reading = db.execute(select(SensorReading).where(SensorReading.machine_id == machine_id)
                                .order_by(SensorReading.ts.desc()).limit(1)).scalar_one_or_none()
    return {
        "machine_id": machine_id,
        "latest": ({"ts": preds[0].ts, "risk": preds[0].risk, "top_factors": preds[0].top_factors,
                    "model_version": preds[0].model_version} if preds else None),
        "latest_reading": ({k: getattr(latest_reading, k) for k in
                            ["ts", "air_temp", "process_temp", "rpm", "torque", "tool_wear"]}
                           if latest_reading else None),
        "history": [{"ts": p.ts, "risk": p.risk} for p in reversed(preds)],
    }


@router.get("/risk/overview")
def risk_overview(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    out = []
    for m in db.execute(select(Machine).order_by(Machine.id)).scalars():
        p = db.execute(select(Prediction).where(Prediction.machine_id == m.id)
                       .order_by(Prediction.ts.desc()).limit(1)).scalar_one_or_none()
        out.append({"machine_id": m.id, "name": m.name, "type": m.type, "location": m.location,
                    "risk": p.risk if p else None, "top_factors": p.top_factors if p else [],
                    "ts": p.ts if p else None})
    return sorted(out, key=lambda r: -(r["risk"] or 0))


@router.get("/ml/model")
def model_info(_: User = Depends(get_current_user)):
    try:
        return ml.model_info()
    except ml.ModelNotTrained as e:
        raise HTTPException(404, str(e)) from e


@router.get("/alerts")
def list_alerts(only_open: bool = True, limit: int = Query(50, le=500), db: Session = Depends(get_db),
                _: User = Depends(get_current_user)):
    q = select(Alert, Machine.name).join(Machine, Machine.id == Alert.machine_id).order_by(Alert.ts.desc()).limit(limit)
    if only_open:
        q = q.where(Alert.acknowledged.is_(False))
    return [{"id": a.id, "machine_id": a.machine_id, "machine": name, "ts": a.ts, "kind": a.kind,
             "message": a.message, "details": a.details, "acknowledged": a.acknowledged}
            for a, name in db.execute(q).all()]


@router.post("/alerts/{alert_id}/ack")
def ack_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("supervisor"))):
    a = db.get(Alert, alert_id)
    if not a:
        raise HTTPException(404, "Alert not found")
    a.acknowledged = True
    audit(db, user, "alert_ack", alert_id=a.id)
    db.commit()
    return {"ok": True}


@router.post("/alerts/{alert_id}/work-order", response_model=WorkOrderOut, status_code=201)
def alert_to_work_order(alert_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("supervisor"))):
    """Main demo loop: sensor alert -> incident -> agent draft (fix from the manual) -> approval."""
    from app.agents.maintenance_agent import run_agent

    a = db.get(Alert, alert_id)
    if not a:
        raise HTTPException(404, "Alert not found")
    factors = a.details.get("top_factors", []) or a.details.get("anomalies", [])
    labels = [f.get("label") or f.get("signal") for f in factors]
    fault = "OVERSTRAIN" if any("overstrain" in (lbl or "").lower() or "torque" in (lbl or "").lower() for lbl in labels) \
        else "HEAT_DISSIPATION" if any("temp" in (lbl or "").lower() for lbl in labels) \
        else "TOOL_WEAR" if any("wear" in (lbl or "").lower() for lbl in labels) else "SENSOR_ALERT"
    desc = f"Predictive alert: {a.message}. Check {', '.join(filter(None, labels)) or 'machine'}."
    inc = Incident(machine_id=a.machine_id, fault_code=fault, description=desc, reported_by=user.id,
                   source="sensor_alert", started_at=utcnow() - timedelta(seconds=1))
    db.add(inc)
    db.flush()
    state = run_agent(db, inc.id)
    wo = WorkOrder(incident_id=inc.id, draft=state["draft"] | {"agent_trace": state["trace"], "alert_id": a.id},
                   status="pending_approval", created_by=user.id)
    a.acknowledged = True
    db.add(wo)
    db.flush()
    audit(db, user, "alert_to_work_order", alert_id=a.id, incident_id=inc.id, work_order_id=wo.id)
    db.commit()
    return wo
