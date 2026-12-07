import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + os.path.join(_tmp, "test.db").replace("\\", "/")
os.environ["SEED_CALLS"] = "40"
os.environ["SEED_DEMO"] = "true"
os.environ.pop("GROQ_API_KEY", None)
os.environ.pop("SARVAM_API_KEY", None)

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c
