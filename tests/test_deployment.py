"""Serverless deployment rules: no work at import, none left for after the response, safe CLI defaults."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import seed
from app import database
from app.services import workflow

ROOT = Path(__file__).resolve().parent.parent


def test_import_does_not_migrate(tmp_path):
    db = tmp_path / "untouched.db"
    subprocess.run([sys.executable, "-c", "import api.index"], cwd=ROOT, check=True,
                   env={**os.environ, "DATABASE_URL": f"sqlite:///{db.as_posix()}"})
    assert not db.exists()


def test_alerts_finish_before_response_starts(client, recipient_h, approved_donor, monkeypatch):
    approved_donor("O+", lat=23.7271, lon=90.3981)
    events = []

    def slow_batch(outgoing):
        time.sleep(0.2)
        events.append("sms done")
        return {k: ("demo", "demo", {"phone": v[0]}) for k, v in outgoing.items()}
    monkeypatch.setattr(workflow, "send_sms_batch", slow_batch)

    async def spy(scope, receive, send):
        async def recording_send(message):
            if message["type"] == "http.response.start":
                events.append("response start")
            await send(message)
        await client.app(scope, receive, recording_send)

    r = TestClient(spy).post("/requests/", headers=recipient_h, json={
        "blood_group": "O+", "quantity": 1, "urgency_level": "critical", "hospital_name": "DMCH",
        "latitude": 23.7258, "longitude": 90.3976})
    assert r.status_code == 200 and r.json()["alerts_dispatched_at"] is not None
    assert events == ["sms done", "response start"]


def test_no_background_tasks_left():
    for f in (ROOT / "app").rglob("*.py"):
        assert "BackgroundTasks" not in f.read_text(encoding="utf-8"), f.name


def test_migrations_use_direct_neon_host(monkeypatch):
    pooled = "postgresql+psycopg2://u:p@ep-x-1-pooler.us-east-1.aws.neon.tech/db?sslmode=require"
    monkeypatch.setattr(database, "DATABASE_URL", pooled)
    assert database.direct_url() == pooled.replace("-pooler", "")


def test_remote_seed_guards(monkeypatch):
    monkeypatch.setattr(seed, "is_remote", lambda: True)
    monkeypatch.setattr(seed.Base.metadata, "drop_all", lambda **k: pytest.fail("tables dropped"))
    monkeypatch.delenv("SEED_ADMIN_PASSWORD")
    with pytest.raises(SystemExit):
        seed.main([])
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "x")
    with pytest.raises(SystemExit):
        seed.main(["--reset"])


def test_pyproject_mirrors_requirements():
    """Vercel ignores requirements.txt when pyproject.toml exists: a missing entry means a broken deploy."""
    import tomllib
    reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    wanted = {r.strip() for r in reqs if r.strip() and not r.startswith("#")}
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert set(project["dependencies"]) == wanted
