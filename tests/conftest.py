"""
Test setup: a throwaway SQLite DB (migrated with Alembic + seeded with Dhaka data),
SMS forced to demo mode and the LLM forced to the deterministic fallback so tests
never touch the network.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_tmp = tempfile.mkdtemp(prefix="lifelink-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["SMS_MODE"] = "demo"
# .env may hold the cloud database's admin password; tests always use the demo ones.
os.environ["SEED_ADMIN_PASSWORD"] = "Admin@12345"
os.environ["SEED_USER_PASSWORD"] = "Password@123"
os.environ["LLM_PROVIDER"] = "fallback"
os.environ["GEO_PROVIDER"] = "none"
for k in ("TEXTBELT_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"):
    os.environ.pop(k, None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.migrations import run_migrations  # noqa: E402
import seed as seed_module  # noqa: E402

assert engine.url.host in (None, "", "localhost", "127.0.0.1"), "tests must never run against a remote database"
run_migrations()

seed_module.seed(25)

ADMIN = ("admin@blooddonation.com", "Admin@12345")
DONOR = ("donor@example.com", "Password@123")
RECIPIENT = ("recipient@example.com", "Password@123")


# Record which (method, route) pairs the suite exercises; test_zz_route_coverage asserts all are hit.
COVERED = set()


@app.middleware("http")
async def _record_route(request, call_next):
    response = await call_next(request)
    route = request.scope.get("route")
    if route is not None:
        COVERED.add((request.method, getattr(route, "path", "")))
    return response


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, creds):
    r = client.post("/auth/login", json={"email": creds[0], "password": creds[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_h(client):
    return _login(client, ADMIN)


@pytest.fixture(scope="session")
def donor_h(client):
    return _login(client, DONOR)


@pytest.fixture(scope="session")
def recipient_h(client):
    return _login(client, RECIPIENT)


_counter = {"n": 0}


@pytest.fixture
def register(client):
    """Register a fresh user and return (headers, user_json)."""
    def _make(role="recipient", **extra):
        _counter["n"] += 1
        body = {"name": f"Test {role.title()} {_counter['n']}", "email": f"t{_counter['n']}.{role}@example.com",
                "password": "Str0ng-pass!", "role": role, **extra}
        if role == "donor":
            body.setdefault("blood_group", "O+")
        r = client.post("/auth/register", json=body)
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]
    return _make


@pytest.fixture
def approved_donor(client, admin_h, register):
    """A freshly registered donor, approved by admin, located in Dhanmondi."""
    def _make(blood_group="O+", lat=23.7465, lon=90.3760, phone="01711000000"):
        h, user = register("donor", blood_group=blood_group, latitude=lat, longitude=lon, phone=phone)
        donor = next(d for d in client.get("/admin/donors/all", params={"is_approved": False}, headers=admin_h).json()
                     if d["user_id"] == user["id"])
        assert client.post(f"/admin/donors/{donor['id']}/approve", headers=admin_h).status_code == 200
        return h, user, donor
    return _make
