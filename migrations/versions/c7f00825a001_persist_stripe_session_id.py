"""Persist Stripe checkout session identity without rewriting existing records.

Revision ID: c7f00825a001
Revises: 2044dec08b37
"""
from alembic import op
import sqlalchemy as sa

revision = "c7f00825a001"
down_revision = "2044dec08b37"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("transactions", sa.Column("stripe_session_id", sa.String(255), nullable=True))
    op.create_index("ix_transactions_stripe_session_id", "transactions", ["stripe_session_id"], unique=True)


def downgrade():
    op.drop_index("ix_transactions_stripe_session_id", table_name="transactions")
    with op.batch_alter_table("transactions") as batch:
        batch.drop_column("stripe_session_id")
