import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal, is_remote
if is_remote():
    sys.exit("This script writes test users; refusing to run against a remote database.")
from app.models import User, Donor, DonorStatus
from app.auth import get_password_hash, create_access_token

# Setup DB
db = SessionLocal()

# Create donor user
donor_user = User(
    name='Donor One',
    email='donor1@example.com',
    password=get_password_hash('password123'),
    phone='+1234567890',
    location='Test City',
    blood_group='A+',
    latitude=23.8103,
    longitude=90.4125
)

# Create recipient user
recipient_user = User(
    name='Recipient One',
    email='recipient1@example.com',
    password=get_password_hash('password123'),
    phone=None,
    location='Test City',
    blood_group=None,
    latitude=23.8110,
    longitude=90.4120
)

# Add users
for u in [donor_user, recipient_user]:
    existing = db.query(User).filter(User.email == u.email).first()
    if not existing:
        db.add(u)
        db.commit()
        db.refresh(u)
    else:
        # update lat/lon in case
        existing.latitude = u.latitude
        existing.longitude = u.longitude
        existing.phone = u.phone
        existing.blood_group = u.blood_group
        db.commit()
        # replace local var with persisted object
        if existing.email == donor_user.email:
            donor_user = existing
        if existing.email == recipient_user.email:
            recipient_user = existing

# Reload to ensure ids
donor_user = db.query(User).filter(User.email == donor_user.email).first()
recipient_user = db.query(User).filter(User.email == recipient_user.email).first()

# Ensure donor record
donor = db.query(Donor).filter(Donor.user_id == donor_user.id).first()
if not donor:
    donor = Donor(user_id=donor_user.id, availability_status=DonorStatus.AVAILABLE, is_approved=True)
    db.add(donor)
    db.commit()
    db.refresh(donor)
else:
    donor.is_approved = True
    donor.availability_status = DonorStatus.AVAILABLE
    db.commit()

# Reload donor_user and recipient to get assigned ids
donor_user = db.query(User).filter(User.email == donor_user.email).first()
recipient_user = db.query(User).filter(User.email == recipient_user.email).first()
print('donor id:', donor_user.id, 'recipient id:', recipient_user.id)

# Generate token for recipient
token = create_access_token(data={"sub": str(recipient_user.id)})
print('token:', token)
# Quick decode to validate
from jose import jwt
import os
print('decoded:', jwt.decode(token, os.getenv('SECRET_KEY', 'your-secret-key-change-in-production'), algorithms=['HS256']))
headers = {"Authorization": f"Bearer {token}"}

client = TestClient(app)

payload = {
    "blood_group": "A+",
    "quantity": 1.0,
    "hospital_name": "Test Hospital",
    "urgency_level": "high",
    "location": "Test City",
    "latitude": 23.8110,
    "longitude": 90.4120,
    "notes": "Test request"
}

resp = client.post('/requests/', json=payload, headers=headers)
print('status', resp.status_code)
print(resp.json())

# Check notifications and analytics
from app.database import SessionLocal
from app.models import Notification, AnalyticsEvent
sdb = SessionLocal()
notifs = sdb.query(Notification).filter(Notification.user_id == donor_user.id).all()
events = sdb.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == 'blood_request_created').all()
print('notifications count for donor:', len(notifs))
print('events (blood_request_created):', len(events))

sdb.close()

print('done')
