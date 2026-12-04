"""AI Tool #1 (Smart Donor-Recipient Matcher) and AI Tool #2 (Eligibility Screener)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_admin, get_current_user
from app.database import get_db
from app.models import BloodRequest, Donor, User, UserRole
from app.schemas import ChatRequest, MatchNotifyRequest, ScreeningAnswers
from app.services import screener
from app.services.analytics import log_event
from app.services.matcher import rank_donors
from app.services.workflow import dispatch_alerts

router = APIRouter(tags=["AI Tools"])


# ---------------------------------------------------------------- matcher
@router.get("/matcher/requests/{request_id}")
def match_donors(
    request_id: int,
    limit: int = Query(20, ge=1, le=100),
    radius_km: Optional[float] = Query(None, gt=0, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Ranked donors for a request (admin, or the recipient who created it)."""
    br = db.get(BloodRequest, request_id)
    if not br:
        raise HTTPException(status_code=404, detail="Blood request not found")
    if user.role != UserRole.ADMIN and br.requester_id != user.id:
        raise HTTPException(status_code=403, detail="Not your request")
    result = rank_donors(db, br, limit=limit, radius_km=radius_km)
    if user.role != UserRole.ADMIN:  # recipients don't get donors' phone numbers until a donor responds
        for m in result["matches"]:
            m["phone"] = None
    return result


@router.post("/matcher/requests/{request_id}/notify")
def notify_matched_donors(
    request_id: int,
    body: MatchNotifyRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Admin alerts selected matched donors (in-app + SMS)."""
    br = db.get(BloodRequest, request_id)
    if not br:
        raise HTTPException(status_code=404, detail="Blood request not found")
    found = {d.id for d in db.query(Donor).filter(Donor.id.in_(body.donor_ids))}
    missing = set(body.donor_ids) - found
    if missing:
        raise HTTPException(status_code=404, detail=f"Unknown donor ids: {sorted(missing)}")
    alerted = dispatch_alerts(db, br, body.donor_ids, body.sms)
    return {"alerted": alerted, "request_id": request_id}


# ---------------------------------------------------------------- screener
@router.get("/screener/status")
def screener_status(_: User = Depends(get_current_user)):
    provider = screener.llm_provider()
    return {"provider": provider, "llm_enabled": provider != "fallback", "disclaimer": screener.DISCLAIMER}


@router.post("/screener/assess")
def assess_eligibility(answers: ScreeningAnswers, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Deterministic eligibility verdict. Donors' last donation date is filled from their record."""
    data = answers.model_dump()
    if user.role == UserRole.DONOR and not data.get("last_donation_date"):
        donor = db.query(Donor).filter(Donor.user_id == user.id).first()
        if donor and donor.last_donation_date:
            data["last_donation_date"] = donor.last_donation_date.date()
    result = screener.assess(data)
    log_event(db, "screening_completed", user_id=user.id, metadata={"verdict": result["verdict"]})
    return result


@router.post("/screener/chat")
def screener_chat(body: ChatRequest, user: User = Depends(get_current_user)):
    """Chat with the screener (Gemini/Groq if configured, deterministic fallback otherwise)."""
    assessment = screener.assess(body.answers.model_dump()) if body.answers else None
    return screener.chat([m.model_dump() for m in body.messages], assessment)
