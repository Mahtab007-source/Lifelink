"""
Notifications: in-app feed + SMS dispatch.

SMS uses Textbelt (https://textbelt.com). Modes (SMS_MODE env):
  auto     (default) Textbelt when TEXTBELT_API_KEY is set, otherwise demo
  textbelt always try Textbelt (key "textbelt" = 1 free SMS/day)
  demo     never call the network; messages go to the SMS console log only

Whenever Textbelt fails (no credits, network error, invalid number) the message
is still recorded with provider "demo" and status "demo_fallback", so unlimited
test alerts work without paid credits. Every SMS is stored as a Notification
row (channel="sms"), which the admin SMS console reads.
"""
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Iterable, Optional, Tuple

import requests
from sqlalchemy.orm import Session

from app.models import Notification, User, UserRole

logger = logging.getLogger("app.sms")
TEXTBELT_URL = os.getenv("TEXTBELT_URL", "https://textbelt.com/text")


def sms_mode() -> str:
    mode = os.getenv("SMS_MODE", "auto").lower()
    if mode == "auto":
        return "textbelt" if os.getenv("TEXTBELT_API_KEY") else "demo"
    return mode if mode in ("textbelt", "demo") else "demo"


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    """Normalise Bangladeshi numbers to E.164 (+8801XXXXXXXXX); pass others through."""
    if not phone:
        return None
    digits = re.sub(r"[^\d+]", "", phone)
    if digits.startswith("+"):
        return digits
    if digits.startswith("880"):
        return "+" + digits
    if digits.startswith("01") and len(digits) == 11:
        return "+88" + digits
    return digits


def send_sms(phone: str, message: str) -> Tuple[str, str, dict]:
    """Returns (provider, status, info). Never raises."""
    phone = normalize_phone(phone)
    if not phone:
        return "none", "failed", {"error": "no phone number"}

    if sms_mode() == "textbelt":
        key = os.getenv("TEXTBELT_API_KEY", "textbelt")
        try:
            resp = requests.post(TEXTBELT_URL, data={"phone": phone, "message": message, "key": key}, timeout=10)
            data = resp.json()
            if data.get("success"):
                return "textbelt", "sent", {"text_id": data.get("textId"), "quota_remaining": data.get("quotaRemaining"), "phone": phone}
            error = data.get("error") or f"HTTP {resp.status_code}"
        except Exception as exc:  # network error, bad JSON, ...
            error = str(exc)
        logger.info("[SMS-DEMO-FALLBACK] Textbelt failed (%s) -> %s | %s", error, phone, message)
        return "demo", "demo_fallback", {"phone": phone, "textbelt_error": error}

    logger.info("[SMS-DEMO] To %s | %s", phone, message)
    return "demo", "demo", {"phone": phone}


def sms_text(title: str, message: str) -> str:
    return f"{title}: {message}"[:480]


def send_sms_batch(outgoing: dict) -> dict:
    """Send {key: (phone, text)} in parallel and wait for all. Returns {key: send_sms() result}.

    Alerts finish before the HTTP response, so one slow SMS must not delay the rest.
    """
    if not outgoing:
        return {}
    with ThreadPoolExecutor(max_workers=min(25, len(outgoing))) as pool:
        futures = {k: pool.submit(send_sms, phone, text) for k, (phone, text) in outgoing.items()}
        return {k: f.result() for k, f in futures.items()}


def notify(
    db: Session,
    user: User,
    title: str,
    message: str,
    kind: str = "system",
    sms: bool = False,
    meta: Optional[dict] = None,
    commit: bool = True,
    sms_result: Optional[Tuple[str, str, dict]] = None,
) -> Notification:
    """Create an in-app notification and optionally dispatch an SMS (or record one already sent)."""
    note = Notification(user_id=user.id, channel="in_app", kind=kind, title=title, message=message,
                        meta=json.dumps(meta) if meta else None, status="delivered")
    db.add(note)
    if sms and user.phone:
        provider, status, info = sms_result or send_sms(user.phone, sms_text(title, message))
        db.add(Notification(user_id=user.id, channel="sms", kind=kind, title=title, message=message,
                            provider=provider, status=status, is_read=True,
                            meta=json.dumps({**(meta or {}), **info})))
    if commit:
        db.commit()
    return note


def notify_admins(db: Session, title: str, message: str, kind: str = "system", meta: Optional[dict] = None):
    admins = db.query(User).filter(User.role == UserRole.ADMIN, User.is_active == True).all()  # noqa: E712
    for a in admins:
        notify(db, a, title, message, kind=kind, meta=meta, commit=False)
    db.commit()


def notify_many(db: Session, users: Iterable[User], title: str, message: str, kind: str, sms: bool, meta: dict) -> int:
    n = 0
    for u in users:
        notify(db, u, title, message, kind=kind, sms=sms, meta=meta, commit=False)
        n += 1
    db.commit()
    return n
