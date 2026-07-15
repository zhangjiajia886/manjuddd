"""init p0 tables

Revision ID: 0001
Revises:
Create Date: 2025-01-01 00:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("genre", sa.String(64), nullable=False),
        sa.Column("synopsis", sa.Text, nullable=False),
        sa.Column("platform", sa.String(64), nullable=False),
        sa.Column("target_duration_sec", sa.Integer, nullable=False),
        sa.Column("aspect_ratio", sa.String(16), nullable=False),
        sa.Column("total_episodes", sa.Integer, nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("novel_chapters_json", sa.Text, nullable=False),
        sa.Column("episodes_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_episodes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False, index=True),
        sa.Column("episode_number", sa.Integer, nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("synopsis", sa.Text, nullable=False),
        sa.Column("source_chapter_range_json", sa.Text, nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="planned"),
        sa.Column("storyboard_id", sa.String(36), nullable=True),
        sa.Column("final_video_id", sa.String(36), nullable=True),
    )

    op.create_table(
        "ddd_workflow_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("template_id", sa.String(128), nullable=False),
        sa.Column("template_version", sa.Integer, nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False, index=True),
        sa.Column("episode_id", sa.String(36), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="created"),
        sa.Column("template_snapshot_json", sa.Text, nullable=False),
        sa.Column("stage_runs_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("artifact_type", sa.String(32), nullable=False),
        sa.Column("uri", sa.String(1024), nullable=False),
        sa.Column("owner_type", sa.String(64), nullable=False),
        sa.Column("owner_id", sa.String(36), nullable=False, index=True),
        sa.Column("created_by_stage_run_id", sa.String(36), nullable=True),
        sa.Column("created_by_step_run_id", sa.String(36), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="created"),
        sa.Column("quality_score", sa.Float, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_model_invocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("data_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_knowledge_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("data_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_outbox_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(128), nullable=False),
        sa.Column("aggregate_type", sa.String(64), nullable=False),
        sa.Column("aggregate_id", sa.String(36), nullable=False),
        sa.Column("payload_json", sa.Text, nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ddd_outbox_events_status", "ddd_outbox_events", ["status"])


def downgrade() -> None:
    op.drop_index("ix_ddd_outbox_events_status", "ddd_outbox_events")
    op.drop_table("ddd_outbox_events")
    op.drop_table("ddd_knowledge_sources")
    op.drop_table("ddd_model_invocations")
    op.drop_table("ddd_artifacts")
    op.drop_table("ddd_workflow_runs")
    op.drop_table("ddd_episodes")
    op.drop_table("ddd_projects")
