"""
Donor-facing endpoints.

- /donors/search             any authenticated user (live donor map, recipients)
- /donors/me, /donors/me/*   the logged-in donor only (profile, 90-day eligibility tracker)
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import get_current_donor, get_current_user
from app.database import get_db
from app.models import Donation, Donor, DonorStatus, User, UserRole
from app.schemas import (
    DonationResponse,
    DonorAvailabilityUpdate,
    DonorProfileResponse,
    EligibilityResponse,
    NearbyDonorResponse,
)
from app.services.blood import compatible_donor_groups, eligibility, normalize_group
from app.services.geo import haversine

router = APIRouter(prefix="/donors", tags=["Donors"])


def _get_donor_profile(db: Session, user: User) -> Donor:
    donor = db.query(Donor).filter(Donor.user_id == user.id).first()
    if not donor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donor profile not found")
    return donor


def refresh_cooldown(donor: Donor) -> bool:
    """Flip DONATED_RECENTLY -> AVAILABLE once the cooldown is over. Returns True if changed."""
    if donor.availability_status == DonorStatus.DONATED_RECENTLY and eligibility(donor.last_donation_date)["eligible"]:
        donor.availability_status = DonorStatus.AVAILABLE
        return True
    return False


def _parse_group(value: Optional[str], name: str) -> Optional[str]:
    if not value:
        return None
    g = normalize_group(value)
    if not g:
        raise HTTPException(status_code=422, detail=f"Invalid {name} '{value}'")
    return g


@router.get("/search", response_model=List[NearbyDonorResponse])
def search_donors(
    blood_group: Optional[str] = Query(None, description="Exact donor group, e.g. O+ (URL-encode '+' as %2B)"),
    compatible_with: Optional[str] = Query(None, description="Recipient group: return all compatible donor groups"),
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    radius_km: float = Query(10.0, gt=0, le=500),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Approved, active donors who are available AND past their 90-day cooldown.
    With `lat`/`lon`, results are limited to `radius_km` and sorted nearest first.
    """
    blood_group = _parse_group(blood_group, "blood_group")
    compatible_with = _parse_group(compatible_with, "compatible_with")
    if (lat is None) != (lon is None):
        raise HTTPException(status_code=422, detail="Provide both lat and lon, or neither")

    query = db.query(Donor).join(User).filter(
        Donor.is_approved == True,  # noqa: E712
        Donor.availability_status != DonorStatus.UNAVAILABLE,
        User.is_active == True,  # noqa: E712
    )
    if blood_group:
        query = query.filter(User.blood_group == blood_group)
    if compatible_with:
        query = query.filter(User.blood_group.in_(compatible_donor_groups(compatible_with)))

    results, changed = [], False
    for d in query.all():
        changed |= refresh_cooldown(d)
        if d.availability_status != DonorStatus.AVAILABLE:
            continue
        u = d.user
        dist = None
        if lat is not None:
            dist = haversine(lat, lon, u.latitude, u.longitude)
            if dist is None or dist > radius_km:
                continue
            dist = round(dist, 2)
        results.append(NearbyDonorResponse(
            donor_id=d.id, name=u.name, blood_group=u.blood_group, location=u.location,
            latitude=u.latitude, longitude=u.longitude,
            # contact details only for admins; recipients reach donors via requests
            phone=u.phone if current_user.role == UserRole.ADMIN else None,
            last_donation_date=d.last_donation_date, total_donations=d.total_donations, distance_km=dist,
        ))
    if changed:
        db.commit()
    results.sort(key=lambda r: (r.distance_km is None, r.distance_km or 0))
    return results[:limit]


@router.get("/me", response_model=DonorProfileResponse)
def get_my_donor_profile(db: Session = Depends(get_db), donor_user: User = Depends(get_current_donor)):
    """The logged-in donor's profile (includes approval status)."""
    donor = _get_donor_profile(db, donor_user)
    if refresh_cooldown(donor):
        db.commit()
        db.refresh(donor)
    return donor


@router.get("/me/eligibility", response_model=EligibilityResponse)
def get_my_eligibility(db: Session = Depends(get_db), donor_user: User = Depends(get_current_donor)):
    """90-day cooldown tracker: next eligible date, days remaining, progress (0..1)."""
    donor = _get_donor_profile(db, donor_user)
    if refresh_cooldown(donor):
        db.commit()
    return {**eligibility(donor.last_donation_date), "availability_status": donor.availability_status,
            "is_approved": donor.is_approved, "total_donations": donor.total_donations}


@router.put("/me/availability", response_model=DonorProfileResponse)
def update_my_availability(
    update: DonorAvailabilityUpdate,
    db: Session = Depends(get_db),
    donor_user: User = Depends(get_current_donor),
):
    """Donor toggles availability. Cannot become 'available' during the 90-day cooldown."""
    donor = _get_donor_profile(db, donor_user)
    elig = eligibility(donor.last_donation_date)
    if update.availability_status == DonorStatus.AVAILABLE and not elig["eligible"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You are in the {elig['cooldown_days']}-day cooldown. "
                   f"Eligible again on {elig['next_eligible_date'].date().isoformat()}.",
        )
    if update.availability_status == DonorStatus.DONATED_RECENTLY:
        raise HTTPException(status_code=422, detail="'donated_recently' is set automatically when a donation is recorded")
    donor.availability_status = update.availability_status
    db.commit()
    db.refresh(donor)
    return donor


@router.get("/me/donations", response_model=List[DonationResponse])
def get_my_donation_history(db: Session = Depends(get_db), donor_user: User = Depends(get_current_donor)):
    """The logged-in donor's donation history, newest first."""
    return (
        db.query(Donation)
        .filter(Donation.donor_id == donor_user.id)
        .order_by(Donation.donation_date.desc())
        .all()
    )
