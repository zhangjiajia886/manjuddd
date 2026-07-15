"""ShotImageService——单镜头图片生成的应用层用例。

对应 §13.2 P1。把"分镜表的每个 Shot"作为最小生成与重跑单元，编排 SHOT_LEVEL
StepRun 与图像模型调用：

- 每个 Shot 生成一条 SHOT_LEVEL StepRun，固化 input/output_snapshot。
- 图像调用必经 ModelInvocationService，因此每次生成都记录 ModelInvocation。
- 生成产物落为 IMAGE Artifact，并把 image_artifact_id 绑定回 Shot。
- 已锁定 Shot 跳过普通生成/重跑，保护既有成果。
- 支持单 Shot 局部重跑，不影响其它 Shot。

本服务不直接持久化（与 WorkflowEngine 一致，作用于内存聚合），由上层在
UnitOfWork 内决定落库时机。
"""
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import uuid4

from manju.application.model_governance.gateways import ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.character import Character
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.storyboard import Shot, Storyboard
from manju.domain.workflow import StepRun

# 接口层注入：按 character_id 取角色聚合（含视觉圣经与参考图），用于一致性注入。
CharacterProvider = Callable[[str], Character | None]


@dataclass
class ShotImageResult:
    """单镜头图片生成结果。"""

    shot_id: str
    step_run: StepRun | None = None
    artifact: Artifact | None = None
    skipped: bool = False
    error_message: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.artifact is not None and self.error_message is None


@dataclass
class ShotImageBatchResult:
    """分镜批量图片生成结果。"""

    results: list[ShotImageResult] = field(default_factory=list)

    @property
    def generated(self) -> list[ShotImageResult]:
        return [r for r in self.results if r.succeeded]

    @property
    def skipped(self) -> list[ShotImageResult]:
        return [r for r in self.results if r.skipped]

    @property
    def failed(self) -> list[ShotImageResult]:
        return [r for r in self.results if r.error_message is not None]


class ShotImageService:
    """单镜头图片生成服务：编排 SHOT_LEVEL StepRun 与图像模型调用。"""

    def __init__(
        self,
        gateway: ModelGateway,
        call_point: ModelCallPoint,
        binding: ModelBinding,
        invocation_service: ModelInvocationService,
        character_provider: CharacterProvider | None = None,
    ) -> None:
        self._gateway = gateway
        self._call_point = call_point
        self._binding = binding
        self._invocation_service = invocation_service
        self._character_provider = character_provider

    def _consistency_payload(self, shot: Shot) -> dict[str, object]:
        """据镜头出场角色汇集视觉圣经关键词与参考图，构成一致性条件注入 payload。

        无角色解析器或角色缺视觉资产时返回空 dict（行为回退到无注入），
        绝不臆造视觉锚点，保证一致性条件全部来自角色聚合的真实登记。
        """
        if self._character_provider is None or not shot.character_ids:
            return {}
        visual_keywords: list[str] = []
        reference_artifact_ids: list[str] = []
        face_anchors: list[str] = []
        for character_id in shot.character_ids:
            character = self._character_provider(character_id)
            if character is None:
                continue
            if character.visual_bible is not None:
                face_anchors.append(character.visual_bible.face_anchor)
                visual_keywords.extend(character.visual_bible.visual_keywords)
            for asset in character.reference_assets:
                reference_artifact_ids.append(asset.artifact_id)
        payload: dict[str, object] = {}
        if face_anchors:
            payload["character_face_anchors"] = face_anchors
        if visual_keywords:
            payload["character_visual_keywords"] = visual_keywords
        if reference_artifact_ids:
            payload["reference_image_artifact_ids"] = reference_artifact_ids
        return payload

    def generate_storyboard(
        self,
        storyboard: Storyboard,
        stage_run_id: str,
    ) -> ShotImageBatchResult:
        """为分镜表逐镜头生成图片；已锁定 Shot 跳过。"""
        batch = ShotImageBatchResult()
        for shot in storyboard.shots:
            batch.results.append(self.generate_shot(shot, stage_run_id))
        return batch

    def generate_shot(self, shot: Shot, stage_run_id: str) -> ShotImageResult:
        """为单个 Shot 生成图片：锁定则跳过，否则建 StepRun→调模型→落 Artifact→绑定。"""
        if shot.locked:
            return ShotImageResult(shot_id=shot.id, skipped=True)
        return self._run(shot, stage_run_id)

    def rerun_shot(self, shot: Shot, stage_run_id: str) -> ShotImageResult:
        """单 Shot 局部重跑：已锁定 Shot 不被普通重跑覆盖，直接跳过。"""
        if shot.locked:
            return ShotImageResult(shot_id=shot.id, skipped=True)
        return self._run(shot, stage_run_id)

    def _run(self, shot: Shot, stage_run_id: str) -> ShotImageResult:
        step_run = StepRun(
            id=str(uuid4()),
            stage_run_id=stage_run_id,
            target_type="shot",
            target_id=shot.id,
        )
        payload = {
            "shot_id": shot.id,
            "image_prompt": shot.image_prompt,
            **self._consistency_payload(shot),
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
            error = invocation.error_message or "image generation failed"
            step_run.fail(error)
            return ShotImageResult(
                shot_id=shot.id, step_run=step_run, error_message=error
            )

        image_uri = str((invocation.output_snapshot or {}).get("image_uri", ""))
        artifact = Artifact.create(
            artifact_type=ArtifactType.IMAGE,
            uri=image_uri,
            owner_type="shot",
            owner_id=shot.id,
            created_by_step_run_id=step_run.id,
        )
        shot.attach_image(artifact.id)
        step_run.succeed(
            output_snapshot={
                "image_artifact_id": artifact.id,
                "image_uri": image_uri,
                "invocation_id": invocation.id,
            }
        )
        return ShotImageResult(
            shot_id=shot.id, step_run=step_run, artifact=artifact
        )
