"""Features 4, 7, 8: emergency requests & workflow, automated SMS dispatch, in-app notification feed."""
import pytest

from app.database import SessionLocal
from app.models import Notification
from app.services import notifications as notif

DMCH = {"latitude": 23.7258, "longitude": 90.3976}


def _req(client, h, **kw):
    body = {"blood_group": "O+", "quantity": 2, "urgency_level": "critical", "hospital_name": "Dhaka Medical College Hospital",
            **DMCH, **kw}
    r = client.post("/requests/", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_critical_request_dispatches_alerts_immediately(client, recipient_h, approved_donor):
    dh, duser, _ = approved_donor("O+", lat=23.7270, lon=90.3980)
    br = _req(client, recipient_h)
    detail = client.get(f"/requests/{br['id']}", headers=recipient_h).json()
    assert detail["alerts_dispatched_at"] is not None
    feed = client.get("/notifications", headers=dh).json()
    assert any(n["meta"] and n["meta"].get("request_id") == br["id"] for n in feed["items"])
    db = SessionLocal()
    sms = db.query(Notification).filter(Notification.user_id == duser["id"], Notification.channel == "sms").all()
    db.close()
    assert sms and sms[-1].provider == "demo" and sms[-1].status == "demo"


def test_low_urgency_alerts_only_after_approval(client, recipient_h, admin_h):
    br = _req(client, recipient_h, urgency_level="low")
    assert client.get(f"/requests/{br['id']}", headers=recipient_h).json()["alerts_dispatched_at"] is None
    assert client.post(f"/admin/blood-requests/{br['id']}/approve", headers=admin_h).status_code == 200
    detail = client.get(f"/requests/{br['id']}", headers=recipient_h).json()
    assert detail["status"] == "approved" and detail["alerts_dispatched_at"] is not None
    # requester notified of status change
    assert any(n["kind"] == "status" for n in client.get("/notifications", headers=recipient_h).json()["items"])


def test_status_workflow_transitions(client, recipient_h, admin_h):
    br = _req(client, recipient_h, urgency_level="medium")
    put = lambda s: client.put(f"/admin/blood-requests/{br['id']}/status", headers=admin_h, json={"status": s})
    assert put("fulfilled").status_code == 409          # pending -> fulfilled not allowed
    assert put("approved").status_code == 200
    r = put("fulfilled")
    assert r.status_code == 200 and r.json()["fulfilled_at"] is not None
    assert put("approved").status_code == 409           # fulfilled is terminal
    assert client.post(f"/requests/{br['id']}/cancel", headers=recipient_h).status_code == 409


def test_owner_cancel_and_privacy(client, recipient_h, register):
    br = _req(client, recipient_h, urgency_level="low")
    other_h, _ = register("recipient")
    assert client.get(f"/requests/{br['id']}", headers=other_h).status_code == 403
    assert client.post(f"/requests/{br['id']}/cancel", headers=other_h).status_code == 403
    assert client.post(f"/requests/{br['id']}/cancel", headers=recipient_h).json()["status"] == "cancelled"
    assert br["id"] in [r["id"] for r in client.get("/requests/mine", headers=recipient_h).json()]


def test_request_validation(client, recipient_h):
    assert client.post("/requests/", headers=recipient_h, json={"blood_group": "Z+", "quantity": 1, "urgency_level": "low", "hospital_name": "X"}).status_code == 422
    assert client.post("/requests/", headers=recipient_h, json={"blood_group": "A+", "quantity": 1, "urgency_level": "urgent", "hospital_name": "X"}).status_code == 422
    assert client.post("/requests/", headers=recipient_h, json={"blood_group": "A+", "quantity": 1, "urgency_level": "low"}).status_code == 422


def test_request_from_facility_uses_its_location(client, recipient_h):
    fac = client.get("/facilities", headers=recipient_h, params={"facility_type": "hospital"}).json()[0]
    br = _req(client, recipient_h, hospital_name="", latitude=None, longitude=None, facility_id=fac["id"], urgency_level="low")
    assert br["facility_id"] == fac["id"] and br["hospital_name"] == fac["name"] and br["latitude"] == fac["latitude"]


def test_donor_open_requests_and_respond(client, recipient_h, approved_donor):
    dh, duser, _ = approved_donor("O-", lat=23.7260, lon=90.3975)
    br = _req(client, recipient_h, blood_group="A+", urgency_level="low")
    opened = client.get("/requests/open", headers=dh).json()
    assert opened["eligible"] is True
    assert br["id"] in [r["id"] for r in opened["requests"]]   # O- can donate to A+
    r = client.post(f"/requests/{br['id']}/respond", headers=dh)
    assert r.status_code == 200
    feed = client.get("/notifications", headers=recipient_h).json()["items"]
    assert any(n["kind"] == "match" and duser["name"] in n["message"] for n in feed)


def test_incompatible_donor_cannot_respond(client, recipient_h, approved_donor):
    dh, _, _ = approved_donor("AB+")
    br = _req(client, recipient_h, blood_group="O-", urgency_level="low")
    assert client.post(f"/requests/{br['id']}/respond", headers=dh).status_code == 409


def test_notification_feed_polling_and_read(client, register):
    h, _ = register("recipient")
    feed = client.get("/notifications", headers=h).json()
    assert feed["unread_count"] >= 1
    first = feed["items"][0]
    assert client.get("/notifications", headers=h, params={"since_id": first["id"]}).json()["items"] == []
    assert client.post(f"/notifications/{first['id']}/read", headers=h).json()["is_read"] is True
    client.post("/notifications/read-all", headers=h)
    assert client.get("/notifications", headers=h).json()["unread_count"] == 0
    assert client.post("/notifications/999999/read", headers=h).status_code == 404


# ---------------------------------------------------------------- SMS (Textbelt + fallback)
class _Resp:
    def __init__(self, payload, code=200):
        self._p, self.status_code = payload, code

    def json(self):
        return self._p


def test_phone_normalisation():
    assert notif.normalize_phone("01711-000000") == "+8801711000000"
    assert notif.normalize_phone("8801711000000") == "+8801711000000"
    assert notif.normalize_phone("+15551234567") == "+15551234567"


def test_sms_demo_mode(monkeypatch):
    monkeypatch.setenv("SMS_MODE", "demo")
    called = []
    monkeypatch.setattr(notif.requests, "post", lambda *a, **k: called.append(1))
    assert notif.send_sms("01711000000", "hi")[:2] == ("demo", "demo")
    assert not called


def test_textbelt_success(monkeypatch):
    monkeypatch.setenv("SMS_MODE", "auto")
    monkeypatch.setenv("TEXTBELT_API_KEY", "abc")
    sent = {}

    def fake_post(url, data, timeout):
        sent.update(url=url, **data)
        return _Resp({"success": True, "textId": "42", "quotaRemaining": 9})
    monkeypatch.setattr(notif.requests, "post", fake_post)
    provider, status, info = notif.send_sms("01711000000", "hello")
    assert (provider, status) == ("textbelt", "sent") and info["text_id"] == "42"
    assert sent["phone"] == "+8801711000000" and sent["key"] == "abc" and "textbelt.com" in sent["url"]


@pytest.mark.parametrize("behaviour", ["quota", "network"])
def test_textbelt_failure_falls_back_to_demo(monkeypatch, behaviour):
    monkeypatch.setenv("SMS_MODE", "textbelt")

    def fake_post(*a, **k):
        if behaviour == "network":
            raise ConnectionError("offline")
        return _Resp({"success": False, "error": "Out of quota"})
    monkeypatch.setattr(notif.requests, "post", fake_post)
    provider, status, info = notif.send_sms("01711000000", "hello")
    assert (provider, status) == ("demo", "demo_fallback") and info["textbelt_error"]


def test_sms_console_endpoints(client, admin_h, donor_h):
    assert client.get("/admin/sms/status", headers=admin_h).json()["mode"] == "demo"
    r = client.post("/admin/sms/test", headers=admin_h, json={"phone": "01711000000", "message": "test"})
    assert r.status_code == 200 and r.json()["status"] == "demo"
    log = client.get("/admin/sms-log", headers=admin_h).json()
    assert log[0]["message"] == "test" and log[0]["phone"] == "+8801711000000"
    assert client.get("/admin/sms-log", headers=donor_h).status_code == 403
