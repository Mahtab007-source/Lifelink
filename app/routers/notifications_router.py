"""Live in-app notification feed (the frontend polls /notifications?since_id=...)."""
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Notification, User

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _item(n: Notification) -> dict:
    return {
        "id": n.id, "kind": n.kind, "title": n.title, "message": n.message, "is_read": n.is_read,
        "created_at": n.created_at, "meta": json.loads(n.meta) if n.meta else None,
    }


@router.get("")
def list_notifications(
    limit: int = Query(30, ge=1, le=100),
    since_id: Optional[int] = Query(None, description="Only notifications newer than this id (for polling)"),
    unread_only: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    base = db.query(Notification).filter(Notification.user_id == user.id, Notification.channel == "in_app")
    unread = base.filter(Notification.is_read == False).count()  # noqa: E712
    q = base
    if since_id:
        q = q.filter(Notification.id > since_id)
    if unread_only:
        q = q.filter(Notification.is_read == False)  # noqa: E712
    items = q.order_by(Notification.id.desc()).limit(limit).all()
    return {"unread_count": unread, "items": [_item(n) for n in items]}


@router.post("/read-all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = (db.query(Notification)
         .filter(Notification.user_id == user.id, Notification.channel == "in_app", Notification.is_read == False)  # noqa: E712
         .update({Notification.is_read: True}, synchronize_session=False))
    db.commit()
    return {"updated": n}


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return _item(n)
