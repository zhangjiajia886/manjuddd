"""Character Planning 链路集成测试：验证三个角色阶段执行器驱动 Character 聚合，
记录 ModelInvocation，并完成审批锁定流程。"""
import pytest

from manju.application.character_planning import (
    CharacterApprovalService,
    CharacterPlanningContext,
    CharacterProfileStageExecutor,
    ReferenceImageStageExecutor,
    VisualBibleStageExecutor,
)
from manju.application.model_governance.fake_gateways import (
    FakeImageGateway,
    FakeLLMGateway,
)
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.character import Character, CharacterRole, VisualIdentityStatus
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.workflow import StageRun


def build_text_context(fail: bool = False) -> tuple[CharacterPlanningContext, ModelInvocationService]:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        output_types={OutputType.TEXT, OutputType.JSON},
    )
    call_point = ModelCallPoint.create(
        call_point_id="character.profile.write", name="角色档案", modality=Modality.TEXT,
    )
    binding = ModelBinding.create(call_point, provider, capability, is_default=True)
    service = ModelInvocationService()
    context = CharacterPlanningContext(
        gateway=FakeLLMGateway(fail=fail), call_point=call_point,
        binding=binding, invocation_service=service,
    )
    return context, service


def build_image_context() -> tuple[CharacterPlanningContext, ModelInvocationService]:
    provider = ModelProvider.create(provider_id="fake-image", name="Fake 图像")
    capability = ModelCapability.create(
        model_id="fake-image-v1", provider_id="fake-image", modality=Modality.IMAGE,
        output_types={OutputType.IMAGE},
    )
    call_point = ModelCallPoint.create(
        call_point_id="character.reference.generate", name="参考图生成",
        modality=Modality.IMAGE,
    )
    binding = ModelBinding.create(call_point, provider, capability, is_default=True)
    service = ModelInvocationService()
    context = CharacterPlanningContext(
        gateway=FakeImageGateway(), call_point=call_point,
        binding=binding, invocation_service=service,
    )
    return context, service


def _stage_run(stage_name: str) -> StageRun:
    return StageRun(
        id=f"stage-{stage_name}", workflow_run_id="wf-1",
        stage_name=stage_name, executor="exec",
    )


def _character() -> Character:
    return Character.create(project_id="p-1", name="林夏", role=CharacterRole.PROTAGONIST)


def test_character_profile_stage_writes_profile() -> None:
    context, service = build_text_context()
    character = _character()
    executor = CharacterProfileStageExecutor(context, character)

    result = executor.execute(
        _stage_run("character_profile"),
        {"personality": "坚毅", "appearance": "短发利落", "age_range": "20-25"},
    )

    assert result.succeeded
    assert character.profile is not None
    assert character.profile.personality == "坚毅"
    assert character.profile.age_range == "20-25"
    assert len(service.invocations) == 1


def test_visual_bible_stage_writes_visual_bible() -> None:
    context, _ = build_text_context()
    character = _character()
    executor = VisualBibleStageExecutor(context, character)

    result = executor.execute(
        _stage_run("visual_bible"),
        {"face_anchor": "anchor-1", "hair": "黑色短发", "body_type": "纤细",
         "visual_keywords": ("冷色调", "锐利眼神")},
    )

    assert result.succeeded
    assert character.has_visual_bible
    assert character.visual_bible.face_anchor == "anchor-1"
    assert character.visual_bible.visual_keywords == ("冷色调", "锐利眼神")


def test_visual_bible_stage_fails_without_face_anchor() -> None:
    context, _ = build_text_context()
    character = _character()
    executor = VisualBibleStageExecutor(context, character)

    result = executor.execute(_stage_run("visual_bible"), {"hair": "短发"})

    assert not result.succeeded
    assert "face_anchor" in result.error_message
    assert not character.has_visual_bible


def test_reference_image_stage_creates_artifact_and_asset() -> None:
    context, service = build_image_context()
    character = _character()
    executor = ReferenceImageStageExecutor(context, character)

    result = executor.execute(_stage_run("reference_image"), {"description": "正面参考"})

    assert result.succeeded
    assert result.requires_approval is True
    assert executor.last_artifact is not None
    assert executor.last_artifact.owner_id == character.id
    assert len(character.reference_assets) == 1
    assert character.reference_assets[0].artifact_id == executor.last_artifact.id
    assert len(service.invocations) == 1


def test_character_approval_locks_visual_identity() -> None:
    """完整链路:档案 -> 视觉圣经 -> 参考图 -> 审批锁定。"""
    text_ctx, _ = build_text_context()
    image_ctx, _ = build_image_context()
    character = _character()

    VisualBibleStageExecutor(text_ctx, character).execute(
        _stage_run("visual_bible"),
        {"face_anchor": "anchor-1", "hair": "短发", "body_type": "纤细"},
    )
    ReferenceImageStageExecutor(image_ctx, character).execute(
        _stage_run("reference_image"), {"description": "正面"},
    )

    CharacterApprovalService().approve_and_lock(character)

    assert character.visual_identity_status == VisualIdentityStatus.LOCKED
    assert character.is_visual_identity_locked


def test_lock_rejected_without_reference_asset() -> None:
    text_ctx, _ = build_text_context()
    character = _character()
    VisualBibleStageExecutor(text_ctx, character).execute(
        _stage_run("visual_bible"),
        {"face_anchor": "anchor-1", "hair": "短发", "body_type": "纤细"},
    )

    with pytest.raises(ValueError):
        CharacterApprovalService().approve_and_lock(character)


def test_locked_character_rejects_new_reference_image() -> None:
    """锁定后参考图阶段应失败（领域不变量：锁定后不可新增参考图）。"""
    text_ctx, _ = build_text_context()
    image_ctx, _ = build_image_context()
    character = _character()
    VisualBibleStageExecutor(text_ctx, character).execute(
        _stage_run("visual_bible"),
        {"face_anchor": "anchor-1", "hair": "短发", "body_type": "纤细"},
    )
    ref_exec = ReferenceImageStageExecutor(image_ctx, character)
    ref_exec.execute(_stage_run("reference_image"), {})
    CharacterApprovalService().approve_and_lock(character)

    result = ref_exec.execute(_stage_run("reference_image"), {})

    assert not result.succeeded
