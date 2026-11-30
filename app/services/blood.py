"""Blood group constants, red-cell compatibility, eligibility (cooldown) helpers."""
import math
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

# Red-cell compatibility: recipient -> donor groups that can give to them.
COMPATIBLE_DONORS = {
    "O-": ["O-"],
    "O+": ["O+", "O-"],
    "A-": ["A-", "O-"],
    "A+": ["A+", "A-", "O+", "O-"],
    "B-": ["B-", "O-"],
    "B+": ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
}

# Days a donor must wait after a whole-blood donation (feature requirement: 90).
COOLDOWN_DAYS = int(os.getenv("DONATION_COOLDOWN_DAYS", "90"))

# Stock thresholds in units (per blood group, across all facilities).
STOCK_CRITICAL = int(os.getenv("STOCK_CRITICAL_UNITS", "10"))
STOCK_LOW = int(os.getenv("STOCK_LOW_UNITS", "25"))
# Per-facility threshold for low-stock alerts.
FACILITY_LOW_UNITS = int(os.getenv("FACILITY_LOW_UNITS", "3"))


def normalize_group(group: Optional[str]) -> Optional[str]:
    """'o+' -> 'O+'. An unencoded '+' in a query string arrives as ' ', so 'O ' -> 'O+'."""
    if not group:
        return None
    g = group.strip().upper()
    if g in BLOOD_GROUPS:
        return g
    if group.endswith(" ") and g + "+" in BLOOD_GROUPS:
        return g + "+"
    return None


def compatible_donor_groups(recipient_group: str):
    return COMPATIBLE_DONORS.get(recipient_group, [recipient_group])


def as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """SQLite returns naive datetimes; treat them as UTC."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def eligibility(last_donation: Optional[datetime], now: Optional[datetime] = None) -> dict:
    """90-day cooldown tracker for a donor."""
    now = now or now_utc()
    last = as_utc(last_donation)
    if last is None:
        return {
            "eligible": True, "cooldown_days": COOLDOWN_DAYS, "last_donation_date": None,
            "next_eligible_date": None, "days_since_last": None, "days_remaining": 0, "progress": 1.0,
        }
    next_date = last + timedelta(days=COOLDOWN_DAYS)
    days_since = max(0, (now - last).days)
    remaining = max(0, math.ceil((next_date - now).total_seconds() / 86400))
    eligible = now >= next_date
    return {
        "eligible": eligible,
        "cooldown_days": COOLDOWN_DAYS,
        "last_donation_date": last,
        "next_eligible_date": next_date,
        "days_since_last": days_since,
        "days_remaining": 0 if eligible else remaining,
        "progress": 1.0 if eligible else round(min(1.0, days_since / COOLDOWN_DAYS), 3),
    }


def stock_level(units: int) -> str:
    if units < STOCK_CRITICAL:
        return "critical"
    if units < STOCK_LOW:
        return "low"
    return "adequate"
