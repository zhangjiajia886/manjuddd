"""Text Planning（文本策划链路）阶段执行器。

将原本仅返回快照的 Fake StageExecutor 升级为真正写入领域对象的执行器：
- IntentPlanningExecutor      -> CreativeIntent
- StructurePlanningExecutor   -> DramaticStructure
- EpisodeScriptPlanningExecutor -> EpisodeScript
- StoryboardPlanningExecutor  -> Storyboard

每个执行器都通过 ModelInvocationService 经 ModelCallPoint/ModelBinding 调用 LLM，
确保每次调用都生成 ModelInvocation（即便使用 Fake 网关）。执行器只产出结构化
领域对象，不绕过 Workflow 状态机、ApprovalGate 或 Artifact 锁定规则。
"""
from dataclasses import dataclass

from manju.application.model_governance.gateways import ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.stage_executor import StageResult
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.story import (
    CreativeIntent,
    DramaticStructure,
    EpisodeScript,
    StructureBeat,
)
from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard
from manju.domain.workflow import StageRun


@dataclass
class PlanningContext:
    """文本策划链路所需的模型治理上下文。

    统一持有 LLM 网关、调用点、绑定与调用服务，供各执行器复用，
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


class IntentPlanningExecutor:
    """意图识别执行器：产出 CreativeIntent。"""

    stage_name = "intent"

    def __init__(self, context: PlanningContext) -> None:
        self._context = context
        self.last_intent: CreativeIntent | None = None

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            self._context.call({"task": "intent", **input_snapshot}, stage_run)
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        intent = CreativeIntent(
            genre=str(input_snapshot.get("genre", "")),
            selling_points=tuple(input_snapshot.get("selling_points", ("逆袭",))),
            target_audience=str(input_snapshot.get("target_audience", "通用")),
            tone=str(input_snapshot.get("tone", "爽感")),
            platform=str(input_snapshot.get("platform", "douyin")),
        )
        self.last_intent = intent
        return StageResult(
            output_snapshot={
                "genre": intent.genre,
                "selling_points": list(intent.selling_points),
                "target_audience": intent.target_audience,
                "tone": intent.tone,
                "platform": intent.platform,
            }
        )


class StructurePlanningExecutor:
    """结构拆解执行器：产出 DramaticStructure。"""

    stage_name = "structure"

    def __init__(self, context: PlanningContext) -> None:
        self._context = context
        self.last_structure: DramaticStructure | None = None

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            self._context.call({"task": "structure", **input_snapshot}, stage_run)
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        structure = DramaticStructure(
            beats=(
                StructureBeat(index=1, name="开场钩子", purpose="建立悬念", emotion="suspense"),
                StructureBeat(index=2, name="冲突升级", purpose="制造对立", emotion="anger"),
                StructureBeat(index=3, name="反转收尾", purpose="情绪释放", emotion="relief"),
            ),
            hook=str(input_snapshot.get("hook", "3 秒一个钩子")),
        )
        self.last_structure = structure
        return StageResult(
            output_snapshot={
                "hook": structure.hook,
                "beats": [
                    {"index": b.index, "name": b.name, "emotion": b.emotion}
                    for b in structure.beats
                ],
            }
        )


class EpisodeScriptPlanningExecutor:
    """剧本与节拍执行器：产出 EpisodeScript。

    需要上游已生成 CreativeIntent 与 DramaticStructure，体现 Stage 依赖。
    """

    stage_name = "episode_script"

    def __init__(
        self,
        context: PlanningContext,
        intent: CreativeIntent,
        structure: DramaticStructure,
    ) -> None:
        self._context = context
        self._intent = intent
        self._structure = structure
        self.last_script: EpisodeScript | None = None

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            self._context.call({"task": "episode_script", **input_snapshot}, stage_run)
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        script = EpisodeScript.create(
            episode_id=str(input_snapshot.get("episode_id", "")),
            creative_intent=self._intent,
            structure=self._structure,
        )
        for beat in self._structure.beats:
            script.add_beat(
                summary=f"{beat.name}: {beat.purpose}",
                emotion_in=beat.emotion,
                emotion_out=beat.emotion,
            )
        self.last_script = script
        return StageResult(
            output_snapshot={
                "script_id": script.id,
                "episode_id": script.episode_id,
                "beat_count": len(script.beats),
            }
        )


class StoryboardPlanningExecutor:
    """分镜编排执行器：产出 Storyboard，需要人工审批。

    根据剧本节拍生成镜头，并校验总时长不超过平台约束。
    """

    stage_name = "storyboard"

    def __init__(
        self,
        context: PlanningContext,
        script: EpisodeScript,
        max_duration_sec: int = 75,
    ) -> None:
        self._context = context
        self._script = script
        self._max_duration_sec = max_duration_sec
        self.last_storyboard: Storyboard | None = None

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        try:
            self._context.call({"task": "storyboard", **input_snapshot}, stage_run)
        except Exception as exc:  # noqa: BLE001
            return StageResult(output_snapshot={}, error_message=str(exc))

        storyboard = Storyboard.create(episode_id=self._script.episode_id)
        scene = storyboard.add_scene(
            location=str(input_snapshot.get("location", "未指定场景")),
            time_of_day=str(input_snapshot.get("time_of_day", "day")),
        )
        for beat in self._script.beats:
            storyboard.add_shot(
                scene_id=scene.id,
                duration_sec=4,
                dramatic_purpose=beat.summary,
                camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM),
                emotion_in=beat.emotion_in,
                emotion_out=beat.emotion_out,
            )
        try:
            storyboard.ensure_within_duration(self._max_duration_sec)
        except ValueError as exc:
            return StageResult(output_snapshot={}, error_message=str(exc))

        self.last_storyboard = storyboard
        return StageResult(
            output_snapshot={
                "storyboard_id": storyboard.id,
                "shot_count": len(storyboard.shots),
                "total_duration_sec": storyboard.total_duration_sec(),
            },
            requires_approval=True,
        )
