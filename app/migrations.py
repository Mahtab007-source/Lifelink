"""Schema migrations. Run with `python migrate.py`; never run on app startup."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool

from app import models  # noqa: F401  (registers the tables on Base.metadata)
from app.database import Base, direct_url

BASE_DIR = Path(__file__).resolve().parent.parent


def run_migrations() -> None:
    """Bring the schema to Alembic head (SQLite and PostgreSQL)."""
    cfg = Config(str(BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "alembic"))
    cfg.attributes["configure_logger"] = False
    engine = create_engine(direct_url(), poolclass=NullPool)
    try:
        insp = inspect(engine)
        legacy = insp.has_table("users") and not insp.has_table("alembic_version")
        if legacy:
            # Legacy DB built by create_all(): add any missing tables, then mark as current.
            Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()
    if legacy:
        command.stamp(cfg, "head")
    else:
        command.upgrade(cfg, "head")
