"""Shot Prompt 阶段执行器测试：验证为单镜头装配 ShotPrompt、记录 ModelInvocation、
强制角色一致性准入。"""
from manju.application.model_governance.fake_gateways import FakeLLMGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.shot_prompt_planning import (
    ShotPromptContext,
    ShotPromptStageExecutor,
)
from manju.domain.character import Character, CharacterRole, CharacterVisualBible, Costume
from manju.domain.continuity import ContinuityContext
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.workflow import StageRun


def build_context() -> tuple[ShotPromptContext, ModelInvocationService]:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        output_types={OutputType.TEXT, OutputType.JSON},
    )
    call_point = ModelCallPoint.create(
        call_point_id="shot.prompt.compose", name="镜头提示词", modality=Modality.TEXT,
    )
    binding = ModelBinding.create(call_point, provider, capability, is_default=True)
    service = ModelInvocationService()
    context = ShotPromptContext(
        gateway=FakeLLMGateway(), call_point=call_point,
        binding=binding, invocation_service=service,
    )
    return context, service


def _stage_run() -> StageRun:
    return StageRun(
        id="stage-shot_prompt", workflow_run_id="wf-1",
        stage_name="shot_prompt", executor="exec",
    )


def _protagonist_with_bible() -> Character:
    ch = Character.create(project_id="p-1", name="林夏", role=CharacterRole.PROTAGONIST)
    ch.set_visual_bible(CharacterVisualBible(
        face_anchor="anchor-1", hair="黑色短发", body_type="纤细",
        visual_keywords=("冷色调",),
    ))
    return ch


def test_shot_prompt_stage_builds_prompt_with_keywords() -> None:
    context, service = build_context()
    character = _protagonist_with_bible()
    asset = character.add_reference_asset(artifact_id="art-1", description="正面")
    executor = ShotPromptStageExecutor(context, character)

    result = executor.execute(_stage_run(), {
        "shot_id": "shot-1",
        "base_prompt": "废墟中的少女",
        "reference_asset_ids": (asset.id,),
        "costumes": (Costume(name="战斗服", description="深灰夹克"),),
        "continuity": ContinuityContext(carried_action="转身", lighting="冷光"),
        "extra_keywords": ("电影感",),
    })

    assert result.succeeded
    assert executor.last_prompt is not None
    assert executor.last_prompt.shot_id == "shot-1"
    assert result.output_snapshot["has_reference"] is True
    keywords = result.output_snapshot["keywords"]
    assert "废墟中的少女" in keywords
    assert "anchor-1" in keywords
    assert "战斗服" in keywords
    assert "转身" in keywords
    assert "电影感" in keywords
    assert len(service.invocations) == 1


def test_shot_prompt_stage_fails_for_protagonist_without_bible() -> None:
    context, _ = build_context()
    character = Character.create(
        project_id="p-1", name="无圣经主角", role=CharacterRole.PROTAGONIST,
    )
    executor = ShotPromptStageExecutor(context, character)

    result = executor.execute(_stage_run(), {"shot_id": "shot-1", "base_prompt": "x"})

    assert not result.succeeded
    assert executor.last_prompt is None


def test_shot_prompt_stage_rejects_unowned_reference() -> None:
    context, _ = build_context()
    character = _protagonist_with_bible()
    executor = ShotPromptStageExecutor(context, character)

    # 引用一个角色未登记的资产 id
    result = executor.execute(_stage_run(), {
        "shot_id": "shot-1", "base_prompt": "x", "reference_asset_ids": ("ghost",),
    })

    # ghost 不在角色资产中，被过滤为空引用，故仍成功（无非法引用进入 builder）
    assert result.succeeded
    assert result.output_snapshot["has_reference"] is False


def test_shot_prompt_stage_supporting_role_without_bible_ok() -> None:
    context, _ = build_context()
    character = Character.create(
        project_id="p-1", name="配角", role=CharacterRole.SUPPORTING,
    )
    executor = ShotPromptStageExecutor(context, character)

    result = executor.execute(_stage_run(), {"shot_id": "shot-2", "base_prompt": "背景人物"})

    assert result.succeeded
    assert executor.last_prompt.shot_id == "shot-2"
