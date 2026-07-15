"""add governance and agent tables

Revision ID: 0002
Revises: 0001
Create Date: 2025-01-02 00:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ddd_agent_policies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("policy_id", sa.String(128), nullable=False, index=True),
        sa.Column("policy_version", sa.Integer, nullable=False),
        sa.Column("allowed_actions_json", sa.Text, nullable=False),
        sa.Column("forbidden_actions_json", sa.Text, nullable=False),
        sa.Column("tool_allowlist_json", sa.Text, nullable=False),
        sa.Column("model_call_points_json", sa.Text, nullable=False),
        sa.Column("max_iterations", sa.Integer, nullable=False, server_default="1"),
        sa.Column("quality_gate_json", sa.Text, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default="1"),
    )

    op.create_table(
        "ddd_prompt_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("template_id", sa.String(128), nullable=False, index=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("variables_json", sa.Text, nullable=False),
        sa.Column("output_schema_json", sa.Text, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default="1"),
    )

    op.create_table(
        "ddd_model_providers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider_id", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="enabled"),
        sa.Column("health_state", sa.String(16), nullable=False, server_default="available"),
        sa.Column("success_rate", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("avg_latency_ms", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("provider_policy_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_model_capabilities",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("model_id", sa.String(128), nullable=False, index=True),
        sa.Column("provider_id", sa.String(64), nullable=False, index=True),
        sa.Column("modality", sa.String(16), nullable=False),
        sa.Column("supported_call_modes_json", sa.Text, nullable=False),
        sa.Column("output_types_json", sa.Text, nullable=False),
        sa.Column("supports_structured_output", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("supports_reference_image", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("supports_multi_image", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("supports_seed", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("max_input_tokens", sa.Integer, nullable=True),
        sa.Column("max_output_tokens", sa.Integer, nullable=True),
        sa.Column("default_timeout_ms", sa.Integer, nullable=False, server_default="30000"),
    )

    op.create_table(
        "ddd_model_call_points",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("call_point_id", sa.String(128), nullable=False, unique=True, index=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("modality", sa.String(16), nullable=False),
        sa.Column("requires_structured_output", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("requires_reference_image", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("is_async_media", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("selection_policy_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_model_bindings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("call_point_id", sa.String(128), nullable=False, index=True),
        sa.Column("provider_id", sa.String(64), nullable=False),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("is_default", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("capability_snapshot_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_workflow_model_bindings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workflow_run_id", sa.String(36), nullable=False, index=True),
        sa.Column("call_point_id", sa.String(128), nullable=False),
        sa.Column("binding_snapshot_json", sa.Text, nullable=False),
    )

    op.create_table(
        "ddd_governance_model_invocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("call_point_id", sa.String(128), nullable=False, index=True),
        sa.Column("provider_id", sa.String(64), nullable=False),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("input_snapshot_json", sa.Text, nullable=False),
        sa.Column("output_snapshot_json", sa.Text, nullable=True),
        sa.Column("latency_ms", sa.Float, nullable=True),
        sa.Column("cost", sa.Float, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("stage_run_id", sa.String(36), nullable=True, index=True),
        sa.Column("step_run_id", sa.String(36), nullable=True, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ddd_governance_model_invocations")
    op.drop_table("ddd_workflow_model_bindings")
    op.drop_table("ddd_model_bindings")
    op.drop_table("ddd_model_call_points")
    op.drop_table("ddd_model_capabilities")
    op.drop_table("ddd_model_providers")
    op.drop_table("ddd_prompt_templates")
    op.drop_table("ddd_agent_policies")
