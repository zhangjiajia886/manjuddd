"""CandidateImageService——单镜头多候选生成、自动评分与导演选择的应用层用例。

对应 §14 P1。在单镜头出图（§13.2）基础上扩展为"一镜多候选"：

- 为一个 Shot 生成 N 个候选图，每个候选都经 ModelInvocationService 调用并落为
  IMAGE Artifact，组织进 CandidateSet 聚合。
- 通过可注入的 AutoQualityScorer（默认 Fake）为每个候选打自动质量分。
- 导演选择（select）选中一个候选：绑定其 Artifact 为 Shot 的图片、锁定该 Artifact、
  淘汰其余候选并记录决策。

生成阶段不直接持久化（与 WorkflowEngine / ShotImageService 一致），由上层在
UnitOfWork 内决定落库时机。
"""
from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4

from manju.application.model_governance.gateways import ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.candidate import (
    AutoQualityScore,
    CandidateSet,
    RejectReason,
    SelectionDecision,
)
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.storyboard import Shot
from manju.domain.workflow import StepRun


class AutoQualityScorer(Protocol):
    """自动评分 Port：对候选图产出质量分。真实实现由打分模型适配，测试用 Fake。"""

    def score(self, artifact: Artifact, shot: Shot) -> AutoQualityScore:
        ...


class FakeAutoQualityScorer:
    """Fake 自动评分器：用 artifact uri 的稳定哈希产出确定性分数，便于测试。"""

    def score(self, artifact: Artifact, shot: Shot) -> AutoQualityScore:
        overall = float(abs(hash(artifact.uri)) % 101)
        return AutoQualityScore(overall=overall, dimensions={"aesthetic": overall})


@dataclass
class CandidateGenerationResult:
    """多候选生成结果：候选集聚合 + 候选 Artifact 查找表 + 失败 StepRun。"""

    candidate_set: CandidateSet
    artifacts: dict[str, Artifact] = field(default_factory=dict)
    failed_step_runs: list[StepRun] = field(default_factory=list)


class CandidateImageService:
    """多候选图片生成与导演选择服务。"""

    def __init__(
        self,
        gateway: ModelGateway,
        call_point: ModelCallPoint,
        binding: ModelBinding,
        invocation_service: ModelInvocationService,
        scorer: AutoQualityScorer | None = None,
    ) -> None:
        self._gateway = gateway
        self._call_point = call_point
        self._binding = binding
        self._invocation_service = invocation_service
        self._scorer = scorer or FakeAutoQualityScorer()

    def generate_candidates(
        self,
        shot: Shot,
        stage_run_id: str,
        count: int = 3,
    ) -> CandidateGenerationResult:
        """为单个 Shot 生成 count 个候选图并自动评分，返回候选集与产物查找表。"""
        if count < 1:
            raise ValueError("candidate count must be at least 1")
        result = CandidateGenerationResult(candidate_set=CandidateSet.create(shot_id=shot.id))
        for index in range(count):
            self._generate_one(shot, stage_run_id, index, result)
        return result

    def select(
        self,
        result: CandidateGenerationResult,
        candidate_id: str,
        shot: Shot,
        decision_by: str,
        decision_reason: str = "",
        reject_reason: RejectReason | None = None,
    ) -> SelectionDecision:
        """导演选择：选中候选，绑定并锁定其 Artifact 到 Shot，淘汰其余。"""
        decision = result.candidate_set.select(
            candidate_id=candidate_id,
            decision_by=decision_by,
            decision_reason=decision_reason,
            reject_reason=reject_reason,
        )
        selected_id = result.candidate_set.selected_artifact_id
        shot.attach_image(selected_id)
        selected_artifact = result.artifacts.get(selected_id)
        if selected_artifact is not None:
            selected_artifact.lock()
        return decision

    def _generate_one(
        self,
        shot: Shot,
        stage_run_id: str,
        index: int,
        result: CandidateGenerationResult,
    ) -> None:
        step_run = StepRun(
            id=str(uuid4()),
            stage_run_id=stage_run_id,
            target_type="shot_candidate",
            target_id=shot.id,
        )
        payload = {
            "shot_id": shot.id,
            "image_prompt": shot.image_prompt,
            "candidate_index": index,
        }
        step_run.start(input_snapshot=payload)

        invocation = self._invocation_service.call(
            gateway=self._gateway,
            call_point=self._call_point,
            binding=self._binding,
            payload=payload,
            stage_run_id=stage_run_id,
            step_run_id=step_run.id,
        )

        if invocation.status != InvocationStatus.SUCCEEDED:
            step_run.fail(invocation.error_message or "candidate generation failed")
            result.failed_step_runs.append(step_run)
            return

        image_uri = str((invocation.output_snapshot or {}).get("image_uri", ""))
        artifact = Artifact.create(
            artifact_type=ArtifactType.IMAGE,
            uri=f"{image_uri}#cand{index}",
            owner_type="shot",
            owner_id=shot.id,
            created_by_step_run_id=step_run.id,
        )
        candidate = result.candidate_set.add_candidate(artifact_id=artifact.id)
        score = self._scorer.score(artifact, shot)
        artifact.score(score.overall)
        result.candidate_set.score_candidate(candidate.id, score)
        result.artifacts[artifact.id] = artifact
        step_run.succeed(
            output_snapshot={
                "candidate_id": candidate.id,
                "image_artifact_id": artifact.id,
                "auto_score": score.overall,
                "invocation_id": invocation.id,
            }
        )
