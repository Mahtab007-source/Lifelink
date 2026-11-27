"""
Apply database migrations to DATABASE_URL. Run once after setup and after each schema change.

    python migrate.py
"""
from sqlalchemy.engine import make_url

from app.database import direct_url
from app.migrations import run_migrations

if __name__ == "__main__":
    print(f"Migrating {make_url(direct_url()).render_as_string(hide_password=True)}")
    run_migrations()
    print("Schema is up to date.")
