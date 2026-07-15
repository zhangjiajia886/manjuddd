"""add model trial context tables (§17.2)

Revision ID: 0003
Revises: 0002
Create Date: 2025-01-03 00:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_model_trial_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("call_point_id", sa.String(128), nullable=False, index=True),
        sa.Column("call_point_label", sa.String(128), nullable=False, server_default=""),
        sa.Column("modality", sa.String(32), nullable=False),
        sa.Column("input_text", sa.Text, nullable=False),
        sa.Column("model_ids_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_model_trial_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("session_id", sa.String(36), nullable=False, index=True),
        sa.Column("model_id", sa.String(128), nullable=False, index=True),
        sa.Column("platform", sa.String(32), nullable=False, server_default=""),
        sa.Column("output", sa.Text, nullable=True),
        sa.Column("output_type", sa.String(16), nullable=True),
        sa.Column("latency_ms", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("cost_cny", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("prompt_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("quality_score", sa.Float, nullable=True),
        sa.Column("comprehensive_score", sa.Float, nullable=True),
        sa.Column("raw_response_json", sa.Text, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_model_probe_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider_id", sa.String(64), nullable=False, index=True),
        sa.Column("model_id", sa.String(128), nullable=False, index=True),
        sa.Column("modality", sa.String(32), nullable=False),
        sa.Column("request_snapshot_json", sa.Text, nullable=False),
        sa.Column("response_snapshot_json", sa.Text, nullable=True),
        sa.Column("latency_ms", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("authentication_error", sa.Text, nullable=True),
        sa.Column("schema_parse_error", sa.Text, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_model_trial_datasets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("call_point_id", sa.String(128), nullable=False, index=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("modality", sa.String(32), nullable=False),
        sa.Column("rubric_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_model_trial_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dataset_id", sa.String(36), nullable=False, index=True),
        sa.Column("input_text", sa.Text, nullable=False),
        sa.Column("expected_output", sa.Text, nullable=True),
        sa.Column("tags_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_model_evaluation_rubrics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("call_point_id", sa.String(128), nullable=False, index=True),
        sa.Column("dimension_weights_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ddd_model_selection_decisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("call_point_id", sa.String(128), nullable=False, index=True),
        sa.Column("provider_id", sa.String(64), nullable=False),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("trial_session_id", sa.String(36), nullable=True, index=True),
        sa.Column("trial_result_id", sa.String(36), nullable=True),
        sa.Column("comprehensive_score", sa.Float, nullable=True),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("decided_by", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 补齐 0001 遗漏的列：WorkflowRunORM 期望 approval_gates_json，但 0001 未建。
    # 现有行需回填默认值：先加可空列，回填 '[]'，再改为 NOT NULL（避开 MySQL TEXT 不能带默认值）。
    op.add_column(
        "ddd_workflow_runs",
        sa.Column("approval_gates_json", sa.Text, nullable=True),
    )
    op.execute("UPDATE ddd_workflow_runs SET approval_gates_json = '[]' WHERE approval_gates_json IS NULL")


def downgrade() -> None:
    op.drop_column("ddd_workflow_runs", "approval_gates_json")
    op.drop_table("ddd_model_selection_decisions")
    op.drop_table("ddd_model_evaluation_rubrics")
    op.drop_table("ddd_model_trial_cases")
    op.drop_table("ddd_model_trial_datasets")
    op.drop_table("ddd_model_probe_results")
    op.drop_table("ddd_model_trial_results")
    op.drop_table("ddd_model_trial_sessions")
