"""Shot Prompt 阶段执行器。

对应 §13.1 P1。把 ShotPromptBuilder 领域服务包装为可被 Workflow 驱动的阶段：
依据角色一致性资产（CharacterVisualBible / CharacterReferenceAsset / Costume）与
连续性上下文，为单个 Shot 装配结构化 ShotPrompt，作为 image_generate 的输入。

执行器经 ModelInvocationService 调用模型（即便 Fake），确保留痕；强制角色一致性
准入（主角必须已有视觉圣经），不绕过领域不变量。
"""
from dataclasses import dataclass

from manju.application.model_governance.gateways import ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.stage_executor import StageResult
from manju.domain.character import Character, CharacterReferenceAsset, Costume
from manju.domain.continuity import ContinuityContext
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.shot_prompt import ShotPrompt, ShotPromptBuilder
from manju.domain.workflow import StageRun


@dataclass
class ShotPromptContext:
    """镜头提示词阶段所需的模型治理上下文。"""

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


class ShotPromptStageExecutor:
    """镜头提示词执行器：为单个 Shot 装配 ShotPrompt。

    强制角色一致性准入（ShotPromptBuilder 内部校验主角视觉圣经与参考图归属）；
    校验失败返回失败 StageResult，绝不产出绕过不变量的提示词。
    """

    stage_name = "shot_prompt"

    def __init__(
        self,
        context: ShotPromptContext,
        character: Character,
        builder: ShotPromptBuilder | None = None,
    ) -> None:
        self._context = context
        self._character = character
        self._builder = builder or ShotPromptBuilder()
        self.last_prompt: ShotPrompt | None = None

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            self._context.call({"task": "shot_prompt", **input_snapshot}, stage_run)
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        reference_asset_ids = set(input_snapshot.get("reference_asset_ids", ()) or ())
        reference_assets: tuple[CharacterReferenceAsset, ...] = tuple(
            asset for asset in self._character.reference_assets
            if asset.id in reference_asset_ids
        )
        costumes: tuple[Costume, ...] = tuple(input_snapshot.get("costumes", ()) or ())
        continuity = input_snapshot.get("continuity")
        if continuity is not None and not isinstance(continuity, ContinuityContext):
            continuity = None

        try:
            prompt = self._builder.build(
                shot_id=str(input_snapshot.get("shot_id", "")),
                base_prompt=str(input_snapshot.get("base_prompt", "")),
                character=self._character,
                reference_assets=reference_assets,
                costumes=costumes,
                continuity=continuity,
                extra_keywords=tuple(input_snapshot.get("extra_keywords", ()) or ()),
            )
        except ValueError as exc:
            return StageResult(output_snapshot={}, error_message=str(exc))

        self.last_prompt = prompt
        return StageResult(
            output_snapshot={
                "stage_name": self.stage_name,
                "stage_run_id": stage_run.id,
                "shot_id": prompt.shot_id,
                "character_id": self._character.id,
                "keywords": list(prompt.render_keywords()),
                "has_reference": prompt.has_reference,
            }
        )
