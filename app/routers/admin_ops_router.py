"""
Admin operations:
  * donation recording (drives the 90-day cooldown + inventory)
  * analytics dashboard data (supply vs demand, fulfillment rate, trends)
  * audit logs + CSV report export
  * SMS console (Textbelt / demo log) + test SMS
"""
import csv
import io
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.database import get_db
from app.models import (AuditLog, BloodRequest, BloodStock, Donation, Donor, DonorStatus, Facility,
                        Notification, RequestStatus, User)
from app.schemas import DonationCreate, SmsTestRequest
from app.services.analytics import log_event
from app.services.blood import BLOOD_GROUPS, as_utc, eligibility, now_utc
from app.services.notifications import notify, send_sms, sms_mode

router = APIRouter(prefix="/admin", tags=["Admin - Operations"])


def _csv(filename: str, header, rows) -> StreamingResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _iso(dt):
    dt = as_utc(dt)
    return dt.isoformat() if dt else ""


# ---------------------------------------------------------------- donations
@router.post("/donations")
def record_donation(body: DonationCreate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    """Record a completed donation: starts the donor's 90-day cooldown and adds units to facility stock."""
    donor = db.get(Donor, body.donor_id)
    if not donor:
        raise HTTPException(status_code=404, detail="Donor not found")
    if not donor.is_approved:
        raise HTTPException(status_code=409, detail="Donor is not approved")
    elig = eligibility(donor.last_donation_date)
    if not elig["eligible"]:
        raise HTTPException(status_code=409, detail=f"Donor is in cooldown until {elig['next_eligible_date'].date().isoformat()}")
    br = db.get(BloodRequest, body.blood_request_id) if body.blood_request_id else None
    if body.blood_request_id and not br:
        raise HTTPException(status_code=404, detail="Blood request not found")
    fac = db.get(Facility, body.facility_id) if body.facility_id else None
    if body.facility_id and not fac:
        raise HTTPException(status_code=404, detail="Facility not found")

    now = now_utc()
    donation = Donation(donor_id=donor.user_id, recipient_id=br.requester_id if br else None,
                        blood_request_id=br.id if br else None, facility_id=fac.id if fac else None,
                        units=body.units, donation_date=now)
    db.add(donation)
    donor.last_donation_date = now
    donor.total_donations = (donor.total_donations or 0) + 1
    donor.availability_status = DonorStatus.DONATED_RECENTLY
    if fac and not br:  # donation into blood bank stock (request donations go straight to the patient)
        stock = db.query(BloodStock).filter_by(facility_id=fac.id, blood_group=donor.user.blood_group).first()
        if not stock:
            stock = BloodStock(facility_id=fac.id, blood_group=donor.user.blood_group, units=0)
            db.add(stock)
        stock.units += max(1, round(body.units))
    db.commit()
    db.refresh(donation)
    log_event(db, "donation_recorded", user_id=donor.user_id,
              metadata={"donation_id": donation.id, "units": body.units, "request_id": donation.blood_request_id})
    nxt = eligibility(now)["next_eligible_date"].date().isoformat()
    notify(db, donor.user, "Thank you for donating!",
           f"Your donation was recorded. You can donate again from {nxt}.", kind="donation", sms=True)
    return {"id": donation.id, "donor_id": donor.id, "units": donation.units, "next_eligible_date": nxt,
            "total_donations": donor.total_donations}


@router.get("/donations")
def list_donations(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db), _: User = Depends(get_current_admin)):
    rows = db.query(Donation).order_by(Donation.donation_date.desc()).limit(limit).all()
    users = {u.id: u for u in db.query(User).filter(User.id.in_({r.donor_id for r in rows}))}
    return [{"id": r.id, "donor_user_id": r.donor_id, "donor_name": users[r.donor_id].name if r.donor_id in users else None,
             "blood_group": users[r.donor_id].blood_group if r.donor_id in users else None, "units": r.units,
             "blood_request_id": r.blood_request_id, "facility_id": r.facility_id, "donation_date": r.donation_date}
            for r in rows]


# ---------------------------------------------------------------- analytics
@router.get("/analytics/overview")
def analytics_overview(months: int = Query(6, ge=1, le=24), db: Session = Depends(get_db), _: User = Depends(get_current_admin)):
    now = now_utc()
    requests = db.query(BloodRequest).all()
    donors = db.query(Donor).join(User).filter(User.is_active == True).all()  # noqa: E712
    donations = db.query(Donation).all()
    group_of = dict(db.query(User.id, User.blood_group).all())

    # supply vs demand by blood group
    stock = Counter()
    for s in db.query(BloodStock).all():
        stock[s.blood_group] += s.units
    eligible_donors = Counter()
    eligible_now = in_cooldown = 0
    for d in donors:
        if not d.is_approved:
            continue
        if eligibility(d.last_donation_date, now)["eligible"]:
            eligible_now += 1
            if d.availability_status != DonorStatus.UNAVAILABLE:
                eligible_donors[d.user.blood_group] += 1
        else:
            in_cooldown += 1
    open_demand, demand_30d = Counter(), Counter()
    for r in requests:
        if r.status in (RequestStatus.PENDING, RequestStatus.APPROVED):
            open_demand[r.blood_group] += r.quantity
        if as_utc(r.created_at) and as_utc(r.created_at) >= now - timedelta(days=30):
            demand_30d[r.blood_group] += r.quantity
    supply_demand = [{
        "blood_group": g, "stock_units": stock[g], "eligible_donors": eligible_donors[g],
        "supply_units": stock[g] + eligible_donors[g],  # 1 eligible donor ~ 1 potential unit
        "open_demand_units": open_demand[g], "demand_30d_units": demand_30d[g],
        "gap": round(stock[g] + eligible_donors[g] - open_demand[g], 1),
    } for g in BLOOD_GROUPS]

    # fulfillment
    by_status = Counter(r.status.value for r in requests)
    considered = len(requests) - by_status.get("cancelled", 0)
    hours = [(as_utc(r.fulfilled_at) - as_utc(r.created_at)).total_seconds() / 3600
             for r in requests if r.fulfilled_at and r.created_at]
    fulfillment = {
        "total_requests": len(requests),
        "by_status": {s.value: by_status.get(s.value, 0) for s in RequestStatus},
        "fulfillment_rate": round(by_status.get("fulfilled", 0) / considered, 3) if considered else 0.0,
        "avg_hours_to_fulfill": round(sum(hours) / len(hours), 1) if hours else None,
        "by_urgency": dict(Counter(r.urgency_level for r in requests)),
    }

    # monthly trends
    keys = []
    y, m = now.year, now.month
    for _ in range(months):
        keys.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    keys.reverse()
    monthly = {k: {"month": k, "requests": 0, "fulfilled": 0, "donations": 0, "units_donated": 0.0} for k in keys}
    for r in requests:
        k = as_utc(r.created_at).strftime("%Y-%m") if r.created_at else None
        if k in monthly:
            monthly[k]["requests"] += 1
        if r.status == RequestStatus.FULFILLED:
            fk = as_utc(r.fulfilled_at or r.updated_at or r.created_at).strftime("%Y-%m")
            if fk in monthly:
                monthly[fk]["fulfilled"] += 1
    donations_by_group = Counter()
    for d in donations:
        k = as_utc(d.donation_date).strftime("%Y-%m") if d.donation_date else None
        if k in monthly:
            monthly[k]["donations"] += 1
            monthly[k]["units_donated"] += d.units
        donations_by_group[group_of.get(d.donor_id)] += 1

    sms = Counter(n.status for n in db.query(Notification).filter(Notification.channel == "sms"))
    return {
        "generated_at": now,
        "kpis": {
            "total_donors": len(donors), "approved_donors": sum(1 for d in donors if d.is_approved),
            "pending_donors": sum(1 for d in donors if not d.is_approved),
            "eligible_donors_now": eligible_now, "donors_in_cooldown": in_cooldown,
            "total_stock_units": sum(stock.values()), "open_requests": by_status.get("pending", 0) + by_status.get("approved", 0),
            "fulfillment_rate": fulfillment["fulfillment_rate"], "total_donations": len(donations),
        },
        "supply_demand": supply_demand,
        "fulfillment": fulfillment,
        "monthly": list(monthly.values()),
        "donations_by_group": {g: donations_by_group.get(g, 0) for g in BLOOD_GROUPS},
        "sms": dict(sms),
    }


# ---------------------------------------------------------------- audit logs
def _audit_query(db, action, user_id, method, date_from, date_to):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action}%"))
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    if method:
        q = q.filter(AuditLog.method == method.upper())
    if date_from:
        q = q.filter(AuditLog.created_at >= date_from)
    if date_to:
        q = q.filter(AuditLog.created_at < date_to + timedelta(days=1))
    return q.order_by(AuditLog.id.desc())


@router.get("/audit-logs")
def list_audit_logs(
    action: Optional[str] = None, user_id: Optional[int] = None, method: Optional[str] = None,
    date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
    db: Session = Depends(get_db), _: User = Depends(get_current_admin),
):
    q = _audit_query(db, action, user_id, method, date_from, date_to)
    total = q.count()
    items = [{"id": a.id, "user_id": a.user_id, "user_email": a.user_email, "action": a.action, "method": a.method,
              "path": a.path, "status_code": a.status_code, "ip_address": a.ip_address,
              "details": json.loads(a.details) if a.details else None, "created_at": a.created_at}
             for a in q.offset(offset).limit(limit).all()]
    return {"total": total, "items": items}


@router.get("/audit-logs/export")
def export_audit_logs(
    action: Optional[str] = None, user_id: Optional[int] = None, method: Optional[str] = None,
    date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    db: Session = Depends(get_db), _: User = Depends(get_current_admin),
):
    rows = _audit_query(db, action, user_id, method, date_from, date_to).limit(50000).all()
    return _csv("audit_logs.csv", ["id", "timestamp", "user_id", "user_email", "action", "method", "path", "status", "ip", "details"],
                ([a.id, _iso(a.created_at), a.user_id or "", a.user_email or "", a.action, a.method, a.path,
                  a.status_code, a.ip_address or "", a.details or ""] for a in rows))


@router.get("/reports/{kind}.csv")
def export_report(kind: Literal["donors", "requests", "inventory", "donations"], db: Session = Depends(get_db),
                  _: User = Depends(get_current_admin)):
    if kind == "donors":
        rows = []
        for d in db.query(Donor).join(User).order_by(Donor.id):
            u, e = d.user, eligibility(d.last_donation_date)
            rows.append([d.id, u.name, u.email, u.phone or "", u.blood_group or "", u.location or "", u.latitude or "",
                         u.longitude or "", d.availability_status.value, d.is_approved, d.total_donations,
                         _iso(d.last_donation_date), e["eligible"], _iso(e["next_eligible_date"])])
        return _csv("donors.csv", ["donor_id", "name", "email", "phone", "blood_group", "location", "latitude", "longitude",
                                   "availability", "approved", "total_donations", "last_donation", "eligible_now",
                                   "next_eligible_date"], rows)
    if kind == "requests":
        rows = [[r.id, r.requester.name, r.blood_group, r.quantity, r.urgency_level, r.status.value, r.hospital_name,
                 r.location or "", _iso(r.created_at), _iso(r.fulfilled_at)]
                for r in db.query(BloodRequest).order_by(BloodRequest.id)]
        return _csv("requests.csv", ["request_id", "requester", "blood_group", "units", "urgency", "status", "hospital",
                                     "location", "created_at", "fulfilled_at"], rows)
    if kind == "inventory":
        rows = []
        for f in db.query(Facility).order_by(Facility.name):
            stock = {s.blood_group: s.units for s in f.stock}
            rows.append([f.id, f.name, f.facility_type] + [stock.get(g, 0) for g in BLOOD_GROUPS] + [sum(stock.values())])
        return _csv("inventory.csv", ["facility_id", "facility", "type"] + BLOOD_GROUPS + ["total"], rows)
    users = {u.id: u for u in db.query(User)}
    rows = [[d.id, d.donor_id, users[d.donor_id].name if d.donor_id in users else "",
             users[d.donor_id].blood_group if d.donor_id in users else "", d.units, d.blood_request_id or "",
             d.facility_id or "", _iso(d.donation_date)]
            for d in db.query(Donation).order_by(Donation.donation_date.desc())]
    return _csv("donations.csv", ["donation_id", "donor_user_id", "donor", "blood_group", "units", "request_id",
                                  "facility_id", "donation_date"], rows)


# ---------------------------------------------------------------- SMS console
@router.get("/sms/status")
def sms_status(_: User = Depends(get_current_admin)):
    mode = sms_mode()
    return {"mode": mode, "provider": "Textbelt" if mode == "textbelt" else "Demo console (no network)",
            "note": "Set TEXTBELT_API_KEY (or SMS_MODE=textbelt) to send real SMS; failures fall back to the demo log."}


@router.get("/sms-log")
def sms_log(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), _: User = Depends(get_current_admin)):
    rows = (db.query(Notification).filter(Notification.channel == "sms").order_by(Notification.id.desc()).limit(limit).all())
    users = {u.id: u for u in db.query(User).filter(User.id.in_({r.user_id for r in rows}))}
    out = []
    for r in rows:
        meta = json.loads(r.meta) if r.meta else {}
        out.append({"id": r.id, "user_id": r.user_id, "user_name": users[r.user_id].name if r.user_id in users else None,
                    "phone": meta.get("phone"), "title": r.title, "message": r.message, "provider": r.provider,
                    "status": r.status, "error": meta.get("textbelt_error"), "created_at": r.created_at})
    return out


@router.post("/sms/test")
def sms_test(body: SmsTestRequest, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    provider, status, info = send_sms(body.phone, body.message)
    db.add(Notification(user_id=admin.id, channel="sms", kind="test", title="Test SMS", message=body.message,
                        provider=provider, status=status, is_read=True, meta=json.dumps(info)))
    db.commit()
    return {"provider": provider, "status": status, **info}
