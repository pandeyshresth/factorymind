"""Main loop: incident -> agent draft -> supervisor approve -> technician done -> dashboard."""


def test_full_work_order_flow(client, tech, sup):
    inc = client.post("/incidents", headers=tech, json={"machine_id": 2, "fault_code": "e-217",
                                                        "description": "Spindle overload, chatter marks"}).json()
    assert inc["fault_code"] == "E-217"
    wo = client.post("/work-orders/draft", headers=tech, json={"incident_id": inc["id"]}).json()
    assert wo["status"] == "pending_approval"
    d = wo["draft"]
    assert d["steps"] and d["citations"] and d["similar_incidents"]
    assert d["agent_trace"][0] == "load_incident" and d["agent_trace"][-1] == "draft_work_order"

    # technician cannot start before approval, and cannot approve
    assert client.post(f"/work-orders/{wo['id']}/status", headers=tech, json={"status": "done"}).status_code == 409
    assert client.post(f"/work-orders/{wo['id']}/approve", headers=tech).status_code == 403

    ok = client.post(f"/work-orders/{wo['id']}/approve", headers=sup, json={"note": "go ahead"}).json()
    assert ok["status"] == "approved"
    # double approval blocked
    assert client.post(f"/work-orders/{wo['id']}/approve", headers=sup).status_code == 409

    client.post(f"/work-orders/{wo['id']}/status", headers=tech, json={"status": "in_progress"})
    done = client.post(f"/work-orders/{wo['id']}/status", headers=tech,
                       json={"status": "done", "resolution": "Replaced end mill"}).json()
    assert done["status"] == "done"
    resolved = client.get("/incidents?status=resolved&machine_id=2", headers=tech).json()
    assert any(i["id"] == inc["id"] and i["resolution"] == "Replaced end mill" for i in resolved)


def test_reject_flow(client, tech, sup):
    inc = client.post("/incidents", headers=tech, json={"machine_id": 5, "description": "Press not reaching tonnage"}).json()
    wo = client.post("/work-orders/draft", headers=tech, json={"incident_id": inc["id"]}).json()
    r = client.post(f"/work-orders/{wo['id']}/reject", headers=sup, json={"note": "check pump first"}).json()
    assert r["status"] == "rejected" and r["review_note"] == "check pump first"


def test_unknown_problem_flags_expert(client, tech):
    inc = client.post("/incidents", headers=tech, json={"machine_id": 7, "description": "Strange purple smoke and music"}).json()
    wo = client.post("/work-orders/draft", headers=tech, json={"incident_id": inc["id"]}).json()
    assert wo["draft"]["confidence"] in {"low", "medium"}


def test_alert_to_work_order(client, sup):
    alerts = client.get("/alerts", headers=sup).json()
    high = [a for a in alerts if a["kind"] == "high_risk"]
    assert high, "seeded degraded machine should raise a high-risk alert"
    wo = client.post(f"/alerts/{high[0]['id']}/work-order", headers=sup).json()
    assert wo["status"] == "pending_approval" and wo["draft"]["alert_id"] == high[0]["id"]
