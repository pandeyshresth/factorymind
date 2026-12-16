"""Reliability metrics.

MTTR = total repair time / number of repairs
MTBF = total operating (up) time / number of failures
Availability = uptime / (uptime + downtime)
Pareto = kaunse fault codes sabse zyada downtime ka kaaran hain (80/20 rule)

Note: AI4I dataset me time/machine ID nahi hai, isliye ye numbers synthetic repair logs
(scripts/seed.py) se aate hain. Dashboard pe "simulated data" label dikhaya jata hai.
"""
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Incident, Machine, utcnow


def _window(days: int, end: datetime | None = None) -> tuple[datetime, datetime]:
    end = end or utcnow()
    return end - timedelta(days=days), end


def _overlap_minutes(a0: datetime, a1: datetime, b0: datetime, b1: datetime) -> float:
    lo, hi = max(a0, b0), min(a1, b1)
    return max(0.0, (hi - lo).total_seconds() / 60)


def _incidents(db: Session, start: datetime, end: datetime, machine_id: int | None = None):
    q = (select(Incident, Machine).join(Machine, Machine.id == Incident.machine_id)
         .where(Incident.started_at < end)
         .where((Incident.resolved_at.is_(None)) | (Incident.resolved_at > start)))
    if machine_id:
        q = q.where(Incident.machine_id == machine_id)
    return db.execute(q).all()


def reliability(db: Session, days: int = 90, end: datetime | None = None) -> dict:
    start, end = _window(days, end)
    machines = db.execute(select(Machine)).scalars().all()
    rows = _incidents(db, start, end)
    per: dict[int, dict] = {m.id: {"machine_id": m.id, "name": m.name, "type": m.type, "failures": 0,
                                   "repairs": 0, "repair_minutes": 0.0, "downtime_minutes": 0.0}
                            for m in machines}
    for inc, m in rows:
        p = per[m.id]
        stop = inc.resolved_at or end
        p["downtime_minutes"] += _overlap_minutes(inc.started_at, stop, start, end)
        if start <= inc.started_at < end:
            p["failures"] += 1
            if inc.resolved_at:
                p["repairs"] += 1
                p["repair_minutes"] += (inc.resolved_at - inc.started_at).total_seconds() / 60

    window_min = (end - start).total_seconds() / 60
    out = []
    for p in per.values():
        up = max(0.0, window_min - p["downtime_minutes"])
        p["mttr_hours"] = round(p["repair_minutes"] / p["repairs"] / 60, 2) if p["repairs"] else None
        p["mtbf_hours"] = round(up / p["failures"] / 60, 1) if p["failures"] else None
        p["availability_pct"] = round(100 * up / window_min, 2) if window_min else None
        p["downtime_hours"] = round(p["downtime_minutes"] / 60, 2)
        p.pop("repair_minutes")
        p.pop("downtime_minutes")
        out.append(p)

    tot_f = sum(p["failures"] for p in out)
    tot_r = sum(p["repairs"] for p in out)
    tot_rep_min = sum((p["mttr_hours"] or 0) * 60 * p["repairs"] for p in out)
    tot_down = sum(p["downtime_hours"] for p in out) * 60
    tot_up = window_min * len(out) - tot_down
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "fleet": {
            "machines": len(out),
            "failures": tot_f,
            "mttr_hours": round(tot_rep_min / tot_r / 60, 2) if tot_r else None,
            "mtbf_hours": round(tot_up / tot_f / 60, 1) if tot_f else None,
            "availability_pct": round(100 * tot_up / (window_min * len(out)), 2) if out else None,
            "downtime_hours": round(tot_down / 60, 1),
            "open_incidents": sum(1 for inc, _ in rows if inc.resolved_at is None),
        },
        "machines": sorted(out, key=lambda p: -p["downtime_hours"]),
        "data_note": "Repair logs are synthetic/simulated for demo purposes.",
    }


def downtime_series(db: Session, days: int = 90, bucket: str = "week", end: datetime | None = None) -> list[dict]:
    start, end = _window(days, end)
    step = timedelta(days=7 if bucket == "week" else 1)
    buckets = []
    t = start
    while t < end:
        buckets.append([t, min(t + step, end), 0.0, 0])
        t += step
    for inc, _ in _incidents(db, start, end):
        stop = inc.resolved_at or end
        for b in buckets:
            b[2] += _overlap_minutes(inc.started_at, stop, b[0], b[1])
            if b[0] <= inc.started_at < b[1]:
                b[3] += 1
    return [{"period": b[0].date().isoformat(), "downtime_hours": round(b[2] / 60, 2), "incidents": b[3]}
            for b in buckets]


def pareto(db: Session, days: int = 90, end: datetime | None = None) -> list[dict]:
    start, end = _window(days, end)
    agg: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])
    for inc, _ in _incidents(db, start, end):
        if not (start <= inc.started_at < end):
            continue
        stop = inc.resolved_at or end
        agg[inc.fault_code][0] += 1
        agg[inc.fault_code][1] += (stop - inc.started_at).total_seconds() / 3600
    total = sum(v[1] for v in agg.values()) or 1
    rows, cum = [], 0.0
    for code, (count, hours) in sorted(agg.items(), key=lambda kv: -kv[1][1]):
        cum += hours
        rows.append({"fault_code": code, "count": int(count), "downtime_hours": round(hours, 2),
                     "cumulative_pct": round(100 * cum / total, 1)})
    return rows
