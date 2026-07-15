"""§21 规范化第一批仓储实现。

覆盖 QualityReview / CandidateSet 族 / KnowledgeUsage / KnowledgePolicy。
沿用既有 SQLAlchemyProjectRepository 的 add(upsert)+get 模式与 _to_orm/_from_orm 映射约定，
显式列存储，子项明细随聚合整存为 JSON。
"""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from manju.domain.candidate import (
    AutoQualityScore,
    CandidateArtifact,
    CandidateSet,
    CandidateSetStatus,
    CandidateStatus,
    RejectReason,
    SelectionDecision,
)
from manju.domain.image_knowledge import (
    ImageAsset,
    ImageEmbedding,
    ImageTag,
    ImageType,
)
from manju.domain.video_knowledge import (
    VideoAsset,
    VideoEmbedding,
    VideoFrame,
    VideoSegment,
    VideoTag,
    VideoType,
)
from manju.domain.storyboard import (
    CameraAngle,
    CameraMovement,
    CameraPlan,
    CompositionPlan,
    LightingPlan,
    PerformancePlan,
    RhythmPlan,
    Scene,
    Shot,
    ShotSize,
    Storyboard,
    StoryboardStatus,
)
from manju.domain.character import (
    Character,
    CharacterProfile,
    CharacterReferenceAsset,
    CharacterRole,
    CharacterVisualBible,
    Costume,
    VisualIdentityStatus,
    VoiceProfile,
)
from manju.domain.workflow import WorkflowStage, WorkflowTemplate
from manju.domain.case_study import CaseHighlight, CaseStudy, CaseStudyCategory
from manju.domain.knowledge import (
    KnowledgeCitation,
    KnowledgePolicy,
    KnowledgeReview,
    KnowledgeTag,
    KnowledgeUsage,
    ReviewStatus,
)
from manju.domain.quality import (
    MetricScore,
    QualityMetric,
    QualityReview,
    ReviewSource,
)
from manju.infrastructure.orm_models import (
    CandidateArtifactORM,
    CandidateSetORM,
    CaseStudyORM,
    CharacterORM,
    ImageAssetORM,
    KnowledgePolicyORM,
    KnowledgeReviewORM,
    KnowledgeUsageORM,
    QualityReviewORM,
    SelectionDecisionORM,
    StoryboardORM,
    VideoAssetORM,
    WorkflowTemplateORM,
)


def _upsert(session: Session, orm_cls, pk: str, orm) -> None:
    """通用 upsert：存在则逐字段覆盖，否则新增。"""
    existing = session.get(orm_cls, pk)
    if existing:
        for k, v in vars(orm).items():
            if not k.startswith("_"):
                setattr(existing, k, v)
    else:
        session.add(orm)


# ---------------------------------------------------------------------------
# QualityReview
# ---------------------------------------------------------------------------

def _quality_review_to_orm(r: QualityReview) -> QualityReviewORM:
    return QualityReviewORM(
        id=r.id, artifact_id=r.artifact_id, source=str(r.source),
        reviewer_id=r.reviewer_id, comment=r.comment, passed=r.passed,
        metric_scores_json=json.dumps(
            [{"metric": str(m.metric), "score": m.score} for m in r.metric_scores],
            ensure_ascii=False,
        ),
        created_at=r.created_at,
    )


def _quality_review_from_orm(row: QualityReviewORM) -> QualityReview:
    return QualityReview(
        id=row.id, artifact_id=row.artifact_id, source=ReviewSource(row.source),
        metric_scores=[
            MetricScore(metric=QualityMetric(d["metric"]), score=d["score"])
            for d in json.loads(row.metric_scores_json)
        ],
        reviewer_id=row.reviewer_id, comment=row.comment, passed=row.passed,
        created_at=row.created_at,
    )


class SQLAlchemyQualityReviewRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, review: QualityReview) -> None:
        _upsert(self._session, QualityReviewORM, review.id, _quality_review_to_orm(review))

    def get(self, review_id: str) -> QualityReview | None:
        row = self._session.get(QualityReviewORM, review_id)
        return _quality_review_from_orm(row) if row else None

    def list_for_artifact(self, artifact_id: str) -> list[QualityReview]:
        rows = self._session.execute(
            select(QualityReviewORM).where(QualityReviewORM.artifact_id == artifact_id)
        ).scalars().all()
        return [_quality_review_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# CandidateSet（聚合根 + 子表 CandidateArtifact + SelectionDecision）
# ---------------------------------------------------------------------------

def _candidate_artifact_to_orm(set_id: str, c: CandidateArtifact) -> CandidateArtifactORM:
    return CandidateArtifactORM(
        id=c.id, candidate_set_id=set_id, artifact_id=c.artifact_id, status=str(c.status),
        auto_score_overall=c.auto_score.overall if c.auto_score else None,
        auto_score_dimensions_json=(
            json.dumps(c.auto_score.dimensions, ensure_ascii=False) if c.auto_score else None
        ),
        reject_reason_code=c.reject_reason.code if c.reject_reason else None,
        reject_reason_description=c.reject_reason.description if c.reject_reason else None,
    )


def _candidate_artifact_from_orm(row: CandidateArtifactORM) -> CandidateArtifact:
    auto_score = None
    if row.auto_score_overall is not None:
        auto_score = AutoQualityScore(
            overall=row.auto_score_overall,
            dimensions=json.loads(row.auto_score_dimensions_json or "{}"),
        )
    reject_reason = None
    if row.reject_reason_code is not None:
        reject_reason = RejectReason(
            code=row.reject_reason_code, description=row.reject_reason_description or ""
        )
    return CandidateArtifact(
        id=row.id, artifact_id=row.artifact_id, status=CandidateStatus(row.status),
        auto_score=auto_score, reject_reason=reject_reason,
    )


def _selection_decision_to_orm(d: SelectionDecision) -> SelectionDecisionORM:
    return SelectionDecisionORM(
        id=d.id, candidate_set_id=d.candidate_set_id,
        selected_candidate_id=d.selected_candidate_id, decision_by=d.decision_by,
        decision_reason=d.decision_reason, decided_at=d.decided_at,
    )


def _selection_decision_from_orm(row: SelectionDecisionORM) -> SelectionDecision:
    return SelectionDecision(
        id=row.id, candidate_set_id=row.candidate_set_id,
        selected_candidate_id=row.selected_candidate_id, decision_by=row.decision_by,
        decision_reason=row.decision_reason, decided_at=row.decided_at,
    )


class SQLAlchemyCandidateSetRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, candidate_set: CandidateSet) -> None:
        _upsert(
            self._session, CandidateSetORM, candidate_set.id,
            CandidateSetORM(
                id=candidate_set.id, shot_id=candidate_set.shot_id,
                status=str(candidate_set.status),
                selected_artifact_id=candidate_set.selected_artifact_id,
            ),
        )
        # 子候选：逐条 upsert
        for candidate in candidate_set.candidates:
            _upsert(
                self._session, CandidateArtifactORM, candidate.id,
                _candidate_artifact_to_orm(candidate_set.id, candidate),
            )
        # 决策：仅在已决策时持久化
        if candidate_set.decision is not None:
            _upsert(
                self._session, SelectionDecisionORM, candidate_set.decision.id,
                _selection_decision_to_orm(candidate_set.decision),
            )

    def get(self, candidate_set_id: str) -> CandidateSet | None:
        row = self._session.get(CandidateSetORM, candidate_set_id)
        if row is None:
            return None
        candidate_rows = self._session.execute(
            select(CandidateArtifactORM).where(
                CandidateArtifactORM.candidate_set_id == candidate_set_id
            )
        ).scalars().all()
        decision_row = self._session.execute(
            select(SelectionDecisionORM).where(
                SelectionDecisionORM.candidate_set_id == candidate_set_id
            )
        ).scalars().first()
        return CandidateSet(
            id=row.id, shot_id=row.shot_id, status=CandidateSetStatus(row.status),
            candidates=[_candidate_artifact_from_orm(c) for c in candidate_rows],
            selected_artifact_id=row.selected_artifact_id,
            decision=_selection_decision_from_orm(decision_row) if decision_row else None,
        )

    def list_for_shot(self, shot_id: str) -> list[CandidateSet]:
        rows = self._session.execute(
            select(CandidateSetORM.id).where(CandidateSetORM.shot_id == shot_id)
        ).scalars().all()
        return [self.get(cs_id) for cs_id in rows]


# ---------------------------------------------------------------------------
# KnowledgeUsage
# ---------------------------------------------------------------------------

def _knowledge_usage_to_orm(u: KnowledgeUsage) -> KnowledgeUsageORM:
    return KnowledgeUsageORM(
        id=u.id, stage_run_id=u.stage_run_id, policy_id=u.policy_id, query=u.query,
        citations_json=json.dumps(
            [
                {"source_id": c.source_id, "chunk_id": c.chunk_id,
                 "snippet": c.snippet, "score": c.score}
                for c in u.citations
            ],
            ensure_ascii=False,
        ),
        created_at=u.created_at,
    )


def _knowledge_usage_from_orm(row: KnowledgeUsageORM) -> KnowledgeUsage:
    return KnowledgeUsage(
        id=row.id, stage_run_id=row.stage_run_id, policy_id=row.policy_id, query=row.query,
        citations=tuple(
            KnowledgeCitation(
                source_id=c["source_id"], chunk_id=c["chunk_id"],
                snippet=c["snippet"], score=c["score"],
            )
            for c in json.loads(row.citations_json)
        ),
        created_at=row.created_at,
    )


class SQLAlchemyKnowledgeUsageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, usage: KnowledgeUsage) -> None:
        _upsert(self._session, KnowledgeUsageORM, usage.id, _knowledge_usage_to_orm(usage))

    def get(self, usage_id: str) -> KnowledgeUsage | None:
        row = self._session.get(KnowledgeUsageORM, usage_id)
        return _knowledge_usage_from_orm(row) if row else None

    def list_for_stage_run(self, stage_run_id: str) -> list[KnowledgeUsage]:
        rows = self._session.execute(
            select(KnowledgeUsageORM).where(
                KnowledgeUsageORM.stage_run_id == stage_run_id
            )
        ).scalars().all()
        return [_knowledge_usage_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# KnowledgePolicy
# ---------------------------------------------------------------------------

def _knowledge_policy_to_orm(p: KnowledgePolicy) -> KnowledgePolicyORM:
    return KnowledgePolicyORM(
        id=p.id, stage_name=p.stage_name,
        allowed_tags_json=json.dumps([t.name for t in p.allowed_tags], ensure_ascii=False),
        approved_only=p.approved_only, top_k=p.top_k,
    )


def _knowledge_policy_from_orm(row: KnowledgePolicyORM) -> KnowledgePolicy:
    return KnowledgePolicy(
        id=row.id, stage_name=row.stage_name,
        allowed_tags=tuple(KnowledgeTag(name=n) for n in json.loads(row.allowed_tags_json)),
        approved_only=row.approved_only, top_k=row.top_k,
    )


class SQLAlchemyKnowledgePolicyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, policy: KnowledgePolicy) -> None:
        _upsert(self._session, KnowledgePolicyORM, policy.id, _knowledge_policy_to_orm(policy))

    def get(self, policy_id: str) -> KnowledgePolicy | None:
        row = self._session.get(KnowledgePolicyORM, policy_id)
        return _knowledge_policy_from_orm(row) if row else None

    def get_for_stage(self, stage_name: str) -> KnowledgePolicy | None:
        row = self._session.execute(
            select(KnowledgePolicyORM).where(KnowledgePolicyORM.stage_name == stage_name)
        ).scalars().first()
        return _knowledge_policy_from_orm(row) if row else None


# ---------------------------------------------------------------------------
# KnowledgeReview
# ---------------------------------------------------------------------------

def _knowledge_review_to_orm(r: KnowledgeReview) -> KnowledgeReviewORM:
    return KnowledgeReviewORM(
        id=r.id, source_id=r.source_id, reviewer_id=r.reviewer_id,
        decision=str(r.decision), comment=r.comment,
    )


def _knowledge_review_from_orm(row: KnowledgeReviewORM) -> KnowledgeReview:
    return KnowledgeReview(
        id=row.id, source_id=row.source_id, reviewer_id=row.reviewer_id,
        decision=ReviewStatus(row.decision), comment=row.comment,
    )


class SQLAlchemyKnowledgeReviewRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, review: KnowledgeReview) -> None:
        _upsert(self._session, KnowledgeReviewORM, review.id, _knowledge_review_to_orm(review))

    def get(self, review_id: str) -> KnowledgeReview | None:
        row = self._session.get(KnowledgeReviewORM, review_id)
        return _knowledge_review_from_orm(row) if row else None

    def list_for_source(self, source_id: str) -> list[KnowledgeReview]:
        rows = self._session.execute(
            select(KnowledgeReviewORM).where(KnowledgeReviewORM.source_id == source_id)
        ).scalars().all()
        return [_knowledge_review_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# ImageAsset（多模态知识资产，路径 Y：tags/embedding 随聚合整存）
# ---------------------------------------------------------------------------

def _image_embedding_to_dict(e: ImageEmbedding | None) -> dict | None:
    if e is None:
        return None
    return {"vector_id": e.vector_id, "model": e.model, "dim": e.dim}


def _image_asset_to_orm(a: ImageAsset) -> ImageAssetORM:
    return ImageAssetORM(
        id=a.id, title=a.title, image_type=str(a.image_type), uri=a.uri,
        status=str(a.status), ocr_text=a.ocr_text,
        tags_json=json.dumps([t.name for t in a.tags], ensure_ascii=False),
        embedding_json=(
            json.dumps(_image_embedding_to_dict(a.embedding), ensure_ascii=False)
            if a.embedding else None
        ),
        width=a.width, height=a.height, created_at=a.created_at,
    )


def _image_asset_from_orm(row: ImageAssetORM) -> ImageAsset:
    embedding = None
    if row.embedding_json:
        d = json.loads(row.embedding_json)
        embedding = ImageEmbedding(vector_id=d["vector_id"], model=d["model"], dim=d["dim"])
    return ImageAsset(
        id=row.id, title=row.title, image_type=ImageType(row.image_type), uri=row.uri,
        status=ReviewStatus(row.status), ocr_text=row.ocr_text,
        tags=tuple(ImageTag(name=n) for n in json.loads(row.tags_json)),
        embedding=embedding, width=row.width, height=row.height,
        created_at=row.created_at,
    )


class SQLAlchemyImageAssetRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, asset: ImageAsset) -> None:
        _upsert(self._session, ImageAssetORM, asset.id, _image_asset_to_orm(asset))

    def get(self, asset_id: str) -> ImageAsset | None:
        row = self._session.get(ImageAssetORM, asset_id)
        return _image_asset_from_orm(row) if row else None

    def list_approved(self) -> list[ImageAsset]:
        rows = self._session.execute(
            select(ImageAssetORM).where(ImageAssetORM.status == str(ReviewStatus.APPROVED))
        ).scalars().all()
        return [_image_asset_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# VideoAsset（含 VideoSegment 子实体，路径 Y：segments/frames/embedding 随聚合整存）
# ---------------------------------------------------------------------------

def _video_embedding_to_dict(e: VideoEmbedding | None) -> dict | None:
    if e is None:
        return None
    return {"vector_id": e.vector_id, "model": e.model, "dim": e.dim}


def _video_segment_to_dict(s: VideoSegment) -> dict:
    return {
        "id": s.id, "asset_id": s.asset_id, "index": s.index,
        "start_ms": s.start_ms, "end_ms": s.end_ms, "subtitle": s.subtitle,
        "frames": [{"timecode_ms": f.timecode_ms, "uri": f.uri} for f in s.frames],
        "tags": [t.name for t in s.tags],
        "embedding": _video_embedding_to_dict(s.embedding),
    }


def _video_segment_from_dict(d: dict) -> VideoSegment:
    emb = d.get("embedding")
    return VideoSegment(
        id=d["id"], asset_id=d["asset_id"], index=d["index"],
        start_ms=d["start_ms"], end_ms=d["end_ms"], subtitle=d.get("subtitle", ""),
        frames=tuple(
            VideoFrame(timecode_ms=f["timecode_ms"], uri=f["uri"])
            for f in d.get("frames", [])
        ),
        tags=tuple(VideoTag(name=n) for n in d.get("tags", [])),
        embedding=(
            VideoEmbedding(vector_id=emb["vector_id"], model=emb["model"], dim=emb["dim"])
            if emb else None
        ),
    )


def _video_asset_to_orm(a: VideoAsset) -> VideoAssetORM:
    return VideoAssetORM(
        id=a.id, title=a.title, video_type=str(a.video_type), uri=a.uri,
        duration_ms=a.duration_ms, status=str(a.status),
        tags_json=json.dumps([t.name for t in a.tags], ensure_ascii=False),
        segments_json=json.dumps(
            [_video_segment_to_dict(s) for s in a.segments], ensure_ascii=False
        ),
        created_at=a.created_at,
    )


def _video_asset_from_orm(row: VideoAssetORM) -> VideoAsset:
    return VideoAsset(
        id=row.id, title=row.title, video_type=VideoType(row.video_type), uri=row.uri,
        duration_ms=row.duration_ms, status=ReviewStatus(row.status),
        tags=tuple(VideoTag(name=n) for n in json.loads(row.tags_json)),
        segments=[_video_segment_from_dict(s) for s in json.loads(row.segments_json)],
        created_at=row.created_at,
    )


class SQLAlchemyVideoAssetRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, asset: VideoAsset) -> None:
        _upsert(self._session, VideoAssetORM, asset.id, _video_asset_to_orm(asset))

    def get(self, asset_id: str) -> VideoAsset | None:
        row = self._session.get(VideoAssetORM, asset_id)
        return _video_asset_from_orm(row) if row else None

    def list_approved(self) -> list[VideoAsset]:
        rows = self._session.execute(
            select(VideoAssetORM).where(VideoAssetORM.status == str(ReviewStatus.APPROVED))
        ).scalars().all()
        return [_video_asset_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# Storyboard（聚合根，路径 Y：scenes/shots 及各 plan 值对象随聚合整存）
# ---------------------------------------------------------------------------

def _scene_to_dict(s: Scene) -> dict:
    return {
        "id": s.id, "index": s.index, "location": s.location,
        "time_of_day": s.time_of_day, "characters": list(s.characters),
        "dramatic_goal": s.dramatic_goal,
    }


def _scene_from_dict(d: dict) -> Scene:
    return Scene(
        id=d["id"], index=d["index"], location=d["location"],
        time_of_day=d["time_of_day"], characters=tuple(d.get("characters", [])),
        dramatic_goal=d.get("dramatic_goal", ""),
    )


def _shot_to_dict(s: Shot) -> dict:
    return {
        "id": s.id, "scene_id": s.scene_id, "shot_index": s.shot_index,
        "duration_sec": s.duration_sec, "dramatic_purpose": s.dramatic_purpose,
        "camera_plan": {
            "shot_size": str(s.camera_plan.shot_size),
            "camera_angle": str(s.camera_plan.camera_angle),
            "camera_movement": str(s.camera_plan.camera_movement),
        },
        "performance_plan": {
            "action": s.performance_plan.action,
            "expression": s.performance_plan.expression,
            "emotion": s.performance_plan.emotion,
        },
        "composition_plan": {
            "subject_position": s.composition_plan.subject_position,
            "foreground": s.composition_plan.foreground,
            "background": s.composition_plan.background,
        },
        "lighting_plan": {
            "key_light": s.lighting_plan.key_light,
            "color_temperature": s.lighting_plan.color_temperature,
            "mood": s.lighting_plan.mood,
        },
        "rhythm_plan": {
            "pace": s.rhythm_plan.pace,
            "hold_ratio": s.rhythm_plan.hold_ratio,
            "cut_on": s.rhythm_plan.cut_on,
        },
        "location": s.location,
        "character_ids": list(s.character_ids),
        "costumes": dict(s.costumes),
        "action_in": s.action_in, "action_out": s.action_out,
        "emotion_in": s.emotion_in, "emotion_out": s.emotion_out,
        "image_prompt": s.image_prompt, "video_prompt": s.video_prompt,
        "image_artifact_id": s.image_artifact_id,
        "video_artifact_id": s.video_artifact_id, "locked": s.locked,
    }


def _shot_from_dict(d: dict) -> Shot:
    cp = d["camera_plan"]
    pp = d.get("performance_plan", {})
    comp = d.get("composition_plan", {})
    lp = d.get("lighting_plan", {})
    rp = d.get("rhythm_plan", {})
    return Shot(
        id=d["id"], scene_id=d["scene_id"], shot_index=d["shot_index"],
        duration_sec=d["duration_sec"], dramatic_purpose=d["dramatic_purpose"],
        camera_plan=CameraPlan(
            shot_size=ShotSize(cp["shot_size"]),
            camera_angle=CameraAngle(cp["camera_angle"]),
            camera_movement=CameraMovement(cp["camera_movement"]),
        ),
        performance_plan=PerformancePlan(
            action=pp.get("action", ""), expression=pp.get("expression", ""),
            emotion=pp.get("emotion", ""),
        ),
        composition_plan=CompositionPlan(
            subject_position=comp.get("subject_position", "center"),
            foreground=comp.get("foreground", ""), background=comp.get("background", ""),
        ),
        lighting_plan=LightingPlan(
            key_light=lp.get("key_light", ""),
            color_temperature=lp.get("color_temperature", ""), mood=lp.get("mood", ""),
        ),
        rhythm_plan=RhythmPlan(
            pace=rp.get("pace", "medium"), hold_ratio=rp.get("hold_ratio", 1.0),
            cut_on=rp.get("cut_on", ""),
        ),
        location=d.get("location", ""),
        character_ids=tuple(d.get("character_ids", ())),
        costumes=dict(d.get("costumes", {})),
        action_in=d.get("action_in", ""), action_out=d.get("action_out", ""),
        emotion_in=d.get("emotion_in", ""), emotion_out=d.get("emotion_out", ""),
        image_prompt=d.get("image_prompt", ""), video_prompt=d.get("video_prompt", ""),
        image_artifact_id=d.get("image_artifact_id"),
        video_artifact_id=d.get("video_artifact_id"), locked=d.get("locked", False),
    )


def _storyboard_to_orm(sb: Storyboard) -> StoryboardORM:
    return StoryboardORM(
        id=sb.id, episode_id=sb.episode_id, version=sb.version, status=str(sb.status),
        scenes_json=json.dumps([_scene_to_dict(s) for s in sb.scenes], ensure_ascii=False),
        shots_json=json.dumps([_shot_to_dict(s) for s in sb.shots], ensure_ascii=False),
    )


def _storyboard_from_orm(row: StoryboardORM) -> Storyboard:
    return Storyboard(
        id=row.id, episode_id=row.episode_id, version=row.version,
        status=StoryboardStatus(row.status),
        scenes=[_scene_from_dict(d) for d in json.loads(row.scenes_json)],
        shots=[_shot_from_dict(d) for d in json.loads(row.shots_json)],
    )


class SQLAlchemyStoryboardRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, storyboard: Storyboard) -> None:
        _upsert(self._session, StoryboardORM, storyboard.id, _storyboard_to_orm(storyboard))

    def get(self, storyboard_id: str) -> Storyboard | None:
        row = self._session.get(StoryboardORM, storyboard_id)
        return _storyboard_from_orm(row) if row else None

    def list_all(self) -> list[Storyboard]:
        rows = self._session.execute(select(StoryboardORM)).scalars().all()
        return [_storyboard_from_orm(r) for r in rows]

    def find_by_shot(self, shot_id: str) -> tuple[Storyboard, Shot] | None:
        for storyboard in self.list_all():
            for shot in storyboard.shots:
                if shot.id == shot_id:
                    return storyboard, shot
        return None


# ---------------------------------------------------------------------------
# Character（聚合根，路径 Y：profile/visual_bible/voice_profile 值对象与
# reference_assets/costumes 子项随聚合整存）
# ---------------------------------------------------------------------------

def _character_to_orm(c: Character) -> CharacterORM:
    return CharacterORM(
        id=c.id, project_id=c.project_id, name=c.name, role=str(c.role),
        visual_identity_status=str(c.visual_identity_status),
        profile_json=(
            json.dumps({
                "personality": c.profile.personality, "appearance": c.profile.appearance,
                "age_range": c.profile.age_range, "background": c.profile.background,
            }, ensure_ascii=False) if c.profile else None
        ),
        visual_bible_json=(
            json.dumps({
                "face_anchor": c.visual_bible.face_anchor, "hair": c.visual_bible.hair,
                "body_type": c.visual_bible.body_type,
                "visual_keywords": list(c.visual_bible.visual_keywords),
            }, ensure_ascii=False) if c.visual_bible else None
        ),
        voice_profile_json=(
            json.dumps({
                "timbre": c.voice_profile.timbre, "speed": c.voice_profile.speed,
                "language": c.voice_profile.language,
            }, ensure_ascii=False) if c.voice_profile else None
        ),
        reference_assets_json=json.dumps([
            {"id": a.id, "character_id": a.character_id, "artifact_id": a.artifact_id,
             "description": a.description}
            for a in c.reference_assets
        ], ensure_ascii=False),
        costumes_json=json.dumps([
            {"name": cs.name, "description": cs.description, "scene_scope": cs.scene_scope}
            for cs in c.costumes
        ], ensure_ascii=False),
    )


def _character_from_orm(row: CharacterORM) -> Character:
    profile = None
    if row.profile_json:
        p = json.loads(row.profile_json)
        profile = CharacterProfile(
            personality=p["personality"], appearance=p["appearance"],
            age_range=p.get("age_range", ""), background=p.get("background", ""),
        )
    visual_bible = None
    if row.visual_bible_json:
        v = json.loads(row.visual_bible_json)
        visual_bible = CharacterVisualBible(
            face_anchor=v["face_anchor"], hair=v["hair"], body_type=v["body_type"],
            visual_keywords=tuple(v.get("visual_keywords", [])),
        )
    voice_profile = None
    if row.voice_profile_json:
        vp = json.loads(row.voice_profile_json)
        voice_profile = VoiceProfile(
            timbre=vp["timbre"], speed=vp.get("speed", "normal"),
            language=vp.get("language", "zh"),
        )
    return Character(
        id=row.id, project_id=row.project_id, name=row.name,
        role=CharacterRole(row.role),
        profile=profile, visual_bible=visual_bible, voice_profile=voice_profile,
        reference_assets=[
            CharacterReferenceAsset(
                id=a["id"], character_id=a["character_id"], artifact_id=a["artifact_id"],
                description=a.get("description", ""),
            )
            for a in json.loads(row.reference_assets_json)
        ],
        costumes=[
            Costume(name=c["name"], description=c["description"],
                    scene_scope=c.get("scene_scope", ""))
            for c in json.loads(row.costumes_json)
        ],
        visual_identity_status=VisualIdentityStatus(row.visual_identity_status),
    )


class SQLAlchemyCharacterRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, character: Character) -> None:
        _upsert(self._session, CharacterORM, character.id, _character_to_orm(character))

    def get(self, character_id: str) -> Character | None:
        row = self._session.get(CharacterORM, character_id)
        return _character_from_orm(row) if row else None

    def list_for_project(self, project_id: str) -> list[Character]:
        rows = self._session.execute(
            select(CharacterORM).where(CharacterORM.project_id == project_id)
        ).scalars().all()
        return [_character_from_orm(r) for r in rows]

    def list_all(self) -> list[Character]:
        rows = self._session.execute(select(CharacterORM)).scalars().all()
        return [_character_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# WorkflowTemplate（可复用工作流定义，路径 Y：stages 值对象随模板整存）
# ---------------------------------------------------------------------------

def _stage_to_dict(s: WorkflowStage) -> dict:
    return {
        "stage_name": s.stage_name, "stage_type": s.stage_type, "executor": s.executor,
        "agent_type": s.agent_type, "agent_policy_id": s.agent_policy_id,
        "depends_on": list(s.depends_on), "approval_policy": s.approval_policy,
        "prompt_template_id": s.prompt_template_id,
        "model_call_point_id": s.model_call_point_id,
    }


def _stage_from_dict(d: dict) -> WorkflowStage:
    return WorkflowStage(
        stage_name=d["stage_name"], stage_type=d["stage_type"], executor=d["executor"],
        agent_type=d["agent_type"], agent_policy_id=d["agent_policy_id"],
        depends_on=tuple(d.get("depends_on", [])), approval_policy=d.get("approval_policy", "auto"),
        prompt_template_id=d.get("prompt_template_id"),
        model_call_point_id=d.get("model_call_point_id"),
    )


def _workflow_template_to_orm(t: WorkflowTemplate) -> WorkflowTemplateORM:
    return WorkflowTemplateORM(
        id=t.id, template_id=t.template_id, version=t.version, name=t.name,
        platform=t.platform, enabled=t.enabled,
        stages_json=json.dumps([_stage_to_dict(s) for s in t.stages], ensure_ascii=False),
    )


def _workflow_template_from_orm(row: WorkflowTemplateORM) -> WorkflowTemplate:
    return WorkflowTemplate(
        id=row.id, template_id=row.template_id, version=row.version, name=row.name,
        platform=row.platform, enabled=row.enabled,
        stages=[_stage_from_dict(d) for d in json.loads(row.stages_json)],
    )


class SQLAlchemyWorkflowTemplateRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, template: WorkflowTemplate) -> None:
        _upsert(self._session, WorkflowTemplateORM, template.id, _workflow_template_to_orm(template))

    def get(self, template_pk: str) -> WorkflowTemplate | None:
        row = self._session.get(WorkflowTemplateORM, template_pk)
        return _workflow_template_from_orm(row) if row else None

    def get_by_template_id(self, template_id: str, version: int) -> WorkflowTemplate | None:
        row = self._session.execute(
            select(WorkflowTemplateORM).where(
                WorkflowTemplateORM.template_id == template_id,
                WorkflowTemplateORM.version == version,
            )
        ).scalars().first()
        return _workflow_template_from_orm(row) if row else None

    def list_enabled(self) -> list[WorkflowTemplate]:
        rows = self._session.execute(
            select(WorkflowTemplateORM).where(WorkflowTemplateORM.enabled.is_(True))
        ).scalars().all()
        return [_workflow_template_from_orm(r) for r in rows]


# ---------------------------------------------------------------------------
# CaseStudy（成功案例库聚合，路径 Y：highlights/tags 随聚合整存）
# ---------------------------------------------------------------------------

def _case_study_to_orm(c: CaseStudy) -> CaseStudyORM:
    return CaseStudyORM(
        id=c.id, title=c.title, category=str(c.category), summary=c.summary,
        project_id=c.project_id, episode_id=c.episode_id,
        workflow_run_id=c.workflow_run_id, rating=c.rating,
        highlights_json=json.dumps(
            [{"aspect": h.aspect, "note": h.note} for h in c.highlights],
            ensure_ascii=False,
        ),
        tags_json=json.dumps(list(c.tags), ensure_ascii=False),
        created_at=c.created_at,
    )


def _case_study_from_orm(row: CaseStudyORM) -> CaseStudy:
    return CaseStudy(
        id=row.id, title=row.title, category=CaseStudyCategory(row.category),
        summary=row.summary, project_id=row.project_id, episode_id=row.episode_id,
        workflow_run_id=row.workflow_run_id, rating=row.rating,
        highlights=[
            CaseHighlight(aspect=h["aspect"], note=h.get("note", ""))
            for h in json.loads(row.highlights_json)
        ],
        tags=tuple(json.loads(row.tags_json)),
        created_at=row.created_at,
    )


class SQLAlchemyCaseStudyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, case_study: CaseStudy) -> None:
        _upsert(self._session, CaseStudyORM, case_study.id, _case_study_to_orm(case_study))

    def get(self, case_study_id: str) -> CaseStudy | None:
        row = self._session.get(CaseStudyORM, case_study_id)
        return _case_study_from_orm(row) if row else None

    def list_all(self) -> list[CaseStudy]:
        rows = self._session.execute(select(CaseStudyORM)).scalars().all()
        return [_case_study_from_orm(r) for r in rows]

    def list_by_category(self, category: CaseStudyCategory) -> list[CaseStudy]:
        rows = self._session.execute(
            select(CaseStudyORM).where(CaseStudyORM.category == str(category))
        ).scalars().all()
        return [_case_study_from_orm(r) for r in rows]

    def list_for_project(self, project_id: str) -> list[CaseStudy]:
        rows = self._session.execute(
            select(CaseStudyORM).where(CaseStudyORM.project_id == project_id)
        ).scalars().all()
        return [_case_study_from_orm(r) for r in rows]
