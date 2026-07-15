"""add normalized batch 1: quality_reviews / candidate family / knowledge usage & policy

Revision ID: 0004
Revises: 0003
Create Date: 2025-01-04 00:00:00

§21 规范化第一批。所有 TEXT 列不带 server_default（MySQL 不允许 TEXT 字面量默认值）。
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_quality_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("artifact_id", sa.String(36), nullable=False, index=True),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("reviewer_id", sa.String(64), nullable=True),
        sa.Column("comment", sa.Text, nullable=False),
        sa.Column("passed", sa.Boolean, nullable=True),
        sa.Column("metric_scores_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_candidate_sets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("shot_id", sa.String(36), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("selected_artifact_id", sa.String(36), nullable=True),
    )

    op.create_table(
        "ddd_candidate_artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("candidate_set_id", sa.String(36), nullable=False, index=True),
        sa.Column("artifact_id", sa.String(36), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("auto_score_overall", sa.Float, nullable=True),
        sa.Column("auto_score_dimensions_json", sa.Text, nullable=True),
        sa.Column("reject_reason_code", sa.String(64), nullable=True),
        sa.Column("reject_reason_description", sa.Text, nullable=True),
    )

    op.create_table(
        "ddd_selection_decisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("candidate_set_id", sa.String(36), nullable=False, index=True),
        sa.Column("selected_candidate_id", sa.String(36), nullable=False),
        sa.Column("decision_by", sa.String(64), nullable=False),
        sa.Column("decision_reason", sa.Text, nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_knowledge_usages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("stage_run_id", sa.String(36), nullable=False, index=True),
        sa.Column("policy_id", sa.String(36), nullable=False, index=True),
        sa.Column("query", sa.Text, nullable=False),
        sa.Column("citations_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_knowledge_policies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("stage_name", sa.String(128), nullable=False, index=True),
        sa.Column("allowed_tags_json", sa.Text, nullable=False),
        sa.Column("approved_only", sa.Boolean, nullable=False, server_default="1"),
        sa.Column("top_k", sa.Integer, nullable=False, server_default="5"),
    )


def downgrade() -> None:
    op.drop_table("ddd_knowledge_policies")
    op.drop_table("ddd_knowledge_usages")
    op.drop_table("ddd_selection_decisions")
    op.drop_table("ddd_candidate_artifacts")
    op.drop_table("ddd_candidate_sets")
    op.drop_table("ddd_quality_reviews")
