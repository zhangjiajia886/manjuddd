"""add storyboards / characters

Revision ID: 0007
Revises: 0006
Create Date: 2025-01-07 00:00:00

§21 规范化:分镜族(Storyboard 聚合)与角色(Character 聚合)。
路径 Y:子项(scenes/shots/reference_assets/costumes)与值对象
(profile/visual_bible/voice_profile/各 plan)随聚合 JSON 整存。
TEXT 列不带 server_default(MySQL 不允许 TEXT 字面量默认值)。
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_storyboards",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("episode_id", sa.String(36), nullable=False, index=True),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("scenes_json", sa.Text, nullable=False),
        sa.Column("shots_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_characters",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False, index=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column(
            "visual_identity_status", sa.String(16), nullable=False, server_default="draft"
        ),
        sa.Column("profile_json", sa.Text, nullable=True),
        sa.Column("visual_bible_json", sa.Text, nullable=True),
        sa.Column("voice_profile_json", sa.Text, nullable=True),
        sa.Column("reference_assets_json", sa.Text, nullable=False),
        sa.Column("costumes_json", sa.Text, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ddd_characters")
    op.drop_table("ddd_storyboards")
