"""stage 3: pod sessions still carry MongoDB pod ids until stage 4, so training_logs.pod_id is temporarily not a FK

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("fk_training_logs_pod_id_pods", "training_logs", type_="foreignkey")


def downgrade() -> None:
    op.create_foreign_key("fk_training_logs_pod_id_pods", "training_logs", "pods", ["pod_id"], ["id"], ondelete="SET NULL")
