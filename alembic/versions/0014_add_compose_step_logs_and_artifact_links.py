"""add compose step logs and artifact composition links

Revision ID: 0014
Revises: 0013
Create Date: 2026-06-28 00:00:00

为「过程资产可查看 / 持久化 / 按小说聚合」补充列（均可空，向后兼容）：
- ddd_compose_jobs：novel_id（冗余小说归属，含索引）、logs_json（步骤日志整存，可回放）。
- ddd_artifacts：novel_id / compose_job_id / compose_step / shot_id / revision /
  editable_payload_json，支撑按小说/任务/步骤/镜头聚合查看与重跑。
TEXT 列不带 server_default（MySQL 不允许 TEXT 字面量默认值），由应用层负责写入。
"""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ddd_compose_jobs",
        sa.Column("novel_id", sa.String(36), nullable=True),
    )
    op.add_column(
        "ddd_compose_jobs",
        sa.Column("logs_json", sa.Text, nullable=True),
    )
    op.create_index(
        "ix_ddd_compose_jobs_novel_id", "ddd_compose_jobs", ["novel_id"]
    )

    op.add_column(
        "ddd_artifacts",
        sa.Column("novel_id", sa.String(36), nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("compose_job_id", sa.String(36), nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("compose_step", sa.String(32), nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("shot_id", sa.String(36), nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("revision", sa.Integer, nullable=False, server_default="1"),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("editable_payload_json", sa.Text, nullable=True),
    )
    op.create_index("ix_ddd_artifacts_novel_id", "ddd_artifacts", ["novel_id"])
    op.create_index(
        "ix_ddd_artifacts_compose_job_id", "ddd_artifacts", ["compose_job_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_ddd_artifacts_compose_job_id", table_name="ddd_artifacts")
    op.drop_index("ix_ddd_artifacts_novel_id", table_name="ddd_artifacts")
    op.drop_column("ddd_artifacts", "editable_payload_json")
    op.drop_column("ddd_artifacts", "revision")
    op.drop_column("ddd_artifacts", "shot_id")
    op.drop_column("ddd_artifacts", "compose_step")
    op.drop_column("ddd_artifacts", "compose_job_id")
    op.drop_column("ddd_artifacts", "novel_id")

    op.drop_index("ix_ddd_compose_jobs_novel_id", table_name="ddd_compose_jobs")
    op.drop_column("ddd_compose_jobs", "logs_json")
    op.drop_column("ddd_compose_jobs", "novel_id")
