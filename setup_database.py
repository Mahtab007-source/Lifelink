"""
Database setup helper script.
This script helps create the database and configure connection.
"""
import os
import sys
from sqlalchemy import create_engine, text
from app.database import engine
from app.migrations import run_migrations
from app.models import User, Donor, BloodRequest

def setup_database():
    """Create database tables"""
    print("Creating database tables...")
    try:
        # Create all tables
        run_migrations()
        print("✓ Database tables created successfully!")
        return True
    except Exception as e:
        print(f"✗ Error creating tables: {e}")
        print("\nTroubleshooting:")
        print("1. Check your .env file has correct DATABASE_URL")
        print("2. Ensure MySQL server is running")
        print("3. Verify database exists: CREATE DATABASE blood_donation_db;")
        return False

if __name__ == "__main__":
    print("=" * 50)
    print("Database Setup Script")
    print("=" * 50)
    print(f"\nDatabase URL: {engine.url.render_as_string(hide_password=True)}")
    print("\nProceeding with table creation...\n")
    
    if setup_database():
        print("\n✓ Setup complete! You can now run: python create_admin.py")
    else:
        print("\n✗ Setup failed. Please check the errors above.")
        sys.exit(1)

