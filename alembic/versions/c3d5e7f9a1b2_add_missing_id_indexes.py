"""Add missing primary-key indexes (schema drift vs. models)

Revision ID: c3d5e7f9a1b2
Revises: b7a9c2d1f3e4
Create Date: 2026-11-20 00:00:00.000000
"""
from alembic import op


revision = 'c3d5e7f9a1b2'
down_revision = 'b7a9c2d1f3e4'
branch_labels = None
depends_on = None

INDEXES = [
    ('ix_donations_id', 'donations'),
    ('ix_notifications_id', 'notifications'),
    ('ix_analytics_events_id', 'analytics_events'),
]


def upgrade() -> None:
    # if_not_exists: DBs created via Base.metadata.create_all already have these.
    for name, table in INDEXES:
        op.create_index(name, table, ['id'], if_not_exists=True)


def downgrade() -> None:
    for name, table in INDEXES:
        op.drop_index(name, table_name=table, if_exists=True)
