"""Admin user/donor/request management endpoints, dashboards, and app-level routes."""


def test_app_level_routes(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/app/"
    assert client.get("/api").json()["docs"] == "/docs"
    assert client.get("/health").json() == {"status": "healthy"}
    assert client.get("/app/").status_code == 200
    assert client.get("/app/js/app.js").headers["content-type"].startswith("text/javascript")


def test_admin_donor_registration_flow(client, admin_h, register):
    _, user = register("donor", blood_group="AB+")
    pending = client.get("/admin/donors/pending", headers=admin_h).json()
    donor = next(d for d in pending if d["user_id"] == user["id"])
    assert client.get(f"/admin/donors/{donor['id']}", headers=admin_h).json()["user"]["email"] == user["email"]
    r = client.post(f"/admin/donors/{donor['id']}/reject", headers=admin_h)
    assert r.status_code == 200 and r.json()["is_approved"] is False
    assert client.get("/admin/donors/999999", headers=admin_h).status_code == 404


def test_admin_user_management(client, admin_h, register):
    h, user = register("donor", blood_group="A-")
    uid = user["id"]
    assert client.get(f"/admin/users/{uid}", headers=admin_h).json()["email"] == user["email"]
    assert client.post(f"/admin/users/{uid}/approve-donor", headers=admin_h).json()["is_approved"] is True
    assert client.post(f"/admin/users/{uid}/deactivate", headers=admin_h).json()["is_active"] is False
    assert client.post(f"/admin/users/{uid}/activate", headers=admin_h).json()["is_active"] is True
    assert client.put(f"/admin/users/{uid}/role", headers=admin_h, json={"role": "recipient"}).json()["role"] == "recipient"
    assert client.post(f"/admin/users/{uid}/assign-admin", headers=admin_h).json()["role"] == "admin"
    me = client.get("/auth/me", headers=admin_h).json()
    assert client.put(f"/admin/users/{me['id']}/role", headers=admin_h, json={"role": "donor"}).status_code == 400


def test_admin_blood_request_views_and_reject(client, admin_h, recipient_h):
    br = client.post("/requests/", headers=recipient_h, json={
        "blood_group": "B+", "quantity": 1, "urgency_level": "low", "hospital_name": "United Hospital"}).json()
    rows = client.get("/admin/blood-requests", headers=admin_h, params={"status": "pending", "blood_group": "B+"}).json()
    assert br["id"] in [r["id"] for r in rows]
    assert client.get(f"/admin/blood-requests/{br['id']}", headers=admin_h).json()["requester"]["email"] == "recipient@example.com"
    assert client.post(f"/admin/blood-requests/{br['id']}/reject", headers=admin_h).json()["status"] == "rejected"
    assert client.get("/admin/blood-requests/999999", headers=admin_h).status_code == 404


def test_admin_system_activity_and_donations(client, admin_h):
    act = client.get("/admin/system-activity", headers=admin_h).json()
    assert act["total_donors"] >= act["approved_donors"] > 0
    rows = client.get("/admin/donations", headers=admin_h, params={"limit": 5}).json()
    assert len(rows) == 5 and rows[0]["donor_name"]


def test_admin_create_facility(client, admin_h, donor_h):
    body = {"name": "Test Blood Bank", "facility_type": "blood_bank", "latitude": 23.75, "longitude": 90.39, "open_24h": True}
    r = client.post("/admin/facilities", headers=admin_h, json=body)
    assert r.status_code == 200 and r.json()["stock"]["O+"] == 0
    assert client.post("/admin/facilities", headers=donor_h, json=body).status_code == 403


def test_legacy_dashboards(client, admin_h, donor_h):
    d = client.get("/dashboard/user", headers=donor_h).json()
    assert d["total_donations"] >= 1 and d["donation_history"]
    assert "monthly_donation_trends" in client.get("/dashboard/admin/analytics", headers=admin_h).json()
    r = client.get("/dashboard/admin/export-report", headers=admin_h)
    assert r.status_code == 200 and r.text.startswith("donor_id")
