import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + os.path.join(_tmp, "test.db").replace("\\", "/")
os.environ["SEED_CALLS"] = "40"
os.environ["DEMO_MODE"] = "true"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ.pop("GROQ_API_KEY", None)
os.environ.pop("SARVAM_API_KEY", None)

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def _demo(client, role):
    r = client.post("/api/auth/demo", json={"role": role})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return _demo(client, "admin")


@pytest.fixture(scope="session")
def supervisor(client):
    return _demo(client, "supervisor")


@pytest.fixture(scope="session")
def agent(client):
    return _demo(client, "agent")
