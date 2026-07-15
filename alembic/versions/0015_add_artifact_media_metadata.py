"""add artifact media metadata columns

Revision ID: 0015
Revises: 0014
Create Date: 2026-06-28 00:00:00

为「过程资产媒体化（真实播放/显示）」补充媒体元数据列（均可空，向后兼容）：
- ddd_artifacts：media_content_type（MIME）、media_duration_sec（时长秒）、
  media_byte_size（字节数）。真实产出的资产回填，留空资产不产出故均可空。
"""
from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ddd_artifacts",
        sa.Column("media_content_type", sa.String(128), nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("media_duration_sec", sa.Float, nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("media_byte_size", sa.Integer, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ddd_artifacts", "media_byte_size")
    op.drop_column("ddd_artifacts", "media_duration_sec")
    op.drop_column("ddd_artifacts", "media_content_type")
