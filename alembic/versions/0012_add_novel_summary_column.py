"""add summary column to ddd_novels

Revision ID: 0012
Revises: 0011
Create Date: 2025-01-12 00:00:00

小说列表页读写分离：为 ddd_novels 增加冗余轻量摘要列 summary（标题/作者/章节数/
字数/状态的 JSON），列表查询只读此列，避免为渲染列表载入整本正文（data 可达数 MB）。
对 0011 已建表的现存库做增量加列；全新部署由 0011 直接带出该列（本迁移幂等跳过）。
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    cols = [c["name"] for c in inspect(bind).get_columns(table)]
    return column in cols


def upgrade() -> None:
    # 0011 已带出 summary 列时（全新部署）跳过，避免重复加列报错。
    if not _has_column("ddd_novels", "summary"):
        op.add_column("ddd_novels", sa.Column("summary", sa.Text, nullable=True))


def downgrade() -> None:
    if _has_column("ddd_novels", "summary"):
        op.drop_column("ddd_novels", "summary")
