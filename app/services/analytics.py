from sqlalchemy.orm import Session
import json


def log_event(db: Session, event_type: str, user_id: int = None, metadata: dict = None):
    from app.models import AnalyticsEvent
    evt = AnalyticsEvent(event_type=event_type, user_id=user_id, meta=json.dumps(metadata) if metadata else None)
    db.add(evt)
    db.commit()  # no refresh: callers never read it back, and each query is a network round trip
    return evt
