from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import sessionmaker, declarative_base
import os
from dotenv import load_dotenv

load_dotenv()

# MySQL connection string format: mysql+pymysql://user:password@host:port/database
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    if os.getenv("VERCEL"):
        raise RuntimeError("DATABASE_URL is not set. Add it in Vercel: Project Settings > Environment Variables.")
    # Default MySQL connection for local development
    # Format: mysql+pymysql://username:password@localhost:3306/database_name
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME", "blood_donation_db")
    DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Name the driver explicitly: SQLAlchemy 2.1 maps a bare "postgresql://" (what Neon issues) to psycopg 3.
for scheme in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(scheme):
        DATABASE_URL = DATABASE_URL.replace(scheme, "postgresql+psycopg2://", 1)

# Configure engine based on database type
if DATABASE_URL.startswith("sqlite"):
    # SQLite requires check_same_thread=False
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False
    )
elif os.getenv("VERCEL"):
    # Serverless: instances get frozen and killed, so leave pooling to Neon's PgBouncer (the "-pooler" host).
    engine = create_engine(DATABASE_URL, poolclass=NullPool)
else:
    # MySQL / PostgreSQL configuration
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,  # Verify connections before using
        pool_recycle=300,    # Neon suspends idle computes after 5 minutes
        echo=False  # Set to True for SQL query logging
    )
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def direct_url() -> str:
    """URL for DDL. Neon's pooler runs in transaction mode, so migrations use the direct host.

    Derived from DATABASE_URL, never read from a second variable, so overriding
    DATABASE_URL can't leave migrations pointed at another database.
    """
    url = make_url(DATABASE_URL)
    if url.host and url.host.endswith(".neon.tech"):
        url = url.set(host=url.host.replace("-pooler.", ".", 1))
    return url.render_as_string(hide_password=False)


def is_remote() -> bool:
    """True when DATABASE_URL points at another machine (for example the Neon production branch)."""
    url = make_url(DATABASE_URL)
    return url.get_backend_name() != "sqlite" and url.host not in (None, "", "localhost", "127.0.0.1", "::1")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
