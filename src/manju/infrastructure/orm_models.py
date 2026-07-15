"""SQLAlchemy ORM table definitions (infrastructure only, never imported by domain)."""
import json
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from manju.infrastructure.database import Base

# 长文本列：MySQL 用 LONGTEXT（小说全文/向量可超 64KB），其它方言回退 Text。
# 与 sql_persistence._LongText / alembic 0011 保持一致。
_LongText = Text().with_variant(LONGTEXT(), "mysql")


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Novel Context（小说聚合：上传/分析/知识库入库统一到 ORM 栈）
# 沿用与 SqlStore / alembic 0011 一致的「主键 + JSON 整存」范式，避免方言差异。
# ---------------------------------------------------------------------------

class NovelORM(Base):
    __tablename__ = "ddd_novels"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # 小说聚合整存（章节正文 + 状态 + 元数据），可达数 MB，用 LONGTEXT。
    data: Mapped[str] = mapped_column(_LongText, nullable=False)
    # 冗余轻量摘要（标题/作者/章节数/字数/状态）：列表页只读此列，避免拉全文。
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)


class NovelAnalysisORM(Base):
    __tablename__ = "ddd_novel_analyses"

    novel_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[str] = mapped_column(_LongText, nullable=False)


class NovelVectorORM(Base):
    __tablename__ = "ddd_novel_vectors"

    collection: Mapped[str] = mapped_column(String(128), primary_key=True)
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    vector: Mapped[str] = mapped_column(_LongText, nullable=False)
    vector_metadata: Mapped[str | None] = mapped_column(
        "metadata", _LongText, nullable=True
    )


# ---------------------------------------------------------------------------
# Composition Context（合成任务 / 成片 / 镜头台词：收编游离 dict）
# ---------------------------------------------------------------------------

class ComposeJobORM(Base):
    __tablename__ = "ddd_compose_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    episode_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    intermediate_artifact_ids_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]"
    )
    # 内嵌成片整存（聚合内值对象），随合成任务一同存取。
    final_video_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 冗余小说归属 + 步骤日志整存（支撑按小说聚合与日志回放）。
    novel_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    logs_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class FinalVideoORM(Base):
    __tablename__ = "ddd_final_videos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    episode_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    artifact_id: Mapped[str] = mapped_column(String(36), nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ShotDialogueORM(Base):
    __tablename__ = "ddd_shot_dialogues"

    # 镜头粒度台词：键为 shot_id，存 (角色, 文本, 情绪) 三元组。
    shot_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    character: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    emotion: Mapped[str] = mapped_column(String(64), nullable=False, default="")


class FinalReviewORM(Base):
    __tablename__ = "ddd_final_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    final_video_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    reviewer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")


class PublishPackageORM(Base):
    __tablename__ = "ddd_publish_packages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    final_video_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int] = mapped_column(nullable=False)
    height: Mapped[int] = mapped_column(nullable=False)
    bitrate_kbps: Mapped[int] = mapped_column(nullable=False)
    container: Mapped[str] = mapped_column(String(16), nullable=False, default="mp4")
    max_duration_sec: Mapped[int | None] = mapped_column(nullable=True)


class ProjectORM(Base):
    __tablename__ = "ddd_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    genre: Mapped[str] = mapped_column(String(64), nullable=False)
    synopsis: Mapped[str] = mapped_column(Text, nullable=False)
    platform: Mapped[str] = mapped_column(String(64), nullable=False)
    target_duration_sec: Mapped[int] = mapped_column(nullable=False)
    aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False)
    total_episodes: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    novel_chapters_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    episodes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class EpisodeORM(Base):
    __tablename__ = "ddd_episodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    episode_number: Mapped[int] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    synopsis: Mapped[str] = mapped_column(Text, nullable=False)
    source_chapter_range_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="planned")
    storyboard_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    final_video_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class WorkflowRunORM(Base):
    __tablename__ = "ddd_workflow_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    template_id: Mapped[str] = mapped_column(String(128), nullable=False)
    template_version: Mapped[int] = mapped_column(nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    episode_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created")
    template_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    stage_runs_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    approval_gates_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class ArtifactORM(Base):
    __tablename__ = "ddd_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    artifact_type: Mapped[str] = mapped_column(String(32), nullable=False)
    uri: Mapped[str] = mapped_column(String(1024), nullable=False)
    owner_type: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_by_stage_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by_step_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created")
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # -- 合成过程资产归属（按小说/任务/步骤/镜头聚合与重跑）。均可空，向后兼容。
    novel_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    compose_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    compose_step: Mapped[str | None] = mapped_column(String(32), nullable=True)
    shot_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revision: Mapped[int] = mapped_column(nullable=False, default=1)
    editable_payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # -- 媒体元数据（真实产物的 MIME / 时长 / 字节数）。留空资产不产出，故均可空。
    media_content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    media_duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    media_byte_size: Mapped[int | None] = mapped_column(nullable=True)
    # -- prompt 血缘（M1）：产物由哪条 PromptAsset(logical_id)的哪个版本生成。均可空，向后兼容。
    source_prompt_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    prompt_version: Mapped[int | None] = mapped_column(nullable=True)
    stale: Mapped[bool] = mapped_column(nullable=False, default=False)


class ModelInvocationORM(Base):
    __tablename__ = "ddd_model_invocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    data_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class KnowledgeSourceORM(Base):
    __tablename__ = "ddd_knowledge_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    data_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class AgentPolicyORM(Base):
    __tablename__ = "ddd_agent_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    policy_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    policy_version: Mapped[int] = mapped_column(nullable=False)
    allowed_actions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    forbidden_actions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    tool_allowlist_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    model_call_points_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    max_iterations: Mapped[int] = mapped_column(nullable=False, default=1)
    quality_gate_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    enabled: Mapped[bool] = mapped_column(nullable=False, default=True)


class PromptTemplateORM(Base):
    __tablename__ = "ddd_prompt_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    template_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    version: Mapped[int] = mapped_column(nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    variables_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    output_schema_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    enabled: Mapped[bool] = mapped_column(nullable=False, default=True)
    # -- 漫剧流水线扩展（M2）：类型/风格/正负面词预设。均有默认值，向后兼容旧模板。
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="storyboard")
    style_preset: Mapped[str] = mapped_column(Text, nullable=False, default="")
    positive_prefix: Mapped[str] = mapped_column(Text, nullable=False, default="")
    negative_preset: Mapped[str] = mapped_column(Text, nullable=False, default="")


class PromptAssetORM(Base):
    """prompt 实例（A1）：同一 logical_id 多行存版本历史。"""
    __tablename__ = "ddd_prompt_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    logical_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    version: Mapped[int] = mapped_column(nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    target_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    template_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    template_version: Mapped[int] = mapped_column(nullable=False)
    rendered_text: Mapped[str] = mapped_column(Text, nullable=False)
    negative_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    filled_values_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    style_tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    score_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    edited_by_human: Mapped[bool] = mapped_column(nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        UniqueConstraint("logical_id", "version", name="uq_prompt_asset_logical_version"),
    )


class SceneAssetORM(Base):
    """场景资产聚合（A2）：项目级可复用场景。"""
    __tablename__ = "ddd_scene_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prompt_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    image_artifact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class EpisodeScriptORM(Base):
    """单集剧本（A3）：打通小说→剧本；值对象整存 JSON。"""
    __tablename__ = "ddd_episode_scripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    episode_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    creative_intent_json: Mapped[str] = mapped_column(Text, nullable=False)
    structure_json: Mapped[str] = mapped_column(Text, nullable=False)
    beats_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")


class OutboxEventORM(Base):
    __tablename__ = "ddd_outbox_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ---------------------------------------------------------------------------
# Model Governance Context
# ---------------------------------------------------------------------------

class ModelProviderORM(Base):
    __tablename__ = "ddd_model_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="enabled")
    health_state: Mapped[str] = mapped_column(String(16), nullable=False, default="available")
    success_rate: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    provider_policy_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class ModelCapabilityORM(Base):
    __tablename__ = "ddd_model_capabilities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    modality: Mapped[str] = mapped_column(String(16), nullable=False)
    supported_call_modes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    output_types_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    supports_structured_output: Mapped[bool] = mapped_column(nullable=False, default=False)
    supports_reference_image: Mapped[bool] = mapped_column(nullable=False, default=False)
    supports_multi_image: Mapped[bool] = mapped_column(nullable=False, default=False)
    supports_seed: Mapped[bool] = mapped_column(nullable=False, default=False)
    max_input_tokens: Mapped[int | None] = mapped_column(nullable=True)
    max_output_tokens: Mapped[int | None] = mapped_column(nullable=True)
    default_timeout_ms: Mapped[int] = mapped_column(nullable=False, default=30000)


class ModelCallPointORM(Base):
    __tablename__ = "ddd_model_call_points"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    modality: Mapped[str] = mapped_column(String(16), nullable=False)
    requires_structured_output: Mapped[bool] = mapped_column(nullable=False, default=False)
    requires_reference_image: Mapped[bool] = mapped_column(nullable=False, default=False)
    is_async_media: Mapped[bool] = mapped_column(nullable=False, default=False)
    selection_policy_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class ModelBindingORM(Base):
    __tablename__ = "ddd_model_bindings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    is_default: Mapped[bool] = mapped_column(nullable=False, default=False)
    capability_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class WorkflowModelBindingORM(Base):
    __tablename__ = "ddd_workflow_model_bindings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False)
    binding_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class GovernanceModelInvocationORM(Base):
    __tablename__ = "ddd_governance_model_invocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    input_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    output_snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    stage_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    step_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ---------------------------------------------------------------------------
# ModelTrial Context (§17.2)
# ---------------------------------------------------------------------------

class ModelTrialSessionORM(Base):
    __tablename__ = "ddd_model_trial_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    call_point_label: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    modality: Mapped[str] = mapped_column(String(32), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelTrialResultORM(Base):
    __tablename__ = "ddd_model_trial_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cost_cny: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    prompt_tokens: Mapped[int] = mapped_column(nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(nullable=False, default=0)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    comprehensive_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_response_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelProbeResultORM(Base):
    __tablename__ = "ddd_model_probe_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    modality: Mapped[str] = mapped_column(String(32), nullable=False)
    request_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    response_snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    authentication_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    schema_parse_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelTrialDatasetORM(Base):
    __tablename__ = "ddd_model_trial_datasets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    modality: Mapped[str] = mapped_column(String(32), nullable=False)
    rubric_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelTrialCaseORM(Base):
    __tablename__ = "ddd_model_trial_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    input_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    expected_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class ModelEvaluationRubricORM(Base):
    __tablename__ = "ddd_model_evaluation_rubrics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    dimension_weights_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelSelectionDecisionORM(Base):
    __tablename__ = "ddd_model_selection_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_point_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    trial_session_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    trial_result_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    comprehensive_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ---------------------------------------------------------------------------
# Quality Review Context (§32 / §21 规范化第一批)
# ---------------------------------------------------------------------------

class QualityReviewORM(Base):
    __tablename__ = "ddd_quality_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    artifact_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    passed: Mapped[bool | None] = mapped_column(nullable=True)
    # 各维度评分明细随评测聚合整存：[{"metric": ..., "score": ...}, ...]
    metric_scores_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ---------------------------------------------------------------------------
# Candidate Selection Context (§14 / §21 规范化第一批)
# ---------------------------------------------------------------------------

class CandidateSetORM(Base):
    __tablename__ = "ddd_candidate_sets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    shot_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    selected_artifact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class CandidateArtifactORM(Base):
    __tablename__ = "ddd_candidate_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    candidate_set_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    artifact_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    auto_score_overall: Mapped[float | None] = mapped_column(Float, nullable=True)
    auto_score_dimensions_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reject_reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reject_reason_description: Mapped[str | None] = mapped_column(Text, nullable=True)


class SelectionDecisionORM(Base):
    __tablename__ = "ddd_selection_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    candidate_set_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    selected_candidate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    decision_by: Mapped[str] = mapped_column(String(64), nullable=False)
    decision_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ---------------------------------------------------------------------------
# Knowledge Usage / Policy (§15 / §21 规范化第一批)
# ---------------------------------------------------------------------------

class KnowledgeUsageORM(Base):
    __tablename__ = "ddd_knowledge_usages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    stage_run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    policy_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    query: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 命中引用随使用记录整存：[{"source_id", "chunk_id", "snippet", "score"}, ...]
    citations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class KnowledgePolicyORM(Base):
    __tablename__ = "ddd_knowledge_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    stage_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    allowed_tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    approved_only: Mapped[bool] = mapped_column(nullable=False, default=True)
    top_k: Mapped[int] = mapped_column(nullable=False, default=5)


class KnowledgeReviewORM(Base):
    __tablename__ = "ddd_knowledge_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")


class ImageAssetORM(Base):
    __tablename__ = "ddd_image_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    image_type: Mapped[str] = mapped_column(String(16), nullable=False)
    uri: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    ocr_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    embedding_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    width: Mapped[int | None] = mapped_column(nullable=True)
    height: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class VideoAssetORM(Base):
    __tablename__ = "ddd_video_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    video_type: Mapped[str] = mapped_column(String(16), nullable=False)
    uri: Mapped[str] = mapped_column(Text, nullable=False)
    duration_ms: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    segments_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class StoryboardORM(Base):
    __tablename__ = "ddd_storyboards"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    episode_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    scenes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    shots_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class CharacterORM(Base):
    __tablename__ = "ddd_characters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    visual_identity_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft"
    )
    profile_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_bible_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    voice_profile_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_assets_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    costumes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class WorkflowTemplateORM(Base):
    __tablename__ = "ddd_workflow_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    template_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[bool] = mapped_column(nullable=False, default=True)
    stages_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class CaseStudyORM(Base):
    __tablename__ = "ddd_case_studies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    episode_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    workflow_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    rating: Mapped[int] = mapped_column(nullable=False, default=0)
    highlights_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
