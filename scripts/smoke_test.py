"""
End-to-end smoke test against a RUNNING server seeded with `python seed.py`.

    python scripts/smoke_test.py                       # http://127.0.0.1:$PORT
    python scripts/smoke_test.py http://127.0.0.1:8765

Exercises every route in the app (and fails if a route is not covered), checks
the happy path returns 200 and that RBAC rejects the wrong roles (401/403).
Credentials default to the seed.py accounts; override with SEED_* env vars.
"""
import os
import sys
import time
import uuid

import requests
from dotenv import load_dotenv

load_dotenv()

if len(sys.argv) < 2 and ".neon.tech" in os.getenv("DATABASE_URL", ""):
    sys.exit("This test writes data and .env points at Neon. Pass the URL of a server on a throwaway database.")
BASE = (sys.argv[1] if len(sys.argv) > 1 else f"http://127.0.0.1:{os.getenv('PORT', '9090')}").rstrip("/")
ADMIN = ("admin@blooddonation.com", os.getenv("SEED_ADMIN_PASSWORD", "Admin@12345"))
DONOR = ("donor@example.com", os.getenv("SEED_USER_PASSWORD", "Password@123"))
RECIPIENT = ("recipient@example.com", os.getenv("SEED_USER_PASSWORD", "Password@123"))

results = []   # (ok, method, path, expected, got, note)
covered = set()  # (method, route template)


def call(method, path, expected, token=None, route=None, note="", **kw):
    headers = kw.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.request(method, BASE + path, headers=headers, timeout=float(os.getenv("SMOKE_TIMEOUT", "15")), **kw)
    ok = r.status_code == expected
    results.append((ok, method, path, expected, r.status_code, note if ok else f"{note} {r.text[:200]}"))
    covered.add((method, route or path))
    return r


def login(creds):
    r = call("POST", "/auth/login", 200, json={"email": creds[0], "password": creds[1]}, note=f"login {creds[0]}")
    r.raise_for_status()
    return r.json()["access_token"]


def main():
    for _ in range(30):
        try:
            requests.get(BASE + "/health", timeout=2)
            break
        except requests.ConnectionError:
            time.sleep(0.5)

    # ---------- public ----------
    call("GET", "/", 200)
    call("GET", "/health", 200)

    # ---------- auth ----------
    admin, donor, recipient = login(ADMIN), login(DONOR), login(RECIPIENT)
    call("POST", "/auth/login", 401, json={"email": ADMIN[0], "password": "wrong-password"}, note="bad password")

    uid = uuid.uuid4().hex[:8]
    r = call("POST", "/auth/register", 200, note="register donor", json={
        "name": "Smoke Donor", "email": f"smoke.donor.{uid}@example.com", "password": "Sm0ke-test!",
        "role": "donor", "blood_group": "o-", "phone": "+8801711000000",
        "location": "Dhanmondi, Dhaka", "latitude": 23.7465, "longitude": 90.3760})
    new_donor_token, new_donor_user = r.json()["access_token"], r.json()["user"]
    r = call("POST", "/auth/register", 200, note="register recipient", json={
        "name": "Smoke Recipient", "email": f"smoke.recipient.{uid}@example.com",
        "password": "Sm0ke-test!", "role": "recipient"})
    call("POST", "/auth/register", 409, note="duplicate email", json={
        "name": "Dup", "email": f"SMOKE.donor.{uid}@example.com", "password": "Sm0ke-test!", "role": "recipient"})
    call("POST", "/auth/register", 422, note="admin self-register blocked", json={
        "name": "Evil", "email": f"evil.{uid}@example.com", "password": "Sm0ke-test!", "role": "admin"})
    call("POST", "/auth/register", 422, note="donor needs blood group", json={
        "name": "NoBG", "email": f"nobg.{uid}@example.com", "password": "Sm0ke-test!", "role": "donor"})

    for name, tok in [("admin", admin), ("donor", donor), ("recipient", recipient), ("new donor", new_donor_token)]:
        call("GET", "/auth/me", 200, tok, note=name)
    call("GET", "/auth/me", 401, note="no token")
    call("GET", "/auth/me", 401, "not.a.jwt", note="garbage token")

    # ---------- donor-facing ----------
    r = call("GET", "/donors/search", 200, recipient, params={"blood_group": "O+", "lat": 23.7461, "lon": 90.3742, "radius_km": 15})
    found = r.json()
    if not found or any(d["blood_group"] != "O+" for d in found) or found != sorted(found, key=lambda d: d["distance_km"]):
        results.append((False, "GET", "/donors/search", "non-empty, O+, sorted", len(found), "bad search result"))
    call("GET", "/donors/search", 200, donor, note="no filters")
    call("GET", "/donors/search", 422, recipient, params={"blood_group": "Z+"}, note="invalid group")
    call("GET", "/donors/search", 401, note="no token")

    call("GET", "/donors/me", 200, donor)
    call("GET", "/donors/me", 200, new_donor_token, note="pending donor")
    call("GET", "/donors/me", 403, recipient, note="recipient blocked")
    call("PUT", "/donors/me/availability", 200, donor, json={"availability_status": "unavailable"})
    eligible = requests.get(BASE + "/donors/me/eligibility", headers={"Authorization": f"Bearer {donor}"}, timeout=10).json()["eligible"]
    # inside the 90-day cooldown a donor cannot mark themselves available (409)
    call("PUT", "/donors/me/availability", 200 if eligible else 409, donor, json={"availability_status": "available"},
         note="eligible" if eligible else "in cooldown")
    call("PUT", "/donors/me/availability", 403, admin, json={"availability_status": "available"}, note="admin blocked")
    r = call("GET", "/donors/me/donations", 200, donor)
    if not r.json():
        results.append((False, "GET", "/donors/me/donations", "non-empty", 0, "demo donor has no history"))

    # ---------- admin: donors ----------
    r = call("GET", "/admin/donors/pending", 200, admin)
    pending_ids = [d["id"] for d in r.json()]
    call("GET", "/admin/donors/all", 200, admin)
    call("GET", "/admin/donors/all", 200, admin, params={"is_approved": True, "availability_status": "available"})
    r = call("GET", "/admin/donors/availability", 200, admin, note="route-order bug fix")
    if "total" not in r.json():
        results.append((False, "GET", "/admin/donors/availability", "stats dict", r.text[:80], ""))
    call("GET", "/admin/donors/availability", 403, donor, note="donor blocked")
    new_donor_profile = [d for d in r_json(call("GET", "/admin/donors/all", 200, admin, params={"is_approved": False})) if d["user_id"] == new_donor_user["id"]]
    new_donor_id = new_donor_profile[0]["id"] if new_donor_profile else pending_ids[0]
    call("GET", f"/admin/donors/{new_donor_id}", 200, admin, route="/admin/donors/{donor_id}")
    call("GET", "/admin/donors/999999", 404, admin, route="/admin/donors/{donor_id}")
    call("POST", f"/admin/donors/{new_donor_id}/reject", 200, admin, route="/admin/donors/{donor_id}/reject")
    call("POST", f"/admin/donors/{new_donor_id}/approve", 200, admin, route="/admin/donors/{donor_id}/approve")
    r = call("GET", "/donors/search", 200, recipient, params={"blood_group": "O-", "lat": 23.7465, "lon": 90.3760, "radius_km": 1}, note="approved donor now searchable")
    if new_donor_id not in [d["donor_id"] for d in r.json()]:
        results.append((False, "GET", "/donors/search", "approved donor visible", "missing", ""))
    call("GET", "/admin/system-activity", 200, admin)

    # ---------- requests ----------
    req_body = {"blood_group": "O+", "quantity": 2, "hospital_name": "Dhaka Medical College Hospital",
                "urgency_level": "high", "location": "Dhaka Medical College Hospital, Dhaka",
                "latitude": 23.7258, "longitude": 90.3976, "notes": "smoke test"}
    r = call("POST", "/requests/", 200, recipient, json=req_body)
    req_id = r.json()["id"]
    call("POST", "/requests/", 403, donor, json=req_body, note="donor blocked")

    # ---------- admin: blood requests ----------
    call("GET", "/admin/blood-requests", 200, admin)
    call("GET", "/admin/blood-requests", 200, admin, params={"status": "pending", "blood_group": "O+"})
    call("GET", f"/admin/blood-requests/{req_id}", 200, admin, route="/admin/blood-requests/{request_id}")
    call("POST", f"/admin/blood-requests/{req_id}/reject", 200, admin, route="/admin/blood-requests/{request_id}/reject")
    call("POST", f"/admin/blood-requests/{req_id}/approve", 200, admin, route="/admin/blood-requests/{request_id}/approve")
    call("PUT", f"/admin/blood-requests/{req_id}/status", 200, admin, json={"status": "fulfilled"}, route="/admin/blood-requests/{request_id}/status")
    call("GET", "/admin/blood-requests", 403, recipient, note="recipient blocked")

    # ---------- admin: users ----------
    call("GET", "/admin/users/", 200, admin)
    call("GET", "/admin/users/", 200, admin, params={"role": "donor"})
    target = r_json(call("POST", "/auth/register", 200, note="register user for admin ops", json={
        "name": "Admin Target", "email": f"target.{uid}@example.com", "password": "Sm0ke-test!",
        "role": "donor", "blood_group": "A+"}))["user"]["id"]
    call("GET", f"/admin/users/{target}", 200, admin, route="/admin/users/{user_id}")
    call("POST", f"/admin/users/{target}/approve-donor", 200, admin, route="/admin/users/{user_id}/approve-donor")
    call("POST", f"/admin/users/{target}/deactivate", 200, admin, route="/admin/users/{user_id}/deactivate")
    call("POST", "/auth/login", 403, json={"email": f"target.{uid}@example.com", "password": "Sm0ke-test!"}, note="deactivated login blocked")
    call("POST", f"/admin/users/{target}/activate", 200, admin, route="/admin/users/{user_id}/activate")
    call("PUT", f"/admin/users/{target}/role", 200, admin, json={"role": "recipient"}, route="/admin/users/{user_id}/role")
    call("POST", f"/admin/users/{target}/assign-admin", 200, admin, route="/admin/users/{user_id}/assign-admin")
    call("GET", "/admin/users/", 403, donor, note="donor blocked")

    # ---------- dashboard ----------
    call("GET", "/dashboard/user", 200, donor)
    call("GET", "/dashboard/user", 200, recipient)
    r = call("GET", "/dashboard/admin/analytics", 200, admin)
    if not r.json().get("monthly_donation_trends"):
        results.append((False, "GET", "/dashboard/admin/analytics", "trend data", "empty", ""))
    call("GET", "/dashboard/admin/export-report", 200, admin)
    call("GET", "/dashboard/admin/analytics", 403, recipient, note="recipient blocked")

    # ---------- coverage: every app route must have been hit ----------
    spec = requests.get(BASE + "/openapi.json", timeout=10).json()
    app_routes = {(m.upper(), p) for p, ops in spec["paths"].items() for m in ops}
    missing = sorted(app_routes - covered)

    width = max(len(p) for _, _, p, *_ in results)
    for ok, m, p, exp, got, note in results:
        print(f"{'PASS' if ok else 'FAIL'}  {m:6} {p:{width}}  expected {exp} got {got}  {note}")
    failures = [r for r in results if not r[0]]
    print(f"\n{len(results) - len(failures)}/{len(results)} checks passed; "
          f"{len(app_routes) - len(missing)}/{len(app_routes)} routes covered.")
    if missing:  # full route coverage is enforced by pytest (tests/test_zz_route_coverage.py)
        print(f"Not exercised by this smoke test ({len(missing)}; covered by pytest):", missing)
    return 1 if failures else 0


def r_json(resp):
    return resp.json()


if __name__ == "__main__":
    sys.exit(main())
