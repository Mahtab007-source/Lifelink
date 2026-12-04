"""Features 3 & 6: blood inventory/stock monitor and hospital & blood bank geo-locator."""


def test_inventory_summary(client, donor_h):
    s = client.get("/inventory/summary", headers=donor_h).json()
    assert [g["blood_group"] for g in s["groups"]] == ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
    assert s["total_units"] == sum(g["units"] for g in s["groups"])
    assert all(g["level"] in ("critical", "low", "adequate") for g in s["groups"])
    assert any(g["level"] != "adequate" for g in s["groups"])  # seed has scarce negative groups


def test_stock_adjust_and_low_stock_alert(client, admin_h):
    fac = client.get("/inventory", headers=admin_h).json()[0]
    fid = fac["id"]
    assert client.put(f"/admin/inventory/{fid}", headers=admin_h, json={"blood_group": "AB-", "units": 10}).json()["units"] == 10
    r = client.put(f"/admin/inventory/{fid}", headers=admin_h, json={"blood_group": "AB-", "delta": -9, "reason": "transfusion"})
    assert r.status_code == 200 and r.json() == {"facility_id": fid, "blood_group": "AB-", "before": 10, "units": 1}
    assert client.put(f"/admin/inventory/{fid}", headers=admin_h, json={"blood_group": "AB-", "delta": -5}).status_code == 409
    assert client.put(f"/admin/inventory/{fid}", headers=admin_h, json={"blood_group": "AB-", "units": 1, "delta": 1}).status_code == 422
    feed = client.get("/notifications", headers=admin_h).json()["items"]
    assert any(n["kind"] == "stock" and "AB-" in n["title"] for n in feed)


def test_stock_adjust_admin_only(client, donor_h):
    assert client.put("/admin/inventory/1", headers=donor_h, json={"blood_group": "A+", "units": 1}).status_code == 403


def test_facilities_nearest_first(client, recipient_h):
    rows = client.get("/facilities", headers=recipient_h, params={"lat": 23.7258, "lon": 90.3976, "radius_km": 30}).json()
    assert rows[0]["name"].startswith(("Dhaka Medical", "Sandhani"))
    dists = [r["distance_km"] for r in rows]
    assert dists == sorted(dists)
    banks = client.get("/facilities", headers=recipient_h, params={"facility_type": "blood_bank"}).json()
    assert banks and all(b["facility_type"] == "blood_bank" for b in banks)


def test_facilities_stock_filter(client, recipient_h):
    rows = client.get("/facilities", headers=recipient_h, params={"blood_group": "O+", "min_units": 5}).json()
    assert all(r["stock"]["O+"] >= 5 for r in rows)
    assert client.get("/facilities", headers=recipient_h, params={"blood_group": "Q"}).status_code == 422
