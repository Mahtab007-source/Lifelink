"""Emergency blood requests: submission, tracking, donor responses."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import get_current_donor, get_current_user, require_roles
from app.database import get_db
from app.models import BloodRequest, Donor, Facility, RequestStatus, User, UserRole
from app.schemas import BloodRequestCreate, BloodRequestResponse
from app.services.analytics import log_event
from app.services.blood import COMPATIBLE_DONORS, eligibility
from app.services.geo import geocode_address, haversine
from app.services.notifications import notify, notify_admins
from app.services.workflow import EMERGENCY, dispatch_alerts, transition

router = APIRouter(prefix="/requests", tags=["Requests"])


def _get_request(db: Session, request_id: int) -> BloodRequest:
    br = db.get(BloodRequest, request_id)
    if not br:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Blood request {request_id} not found")
    return br


@router.post("/", response_model=BloodRequestResponse)
def create_blood_request(
    request_data: BloodRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.RECIPIENT, UserRole.ADMIN)),
):
    """Submit a blood request. High/critical urgency alerts matching donors immediately."""
    br = BloodRequest(
        requester_id=current_user.id,
        blood_group=request_data.blood_group,
        quantity=request_data.quantity,
        hospital_name=request_data.hospital_name.strip(),
        urgency_level=request_data.urgency_level,
        location=request_data.location,
        notes=request_data.notes,
    )
    if request_data.facility_id:
        fac = db.get(Facility, request_data.facility_id)
        if not fac:
            raise HTTPException(status_code=404, detail="Facility not found")
        br.facility_id = fac.id
        br.hospital_name = br.hospital_name or fac.name
        br.location = br.location or fac.address
        br.latitude, br.longitude = fac.latitude, fac.longitude
    if request_data.latitude is not None and request_data.longitude is not None:
        br.latitude, br.longitude = request_data.latitude, request_data.longitude
    elif br.latitude is None and request_data.location:
        lat, lon = geocode_address(request_data.location)
        if lat and lon:
            br.latitude, br.longitude = lat, lon

    db.add(br)
    db.commit()
    db.refresh(br)
    log_event(db, "blood_request_created", user_id=current_user.id, metadata={"request_id": br.id})
    notify_admins(db, f"New {br.urgency_level} request #{br.id}",
                  f"{br.quantity:g} unit(s) of {br.blood_group} at {br.hospital_name} - needs review.",
                  kind="request", meta={"request_id": br.id})
    if br.urgency_level in EMERGENCY:
        dispatch_alerts(db, br)
        db.refresh(br)
    return br


@router.get("/mine", response_model=List[BloodRequestResponse])
def my_requests(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Requests created by the current user, newest first."""
    return (db.query(BloodRequest).filter(BloodRequest.requester_id == current_user.id)
            .order_by(BloodRequest.created_at.desc()).all())


@router.get("/open")
def open_requests_for_donor(
    radius_km: float = Query(50, gt=0, le=500),
    db: Session = Depends(get_db),
    donor_user: User = Depends(get_current_donor),
):
    """Pending/approved requests this donor's blood group can serve, nearest first."""
    groups_that_can_receive = [r for r, donors in COMPATIBLE_DONORS.items() if donor_user.blood_group in donors]
    rows = (db.query(BloodRequest)
            .filter(BloodRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED]),
                    BloodRequest.blood_group.in_(groups_that_can_receive))
            .order_by(BloodRequest.created_at.desc()).all())
    donor = db.query(Donor).filter(Donor.user_id == donor_user.id).first()
    elig = eligibility(donor.last_donation_date if donor else None)
    out = []
    for br in rows:
        dist = haversine(donor_user.latitude, donor_user.longitude, br.latitude, br.longitude)
        if dist is not None and dist > radius_km:
            continue
        out.append({
            "id": br.id, "blood_group": br.blood_group, "quantity": br.quantity, "urgency_level": br.urgency_level,
            "hospital_name": br.hospital_name, "location": br.location, "status": br.status.value,
            "latitude": br.latitude, "longitude": br.longitude, "notes": br.notes, "created_at": br.created_at,
            "distance_km": round(dist, 2) if dist is not None else None,
            "exact_match": br.blood_group == donor_user.blood_group,
        })
    urgency_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    out.sort(key=lambda r: (urgency_rank.get(r["urgency_level"], 4), r["distance_km"] if r["distance_km"] is not None else 1e9))
    return {"eligible": elig["eligible"] and bool(donor and donor.is_approved),
            "next_eligible_date": elig["next_eligible_date"], "requests": out}


@router.get("/{request_id}", response_model=BloodRequestResponse)
def get_request(request_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    br = _get_request(db, request_id)
    if current_user.role != UserRole.ADMIN and br.requester_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your request")
    return br


@router.post("/{request_id}/cancel", response_model=BloodRequestResponse)
def cancel_request(request_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The requester (or an admin) cancels a pending/approved request."""
    br = _get_request(db, request_id)
    if current_user.role != UserRole.ADMIN and br.requester_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your request")
    transition(db, br, RequestStatus.CANCELLED, current_user)
    return br


@router.post("/{request_id}/respond")
def respond_to_request(request_id: int, db: Session = Depends(get_db), donor_user: User = Depends(get_current_donor)):
    """A donor volunteers for a request; the requester and admins are notified (in-app + SMS)."""
    br = _get_request(db, request_id)
    if br.status not in (RequestStatus.PENDING, RequestStatus.APPROVED):
        raise HTTPException(status_code=409, detail=f"Request is {br.status.value}")
    donor = db.query(Donor).filter(Donor.user_id == donor_user.id).first()
    if not donor or not donor.is_approved:
        raise HTTPException(status_code=403, detail="Your donor profile is not approved yet")
    elig = eligibility(donor.last_donation_date)
    if not elig["eligible"]:
        raise HTTPException(status_code=409, detail=f"You are in cooldown until {elig['next_eligible_date'].date().isoformat()}")
    if donor_user.blood_group not in COMPATIBLE_DONORS.get(br.blood_group, []):
        raise HTTPException(status_code=409, detail=f"{donor_user.blood_group} cannot donate to {br.blood_group}")

    contact = f" Call {donor_user.phone}." if donor_user.phone else ""
    notify(db, br.requester, f"A donor responded to request #{br.id}",
           f"{donor_user.name} ({donor_user.blood_group}) can donate at {br.hospital_name}.{contact}",
           kind="match", sms=True, meta={"request_id": br.id, "donor_user_id": donor_user.id})
    notify_admins(db, f"Donor response for #{br.id}", f"{donor_user.name} ({donor_user.blood_group}) volunteered.",
                  kind="match", meta={"request_id": br.id, "donor_user_id": donor_user.id})
    notify(db, donor_user, "Thank you for responding",
           f"The requester has your contact. Please go to {br.hospital_name} and mention request #{br.id}.", kind="match")
    log_event(db, "donor_responded", user_id=donor_user.id, metadata={"request_id": br.id})
    return {"ok": True, "request_id": br.id}
