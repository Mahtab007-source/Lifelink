"""Add geo columns, donations, notifications, and analytics_events tables

Revision ID: b7a9c2d1f3e4
Revises: 49a6c41fa991
Create Date: 2025-12-26 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b7a9c2d1f3e4'
down_revision = '49a6c41fa991'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add geo columns to users
    op.add_column('users', sa.Column('latitude', sa.Float(), nullable=True))
    op.add_column('users', sa.Column('longitude', sa.Float(), nullable=True))

    # Add geo columns to blood_requests
    op.add_column('blood_requests', sa.Column('latitude', sa.Float(), nullable=True))
    op.add_column('blood_requests', sa.Column('longitude', sa.Float(), nullable=True))

    # Create donations table
    op.create_table(
        'donations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('donor_id', sa.Integer(), nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=True),
        sa.Column('blood_request_id', sa.Integer(), nullable=True),
        sa.Column('units', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column('donation_date', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['donor_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['recipient_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['blood_request_id'], ['blood_requests.id'], ),
    )

    # Create notifications table
    op.create_table(
        'notifications',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('meta', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('sent_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    )

    # Create analytics_events table
    op.create_table(
        'analytics_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_type', sa.String(length=100), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('meta', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    )


def downgrade() -> None:
    # Drop analytics_events
    op.drop_table('analytics_events')

    # Drop notifications
    op.drop_table('notifications')

    # Drop donations
    op.drop_table('donations')

    # Drop geo columns from blood_requests
    op.drop_column('blood_requests', 'longitude')
    op.drop_column('blood_requests', 'latitude')

    # Drop geo columns from users
    op.drop_column('users', 'longitude')
    op.drop_column('users', 'latitude')
