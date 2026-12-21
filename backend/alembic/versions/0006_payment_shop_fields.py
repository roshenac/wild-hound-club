"""stage 5b: payment_transactions keeps the Stripe customer + subscription status; shop orders record when refunded

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("payment_transactions", sa.Column("stripe_customer_id", sa.Text(), nullable=True))
    op.add_column("payment_transactions", sa.Column("subscription_status", sa.Text(), nullable=True))
    op.add_column("shop_orders", sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("shop_orders", "refunded_at")
    op.drop_column("payment_transactions", "subscription_status")
    op.drop_column("payment_transactions", "stripe_customer_id")
