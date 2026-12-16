"""Demo data: users, machines, manuals, 180 days of synthetic repair logs, sensor history.

Run (from the backend/ folder):  python -m app.seed            # no reset, only creates what is missing
                                 python -m app.seed --reset    # drop all tables and start fresh
ALL REPAIR LOGS ARE SYNTHETIC (AI4I has no timestamps or machine IDs).
"""
import argparse
import random
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from app.analytics.alerts import process_readings
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import Document, Incident, Machine, SensorReading, User, WorkOrder, utcnow
from app.db.session import Base, SessionLocal, engine
from app.ml import predict as ml
from app.rag.ingest import ingest_document

ROOT = Path(__file__).resolve().parents[2]
MANUALS = ROOT / "data" / "manuals"

USERS = [("Asha Admin", "admin@factorymind.local", "Admin@12345", "admin"),
         ("Suresh Supervisor", "supervisor@factorymind.local", "Super@12345", "supervisor"),
         ("Tarun Technician", "tech@factorymind.local", "Tech@12345", "technician")]

MACHINES = [("CNC-01", "cnc_mill", "Line A"), ("CNC-02", "cnc_mill", "Line A"), ("CNC-03", "cnc_mill", "Line B"),
            ("CNC-04", "cnc_mill", "Line B"), ("PRESS-01", "hydraulic_press", "Press Shop"),
            ("PRESS-02", "hydraulic_press", "Press Shop"), ("CONV-01", "conveyor", "Packing"),
            ("CONV-02", "conveyor", "Packing")]

MANUAL_FILES = [("cnc_mill_vm500.md", "VM-500 CNC Mill Manual", "cnc_mill"),
                ("hydraulic_press_hp200.md", "HP-200 Hydraulic Press Manual", "hydraulic_press"),
                ("conveyor_cx100.md", "CX-100 Conveyor Guide", "conveyor")]

# (fault_code, description templates, resolution templates, repair minutes range, weight)
FAULTS = {
    "cnc_mill": [
        ("E-217", ["Spindle overload alarm, chatter marks on part", "Load meter above 120% during roughing"],
         ["Replaced worn end mill, reduced feed 20%", "Replaced tool (flank wear 0.3mm), increased coolant flow"],
         (30, 90), 5),
        ("E-101", ["Spindle overheat alarm E-101 after long run", "Spindle housing very hot, machine stopped"],
         ["Cleaned chiller filter and topped up chiller coolant", "Chiller fan was blocked, cleaned condenser fins"],
         (60, 180), 3),
        ("E-305", ["Heat dissipation alarm, cabinet hot", "E-305 alarm at low rpm heavy cut"],
         ["Replaced failed cabinet fan VM-FAN-12", "Cleaned heat exchanger fins, corrected coolant concentration"],
         (45, 150), 2),
        ("E-410", ["Low coolant alarm, pump whining"], ["Refilled coolant tank, fixed loose hose clamp"], (15, 45), 2),
        ("E-520", ["Z axis servo alarm, following error"], ["Ran way-lube cycle, removed chips from way cover"],
         (40, 240), 1),
    ],
    "hydraulic_press": [
        ("HP-01", ["Press not reaching tonnage, gauge 160 bar"], ["Cleaned suction strainer, topped up ISO VG 46 oil",
                                                                 "Replaced cylinder seals kit HP-SK-200"], (60, 300), 3),
        ("HP-03", ["Oil temperature alarm HP-03, slow ram"], ["Cleaned oil cooler fins, cooler fan restarted"],
         (45, 120), 2),
        ("HP-07", ["Oil leak near cylinder fitting"], ["Replaced damaged hose with same pressure rating"], (30, 120), 2),
    ],
    "conveyor": [
        ("CV-02", ["Belt slipping under load, squealing"], ["Adjusted take-up tension, cleaned drive pulley"],
         (20, 60), 3),
        ("CV-05", ["Motor overload relay tripped"], ["Replaced seized idler roller, reset overload"], (30, 120), 2),
        ("CV-09", ["Belt mistracking, product jam at transfer"], ["Adjusted tracking idler, cleared jam"],
         (15, 60), 2),
    ],
}

# Some machines are "weak" so that the dashboard shows a pattern
FAILURE_RATE_PER_DAY = {"CNC-02": 0.12, "PRESS-01": 0.08, "CNC-03": 0.06}


def seed(reset: bool = False, days: int = 180, rng_seed: int = 7) -> None:
    rnd = random.Random(rng_seed)
    if engine.dialect.name == "postgresql":
        from sqlalchemy import text
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for name, email, pw, role in USERS:
            if not db.execute(select(User).where(User.email == email)).first():
                db.add(User(name=name, email=email, password_hash=hash_password(pw), role=role))
        if not db.execute(select(Machine)).first():
            now = utcnow()
            for name, typ, loc in MACHINES:
                db.add(Machine(name=name, type=typ, location=loc, commissioned_at=now - timedelta(days=900)))
        db.commit()

        admin = db.execute(select(User).where(User.role == "admin")).scalars().first()
        tech = db.execute(select(User).where(User.role == "technician")).scalars().first()
        sup = db.execute(select(User).where(User.role == "supervisor")).scalars().first()

        for fname, title, mtype in MANUAL_FILES:
            if not db.execute(select(Document).where(Document.filename == fname)).first():
                doc = Document(title=title, filename=fname, machine_type=mtype, uploaded_by=admin.id)
                db.add(doc)
                db.flush()
                n = ingest_document(db, doc, MANUALS / fname)
                print(f"  ingested {fname}: {n} chunks")

        machines = db.execute(select(Machine)).scalars().all()
        if not db.execute(select(Incident)).first():
            now = utcnow()
            count = 0
            for m in machines:
                rate = FAILURE_RATE_PER_DAY.get(m.name, 0.035)
                for d in range(days, 0, -1):
                    if rnd.random() >= rate:
                        continue
                    faults = FAULTS[m.type]
                    code, descs, fixes, (lo, hi), _ = rnd.choices(faults, weights=[f[4] for f in faults])[0]
                    start = now - timedelta(days=d, hours=rnd.randint(0, 20), minutes=rnd.randint(0, 59))
                    dur = rnd.randint(lo, hi)
                    inc = Incident(machine_id=m.id, fault_code=code, description=rnd.choice(descs),
                                   reported_by=tech.id, source="seed", started_at=start,
                                   resolved_at=start + timedelta(minutes=dur), resolution=rnd.choice(fixes))
                    db.add(inc)
                    db.flush()
                    db.add(WorkOrder(incident_id=inc.id, status="done", created_by=tech.id, approved_by=sup.id,
                                     draft={"title": f"[{code}] {m.name}", "steps": [inc.resolution],
                                            "generated_by": "seed (historical)"},
                                     created_at=start, updated_at=inc.resolved_at))
                    count += 1
            # 2 open incidents for the demo
            for name, code, desc in [("CNC-02", "E-217", "Spindle overload alarm again, chatter on finishing pass"),
                                     ("CONV-01", "CV-02", "Belt slipping when fully loaded")]:
                m = next(x for x in machines if x.name == name)
                db.add(Incident(machine_id=m.id, fault_code=code, description=desc, reported_by=tech.id,
                                source="manual", started_at=now - timedelta(hours=2)))
            db.commit()
            print(f"  created {count} historical incidents (synthetic)")

        if not db.execute(select(SensorReading)).first():
            try:
                ml.model_info()
            except ml.ModelNotTrained:
                from app.ml.train import main as train
                real = Path(__file__).resolve().parents[2] / "data" / "ai4i2020.csv"
                if real.exists():
                    print("  training model (real UCI AI4I 2020 data)...")
                    train(str(real), False, get_settings().model_dir)
                else:
                    print("  training model (synthetic AI4I-like data)...")
                    train(None, True, get_settings().model_dir)
                ml.reload()
            seed_sensor_history(db, machines, rnd)
    print("Seed done. Logins:")
    for _name, email, pw, role in USERS:
        print(f"  {role:<11} {email} / {pw}")


def make_reading(machine: Machine, t, wear: float, rnd: random.Random, degraded: bool) -> SensorReading:
    air = 300 + rnd.gauss(0, 1.5)
    proc = air + 10 + rnd.gauss(0, 0.8)
    rpm = max(1300, rnd.gauss(1540, 70))
    torque = max(5, 40 * 1540 / rpm + rnd.gauss(0, 3))
    if degraded:  # high torque + high wear -> overstrain risk
        torque += 14
        rpm -= 90
    return SensorReading(machine_id=machine.id, ts=t, product_type="L" if "CNC" in machine.name else "M",
                         air_temp=round(air, 1), process_temp=round(proc, 1), rpm=round(rpm),
                         torque=round(torque, 1), tool_wear=round(wear))


def seed_sensor_history(db, machines, rnd: random.Random, hours: int = 48) -> None:
    now = utcnow()
    for m in machines:
        degraded = m.name == "CNC-02"
        wear = rnd.randint(10, 60) if not degraded else 140
        batch = []
        for h in range(hours * 2, 0, -1):  # har 30 min
            wear += 1.0
            batch.append(make_reading(m, now - timedelta(minutes=30 * h), wear, rnd, degraded and h < 30))
        db.add_all(batch)
        res = process_readings(db, batch)
        print(f"  {m.name}: {len(batch)} readings, {len(res['alerts'])} alerts")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    seed(ap.parse_args().reset)
