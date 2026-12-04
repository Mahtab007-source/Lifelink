"""Features 9 & 10: smart donor-recipient matcher and eligibility screener."""
from datetime import date, timedelta

from app.services import screener
from app.services.blood import compatible_donor_groups
from app.services.matcher import _compat_score


def _req(client, h, **kw):
    body = {"blood_group": "A+", "quantity": 1, "urgency_level": "low", "hospital_name": "Square Hospital",
            "latitude": 23.7527, "longitude": 90.3815, **kw}
    return client.post("/requests/", headers=h, json=body).json()


# ---------------------------------------------------------------- matcher
def test_compatibility_matrix():
    assert compatible_donor_groups("O-") == ["O-"]
    assert set(compatible_donor_groups("AB+")) == {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}
    assert "B+" not in compatible_donor_groups("A+")
    assert _compat_score("A+", "A+") > _compat_score("A+", "O+") > _compat_score("A+", "O-")


def test_matcher_ranks_compatible_eligible_donors(client, admin_h, recipient_h):
    br = _req(client, recipient_h)
    res = client.get(f"/matcher/requests/{br['id']}", headers=admin_h).json()
    assert res["compatible_groups"] == compatible_donor_groups("A+")
    matches = res["matches"]
    assert matches, res
    assert all(m["blood_group"] in res["compatible_groups"] for m in matches)
    assert [m["score"] for m in matches] == sorted((m["score"] for m in matches), reverse=True)
    assert all(m["distance_km"] <= res["radius_km"] for m in matches)
    assert all(0 <= m["score"] <= 100 and m["reasons"] for m in matches)
    assert matches[0]["phone"]  # admins see contact details


def test_matcher_excludes_cooldown_donors(client, admin_h, recipient_h, approved_donor):
    _, _, donor = approved_donor("A+", lat=23.7528, lon=90.3816)
    br = _req(client, recipient_h)
    ids = [m["donor_id"] for m in client.get(f"/matcher/requests/{br['id']}", headers=admin_h).json()["matches"]]
    assert donor["id"] in ids and ids[0] == donor["id"]  # exact match, ~0 km away -> top
    client.post("/admin/donations", headers=admin_h, json={"donor_id": donor["id"]})
    ids = [m["donor_id"] for m in client.get(f"/matcher/requests/{br['id']}", headers=admin_h).json()["matches"]]
    assert donor["id"] not in ids


def test_urgency_shrinks_radius_and_boosts_distance(client, admin_h, recipient_h):
    low = client.get(f"/matcher/requests/{_req(client, recipient_h)['id']}", headers=admin_h).json()
    crit = client.get(f"/matcher/requests/{_req(client, recipient_h, urgency_level='critical')['id']}", headers=admin_h).json()
    assert crit["radius_km"] < low["radius_km"]
    assert crit["weights"]["distance"] > low["weights"]["distance"]


def test_matcher_access_and_notify(client, admin_h, recipient_h, register):
    br = _req(client, recipient_h)
    own = client.get(f"/matcher/requests/{br['id']}", headers=recipient_h).json()
    assert all(m["phone"] is None for m in own["matches"])  # recipients don't see phone numbers
    other_h, _ = register("recipient")
    assert client.get(f"/matcher/requests/{br['id']}", headers=other_h).status_code == 403
    top = [m["donor_id"] for m in own["matches"][:2]]
    r = client.post(f"/matcher/requests/{br['id']}/notify", headers=admin_h, json={"donor_ids": top})
    assert r.status_code == 200 and r.json()["alerted"] == len(top)
    assert client.post(f"/matcher/requests/{br['id']}/notify", headers=admin_h, json={"donor_ids": [999999]}).status_code == 404


# ---------------------------------------------------------------- screener
def test_assess_eligible():
    r = screener.assess({"age": 25, "weight_kg": 60, "sex": "male", "hemoglobin": 14})
    assert r["verdict"] == "eligible" and all(c["status"] == "pass" for c in r["checks"])


def test_assess_temporary_deferral_uses_longest_wait():
    r = screener.assess({"age": 30, "weight_kg": 70, "tattoo_or_piercing_6m": True, "on_antibiotics": True})
    assert r["verdict"] == "temporarily_deferred"
    assert r["next_eligible_date"] == (date.today() + timedelta(days=180)).isoformat()


def test_assess_permanent_and_minimums():
    assert screener.assess({"age": 30, "weight_kg": 45})["verdict"] == "not_eligible"
    assert screener.assess({"age": 16, "weight_kg": 60})["verdict"] == "not_eligible"
    assert screener.assess({"chronic_conditions": ["hiv_hepatitis"]})["verdict"] == "not_eligible"
    assert screener.assess({"sex": "female", "hemoglobin": 11.9})["verdict"] == "temporarily_deferred"


def test_assess_cooldown_from_last_donation():
    r = screener.assess({"last_donation_date": date.today() - timedelta(days=10)})
    assert r["verdict"] == "temporarily_deferred"
    assert r["next_eligible_date"] == (date.today() + timedelta(days=80)).isoformat()


def test_assess_endpoint_uses_donor_record(client, admin_h, approved_donor):
    h, _, donor = approved_donor("B+")
    client.post("/admin/donations", headers=admin_h, json={"donor_id": donor["id"]})
    r = client.post("/screener/assess", headers=h, json={"age": 28, "weight_kg": 65})
    assert r.status_code == 200 and r.json()["verdict"] == "temporarily_deferred"
    assert any(c["factor"] == "cooldown" for c in r.json()["checks"])


def test_chat_fallback_without_api_key(client, donor_h):
    assert client.get("/screener/status", headers=donor_h).json()["provider"] == "fallback"
    r = client.post("/screener/chat", headers=donor_h, json={"messages": [{"role": "user", "content": "I got a tattoo last month, can I donate?"}]})
    body = r.json()
    assert r.status_code == 200 and body["source"] == "fallback" and "6 months" in body["reply"]
    r = client.post("/screener/chat", headers=donor_h, json={"messages": [{"role": "user", "content": "I am 22 years old and 45 kg"}]})
    assert "not eligible" in r.json()["reply"]


def test_chat_uses_llm_when_configured(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    seen = {}

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "You can donate."}}]}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, system=json["messages"][0]["content"])
        return R()
    monkeypatch.setattr(screener.requests, "post", fake_post)
    out = screener.chat([{"role": "user", "content": "hi"}], screener.assess({"age": 30, "weight_kg": 70}))
    assert out == {"reply": "You can donate.", "source": "groq", "disclaimer": screener.DISCLAIMER}
    assert "groq.com" in seen["url"] and "RULE ENGINE RESULT" in seen["system"]


def test_chat_llm_error_falls_back(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "bad")

    def boom(*a, **k):
        raise RuntimeError("quota exceeded")
    monkeypatch.setattr(screener.requests, "post", boom)
    out = screener.chat([{"role": "user", "content": "how often can I donate?"}])
    assert out["source"] == "fallback" and "90 days" in out["reply"] and "quota" in out["llm_error"]
