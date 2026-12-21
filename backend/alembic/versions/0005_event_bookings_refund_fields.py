"""stage 5: event_bookings keeps the Stripe payment intent (for refunds) and why a booking was cancelled

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("event_bookings", sa.Column("payment_intent", sa.Text(), nullable=True))
    op.add_column("event_bookings", sa.Column("cancel_reason", sa.Text(), server_default=sa.text("''"), nullable=False))


def downgrade() -> None:
    op.drop_column("event_bookings", "cancel_reason")
    op.drop_column("event_bookings", "payment_intent")
