"""API 请求/响应模型（Pydantic Schemas）。

interfaces 层的 DTO，仅用于 HTTP 边界的输入校验与输出序列化，不进入领域层。
领域对象通过 presenter 函数映射为这些响应模型。
"""
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Project / Episode
# ---------------------------------------------------------------------------

class CreateProjectRequest(BaseModel):
    title: str = Field(min_length=1)
    genre: str = Field(min_length=1)
    synopsis: str = ""
    platform: str = Field(min_length=1)
    target_duration_sec: int = Field(gt=0)
    aspect_ratio: str = "9:16"
    total_episodes: int = Field(gt=0)
    novel_id: str | None = None


class ProjectResponse(BaseModel):
    id: str
    title: str
    genre: str
    status: str
    total_episodes: int
    novel_id: str | None = None
    novel_title: str | None = None


class ImportNovelRequest(BaseModel):
    chapter_number: int = Field(gt=0)
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    summary: str = ""


class NovelChapterResponse(BaseModel):
    id: str
    chapter_number: int
    title: str


class NovelChapterDetailResponse(BaseModel):
    id: str
    chapter_number: int
    title: str
    content: str
    summary: str


# ---------------------------------------------------------------------------
# Novel (全局独立原料库 · 二期)
# ---------------------------------------------------------------------------

class CreateNovelRequest(BaseModel):
    title: str = Field(min_length=1)
    author: str = ""
    content: str = ""
    split_strategy: str = Field(default="auto", pattern="^(auto|single)$")


class NovelChapterSummaryResponse(BaseModel):
    id: str
    chapter_number: int
    title: str
    word_count: int


class NovelChapterFullResponse(BaseModel):
    id: str
    chapter_number: int
    title: str
    content: str
    word_count: int


class NovelResponse(BaseModel):
    id: str
    title: str
    author: str
    chapter_count: int
    word_count: int
    analysis_status: str
    knowledge_status: str
    # 检索元数据：分析完成后自动从报告提取，供列表搜索/筛选；未分析时为空。
    genre: str = ""
    tags: list[str] = Field(default_factory=list)
    description: str = ""


class NovelDetailResponse(NovelResponse):
    chapters: list[NovelChapterFullResponse]


class RenameChapterRequest(BaseModel):
    chapter_id: str = Field(min_length=1)
    title: str = Field(min_length=1)


class MergeChaptersRequest(BaseModel):
    first_chapter_id: str = Field(min_length=1)
    second_chapter_id: str = Field(min_length=1)


class ReorderChaptersRequest(BaseModel):
    ordered_chapter_ids: list[str] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Novel Analysis (小说分析 · 9 维度 · 二期)
# ---------------------------------------------------------------------------

class AnalyzeNovelRequest(BaseModel):
    # 指定维度子集（缺省/空 = 全量 9 维）。
    dimensions: list[str] = Field(default_factory=list)
    # 选用的真实模型供应商与模型 id（缺省/空 = 使用默认供应商与其默认模型）。
    provider_id: str = ""
    model_id: str = ""


class LLMProviderResponse(BaseModel):
    provider_id: str
    name: str
    default_model: str
    models_listable: bool


class LLMModelsResponse(BaseModel):
    provider_id: str
    models: list[str]


class DimensionResultResponse(BaseModel):
    dimension: str
    label: str
    status: str
    payload: dict
    error: str


class NovelAnalysisResponse(BaseModel):
    novel_id: str
    is_complete: bool
    dimensions: list[DimensionResultResponse]


class AnalysisJobResponse(BaseModel):
    """异步分析任务状态快照（前端轮询用）。"""

    job_id: str
    novel_id: str
    status: str            # queued / running / completed / failed
    total: int             # 目标维度总数
    completed: int         # 已完成（成功或失败）维度数
    error: str = ""        # 任务级失败原因（单维度失败不计入）


class UploadJobResponse(BaseModel):
    """异步上传任务状态快照（前端轮询进度条用）。"""

    job_id: str
    status: str            # queued / running / completed / failed
    stage: str             # queued / decoding / splitting / saving / done
    progress: int          # 0-100 整体进度
    novel_id: str = ""     # 完成后填充，前端据此跳详情页
    title: str = ""
    chapter_count: int = 0  # 切章完成后填充
    error: str = ""


# ---------------------------------------------------------------------------
# Novel Knowledge (小说知识库 · 原著语义库 · 二期)
# ---------------------------------------------------------------------------

class IndexNovelKnowledgeRequest(BaseModel):
    chunk_strategy: str = Field(default="by_chapter", pattern="^(by_chapter|by_paragraph)$")


class IndexNovelKnowledgeResponse(BaseModel):
    novel_id: str
    chunk_count: int
    knowledge_status: str


class IndexJobResponse(BaseModel):
    """异步知识库入库任务状态快照（前端轮询进度条用）。"""

    job_id: str
    novel_id: str
    status: str            # queued / running / completed / failed
    total: int             # 总章节数
    completed: int         # 已处理章节数
    chunk_count: int = 0   # 完成后填充已写入块数
    error: str = ""


class SearchNovelKnowledgeRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1)


class AskNovelKnowledgeRequest(BaseModel):
    """小说知识库 RAG 流式问答请求。

    provider_id / model_id 可选：未指定时由后端回退默认文本供应商与模型。
    """

    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1)
    provider_id: str | None = None
    model_id: str | None = None


class NovelKnowledgeHitResponse(BaseModel):
    chunk_id: str
    chapter_number: int
    chapter_title: str
    snippet: str
    score: float


class EpisodeSpec(BaseModel):
    episode_number: int = Field(gt=0)
    title: str = Field(min_length=1)
    synopsis: str = ""


class PlanEpisodesRequest(BaseModel):
    episodes: list[EpisodeSpec] = Field(min_length=1)


class EpisodeResponse(BaseModel):
    id: str
    episode_number: int
    title: str
    status: str
    source_chapter_range: tuple[int, int] | None = None


class PlanEpisodesFromAnalysisRequest(BaseModel):
    # 留空 = 使用该小说分析报告的全部分集建议。
    episode_numbers: list[int] = Field(default_factory=list)


class GenerateEpisodePlanRequest(BaseModel):
    """按目标集数实时调 LLM 生成分集方案的请求。"""

    # 目标集数：缺省/<=0 时由接口层回退项目的 total_episodes。
    target_episode_count: int = Field(default=0, ge=0)
    # 选用的真实模型供应商与模型 id（缺省/空 = 使用默认供应商与其默认模型）。
    provider_id: str = ""
    model_id: str = ""


class EpisodePlanJobResponse(BaseModel):
    """异步分集生成任务状态快照（前端轮询用）。"""

    job_id: str
    project_id: str
    status: str            # queued / running / completed / failed
    total: int             # 目标集数
    completed: int         # 已生成集数
    error: str = ""        # 任务级失败原因


# ---------------------------------------------------------------------------
# WorkflowRun
# ---------------------------------------------------------------------------

class CreateWorkflowRunRequest(BaseModel):
    template_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    episode_id: str | None = None


class WorkflowTemplateStageResponse(BaseModel):
    stage_name: str
    stage_type: str
    approval_policy: str
    depends_on: list[str]


class WorkflowTemplateResponse(BaseModel):
    template_id: str
    version: int
    name: str
    platform: str
    enabled: bool
    stages: list[WorkflowTemplateStageResponse]


class StageRunResponse(BaseModel):
    stage_name: str
    status: str
    label: str | None = None
    result: str | None = None
    error_message: str | None = None


class WorkflowRunResponse(BaseModel):
    id: str
    template_id: str
    project_id: str
    episode_id: str | None
    status: str
    version: int
    stages: list[StageRunResponse]


class ApprovalDecisionRequest(BaseModel):
    reviewer_id: str = Field(min_length=1)
    comment: str = ""


# ---------------------------------------------------------------------------
# Artifact
# ---------------------------------------------------------------------------

class ArtifactResponse(BaseModel):
    id: str
    artifact_type: str
    status: str
    uri: str


# ---------------------------------------------------------------------------
# Quality Review
# ---------------------------------------------------------------------------

class MetricScoreInput(BaseModel):
    metric: str = Field(min_length=1)
    score: float = Field(ge=0.0, le=1.0)


class CreateQualityReviewRequest(BaseModel):
    artifact_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    reviewer_id: str | None = None
    comment: str = ""
    metric_scores: list[MetricScoreInput] = Field(default_factory=list)


class QualityReviewResponse(BaseModel):
    id: str
    artifact_id: str
    source: str
    reviewer_id: str | None
    comment: str
    metric_scores: dict[str, float]


# ---------------------------------------------------------------------------
# Knowledge
# ---------------------------------------------------------------------------

class CreateKnowledgeSourceRequest(BaseModel):
    title: str = Field(min_length=1)
    doc_type: str = "txt"
    tags: list[str] = Field(default_factory=list)


class KnowledgeSourceResponse(BaseModel):
    id: str
    title: str
    doc_type: str
    status: str
    chunk_count: int


class IngestKnowledgeRequest(BaseModel):
    content: str = Field(min_length=1)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    stage_name: str = Field(min_length=1)
    allowed_tags: list[str] = Field(default_factory=list)
    approved_only: bool = True
    top_k: int = Field(default=5, gt=0)


class CitationResponse(BaseModel):
    source_id: str
    chunk_id: str
    snippet: str
    score: float


# ---------------------------------------------------------------------------
# Model Governance
# ---------------------------------------------------------------------------

class ModelBindingResponse(BaseModel):
    binding_id: str
    call_point_id: str
    provider_id: str
    model_id: str
    is_default: bool


class ModelCallPointResponse(BaseModel):
    call_point_id: str
    name: str
    modality: str
    requires_structured_output: bool
    requires_reference_image: bool
    is_async_media: bool
    default_binding: ModelBindingResponse | None


class PutModelBindingRequest(BaseModel):
    provider_id: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    is_default: bool = True


# ---------------------------------------------------------------------------
# Shot rerun
# ---------------------------------------------------------------------------

class ShotRerunResponse(BaseModel):
    shot_id: str
    skipped: bool
    succeeded: bool
    image_artifact_id: str | None = None
    video_artifact_id: str | None = None
    error_message: str | None = None


# ---------------------------------------------------------------------------
# Model Trial (§17.3)
# ---------------------------------------------------------------------------

class ScoreWeightsInput(BaseModel):
    quality: float = 1.0
    latency: float = 0.0
    cost: float = 0.0


class RunModelTrialRequest(BaseModel):
    call_point_id: str = Field(min_length=1)
    input_text: str = Field(min_length=1)
    model_ids: list[str] = Field(min_length=1)
    ref_images: list[str] = Field(default_factory=list)
    score_weights: ScoreWeightsInput | None = None


class ModelTrialResultResponse(BaseModel):
    model_id: str
    platform: str
    output: str | None
    output_type: str | None
    latency_ms: float
    cost_cny: float
    prompt_tokens: int
    completion_tokens: int
    quality_score: float | None
    comprehensive_score: float | None
    error: str | None
    succeeded: bool


class ModelTrialSessionResponse(BaseModel):
    session_id: str
    call_point_id: str
    modality: str
    model_ids: list[str]
    results: list[ModelTrialResultResponse]
    ranked_model_ids: list[str]


class ManualScoreRequest(BaseModel):
    model_id: str = Field(min_length=1)
    score: float = Field(ge=0.0)
    score_weights: ScoreWeightsInput | None = None


class SelectBestRequest(BaseModel):
    reason: str = "综合分最高"
    decided_by: str | None = None
    write_binding: bool = False


class ModelSelectionDecisionResponse(BaseModel):
    decision_id: str
    call_point_id: str
    provider_id: str
    model_id: str
    comprehensive_score: float | None
    reason: str
    binding_written: bool = False


# ---------------------------------------------------------------------------
# Model Probe (§17.4)
# ---------------------------------------------------------------------------

class ProbeModelRequest(BaseModel):
    provider_id: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    modality: str = Field(min_length=1)
    request_payload: dict[str, object] = Field(default_factory=dict)
    timeout: float | None = Field(default=None, gt=0.0)


class ModelProbeResultResponse(BaseModel):
    probe_id: str
    provider_id: str
    model_id: str
    modality: str
    succeeded: bool
    latency_ms: float
    request_snapshot: dict[str, object]
    response_snapshot: dict[str, object] | None
    authentication_error: str | None
    schema_parse_error: str | None
    error: str | None


# ---------------------------------------------------------------------------
# Model Governance Stats (§17.7)
# ---------------------------------------------------------------------------

class ModelStatsResponse(BaseModel):
    model_id: str
    provider_id: str
    total_calls: int
    success_calls: int
    failed_calls: int
    success_rate: float
    failure_rate: float
    avg_latency_ms: float
    total_cost: float
    avg_cost: float


class ScorecardWeightsInput(BaseModel):
    quality: float = 1.0
    stability: float = 1.0
    cost: float = 0.0
    latency: float = 0.0


class ModelScorecardResponse(BaseModel):
    model_id: str
    provider_id: str
    quality_score: float
    comprehensive_score: float
    stats: ModelStatsResponse


class ModelComparisonRowResponse(BaseModel):
    model_id: str
    provider_id: str
    sample_outputs: list[dict[str, object]]
    stats: ModelStatsResponse


class SelectDefaultModelRequest(BaseModel):
    cost_budget: float | None = None
    latency_budget_ms: float | None = None
    min_success_rate: float = 0.0
    min_quality_score: float = 0.0
    quality_scores: dict[str, float] = Field(default_factory=dict)
    weights: ScorecardWeightsInput | None = None


# ---------------------------------------------------------------------------
# Golden Case replay (§17.7)
# ---------------------------------------------------------------------------

class CreateGoldenCaseRequest(BaseModel):
    call_point_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    input_payload: dict[str, object] = Field(default_factory=dict)
    baseline_output: dict[str, object] | None = None
    tags: list[str] = Field(default_factory=list)


class GoldenCaseResponse(BaseModel):
    case_id: str
    call_point_id: str
    name: str
    input_payload: dict[str, object]
    baseline_output: dict[str, object] | None
    tags: list[str]


class ReplayGoldenCasesRequest(BaseModel):
    call_point_id: str = Field(min_length=1)
    mode: str = Field(pattern="^(dry|live)$")
    model_id: str | None = None


class ReplayResultResponse(BaseModel):
    case_id: str
    call_point_id: str
    mode: str
    model_invoked: bool
    output: dict[str, object] | None
    baseline_output: dict[str, object] | None
    invocation_id: str | None
    matches_baseline: bool | None


# ---------------------------------------------------------------------------
# PromptTemplate A/B test (§17.7)
# ---------------------------------------------------------------------------

class PromptVariantInput(BaseModel):
    template_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    body: str = Field(min_length=1)


class ABTestRequest(BaseModel):
    call_point_id: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    variant_a: PromptVariantInput
    variant_b: PromptVariantInput
    inputs: list[dict[str, object]] = Field(min_length=1)


class VariantOutcomeResponse(BaseModel):
    template_id: str
    version: int
    total: int
    success: int
    success_rate: float
    avg_latency_ms: float
    avg_cost: float


class ABTestReportResponse(BaseModel):
    variant_a: VariantOutcomeResponse
    variant_b: VariantOutcomeResponse
    winner_template_id: str | None
    winner_version: int | None


# ---------------------------------------------------------------------------
# Image Knowledge (§18.1)
# ---------------------------------------------------------------------------

class IngestImageRequest(BaseModel):
    title: str = Field(min_length=1)
    image_type: str = Field(pattern="^(png|jpeg|webp)$")
    uri: str = Field(min_length=1)
    content_base64: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    run_ocr: bool = True
    width: int | None = None
    height: int | None = None


class ImageAssetResponse(BaseModel):
    id: str
    title: str
    image_type: str
    uri: str
    status: str
    ocr_text: str
    tags: list[str]
    has_embedding: bool


class ImageSearchRequest(BaseModel):
    content_base64: str = Field(min_length=1)
    ocr_text: str = ""
    top_k: int = Field(default=5, ge=1)
    required_tags: list[str] = Field(default_factory=list)
    approved_only: bool = True
    exclude_failure_cases: bool = True


class ImageCitationResponse(BaseModel):
    asset_id: str
    uri: str
    title: str
    score: float


class RecordFailureImageRequest(BaseModel):
    asset_id: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    stage_run_id: str | None = None
    shot_id: str | None = None
    tags: list[str] = Field(default_factory=list)


class FailureCaseImageResponse(BaseModel):
    id: str
    asset_id: str
    reason: str
    stage_run_id: str | None
    shot_id: str | None
    tags: list[str]


class ReferenceImageRequest(BaseModel):
    shot_id: str = Field(min_length=1)
    content_base64: str = Field(min_length=1)
    ocr_text: str = ""
    top_k: int = Field(default=3, ge=1)
    required_tags: list[str] = Field(default_factory=list)
    exclude_failure_cases: bool = True


class ReferenceImageContextResponse(BaseModel):
    stage_name: str
    shot_id: str
    references: list[ImageCitationResponse]


# ---------------------------------------------------------------------------
# Video Knowledge (§18.2)
# ---------------------------------------------------------------------------

class IngestVideoRequest(BaseModel):
    title: str = Field(min_length=1)
    video_type: str = Field(pattern="^(mp4|mov|webm)$")
    uri: str = Field(min_length=1)
    content_base64: str = Field(min_length=1)
    duration_ms: int = Field(gt=0)
    frame_interval_ms: int = Field(default=1000, gt=0)
    tags: list[str] = Field(default_factory=list)


class VideoSegmentResponse(BaseModel):
    id: str
    index: int
    start_ms: int
    end_ms: int
    subtitle: str
    frame_count: int
    has_embedding: bool


class VideoAssetResponse(BaseModel):
    id: str
    title: str
    video_type: str
    uri: str
    duration_ms: int
    status: str
    tags: list[str]
    segments: list[VideoSegmentResponse]


class VideoSegmentSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1)
    required_tags: list[str] = Field(default_factory=list)
    approved_only: bool = True


class VideoCitationResponse(BaseModel):
    asset_id: str
    segment_id: str
    uri: str
    start_ms: int
    end_ms: int
    subtitle: str
    score: float


class ReferenceVideoRequest(BaseModel):
    stage_name: str = Field(min_length=1)
    query: str = Field(min_length=1)
    top_k: int = Field(default=3, ge=1)
    required_tags: list[str] = Field(default_factory=list)


class ReferenceVideoContextResponse(BaseModel):
    stage_name: str
    query: str
    references: list[VideoCitationResponse]


# ---------------------------------------------------------------------------
# Composition / Audio (§19)
# ---------------------------------------------------------------------------

class DialogueLineInput(BaseModel):
    shot_id: str = Field(min_length=1)
    character: str = Field(min_length=1)
    text: str = Field(min_length=1)
    emotion: str = ""


class ComposeRequest(BaseModel):
    episode_id: str = Field(min_length=1)
    storyboard_id: str = Field(min_length=1)
    dialogue: list[DialogueLineInput] = Field(min_length=1)
    simulate_failure: bool = False
    job_id: str | None = None


class FinalVideoResponse(BaseModel):
    id: str
    episode_id: str
    version: int
    artifact_id: str
    duration_sec: float


class FinalReviewRequest(BaseModel):
    reviewer_id: str = Field(min_length=1)
    decision: str = Field(pattern="^(approved|rejected)$")
    comment: str = ""


class FinalReviewResponse(BaseModel):
    id: str
    final_video_id: str
    reviewer_id: str
    decision: str
    comment: str


class EpisodeFinalVideosResponse(BaseModel):
    """按剧集聚合的成片列表（含各成片的终审记录），供成片终审页。"""

    episode_id: str
    final_videos: list[FinalVideoResponse] = []
    reviews: list[FinalReviewResponse] = []


class PublishPackageRequest(BaseModel):
    final_video_id: str = Field(min_length=1)
    platform: str = Field(min_length=1)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    bitrate_kbps: int = Field(gt=0)
    container: str = "mp4"
    max_duration_sec: int | None = None


class PublishPackageResponse(BaseModel):
    id: str
    final_video_id: str
    platform: str
    width: int
    height: int
    bitrate_kbps: int
    container: str
    max_duration_sec: int | None = None


class ShotVideoResultResponse(BaseModel):
    """单镜视频生成结果项。"""

    shot_id: str
    succeeded: bool
    skipped: bool
    video_artifact_id: str | None = None
    error_message: str | None = None


class GenerateVideosResponse(BaseModel):
    """分镜逐镜头批量视频生成的汇总结果。"""

    episode_id: str
    storyboard_id: str
    shot_count: int
    generated_count: int
    skipped_count: int
    failed_count: int
    results: list[ShotVideoResultResponse] = []


class ShotImageResultResponse(BaseModel):
    """单镜出图结果项（含质量门禁判定）。"""

    shot_id: str
    succeeded: bool
    skipped: bool
    image_artifact_id: str | None = None
    error_message: str | None = None
    gate_passed: bool | None = None
    failure_case_id: str | None = None


class GenerateImagesResponse(BaseModel):
    """分镜逐镜头批量出图 + 质量门禁的汇总结果。"""

    episode_id: str
    storyboard_id: str
    shot_count: int
    generated_count: int
    skipped_count: int
    failed_count: int
    gate_failed_count: int
    results: list[ShotImageResultResponse] = []


class ComposeLogEntryResponse(BaseModel):
    """合成链路一条步骤日志，供合成页按时间线展示假合成的每一步。"""

    step: str
    title: str
    detail: str
    status: str = "ok"
    artifact_ids: list[str] = []


class ComposeArtifactResponse(BaseModel):
    """过程资产展示模型：含合成归属（任务/步骤/镜头/版本），供资产面板与小说聚合页渲染。"""

    id: str
    artifact_type: str
    status: str
    uri: str
    novel_id: str | None = None
    compose_job_id: str | None = None
    compose_step: str | None = None
    shot_id: str | None = None
    revision: int = 1
    created_at: str | None = None
    # -- 媒体元数据与播放线索（真实产物才有；留空资产为 None/false）。
    content_type: str | None = None
    duration_sec: float | None = None
    byte_size: int | None = None
    playable: bool = False
    content_url: str | None = None


class ComposeArtifactDetailResponse(ComposeArtifactResponse):
    """单条过程资产详情：在展示模型基础上附可编辑载荷（P1+ 编辑/重跑用）。"""

    editable_payload: dict | None = None


class ComposeJobDetailResponse(BaseModel):
    """合成任务详情：状态、成片、步骤日志与中间资产列表，供刷新后回放与资产聚合。"""

    job_id: str
    episode_id: str
    novel_id: str | None = None
    status: str
    attempts: int
    error_message: str | None = None
    final_video: FinalVideoResponse | None = None
    intermediate_artifact_ids: list[str] = []
    logs: list[ComposeLogEntryResponse] = []
    artifacts: list[ComposeArtifactResponse] = []


class NovelComposeArtifactsResponse(BaseModel):
    """某小说下的全部合成任务与过程资产聚合，供小说详情页「成片与过程资产」Tab 展示。"""

    novel_id: str
    jobs: list[ComposeJobDetailResponse] = []
    final_videos: list[FinalVideoResponse] = []


class ProjectEpisodeComposeArtifacts(BaseModel):
    """项目级聚合的剧集分组：剧集元数据 + 其名下全部合成任务（含过程资产/成片）。"""

    episode_id: str
    episode_number: int | None = None
    title: str | None = None
    jobs: list[ComposeJobDetailResponse] = []


class ProjectComposeArtifactsResponse(BaseModel):
    """某项目下按剧集分组的全部合成任务与过程资产，供项目详情页「成片与过程资产」Tab。"""

    project_id: str
    novel_id: str | None = None
    episodes: list[ProjectEpisodeComposeArtifacts] = []


class ComposeResponse(BaseModel):
    job_id: str
    status: str
    attempts: int
    intermediate_artifact_ids: list[str]
    error_message: str | None
    final_video: FinalVideoResponse | None
    subtitle_artifact_id: str | None
    logs: list[ComposeLogEntryResponse] = []


class ShotPreviewResponse(BaseModel):
    """单个镜头的展示信息（含自动组装的台词），供合成页预览。"""

    shot_id: str
    shot_index: int
    shot_size: str
    duration_sec: float
    description: str
    character: str = ""
    dialogue: str = ""
    emotion: str = ""


class StoryboardComposePreviewResponse(BaseModel):
    """某次运行可批量合成的分镜预览：分镜 id、镜头列表与总时长。"""

    episode_id: str
    storyboard_id: str
    shot_count: int
    total_duration_sec: float
    shots: list[ShotPreviewResponse]


# ---------------------------------------------------------------------------
# Character / Scene / Shot 只读列表（后台资源管理，按项目区分）
# ---------------------------------------------------------------------------

class CharacterResponse(BaseModel):
    """角色只读展示：档案与视觉/声音身份的完备度摘要，供后台按项目列举。"""

    id: str
    project_id: str
    name: str
    role: str
    visual_identity_status: str
    has_profile: bool
    has_visual_bible: bool
    has_voice_profile: bool
    reference_asset_count: int
    costume_count: int


class SceneResponse(BaseModel):
    """场次只读展示：从分镜聚合派生，携带所属项目/剧集与出场角色。"""

    id: str
    project_id: str
    episode_id: str
    storyboard_id: str
    index: int
    location: str
    time_of_day: str
    characters: list[str]
    dramatic_goal: str


class ShotResponse(BaseModel):
    """镜头只读展示：从分镜聚合派生，携带所属项目/剧集与产物/锁定状态。"""

    id: str
    project_id: str
    episode_id: str
    storyboard_id: str
    scene_id: str
    shot_index: int
    duration_sec: float
    shot_size: str
    dramatic_purpose: str
    location: str
    character_ids: list[str]
    has_image: bool
    has_video: bool
    locked: bool


# ---------------------------------------------------------------------------
# Access / Provenance / Audit (§20)
# ---------------------------------------------------------------------------

class CreateUserRequest(BaseModel):
    name: str = Field(min_length=1)
    roles: list[str] = Field(min_length=1)


class UserResponse(BaseModel):
    id: str
    name: str
    roles: list[str]
    permissions: list[str]


class ProvenanceInput(BaseModel):
    visibility: str = Field(default="internal", pattern="^(public|internal|private)$")
    license_type: str = Field(
        default="unknown",
        pattern="^(original|licensed_commercial|reference_only|unknown)$",
    )
    copyright_owner: str = ""
    allowed_usage: str = Field(default="reference_only", pattern="^(production|reference_only)$")
    redaction_status: str = Field(
        default="not_required", pattern="^(not_required|pending|redacted)$"
    )
    sensitive_level: str = Field(default="public", pattern="^(public|restricted|confidential)$")


class ReadKnowledgeRequest(BaseModel):
    user_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    provenance: ProvenanceInput


class AdmitProductionRequest(BaseModel):
    user_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    provenance: ProvenanceInput


class GovernedActionRequest(BaseModel):
    user_id: str = Field(min_length=1)
    target_type: str = Field(min_length=1)
    target_id: str = Field(min_length=1)
    comment: str = ""


class AuditLogResponse(BaseModel):
    id: str
    actor_id: str
    action: str
    target_type: str
    target_id: str
    succeeded: bool
    detail: str


# ---------------------------------------------------------------------------
# Agent ChangeSet (§24 / §30)
# ---------------------------------------------------------------------------

class ChangeOperationInput(BaseModel):
    op_type: str = Field(
        pattern="^(add_scene|add_shot|update_shot_prompt|attach_artifact|"
        "update_character_profile|update_visual_bible|lock_artifact|mark_for_rerun)$"
    )
    payload: dict = Field(default_factory=dict)


class ProposeChangeSetRequest(BaseModel):
    target_aggregate_type: str = Field(min_length=1)
    target_aggregate_id: str = Field(min_length=1)
    operations: list[ChangeOperationInput] = Field(min_length=1)
    reason: str = ""
    generated_by_agent_policy: str = ""
    source_stage_run_id: str | None = None


class ReviewChangeSetRequest(BaseModel):
    reviewer_id: str = Field(min_length=1)
    comment: str = ""


class ChangeSetResponse(BaseModel):
    id: str
    target_aggregate_type: str
    target_aggregate_id: str
    operations: list[ChangeOperationInput]
    reason: str
    requires_approval: bool
    status: str
    reviewer_id: str | None
    review_comment: str


# ---------------------------------------------------------------------------
# Configuration Context（设置中心）
# ---------------------------------------------------------------------------

class SecretViewResponse(BaseModel):
    is_set: bool
    masked: str


class ConfigFieldResponse(BaseModel):
    key: str
    category: str
    value_type: str
    label: str
    description: str
    value: object | None = None
    secret: SecretViewResponse | None = None
    editable: bool
    requires_restart: bool


class ConfigCategoryResponse(BaseModel):
    category: str
    fields: list[ConfigFieldResponse]


class RuntimeConfigResponse(BaseModel):
    categories: list[ConfigCategoryResponse]


# ---------------------------------------------------------------------------
# Model Test Center（真实模型测试中心）
# ---------------------------------------------------------------------------

class ModelTestParamOption(BaseModel):
    """差异化参数的可选项（下拉用）。"""

    value: str
    label: str


class ModelTestParamField(BaseModel):
    """模型测试的差异化参数字段元数据，供前端动态渲染表单。"""

    key: str
    label: str
    type: str  # text | number | select
    default: object | None = None
    options: list[ModelTestParamOption] = Field(default_factory=list)
    min: float | None = None
    max: float | None = None
    help: str = ""


class ModelTestItemResponse(BaseModel):
    id: str
    category: str
    provider_id: str
    provider_label: str
    model_label: str
    model_id: str | None = None
    supported: bool
    configured: bool
    ready: bool
    missing_requirements: list[str] = Field(default_factory=list)
    notes: str = ""
    # 是否支持自定义 prompt / 参考图（图生图·图生视频）。
    supports_prompt: bool = True
    supports_reference_image: bool = False
    default_prompt: str = ""
    # 差异化参数元数据：前端据此渲染该模型特有的参数表单。
    param_schema: list[ModelTestParamField] = Field(default_factory=list)
    # 预设测试案例：前端一键填充 prompt（图片类主推修仙/仙侠主题）。
    prompt_presets: list[str] = Field(default_factory=list)
    # 可选模型目录：同供应商下可切换的具体 model_id（value=model_id，label=展示名）。
    model_options: list[ModelTestParamOption] = Field(default_factory=list)


class ModelTestCategoryResponse(BaseModel):
    category: str
    label: str
    items: list[ModelTestItemResponse]


class ModelTestCatalogResponse(BaseModel):
    categories: list[ModelTestCategoryResponse]


class ModelTestRunRequest(BaseModel):
    """模型测试执行入参：均可选，缺省回退各模型默认（向后兼容）。"""

    prompt: str | None = None
    # 参考图（base64，可含 data: 前缀），仅支持图生图/图生视频的模型使用。
    reference_image_base64: str | None = None
    # 差异化参数（size / n / duration / voice 等），透传到各网关 payload。
    params: dict[str, object] = Field(default_factory=dict)
    # 可选覆盖模型：用户在模型目录中选定的 model_id，缺省回退 item 默认。
    model_id: str | None = None


class GeneratePromptRequest(BaseModel):
    """AI 生成 prompt 入参：意图 + 品类 + 候选数（均可选）。"""

    intent: str = ""
    # 品类：image / video / tts，决定扩写风格。缺省 image。
    category: str = "image"
    count: int = 3
    # 可选指定文本供应商/模型，缺省回退默认文本供应商。
    provider_id: str | None = None
    model_id: str | None = None


class GeneratePromptResponse(BaseModel):
    suggestions: list[str] = Field(default_factory=list)


class ModelTestRunResponse(BaseModel):
    item_id: str
    category: str
    provider_id: str
    succeeded: bool
    latency_ms: float | None = None
    summary: str
    response_snapshot: dict[str, object] = Field(default_factory=dict)
    error: str | None = None


class ModelTestHistoryEntryResponse(BaseModel):
    """单条历史测试记录：留存本次测试的入参与结果，供回看。"""

    id: str
    item_id: str
    category: str
    provider_id: str
    prompt: str = ""
    params: dict[str, object] = Field(default_factory=dict)
    has_reference_image: bool = False
    succeeded: bool
    latency_ms: float | None = None
    summary: str = ""
    response_snapshot: dict[str, object] = Field(default_factory=dict)
    error: str | None = None
    created_at: str


# ---------------------------------------------------------------------------
# PromptTemplate 管理（漫剧各阶段扩写模板：入库 + 可修改，修改产出 version+1）
# ---------------------------------------------------------------------------

class PromptTemplateResponse(BaseModel):
    """提示词模板展示：body 与风格/正负面预设可读，变量供前端提示。"""

    id: str
    template_id: str
    version: int
    kind: str
    body: str
    variables: list[str]
    style_preset: str
    positive_prefix: str
    negative_preset: str
    enabled: bool


class UpdatePromptTemplateRequest(BaseModel):
    """修改模板：以现有最新版为基线产出 version+1 新版落库（不覆盖历史版本）。

    留空字段沿用基线值，仅提交需变更的字段即可。
    """

    body: str | None = None
    style_preset: str | None = None
    positive_prefix: str | None = None
    negative_preset: str | None = None
    enabled: bool | None = None


# ---------------------------------------------------------------------------
# EpisodeScript（单集剧本：小说→剧本，list / create / from-novel）
# ---------------------------------------------------------------------------

class DialogueLineIO(BaseModel):
    character: str = ""
    text: str = Field(min_length=1)
    emotion: str = ""


class BeatIO(BaseModel):
    """剧本节拍输入/输出：index 由后端按顺序赋值，创建时可不填。"""

    index: int = 0
    summary: str = Field(min_length=1)
    emotion_in: str = ""
    emotion_out: str = ""
    dialogue_lines: list[DialogueLineIO] = Field(default_factory=list)


class StructureBeatIO(BaseModel):
    index: int = Field(ge=1)
    name: str = Field(min_length=1)
    purpose: str = ""
    emotion: str = ""


class CreativeIntentIO(BaseModel):
    genre: str = Field(min_length=1)
    selling_points: list[str] = Field(min_length=1)
    target_audience: str = ""
    tone: str = ""
    platform: str = ""


class DramaticStructureIO(BaseModel):
    hook: str = ""
    beats: list[StructureBeatIO] = Field(min_length=1)


class EpisodeScriptResponse(BaseModel):
    """单集剧本展示：创意意图 + 戏剧结构 + 节拍与台词 + 状态。"""

    id: str
    episode_id: str
    status: str
    creative_intent: CreativeIntentIO
    structure: DramaticStructureIO
    beats: list[BeatIO]


class CreateEpisodeScriptRequest(BaseModel):
    """手工创建剧本：直接给定意图、结构与节拍（供人工录入或前端编辑保存）。"""

    creative_intent: CreativeIntentIO
    structure: DramaticStructureIO
    beats: list[BeatIO] = Field(default_factory=list)


class GenerateScriptFromNovelRequest(BaseModel):
    """从小说章节实时调 LLM 生成单集剧本（意图/结构/节拍/台词一次产出）。

    provider_id / model_id 缺省回退默认文本供应商与其默认模型。
    """

    provider_id: str = ""
    model_id: str = ""
