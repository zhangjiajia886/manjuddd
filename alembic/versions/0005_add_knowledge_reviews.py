"""add knowledge_reviews table

Revision ID: 0005
Revises: 0004
Create Date: 2025-01-05 00:00:00

§21 规范化第二批（无冲突部分）：knowledge_reviews。
TEXT 列不带 server_default（MySQL 不允许 TEXT 字面量默认值）。
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_knowledge_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_id", sa.String(36), nullable=False, index=True),
        sa.Column("reviewer_id", sa.String(64), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("comment", sa.Text, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ddd_knowledge_reviews")
