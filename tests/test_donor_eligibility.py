"""Feature 2: donor profile & 90-day cooldown eligibility tracker."""
from datetime import timedelta

from app.services.blood import COOLDOWN_DAYS, eligibility, now_utc


def test_cooldown_is_90_days():
    assert COOLDOWN_DAYS == 90
    e = eligibility(now_utc() - timedelta(days=30))
    assert not e["eligible"] and e["days_remaining"] == 60 and 0.3 < e["progress"] < 0.35
    assert eligibility(now_utc() - timedelta(days=90, minutes=1))["eligible"]
    assert eligibility(None)["eligible"]


def test_eligibility_endpoint_and_donation_starts_cooldown(client, admin_h, approved_donor):
    h, user, donor = approved_donor("A+")
    e = client.get("/donors/me/eligibility", headers=h).json()
    assert e["eligible"] is True and e["is_approved"] is True

    r = client.post("/admin/donations", headers=admin_h, json={"donor_id": donor["id"], "units": 1})
    assert r.status_code == 200, r.text

    e = client.get("/donors/me/eligibility", headers=h).json()
    assert e["eligible"] is False and e["days_remaining"] == 90
    assert e["availability_status"] == "donated_recently" and e["total_donations"] == 1

    # cannot mark available during cooldown, cannot donate twice
    assert client.put("/donors/me/availability", headers=h, json={"availability_status": "available"}).status_code == 409
    assert client.post("/admin/donations", headers=admin_h, json={"donor_id": donor["id"]}).status_code == 409
    # donor no longer appears in the live map search
    found = client.get("/donors/search", headers=h, params={"blood_group": "A+", "lat": 23.7465, "lon": 90.376, "radius_km": 1}).json()
    assert donor["id"] not in [d["donor_id"] for d in found]
    # donation history recorded
    assert len(client.get("/donors/me/donations", headers=h).json()) == 1


def test_donation_adds_stock_to_blood_bank(client, admin_h, approved_donor):
    _, _, donor = approved_donor("B-")
    bank = client.get("/facilities", headers=admin_h, params={"facility_type": "blood_bank"}).json()[0]
    before = bank["stock"]["B-"]
    assert client.post("/admin/donations", headers=admin_h, json={"donor_id": donor["id"], "facility_id": bank["id"]}).status_code == 200
    assert client.get(f"/facilities/{bank['id']}", headers=admin_h).json()["stock"]["B-"] == before + 1


def test_availability_toggle(client, approved_donor):
    h, _, _ = approved_donor()
    assert client.put("/donors/me/availability", headers=h, json={"availability_status": "unavailable"}).json()["availability_status"] == "unavailable"
    assert client.put("/donors/me/availability", headers=h, json={"availability_status": "available"}).json()["availability_status"] == "available"


def test_live_map_search_filters(client, recipient_h):
    r = client.get("/donors/search", headers=recipient_h, params={"blood_group": "O+", "lat": 23.7461, "lon": 90.3742, "radius_km": 8})
    assert r.status_code == 200
    rows = r.json()
    assert rows and all(d["blood_group"] == "O+" and d["distance_km"] <= 8 for d in rows)
    assert [d["distance_km"] for d in rows] == sorted(d["distance_km"] for d in rows)
    compat = client.get("/donors/search", headers=recipient_h, params={"compatible_with": "A-", "limit": 500}).json()
    assert {d["blood_group"] for d in compat} <= {"A-", "O-"}
    # unencoded '+' arrives as a space
    assert client.get("/donors/search?blood_group=O+", headers=recipient_h).status_code == 200
