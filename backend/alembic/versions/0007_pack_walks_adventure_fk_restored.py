"""stage 6: Explore adventures now live in PostgreSQL — restore the pack_walks.adventure_id FK dropped in 0004

Revision ID: 0007
Revises: 0006
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # walks planned while adventures were still in MongoDB point at ids that don't exist here
    op.execute("UPDATE pack_walks SET adventure_id = NULL WHERE adventure_id IS NOT NULL "
               "AND adventure_id NOT IN (SELECT id FROM adventures)")
    op.create_foreign_key("fk_pack_walks_adventure_id_adventures", "pack_walks", "adventures", ["adventure_id"], ["id"],
                          ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_pack_walks_adventure_id_adventures", "pack_walks", type_="foreignkey")
