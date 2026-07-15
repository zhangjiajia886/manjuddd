"""add workflow_templates

Revision ID: 0008
Revises: 0007
Create Date: 2025-01-08 00:00:00

§21 规范化:WorkflowTemplate 作为可复用工作流定义独立持久化。
此前模板仅以 snapshot 形式随 WorkflowRun.template_snapshot 落库(运行期固化),
本表使模板本体可独立注册/查询/版本化。
路径 Y:stages(WorkflowStage 值对象列表)随模板 JSON 整存。
TEXT 列不带 server_default(MySQL 不允许 TEXT 字面量默认值)。
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_workflow_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("template_id", sa.String(64), nullable=False, index=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("stages_json", sa.Text, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ddd_workflow_templates")
