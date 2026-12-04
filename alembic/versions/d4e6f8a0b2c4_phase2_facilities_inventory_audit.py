"""Phase 2: facilities, blood stock, audit logs, in-app notifications, request workflow

Revision ID: d4e6f8a0b2c4
Revises: c3d5e7f9a1b2
Create Date: 2026-11-20 12:00:00.000000

Idempotent: skips tables/columns that already exist (e.g. created by create_all).
Column additions use batch mode so foreign keys work on SQLite.
"""
from alembic import op
import sqlalchemy as sa


revision = 'd4e6f8a0b2c4'
down_revision = 'c3d5e7f9a1b2'
branch_labels = None
depends_on = None


def _insp():
    return sa.inspect(op.get_bind())


def _has_table(name):
    return _insp().has_table(name)


def _columns(table):
    return {c['name'] for c in _insp().get_columns(table)}


def upgrade() -> None:
    if not _has_table('facilities'):
        op.create_table(
            'facilities',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('facility_type', sa.String(20), nullable=False),
            sa.Column('address', sa.String(255), nullable=True),
            sa.Column('phone', sa.String(30), nullable=True),
            sa.Column('latitude', sa.Float(), nullable=False),
            sa.Column('longitude', sa.Float(), nullable=False),
            sa.Column('open_24h', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP')),
        )
        op.create_index('ix_facilities_id', 'facilities', ['id'])

    if not _has_table('blood_stock'):
        op.create_table(
            'blood_stock',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('facility_id', sa.Integer(), sa.ForeignKey('facilities.id'), nullable=False),
            sa.Column('blood_group', sa.String(5), nullable=False),
            sa.Column('units', sa.Integer(), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP')),
            sa.UniqueConstraint('facility_id', 'blood_group', name='uq_stock_facility_group'),
        )
        op.create_index('ix_blood_stock_id', 'blood_stock', ['id'])

    if not _has_table('audit_logs'):
        op.create_table(
            'audit_logs',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
            sa.Column('user_email', sa.String(100), nullable=True),
            sa.Column('action', sa.String(150), nullable=False),
            sa.Column('method', sa.String(10), nullable=False),
            sa.Column('path', sa.String(255), nullable=False),
            sa.Column('status_code', sa.Integer(), nullable=False),
            sa.Column('ip_address', sa.String(64), nullable=True),
            sa.Column('details', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP')),
        )
        op.create_index('ix_audit_logs_id', 'audit_logs', ['id'])
        op.create_index('ix_audit_logs_created_at', 'audit_logs', ['created_at'])

    cols = _columns('notifications')
    with op.batch_alter_table('notifications') as b:
        if 'kind' not in cols:
            b.add_column(sa.Column('kind', sa.String(30), nullable=True))
        if 'title' not in cols:
            b.add_column(sa.Column('title', sa.String(150), nullable=True))
        if 'is_read' not in cols:
            b.add_column(sa.Column('is_read', sa.Boolean(), nullable=False, server_default=sa.false()))
        if 'provider' not in cols:
            b.add_column(sa.Column('provider', sa.String(30), nullable=True))

    cols = _columns('blood_requests')
    with op.batch_alter_table('blood_requests') as b:
        if 'facility_id' not in cols:
            b.add_column(sa.Column('facility_id', sa.Integer(), nullable=True))
            b.create_foreign_key('fk_blood_requests_facility', 'facilities', ['facility_id'], ['id'])
        if 'alerts_dispatched_at' not in cols:
            b.add_column(sa.Column('alerts_dispatched_at', sa.DateTime(timezone=True), nullable=True))
        if 'fulfilled_at' not in cols:
            b.add_column(sa.Column('fulfilled_at', sa.DateTime(timezone=True), nullable=True))

    cols = _columns('donations')
    if 'facility_id' not in cols:
        with op.batch_alter_table('donations') as b:
            b.add_column(sa.Column('facility_id', sa.Integer(), nullable=True))
            b.create_foreign_key('fk_donations_facility', 'facilities', ['facility_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('donations') as b:
        b.drop_constraint('fk_donations_facility', type_='foreignkey')
        b.drop_column('facility_id')
    with op.batch_alter_table('blood_requests') as b:
        b.drop_constraint('fk_blood_requests_facility', type_='foreignkey')
        b.drop_column('fulfilled_at')
        b.drop_column('alerts_dispatched_at')
        b.drop_column('facility_id')
    with op.batch_alter_table('notifications') as b:
        for c in ('provider', 'is_read', 'title', 'kind'):
            b.drop_column(c)
    op.drop_table('audit_logs')
    op.drop_table('blood_stock')
    op.drop_table('facilities')
