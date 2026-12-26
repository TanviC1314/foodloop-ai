"""listing reports and moderation

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-26 21:35:13.406348
"""

import sqlalchemy as sa

from alembic import op


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


# Added by hand: autogenerate does not see changes to an enum's check constraint.
OLD_ACTIONS = ("charity_verified", "charity_rejected", "charity_resubmitted")
NEW_ACTIONS = (
    "user_suspended",
    "user_restored",
    "listing_removed",
    "report_upheld",
    "report_dismissed",
)
OLD_TYPES = (
    "new_match",
    "donation_accepted",
    "collection_scheduled",
    "collection_reminder",
    "claim_withdrawn",
    "donation_cancelled",
    "charity_verified",
    "charity_rejected",
)
NEW_TYPES = ("listing_removed", "report_decided")


def _allow(table: str, constraint: str, column: str, values: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint(op.f(constraint), table)
    op.create_check_constraint(op.f(constraint), table, f"{column} IN ({listed})")


def _set_allowed(actions: tuple[str, ...], types: tuple[str, ...]) -> None:
    _allow("audit_logs", "ck_audit_logs_auditaction", "action", actions)
    _allow("notifications", "ck_notifications_notificationtype", "type", types)


def upgrade() -> None:
    _set_allowed(OLD_ACTIONS + NEW_ACTIONS, OLD_TYPES + NEW_TYPES)
    op.create_table('listing_reports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('listing_id', sa.Integer(), nullable=False),
    sa.Column('charity_id', sa.Integer(), nullable=False),
    sa.Column('reported_by', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Enum('food_safety', 'inaccurate', 'unavailable', 'other', name='reportreason', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('details', sa.String(length=1000), nullable=False),
    sa.Column('status', sa.Enum('open', 'dismissed', 'upheld', name='reportstatus', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('resolution_note', sa.String(length=255), nullable=True),
    sa.Column('resolved_by', sa.Integer(), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['charity_id'], ['charities.id'], name=op.f('fk_listing_reports_charity_id_charities')),
    sa.ForeignKeyConstraint(['listing_id'], ['donation_listings.id'], name=op.f('fk_listing_reports_listing_id_donation_listings'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['reported_by'], ['users.id'], name=op.f('fk_listing_reports_reported_by_users')),
    sa.ForeignKeyConstraint(['resolved_by'], ['users.id'], name=op.f('fk_listing_reports_resolved_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_listing_reports')),
    sa.UniqueConstraint('listing_id', 'charity_id', name='uq_listing_reports_listing_charity')
    )
    op.create_index(op.f('ix_listing_reports_charity_id'), 'listing_reports', ['charity_id'], unique=False)
    op.create_index(op.f('ix_listing_reports_status'), 'listing_reports', ['status'], unique=False)


def downgrade() -> None:
    # The old schema has no place for these. The audit entries are lost with them.
    for table, column, values in (
        ("audit_logs", "action", NEW_ACTIONS),
        ("notifications", "type", NEW_TYPES),
    ):
        listed = ", ".join(f"'{value}'" for value in values)
        op.execute(f"DELETE FROM {table} WHERE {column} IN ({listed})")
    _set_allowed(OLD_ACTIONS, OLD_TYPES)
    op.drop_index(op.f('ix_listing_reports_status'), table_name='listing_reports')
    op.drop_index(op.f('ix_listing_reports_charity_id'), table_name='listing_reports')
    op.drop_table('listing_reports')
