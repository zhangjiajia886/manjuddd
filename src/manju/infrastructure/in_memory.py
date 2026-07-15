from dataclasses import dataclass, field
from typing import Generic, TypeVar

from manju.application.ports import (
    AgentPolicyRepository,
    ArtifactRepository,
    EpisodeRepository,
    EpisodeScriptRepository,
    KnowledgeSourceRepository,
    ModelInvocationRepository,
    NovelRepository,
    OutboxRepository,
    ProjectRepository,
    PromptAssetRepository,
    PromptTemplateRepository,
    SceneAssetRepository,
    UnitOfWork,
    WorkflowRunRepository,
)
from manju.domain.agent_policy import AgentPolicy
from manju.domain.artifact import Artifact
from manju.domain.events import DomainEvent, OutboxEvent
from manju.domain.novel import Novel, NovelSummary
from manju.domain.project import Episode, Project
from manju.domain.prompt_asset import PromptAsset, PromptKind
from manju.domain.prompt_template import PromptTemplate
from manju.domain.scene import SceneAsset
from manju.domain.story import EpisodeScript
from manju.domain.workflow import WorkflowRun

T = TypeVar("T")


class InMemoryRepository(Generic[T]):
    def __init__(self) -> None:
        self._items: dict[str, T] = {}

    def add(self, item: T) -> None:
        self._items[getattr(item, "id")] = item

    def get(self, item_id: str) -> T | None:
        return self._items.get(item_id)

    def list_all(self) -> list[T]:
        return list(self._items.values())

    def delete(self, item_id: str) -> None:
        self._items.pop(item_id, None)

    def clear(self) -> None:
        self._items.clear()


class InMemoryProjectRepository(InMemoryRepository[Project], ProjectRepository):
    pass


class InMemoryNovelRepository(InMemoryRepository[Novel], NovelRepository):
    def list_summaries(self) -> list[NovelSummary]:
        return [NovelSummary.from_novel(n) for n in self._items.values()]


class InMemoryEpisodeRepository(InMemoryRepository[Episode], EpisodeRepository):
    pass


class InMemoryWorkflowRunRepository(InMemoryRepository[WorkflowRun], WorkflowRunRepository):
    pass


class InMemoryArtifactRepository(InMemoryRepository[Artifact], ArtifactRepository):
    def list_by_owner(self, owner_type: str, owner_id: str) -> list[Artifact]:
        return [
            a for a in self._items.values()
            if a.owner_type == owner_type and a.owner_id == owner_id
        ]

    def list_by_prompt_asset(self, logical_id: str) -> list[Artifact]:
        return [
            a for a in self._items.values()
            if a.source_prompt_asset_id == logical_id
        ]


class InMemoryModelInvocationRepository(InMemoryRepository[object], ModelInvocationRepository):
    pass


class InMemoryKnowledgeSourceRepository(InMemoryRepository[object], KnowledgeSourceRepository):
    pass


class InMemoryOutboxRepository(OutboxRepository):
    def __init__(self) -> None:
        self._items: dict[str, OutboxEvent] = {}

    def add(self, outbox_event: OutboxEvent) -> None:
        self._items[outbox_event.id] = outbox_event

    def list_pending(self) -> list[OutboxEvent]:
        return [event for event in self._items.values() if event.status == "pending"]

    def list_all(self) -> list[OutboxEvent]:
        return list(self._items.values())

    def clear(self) -> None:
        self._items.clear()


class InMemoryAgentPolicyRepository(AgentPolicyRepository):
    def __init__(self) -> None:
        self._items: dict[tuple[str, int], AgentPolicy] = {}

    def add(self, agent_policy: AgentPolicy) -> None:
        self._items[(agent_policy.policy_id, agent_policy.policy_version)] = agent_policy

    def get(self, policy_id: str, policy_version: int | None = None) -> AgentPolicy | None:
        if policy_version is not None:
            return self._items.get((policy_id, policy_version))
        versions = [policy for (pid, _), policy in self._items.items() if pid == policy_id]
        if not versions:
            return None
        return max(versions, key=lambda policy: policy.policy_version)

    def clear(self) -> None:
        self._items.clear()


class InMemoryPromptTemplateRepository(PromptTemplateRepository):
    def __init__(self) -> None:
        self._items: dict[tuple[str, int], PromptTemplate] = {}

    def add(self, prompt_template: PromptTemplate) -> None:
        self._items[(prompt_template.template_id, prompt_template.version)] = prompt_template

    def get(self, template_id: str, version: int | None = None) -> PromptTemplate | None:
        if version is not None:
            return self._items.get((template_id, version))
        versions = [tpl for (tid, _), tpl in self._items.items() if tid == template_id]
        if not versions:
            return None
        return max(versions, key=lambda tpl: tpl.version)

    def list_all(self) -> list[PromptTemplate]:
        return list(self._items.values())

    def list_by_kind(self, kind: PromptKind) -> list[PromptTemplate]:
        return [tpl for tpl in self._items.values() if tpl.kind == kind]

    def delete(self, template_id: str, version: int | None = None) -> None:
        keys = [
            key for key in self._items
            if key[0] == template_id and (version is None or key[1] == version)
        ]
        for key in keys:
            self._items.pop(key, None)

    def clear(self) -> None:
        self._items.clear()


class InMemoryPromptAssetRepository(PromptAssetRepository):
    """同一 logical_id 多行（物理 id 为键）；当前版 = max(version)。"""

    def __init__(self) -> None:
        self._items: dict[str, PromptAsset] = {}

    def add(self, prompt_asset: PromptAsset) -> None:
        self._items[prompt_asset.id] = prompt_asset

    def get(self, asset_id: str) -> PromptAsset | None:
        return self._items.get(asset_id)

    def get_current(self, logical_id: str) -> PromptAsset | None:
        versions = [a for a in self._items.values() if a.logical_id == logical_id]
        return max(versions, key=lambda a: a.version) if versions else None

    def list_versions(self, logical_id: str) -> list[PromptAsset]:
        versions = [a for a in self._items.values() if a.logical_id == logical_id]
        return sorted(versions, key=lambda a: a.version)

    def list_by_target(self, kind: PromptKind, target_id: str) -> list[PromptAsset]:
        return [
            a for a in self._items.values()
            if a.kind == kind and a.target_ref.target_id == target_id
        ]

    def list_by_template(self, template_id: str) -> list[PromptAsset]:
        return [
            a for a in self._items.values()
            if a.template_ref.template_id == template_id
        ]

    def list_by_project(self, project_id: str) -> list[PromptAsset]:
        return [a for a in self._items.values() if a.project_id == project_id]

    def delete(self, logical_id: str) -> None:
        ids = [aid for aid, a in self._items.items() if a.logical_id == logical_id]
        for aid in ids:
            self._items.pop(aid, None)

    def clear(self) -> None:
        self._items.clear()


class InMemorySceneAssetRepository(InMemoryRepository[SceneAsset], SceneAssetRepository):
    def update(self, scene_asset: SceneAsset) -> None:
        self._items[scene_asset.id] = scene_asset

    def list_by_project(self, project_id: str) -> list[SceneAsset]:
        return [s for s in self._items.values() if s.project_id == project_id]

    def get(self, scene_id: str) -> SceneAsset | None:
        return self._items.get(scene_id)


class InMemoryEpisodeScriptRepository(
    InMemoryRepository[EpisodeScript], EpisodeScriptRepository
):
    def update(self, script: EpisodeScript) -> None:
        self._items[script.id] = script

    def get(self, script_id: str) -> EpisodeScript | None:
        return self._items.get(script_id)

    def list_by_episode(self, episode_id: str) -> list[EpisodeScript]:
        return [s for s in self._items.values() if s.episode_id == episode_id]


@dataclass
class InMemoryUnitOfWork(UnitOfWork):
    projects: InMemoryProjectRepository = field(default_factory=InMemoryProjectRepository)
    novels: InMemoryNovelRepository = field(default_factory=InMemoryNovelRepository)
    episodes: InMemoryEpisodeRepository = field(default_factory=InMemoryEpisodeRepository)
    workflow_runs: InMemoryWorkflowRunRepository = field(default_factory=InMemoryWorkflowRunRepository)
    artifacts: InMemoryArtifactRepository = field(default_factory=InMemoryArtifactRepository)
    model_invocations: InMemoryModelInvocationRepository = field(
        default_factory=InMemoryModelInvocationRepository
    )
    knowledge_sources: InMemoryKnowledgeSourceRepository = field(
        default_factory=InMemoryKnowledgeSourceRepository
    )
    outbox: InMemoryOutboxRepository = field(default_factory=InMemoryOutboxRepository)
    agent_policies: InMemoryAgentPolicyRepository = field(
        default_factory=InMemoryAgentPolicyRepository
    )
    prompt_templates: InMemoryPromptTemplateRepository = field(
        default_factory=InMemoryPromptTemplateRepository
    )
    prompt_assets: InMemoryPromptAssetRepository = field(
        default_factory=InMemoryPromptAssetRepository
    )
    scene_assets: InMemorySceneAssetRepository = field(
        default_factory=InMemorySceneAssetRepository
    )
    episode_scripts: InMemoryEpisodeScriptRepository = field(
        default_factory=InMemoryEpisodeScriptRepository
    )
    _committed: bool = False
    _rolled_back: bool = False
    _pending_events: list[DomainEvent] = field(default_factory=list)

    def collect_event(self, event: DomainEvent) -> None:
        self._pending_events.append(event)

    def __enter__(self) -> "InMemoryUnitOfWork":
        self._committed = False
        self._rolled_back = False
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is not None:
            self.rollback()

    def commit(self) -> None:
        for event in self._pending_events:
            self.outbox.add(OutboxEvent.from_domain_event(event))
        self._pending_events.clear()
        self._committed = True
        self._rolled_back = False

    def rollback(self) -> None:
        self._pending_events.clear()
        self._rolled_back = True
        self._committed = False

    @property
    def committed(self) -> bool:
        return self._committed

    @property
    def rolled_back(self) -> bool:
        return self._rolled_back
