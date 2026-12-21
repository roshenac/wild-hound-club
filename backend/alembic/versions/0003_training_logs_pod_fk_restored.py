"""stage 4: pods live in Postgres now — restore the training_logs.pod_id foreign key

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # sessions logged in a pod while pods were still in MongoDB point at ids that don't exist here
    op.execute("UPDATE training_logs SET pod_id = NULL WHERE pod_id IS NOT NULL AND pod_id NOT IN (SELECT id FROM pods)")
    op.create_foreign_key("fk_training_logs_pod_id_pods", "training_logs", "pods", ["pod_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_training_logs_pod_id_pods", "training_logs", type_="foreignkey")
