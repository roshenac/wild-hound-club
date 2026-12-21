"""stage 4: pack walks may point at Explore adventures, which stay in MongoDB until stage 6 — drop that FK for now

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("fk_pack_walks_adventure_id_adventures", "pack_walks", type_="foreignkey")


def downgrade() -> None:
    op.execute("UPDATE pack_walks SET adventure_id = NULL WHERE adventure_id NOT IN (SELECT id FROM adventures)")
    op.create_foreign_key("fk_pack_walks_adventure_id_adventures", "pack_walks", "adventures", ["adventure_id"], ["id"],
                          ondelete="SET NULL")
