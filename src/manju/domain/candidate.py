"""多候选与导演选择领域模型（Candidate Selection Context）。

对应 §14 P1。AI 漫剧生成常对同一镜头产出多个候选图，由导演（或自动评分）择优。
本上下文把"多候选 → 评分 → 导演选择 → 锁定选中、淘汰其余"表达为可治理的领域规则：

- CandidateSet：候选集聚合根，归属某个 Shot，持有多个 CandidateArtifact。
- CandidateArtifact：候选产物实体，引用一个已落库 Artifact，可带自动评分。
- AutoQualityScore：自动质量评分值对象（0~100 + 维度明细）。
- SelectionDecision：选择决策实体，记录 decision_by / decision_reason。
- RejectReason：淘汰原因值对象。

核心不变量：
- 一个 CandidateSet 在选定后只能有一个 selected_artifact_id 绑定当前 Shot。
- 选中某候选时，其余候选自动淘汰（记录 RejectReason）。
- 被淘汰候选不能成为 selected。
- CandidateArtifact 必须引用 Artifact。

本模块只表达领域概念与不变量，不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class CandidateStatus(StrEnum):
    """候选状态。"""

    PENDING = "pending"
    SELECTED = "selected"
    REJECTED = "rejected"


class CandidateSetStatus(StrEnum):
    """候选集状态。"""

    OPEN = "open"
    DECIDED = "decided"


@dataclass(frozen=True)
class AutoQualityScore:
    """自动质量评分值对象：总分（0~100）与维度明细。"""

    overall: float
    dimensions: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0 <= self.overall <= 100:
            raise ValueError("AutoQualityScore.overall must be between 0 and 100")


@dataclass(frozen=True)
class RejectReason:
    """淘汰原因值对象。"""

    code: str
    description: str = ""

    def __post_init__(self) -> None:
        if not self.code:
            raise ValueError("RejectReason.code is required")


@dataclass
class CandidateArtifact:
    """候选产物实体：引用一个已落库 Artifact，可带自动评分与淘汰原因。"""

    id: str
    artifact_id: str
    status: CandidateStatus = CandidateStatus.PENDING
    auto_score: AutoQualityScore | None = None
    reject_reason: RejectReason | None = None

    def __post_init__(self) -> None:
        if not self.artifact_id:
            raise ValueError("CandidateArtifact must reference an Artifact")

    @classmethod
    def create(cls, artifact_id: str) -> "CandidateArtifact":
        return cls(id=str(uuid4()), artifact_id=artifact_id)

    @property
    def is_selected(self) -> bool:
        return self.status == CandidateStatus.SELECTED

    @property
    def is_rejected(self) -> bool:
        return self.status == CandidateStatus.REJECTED

    def attach_score(self, score: AutoQualityScore) -> None:
        self.auto_score = score


@dataclass
class SelectionDecision:
    """选择决策实体：记录由谁、出于何因选定了哪个候选。"""

    id: str
    candidate_set_id: str
    selected_candidate_id: str
    decision_by: str
    decision_reason: str = ""
    decided_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        candidate_set_id: str,
        selected_candidate_id: str,
        decision_by: str,
        decision_reason: str = "",
    ) -> "SelectionDecision":
        if not decision_by:
            raise ValueError("SelectionDecision.decision_by is required")
        return cls(
            id=str(uuid4()),
            candidate_set_id=candidate_set_id,
            selected_candidate_id=selected_candidate_id,
            decision_by=decision_by,
            decision_reason=decision_reason,
        )


@dataclass
class CandidateSet:
    """候选集聚合根：归属某 Shot，管理多候选的生成、评分与导演选择。"""

    id: str
    shot_id: str
    status: CandidateSetStatus = CandidateSetStatus.OPEN
    candidates: list[CandidateArtifact] = field(default_factory=list)
    selected_artifact_id: str | None = None
    decision: SelectionDecision | None = None

    @classmethod
    def create(cls, shot_id: str) -> "CandidateSet":
        if not shot_id:
            raise ValueError("CandidateSet.shot_id is required")
        return cls(id=str(uuid4()), shot_id=shot_id)

    def add_candidate(self, artifact_id: str) -> CandidateArtifact:
        """登记一个候选产物；候选集已决策后不得再加入。"""
        if self.status == CandidateSetStatus.DECIDED:
            raise ValueError("Cannot add candidate to a decided candidate set")
        candidate = CandidateArtifact.create(artifact_id=artifact_id)
        self.candidates.append(candidate)
        return candidate

    def score_candidate(self, candidate_id: str, score: AutoQualityScore) -> None:
        """为候选记录自动评分。"""
        self._candidate(candidate_id).attach_score(score)

    @property
    def is_decided(self) -> bool:
        return self.status == CandidateSetStatus.DECIDED

    @property
    def selected_candidate(self) -> CandidateArtifact | None:
        return next((c for c in self.candidates if c.is_selected), None)

    def best_by_score(self) -> CandidateArtifact | None:
        """返回自动评分最高的候选（无评分候选不参与），供自动推荐。"""
        scored = [c for c in self.candidates if c.auto_score is not None]
        if not scored:
            return None
        return max(scored, key=lambda c: c.auto_score.overall)

    def select(
        self,
        candidate_id: str,
        decision_by: str,
        decision_reason: str = "",
        reject_reason: RejectReason | None = None,
    ) -> SelectionDecision:
        """导演选择：选中一个候选，淘汰其余，绑定 selected_artifact_id 并锁定决策。

        选中后该候选成为当前 Shot 的唯一绑定；其余候选记录淘汰原因，
        被淘汰候选不能再被选为 selected。
        """
        if self.status == CandidateSetStatus.DECIDED:
            raise ValueError("Candidate set already decided")
        if not decision_by:
            raise ValueError("SelectionDecision.decision_by is required")
        selected = self._candidate(candidate_id)

        rejection = reject_reason or RejectReason(code="not_selected", description="未被选中")
        for candidate in self.candidates:
            if candidate.id == selected.id:
                candidate.status = CandidateStatus.SELECTED
                candidate.reject_reason = None
            else:
                candidate.status = CandidateStatus.REJECTED
                candidate.reject_reason = rejection

        self.selected_artifact_id = selected.artifact_id
        self.status = CandidateSetStatus.DECIDED
        self.decision = SelectionDecision.create(
            candidate_set_id=self.id,
            selected_candidate_id=selected.id,
            decision_by=decision_by,
            decision_reason=decision_reason,
        )
        return self.decision

    def _candidate(self, candidate_id: str) -> CandidateArtifact:
        for candidate in self.candidates:
            if candidate.id == candidate_id:
                return candidate
        raise ValueError("Candidate not found in this candidate set")
