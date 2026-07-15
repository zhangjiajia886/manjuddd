"""add prompt-asset / scene / episode-script tables and lineage columns

Revision ID: 0016
Revises: 0015
Create Date: 2026-07-14 00:00:00

漫剧流水线阶段2「接线」的 MySQL 建表迁移（SQLite 本地由 metadata.create_all 兜底，
MySQL 交此迁移统一管理）：

- M1 ddd_artifacts 加 prompt 血缘列：source_prompt_asset_id / prompt_version / stale。
- M2 ddd_prompt_templates 加扩写列：kind / style_preset / positive_prefix / negative_preset。
  TEXT 列 MySQL 不允许字面量 server_default，故采用「先加可空 → 回填空串 → 改 NOT NULL」。
- A1 ddd_prompt_assets：prompt 实例版本历史，(logical_id, version) 唯一。
- A2 ddd_scene_assets：项目级可复用场景。
- A3 ddd_episode_scripts：单集剧本，值对象整存 JSON。
"""
from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -- M1: ddd_artifacts prompt 血缘列（均向后兼容） --
    op.add_column(
        "ddd_artifacts",
        sa.Column("source_prompt_asset_id", sa.String(36), nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("prompt_version", sa.Integer, nullable=True),
    )
    op.add_column(
        "ddd_artifacts",
        sa.Column("stale", sa.Boolean, nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_ddd_artifacts_source_prompt_asset_id",
        "ddd_artifacts",
        ["source_prompt_asset_id"],
    )

    # -- M2: ddd_prompt_templates 扩写列 --
    # kind 为定长字符串，可直接带 server_default。
    op.add_column(
        "ddd_prompt_templates",
        sa.Column(
            "kind", sa.String(32), nullable=False, server_default="storyboard"
        ),
    )
    # 三个 TEXT 列：MySQL 不允许 TEXT server_default，先加可空 → 回填空串 → 改 NOT NULL。
    for col in ("style_preset", "positive_prefix", "negative_preset"):
        op.add_column(
            "ddd_prompt_templates",
            sa.Column(col, sa.Text, nullable=True),
        )
        op.execute(
            sa.text(f"UPDATE ddd_prompt_templates SET {col} = '' WHERE {col} IS NULL")
        )
        op.alter_column(
            "ddd_prompt_templates",
            col,
            existing_type=sa.Text,
            nullable=False,
        )

    # -- A1: ddd_prompt_assets --
    op.create_table(
        "ddd_prompt_assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("logical_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("target_kind", sa.String(32), nullable=False),
        sa.Column("target_id", sa.String(36), nullable=False),
        sa.Column("template_id", sa.String(128), nullable=False),
        sa.Column("template_version", sa.Integer, nullable=False),
        sa.Column("rendered_text", sa.Text, nullable=False),
        sa.Column("negative_text", sa.Text, nullable=True),
        sa.Column("filled_values_json", sa.Text, nullable=False),
        sa.Column("style_tags_json", sa.Text, nullable=False),
        sa.Column("score_json", sa.Text, nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("edited_by_human", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "logical_id", "version", name="uq_prompt_asset_logical_version"
        ),
    )
    op.create_index(
        "ix_ddd_prompt_assets_logical_id", "ddd_prompt_assets", ["logical_id"]
    )
    op.create_index(
        "ix_ddd_prompt_assets_project_id", "ddd_prompt_assets", ["project_id"]
    )
    op.create_index("ix_ddd_prompt_assets_kind", "ddd_prompt_assets", ["kind"])
    op.create_index(
        "ix_ddd_prompt_assets_target_id", "ddd_prompt_assets", ["target_id"]
    )
    op.create_index(
        "ix_ddd_prompt_assets_template_id", "ddd_prompt_assets", ["template_id"]
    )

    # -- A2: ddd_scene_assets --
    op.create_table(
        "ddd_scene_assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("prompt_asset_id", sa.String(36), nullable=True),
        sa.Column("image_artifact_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_ddd_scene_assets_project_id", "ddd_scene_assets", ["project_id"]
    )
    op.create_index(
        "ix_ddd_scene_assets_prompt_asset_id",
        "ddd_scene_assets",
        ["prompt_asset_id"],
    )

    # -- A3: ddd_episode_scripts --
    op.create_table(
        "ddd_episode_scripts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("episode_id", sa.String(36), nullable=False),
        sa.Column("creative_intent_json", sa.Text, nullable=False),
        sa.Column("structure_json", sa.Text, nullable=False),
        sa.Column("beats_json", sa.Text, nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
    )
    op.create_index(
        "ix_ddd_episode_scripts_episode_id",
        "ddd_episode_scripts",
        ["episode_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ddd_episode_scripts_episode_id", table_name="ddd_episode_scripts"
    )
    op.drop_table("ddd_episode_scripts")

    op.drop_index(
        "ix_ddd_scene_assets_prompt_asset_id", table_name="ddd_scene_assets"
    )
    op.drop_index("ix_ddd_scene_assets_project_id", table_name="ddd_scene_assets")
    op.drop_table("ddd_scene_assets")

    op.drop_index(
        "ix_ddd_prompt_assets_template_id", table_name="ddd_prompt_assets"
    )
    op.drop_index("ix_ddd_prompt_assets_target_id", table_name="ddd_prompt_assets")
    op.drop_index("ix_ddd_prompt_assets_kind", table_name="ddd_prompt_assets")
    op.drop_index("ix_ddd_prompt_assets_project_id", table_name="ddd_prompt_assets")
    op.drop_index("ix_ddd_prompt_assets_logical_id", table_name="ddd_prompt_assets")
    op.drop_table("ddd_prompt_assets")

    for col in ("negative_preset", "positive_prefix", "style_preset", "kind"):
        op.drop_column("ddd_prompt_templates", col)

    op.drop_index(
        "ix_ddd_artifacts_source_prompt_asset_id", table_name="ddd_artifacts"
    )
    op.drop_column("ddd_artifacts", "stale")
    op.drop_column("ddd_artifacts", "prompt_version")
    op.drop_column("ddd_artifacts", "source_prompt_asset_id")
