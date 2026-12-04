"""Runs last: every API route in the app must have been exercised by the suite."""
from fastapi.routing import APIRoute

from app.main import app
from tests.conftest import COVERED


def test_every_api_route_is_exercised(client):
    routes = {(m, r.path) for r in app.routes if isinstance(r, APIRoute) for m in r.methods if m != "HEAD"}
    missing = sorted(routes - COVERED)
    assert not missing, f"{len(missing)} route(s) never called by tests: {missing}"
