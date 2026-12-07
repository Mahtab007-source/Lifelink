"""Make the remaining naive timestamp columns timezone-aware (PostgreSQL)

Revision ID: e5f7a9b1c3d5
Revises: d4e6f8a0b2c4
Create Date: 2026-11-26 00:00:00.000000

b7a9c2d1f3e4 created these as TIMESTAMP WITHOUT TIME ZONE while the models use
DateTime(timezone=True). SQLite has no such distinction, so this only runs on
PostgreSQL. Existing values were written in UTC, so they are read as UTC.
"""
from alembic import op
import sqlalchemy as sa


revision = 'e5f7a9b1c3d5'
down_revision = 'd4e6f8a0b2c4'
branch_labels = None
depends_on = None

COLUMNS = [
    ('analytics_events', 'created_at'),
    ('donations', 'donation_date'),
    ('notifications', 'sent_at'),
    ('notifications', 'created_at'),
]


def upgrade() -> None:
    if op.get_bind().dialect.name != 'postgresql':
        return
    for table, column in COLUMNS:
        op.alter_column(table, column, type_=sa.DateTime(timezone=True), existing_type=sa.DateTime(),
                        postgresql_using=f"{column} AT TIME ZONE 'UTC'")


def downgrade() -> None:
    if op.get_bind().dialect.name != 'postgresql':
        return
    for table, column in COLUMNS:
        op.alter_column(table, column, type_=sa.DateTime(), existing_type=sa.DateTime(timezone=True),
                        postgresql_using=f"{column} AT TIME ZONE 'UTC'")
