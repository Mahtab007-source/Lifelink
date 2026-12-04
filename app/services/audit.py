"""
Automated audit logging.

AuditMiddleware records every state-changing request (POST/PUT/PATCH/DELETE) and
every report export, with the acting user (from the JWT, or set by an endpoint
via `request.state.audit_user`, e.g. on login), the route, path parameters,
status code and client IP. Request bodies are never stored (no passwords).
"""
import json
import logging

from jose import jwt
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.database import SessionLocal
from app.models import AuditLog, User

logger = logging.getLogger("app.audit")
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


def _should_audit(request: Request) -> bool:
    if request.method in MUTATING:
        return True
    p = request.url.path
    return request.method == "GET" and ("/export" in p or p.endswith(".csv") or "/reports/" in p)


def _user_id_from_token(request: Request):
    from app.auth import ALGORITHM, SECRET_KEY  # late import avoids cycles
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    try:
        return int(jwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM]).get("sub"))
    except Exception:
        return None


def _write(entry: dict, user_id, user_email):
    db = SessionLocal()
    try:
        if user_id and not user_email:
            u = db.get(User, user_id)
            user_email = u.email if u else None
        db.add(AuditLog(user_id=user_id, user_email=user_email, **entry))
        db.commit()
    except Exception:  # auditing must never break the request
        logger.exception("failed to write audit log")
        db.rollback()
    finally:
        db.close()


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if not _should_audit(request):
            return response
        route = request.scope.get("route")
        name = getattr(route, "name", None) or request.url.path
        details = {}
        if request.scope.get("path_params"):
            details["params"] = request.scope["path_params"]
        if request.url.query:
            details["query"] = request.url.query[:300]
        actor = getattr(request.state, "audit_user", None)
        user_id = actor.id if actor is not None else _user_id_from_token(request)
        entry = {
            "action": name.replace("_", " ")[:150],
            "method": request.method,
            "path": (getattr(route, "path", None) or request.url.path)[:255],
            "status_code": response.status_code,
            "ip_address": request.client.host if request.client else None,
            "details": json.dumps(details) if details else None,
        }
        await run_in_threadpool(_write, entry, user_id, actor.email if actor is not None else None)
        return response
