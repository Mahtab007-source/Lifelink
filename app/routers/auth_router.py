from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_token_for_user,
    get_current_user,
    get_password_hash,
    verify_password,
)
from app.database import get_db
from app.models import Donor, DonorStatus, User, UserRole
from app.schemas import LoginRequest, ProfileUpdate, RegisterRequest, TokenResponse, UserResponse
from app.services.notifications import notify, notify_admins
from app.services.analytics import log_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _token_response(user: User) -> dict:
    return {
        "access_token": create_token_for_user(user),
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": user,
    }


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """
    Register a new Donor or Recipient and return a JWT.

    Donors get a donor profile that stays pending until an admin approves it;
    pending donors can log in but are not shown in donor searches.
    """
    email = payload.email.lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    role = UserRole(payload.role)
    user = User(
        name=payload.name.strip(),
        email=email,
        password=get_password_hash(payload.password),
        phone=payload.phone,
        location=payload.location,
        blood_group=payload.blood_group,
        latitude=payload.latitude,
        longitude=payload.longitude,
        role=role,
        is_active=True,
        # Recipients are usable immediately; donors need admin approval.
        is_approved=role == UserRole.RECIPIENT,
    )
    db.add(user)
    db.flush()

    if role == UserRole.DONOR:
        db.add(Donor(user_id=user.id, availability_status=DonorStatus.AVAILABLE, is_approved=False))

    db.commit()
    db.refresh(user)
    log_event(db, "user_registered", user_id=user.id, metadata={"role": role.value})
    request.state.audit_user = user
    notify(db, user, "Welcome to LifeLink", "Your account is ready." + (
        " Your donor profile is awaiting admin approval." if role == UserRole.DONOR else ""), kind="system")
    if role == UserRole.DONOR:
        notify_admins(db, "New donor registration", f"{user.name} ({user.blood_group}) is waiting for approval.",
                      kind="donor", meta={"user_id": user.id})
    return _token_response(user)


@router.post("/login", response_model=TokenResponse)
def login(credentials: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Exchange email + password for a JWT. Send it as `Authorization: Bearer <token>`."""
    user = db.query(User).filter(func.lower(User.email) == credentials.email.lower()).first()
    if not user or not verify_password(credentials.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is deactivated")
    request.state.audit_user = user
    return _token_response(user)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user."""
    return current_user


@router.put("/me", response_model=UserResponse)
def update_me(update: ProfileUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Update your own profile (phone, location, coordinates, blood group)."""
    data = update.model_dump(exclude_unset=True)
    if current_user.role == UserRole.DONOR and "blood_group" in data and data["blood_group"] is None:
        raise HTTPException(status_code=422, detail="Donors must keep a blood group")
    for k, v in data.items():
        setattr(current_user, k, v)
    db.commit()
    db.refresh(current_user)
    return current_user
