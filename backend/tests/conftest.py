"""Test setup: temporary SQLite DB + freshly trained model, offline LLM mode."""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="fm_test_")
os.environ.update({
    # CI me Postgres+pgvector pe chalane ke liye TEST_DATABASE_URL set karo
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db"),
    "MODEL_DIR": f"{_tmp}/model",
    "UPLOAD_DIR": f"{_tmp}/uploads",
    "LLM_PROVIDER": "offline",
    "EMBEDDING_PROVIDER": "hashing",
    "JWT_SECRET": "test-secret-that-is-long-enough-for-hs256-0000",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def seeded():
    seed(reset=True)
    yield


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, email, pw):
    r = client.post("/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def tech(client):
    return _login(client, "tech@factorymind.local", "Tech@12345")


@pytest.fixture(scope="session")
def sup(client):
    return _login(client, "supervisor@factorymind.local", "Super@12345")


@pytest.fixture(scope="session")
def admin(client):
    return _login(client, "admin@factorymind.local", "Admin@12345")
