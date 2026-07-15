"""ShotVideoService——单镜头视频生成的应用层用例。

与 ``ShotImageService`` 对称：把「分镜表的每个 Shot」作为最小视频生成与重跑单元，
编排 SHOT_LEVEL StepRun 与视频模型调用：

- 每个 Shot 生成一条 SHOT_LEVEL StepRun，固化 input/output_snapshot。
- 视频调用必经 ModelInvocationService，因此每次生成都记录 ModelInvocation。
- 生成产物落为 VIDEO Artifact，并把 video_artifact_id 绑定回 Shot。
- 已锁定 Shot 跳过普通生成/重跑，保护既有成果。
- 图生视频优先：镜头已有 image_artifact_id 时作为首帧参考传入；否则退回文生视频。

本服务不直接持久化（与 ShotImageService 一致，作用于内存聚合），由上层在
UnitOfWork 内决定落库时机。
"""
from dataclasses import dataclass, field
from uuid import uuid4

from manju.application.model_governance.gateways import ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.storyboard import Shot, Storyboard
from manju.domain.workflow import StepRun


@dataclass
class ShotVideoResult:
    """单镜头视频生成结果。"""

    shot_id: str
    step_run: StepRun | None = None
    artifact: Artifact | None = None
    skipped: bool = False
    error_message: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.artifact is not None and self.error_message is None


@dataclass
class ShotVideoBatchResult:
    """分镜批量视频生成结果。"""

    results: list[ShotVideoResult] = field(default_factory=list)

    @property
    def generated(self) -> list[ShotVideoResult]:
        return [r for r in self.results if r.succeeded]

    @property
    def skipped(self) -> list[ShotVideoResult]:
        return [r for r in self.results if r.skipped]

    @property
    def failed(self) -> list[ShotVideoResult]:
        return [r for r in self.results if r.error_message is not None]


class ShotVideoService:
    """单镜头视频生成服务：编排 SHOT_LEVEL StepRun 与视频模型调用。"""

    def __init__(
        self,
        gateway: ModelGateway,
        call_point: ModelCallPoint,
        binding: ModelBinding,
        invocation_service: ModelInvocationService,
    ) -> None:
        self._gateway = gateway
        self._call_point = call_point
        self._binding = binding
        self._invocation_service = invocation_service

    def generate_storyboard(
        self,
        storyboard: Storyboard,
        stage_run_id: str,
    ) -> ShotVideoBatchResult:
        """为分镜表逐镜头生成视频；已锁定 Shot 跳过。"""
        batch = ShotVideoBatchResult()
        for shot in storyboard.shots:
            batch.results.append(self.generate_shot(shot, stage_run_id))
        return batch

    def generate_shot(self, shot: Shot, stage_run_id: str) -> ShotVideoResult:
        """为单个 Shot 生成视频：锁定则跳过，否则建 StepRun→调模型→落 Artifact→绑定。"""
        if shot.locked:
            return ShotVideoResult(shot_id=shot.id, skipped=True)
        return self._run(shot, stage_run_id)

    def rerun_shot(self, shot: Shot, stage_run_id: str) -> ShotVideoResult:
        """单 Shot 局部重跑：已锁定 Shot 不被普通重跑覆盖，直接跳过。"""
        if shot.locked:
            return ShotVideoResult(shot_id=shot.id, skipped=True)
        return self._run(shot, stage_run_id)

    def _run(self, shot: Shot, stage_run_id: str) -> ShotVideoResult:
        step_run = StepRun(
            id=str(uuid4()),
            stage_run_id=stage_run_id,
            target_type="shot",
            target_id=shot.id,
        )
        payload = {
            "shot_id": shot.id,
            "video_prompt": shot.video_prompt or shot.image_prompt,
            "duration_sec": shot.duration_sec,
            "reference_image_artifact_id": shot.image_artifact_id,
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
            error = invocation.error_message or "video generation failed"
            step_run.fail(error)
            return ShotVideoResult(
                shot_id=shot.id, step_run=step_run, error_message=error
            )

        video_uri = str((invocation.output_snapshot or {}).get("video_uri", ""))
        artifact = Artifact.create(
            artifact_type=ArtifactType.VIDEO,
            uri=video_uri,
            owner_type="shot",
            owner_id=shot.id,
            created_by_step_run_id=step_run.id,
        )
        shot.attach_video(artifact.id)
        step_run.succeed(
            output_snapshot={
                "video_artifact_id": artifact.id,
                "video_uri": video_uri,
                "invocation_id": invocation.id,
            }
        )
        return ShotVideoResult(
            shot_id=shot.id, step_run=step_run, artifact=artifact
        )
