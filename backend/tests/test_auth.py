from app.core.security import hash_password, verify_password


def test_password_hash_roundtrip():
    h = hash_password("S3cret!pass")
    assert h != "S3cret!pass"
    assert verify_password("S3cret!pass", h)
    assert not verify_password("wrong", h)


def test_login_wrong_password(client):
    r = client.post("/auth/login", data={"username": "tech@factorymind.local", "password": "nope"})
    assert r.status_code == 401


def test_me_requires_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_me(client, tech):
    r = client.get("/auth/me", headers=tech)
    assert r.json()["role"] == "technician"


def test_role_hierarchy(client, tech, sup, admin):
    # analytics: supervisor+
    assert client.get("/analytics/downtime", headers=tech).status_code == 403
    assert client.get("/analytics/downtime", headers=sup).status_code == 200
    # user management: admin only
    assert client.get("/auth/users", headers=sup).status_code == 403
    assert client.get("/auth/users", headers=admin).status_code == 200


def test_admin_creates_user(client, admin):
    r = client.post("/auth/users", headers=admin, json={"name": "New Tech", "email": "new@x.com",
                                                        "password": "Password123", "role": "technician"})
    assert r.status_code == 201
    dup = client.post("/auth/users", headers=admin, json={"name": "Dup", "email": "NEW@x.com",
                                                          "password": "Password123", "role": "technician"})
    assert dup.status_code == 409
