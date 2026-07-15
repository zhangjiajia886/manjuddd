from typing import Protocol

from manju.domain.agent_policy import AgentPolicy
from manju.domain.artifact import Artifact
from manju.domain.events import OutboxEvent
from manju.domain.novel import Novel, NovelSummary
from manju.domain.project import Episode, Project
from manju.domain.prompt_asset import PromptAsset, PromptKind
from manju.domain.prompt_template import PromptTemplate
from manju.domain.scene import SceneAsset
from manju.domain.story import EpisodeScript
from manju.domain.workflow import WorkflowRun


class ProjectRepository(Protocol):
    def add(self, project: Project) -> None:
        pass

    def get(self, project_id: str) -> Project | None:
        pass

    def list_all(self) -> list[Project]:
        pass


class NovelRepository(Protocol):
    def add(self, novel: Novel) -> None:
        pass

    def get(self, novel_id: str) -> Novel | None:
        pass

    def list_all(self) -> list[Novel]:
        pass

    def list_summaries(self) -> list[NovelSummary]:
        """列表读模型：仅返回轻量摘要，不载入章节正文（列表页用）。"""
        ...

    def delete(self, novel_id: str) -> None:
        """删除小说聚合（级联清理由应用服务编排分析报告与向量）。"""
        ...


class EpisodeRepository(Protocol):
    def add(self, episode: Episode) -> None:
        pass

    def get(self, episode_id: str) -> Episode | None:
        pass


class WorkflowRunRepository(Protocol):
    def add(self, workflow_run: WorkflowRun) -> None:
        pass

    def get(self, workflow_run_id: str) -> WorkflowRun | None:
        pass

    def list_all(self) -> list[WorkflowRun]:
        pass


class ArtifactRepository(Protocol):
    def add(self, artifact: Artifact) -> None:
        pass

    def get(self, artifact_id: str) -> Artifact | None:
        pass

    def list_all(self) -> list[Artifact]:
        pass

    def list_by_owner(self, owner_type: str, owner_id: str) -> list[Artifact]:
        """按归属对象反查产物（A7）。"""
        ...

    def list_by_prompt_asset(self, logical_id: str) -> list[Artifact]:
        """按源 prompt 实例（logical_id）反查产物（M4/A7）。"""
        ...

    def delete(self, artifact_id: str) -> None:
        """硬删除：物理移除行（锁定态校验由应用服务先行）。"""
        ...


class ModelInvocationRepository(Protocol):
    def add(self, model_invocation: object) -> None:
        pass

    def get(self, model_invocation_id: str) -> object | None:
        pass


class KnowledgeSourceRepository(Protocol):
    def add(self, knowledge_source: object) -> None:
        pass

    def get(self, knowledge_source_id: str) -> object | None:
        pass


class OutboxRepository(Protocol):
    def add(self, outbox_event: OutboxEvent) -> None:
        pass

    def list_pending(self) -> list[OutboxEvent]:
        pass


class AgentPolicyRepository(Protocol):
    def add(self, agent_policy: AgentPolicy) -> None:
        pass

    def get(self, policy_id: str, policy_version: int | None = None) -> AgentPolicy | None:
        pass


class PromptTemplateRepository(Protocol):
    def add(self, prompt_template: PromptTemplate) -> None:
        pass

    def get(self, template_id: str, version: int | None = None) -> PromptTemplate | None:
        pass

    def list_all(self) -> list[PromptTemplate]:
        """列出全部模板（M3）。"""
        ...

    def list_by_kind(self, kind: PromptKind) -> list[PromptTemplate]:
        """按种类过滤模板（M3）。"""
        ...

    def delete(self, template_id: str, version: int | None = None) -> None:
        """删除模板：指定 version 删单版，否则删全版本（M3）。"""
        ...


class PromptAssetRepository(Protocol):
    def add(self, prompt_asset: PromptAsset) -> None:
        """追加一版（不覆盖旧版）。"""
        ...

    def get(self, asset_id: str) -> PromptAsset | None:
        """按物理版本 id 取。"""
        ...

    def get_current(self, logical_id: str) -> PromptAsset | None:
        """当前版 = 同 logical_id 下 max(version)。"""
        ...

    def list_versions(self, logical_id: str) -> list[PromptAsset]:
        """版本历史（按 version 升序）。"""
        ...

    def list_by_target(self, kind: PromptKind, target_id: str) -> list[PromptAsset]:
        """按目标对象反查（A7）。"""
        ...

    def list_by_template(self, template_id: str) -> list[PromptAsset]:
        """按模板反查影响面（A7）。"""
        ...

    def list_by_project(self, project_id: str) -> list[PromptAsset]:
        ...

    def delete(self, logical_id: str) -> None:
        """删除整个逻辑实体（全版本）。"""
        ...


class SceneAssetRepository(Protocol):
    def add(self, scene_asset: SceneAsset) -> None:
        ...

    def get(self, scene_id: str) -> SceneAsset | None:
        ...

    def update(self, scene_asset: SceneAsset) -> None:
        ...

    def list_by_project(self, project_id: str) -> list[SceneAsset]:
        ...

    def delete(self, scene_id: str) -> None:
        ...


class EpisodeScriptRepository(Protocol):
    def add(self, script: EpisodeScript) -> None:
        ...

    def get(self, script_id: str) -> EpisodeScript | None:
        ...

    def update(self, script: EpisodeScript) -> None:
        ...

    def list_by_episode(self, episode_id: str) -> list[EpisodeScript]:
        """按剧集反查剧本（A7）。"""
        ...

    def delete(self, script_id: str) -> None:
        ...


class UnitOfWork(Protocol):
    projects: ProjectRepository
    novels: NovelRepository
    episodes: EpisodeRepository
    workflow_runs: WorkflowRunRepository
    artifacts: ArtifactRepository
    model_invocations: ModelInvocationRepository
    knowledge_sources: KnowledgeSourceRepository
    outbox: OutboxRepository
    agent_policies: AgentPolicyRepository
    prompt_templates: PromptTemplateRepository
    # -- 漫剧流水线新增仓储（阶段2 接线）
    prompt_assets: PromptAssetRepository
    scene_assets: SceneAssetRepository
    episode_scripts: EpisodeScriptRepository

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass
