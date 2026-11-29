"""
Create an initial admin user.

    ADMIN_EMAIL=you@example.com ADMIN_PASSWORD=... python create_admin.py
    python create_admin.py            # prompts for the password

(`python seed.py` also creates an admin together with sample data.)
"""
import getpass
import os
import sys

from dotenv import load_dotenv

load_dotenv()

from app.auth import get_password_hash  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.migrations import run_migrations  # noqa: E402
from app.models import User, UserRole  # noqa: E402


def create_admin_user() -> int:
    run_migrations()
    email = os.getenv("ADMIN_EMAIL", "admin@blooddonation.com").lower()
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass(f"Password for {email}: ")
    if len(password) < 8:
        print("Password must be at least 8 characters.")
        return 1

    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == email).first():
            print(f"User {email} already exists.")
            return 0
        db.add(User(
            name="System Admin",
            email=email,
            password=get_password_hash(password),
            role=UserRole.ADMIN,
            is_active=True,
            is_approved=True,
        ))
        db.commit()
        print(f"Admin user created: {email}")
        return 0
    except Exception as e:
        db.rollback()
        print(f"Error creating admin user: {e}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(create_admin_user())
