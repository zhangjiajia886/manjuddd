"""Character Planning（角色一致性链路）阶段执行器。

对应 §12 P1。把角色视觉/声音身份的固化拆为可被 Workflow 驱动的阶段：

- CharacterProfileStageExecutor   -> 写入 CharacterProfile（性格/外貌设定）
- VisualBibleStageExecutor        -> 写入 CharacterVisualBible（视觉锚点）
- ReferenceImageStageExecutor     -> 经图像网关产出参考图 Artifact 并登记
                                     CharacterReferenceAsset；需人工审批后锁定

每个执行器都通过 ModelInvocationService 经 ModelCallPoint/ModelBinding 调用模型，
确保每次调用都记录 ModelInvocation（即便使用 Fake 网关）。执行器只驱动 Character
聚合的领域行为，不绕过视觉身份锁定不变量。
"""
from dataclasses import dataclass

from manju.application.model_governance.gateways import ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.stage_executor import StageResult
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.character import (
    Character,
    CharacterProfile,
    CharacterVisualBible,
)
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.workflow import StageRun


@dataclass
class CharacterPlanningContext:
    """角色策划链路所需的模型治理上下文。

    统一持有模型网关、调用点、绑定与调用服务，供各执行器复用，
    保证所有调用经过 ModelCallPoint 并记录 ModelInvocation。
    """

    gateway: ModelGateway
    call_point: ModelCallPoint
    binding: ModelBinding
    invocation_service: ModelInvocationService

    def call(self, payload: dict[str, object], stage_run: StageRun) -> dict[str, object]:
        invocation = self.invocation_service.call(
            gateway=self.gateway,
            call_point=self.call_point,
            binding=self.binding,
            payload=payload,
            stage_run_id=stage_run.id,
        )
        if invocation.status.value != "succeeded":
            raise RuntimeError(invocation.error_message or "model invocation failed")
        return invocation.output_snapshot or {}


class CharacterProfileStageExecutor:
    """角色档案执行器：为角色写入 CharacterProfile。"""

    stage_name = "character_profile"

    def __init__(self, context: CharacterPlanningContext, character: Character) -> None:
        self._context = context
        self._character = character

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            self._context.call({"task": "character_profile", **input_snapshot}, stage_run)
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        profile = CharacterProfile(
            personality=str(input_snapshot.get("personality", "未定")),
            appearance=str(input_snapshot.get("appearance", "未定")),
            age_range=str(input_snapshot.get("age_range", "")),
            background=str(input_snapshot.get("background", "")),
        )
        self._character.set_profile(profile)
        return StageResult(
            output_snapshot={
                "stage_name": self.stage_name,
                "stage_run_id": stage_run.id,
                "character_id": self._character.id,
                "personality": profile.personality,
                "appearance": profile.appearance,
            }
        )


class VisualBibleStageExecutor:
    """视觉圣经执行器：为角色写入 CharacterVisualBible（视觉锚点）。"""

    stage_name = "visual_bible"

    def __init__(self, context: CharacterPlanningContext, character: Character) -> None:
        self._context = context
        self._character = character

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            self._context.call({"task": "visual_bible", **input_snapshot}, stage_run)
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        try:
            visual_bible = CharacterVisualBible(
                face_anchor=str(input_snapshot.get("face_anchor", "")),
                hair=str(input_snapshot.get("hair", "")),
                body_type=str(input_snapshot.get("body_type", "")),
                visual_keywords=tuple(input_snapshot.get("visual_keywords", ())),
            )
            self._character.set_visual_bible(visual_bible)
        except ValueError as exc:
            return StageResult(output_snapshot={}, error_message=str(exc))

        return StageResult(
            output_snapshot={
                "stage_name": self.stage_name,
                "stage_run_id": stage_run.id,
                "character_id": self._character.id,
                "face_anchor": visual_bible.face_anchor,
                "has_visual_bible": self._character.has_visual_bible,
            }
        )


class ReferenceImageStageExecutor:
    """参考图执行器：经图像网关产出参考图 Artifact 并登记为参考资产。

    产出参考图后需人工审批（requires_approval=True）；审批通过后由
    CharacterApprovalService 锁定角色视觉身份，固化为不可覆盖。
    """

    stage_name = "reference_image"
    requires_approval = True

    def __init__(self, context: CharacterPlanningContext, character: Character) -> None:
        self._context = context
        self._character = character
        self.last_artifact: Artifact | None = None

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            output = self._context.call(
                {"task": "reference_image", **input_snapshot}, stage_run
            )
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        uri = str(output.get("image_uri", f"fake://image/{self._character.id}"))
        artifact = Artifact.create(
            artifact_type=ArtifactType.IMAGE,
            uri=uri,
            owner_type="character",
            owner_id=self._character.id,
            created_by_stage_run_id=stage_run.id,
        )
        self.last_artifact = artifact

        try:
            asset = self._character.add_reference_asset(
                artifact_id=artifact.id,
                description=str(input_snapshot.get("description", "")),
            )
        except ValueError as exc:
            return StageResult(output_snapshot={}, error_message=str(exc))

        return StageResult(
            output_snapshot={
                "stage_name": self.stage_name,
                "stage_run_id": stage_run.id,
                "character_id": self._character.id,
                "artifact_id": artifact.id,
                "artifact_uri": artifact.uri,
                "reference_asset_id": asset.id,
            },
            requires_approval=self.requires_approval,
        )


class CharacterApprovalService:
    """角色审批与锁定服务：审批通过后锁定角色视觉身份。

    锁定要求角色已具备视觉圣经与至少一张参考图（由 Character.lock_visual_identity
    强制）；锁定后视觉圣经与参考图不可被普通生成覆盖。
    """

    def approve_and_lock(self, character: Character) -> Character:
        character.lock_visual_identity()
        return character
