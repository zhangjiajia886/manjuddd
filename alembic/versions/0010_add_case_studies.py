"""add case_studies

Revision ID: 0010
Revises: 0009
Create Date: 2025-01-10 00:00:00

§21 规范化:CaseStudy 成功案例库聚合落库（与 failure_cases 失败复盘正反对应）。
路径 Y:highlights（CaseHighlight 值对象列表）与 tags 随聚合 JSON 整存。
TEXT 列不带 server_default（MySQL 不允许 TEXT 字面量默认值），由应用层负责写入。
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_case_studies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("category", sa.String(32), nullable=False, index=True),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("project_id", sa.String(36), nullable=True, index=True),
        sa.Column("episode_id", sa.String(36), nullable=True),
        sa.Column("workflow_run_id", sa.String(36), nullable=True),
        sa.Column("rating", sa.Integer, nullable=False, server_default="0"),
        sa.Column("highlights_json", sa.Text, nullable=False),
        sa.Column("tags_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ddd_case_studies")
