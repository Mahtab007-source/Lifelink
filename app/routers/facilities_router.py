"""Hospital & Blood Bank Geo-Locator + Blood Inventory & Stock Level Monitor."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_admin, get_current_user
from app.database import get_db
from app.models import BloodRequest, BloodStock, Facility, RequestStatus, User
from app.schemas import FacilityCreate, StockAdjust
from app.services.analytics import log_event
from app.services.blood import BLOOD_GROUPS, FACILITY_LOW_UNITS, STOCK_CRITICAL, STOCK_LOW, normalize_group, stock_level
from app.services.geo import haversine
from app.services.notifications import notify_admins

router = APIRouter(tags=["Facilities & Inventory"])


def _facility_dict(f: Facility, dist=None) -> dict:
    stock = {s.blood_group: s.units for s in f.stock}
    return {
        "id": f.id, "name": f.name, "facility_type": f.facility_type, "address": f.address, "phone": f.phone,
        "latitude": f.latitude, "longitude": f.longitude, "open_24h": f.open_24h,
        "distance_km": round(dist, 2) if dist is not None else None,
        "stock": {g: stock.get(g, 0) for g in BLOOD_GROUPS},
        "total_units": sum(stock.values()),
    }


# ---------------------------------------------------------------- facilities
@router.get("/facilities")
def list_facilities(
    facility_type: Optional[Literal["hospital", "blood_bank"]] = None,
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    radius_km: float = Query(25, gt=0, le=500),
    blood_group: Optional[str] = Query(None, description="Only facilities that have this group in stock"),
    min_units: int = Query(1, ge=0),
    q: Optional[str] = Query(None, max_length=100, description="Name search"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Hospitals and blood banks, nearest first when lat/lon given, with per-group stock."""
    if (lat is None) != (lon is None):
        raise HTTPException(status_code=422, detail="Provide both lat and lon, or neither")
    group = normalize_group(blood_group) if blood_group else None
    if blood_group and not group:
        raise HTTPException(status_code=422, detail=f"Invalid blood_group '{blood_group}'")

    query = db.query(Facility)
    if facility_type:
        query = query.filter(Facility.facility_type == facility_type)
    if q:
        query = query.filter(Facility.name.ilike(f"%{q}%"))
    out = []
    for f in query.all():
        dist = haversine(lat, lon, f.latitude, f.longitude) if lat is not None else None
        if dist is not None and dist > radius_km:
            continue
        d = _facility_dict(f, dist)
        if group and d["stock"][group] < min_units:
            continue
        out.append(d)
    out.sort(key=lambda d: (d["distance_km"] is None, d["distance_km"] or 0, d["name"]))
    return out


@router.get("/facilities/{facility_id}")
def get_facility(facility_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    f = db.get(Facility, facility_id)
    if not f:
        raise HTTPException(status_code=404, detail="Facility not found")
    return _facility_dict(f)


@router.post("/admin/facilities")
def create_facility(body: FacilityCreate, db: Session = Depends(get_db), _: User = Depends(get_current_admin)):
    f = Facility(**body.model_dump())
    db.add(f)
    db.commit()
    db.refresh(f)
    return _facility_dict(f)


# ---------------------------------------------------------------- inventory
@router.get("/inventory/summary")
def inventory_summary(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Total units per blood group across all facilities, open demand, and stock level."""
    totals = {g: 0 for g in BLOOD_GROUPS}
    for s in db.query(BloodStock).all():
        totals[s.blood_group] = totals.get(s.blood_group, 0) + s.units
    demand = {g: 0.0 for g in BLOOD_GROUPS}
    for br in db.query(BloodRequest).filter(BloodRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED])):
        demand[br.blood_group] = demand.get(br.blood_group, 0) + br.quantity
    groups = [{
        "blood_group": g, "units": totals[g], "open_demand_units": demand[g],
        "level": stock_level(totals[g]),
        "coverage_ratio": round(totals[g] / demand[g], 2) if demand[g] else None,
    } for g in BLOOD_GROUPS]
    return {
        "thresholds": {"critical_below": STOCK_CRITICAL, "low_below": STOCK_LOW, "facility_low_below": FACILITY_LOW_UNITS},
        "total_units": sum(totals.values()),
        "groups": groups,
        "alerts": [g for g in groups if g["level"] != "adequate"],
    }


@router.get("/inventory")
def inventory_by_facility(
    blood_group: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    """Stock grid: one row per facility with units per blood group, low cells flagged."""
    rows = []
    for f in db.query(Facility).order_by(Facility.facility_type, Facility.name).all():
        d = _facility_dict(f)
        d["low_groups"] = [g for g, u in d["stock"].items() if u < FACILITY_LOW_UNITS]
        rows.append(d)
    if blood_group:
        g = normalize_group(blood_group)
        rows.sort(key=lambda r: -r["stock"].get(g, 0))
    return rows


@router.put("/admin/inventory/{facility_id}")
def adjust_stock(
    facility_id: int, body: StockAdjust, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)
):
    """Set (`units`) or adjust (`delta`) the stock of one blood group at a facility."""
    f = db.get(Facility, facility_id)
    if not f:
        raise HTTPException(status_code=404, detail="Facility not found")
    stock = db.query(BloodStock).filter_by(facility_id=facility_id, blood_group=body.blood_group).first()
    if not stock:
        stock = BloodStock(facility_id=facility_id, blood_group=body.blood_group, units=0)
        db.add(stock)
    before = stock.units or 0
    after = body.units if body.units is not None else before + body.delta
    if after < 0:
        raise HTTPException(status_code=409, detail=f"Only {before} unit(s) of {body.blood_group} in stock")
    stock.units = after
    db.commit()
    log_event(db, "stock_adjusted", user_id=admin.id, metadata={
        "facility_id": facility_id, "blood_group": body.blood_group, "before": before, "after": after, "reason": body.reason})
    if before >= FACILITY_LOW_UNITS > after:
        notify_admins(db, f"Low stock: {body.blood_group} at {f.name}",
                      f"Only {after} unit(s) left (threshold {FACILITY_LOW_UNITS}).", kind="stock",
                      meta={"facility_id": facility_id, "blood_group": body.blood_group})
    return {"facility_id": facility_id, "blood_group": body.blood_group, "before": before, "units": after}
