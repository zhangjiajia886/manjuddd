"""SQLAlchemy UnitOfWork 实现：在同一个事务中统一管理各仓储与 Outbox 事件。

线程安全与「单例长驻可读」：底层用 ``scoped_session``（线程局部）代替裸 ``Session``。
``SQLAlchemy Session`` 非线程安全，而本项目有多个后台 daemon 线程（上传/入库）与
请求线程池并发操作同一 UoW。``scoped_session`` 使每个线程自动拿到自己的
 session，避免共享损坏；对外仍是同一个 UoW 单例、仓储始终可访问（``with`` 块外
可直接读）、API 调用方零改动。仓储在 ``__init__`` 即创建并绑定 scoped 代理，
不随 ``with`` 块进出重建；``commit`` 后靠 ``expire_on_commit``（sessionmaker 默认开）
保证下次读到最新数据。请求结束 / 后台任务结束调 :meth:`remove` 释放线程局部 session。
"""
from sqlalchemy.orm import Session, scoped_session, sessionmaker

from manju.domain.events import DomainEvent, OutboxEvent
from manju.infrastructure.sqlalchemy_novel_repositories import (
    SQLAlchemyNovelRepository,
)
from manju.infrastructure.model_governance_repositories import (
    SQLAlchemyGovernanceModelInvocationRepository,
    SQLAlchemyModelBindingRepository,
    SQLAlchemyModelCallPointRepository,
    SQLAlchemyModelCapabilityRepository,
    SQLAlchemyModelProviderRepository,
)
from manju.infrastructure.model_trial_repositories import (
    SQLAlchemyModelEvaluationRubricRepository,
    SQLAlchemyModelProbeResultRepository,
    SQLAlchemyModelSelectionDecisionRepository,
    SQLAlchemyModelTrialDatasetRepository,
    SQLAlchemyModelTrialSessionRepository,
)
from manju.infrastructure.normalized_repositories import (
    SQLAlchemyCandidateSetRepository,
    SQLAlchemyCaseStudyRepository,
    SQLAlchemyCharacterRepository,
    SQLAlchemyImageAssetRepository,
    SQLAlchemyKnowledgePolicyRepository,
    SQLAlchemyKnowledgeReviewRepository,
    SQLAlchemyKnowledgeUsageRepository,
    SQLAlchemyQualityReviewRepository,
    SQLAlchemyStoryboardRepository,
    SQLAlchemyVideoAssetRepository,
    SQLAlchemyWorkflowTemplateRepository,
)
from manju.infrastructure.sqlalchemy_repositories import (
    SQLAlchemyAgentPolicyRepository,
    SQLAlchemyArtifactRepository,
    SQLAlchemyEpisodeRepository,
    SQLAlchemyEpisodeScriptRepository,
    SQLAlchemyKnowledgeSourceRepository,
    SQLAlchemyModelInvocationRepository,
    SQLAlchemyOutboxRepository,
    SQLAlchemyProjectRepository,
    SQLAlchemyPromptAssetRepository,
    SQLAlchemyPromptTemplateRepository,
    SQLAlchemySceneAssetRepository,
    SQLAlchemyWorkflowRunRepository,
)


class SQLAlchemyUnitOfWork:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        # 线程局部会话注册表：同一代理对象在不同线程路由到各自的 session。
        # 仓储统一绑定该代理，因此「始终可访问」且线程安全。
        self.session_registry: scoped_session[Session] = scoped_session(session_factory)
        self._pending_events: list[DomainEvent] = []
        self._build_repositories()

    @property
    def _session(self) -> scoped_session[Session]:
        """当前线程的 session 代理（scoped_session 代理所有 Session 方法）。"""
        return self.session_registry

    def _build_repositories(self) -> None:
        s = self.session_registry
        self.projects = SQLAlchemyProjectRepository(s)
        self.novels = SQLAlchemyNovelRepository(s)
        self.episodes = SQLAlchemyEpisodeRepository(s)
        self.workflow_runs = SQLAlchemyWorkflowRunRepository(s)
        self.artifacts = SQLAlchemyArtifactRepository(s)
        self.model_invocations = SQLAlchemyModelInvocationRepository(s)
        self.knowledge_sources = SQLAlchemyKnowledgeSourceRepository(s)
        self.outbox = SQLAlchemyOutboxRepository(s)
        self.agent_policies = SQLAlchemyAgentPolicyRepository(s)
        self.prompt_templates = SQLAlchemyPromptTemplateRepository(s)
        self.prompt_assets = SQLAlchemyPromptAssetRepository(s)
        self.scene_assets = SQLAlchemySceneAssetRepository(s)
        self.episode_scripts = SQLAlchemyEpisodeScriptRepository(s)
        self.model_providers = SQLAlchemyModelProviderRepository(s)
        self.model_capabilities = SQLAlchemyModelCapabilityRepository(s)
        self.model_call_points = SQLAlchemyModelCallPointRepository(s)
        self.model_bindings = SQLAlchemyModelBindingRepository(s)
        self.governance_model_invocations = SQLAlchemyGovernanceModelInvocationRepository(s)
        self.model_trial_sessions = SQLAlchemyModelTrialSessionRepository(s)
        self.model_probe_results = SQLAlchemyModelProbeResultRepository(s)
        self.model_trial_datasets = SQLAlchemyModelTrialDatasetRepository(s)
        self.model_evaluation_rubrics = SQLAlchemyModelEvaluationRubricRepository(s)
        self.model_selection_decisions = SQLAlchemyModelSelectionDecisionRepository(s)
        self.quality_reviews = SQLAlchemyQualityReviewRepository(s)
        self.candidate_sets = SQLAlchemyCandidateSetRepository(s)
        self.knowledge_usages = SQLAlchemyKnowledgeUsageRepository(s)
        self.knowledge_policies = SQLAlchemyKnowledgePolicyRepository(s)
        self.knowledge_reviews = SQLAlchemyKnowledgeReviewRepository(s)
        self.image_assets = SQLAlchemyImageAssetRepository(s)
        self.video_assets = SQLAlchemyVideoAssetRepository(s)
        self.storyboards = SQLAlchemyStoryboardRepository(s)
        self.characters = SQLAlchemyCharacterRepository(s)
        self.workflow_templates = SQLAlchemyWorkflowTemplateRepository(s)
        self.case_studies = SQLAlchemyCaseStudyRepository(s)

    def __enter__(self) -> "SQLAlchemyUnitOfWork":
        self._pending_events = []
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type:
            self.rollback()
        # 释放当前线程的 session：下一个 with 块 / 下一次读获得全新事务（读新鲜）。
        # 仓储绑定的是 scoped 代理，remove() 后仍可重新解析到新 session，故仍可用。
        self.session_registry.remove()

    def collect_event(self, event: DomainEvent) -> None:
        self._pending_events.append(event)

    def commit(self) -> None:
        # Write outbox events atomically with the business data
        for event in self._pending_events:
            self.outbox.add(OutboxEvent.from_domain_event(event))
        self._pending_events.clear()
        self.session_registry.commit()

    def rollback(self) -> None:
        self._pending_events.clear()
        self.session_registry.rollback()

    def remove(self) -> None:
        """释放当前线程的 session（请求结束钩子 / 后台任务线程结束调用）。

        防止长驻 session 累积陈旧身份映射与连接泄漏；下次访问自动重建。
        """
        self.session_registry.remove()
