"""
Emergency blood request status workflow + automated alert dispatch.

    pending  -> approved | rejected | cancelled
    approved -> fulfilled | cancelled | rejected
    rejected -> approved | pending        (admin re-review)
    fulfilled, cancelled                  terminal

Alerts: high/critical requests alert matched donors as soon as they are
created; low/medium requests are alerted once an admin approves them.
"""
import logging
import os

from fastapi import HTTPException

from app.models import BloodRequest, RequestStatus, User
from app.services.analytics import log_event
from app.services.blood import now_utc
from app.services.matcher import rank_donors
from app.services.notifications import notify, send_sms_batch, sms_text

logger = logging.getLogger("app.workflow")

ALLOWED = {
    RequestStatus.PENDING: {RequestStatus.APPROVED, RequestStatus.REJECTED, RequestStatus.CANCELLED},
    RequestStatus.APPROVED: {RequestStatus.FULFILLED, RequestStatus.CANCELLED, RequestStatus.REJECTED},
    RequestStatus.REJECTED: {RequestStatus.APPROVED, RequestStatus.PENDING},
    RequestStatus.FULFILLED: set(),
    RequestStatus.CANCELLED: set(),
}
EMERGENCY = {"high", "critical"}
ALERT_TOP_N = int(os.getenv("ALERT_TOP_N_DONORS", "10"))

STATUS_MESSAGES = {
    RequestStatus.APPROVED: "has been approved. Matching donors are being alerted.",
    RequestStatus.REJECTED: "was rejected by an administrator.",
    RequestStatus.FULFILLED: "has been fulfilled. Thank you for using LifeLink.",
    RequestStatus.CANCELLED: "was cancelled.",
    RequestStatus.PENDING: "is pending review again.",
}


def transition(db, br: BloodRequest, new_status: RequestStatus, actor: User) -> bool:
    """Validate + apply a status change. Returns True if donor alerts should be dispatched."""
    if new_status == br.status:
        return False
    if new_status not in ALLOWED[br.status]:
        raise HTTPException(status_code=409, detail=f"Cannot change request from '{br.status.value}' to '{new_status.value}'")
    old = br.status
    br.status = new_status
    if new_status == RequestStatus.FULFILLED:
        br.fulfilled_at = now_utc()
    db.commit()
    db.refresh(br)
    log_event(db, f"request_{new_status.value}", user_id=actor.id, metadata={"request_id": br.id, "from": old.value})
    if br.requester_id != actor.id:
        notify(db, br.requester, f"Request #{br.id} {new_status.value}",
               f"Your request for {br.quantity:g} unit(s) of {br.blood_group} at {br.hospital_name} {STATUS_MESSAGES[new_status]}",
               kind="status", sms=new_status in (RequestStatus.APPROVED, RequestStatus.FULFILLED),
               meta={"request_id": br.id, "status": new_status.value})
    return new_status == RequestStatus.APPROVED and br.alerts_dispatched_at is None


def dispatch_alerts(db, br: BloodRequest, donor_ids=None, sms: bool = True) -> int:
    """Alert top-matched (or chosen) donors by in-app notification + SMS.

    Returns only after every alert is sent and saved. Serverless functions can be frozen
    once the response is out, so never defer this until afterwards. It reuses the request's
    session, because a second connection per request can exhaust the pool.
    """
    request_id = br.id
    try:
        db.refresh(br)
        if br.status in (RequestStatus.REJECTED, RequestStatus.CANCELLED, RequestStatus.FULFILLED):
            return 0
        matches = rank_donors(db, br, limit=200 if donor_ids else ALERT_TOP_N)["matches"]
        if donor_ids:
            wanted = set(donor_ids)
            matches = [m for m in matches if m["donor_id"] in wanted]
        users = [db.get(User, m["user_id"]) for m in matches]
        dist = {m["user_id"]: m["distance_km"] for m in matches}
        title = f"{br.urgency_level.upper()}: {br.blood_group} blood needed"
        texts = {}
        for u in users:
            where = f" ({dist[u.id]:.1f} km away)" if dist.get(u.id) is not None else ""
            texts[u.id] = f"{br.quantity:g} unit(s) needed at {br.hospital_name}{where}. Open LifeLink to respond."
        outgoing = {u.id: (u.phone, sms_text(title, texts[u.id])) for u in users if sms and u.phone}
        sent = send_sms_batch(outgoing)
        n = 0
        for u in users:
            notify(db, u, title, texts[u.id], kind="request", sms=sms, meta={"request_id": request_id},
                   commit=False, sms_result=sent.get(u.id))
            n += 1
        br.alerts_dispatched_at = now_utc()
        db.commit()
        log_event(db, "alerts_dispatched", metadata={"request_id": request_id, "donors": n})
        return n
    except Exception:
        logger.exception("alert dispatch failed for request %s", request_id)
        db.rollback()
        return 0

