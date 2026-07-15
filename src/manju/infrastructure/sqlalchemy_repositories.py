"""SQLAlchemy repository implementations."""
import json
from datetime import datetime

from sqlalchemy.orm import Session

from manju.application.ports import (
    AgentPolicyRepository,
    ArtifactRepository,
    EpisodeRepository,
    EpisodeScriptRepository,
    KnowledgeSourceRepository,
    ModelInvocationRepository,
    ProjectRepository,
    PromptAssetRepository,
    PromptTemplateRepository,
    SceneAssetRepository,
    WorkflowRunRepository,
)
from manju.domain.agent_policy import AgentPolicy, QualityGate
from manju.domain.artifact import Artifact, ArtifactStatus, ArtifactType
from manju.domain.prompt_asset import (
    PromptAsset,
    PromptAssetStatus,
    PromptKind,
    PromptScore,
    PromptTargetRef,
    PromptTemplateRef,
)
from manju.domain.scene import SceneAsset
from manju.domain.story import (
    Beat,
    CreativeIntent,
    DialogueLine,
    DramaticStructure,
    EpisodeScript,
    ScriptStatus,
    StructureBeat,
)
from manju.domain.events import DomainEvent, OutboxEvent, DomainEventStatus
from manju.domain.knowledge import (
    DocumentType,
    KnowledgeChunk,
    KnowledgeEmbedding,
    KnowledgeSource,
    KnowledgeTag,
    ReviewStatus,
)
from manju.domain.project import Episode, EpisodeStatus, NovelChapter, PlatformProfile, Project, ProjectStatus
from manju.domain.prompt_template import PromptTemplate
from manju.domain.workflow import (
    ApprovalGate,
    ApprovalGateStatus,
    RevisionRequest,
    RevisionScope,
    StageRun,
    StageRunStatus,
    StepRun,
    WorkflowRun,
    WorkflowRunStatus,
)
from manju.infrastructure.orm_models import (
    AgentPolicyORM,
    ArtifactORM,
    EpisodeORM,
    EpisodeScriptORM,
    KnowledgeSourceORM,
    ModelInvocationORM,
    OutboxEventORM,
    ProjectORM,
    PromptAssetORM,
    PromptTemplateORM,
    SceneAssetORM,
    WorkflowRunORM,
)


# ---------------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------------

def _project_to_orm(p: Project) -> ProjectORM:
    chapters = [
        {"id": c.id, "chapter_number": c.chapter_number, "title": c.title,
         "content": c.content, "summary": c.summary}
        for c in (p.novel_chapters or [])
    ]
    episodes = [
        {"id": e.id, "project_id": e.project_id, "episode_number": e.episode_number,
         "title": e.title, "synopsis": e.synopsis,
         "source_chapter_range": list(e.source_chapter_range) if e.source_chapter_range else None,
         "status": str(e.status), "storyboard_id": e.storyboard_id, "final_video_id": e.final_video_id}
        for e in (p.episodes or [])
    ]
    return ProjectORM(
        id=p.id, title=p.title, genre=p.genre, synopsis=p.synopsis,
        platform=p.target_platform.platform,
        target_duration_sec=p.target_platform.target_duration_sec,
        aspect_ratio=p.target_platform.aspect_ratio,
        total_episodes=p.total_episodes, status=str(p.status),
        novel_chapters_json=json.dumps(chapters, ensure_ascii=False),
        episodes_json=json.dumps(episodes, ensure_ascii=False),
        created_at=p.created_at,
    )


def _project_from_orm(row: ProjectORM) -> Project:
    chapters = [
        NovelChapter(id=c["id"], chapter_number=c["chapter_number"],
                     title=c["title"], content=c["content"], summary=c.get("summary", ""))
        for c in json.loads(row.novel_chapters_json)
    ]
    episodes = [
        Episode(
            id=e["id"], project_id=e["project_id"], episode_number=e["episode_number"],
            title=e["title"], synopsis=e["synopsis"],
            source_chapter_range=tuple(e["source_chapter_range"]) if e.get("source_chapter_range") else None,
            status=EpisodeStatus(e["status"]),
            storyboard_id=e.get("storyboard_id"), final_video_id=e.get("final_video_id"),
        )
        for e in json.loads(row.episodes_json)
    ]
    return Project(
        id=row.id, title=row.title, genre=row.genre, synopsis=row.synopsis,
        target_platform=PlatformProfile(platform=row.platform,
                                        target_duration_sec=row.target_duration_sec,
                                        aspect_ratio=row.aspect_ratio),
        total_episodes=row.total_episodes, status=ProjectStatus(row.status),
        novel_chapters=chapters, episodes=episodes, created_at=row.created_at,
    )


class SQLAlchemyProjectRepository(ProjectRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, project: Project) -> None:
        orm = _project_to_orm(project)
        existing = self._session.get(ProjectORM, project.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, project_id: str) -> Project | None:
        row = self._session.get(ProjectORM, project_id)
        return _project_from_orm(row) if row else None

    def list_all(self) -> list[Project]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(ProjectORM).order_by(ProjectORM.created_at.desc())
        ).scalars().all()
        return [_project_from_orm(row) for row in rows]


# ---------------------------------------------------------------------------
# Episode
# ---------------------------------------------------------------------------

def _episode_to_orm(e: Episode) -> EpisodeORM:
    return EpisodeORM(
        id=e.id, project_id=e.project_id, episode_number=e.episode_number,
        title=e.title, synopsis=e.synopsis,
        source_chapter_range_json=json.dumps(list(e.source_chapter_range)) if e.source_chapter_range else None,
        status=str(e.status), storyboard_id=e.storyboard_id, final_video_id=e.final_video_id,
    )


def _episode_from_orm(row: EpisodeORM) -> Episode:
    scr = tuple(json.loads(row.source_chapter_range_json)) if row.source_chapter_range_json else None
    return Episode(
        id=row.id, project_id=row.project_id, episode_number=row.episode_number,
        title=row.title, synopsis=row.synopsis, source_chapter_range=scr,
        status=EpisodeStatus(row.status),
        storyboard_id=row.storyboard_id, final_video_id=row.final_video_id,
    )


class SQLAlchemyEpisodeRepository(EpisodeRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, episode: Episode) -> None:
        orm = _episode_to_orm(episode)
        existing = self._session.get(EpisodeORM, episode.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, episode_id: str) -> Episode | None:
        row = self._session.get(EpisodeORM, episode_id)
        return _episode_from_orm(row) if row else None


# ---------------------------------------------------------------------------
# WorkflowRun  (serialise full aggregate as JSON — keeps domain clean)
# ---------------------------------------------------------------------------

def _revision_request_to_dict(r: RevisionRequest | None) -> dict | None:
    if r is None:
        return None
    return {
        "revision_instruction": r.revision_instruction,
        "target_fields": list(r.target_fields),
        "rerun_scope": str(r.rerun_scope),
    }


def _revision_request_from_dict(d: dict | None) -> RevisionRequest | None:
    if not d:
        return None
    return RevisionRequest(
        revision_instruction=d["revision_instruction"],
        target_fields=tuple(d.get("target_fields", [])),
        rerun_scope=RevisionScope(d.get("rerun_scope", "stage")),
    )


def _approval_gate_to_dict(g: ApprovalGate) -> dict:
    return {
        "id": g.id, "workflow_run_id": g.workflow_run_id, "stage_run_id": g.stage_run_id,
        "status": str(g.status), "reviewer_id": g.reviewer_id, "comment": g.comment,
        "revision_request": _revision_request_to_dict(g.revision_request),
    }


def _approval_gate_from_dict(d: dict) -> ApprovalGate:
    return ApprovalGate(
        id=d["id"], workflow_run_id=d["workflow_run_id"], stage_run_id=d["stage_run_id"],
        status=ApprovalGateStatus(d["status"]), reviewer_id=d.get("reviewer_id"),
        comment=d.get("comment"),
        revision_request=_revision_request_from_dict(d.get("revision_request")),
    )


def _stage_run_to_dict(s: StageRun) -> dict:
    return {
        "id": s.id, "workflow_run_id": s.workflow_run_id, "stage_name": s.stage_name,
        "executor": s.executor,
        "agent_policy_id": s.agent_policy_id, "prompt_template_id": s.prompt_template_id,
        "model_call_point_id": s.model_call_point_id,
        "depends_on": list(s.depends_on),
        "approval_policy": s.approval_policy, "status": str(s.status),
        "input_snapshot": s.input_snapshot, "output_snapshot": s.output_snapshot,
        "agent_policy_snapshot": s.agent_policy_snapshot,
        "prompt_template_snapshot": s.prompt_template_snapshot,
        "model_binding_snapshot": s.model_binding_snapshot,
        "error_message": s.error_message,
        "revision_request": _revision_request_to_dict(s.revision_request),
        "started_at": s.started_at.isoformat() if s.started_at else None,
        "finished_at": s.finished_at.isoformat() if s.finished_at else None,
    }


def _stage_run_from_dict(d: dict) -> StageRun:
    from datetime import datetime
    return StageRun(
        id=d["id"], workflow_run_id=d["workflow_run_id"], stage_name=d["stage_name"],
        executor=d["executor"],
        agent_policy_id=d.get("agent_policy_id"), prompt_template_id=d.get("prompt_template_id"),
        model_call_point_id=d.get("model_call_point_id"),
        depends_on=tuple(d["depends_on"]),
        approval_policy=d["approval_policy"], status=StageRunStatus(d["status"]),
        input_snapshot=d.get("input_snapshot"), output_snapshot=d.get("output_snapshot"),
        agent_policy_snapshot=d.get("agent_policy_snapshot"),
        prompt_template_snapshot=d.get("prompt_template_snapshot"),
        model_binding_snapshot=d.get("model_binding_snapshot"),
        error_message=d.get("error_message"),
        revision_request=_revision_request_from_dict(d.get("revision_request")),
        started_at=datetime.fromisoformat(d["started_at"]) if d.get("started_at") else None,
        finished_at=datetime.fromisoformat(d["finished_at"]) if d.get("finished_at") else None,
    )


def _workflow_run_to_orm(w: WorkflowRun) -> WorkflowRunORM:
    return WorkflowRunORM(
        id=w.id, template_id=w.template_id, template_version=w.template_version,
        project_id=w.project_id, episode_id=w.episode_id, status=str(w.status),
        template_snapshot_json=json.dumps(w.template_snapshot, ensure_ascii=False),
        stage_runs_json=json.dumps([_stage_run_to_dict(s) for s in w.stage_runs], ensure_ascii=False),
        approval_gates_json=json.dumps(
            [_approval_gate_to_dict(g) for g in w.approval_gates], ensure_ascii=False
        ),
    )


def _workflow_run_from_orm(row: WorkflowRunORM) -> WorkflowRun:
    return WorkflowRun(
        id=row.id, template_id=row.template_id, template_version=row.template_version,
        project_id=row.project_id, episode_id=row.episode_id,
        status=WorkflowRunStatus(row.status),
        template_snapshot=json.loads(row.template_snapshot_json),
        stage_runs=[_stage_run_from_dict(d) for d in json.loads(row.stage_runs_json)],
        approval_gates=[
            _approval_gate_from_dict(d) for d in json.loads(row.approval_gates_json or "[]")
        ],
    )


class SQLAlchemyWorkflowRunRepository(WorkflowRunRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, workflow_run: WorkflowRun) -> None:
        orm = _workflow_run_to_orm(workflow_run)
        existing = self._session.get(WorkflowRunORM, workflow_run.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, workflow_run_id: str) -> WorkflowRun | None:
        row = self._session.get(WorkflowRunORM, workflow_run_id)
        return _workflow_run_from_orm(row) if row else None

    def list_all(self) -> list[WorkflowRun]:
        from sqlalchemy import select
        rows = self._session.execute(select(WorkflowRunORM)).scalars().all()
        return [_workflow_run_from_orm(row) for row in rows]


# ---------------------------------------------------------------------------
# Artifact
# ---------------------------------------------------------------------------

def _artifact_to_orm(a: Artifact) -> ArtifactORM:
    return ArtifactORM(
        id=a.id, artifact_type=str(a.artifact_type), uri=a.uri,
        owner_type=a.owner_type, owner_id=a.owner_id,
        created_by_stage_run_id=a.created_by_stage_run_id,
        created_by_step_run_id=a.created_by_step_run_id,
        status=str(a.status), quality_score=a.quality_score, created_at=a.created_at,
        novel_id=a.novel_id, compose_job_id=a.compose_job_id,
        compose_step=a.compose_step, shot_id=a.shot_id, revision=a.revision,
        editable_payload_json=(
            json.dumps(a.editable_payload, ensure_ascii=False)
            if a.editable_payload is not None else None
        ),
        media_content_type=a.media_content_type,
        media_duration_sec=a.media_duration_sec,
        media_byte_size=a.media_byte_size,
        source_prompt_asset_id=a.source_prompt_asset_id,
        prompt_version=a.prompt_version,
        stale=a.stale,
    )


def _artifact_from_orm(row: ArtifactORM) -> Artifact:
    return Artifact(
        id=row.id, artifact_type=ArtifactType(row.artifact_type), uri=row.uri,
        owner_type=row.owner_type, owner_id=row.owner_id,
        created_by_stage_run_id=row.created_by_stage_run_id,
        created_by_step_run_id=row.created_by_step_run_id,
        status=ArtifactStatus(row.status), quality_score=row.quality_score,
        created_at=row.created_at,
        novel_id=row.novel_id, compose_job_id=row.compose_job_id,
        compose_step=row.compose_step, shot_id=row.shot_id,
        revision=row.revision,
        editable_payload=(
            json.loads(row.editable_payload_json)
            if row.editable_payload_json else None
        ),
        media_content_type=row.media_content_type,
        media_duration_sec=row.media_duration_sec,
        media_byte_size=row.media_byte_size,
        source_prompt_asset_id=row.source_prompt_asset_id,
        prompt_version=row.prompt_version,
        stale=row.stale,
    )


class SQLAlchemyArtifactRepository(ArtifactRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, artifact: Artifact) -> None:
        orm = _artifact_to_orm(artifact)
        existing = self._session.get(ArtifactORM, artifact.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, artifact_id: str) -> Artifact | None:
        row = self._session.get(ArtifactORM, artifact_id)
        return _artifact_from_orm(row) if row else None

    def list_all(self) -> list[Artifact]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(ArtifactORM).order_by(ArtifactORM.created_at.desc())
        ).scalars().all()
        return [_artifact_from_orm(row) for row in rows]

    def list_by_owner(self, owner_type: str, owner_id: str) -> list[Artifact]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(ArtifactORM)
            .where(ArtifactORM.owner_type == owner_type, ArtifactORM.owner_id == owner_id)
            .order_by(ArtifactORM.created_at.desc())
        ).scalars().all()
        return [_artifact_from_orm(row) for row in rows]

    def list_by_prompt_asset(self, logical_id: str) -> list[Artifact]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(ArtifactORM)
            .where(ArtifactORM.source_prompt_asset_id == logical_id)
            .order_by(ArtifactORM.created_at.desc())
        ).scalars().all()
        return [_artifact_from_orm(row) for row in rows]

    def delete(self, artifact_id: str) -> None:
        """硬删除：物理移除行（锁定态校验由应用服务先行）。"""
        row = self._session.get(ArtifactORM, artifact_id)
        if row:
            self._session.delete(row)


# ---------------------------------------------------------------------------
# ModelInvocation / KnowledgeSource  (placeholder — JSON blob)
# ---------------------------------------------------------------------------

class SQLAlchemyModelInvocationRepository(ModelInvocationRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_dict(invocation: object) -> dict:
        if isinstance(invocation, dict):
            return invocation
        return {
            "id": invocation.id,
            "call_point_id": invocation.call_point_id,
            "provider_id": invocation.provider_id,
            "model_id": invocation.model_id,
            "status": str(invocation.status),
            "input_snapshot": invocation.input_snapshot,
            "output_snapshot": invocation.output_snapshot,
            "latency_ms": invocation.latency_ms,
            "cost": invocation.cost,
            "error_message": invocation.error_message,
            "stage_run_id": invocation.stage_run_id,
            "step_run_id": invocation.step_run_id,
            "created_at": (
                invocation.created_at.isoformat() if invocation.created_at else None
            ),
        }

    def add(self, model_invocation: object) -> None:
        data = self._to_dict(model_invocation)
        payload = json.dumps(data, ensure_ascii=False)
        existing = self._session.get(ModelInvocationORM, data["id"])
        if existing:
            existing.data_json = payload
        else:
            self._session.add(ModelInvocationORM(id=data["id"], data_json=payload))

    def get(self, model_invocation_id: str) -> object | None:
        row = self._session.get(ModelInvocationORM, model_invocation_id)
        return json.loads(row.data_json) if row else None


class SQLAlchemyKnowledgeSourceRepository(KnowledgeSourceRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _embedding_to_dict(e: KnowledgeEmbedding | None) -> dict | None:
        if e is None:
            return None
        return {"vector_id": e.vector_id, "model": e.model, "dim": e.dim}

    @staticmethod
    def _chunk_to_dict(c: KnowledgeChunk) -> dict:
        return {
            "id": c.id,
            "source_id": c.source_id,
            "index": c.index,
            "text": c.text,
            "tags": [t.name for t in c.tags],
            "embedding": SQLAlchemyKnowledgeSourceRepository._embedding_to_dict(c.embedding),
        }

    @classmethod
    def _to_dict(cls, source: KnowledgeSource) -> dict:
        return {
            "id": source.id,
            "title": source.title,
            "doc_type": str(source.doc_type),
            "status": str(source.status),
            "tags": [t.name for t in source.tags],
            "chunks": [cls._chunk_to_dict(c) for c in source.chunks],
            "created_at": source.created_at.isoformat() if source.created_at else None,
        }

    @staticmethod
    def _chunk_from_dict(d: dict) -> KnowledgeChunk:
        emb = d.get("embedding")
        return KnowledgeChunk(
            id=d["id"],
            source_id=d["source_id"],
            index=d["index"],
            text=d["text"],
            tags=tuple(KnowledgeTag(name=n) for n in d.get("tags", [])),
            embedding=(
                KnowledgeEmbedding(
                    vector_id=emb["vector_id"], model=emb["model"], dim=emb["dim"]
                )
                if emb
                else None
            ),
        )

    @classmethod
    def _from_dict(cls, data: dict) -> KnowledgeSource:
        created_at = data.get("created_at")
        return KnowledgeSource(
            id=data["id"],
            title=data["title"],
            doc_type=DocumentType(data["doc_type"]),
            status=ReviewStatus(data["status"]),
            tags=tuple(KnowledgeTag(name=n) for n in data.get("tags", [])),
            chunks=[cls._chunk_from_dict(c) for c in data.get("chunks", [])],
            created_at=datetime.fromisoformat(created_at) if created_at else None,
        )

    def add(self, knowledge_source: object) -> None:
        if isinstance(knowledge_source, KnowledgeSource):
            data = self._to_dict(knowledge_source)
        else:
            data = knowledge_source
        payload = json.dumps(data, ensure_ascii=False)
        existing = self._session.get(KnowledgeSourceORM, data["id"])
        if existing:
            existing.data_json = payload
        else:
            self._session.add(KnowledgeSourceORM(id=data["id"], data_json=payload))

    def get(self, knowledge_source_id: str) -> KnowledgeSource | None:
        row = self._session.get(KnowledgeSourceORM, knowledge_source_id)
        return self._from_dict(json.loads(row.data_json)) if row else None


# ---------------------------------------------------------------------------
# Outbox
# ---------------------------------------------------------------------------

def _outbox_to_orm(o: OutboxEvent) -> OutboxEventORM:
    return OutboxEventORM(
        id=o.id, event_id=o.event.id, event_type=o.event.event_type,
        aggregate_type=o.event.aggregate_type, aggregate_id=o.event.aggregate_id,
        payload_json=json.dumps(o.event.payload, ensure_ascii=False),
        occurred_at=o.event.occurred_at, status=str(o.status),
        error_message=o.error_message, retry_count=o.retry_count,
    )


def _outbox_from_orm(row: OutboxEventORM) -> OutboxEvent:
    from manju.domain.events import DomainEvent
    event = DomainEvent(
        id=row.event_id, event_type=row.event_type,
        aggregate_type=row.aggregate_type, aggregate_id=row.aggregate_id,
        payload=json.loads(row.payload_json), occurred_at=row.occurred_at,
    )
    return OutboxEvent(id=row.id, event=event, status=DomainEventStatus(row.status),
                       error_message=row.error_message, retry_count=row.retry_count)


class SQLAlchemyOutboxRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, outbox_event: OutboxEvent) -> None:
        orm = _outbox_to_orm(outbox_event)
        existing = self._session.get(OutboxEventORM, outbox_event.id)
        if existing:
            existing.status = str(outbox_event.status)
            existing.error_message = outbox_event.error_message
            existing.retry_count = outbox_event.retry_count
        else:
            self._session.add(orm)

    def list_pending(self) -> list[OutboxEvent]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(OutboxEventORM).where(OutboxEventORM.status == "pending")
        ).scalars().all()
        return [_outbox_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# AgentPolicy
# ---------------------------------------------------------------------------

def _agent_policy_to_orm(p: AgentPolicy) -> AgentPolicyORM:
    return AgentPolicyORM(
        id=p.id, policy_id=p.policy_id, policy_version=p.policy_version,
        allowed_actions_json=json.dumps(sorted(p.allowed_actions), ensure_ascii=False),
        forbidden_actions_json=json.dumps(sorted(p.forbidden_actions), ensure_ascii=False),
        tool_allowlist_json=json.dumps(sorted(p.tool_allowlist), ensure_ascii=False),
        model_call_points_json=json.dumps(sorted(p.model_call_points), ensure_ascii=False),
        max_iterations=p.max_iterations,
        quality_gate_json=json.dumps(
            {"min_quality_score": p.quality_gate.min_quality_score,
             "max_retries": p.quality_gate.max_retries}, ensure_ascii=False),
        enabled=p.enabled,
    )


def _agent_policy_from_orm(row: AgentPolicyORM) -> AgentPolicy:
    gate = json.loads(row.quality_gate_json)
    return AgentPolicy(
        id=row.id, policy_id=row.policy_id, policy_version=row.policy_version,
        allowed_actions=frozenset(json.loads(row.allowed_actions_json)),
        forbidden_actions=frozenset(json.loads(row.forbidden_actions_json)),
        tool_allowlist=frozenset(json.loads(row.tool_allowlist_json)),
        model_call_points=frozenset(json.loads(row.model_call_points_json)),
        max_iterations=row.max_iterations,
        quality_gate=QualityGate(
            min_quality_score=gate.get("min_quality_score", 0.0),
            max_retries=gate.get("max_retries", 3)),
        enabled=row.enabled,
    )


class SQLAlchemyAgentPolicyRepository(AgentPolicyRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, agent_policy: AgentPolicy) -> None:
        orm = _agent_policy_to_orm(agent_policy)
        existing = self._session.get(AgentPolicyORM, agent_policy.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, policy_id: str, policy_version: int | None = None) -> AgentPolicy | None:
        from sqlalchemy import select
        stmt = select(AgentPolicyORM).where(AgentPolicyORM.policy_id == policy_id)
        if policy_version is not None:
            stmt = stmt.where(AgentPolicyORM.policy_version == policy_version)
        else:
            stmt = stmt.order_by(AgentPolicyORM.policy_version.desc())
        row = self._session.execute(stmt).scalars().first()
        return _agent_policy_from_orm(row) if row else None


# ---------------------------------------------------------------------------
# PromptTemplate
# ---------------------------------------------------------------------------

def _prompt_template_to_orm(t: PromptTemplate) -> PromptTemplateORM:
    return PromptTemplateORM(
        id=t.id, template_id=t.template_id, version=t.version, body=t.body,
        variables_json=json.dumps(list(t.variables), ensure_ascii=False),
        output_schema_json=json.dumps(t.output_schema, ensure_ascii=False),
        enabled=t.enabled,
        kind=str(t.kind),
        style_preset=t.style_preset,
        positive_prefix=t.positive_prefix,
        negative_preset=t.negative_preset,
    )


def _prompt_template_from_orm(row: PromptTemplateORM) -> PromptTemplate:
    return PromptTemplate(
        id=row.id, template_id=row.template_id, version=row.version, body=row.body,
        variables=tuple(json.loads(row.variables_json)),
        output_schema=json.loads(row.output_schema_json),
        enabled=row.enabled,
        kind=PromptKind(row.kind),
        style_preset=row.style_preset,
        positive_prefix=row.positive_prefix,
        negative_preset=row.negative_preset,
    )


class SQLAlchemyPromptTemplateRepository(PromptTemplateRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, prompt_template: PromptTemplate) -> None:
        orm = _prompt_template_to_orm(prompt_template)
        existing = self._session.get(PromptTemplateORM, prompt_template.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, template_id: str, version: int | None = None) -> PromptTemplate | None:
        from sqlalchemy import select
        stmt = select(PromptTemplateORM).where(PromptTemplateORM.template_id == template_id)
        if version is not None:
            stmt = stmt.where(PromptTemplateORM.version == version)
        else:
            stmt = stmt.order_by(PromptTemplateORM.version.desc())
        row = self._session.execute(stmt).scalars().first()
        return _prompt_template_from_orm(row) if row else None

    def list_all(self) -> list[PromptTemplate]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(PromptTemplateORM).order_by(
                PromptTemplateORM.template_id, PromptTemplateORM.version.desc()
            )
        ).scalars().all()
        return [_prompt_template_from_orm(row) for row in rows]

    def list_by_kind(self, kind: PromptKind) -> list[PromptTemplate]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(PromptTemplateORM)
            .where(PromptTemplateORM.kind == str(kind))
            .order_by(PromptTemplateORM.template_id, PromptTemplateORM.version.desc())
        ).scalars().all()
        return [_prompt_template_from_orm(row) for row in rows]

    def delete(self, template_id: str, version: int | None = None) -> None:
        """删除模板：指定 version 删单版，否则删该 template_id 全版本。"""
        from sqlalchemy import select
        stmt = select(PromptTemplateORM).where(
            PromptTemplateORM.template_id == template_id
        )
        if version is not None:
            stmt = stmt.where(PromptTemplateORM.version == version)
        for row in self._session.execute(stmt).scalars().all():
            self._session.delete(row)


# ---------------------------------------------------------------------------
# PromptAsset (A1) — 同一 logical_id 多行存版本；当前版 = max(version)
# ---------------------------------------------------------------------------

def _prompt_asset_to_orm(a: PromptAsset) -> PromptAssetORM:
    return PromptAssetORM(
        id=a.id, logical_id=a.logical_id, version=a.version, project_id=a.project_id,
        kind=str(a.kind), target_kind=str(a.target_ref.kind), target_id=a.target_ref.target_id,
        template_id=a.template_ref.template_id, template_version=a.template_ref.version,
        rendered_text=a.rendered_text, negative_text=a.negative_text,
        filled_values_json=json.dumps(a.filled_values, ensure_ascii=False),
        style_tags_json=json.dumps(list(a.style_tags), ensure_ascii=False),
        score_json=(
            json.dumps(
                {"total": a.score.total, "dimensions": a.score.dimensions,
                 "advice": a.score.advice}, ensure_ascii=False)
            if a.score is not None else None
        ),
        status=str(a.status), edited_by_human=a.edited_by_human, created_at=a.created_at,
    )


def _prompt_asset_from_orm(row: PromptAssetORM) -> PromptAsset:
    score = None
    if row.score_json:
        d = json.loads(row.score_json)
        score = PromptScore(total=d["total"], dimensions=d.get("dimensions", {}),
                            advice=d.get("advice", ""))
    kind = PromptKind(row.kind)
    return PromptAsset(
        id=row.id, project_id=row.project_id, logical_id=row.logical_id, kind=kind,
        target_ref=PromptTargetRef(kind=PromptKind(row.target_kind), target_id=row.target_id),
        template_ref=PromptTemplateRef(template_id=row.template_id, version=row.template_version),
        rendered_text=row.rendered_text,
        filled_values=json.loads(row.filled_values_json),
        negative_text=row.negative_text,
        style_tags=tuple(json.loads(row.style_tags_json)),
        score=score, status=PromptAssetStatus(row.status), version=row.version,
        edited_by_human=row.edited_by_human, created_at=row.created_at,
    )


class SQLAlchemyPromptAssetRepository(PromptAssetRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, prompt_asset: PromptAsset) -> None:
        """追加一版（不覆盖）；同一物理 id 已存则更新。"""
        orm = _prompt_asset_to_orm(prompt_asset)
        existing = self._session.get(PromptAssetORM, prompt_asset.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, asset_id: str) -> PromptAsset | None:
        row = self._session.get(PromptAssetORM, asset_id)
        return _prompt_asset_from_orm(row) if row else None

    def get_current(self, logical_id: str) -> PromptAsset | None:
        from sqlalchemy import select
        row = self._session.execute(
            select(PromptAssetORM)
            .where(PromptAssetORM.logical_id == logical_id)
            .order_by(PromptAssetORM.version.desc())
        ).scalars().first()
        return _prompt_asset_from_orm(row) if row else None

    def list_versions(self, logical_id: str) -> list[PromptAsset]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(PromptAssetORM)
            .where(PromptAssetORM.logical_id == logical_id)
            .order_by(PromptAssetORM.version.asc())
        ).scalars().all()
        return [_prompt_asset_from_orm(row) for row in rows]

    def list_by_target(self, kind: PromptKind, target_id: str) -> list[PromptAsset]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(PromptAssetORM)
            .where(PromptAssetORM.kind == str(kind), PromptAssetORM.target_id == target_id)
            .order_by(PromptAssetORM.version.desc())
        ).scalars().all()
        return [_prompt_asset_from_orm(row) for row in rows]

    def list_by_template(self, template_id: str) -> list[PromptAsset]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(PromptAssetORM)
            .where(PromptAssetORM.template_id == template_id)
            .order_by(PromptAssetORM.logical_id, PromptAssetORM.version.desc())
        ).scalars().all()
        return [_prompt_asset_from_orm(row) for row in rows]

    def list_by_project(self, project_id: str) -> list[PromptAsset]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(PromptAssetORM)
            .where(PromptAssetORM.project_id == project_id)
            .order_by(PromptAssetORM.created_at.desc())
        ).scalars().all()
        return [_prompt_asset_from_orm(row) for row in rows]

    def delete(self, logical_id: str) -> None:
        """删除整个逻辑实体（全部版本）。"""
        from sqlalchemy import select
        rows = self._session.execute(
            select(PromptAssetORM).where(PromptAssetORM.logical_id == logical_id)
        ).scalars().all()
        for row in rows:
            self._session.delete(row)


# ---------------------------------------------------------------------------
# SceneAsset (A2)
# ---------------------------------------------------------------------------

def _scene_asset_to_orm(s: SceneAsset) -> SceneAssetORM:
    return SceneAssetORM(
        id=s.id, project_id=s.project_id, name=s.name, description=s.description,
        prompt_asset_id=s.prompt_asset_id, image_artifact_id=s.image_artifact_id,
        created_at=s.created_at,
    )


def _scene_asset_from_orm(row: SceneAssetORM) -> SceneAsset:
    return SceneAsset(
        id=row.id, project_id=row.project_id, name=row.name, description=row.description,
        prompt_asset_id=row.prompt_asset_id, image_artifact_id=row.image_artifact_id,
        created_at=row.created_at,
    )


class SQLAlchemySceneAssetRepository(SceneAssetRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, scene_asset: SceneAsset) -> None:
        orm = _scene_asset_to_orm(scene_asset)
        existing = self._session.get(SceneAssetORM, scene_asset.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, scene_id: str) -> SceneAsset | None:
        row = self._session.get(SceneAssetORM, scene_id)
        return _scene_asset_from_orm(row) if row else None

    def update(self, scene_asset: SceneAsset) -> None:
        self.add(scene_asset)

    def list_by_project(self, project_id: str) -> list[SceneAsset]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(SceneAssetORM)
            .where(SceneAssetORM.project_id == project_id)
            .order_by(SceneAssetORM.created_at.desc())
        ).scalars().all()
        return [_scene_asset_from_orm(row) for row in rows]

    def delete(self, scene_id: str) -> None:
        row = self._session.get(SceneAssetORM, scene_id)
        if row:
            self._session.delete(row)


# ---------------------------------------------------------------------------
# EpisodeScript (A3) — 值对象整存 JSON
# ---------------------------------------------------------------------------

def _episode_script_to_orm(s: EpisodeScript) -> EpisodeScriptORM:
    intent = {
        "genre": s.creative_intent.genre,
        "selling_points": list(s.creative_intent.selling_points),
        "target_audience": s.creative_intent.target_audience,
        "tone": s.creative_intent.tone,
        "platform": s.creative_intent.platform,
    }
    structure = {
        "hook": s.structure.hook,
        "beats": [
            {"index": b.index, "name": b.name, "purpose": b.purpose, "emotion": b.emotion}
            for b in s.structure.beats
        ],
    }
    beats = [
        {
            "id": b.id, "index": b.index, "summary": b.summary,
            "emotion_in": b.emotion_in, "emotion_out": b.emotion_out,
            "dialogue_lines": [
                {"character": d.character, "text": d.text, "emotion": d.emotion}
                for d in b.dialogue_lines
            ],
        }
        for b in s.beats
    ]
    return EpisodeScriptORM(
        id=s.id, episode_id=s.episode_id,
        creative_intent_json=json.dumps(intent, ensure_ascii=False),
        structure_json=json.dumps(structure, ensure_ascii=False),
        beats_json=json.dumps(beats, ensure_ascii=False),
        status=str(s.status),
    )


def _episode_script_from_orm(row: EpisodeScriptORM) -> EpisodeScript:
    intent_d = json.loads(row.creative_intent_json)
    structure_d = json.loads(row.structure_json)
    beats_d = json.loads(row.beats_json)
    intent = CreativeIntent(
        genre=intent_d["genre"],
        selling_points=tuple(intent_d["selling_points"]),
        target_audience=intent_d["target_audience"],
        tone=intent_d["tone"],
        platform=intent_d["platform"],
    )
    structure = DramaticStructure(
        beats=tuple(
            StructureBeat(index=b["index"], name=b["name"], purpose=b["purpose"],
                          emotion=b["emotion"])
            for b in structure_d["beats"]
        ),
        hook=structure_d["hook"],
    )
    beats = [
        Beat(
            id=b["id"], index=b["index"], summary=b["summary"],
            emotion_in=b["emotion_in"], emotion_out=b["emotion_out"],
            dialogue_lines=[
                DialogueLine(character=d["character"], text=d["text"],
                             emotion=d.get("emotion", ""))
                for d in b.get("dialogue_lines", [])
            ],
        )
        for b in beats_d
    ]
    return EpisodeScript(
        id=row.id, episode_id=row.episode_id, creative_intent=intent,
        structure=structure, beats=beats, status=ScriptStatus(row.status),
    )


class SQLAlchemyEpisodeScriptRepository(EpisodeScriptRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, script: EpisodeScript) -> None:
        orm = _episode_script_to_orm(script)
        existing = self._session.get(EpisodeScriptORM, script.id)
        if existing:
            for k, v in vars(orm).items():
                if not k.startswith("_"):
                    setattr(existing, k, v)
        else:
            self._session.add(orm)

    def get(self, script_id: str) -> EpisodeScript | None:
        row = self._session.get(EpisodeScriptORM, script_id)
        return _episode_script_from_orm(row) if row else None

    def update(self, script: EpisodeScript) -> None:
        self.add(script)

    def list_by_episode(self, episode_id: str) -> list[EpisodeScript]:
        from sqlalchemy import select
        rows = self._session.execute(
            select(EpisodeScriptORM).where(EpisodeScriptORM.episode_id == episode_id)
        ).scalars().all()
        return [_episode_script_from_orm(row) for row in rows]

    def delete(self, script_id: str) -> None:
        row = self._session.get(EpisodeScriptORM, script_id)
        if row:
            self._session.delete(row)
