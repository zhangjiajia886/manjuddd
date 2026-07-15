"""§21 规范化第一批往返持久化测试。

覆盖 QualityReview / CandidateSet 族 / KnowledgeUsage / KnowledgePolicy 的
存取往返与按外键查询，验证显式列规范化存储正确、子项明细整存还原一致。
"""
from manju.domain.candidate import AutoQualityScore, CandidateSet, CandidateStatus
from manju.domain.knowledge import (
    KnowledgeCitation,
    KnowledgePolicy,
    KnowledgeReview,
    KnowledgeTag,
    KnowledgeUsage,
    ReviewStatus,
)
from manju.domain.quality import MetricScore, QualityMetric, QualityReview, ReviewSource
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


# --- QualityReview ----------------------------------------------------------

def test_quality_review_round_trip() -> None:
    uow = build_uow()
    review = QualityReview.create(
        artifact_id="art-1", source=ReviewSource.REVIEWER_SCORE,
        metric_scores=[
            MetricScore(metric=QualityMetric.FACE_QUALITY, score=0.9),
            MetricScore(metric=QualityMetric.HAND_QUALITY, score=0.7),
        ],
        reviewer_id="rev-1", comment="脸部不错，手部一般",
    )
    review.evaluate_gate({QualityMetric.FACE_QUALITY: 0.8})
    with uow:
        uow.quality_reviews.add(review)
        uow.commit()
    with uow:
        got = uow.quality_reviews.get(review.id)
        assert got is not None
        assert got.artifact_id == "art-1"
        assert got.source == ReviewSource.REVIEWER_SCORE
        assert got.score_of(QualityMetric.FACE_QUALITY) == 0.9
        assert got.score_of(QualityMetric.HAND_QUALITY) == 0.7
        assert got.passed is True
        assert got.reviewer_id == "rev-1"


def test_quality_review_list_for_artifact() -> None:
    uow = build_uow()
    r1 = QualityReview.create(artifact_id="art-X", source=ReviewSource.AUTO_SCORE)
    r2 = QualityReview.create(artifact_id="art-X", source=ReviewSource.DIRECTOR_SCORE)
    r3 = QualityReview.create(artifact_id="art-Y", source=ReviewSource.AUTO_SCORE)
    with uow:
        uow.quality_reviews.add(r1)
        uow.quality_reviews.add(r2)
        uow.quality_reviews.add(r3)
        uow.commit()
    with uow:
        rows = uow.quality_reviews.list_for_artifact("art-X")
        assert {r.id for r in rows} == {r1.id, r2.id}


# --- CandidateSet 族 --------------------------------------------------------

def test_candidate_set_round_trip_with_decision() -> None:
    uow = build_uow()
    cs = CandidateSet.create(shot_id="shot-1")
    c0 = cs.add_candidate(artifact_id="art-0")
    c1 = cs.add_candidate(artifact_id="art-1")
    cs.score_candidate(c1.id, AutoQualityScore(overall=88, dimensions={"face": 90.0}))
    cs.select(c1.id, decision_by="director-1", decision_reason="构图最佳")
    with uow:
        uow.candidate_sets.add(cs)
        uow.commit()
    with uow:
        got = uow.candidate_sets.get(cs.id)
        assert got is not None
        assert got.shot_id == "shot-1"
        assert got.is_decided is True
        assert got.selected_artifact_id == "art-1"
        # 选中候选状态正确
        selected = got.selected_candidate
        assert selected is not None and selected.artifact_id == "art-1"
        assert selected.auto_score is not None and selected.auto_score.overall == 88
        # 其余被淘汰且记录原因
        rejected = [c for c in got.candidates if c.status == CandidateStatus.REJECTED]
        assert len(rejected) == 1
        assert rejected[0].reject_reason is not None
        # 决策可追溯
        assert got.decision is not None
        assert got.decision.decision_by == "director-1"
        assert got.decision.decision_reason == "构图最佳"


def test_candidate_set_list_for_shot() -> None:
    uow = build_uow()
    cs1 = CandidateSet.create(shot_id="shot-A")
    cs1.add_candidate(artifact_id="a-1")
    cs2 = CandidateSet.create(shot_id="shot-B")
    cs2.add_candidate(artifact_id="b-1")
    with uow:
        uow.candidate_sets.add(cs1)
        uow.candidate_sets.add(cs2)
        uow.commit()
    with uow:
        rows = uow.candidate_sets.list_for_shot("shot-A")
        assert len(rows) == 1
        assert rows[0].id == cs1.id


def test_candidate_set_open_state_round_trip() -> None:
    uow = build_uow()
    cs = CandidateSet.create(shot_id="shot-2")
    cs.add_candidate(artifact_id="art-0")
    with uow:
        uow.candidate_sets.add(cs)
        uow.commit()
    with uow:
        got = uow.candidate_sets.get(cs.id)
        assert got.is_decided is False
        assert got.decision is None
        assert len(got.candidates) == 1
        assert got.candidates[0].status == CandidateStatus.PENDING


# --- KnowledgeUsage ---------------------------------------------------------

def test_knowledge_usage_round_trip() -> None:
    uow = build_uow()
    usage = KnowledgeUsage.record(
        stage_run_id="sr-1", policy_id="pol-1", query="末世题材开场",
        citations=(
            KnowledgeCitation(source_id="src-1", chunk_id="ck-1", snippet="片段A", score=0.92),
            KnowledgeCitation(source_id="src-2", chunk_id="ck-2", snippet="片段B", score=0.81),
        ),
    )
    with uow:
        uow.knowledge_usages.add(usage)
        uow.commit()
    with uow:
        got = uow.knowledge_usages.get(usage.id)
        assert got is not None
        assert got.stage_run_id == "sr-1"
        assert got.policy_id == "pol-1"
        assert len(got.citations) == 2
        assert got.citations[0].source_id == "src-1"
        assert got.citations[0].score == 0.92


def test_knowledge_usage_list_for_stage_run() -> None:
    uow = build_uow()
    u1 = KnowledgeUsage.record(stage_run_id="sr-X", policy_id="p", query="q1")
    u2 = KnowledgeUsage.record(stage_run_id="sr-X", policy_id="p", query="q2")
    u3 = KnowledgeUsage.record(stage_run_id="sr-Y", policy_id="p", query="q3")
    with uow:
        uow.knowledge_usages.add(u1)
        uow.knowledge_usages.add(u2)
        uow.knowledge_usages.add(u3)
        uow.commit()
    with uow:
        rows = uow.knowledge_usages.list_for_stage_run("sr-X")
        assert {u.id for u in rows} == {u1.id, u2.id}


# --- KnowledgePolicy --------------------------------------------------------

def test_knowledge_policy_round_trip() -> None:
    uow = build_uow()
    policy = KnowledgePolicy.create(
        stage_name="storyboard",
        allowed_tags=(KnowledgeTag(name="镜头语言"), KnowledgeTag(name="节奏")),
        approved_only=True, top_k=8,
    )
    with uow:
        uow.knowledge_policies.add(policy)
        uow.commit()
    with uow:
        got = uow.knowledge_policies.get(policy.id)
        assert got is not None
        assert got.stage_name == "storyboard"
        assert got.required_tag_names() == {"镜头语言", "节奏"}
        assert got.approved_only is True
        assert got.top_k == 8


def test_knowledge_policy_get_for_stage() -> None:
    uow = build_uow()
    policy = KnowledgePolicy.create(stage_name="intent", top_k=3)
    with uow:
        uow.knowledge_policies.add(policy)
        uow.commit()
    with uow:
        got = uow.knowledge_policies.get_for_stage("intent")
        assert got is not None and got.id == policy.id
        assert uow.knowledge_policies.get_for_stage("missing") is None


# --- KnowledgeReview --------------------------------------------------------

def test_knowledge_review_round_trip() -> None:
    uow = build_uow()
    review = KnowledgeReview.record(
        source_id="src-1", reviewer_id="rev-1",
        decision=ReviewStatus.APPROVED, comment="资料可靠",
    )
    with uow:
        uow.knowledge_reviews.add(review)
        uow.commit()
    with uow:
        got = uow.knowledge_reviews.get(review.id)
        assert got is not None
        assert got.source_id == "src-1"
        assert got.reviewer_id == "rev-1"
        assert got.decision == ReviewStatus.APPROVED
        assert got.comment == "资料可靠"


def test_knowledge_review_list_for_source() -> None:
    uow = build_uow()
    r1 = KnowledgeReview.record(source_id="src-X", reviewer_id="a", decision=ReviewStatus.APPROVED)
    r2 = KnowledgeReview.record(source_id="src-X", reviewer_id="b", decision=ReviewStatus.REJECTED)
    r3 = KnowledgeReview.record(source_id="src-Y", reviewer_id="c", decision=ReviewStatus.APPROVED)
    with uow:
        uow.knowledge_reviews.add(r1)
        uow.knowledge_reviews.add(r2)
        uow.knowledge_reviews.add(r3)
        uow.commit()
    with uow:
        rows = uow.knowledge_reviews.list_for_source("src-X")
        assert {r.id for r in rows} == {r1.id, r2.id}
