"""add novel domain tables: novels / novel_analyses / novel_vectors

Revision ID: 0011
Revises: 0010
Create Date: 2025-01-11 00:00:00

小说域持久化（上传/分析/知识库入库）三张表纳入 alembic 统一管理，与小说持久化层
（SqlStore）的表定义一致：均为「主键 + JSON 文本」整存，向量以 JSON 数组落库。
长文本列在 MySQL 用 LONGTEXT（小说全文/向量可超 64KB），其它方言回退 TEXT。
TEXT/LONGTEXT 不带 server_default（MySQL 不允许），由应用层负责写入。
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import LONGTEXT

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

# 与 sql_persistence._LongText 保持一致：MySQL 用 LONGTEXT，其它回退 TEXT。
_LongText = sa.Text().with_variant(LONGTEXT(), "mysql")


def upgrade() -> None:
    op.create_table(
        "ddd_novels",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("data", _LongText, nullable=False),
        # 冗余轻量摘要（标题/作者/章节数/字数/状态）：列表页只读此列，避免拉全文。
        sa.Column("summary", sa.Text, nullable=True),
    )
    op.create_table(
        "ddd_novel_analyses",
        sa.Column("novel_id", sa.String(64), primary_key=True),
        sa.Column("data", _LongText, nullable=False),
    )
    op.create_table(
        "ddd_novel_vectors",
        sa.Column("collection", sa.String(128), primary_key=True),
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("vector", _LongText, nullable=False),
        sa.Column("metadata", _LongText, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ddd_novel_vectors")
    op.drop_table("ddd_novel_analyses")
    op.drop_table("ddd_novels")
