"""
JWT authentication + role-based access control.

Usage in routers:
    current_user: User = Depends(get_current_user)            # any logged-in user
    admin: User = Depends(get_current_admin)                  # admin only
    donor: User = Depends(require_roles(UserRole.DONOR))      # donor only
    user: User = Depends(require_roles(UserRole.RECIPIENT, UserRole.ADMIN))
"""
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserRole

load_dotenv()
logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    if os.getenv("VERCEL"):
        # Each instance would invent its own key and reject the others' tokens.
        raise RuntimeError("SECRET_KEY is not set. Add it in Vercel: Project Settings > Environment Variables.")
    # Never fall back to a well-known hard-coded key. An ephemeral key keeps dev
    # usable, but every token is invalidated when the process restarts.
    SECRET_KEY = secrets.token_urlsafe(64)
    logger.warning("SECRET_KEY is not set; using an ephemeral random key. Set SECRET_KEY in .env.")

ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# pbkdf2_sha256: pure-python, no bcrypt>=4.1 / passlib incompatibility issues
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
security = HTTPBearer(auto_error=False)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    # RFC 7519: "sub" must be a string. python-jose rejects non-string subjects
    # on decode, which previously made every issued token unusable.
    if "sub" in to_encode:
        to_encode["sub"] = str(to_encode["sub"])
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_token_for_user(user: User) -> str:
    return create_access_token({"sub": user.id, "role": user.role.value})


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise credentials_exception

    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is deactivated")
    return user


def require_roles(*roles: UserRole):
    """Dependency factory: allow only users whose role is in `roles`."""
    allowed = set(roles)

    def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Not enough permissions. Requires role: {', '.join(r.value for r in roles)}.",
            )
        return current_user

    return checker


get_current_admin = require_roles(UserRole.ADMIN)
get_current_donor = require_roles(UserRole.DONOR)
get_current_recipient = require_roles(UserRole.RECIPIENT)
