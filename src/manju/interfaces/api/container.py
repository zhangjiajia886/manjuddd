"""API 组合根（Container）——装配应用服务与依赖。

把 interfaces 层与具体实现解耦：默认用内存 UnitOfWork、内存幂等存储与
WorkflowRunFactory 装配工作流启动用例，并维护一个 WorkflowTemplate 注册表
供 POST /workflow-runs 按 template_id 查找模板。

通过 FastAPI 依赖注入暴露单例 Container；测试可注入自定义 Container。
"""
from dataclasses import dataclass, field
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from manju.application.composition.media_gateway import MediaGateway
    from manju.application.composition.media_store import MediaStore
    from manju.application.configuration.config_service import ConfigService
    from manju.domain.character import Character
from manju.application.configuration.model_test_service import ModelTestService

from manju.application.access.access_governance_service import (
    AccessGovernanceService,
    InMemoryAuditLogSink,
)
from manju.application.agent_orchestration.change_set_service import (
    ChangeSetService,
    RecordingChangeApplier,
)
from manju.application.composition.composition_service import CompositionService
from manju.application.concurrency import InMemoryIdempotencyStore
from manju.application.knowledge.ingestion_ports import (
    FakeTextEmbedder,
    FakeTextExtractor,
    ParagraphChunker,
    TextEmbedder,
)
from manju.application.knowledge.ingestion_service import KnowledgeIngestionService
from manju.application.knowledge.image_ports import FakeImageEmbedder, FakeOCR
from manju.application.knowledge.image_service import (
    ImageIngestionService,
    ImageRetrievalService,
)
from manju.application.knowledge.video_ports import (
    FakeFrameExtractor,
    FakeSubtitleRecognizer,
    FakeVideoSegmentEmbedder,
)
from manju.application.knowledge.video_service import (
    VideoIngestionService,
    VideoRetrievalService,
)
from manju.application.knowledge.reference_image_service import ReferenceImageInjector
from manju.application.knowledge.reference_video_service import ReferenceVideoInjector
from manju.application.knowledge.retrieval_service import KnowledgeRetrievalService
from manju.application.model_governance.ab_test_service import PromptTemplateABTestService
from manju.application.model_governance.fake_gateways import (
    FakeImageGateway,
    FakeLLMGateway,
    FakeVideoGateway,
)
from manju.application.model_governance.governance_service import ModelGovernanceService
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.model_governance.probe_service import ModelProbeService
from manju.application.model_governance.replay_service import GoldenCaseReplayService
from manju.application.model_governance.trial_service import (
    ModelTrialService,
    ResolvedModel,
)
from manju.application.novel.analysis_ports import FakeNovelAnalyzer
from manju.application.novel.analysis_job_manager import AnalysisJobManager
from manju.application.novel.episode_plan_generator import EpisodePlanGenerator
from manju.application.novel.episode_plan_job_manager import EpisodePlanJobManager
from manju.application.novel.knowledge_index_job_manager import (
    NovelKnowledgeIndexJobManager,
)
from manju.application.novel.upload_job_manager import NovelUploadJobManager
from manju.application.novel.analysis_service import (
    InMemoryNovelAnalysisRepository,
    NovelAnalysisService,
)
from manju.application.novel.llm_analyzer import LLMNovelAnalyzer
from manju.application.novel.novel_knowledge_service import NovelKnowledgeService
from manju.application.novel.novel_qa_service import NovelKnowledgeQAService
from manju.application.progress_events import ProgressEventBroker, ProgressEventType
from manju.application.quality_gate_service import QualityGateService
from manju.application.shot_image_service import ShotImageService
from manju.application.shot_video_service import ShotVideoService
from manju.application.stage_executor import FakeStageExecutor, StageExecutorRegistry
from manju.application.workflow.real_stage_executors import (
    EpisodeContext,
    EpisodeScriptLLMStageExecutor,
    IntentLLMStageExecutor,
    ParsedShot,
    StructureLLMStageExecutor,
    StoryboardLLMStageExecutor,
)
from manju.application.task_queue import QueueRegistry
from manju.application.workflow_engine import WorkflowEngine
from manju.application.workflow_run_factory import WorkflowRunFactory
from manju.application.workflow_start_service import WorkflowStartService
from manju.domain.image_knowledge import FailureCaseImage, ImageAsset
from manju.domain.video_knowledge import VideoAsset
from manju.domain.composition import ComposeJob, FinalVideo
from manju.domain.access import User
from manju.domain.change_set import ProposedChangeSet
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.decision import ModelSelectionDecision
from manju.domain.model_governance.golden_case import GoldenCase
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.trial import ModelProbeResult, ModelTrialSession
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.quality import QualityReview
from manju.domain.workflow import WorkflowStage, WorkflowTemplate
from manju.infrastructure.in_memory import InMemoryUnitOfWork
from manju.infrastructure.in_memory_model_governance import (
    InMemoryModelBindingRepository,
    InMemoryModelCallPointRepository,
    InMemoryModelCapabilityRepository,
    InMemoryModelProviderRepository,
)
from manju.infrastructure.in_memory_composition import (
    InMemoryFinalReviewStore,
    InMemoryFinalVideoStore,
    InMemoryPublishPackageStore,
)
from manju.infrastructure.in_memory_storyboard import InMemoryStoryboardRepository
from manju.infrastructure.llm_provider_factory import LLMProviderFactory
from manju.infrastructure.vector_index_adapter import InMemoryVectorIndex


logger = logging.getLogger("manju.workflow")


@dataclass
class Container:
    """应用组合根：持有 UoW、幂等存储、工厂、模板注册表与各应用服务。"""

    uow: InMemoryUnitOfWork = field(default_factory=InMemoryUnitOfWork)
    idempotency_store: InMemoryIdempotencyStore = field(default_factory=InMemoryIdempotencyStore)
    factory: WorkflowRunFactory = field(default_factory=WorkflowRunFactory)
    templates: dict[str, WorkflowTemplate] = field(default_factory=dict)
    vector_index: InMemoryVectorIndex = field(default_factory=InMemoryVectorIndex)
    embedder: FakeTextEmbedder = field(default_factory=FakeTextEmbedder)
    quality_reviews: dict[str, QualityReview] = field(default_factory=dict)
    progress_broker: ProgressEventBroker = field(default_factory=ProgressEventBroker)
    stage_executors: StageExecutorRegistry = field(default_factory=StageExecutorRegistry)
    queues: QueueRegistry = field(default_factory=QueueRegistry)
    _media_store: "MediaStore | None" = field(default=None, repr=False)
    model_providers: InMemoryModelProviderRepository = field(
        default_factory=InMemoryModelProviderRepository
    )
    model_capabilities: InMemoryModelCapabilityRepository = field(
        default_factory=InMemoryModelCapabilityRepository
    )
    model_call_points: InMemoryModelCallPointRepository = field(
        default_factory=InMemoryModelCallPointRepository
    )
    model_bindings: InMemoryModelBindingRepository = field(
        default_factory=InMemoryModelBindingRepository
    )
    storyboards: InMemoryStoryboardRepository = field(
        default_factory=InMemoryStoryboardRepository
    )
    image_invocation_service: ModelInvocationService = field(
        default_factory=ModelInvocationService
    )
    video_invocation_service: ModelInvocationService = field(
        default_factory=ModelInvocationService
    )
    trial_invocation_service: ModelInvocationService = field(
        default_factory=ModelInvocationService
    )
    trial_sessions: dict[str, "ModelTrialSession"] = field(default_factory=dict)
    selection_decisions: dict[str, "ModelSelectionDecision"] = field(default_factory=dict)
    probe_results: dict[str, "ModelProbeResult"] = field(default_factory=dict)
    golden_cases: dict[str, "GoldenCase"] = field(default_factory=dict)
    image_assets: dict[str, "ImageAsset"] = field(default_factory=dict)
    failure_case_images: dict[str, "FailureCaseImage"] = field(default_factory=dict)
    image_embedder: FakeImageEmbedder = field(default_factory=FakeImageEmbedder)
    video_assets: dict[str, "VideoAsset"] = field(default_factory=dict)
    video_embedder: FakeVideoSegmentEmbedder = field(default_factory=FakeVideoSegmentEmbedder)
    compose_jobs: dict[str, "ComposeJob"] = field(default_factory=dict)
    final_videos: "InMemoryFinalVideoStore" = field(
        default_factory=InMemoryFinalVideoStore
    )
    final_reviews: "InMemoryFinalReviewStore" = field(
        default_factory=InMemoryFinalReviewStore
    )
    publish_packages: "InMemoryPublishPackageStore" = field(
        default_factory=InMemoryPublishPackageStore
    )
    # 分镜阶段为每个镜头解析出的台词，键为 shot_id，供批量合成时自动组装台词。
    shot_dialogues: dict[str, tuple[str, str, str]] = field(default_factory=dict)
    users: dict[str, "User"] = field(default_factory=dict)
    audit_sink: InMemoryAuditLogSink = field(default_factory=InMemoryAuditLogSink)
    change_sets: dict[str, "ProposedChangeSet"] = field(default_factory=dict)
    change_applier: RecordingChangeApplier = field(default_factory=RecordingChangeApplier)
    novel_analyses: InMemoryNovelAnalysisRepository = field(
        default_factory=InMemoryNovelAnalysisRepository
    )
    novel_analyzer: FakeNovelAnalyzer = field(default_factory=FakeNovelAnalyzer)
    novel_vector_index: InMemoryVectorIndex = field(default_factory=InMemoryVectorIndex)
    novel_embedder: FakeTextEmbedder = field(default_factory=FakeTextEmbedder)
    _novel_embedder_resolved: "TextEmbedder | None" = field(default=None, repr=False)
    _analysis_job_manager: "AnalysisJobManager | None" = field(default=None, repr=False)
    _upload_job_manager: "NovelUploadJobManager | None" = field(default=None, repr=False)
    _index_job_manager: "NovelKnowledgeIndexJobManager | None" = field(
        default=None, repr=False
    )
    _episode_plan_job_manager: "EpisodePlanJobManager | None" = field(
        default=None, repr=False
    )

    def register_template(self, template: WorkflowTemplate) -> None:
        self.templates[template.template_id] = template

    def get_template(self, template_id: str) -> WorkflowTemplate | None:
        return self.templates.get(template_id)

    @property
    def novel_analysis_service(self) -> NovelAnalysisService:
        """装配小说分析服务（本期用 FakeNovelAnalyzer，贴合漫剧改编+市场视角）。

        始终注入 novel 仓储：持久化模式下分析状态变更需显式写回落库；内存模式下
        写回为同对象幂等操作，行为不变。
        """
        return NovelAnalysisService(
            analyzer=self.novel_analyzer,
            repository=self.novel_analyses,
            novel_repository=self.uow.novels,
        )

    @property
    def resolved_novel_embedder(self) -> "TextEmbedder":
        """解析小说知识库使用的向量化器（单例缓存）。

        配置了百炼凭证时优先用真实 text-embedding（语义检索质量高），
        否则回退离线 FakeTextEmbedder（中文 bigram 分词，零成本可用）。
        缓存到 ``_novel_embedder_resolved``，保证索引与检索使用同一向量空间。
        """
        if self._novel_embedder_resolved is None:
            real = self.llm_provider_factory.build_text_embedder()
            self._novel_embedder_resolved = real or self.novel_embedder
        return self._novel_embedder_resolved

    @property
    def novel_knowledge_service(self) -> NovelKnowledgeService:
        """装配小说知识库服务：独立向量索引实例，与 C 域漫剧知识库隔离。"""
        return NovelKnowledgeService(
            vector_index=self.novel_vector_index,
            embedder=self.resolved_novel_embedder,
        )

    @property
    def novel_knowledge_qa_service(self) -> NovelKnowledgeQAService:
        """装配小说知识库 RAG 流式问答服务。"""
        return NovelKnowledgeQAService(knowledge_service=self.novel_knowledge_service)

    @property
    def llm_provider_factory(self) -> LLMProviderFactory:
        """装配 LLM 供应商工厂（从 Settings 读取已配置的文本供应商）。"""
        from manju.bootstrap.settings import get_settings

        return LLMProviderFactory(get_settings())

    @property
    def config_service(self) -> "ConfigService":
        """装配设置中心读模型服务（从 Settings 组装脱敏后的运行时配置）。"""
        from manju.application.configuration.config_service import ConfigService
        from manju.bootstrap.settings import get_settings
        from manju.infrastructure.configuration_store import DotenvConfigStore

        return ConfigService(store=DotenvConfigStore(), settings_provider=get_settings)

    def build_novel_analyzer(
        self, provider_id: str, model_id: str | None = None
    ) -> LLMNovelAnalyzer:
        """按选定供应商/模型构造真实 LLM 小说分析器。

        未配置或不支持的供应商抛出 ValueError，由接口层转 4xx。
        """
        factory = self.llm_provider_factory
        gateway = factory.build_gateway(provider_id)
        resolved_model = factory.resolve_model(provider_id, model_id)
        return LLMNovelAnalyzer(
            gateway=gateway,
            provider_id=provider_id,
            model_id=resolved_model,
        )

    def build_episode_plan_generator(
        self, provider_id: str, model_id: str | None = None
    ) -> EpisodePlanGenerator:
        """按选定供应商/模型构造真实 LLM 分集生成器（按目标集数生成分集方案）。

        未配置或不支持的供应商抛出 ValueError，由接口层转 4xx。
        """
        factory = self.llm_provider_factory
        gateway = factory.build_gateway(provider_id)
        resolved_model = factory.resolve_model(provider_id, model_id)
        return EpisodePlanGenerator(
            gateway=gateway,
            provider_id=provider_id,
            model_id=resolved_model,
        )

    def build_script_generator(
        self, provider_id: str, model_id: str | None = None
    ) -> "ScriptGenerator":
        """按选定供应商/模型构造从小说章节生成单集剧本的生成器。

        未配置或不支持的供应商抛出 ValueError，由接口层转 4xx。
        """
        from manju.application.story.script_generator import ScriptGenerator

        factory = self.llm_provider_factory
        gateway = factory.build_gateway(provider_id)
        resolved_model = factory.resolve_model(provider_id, model_id)
        return ScriptGenerator(
            gateway=gateway,
            provider_id=provider_id,
            model_id=resolved_model,
        )

    def build_script_entity_extractor(
        self, provider_id: str, model_id: str | None = None
    ) -> "ScriptEntityExtractor":
        """按选定供应商/模型构造角色/场景 prompt 抽取编排器（注入 UoW 三仓储）。

        未配置或不支持的供应商抛出 ValueError，由接口层转 4xx。
        """
        from manju.application.story.entity_extractor import ScriptEntityExtractor

        factory = self.llm_provider_factory
        gateway = factory.build_gateway(provider_id)
        resolved_model = factory.resolve_model(provider_id, model_id)
        return ScriptEntityExtractor(
            gateway=gateway,
            provider_id=provider_id,
            model_id=resolved_model,
            prompt_templates=self.uow.prompt_templates,
            prompt_assets=self.uow.prompt_assets,
            scene_assets=self.uow.scene_assets,
        )

    def build_prompt_suggestion_generator(
        self, provider_id: str | None = None, model_id: str | None = None
    ) -> "PromptSuggestionGenerator":
        """构造「AI 生成 prompt」组件：缺省供应商回退默认文本供应商。

        未配置任何文本供应商时抛出 ValueError，由接口层转 4xx。
        """
        from manju.application.configuration.prompt_suggestion import (
            PromptSuggestionGenerator,
        )

        factory = self.llm_provider_factory
        if not provider_id:
            default = factory.default_provider()
            if default is None:
                raise ValueError("no llm provider configured")
            provider_id = default.provider_id
        gateway = factory.build_gateway(provider_id)
        resolved_model = factory.resolve_model(provider_id, model_id)
        return PromptSuggestionGenerator(
            gateway=gateway,
            provider_id=provider_id,
            model_id=resolved_model,
        )

    @property
    def analysis_job_manager(self) -> AnalysisJobManager:
        """进程内单例的分析任务管理器（持有后台任务状态）。

        绑定与同步分析相同的仓储，确保后台任务写入的结果可被 /analysis 查询到。
        """
        if self._analysis_job_manager is None:
            self._analysis_job_manager = AnalysisJobManager(self.novel_analysis_service)
        return self._analysis_job_manager

    @property
    def novel_upload_job_manager(self) -> NovelUploadJobManager:
        """进程内单例的上传任务管理器（持有后台上传任务状态）。

        绑定与同步上传相同的 novel 仓储，后台切章+落库的小说可被列表/详情查到。
        """
        if self._upload_job_manager is None:
            self._upload_job_manager = NovelUploadJobManager(self.uow.novels)
        return self._upload_job_manager

    @property
    def novel_index_job_manager(self) -> NovelKnowledgeIndexJobManager:
        """进程内单例的知识库入库任务管理器（持有后台入库任务状态）。

        绑定 novel 仓储以在入库完成后写回小说入库状态；入库使用的知识库服务
        由 ``novel_knowledge_service`` 在后台线程按需构造（共享单例 embedder）。
        """
        if self._index_job_manager is None:
            self._index_job_manager = NovelKnowledgeIndexJobManager(self.uow.novels)
        return self._index_job_manager

    @property
    def episode_plan_job_manager(self) -> EpisodePlanJobManager:
        """进程内单例的分集生成任务管理器（持有后台任务状态）。

        持久化由接口层在 plan_applier 回调里经 UoW 完成，本管理器只管任务状态。
        """
        if self._episode_plan_job_manager is None:
            self._episode_plan_job_manager = EpisodePlanJobManager()
        return self._episode_plan_job_manager

    @property
    def workflow_engine(self) -> WorkflowEngine:
        return WorkflowEngine(self.stage_executors)

    @property
    def shot_image_service(self) -> ShotImageService:
        """装配单镜图片生成服务（Fake 图像网关，仅用于打通链路与本地开发）。"""
        call_point = ModelCallPoint.create(
            call_point_id="image.shot.generate", name="单镜出图", modality=Modality.IMAGE,
        )
        provider = ModelProvider.create(provider_id="fake-image", name="Fake 图像供应商")
        capability = ModelCapability.create(
            model_id="fake-image-v1", provider_id="fake-image", modality=Modality.IMAGE,
            output_types={OutputType.IMAGE},
        )
        binding = ModelBinding.create(call_point, provider, capability, is_default=True)
        return ShotImageService(
            gateway=FakeImageGateway(),
            call_point=call_point,
            binding=binding,
            invocation_service=self.image_invocation_service,
            character_provider=self._lookup_character,
        )

    def _lookup_character(self, character_id: str) -> "Character | None":
        """按 id 解析角色聚合；仅持久化态 UoW 提供 characters 仓储。

        内存态 UoW 无角色仓储时返回 None，一致性注入自然回退到无注入，
        这是两种后端接口差异，而非兜底掩盖错误。
        """
        characters = getattr(self.uow, "characters", None)
        if characters is None:
            return None
        return characters.get(character_id)

    @property
    def shot_video_service(self) -> ShotVideoService:
        """装配单镜视频生成服务（Fake 视频网关，仅用于打通链路与本地开发）。"""
        call_point = ModelCallPoint.create(
            call_point_id="video.shot.generate", name="单镜视频", modality=Modality.VIDEO,
        )
        provider = ModelProvider.create(provider_id="fake-video", name="Fake 视频供应商")
        capability = ModelCapability.create(
            model_id="fake-video-v1", provider_id="fake-video", modality=Modality.VIDEO,
            output_types={OutputType.VIDEO},
        )
        binding = ModelBinding.create(call_point, provider, capability, is_default=True)
        return ShotVideoService(
            gateway=FakeVideoGateway(),
            call_point=call_point,
            binding=binding,
            invocation_service=self.video_invocation_service,
        )

    @property
    def quality_gate_service(self) -> QualityGateService:
        """装配质量门禁服务（本地用确定性 Fake 评分器，接真实评分模型时替换 scorer）。"""
        return QualityGateService()

    @property
    def workflow_start_service(self) -> WorkflowStartService:
        return WorkflowStartService(
            uow=self.uow,
            factory=self.factory,
            idempotency_store=self.idempotency_store,
        )

    @property
    def model_trial_service(self) -> ModelTrialService:
        """装配批量评测服务，使用容器内 provider/capability 仓储解析候选模型。"""
        return ModelTrialService(
            resolver=ContainerModelResolver(self),
            invocation_service=self.trial_invocation_service,
        )

    @property
    def model_probe_service(self) -> ModelProbeService:
        """装配单接口探测服务，按模态选择 Fake 网关（本地/测试用）。"""
        return ModelProbeService(resolver=ContainerProbeResolver())

    @property
    def model_governance_service(self) -> ModelGovernanceService:
        """装配模型治理读模型服务，以全部 ModelInvocation 留痕为统计数据源。"""
        return ModelGovernanceService(source=ContainerInvocationSource(self))

    @property
    def golden_case_replay_service(self) -> GoldenCaseReplayService:
        """装配黄金样本回放服务，live 回放复用 trial 调用留痕路径。"""
        return GoldenCaseReplayService(
            resolver=ContainerModelResolver(self),
            invocation_service=self.trial_invocation_service,
        )

    @property
    def ab_test_service(self) -> PromptTemplateABTestService:
        """装配提示词 A/B 测试服务。"""
        return PromptTemplateABTestService(
            resolver=ContainerModelResolver(self),
            invocation_service=self.trial_invocation_service,
        )

    @property
    def knowledge_ingestion_service(self) -> KnowledgeIngestionService:
        return KnowledgeIngestionService(
            extractor=FakeTextExtractor(),
            chunker=ParagraphChunker(),
            embedder=self.embedder,
            vector_index=self.vector_index,
        )

    @property
    def knowledge_retrieval_service(self) -> KnowledgeRetrievalService:
        return KnowledgeRetrievalService(
            embedder=self.embedder,
            vector_index=self.vector_index,
        )

    @property
    def image_ingestion_service(self) -> ImageIngestionService:
        """装配图片入库服务（Fake OCR + Fake 图像嵌入，本地/测试用）。"""
        return ImageIngestionService(
            ocr=FakeOCR(),
            embedder=self.image_embedder,
            vector_index=self.vector_index,
        )

    @property
    def image_retrieval_service(self) -> ImageRetrievalService:
        """装配以图搜图检索服务。"""
        return ImageRetrievalService(
            embedder=self.image_embedder,
            vector_index=self.vector_index,
        )

    @property
    def reference_image_injector(self) -> ReferenceImageInjector:
        """装配 image_generate 阶段参考图注入服务。"""
        return ReferenceImageInjector(retrieval=self.image_retrieval_service)

    @property
    def video_ingestion_service(self) -> VideoIngestionService:
        """装配视频入库服务（Fake 抽帧 + Fake 字幕 + Fake 片段嵌入，本地/测试用）。"""
        return VideoIngestionService(
            frame_extractor=FakeFrameExtractor(),
            subtitle_recognizer=FakeSubtitleRecognizer(),
            embedder=self.video_embedder,
            vector_index=self.vector_index,
        )

    @property
    def video_retrieval_service(self) -> VideoRetrievalService:
        """装配镜头片段检索服务。"""
        return VideoRetrievalService(
            embedder=self.video_embedder,
            vector_index=self.vector_index,
        )

    @property
    def reference_video_injector(self) -> ReferenceVideoInjector:
        """装配 storyboard/video_generate/compose 阶段视频参考注入服务。"""
        return ReferenceVideoInjector(retrieval=self.video_retrieval_service)

    @property
    def composition_service(self) -> CompositionService:
        """装配合成服务。

        media_backend=real（dev/prod 默认）走真实网关（字幕本地生成 + ffmpeg 合成，
        有凭据时含 TTS）；fake（测试）走 FakeMediaGateway，不落字节、不触外部。
        """
        return CompositionService(
            gateway=self._build_media_gateway(),
            artifact_lookup=lambda artifact_id: self.uow.artifacts.get(artifact_id),
        )

    @property
    def model_test_service(self) -> ModelTestService:
        from manju.bootstrap.settings import get_settings

        # 缓存为容器级单例：服务持有进程内测试历史，若每次新建则历史无法留存。
        service = getattr(self, "_model_test_service", None)
        if service is None:
            service = ModelTestService(settings_provider=get_settings)
            self._model_test_service = service
        return service

    @property
    def media_store(self) -> "MediaStore":
        """进程级本地媒体存储（懒加载缓存）。"""
        from manju.bootstrap.settings import get_settings
        from manju.infrastructure.local_media_store import LocalMediaStore

        if self._media_store is None:
            self._media_store = LocalMediaStore(get_settings().media_storage_dir)
        return self._media_store

    def _build_media_gateway(self) -> "MediaGateway":
        from manju.application.composition.media_gateway import FakeMediaGateway
        from manju.bootstrap.settings import get_settings

        settings = get_settings()
        if settings.media_backend == "fake":
            return FakeMediaGateway()
        from manju.infrastructure.real_media_gateway import RealMediaGateway

        return RealMediaGateway(
            media_store=self.media_store,
            ffmpeg_bin=settings.media_ffmpeg_bin,
        )

    @property
    def access_governance_service(self) -> AccessGovernanceService:
        """装配访问控制 + 生产准入 + 审计服务（共享进程级内存审计池）。"""
        return AccessGovernanceService(audit_sink=self.audit_sink)

    @property
    def change_set_service(self) -> ChangeSetService:
        """装配 Agent 变更集校验/审批/应用服务（共享进程级记录式 Applier）。"""
        return ChangeSetService(applier=self.change_applier)


_container: Container | None = None


class ContainerModelResolver:
    """基于 Container 仓储的候选模型解析器。

    由 model_id 反查能力与供应商，并按模态选择 Fake 网关（本地/测试用）。
    未注册供应商/能力的模型返回 None，由试用服务记为不可路由的失败结果。
    """

    def __init__(self, container: "Container") -> None:
        self._container = container

    def resolve(self, model_id: str) -> ResolvedModel | None:
        capability = self._container.model_capabilities.find_by_model(model_id)
        if capability is None:
            return None
        provider = self._container.model_providers.get(capability.provider_id)
        if provider is None:
            return None
        gateway = (
            FakeImageGateway() if capability.modality == Modality.IMAGE else FakeLLMGateway()
        )
        return ResolvedModel(provider=provider, capability=capability, gateway=gateway)


class ContainerProbeResolver:
    """探测网关解析器：按模态选择 Fake 网关（本地/测试用）。

    探测无需供应商/能力预注册（调试任意 provider+model），仅依据模态选择网关类型。
    """

    def resolve(self, provider_id: str, model_id: str, modality: Modality):
        if modality == Modality.IMAGE:
            return FakeImageGateway()
        return FakeLLMGateway()


class ContainerInvocationSource:
    """治理统计数据源：汇集容器内各 ModelInvocationService 的调用留痕。

    试用与生产调用分别记录在不同 ModelInvocationService 实例中，统计时合并去重后
    按调用点过滤，作为成本/耗时/失败率与综合分排序的输入。
    """

    def __init__(self, container: "Container") -> None:
        self._container = container

    def _all_invocations(self):
        seen: set[str] = set()
        merged = []
        for service in (
            self._container.trial_invocation_service,
            self._container.image_invocation_service,
        ):
            for inv in service.invocations:
                if inv.id in seen:
                    continue
                seen.add(inv.id)
                merged.append(inv)
        return merged

    def list_for_call_point(self, call_point_id: str):
        return [i for i in self._all_invocations() if i.call_point_id == call_point_id]


def _default_template() -> WorkflowTemplate:
    """本地默认工作流模板：标准短剧生产流（intent → structure → episode_script → storyboard）。

    storyboard 阶段为人工审批门，用于演示导演台审批闭环。模板 template_id 与前端
    动态拉取后选择的值一致，避免写死不存在的模板导致创建工作流 404。
    """
    return WorkflowTemplate.create(
        template_id="standard-drama",
        version=1,
        name="标准短剧生产流",
        platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent",
                stage_type="EPISODE_LEVEL",
                executor="IntentStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
            ),
            WorkflowStage(
                stage_name="structure",
                stage_type="EPISODE_LEVEL",
                executor="StructureStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
                depends_on=("intent",),
            ),
            WorkflowStage(
                stage_name="episode_script",
                stage_type="EPISODE_LEVEL",
                executor="EpisodeScriptStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
                depends_on=("structure",),
            ),
            WorkflowStage(
                stage_name="storyboard",
                stage_type="EPISODE_LEVEL",
                executor="StoryboardStageExecutor",
                agent_type="StoryboardDirectorAgent",
                agent_policy_id="storyboard_agent_policy",
                depends_on=("episode_script",),
                approval_policy="manual",
            ),
        ],
    )


def _build_episode_context_provider(container: "Container"):
    """构造按 project_id/episode_id 取本集上下文的回调（供真实阶段执行器取数）。

    取项目与剧集基本信息，并按剧集的取材章节范围拼接小说章节正文片段；
    缺失剧集时回退项目首集信息，保证演示链路不因数据不全而中断。
    """

    def _provider(project_id, episode_id) -> EpisodeContext | None:
        if not project_id:
            return None
        project = container.uow.projects.get(project_id)
        if project is None:
            return None
        episodes = project.episodes or []
        episode = next((e for e in episodes if e.id == episode_id), None)
        if episode is None and episodes:
            episode = episodes[0]

        chapter_text = ""
        if project.novel_id and episode is not None:
            novel = container.uow.novels.get(project.novel_id)
            if novel is not None and novel.chapters:
                rng = episode.source_chapter_range
                if rng:
                    start, end = rng
                    picked = [
                        c for c in novel.chapters if start <= c.chapter_number <= end
                    ]
                else:
                    picked = novel.chapters[:1]
                chapter_text = "\n\n".join(
                    f"第{c.chapter_number}章《{c.title}》\n{c.content}" for c in picked
                )

        return EpisodeContext(
            project_title=project.title,
            genre=project.genre,
            episode_number=episode.episode_number if episode else 1,
            episode_title=episode.title if episode else project.title,
            synopsis=episode.synopsis if episode else project.synopsis,
            chapter_text=chapter_text,
        )

    return _provider


def _build_node_reporter(container: "Container"):
    """构造执行器节点上报回调：把每个执行节点实时发布为 stage.node 进度事件。

    真实 LLM 阶段耗时较长，drive_next 同步跑完才发 stage.progress 会让前端长时间无反馈；
    此回调让「阶段开始 / 上下文就绪 / 调用大模型 / 生成完成」等节点实时推送到 SSE 订阅者。
    """

    def _reporter(
        workflow_run_id: str,
        stage_name: str,
        node: str,
        message: str,
        detail: dict[str, object],
    ) -> None:
        payload: dict[str, object] = {
            "stage_name": stage_name,
            "node": node,
            "message": message,
        }
        payload.update(detail)
        container.progress_broker.publish_event(
            workflow_run_id=workflow_run_id,
            event_type=ProgressEventType.STAGE_NODE,
            payload=payload,
        )

    return _reporter


def _build_storyboard_persister(container: "Container"):
    """构造分镜落库器：把解析出的镜头列表建成 Storyboard 聚合并落库。

    同时把每个镜头的台词（角色/文本/情绪）记入 container.shot_dialogues，
    供「前往合成」时按 shot_id 自动组装台词，无需人工逐镜输入。
    一集只保留最新一版分镜：重跑分镜会新建 Storyboard，前端按 episode 取最新版。
    """
    from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard

    def _persist(episode_id: str, shots: list["ParsedShot"]) -> str:
        storyboard = Storyboard.create(episode_id=episode_id)
        scene = storyboard.add_scene(location="自动分镜", time_of_day="day")
        for parsed in shots:
            try:
                shot_size = ShotSize(parsed.shot_size)
            except ValueError:
                shot_size = ShotSize.MEDIUM
            shot = storyboard.add_shot(
                scene_id=scene.id,
                duration_sec=parsed.duration_sec,
                dramatic_purpose=parsed.description,
                camera_plan=CameraPlan(shot_size=shot_size),
                emotion_in=parsed.emotion,
            )
            if parsed.dialogue:
                container.shot_dialogues[shot.id] = (
                    parsed.character or "旁白",
                    parsed.dialogue,
                    parsed.emotion,
                )
        container.storyboards.add(storyboard)
        # 分镜落库器在工作流任务线程内裸调用（无 with 块），ORM 仓储需显式提交方落库；
        # 内存仓储无 commit 方法，故仅在持久化态调用，保持两种后端一致语义。
        commit = getattr(container.uow, "commit", None)
        if callable(commit) and hasattr(container.uow, "session_registry"):
            container.uow.commit()
        return storyboard.id

    return _persist


def _seed_default_workflow(container: Container) -> None:
    """为进程级默认容器装配可运行的工作流：注册默认模板与各阶段执行器。

    仅用于本地开发/演示，让「创建项目 → 启动工作流 → 推进 → 审批 → 完成」端到端可跑。
    测试通过 set_container 注入自有容器，不经过此 seed，故不影响既有测试。
    storyboard 阶段标记 requires_approval，驱动到此阶段即停下等待人工审批。

    优先装配真实 LLM 执行器（基于本集脚本与小说正文逐阶段生成中文成果）；
    当未配置任何文本大模型供应商时回退 Fake 执行器，保证无密钥环境仍可跑通流程。
    """
    template = _default_template()
    container.register_template(template)

    factory = container.llm_provider_factory
    default_provider = factory.default_provider()
    if default_provider is not None:
        provider_id = default_provider.provider_id
        gateway = factory.build_gateway(provider_id)
        model_id = factory.resolve_model(provider_id, None)
        context_provider = _build_episode_context_provider(container)
        node_reporter = _build_node_reporter(container)
        from manju.bootstrap.settings import get_settings

        shot_count = get_settings().storyboard_shot_count
        text_classes = (
            IntentLLMStageExecutor,
            StructureLLMStageExecutor,
            EpisodeScriptLLMStageExecutor,
        )
        for cls in text_classes:
            container.stage_executors.register(
                cls(
                    gateway=gateway,
                    provider_id=provider_id,
                    model_id=model_id,
                    context_provider=context_provider,
                    node_reporter=node_reporter,
                )
            )
        # 分镜阶段额外注入落库器与镜头数：产出结构化镜头并落库，供审批后批量合成。
        container.stage_executors.register(
            StoryboardLLMStageExecutor(
                gateway=gateway,
                provider_id=provider_id,
                model_id=model_id,
                context_provider=context_provider,
                node_reporter=node_reporter,
                storyboard_persister=_build_storyboard_persister(container),
                shot_count=shot_count,
            )
        )
        logger.info(
            "工作流执行器装配完成 | 模式=真实大模型 provider=%s model=%s 阶段=%s 分镜镜头数=%d",
            provider_id,
            model_id,
            "、".join(
                c.stage_name
                for c in (*text_classes, StoryboardLLMStageExecutor)
            ),
            shot_count,
        )
        return

    for stage in template.stages:
        requires_approval = stage.approval_policy == "manual"
        container.stage_executors.register(
            FakeStageExecutor(stage_name=stage.stage_name, requires_approval=requires_approval)
        )
    logger.warning(
        "工作流执行器装配完成 | 模式=Fake（未配置文本大模型供应商，阶段将秒过且无真实成果）",
    )


def _apply_creative_persistence(container: Container) -> bool:
    """把整条创作域链路统一接入 SQLAlchemy ORM 栈（重启可完整恢复）。

    用单一 ``SQLAlchemyUnitOfWork`` 承载 projects/episodes/workflow_runs/artifacts/
    storyboards/characters/**novels** 等全部创作域聚合；其余容器级 store
    （novel_analyses / novel_vector_index / compose_jobs / final_videos /
    shot_dialogues / storyboards）一并绑定到 **同一 UoW 的线程局部 session**
    （``scoped_session``），保证跨聚合在同一事务边界、且多线程安全。

    后端由 ``creative_persistence_backend`` 决定：mysql 走 Settings 的 MySQL 连接，
    其它值回退本地 SQLite 文件。装配失败（连接/建表异常）时回退内存态并告警，
    保证无库环境仍可启动。返回是否成功接入。
    """
    from manju.bootstrap.settings import get_settings

    settings = get_settings()
    if not settings.creative_persistence_enabled:
        return False

    try:
        from manju.infrastructure.database import (
            Base,
            build_engine,
            build_session_factory,
        )
        from manju.infrastructure.orm_models import Base as _OrmBase  # noqa: F401 触发表注册
        from manju.infrastructure.sqlalchemy_composition_repositories import (
            SQLAlchemyComposeJobStore,
            SQLAlchemyFinalReviewStore,
            SQLAlchemyFinalVideoStore,
            SQLAlchemyPublishPackageStore,
            SQLAlchemyShotDialogueStore,
        )
        from manju.infrastructure.sqlalchemy_novel_repositories import (
            SQLAlchemyNovelAnalysisRepository,
            SQLAlchemyVectorIndex,
        )
        from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork

        if settings.creative_persistence_backend == "mysql":
            database_url = settings.sqlalchemy_database_url
            is_sqlite = False
        else:
            database_url = f"sqlite:///{settings.creative_persistence_sqlite_path}"
            is_sqlite = True

        engine = build_engine(database_url)
        # SQLite 兜底（本地/测试）自动建表，零运维；MySQL 等正式后端交给 alembic 迁移。
        if is_sqlite:
            Base.metadata.create_all(engine)

        uow = SQLAlchemyUnitOfWork(build_session_factory(engine))
        session_registry = uow.session_registry

        container.uow = uow
        # 创作域分镜读写：与 uow 同 session，纳入统一事务边界。
        container.storyboards = uow.storyboards
        # 容器级 store 绑定同一线程局部 session（写操作自动提交，契合裸调用用法）。
        container.novel_analyses = SQLAlchemyNovelAnalysisRepository(session_registry)
        container.novel_vector_index = SQLAlchemyVectorIndex(session_registry)
        container.compose_jobs = SQLAlchemyComposeJobStore(session_registry)
        container.final_videos = SQLAlchemyFinalVideoStore(session_registry)
        container.final_reviews = SQLAlchemyFinalReviewStore(session_registry)
        container.publish_packages = SQLAlchemyPublishPackageStore(session_registry)
        container.shot_dialogues = SQLAlchemyShotDialogueStore(session_registry)
        logger.warning(
            "创作域持久化装配完成 | 后端=%s（projects/episodes/workflow_runs/storyboards/"
            "artifacts/novels/compose 全链路落库，重启可恢复）",
            settings.creative_persistence_backend,
        )
        return True
    except Exception as exc:  # noqa: BLE001 - 装配失败回退内存态，保证可启动
        logger.error(
            "创作域持久化装配失败，回退内存态（重启将丢失创作数据）| 原因=%s",
            exc,
        )
        return False


def _apply_novel_persistence(container: Container) -> None:
    """按配置把小说域三类存储替换为 SQL 持久化实现（重启不丢数据）。

    后端由 ``novel_persistence_backend`` 决定：mysql 用 Settings 的 MySQL 连接，
    其它值回退本地 SQLite 文件。仅替换 novel 仓储、分析报告仓储与小说向量索引；
    其余存储维持内存态。未开启开关时为空操作，测试经 set_container 注入自有容器
    同样不受影响。

    注意：当 ``creative_persistence_enabled`` 开启时，小说域已由
    :func:`_apply_creative_persistence` 统一接管（同一 ORM 栈），本函数会被跳过，
    避免两套引擎对小说表争抢。
    """
    from manju.bootstrap.settings import get_settings

    settings = get_settings()
    if not settings.novel_persistence_enabled:
        return

    from manju.infrastructure.sql_persistence import (
        SqlNovelAnalysisRepository,
        SqlNovelRepository,
        SqlStore,
        SqlVectorIndex,
    )

    if settings.novel_persistence_backend == "mysql":
        database_url = settings.sqlalchemy_database_url
    else:
        database_url = f"sqlite:///{settings.novel_persistence_sqlite_path}"

    store = SqlStore(
        database_url=database_url,
        table_prefix=settings.mysql_table_prefix,
        echo=False,
    )
    container.uow.novels = SqlNovelRepository(store)
    container.novel_analyses = SqlNovelAnalysisRepository(store)
    container.novel_vector_index = SqlVectorIndex(store)


def get_container() -> Container:
    """返回进程级 Container 单例（FastAPI 依赖）。

    首次创建时 seed 默认工作流模板与执行器，保证本地开发链路开箱即用，并按配置
    装配持久化：优先尝试创作域统一持久化（整条链路落库），未开启或装配失败时回退
    到仅小说域 SQLite 持久化（上传/分析/入库重启不丢）。
    """
    global _container
    if _container is None:
        _container = Container()
        _seed_default_workflow(_container)
        # 创作域统一持久化成功时，小说域已被一并接管，跳过旧的小说域单独装配。
        if not _apply_creative_persistence(_container):
            _apply_novel_persistence(_container)
        _seed_prompt_templates(_container)
    return _container


def _seed_prompt_templates(container: Container) -> None:
    """把漫剧各阶段 prompt 模板幂等入库（须在持久化装配之后，确保写入落库仓储）。

    持久化态需显式 commit 落库；内存态无 commit 语义，seed 直接驻留内存仓储。
    seed 失败只记日志、不阻断启动，避免因模板文件问题导致服务不可用。
    """
    from manju.bootstrap.prompt_seed import seed_prompt_templates

    try:
        seeded = seed_prompt_templates(container.uow.prompt_templates)
    except Exception:  # noqa: BLE001 - seed 失败不应阻断服务启动
        logger.exception("prompt 模板 seed 失败")
        return
    if seeded and hasattr(container.uow, "session_registry"):
        commit = getattr(container.uow, "commit", None)
        if callable(commit):
            container.uow.commit()


def set_container(container: Container) -> None:
    """替换 Container（测试用）。"""
    global _container
    _container = container


def reset_container() -> None:
    """重置 Container（测试用），下次 get_container 会重建。"""
    global _container
    _container = None
