"""
AI Tool #1 - Smart Donor-Recipient Matcher.

A transparent weighted scoring model (no black box): every donor gets a 0-100
score plus a per-factor breakdown and human-readable reasons.

Factors
  compatibility  exact ABO/Rh match = 1.0, compatible substitute = 0.75
                 (O- universal donor kept for when it's really needed = 0.6)
  distance       exponential decay; the decay distance shrinks as urgency rises,
                 because a critical request needs someone who can arrive fast
  reliability    donation track record (more past donations -> more likely to show)
  readiness      how long since cooldown ended (rested donors first)

Urgency changes the weights: critical requests weigh distance most heavily,
low-urgency requests weigh compatibility (saving O- stock) and reliability.
Ineligible donors (inside the 90-day cooldown, unavailable, unapproved,
inactive) are never returned.
"""
import math
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models import BloodRequest, Donor, DonorStatus, User
from app.services.blood import as_utc, compatible_donor_groups, eligibility, now_utc
from app.services.geo import haversine

URGENCY_PROFILES = {
    #            weights: compat, distance, reliability, readiness ; decay km ; search radius km
    "critical": ({"compatibility": 0.25, "distance": 0.50, "reliability": 0.15, "readiness": 0.10}, 4.0, 25.0),
    "high":     ({"compatibility": 0.30, "distance": 0.40, "reliability": 0.18, "readiness": 0.12}, 6.0, 30.0),
    "medium":   ({"compatibility": 0.35, "distance": 0.30, "reliability": 0.20, "readiness": 0.15}, 9.0, 40.0),
    "low":      ({"compatibility": 0.40, "distance": 0.25, "reliability": 0.20, "readiness": 0.15}, 12.0, 50.0),
}


def _compat_score(recipient: str, donor: str) -> float:
    if donor == recipient:
        return 1.0
    if donor == "O-":
        return 0.6
    return 0.75


def rank_donors(db: Session, br: BloodRequest, limit: int = 20, radius_km: Optional[float] = None) -> dict:
    urgency = (br.urgency_level or "medium").lower()
    weights, decay_km, default_radius = URGENCY_PROFILES.get(urgency, URGENCY_PROFILES["medium"])
    radius = radius_km or default_radius
    groups = compatible_donor_groups(br.blood_group)
    now = now_utc()

    candidates = (
        db.query(Donor).join(User)
        .filter(
            User.blood_group.in_(groups),
            User.is_active == True,  # noqa: E712
            Donor.is_approved == True,  # noqa: E712
            Donor.availability_status != DonorStatus.UNAVAILABLE,
        ).all()
    )

    ranked: List[dict] = []
    excluded = {"cooldown": 0, "out_of_range": 0, "no_location": 0}
    for d in candidates:
        u: User = d.user
        elig = eligibility(d.last_donation_date, now)
        if not elig["eligible"]:
            excluded["cooldown"] += 1
            continue

        has_geo = None not in (br.latitude, br.longitude, u.latitude, u.longitude)
        dist = haversine(br.latitude, br.longitude, u.latitude, u.longitude) if has_geo else None
        if dist is None and br.latitude is not None:
            excluded["no_location"] += 1
            continue
        if dist is not None and dist > radius:
            excluded["out_of_range"] += 1
            continue

        compat = _compat_score(br.blood_group, u.blood_group)
        dist_score = math.exp(-dist / decay_km) if dist is not None else 0.3
        reliability = min(1.0, math.log1p(d.total_donations or 0) / math.log1p(10))
        last = as_utc(d.last_donation_date)
        rested_days = (elig["days_since_last"] - elig["cooldown_days"]) if last else 180
        readiness = min(1.0, 0.5 + max(0, rested_days) / 360)

        factors = {"compatibility": compat, "distance": dist_score, "reliability": reliability, "readiness": readiness}
        score = round(100 * sum(weights[k] * v for k, v in factors.items()), 1)

        reasons = []
        reasons.append("Exact blood group match" if compat == 1.0 else f"{u.blood_group} is compatible with {br.blood_group}")
        if u.blood_group == "O-" and br.blood_group != "O-":
            reasons.append("Universal donor (O-) - ranked lower to preserve scarce O- supply")
        if dist is not None:
            reasons.append(f"{dist:.1f} km from {br.hospital_name}")
        reasons.append(f"{d.total_donations} previous donation(s)" if d.total_donations else "First-time donor")
        if last:
            reasons.append(f"Last donated {elig['days_since_last']} days ago (eligible)")

        ranked.append({
            "donor_id": d.id,
            "user_id": u.id,
            "name": u.name,
            "blood_group": u.blood_group,
            "phone": u.phone,
            "location": u.location,
            "latitude": u.latitude,
            "longitude": u.longitude,
            "distance_km": round(dist, 2) if dist is not None else None,
            "total_donations": d.total_donations,
            "last_donation_date": last,
            "score": score,
            "factors": {k: round(v, 3) for k, v in factors.items()},
            "reasons": reasons,
        })

    ranked.sort(key=lambda r: (-r["score"], r["distance_km"] if r["distance_km"] is not None else 1e9))
    return {
        "request_id": br.id,
        "blood_group": br.blood_group,
        "urgency_level": urgency,
        "compatible_groups": groups,
        "radius_km": radius,
        "weights": weights,
        "total_candidates": len(candidates),
        "excluded": excluded,
        "matches": ranked[:limit],
    }
