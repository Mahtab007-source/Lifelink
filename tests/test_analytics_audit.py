"""Features 11 & 12: admin analytics dashboard, automated audit logs & CSV export."""
import csv
import io


def test_analytics_overview(client, admin_h):
    r = client.get("/admin/analytics/overview", headers=admin_h)
    assert r.status_code == 200
    data = r.json()
    assert len(data["supply_demand"]) == 8
    for row in data["supply_demand"]:
        assert row["supply_units"] == row["stock_units"] + row["eligible_donors"]
    f = data["fulfillment"]
    assert 0 < f["fulfillment_rate"] <= 1
    assert f["total_requests"] == sum(f["by_status"].values())
    assert len(data["monthly"]) == 6 and sum(m["donations"] for m in data["monthly"]) > 0
    assert data["kpis"]["total_stock_units"] > 0


def test_audit_log_written_automatically(client, admin_h, register):
    _, user = register("recipient")
    logs = client.get("/admin/audit-logs", headers=admin_h, params={"action": "register"}).json()
    entry = next(i for i in logs["items"] if i["user_id"] == user["id"])
    assert entry["method"] == "POST" and entry["path"] == "/auth/register" and entry["status_code"] == 200

    client.post(f"/admin/users/{user['id']}/deactivate", headers=admin_h)
    logs = client.get("/admin/audit-logs", headers=admin_h, params={"action": "deactivate"}).json()["items"]
    assert logs[0]["user_email"] == "admin@blooddonation.com"
    assert logs[0]["details"]["params"] == {"user_id": str(user["id"])}


def test_failed_attempts_and_logins_are_audited(client, admin_h):
    client.post("/auth/login", json={"email": "admin@blooddonation.com", "password": "wrong"})
    items = client.get("/admin/audit-logs", headers=admin_h, params={"action": "login"}).json()["items"]
    assert any(i["status_code"] == 401 for i in items)
    assert any(i["status_code"] == 200 and i["user_email"] == "admin@blooddonation.com" for i in items)


def test_get_requests_not_audited(client, admin_h):
    before = client.get("/admin/audit-logs", headers=admin_h).json()["total"]
    client.get("/inventory/summary", headers=admin_h)
    assert client.get("/admin/audit-logs", headers=admin_h).json()["total"] == before


def test_audit_csv_export(client, admin_h):
    r = client.get("/admin/audit-logs/export", headers=admin_h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0][:5] == ["id", "timestamp", "user_id", "user_email", "action"] and len(rows) > 1
    # exporting is itself audited
    assert client.get("/admin/audit-logs", headers=admin_h, params={"action": "export"}).json()["total"] >= 1


def test_report_exports(client, admin_h, donor_h):
    for kind, first_col in (("donors", "donor_id"), ("requests", "request_id"), ("inventory", "facility_id"), ("donations", "donation_id")):
        r = client.get(f"/admin/reports/{kind}.csv", headers=admin_h)
        assert r.status_code == 200, kind
        rows = list(csv.reader(io.StringIO(r.text)))
        assert rows[0][0] == first_col and len(rows) > 1
    assert client.get("/admin/reports/donors.csv", headers=donor_h).status_code == 403
    assert client.get("/admin/reports/secrets.csv", headers=admin_h).status_code == 422
