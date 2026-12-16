"""On each sensor reading: predict risk, check for anomalies and raise alerts."""
from datetime import timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Alert, Prediction, SensorReading, utcnow
from app.ml import predict as ml

SIGNALS = ["air_temp", "process_temp", "rpm", "torque", "tool_wear"]
Z_LIMIT = 3.5
DEDUPE = timedelta(hours=4)


def _recent_alert(db: Session, machine_id: int, kind: str, ts=None) -> bool:
    """Is there already an alert of this kind for this machine in the last 4 hours? (prevents alert spam)"""
    ts = ts or utcnow()
    return db.execute(select(Alert.id).where(Alert.machine_id == machine_id, Alert.kind == kind,
                                             Alert.ts >= ts - DEDUPE, Alert.ts <= ts).limit(1)).first() is not None


def anomaly_check(db: Session, r: SensorReading) -> list[dict]:
    """Robust z-score (median/MAD) against the last 100 readings. tool_wear is skipped (it only ever grows)."""
    hist = db.execute(select(SensorReading).where(SensorReading.machine_id == r.machine_id,
                                                  SensorReading.id != r.id)
                      .order_by(SensorReading.ts.desc()).limit(100)).scalars().all()
    if len(hist) < 20:
        return []
    out = []
    for sig in SIGNALS[:-1]:
        vals = np.array([getattr(h, sig) for h in hist], dtype=float)
        med = float(np.median(vals))
        mad = float(np.median(np.abs(vals - med))) * 1.4826 or float(vals.std()) or 1.0
        z = (getattr(r, sig) - med) / mad
        if abs(z) >= Z_LIMIT:
            out.append({"signal": sig, "value": round(getattr(r, sig), 2), "median": round(med, 2), "z": round(z, 1)})
    return out


def process_readings(db: Session, readings: list[SensorReading]) -> dict:
    s = get_settings()
    db.flush()
    try:
        preds = ml.predict([{k: getattr(r, k) for k in SIGNALS + ["product_type"]} for r in readings])
    except ml.ModelNotTrained:
        preds = [None] * len(readings)
    alerts = []
    for r, p in zip(readings, preds):
        if p:
            db.add(Prediction(machine_id=r.machine_id, ts=r.ts, risk=p["risk"], top_factors=p["top_factors"],
                              model_version=p["model_version"]))
            if p["risk"] >= s.risk_alert_threshold and not _recent_alert(db, r.machine_id, "high_risk", r.ts):
                why = ", ".join(f["label"] for f in p["top_factors"]) or "multiple factors"
                a = Alert(machine_id=r.machine_id, ts=r.ts, kind="high_risk",
                          message=f"Failure risk {p['risk']:.0%} — main reasons: {why}",
                          details={"risk": p["risk"], "top_factors": p["top_factors"]})
                db.add(a)
                db.flush()
                alerts.append(a)
        anomalies = anomaly_check(db, r)
        if anomalies and not _recent_alert(db, r.machine_id, "anomaly", r.ts):
            a = Alert(machine_id=r.machine_id, ts=r.ts, kind="anomaly",
                      message="Unusual sensor values: " + ", ".join(f"{x['signal']} (z={x['z']})" for x in anomalies),
                      details={"anomalies": anomalies})
            db.add(a)
            db.flush()
            alerts.append(a)
    db.commit()
    return {"stored": len(readings), "predictions": [p for p in preds if p],
            "alerts": [{"id": a.id, "machine_id": a.machine_id, "kind": a.kind, "message": a.message} for a in alerts],
            "model_loaded": any(preds)}
