from sqlalchemy import Column, Integer, String, Boolean, DateTime, Enum, ForeignKey, Text, Float, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func, false
from app.database import Base
import enum


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    DONOR = "donor"
    RECIPIENT = "recipient"


class RequestStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class DonorStatus(str, enum.Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DONATED_RECENTLY = "donated_recently"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)  # Hashed password
    phone = Column(String(20), nullable=True)
    location = Column(String(255), nullable=True)
    blood_group = Column(String(5), nullable=True)
    role = Column(Enum(UserRole), default=UserRole.RECIPIENT, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_approved = Column(Boolean, default=False, nullable=False)  # For donor approval
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Optional geolocation for mapping features
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    # Relationships
    donor_profile = relationship("Donor", back_populates="user", uselist=False)
    blood_requests = relationship("BloodRequest", back_populates="requester")
    donations = relationship("Donation", back_populates="donor_user", foreign_keys="Donation.donor_id")
    notifications = relationship("Notification", back_populates="user")


class Donation(Base):
    __tablename__ = "donations"

    id = Column(Integer, primary_key=True, index=True)
    donor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recipient_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    blood_request_id = Column(Integer, ForeignKey("blood_requests.id"), nullable=True)
    units = Column(Float, nullable=False, default=1.0)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=True)
    donation_date = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    donor_user = relationship("User", foreign_keys=[donor_id], back_populates="donations")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    channel = Column(String(20), nullable=False)  # 'in_app' | 'sms' | 'email'
    kind = Column(String(30), nullable=True)  # request | match | status | stock | donation | system
    title = Column(String(150), nullable=True)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, server_default=false(), nullable=False)
    provider = Column(String(30), nullable=True)  # sms: textbelt | demo
    meta = Column(Text, nullable=True)
    status = Column(String(20), default="pending", server_default="pending", nullable=False)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="notifications")


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(100), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    meta = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())



class Donor(Base):
    __tablename__ = "donors"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    availability_status = Column(Enum(DonorStatus), default=DonorStatus.AVAILABLE, nullable=False)
    last_donation_date = Column(DateTime(timezone=True), nullable=True)
    total_donations = Column(Integer, default=0, nullable=False)
    is_approved = Column(Boolean, default=False, nullable=False)  # Admin approval for donor registration
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    user = relationship("User", back_populates="donor_profile", lazy="selectin")  # avoid a query per donor (each is a round trip to Neon)


class BloodRequest(Base):
    __tablename__ = "blood_requests"

    id = Column(Integer, primary_key=True, index=True)
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    blood_group = Column(String(5), nullable=False)
    quantity = Column(Float, nullable=False)  # in units
    hospital_name = Column(String(255), nullable=False)
    urgency_level = Column(String(20), nullable=False)  # low, medium, high, critical
    status = Column(Enum(RequestStatus), default=RequestStatus.PENDING, nullable=False)
    location = Column(String(255), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=True)
    alerts_dispatched_at = Column(DateTime(timezone=True), nullable=True)
    fulfilled_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    requester = relationship("User", back_populates="blood_requests", lazy="selectin")
    facility = relationship("Facility")



class Facility(Base):
    """Hospital or blood bank with a location (Hospital & Blood Bank Geo-Locator)."""
    __tablename__ = "facilities"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    facility_type = Column(String(20), nullable=False)  # 'hospital' | 'blood_bank'
    address = Column(String(255), nullable=True)
    phone = Column(String(30), nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    open_24h = Column(Boolean, default=False, server_default=false(), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    stock = relationship("BloodStock", back_populates="facility", cascade="all, delete-orphan", lazy="selectin")


class BloodStock(Base):
    """Units of a blood group held at a facility (Blood Inventory)."""
    __tablename__ = "blood_stock"
    __table_args__ = (UniqueConstraint("facility_id", "blood_group", name="uq_stock_facility_group"),)

    id = Column(Integer, primary_key=True, index=True)
    facility_id = Column(Integer, ForeignKey("facilities.id"), nullable=False)
    blood_group = Column(String(5), nullable=False)
    units = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    facility = relationship("Facility", back_populates="stock")


class AuditLog(Base):
    """Automatically written for every state-changing API call (see app/services/audit.py)."""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    user_email = Column(String(100), nullable=True)
    action = Column(String(150), nullable=False)
    method = Column(String(10), nullable=False)
    path = Column(String(255), nullable=False)
    status_code = Column(Integer, nullable=False)
    ip_address = Column(String(64), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
