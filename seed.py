"""
Seed the database with realistic sample data for Dhaka.

    python seed.py              # add seed data (skips if already seeded)
    python seed.py --reset      # DROP all tables, recreate, then seed (destructive!)
                                # a remote database also needs --confirm-host <host>
    python seed.py --donors 60  # number of random donors (default 40)

Creates:
  * 1 admin, 1 demo donor, 1 demo recipient (fixed credentials, printed at the end)
  * N donors spread across Dhaka neighbourhoods with coordinates, blood groups,
    phone numbers and donation history (respecting a 120-day donation interval)
  * recipients + blood requests at real Dhaka hospitals
  * donation records and `donation_recorded` analytics events (for admin trends)

Passwords come from SEED_ADMIN_PASSWORD / SEED_USER_PASSWORD (env or .env); the
defaults are for local development only (a remote database requires SEED_ADMIN_PASSWORD).
"""
import argparse
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()

from app.auth import get_password_hash  # noqa: E402
from app.database import Base, SessionLocal, engine, is_remote  # noqa: E402
from app.migrations import run_migrations  # noqa: E402
from app.models import (  # noqa: E402
    AnalyticsEvent,
    BloodRequest,
    BloodStock,
    Donation,
    Facility,
    Notification,
    Donor,
    DonorStatus,
    RequestStatus,
    User,
    UserRole,
)

RNG = random.Random(471)  # deterministic output
NOW = datetime.now(timezone.utc)
from app.services.blood import BLOOD_GROUPS, COOLDOWN_DAYS  # noqa: E402

DONATION_INTERVAL_DAYS = COOLDOWN_DAYS  # 90-day cooldown between whole-blood donations

ADMIN_EMAIL = "admin@blooddonation.com"
DEMO_DONOR_EMAIL = "donor@example.com"
DEMO_RECIPIENT_EMAIL = "recipient@example.com"

# (area, latitude, longitude) – approximate neighbourhood centroids
DHAKA_AREAS = [
    ("Dhanmondi, Dhaka", 23.7461, 90.3742),
    ("Gulshan, Dhaka", 23.7925, 90.4078),
    ("Banani, Dhaka", 23.7937, 90.4066),
    ("Mirpur, Dhaka", 23.8223, 90.3654),
    ("Uttara, Dhaka", 23.8759, 90.3795),
    ("Mohammadpur, Dhaka", 23.7662, 90.3589),
    ("Motijheel, Dhaka", 23.7330, 90.4172),
    ("Bashundhara R/A, Dhaka", 23.8193, 90.4526),
    ("Badda, Dhaka", 23.7806, 90.4261),
    ("Lalbagh, Dhaka", 23.7189, 90.3882),
    ("Tejgaon, Dhaka", 23.7639, 90.3925),
    ("Khilgaon, Dhaka", 23.7516, 90.4251),
    ("Rampura, Dhaka", 23.7612, 90.4209),
    ("Shyamoli, Dhaka", 23.7746, 90.3657),
    ("Wari, Dhaka", 23.7176, 90.4210),
    ("Jatrabari, Dhaka", 23.7104, 90.4349),
    ("Malibagh, Dhaka", 23.7490, 90.4125),
    ("Mohakhali, Dhaka", 23.7783, 90.4007),
    ("Farmgate, Dhaka", 23.7577, 90.3897),
    ("Azimpur, Dhaka", 23.7290, 90.3854),
]

# (hospital, latitude, longitude)
DHAKA_HOSPITALS = [
    ("Dhaka Medical College Hospital", 23.7258, 90.3976),
    ("Bangabandhu Sheikh Mujib Medical University (BSMMU)", 23.7389, 90.3946),
    ("Square Hospital, Panthapath", 23.7527, 90.3815),
    ("Evercare Hospital Dhaka, Bashundhara", 23.8103, 90.4317),
    ("United Hospital, Gulshan", 23.8046, 90.4156),
    ("Labaid Specialized Hospital, Dhanmondi", 23.7420, 90.3830),
    ("Ibn Sina Hospital, Dhanmondi", 23.7510, 90.3700),
    ("Shaheed Suhrawardy Medical College Hospital", 23.7697, 90.3713),
    ("Kurmitola General Hospital", 23.8226, 90.4073),
    ("Holy Family Red Crescent Medical College Hospital", 23.7469, 90.4049),
]

# (name, type, address, lat, lon, phone, open_24h)
DHAKA_BLOOD_BANKS = [
    ("Quantum Blood Lab", "blood_bank", "31/V Shilpacharya Zainul Abedin Sarak, Shantinagar", 23.7393, 90.4142, "+8801714010869", True),
    ("Sandhani Blood Bank, DMC Unit", "blood_bank", "Dhaka Medical College, Bakshibazar", 23.7255, 90.3970, "+8802-9668690", True),
    ("Bangladesh Red Crescent Blood Centre", "blood_bank", "7/5 Aurangzeb Road, Mohammadpur", 23.7608, 90.3627, "+8802-9116563", True),
    ("Badhan Blood Bank, TSC", "blood_bank", "TSC, University of Dhaka", 23.7323, 90.3958, "+8801534982674", False),
    ("Police Blood Bank, Rajarbagh", "blood_bank", "Rajarbagh Police Lines", 23.7392, 90.4210, "+8801713398386", True),
    ("Thalassemia Foundation Blood Bank", "blood_bank", "Green Road, Dhanmondi", 23.7470, 90.3870, "+8802-9666213", False),
]

# Approximate ABO/Rh distribution in Bangladesh
BLOOD_GROUP_WEIGHTS = {
    "B+": 30.0, "O+": 28.5, "A+": 24.0, "AB+": 9.5,
    "B-": 2.2, "O-": 2.0, "A-": 2.2, "AB-": 1.6,
}

MALE_FIRST = ["Rahim", "Karim", "Tanvir", "Fahim", "Arif", "Sabbir", "Nayeem", "Rakib", "Imran", "Shakib",
              "Mahmud", "Tahmid", "Ashraf", "Rafiq", "Jubayer", "Mehedi", "Sakib", "Ehsan", "Zubair", "Asif"]
FEMALE_FIRST = ["Nusrat", "Farzana", "Tasnim", "Sadia", "Ayesha", "Fatema", "Sumaiya", "Rumana", "Nadia", "Mithila",
                "Anika", "Tahsin", "Jannatul", "Sharmin", "Lamia", "Raisa", "Maliha", "Nabila", "Shirin", "Afsana"]
LAST = ["Rahman", "Hossain", "Ahmed", "Islam", "Chowdhury", "Khan", "Uddin", "Akter", "Sarkar", "Haque",
        "Talukder", "Bhuiyan", "Mia", "Siddique", "Alam", "Karim", "Kabir", "Sultana", "Mahmud", "Das"]


def jitter(lat: float, lon: float, spread: float = 0.008):
    return round(lat + RNG.uniform(-spread, spread), 6), round(lon + RNG.uniform(-spread, spread), 6)


def bd_phone() -> str:
    return f"+8801{RNG.choice('3456789')}{RNG.randint(10_000_000, 99_999_999)}"


def pick_blood_group() -> str:
    groups, weights = zip(*BLOOD_GROUP_WEIGHTS.items())
    return RNG.choices(groups, weights=weights, k=1)[0]


def random_person(used_emails: set):
    first = RNG.choice(MALE_FIRST + FEMALE_FIRST)
    last = RNG.choice(LAST)
    base = f"{first}.{last}".lower()
    email, n = f"{base}@example.com", 1
    while email in used_emails:
        n += 1
        email = f"{base}{n}@example.com"
    used_emails.add(email)
    return f"{first} {last}", email


def donation_dates(count: int):
    """`count` past donation dates, newest first, >= DONATION_INTERVAL_DAYS apart."""
    dates = []
    cursor = NOW - timedelta(days=RNG.randint(5, 300))
    for _ in range(count):
        dates.append(cursor.replace(hour=RNG.randint(9, 17), minute=RNG.choice([0, 15, 30, 45]), second=0, microsecond=0))
        cursor -= timedelta(days=DONATION_INTERVAL_DAYS + RNG.randint(0, 120))
    return dates


def make_user(db, *, name, email, pw_hash, role, area=None, blood_group=None, approved=True, phone=True):
    lat = lon = location = None
    if area:
        location, alat, alon = area
        lat, lon = jitter(alat, alon)
    user = User(
        name=name, email=email, password=pw_hash, role=role,
        phone=bd_phone() if phone else None,
        location=location, latitude=lat, longitude=lon,
        blood_group=blood_group, is_active=True, is_approved=approved,
        created_at=NOW - timedelta(days=RNG.randint(30, 720)),
    )
    db.add(user)
    db.flush()
    return user


def add_donor(db, user, *, approved=True, n_donations=None, recipients=(), hospitals_requests=()):
    n = RNG.choices([0, 1, 2, 3, 4, 5, 6, 8], weights=[12, 18, 18, 16, 12, 10, 8, 6])[0] if n_donations is None else n_donations
    dates = donation_dates(n) if approved else []
    last = dates[0] if dates else None

    if last and (NOW - last).days < DONATION_INTERVAL_DAYS:
        status = DonorStatus.DONATED_RECENTLY
    else:
        status = DonorStatus.AVAILABLE if RNG.random() < 0.85 else DonorStatus.UNAVAILABLE

    donor = Donor(user_id=user.id, availability_status=status, last_donation_date=last,
                  total_donations=len(dates), is_approved=approved)
    db.add(donor)

    for d in dates:
        req = RNG.choice(hospitals_requests) if hospitals_requests and RNG.random() < 0.3 else None
        db.add(Donation(
            donor_id=user.id,
            recipient_id=(req.requester_id if req else (RNG.choice(recipients).id if recipients and RNG.random() < 0.5 else None)),
            blood_request_id=req.id if req else None,
            units=1.0,
            donation_date=d,
        ))
        db.add(AnalyticsEvent(event_type="donation_recorded", user_id=user.id,
                              meta=json.dumps({"units": 1.0}), created_at=d))
    return donor


def seed_facilities(db):
    """Hospitals + blood banks with stock. A few groups are deliberately low to exercise alerts."""
    if db.query(Facility).count():
        return db.query(Facility).all()
    facilities = []
    for name, lat, lon in DHAKA_HOSPITALS:
        facilities.append(Facility(name=name, facility_type="hospital", address=name + ", Dhaka",
                                   latitude=lat, longitude=lon, phone=bd_phone(), open_24h=True))
    for name, ftype, addr, lat, lon, phone, h24 in DHAKA_BLOOD_BANKS:
        facilities.append(Facility(name=name, facility_type=ftype, address=addr + ", Dhaka",
                                   latitude=lat, longitude=lon, phone=phone, open_24h=h24))
    db.add_all(facilities)
    db.flush()
    base = {"B+": 14, "O+": 13, "A+": 11, "AB+": 5, "B-": 2, "O-": 2, "A-": 2, "AB-": 1}
    for f in facilities:
        mult = 2.0 if f.facility_type == "blood_bank" else 0.6
        for g in BLOOD_GROUPS:
            units = max(0, round(base[g] * mult * RNG.uniform(0.3, 1.4)))
            db.add(BloodStock(facility_id=f.id, blood_group=g, units=units))
    return facilities


def seed(n_donors: int):
    admin_pw = os.getenv("SEED_ADMIN_PASSWORD", "Admin@12345")
    user_pw = os.getenv("SEED_USER_PASSWORD", "Password@123")
    admin_hash, user_hash = get_password_hash(admin_pw), get_password_hash(user_pw)

    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == DEMO_DONOR_EMAIL).first():
            had = db.query(Facility).count()
            seed_facilities(db)
            db.commit()
            added = db.query(Facility).count() - had
            print("Seed data already present (found demo donor). Use --reset to rebuild."
                  + (f" Added {added} hospitals/blood banks with stock." if added else ""))
            return

        used = {u.email for u in db.query(User.email).all()}

        # --- admin ---
        admin = db.query(User).filter(User.email == ADMIN_EMAIL).first()
        admin_created = admin is None
        if admin_created:
            admin = make_user(db, name="System Admin", email=ADMIN_EMAIL, pw_hash=admin_hash,
                              role=UserRole.ADMIN, area=DHAKA_AREAS[0])
            used.add(ADMIN_EMAIL)

        facilities = seed_facilities(db)
        hospitals = [f for f in facilities if f.facility_type == "hospital"]

        # --- recipients ---
        demo_recipient = make_user(db, name="Nadia Islam", email=DEMO_RECIPIENT_EMAIL, pw_hash=user_hash,
                                   role=UserRole.RECIPIENT, area=DHAKA_AREAS[0], blood_group="B+")
        used.add(DEMO_RECIPIENT_EMAIL)
        recipients = [demo_recipient]
        for _ in range(7):
            name, email = random_person(used)
            recipients.append(make_user(db, name=name, email=email, pw_hash=user_hash,
                                        role=UserRole.RECIPIENT, area=RNG.choice(DHAKA_AREAS),
                                        blood_group=pick_blood_group()))

        # --- blood requests at Dhaka hospitals ---
        statuses = ([RequestStatus.PENDING] * 4 + [RequestStatus.APPROVED] * 3
                    + [RequestStatus.FULFILLED] * 9 + [RequestStatus.REJECTED, RequestStatus.CANCELLED])
        requests = []
        for i, st in enumerate(statuses):
            fac = RNG.choice(hospitals)
            requester = recipients[i % len(recipients)]
            created = NOW - timedelta(days=RNG.randint(0, 150), hours=RNG.randint(0, 23))
            br = BloodRequest(
                requester_id=requester.id, blood_group=pick_blood_group(),
                quantity=float(RNG.choice([1, 1, 2, 2, 3, 4])), hospital_name=fac.name, facility_id=fac.id,
                urgency_level=RNG.choice(["low", "medium", "high", "critical"]),
                status=st, location=fac.address, latitude=fac.latitude, longitude=fac.longitude,
                fulfilled_at=created + timedelta(hours=RNG.randint(3, 72)) if st == RequestStatus.FULFILLED else None,
                alerts_dispatched_at=created if st != RequestStatus.PENDING else None,
                notes=RNG.choice([None, "Thalassemia patient, regular transfusion",
                                  "Scheduled surgery", "Road accident, emergency",
                                  "Dengue patient, platelets low", "C-section delivery"]),
                created_at=created,
            )
            db.add(br)
            requests.append(br)
        db.flush()
        fulfilled = [r for r in requests if r.status == RequestStatus.FULFILLED]

        # --- demo donor (always approved, available, with history) ---
        demo_donor = make_user(db, name="Tanvir Ahmed", email=DEMO_DONOR_EMAIL, pw_hash=user_hash,
                               role=UserRole.DONOR, area=DHAKA_AREAS[0], blood_group="O+")
        used.add(DEMO_DONOR_EMAIL)
        d = add_donor(db, demo_donor, n_donations=4, recipients=recipients, hospitals_requests=fulfilled)
        d.availability_status = DonorStatus.AVAILABLE
        if d.last_donation_date and (NOW - d.last_donation_date).days < DONATION_INTERVAL_DAYS:
            # keep demo donor eligible: shift history back
            shift = timedelta(days=DONATION_INTERVAL_DAYS + 10)
            d.last_donation_date -= shift
            db.flush()
            for don in db.query(Donation).filter(Donation.donor_id == demo_donor.id):
                don.donation_date -= shift

        # --- random donors across Dhaka ---
        counts = {"approved": 0, "pending": 0}
        for _ in range(n_donors):
            approved = RNG.random() > 0.12  # ~12% awaiting admin approval
            name, email = random_person(used)
            u = make_user(db, name=name, email=email, pw_hash=user_hash, role=UserRole.DONOR,
                          area=RNG.choice(DHAKA_AREAS), blood_group=pick_blood_group(), approved=approved)
            add_donor(db, u, approved=approved, recipients=recipients, hospitals_requests=fulfilled)
            counts["approved" if approved else "pending"] += 1

        # --- a few in-app notifications so the feed isn't empty ---
        db.add_all([
            Notification(user_id=demo_donor.id, channel="in_app", kind="system", title="Welcome back, Tanvir",
                         message="You're eligible to donate. Check open requests near Dhanmondi.", status="delivered"),
            Notification(user_id=demo_recipient.id, channel="in_app", kind="system", title="Welcome to LifeLink",
                         message="Submit a request and we'll alert compatible donors nearby.", status="delivered"),
            Notification(user_id=admin.id, channel="in_app", kind="donor", title="Donors awaiting approval",
                         message=f"{counts['pending']} donor registration(s) need review.", status="delivered"),
        ])
        db.commit()

        total_donations = db.query(Donation).count()
        print("Seed complete:")
        print(f"  donors:      {n_donors + 1} ({counts['approved'] + 1} approved, {counts['pending']} pending)")
        print(f"  recipients:  {len(recipients)}")
        print(f"  requests:    {len(requests)}")
        print(f"  donations:   {total_donations}")
        print(f"  facilities:  {len(facilities)} (hospitals + blood banks with stock)")
        print("\nLogin credentials (development only):")
        if admin_created:
            print(f"  Admin      {ADMIN_EMAIL} / "
                  + ("(value of SEED_ADMIN_PASSWORD)" if os.getenv("SEED_ADMIN_PASSWORD") else admin_pw))
        else:
            print(f"  Admin      {ADMIN_EMAIL} / (existing account, password unchanged)")
        print(f"  Donor      {DEMO_DONOR_EMAIL} / {user_pw}")
        print(f"  Recipient  {DEMO_RECIPIENT_EMAIL} / {user_pw}")
        print(f"  All other seeded users share the password: {user_pw}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables first (destructive)")
    parser.add_argument("--confirm-host", help="required with --reset on a remote database")
    parser.add_argument("--donors", type=int, default=40, help="number of random donors to create")
    args = parser.parse_args(argv)

    if is_remote():
        if not os.getenv("SEED_ADMIN_PASSWORD"):
            parser.error("set SEED_ADMIN_PASSWORD before seeding a remote database (the default is public in the docs)")
        if args.reset and (not args.confirm_host or args.confirm_host != engine.url.host):
            parser.error(f"--reset would DROP every table on {engine.url.host}; "
                         f"add --confirm-host {engine.url.host} if you really mean it")
    if args.reset:
        print("Dropping all tables...")
        Base.metadata.drop_all(bind=engine)
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    # Bring the schema to the latest Alembic revision (works for SQLite and PostgreSQL).
    run_migrations()
    seed(args.donors)


if __name__ == "__main__":
    sys.exit(main())
