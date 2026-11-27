"""Initial migration: users, donors, blood_requests

Revision ID: 49a6c41fa991
Revises:
Create Date: 2025-12-05 23:44:10.285685

Previously this revision was empty, so `alembic upgrade head` failed on a fresh
database (the next revision ALTERs `users`, which did not exist yet).
Geo columns (latitude/longitude) are added by b7a9c2d1f3e4.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '49a6c41fa991'
down_revision = None
branch_labels = None
depends_on = None

# SQLAlchemy stores Python Enum members by NAME; keep in sync with app/models.py.
user_role = sa.Enum('ADMIN', 'DONOR', 'RECIPIENT', name='userrole')
donor_status = sa.Enum('AVAILABLE', 'UNAVAILABLE', 'DONATED_RECENTLY', name='donorstatus')
request_status = sa.Enum('PENDING', 'APPROVED', 'REJECTED', 'FULFILLED', 'CANCELLED', name='requeststatus')


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('email', sa.String(length=100), nullable=False),
        sa.Column('password', sa.String(length=255), nullable=False),
        sa.Column('phone', sa.String(length=20), nullable=True),
        sa.Column('location', sa.String(length=255), nullable=True),
        sa.Column('blood_group', sa.String(length=5), nullable=True),
        sa.Column('role', user_role, nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('is_approved', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_users_id', 'users', ['id'])
    op.create_index('ix_users_email', 'users', ['email'], unique=True)

    op.create_table(
        'donors',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False, unique=True),
        sa.Column('availability_status', donor_status, nullable=False),
        sa.Column('last_donation_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('total_donations', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_approved', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_donors_id', 'donors', ['id'])

    op.create_table(
        'blood_requests',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('requester_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('blood_group', sa.String(length=5), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('hospital_name', sa.String(length=255), nullable=False),
        sa.Column('urgency_level', sa.String(length=20), nullable=False),
        sa.Column('status', request_status, nullable=False),
        sa.Column('location', sa.String(length=255), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_blood_requests_id', 'blood_requests', ['id'])


def downgrade() -> None:
    op.drop_index('ix_blood_requests_id', table_name='blood_requests')
    op.drop_table('blood_requests')
    op.drop_index('ix_donors_id', table_name='donors')
    op.drop_table('donors')
    op.drop_index('ix_users_email', table_name='users')
    op.drop_index('ix_users_id', table_name='users')
    op.drop_table('users')
    bind = op.get_bind()
    for enum_type in (request_status, donor_status, user_role):
        enum_type.drop(bind, checkfirst=True)
