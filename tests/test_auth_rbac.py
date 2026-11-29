"""Feature 1: registration & role-based login."""


def test_register_donor_pending_and_recipient_approved(client, register):
    _, donor = register("donor", blood_group="a-")
    assert donor["role"] == "donor" and donor["blood_group"] == "A-" and donor["is_approved"] is False
    _, rec = register("recipient")
    assert rec["role"] == "recipient" and rec["is_approved"] is True


def test_register_validation(client):
    base = {"name": "X Y", "email": "v@example.com", "password": "Str0ng-pass!"}
    assert client.post("/auth/register", json={**base, "role": "admin"}).status_code == 422
    assert client.post("/auth/register", json={**base, "role": "donor"}).status_code == 422  # no blood group
    assert client.post("/auth/register", json={**base, "password": "short"}).status_code == 422
    assert client.post("/auth/register", json={**base, "email": "DONOR@example.com"}).status_code == 409


def test_login_and_me_per_role(client, admin_h, donor_h, recipient_h):
    for h, role in ((admin_h, "admin"), (donor_h, "donor"), (recipient_h, "recipient")):
        r = client.get("/auth/me", headers=h)
        assert r.status_code == 200 and r.json()["role"] == role


def test_login_failures(client):
    assert client.post("/auth/login", json={"email": "admin@blooddonation.com", "password": "nope"}).status_code == 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_role_enforcement(client, donor_h, recipient_h, admin_h):
    assert client.get("/admin/users/", headers=donor_h).status_code == 403
    assert client.get("/admin/analytics/overview", headers=recipient_h).status_code == 403
    assert client.get("/donors/me", headers=recipient_h).status_code == 403
    assert client.get("/requests/open", headers=recipient_h).status_code == 403
    assert client.post("/requests/", headers=donor_h, json={
        "blood_group": "O+", "quantity": 1, "urgency_level": "low", "hospital_name": "X"}).status_code == 403
    assert client.get("/admin/users/", headers=admin_h).status_code == 200


def test_update_profile(client, register):
    h, _ = register("recipient")
    r = client.put("/auth/me", headers=h, json={"phone": "01812345678", "latitude": 23.8, "longitude": 90.4, "blood_group": "b+"})
    assert r.status_code == 200
    assert r.json()["blood_group"] == "B+" and r.json()["latitude"] == 23.8


def test_deactivated_user_blocked(client, admin_h, register):
    h, user = register("recipient")
    assert client.post(f"/admin/users/{user['id']}/deactivate", headers=admin_h).status_code == 200
    assert client.get("/auth/me", headers=h).status_code == 403
    assert client.post("/auth/login", json={"email": user["email"], "password": "Str0ng-pass!"}).status_code == 403


def test_admin_route_ordering(client, admin_h):
    r = client.get("/admin/donors/availability", headers=admin_h)
    assert r.status_code == 200 and "total" in r.json()
