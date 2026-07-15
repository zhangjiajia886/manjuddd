"""add retry_count to outbox_events

Revision ID: 0009
Revises: 0008
Create Date: 2025-01-09 00:00:00

§5.5 事件发布失败重试:OutboxEvent 增加 retry_count 以支持失败重投与超限转死信。
此前 ORM 已声明该列但初始迁移 0001 未包含,本迁移补齐 schema 漂移。
新增列带 server_default='0' 以兼容存量行(Integer 列允许字面量默认值)。
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ddd_outbox_events",
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("ddd_outbox_events", "retry_count")
