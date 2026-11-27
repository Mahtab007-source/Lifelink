from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from typing import Optional, List, Literal
from datetime import datetime, date
from app.models import UserRole, RequestStatus, DonorStatus


# User Schemas
class UserBase(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    location: Optional[str] = None
    blood_group: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class UserCreate(UserBase):
    password: str


class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    blood_group: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class UserResponse(UserBase):
    id: int
    role: UserRole
    is_active: bool
    is_approved: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# Donor Schemas
class DonorBase(BaseModel):
    availability_status: DonorStatus
    last_donation_date: Optional[datetime] = None


class DonorResponse(DonorBase):
    id: int
    user_id: int
    total_donations: int
    is_approved: bool
    created_at: datetime
    user: UserResponse

    model_config = ConfigDict(from_attributes=True)


# Blood Request Schemas
class BloodRequestBase(BaseModel):
    blood_group: str
    quantity: float
    hospital_name: str
    urgency_level: str
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    notes: Optional[str] = None


# Additional schemas
class NotificationResponse(BaseModel):
    id: int
    user_id: int
    channel: str
    message: str
    meta: Optional[dict] = None
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DonationResponse(BaseModel):
    id: int
    donor_id: int
    recipient_id: Optional[int]
    blood_request_id: Optional[int] = None
    facility_id: Optional[int] = None
    units: float
    donation_date: datetime

    model_config = ConfigDict(from_attributes=True)


class AnalyticsEventResponse(BaseModel):
    id: int
    event_type: str
    user_id: Optional[int]
    meta: Optional[dict]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BloodRequestCreate(BloodRequestBase):
    quantity: float = Field(..., gt=0, le=20)
    urgency_level: Literal["low", "medium", "high", "critical"]
    hospital_name: str = Field("", max_length=255)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    facility_id: Optional[int] = None

    @field_validator("blood_group")
    @classmethod
    def _bg(cls, v):
        v = v.strip().upper()
        if v not in VALID_BLOOD_GROUPS:
            raise ValueError(f"blood_group must be one of {sorted(VALID_BLOOD_GROUPS)}")
        return v

    @model_validator(mode="after")
    def _where(self):
        if not self.facility_id and not self.hospital_name.strip():
            raise ValueError("Provide facility_id or hospital_name")
        return self


class BloodRequestResponse(BloodRequestBase):
    id: int
    requester_id: int
    status: RequestStatus
    facility_id: Optional[int] = None
    alerts_dispatched_at: Optional[datetime] = None
    fulfilled_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    requester: UserResponse

    model_config = ConfigDict(from_attributes=True)


# Admin Schemas
class AdminUserRoleUpdate(BaseModel):
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    is_approved: Optional[bool] = None


class AdminDonorApproval(BaseModel):
    is_approved: bool


class AdminRequestApproval(BaseModel):
    status: RequestStatus


class SystemActivityResponse(BaseModel):
    total_users: int
    total_donors: int
    approved_donors: int
    pending_donor_registrations: int
    total_blood_requests: int
    pending_requests: int
    approved_requests: int
    fulfilled_requests: int
    available_donors_by_blood_group: dict
    active_donors_count: int



# ============ Auth Schemas ============
VALID_BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    # Self-registration is limited to donor/recipient; admins are promoted by an admin.
    role: Literal["donor", "recipient"] = "recipient"
    phone: Optional[str] = Field(None, max_length=20)
    location: Optional[str] = Field(None, max_length=255)
    blood_group: Optional[str] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)

    @field_validator("blood_group")
    @classmethod
    def _valid_blood_group(cls, v):
        if v is None:
            return v
        v = v.strip().upper()
        if v not in VALID_BLOOD_GROUPS:
            raise ValueError(f"blood_group must be one of {sorted(VALID_BLOOD_GROUPS)}")
        return v

    @model_validator(mode="after")
    def _donor_needs_blood_group(self):
        if self.role == "donor" and not self.blood_group:
            raise ValueError("blood_group is required when registering as a donor")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


# ============ Donor self-service Schemas ============
class DonorAvailabilityUpdate(BaseModel):
    availability_status: DonorStatus


class DonorProfileResponse(DonorResponse):
    pass


class NearbyDonorResponse(BaseModel):
    donor_id: int
    name: str
    blood_group: Optional[str]
    location: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    phone: Optional[str]
    last_donation_date: Optional[datetime]
    total_donations: int
    distance_km: Optional[float]


# ============ Phase 2 ============
class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    phone: Optional[str] = Field(None, max_length=20)
    location: Optional[str] = Field(None, max_length=255)
    blood_group: Optional[str] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)

    @field_validator("blood_group")
    @classmethod
    def _bg(cls, v):
        if v is None:
            return v
        v = v.strip().upper()
        if v not in VALID_BLOOD_GROUPS:
            raise ValueError(f"blood_group must be one of {sorted(VALID_BLOOD_GROUPS)}")
        return v


class EligibilityResponse(BaseModel):
    eligible: bool
    cooldown_days: int
    last_donation_date: Optional[datetime]
    next_eligible_date: Optional[datetime]
    days_since_last: Optional[int]
    days_remaining: int
    progress: float
    availability_status: DonorStatus
    is_approved: bool
    total_donations: int


class StockAdjust(BaseModel):
    blood_group: str
    units: Optional[int] = Field(None, ge=0, le=10000, description="Set absolute units")
    delta: Optional[int] = Field(None, ge=-10000, le=10000, description="Or add/remove units")
    reason: Optional[str] = Field(None, max_length=200)

    @field_validator("blood_group")
    @classmethod
    def _bg(cls, v):
        v = v.strip().upper()
        if v not in VALID_BLOOD_GROUPS:
            raise ValueError(f"blood_group must be one of {sorted(VALID_BLOOD_GROUPS)}")
        return v

    @model_validator(mode="after")
    def _one(self):
        if (self.units is None) == (self.delta is None):
            raise ValueError("Provide exactly one of units or delta")
        return self


class FacilityCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    facility_type: Literal["hospital", "blood_bank"]
    address: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=30)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    open_24h: bool = False


class DonationCreate(BaseModel):
    donor_id: int = Field(..., description="Donor profile id")
    units: float = Field(1.0, gt=0, le=2)
    facility_id: Optional[int] = None
    blood_request_id: Optional[int] = None


class MatchNotifyRequest(BaseModel):
    donor_ids: List[int] = Field(..., min_length=1, max_length=50)
    sms: bool = True


class ScreeningAnswers(BaseModel):
    age: Optional[int] = Field(None, ge=10, le=100)
    weight_kg: Optional[float] = Field(None, ge=20, le=250)
    sex: Optional[Literal["male", "female", "other"]] = None
    hemoglobin: Optional[float] = Field(None, ge=3, le=25)
    last_donation_date: Optional[date] = None
    feeling_unwell: bool = False
    fever_or_infection_14d: bool = False
    on_antibiotics: bool = False
    tattoo_or_piercing_6m: bool = False
    surgery_6m: bool = False
    pregnant_or_breastfeeding: bool = False
    malaria_or_dengue_6m: bool = False
    alcohol_24h: bool = False
    poor_sleep: bool = False
    chronic_conditions: List[Literal["hiv_hepatitis", "cancer", "heart_disease", "bleeding_disorder",
                                     "diabetes_insulin", "epilepsy"]] = []


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., min_length=1, max_length=30)
    answers: Optional[ScreeningAnswers] = None


class SmsTestRequest(BaseModel):
    phone: str = Field(..., min_length=6, max_length=20)
    message: str = Field("LifeLink test alert: SMS pipeline is working.", min_length=1, max_length=320)
