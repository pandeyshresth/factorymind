from datetime import datetime

import pytest

from app.analytics.ask_data import UnsafeSQL, validate_sql
from app.analytics.metrics import pareto, reliability
from app.db.models import Base, Incident, Machine
from app.ml.features import FEATURES, LEAKY_COLUMNS


def test_mttr_mtbf_by_hand():
    """Numbers checked by hand: 1 machine, 10-day window, 2 failures (1h + 3h)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    end = datetime(2026, 1, 11)
    with Session(eng) as db:
        m = Machine(name="M1", type="cnc_mill", location="x")
        db.add(m)
        db.flush()
        db.add_all([
            Incident(machine_id=m.id, fault_code="A", description="a", started_at=datetime(2026, 1, 3),
                     resolved_at=datetime(2026, 1, 3, 1)),
            Incident(machine_id=m.id, fault_code="B", description="b", started_at=datetime(2026, 1, 7),
                     resolved_at=datetime(2026, 1, 7, 3)),
        ])
        db.commit()
        r = reliability(db, days=10, end=end)
        f = r["fleet"]
        assert f["failures"] == 2
        assert f["mttr_hours"] == 2.0                     # (1 + 3) / 2
        assert f["downtime_hours"] == 4.0
        assert f["mtbf_hours"] == round((240 - 4) / 2, 1)  # uptime / failures = 118
        assert f["availability_pct"] == round(100 * 236 / 240, 2)
        p = pareto(db, days=10, end=end)
        assert p[0]["fault_code"] == "B" and p[-1]["cumulative_pct"] == 100.0


@pytest.mark.parametrize("sql", [
    "DELETE FROM incidents",
    "SELECT * FROM users",
    "SELECT * FROM incidents; DROP TABLE users",
    "SELECT password_hash FROM users JOIN incidents ON 1=1",
    "UPDATE machines SET name='x'",
    "SELECT pg_sleep(10)",
    "WITH x AS (SELECT * FROM audit_logs) SELECT * FROM x",
])
def test_unsafe_sql_blocked(sql):
    with pytest.raises(UnsafeSQL):
        validate_sql(sql)


def test_limit_enforced():
    out = validate_sql("SELECT * FROM incidents")
    assert "LIMIT 200" in out.upper()
    assert "LIMIT 5" in validate_sql("SELECT * FROM incidents LIMIT 5").upper()
    assert "LIMIT 200" in validate_sql("SELECT * FROM incidents LIMIT 99999").upper()


def test_ask_data_endpoint(client, sup, tech):
    assert client.post("/analytics/ask", headers=tech, json={"question": "top 5 machines by downtime"}).status_code == 403
    r = client.post("/analytics/ask", headers=sup, json={"question": "top 5 machines by downtime"}).json()
    assert r["ok"] and r["columns"] == ["machine", "downtime_hours"] and len(r["rows"]) <= 5
    assert r["chart"]["type"] == "bar"


def test_no_leaky_features():
    assert not set(LEAKY_COLUMNS) & set(FEATURES)


def test_model_report_and_risk(client, tech):
    info = client.get("/ml/model", headers=tech).json()
    xgb = info["test"]["xgboost"]
    assert xgb["recall"] > 0.4 and xgb["pr_auc"] > 0.4
    # accuracy trap: "always no failure" already ~96% accurate
    assert info["test"]["always_no_failure_accuracy"] > 0.9
    overview = client.get("/risk/overview", headers=tech).json()
    assert overview[0]["name"] == "CNC-02" and overview[0]["risk"] > 0.5
    assert overview[0]["top_factors"]


def test_sensor_ingest_creates_prediction(client, sup, tech):
    reading = {"machine_id": 3, "product_type": "L", "air_temp": 300.1, "process_temp": 310.2, "rpm": 1500,
               "torque": 40.0, "tool_wear": 10}
    assert client.post("/sensors/ingest", headers=tech, json={"readings": [reading]}).status_code == 403
    r = client.post("/sensors/ingest", headers=sup, json={"readings": [reading]}).json()
    assert r["stored"] == 1 and r["predictions"][0]["risk"] < 0.5
    bad = dict(reading, torque=75, tool_wear=240, rpm=1250)
    r2 = client.post("/sensors/ingest", headers=sup, json={"readings": [bad]}).json()
    assert r2["predictions"][0]["risk"] > 0.5
    assert client.get("/machines/3/risk", headers=tech).json()["latest"]["risk"] > 0.5


def test_dashboard_payload(client, sup):
    d = client.get("/analytics/downtime?days=90", headers=sup).json()
    assert d["fleet"]["machines"] == 8 and d["series"] and d["pareto"]
    assert d["machines"][0]["downtime_hours"] >= d["machines"][-1]["downtime_hours"]


def test_unknown_machine_rejected(client, sup):
    r = client.post("/sensors/ingest", headers=sup, json={"readings": [{"machine_id": 999, "air_temp": 300,
                    "process_temp": 310, "rpm": 1500, "torque": 40, "tool_wear": 5}]})
    assert r.status_code == 404
