"""add composition tables: compose_jobs / final_videos / shot_dialogues

Revision ID: 0013
Revises: 0012
Create Date: 2025-01-13 00:00:00

创作合成域三类原「进程内游离 dict」（重启即丢）收编进 ORM 持久化栈：
- ddd_compose_jobs：合成任务聚合，中间资产 id 列表与内嵌成片随聚合 JSON 整存。
- ddd_final_videos：最终成片实体（显式列）。
- ddd_shot_dialogues：镜头粒度台词（角色/文本/情绪），键为 shot_id。
TEXT 列不带 server_default（MySQL 不允许 TEXT 字面量默认值），由应用层负责写入。
"""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_compose_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("episode_id", sa.String(36), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("intermediate_artifact_ids_json", sa.Text, nullable=False),
        sa.Column("final_video_json", sa.Text, nullable=True),
    )
    op.create_table(
        "ddd_final_videos",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("episode_id", sa.String(36), nullable=False, index=True),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("artifact_id", sa.String(36), nullable=False),
        sa.Column("duration_sec", sa.Float, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "ddd_shot_dialogues",
        sa.Column("shot_id", sa.String(36), primary_key=True),
        sa.Column("character", sa.String(128), nullable=False, server_default=""),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("emotion", sa.String(64), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_table("ddd_shot_dialogues")
    op.drop_table("ddd_final_videos")
    op.drop_table("ddd_compose_jobs")
