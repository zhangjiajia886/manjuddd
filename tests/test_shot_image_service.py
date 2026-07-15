from manju.application.model_governance.fake_gateways import FakeImageGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.shot_image_service import ShotImageService
from manju.domain.artifact import ArtifactType
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality
from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard
from manju.domain.workflow import StepRunStatus


def _image_call_point_and_binding() -> tuple[ModelCallPoint, ModelBinding]:
    provider = ModelProvider.create(provider_id="volcano", name="火山")
    call_point = ModelCallPoint.create(
        call_point_id="image_generate", name="镜头出图", modality=Modality.IMAGE,
    )
    capability = ModelCapability.create(
        model_id="seedream", provider_id="volcano", modality=Modality.IMAGE,
    )
    binding = ModelBinding.create(call_point, provider, capability)
    return call_point, binding


def _service(
    invocation_service: ModelInvocationService,
    gateway: FakeImageGateway | None = None,
) -> ShotImageService:
    call_point, binding = _image_call_point_and_binding()
    return ShotImageService(
        gateway=gateway or FakeImageGateway(),
        call_point=call_point,
        binding=binding,
        invocation_service=invocation_service,
    )


def _storyboard(shot_count: int = 2) -> Storyboard:
    sb = Storyboard.create(episode_id="episode-1")
    scene = sb.add_scene(location="天台", time_of_day="夜")
    for i in range(shot_count):
        sb.add_shot(
            scene_id=scene.id, duration_sec=3, dramatic_purpose=f"镜头{i}",
            camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM),
            image_prompt=f"prompt-{i}",
        )
    return sb


def test_single_shot_generates_image_and_binds_artifact() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    sb = _storyboard(shot_count=1)
    shot = sb.shots[0]

    result = service.generate_shot(shot, stage_run_id="sr-1")

    assert result.succeeded is True
    assert result.artifact is not None
    assert result.artifact.artifact_type == ArtifactType.IMAGE
    assert shot.image_artifact_id == result.artifact.id
    assert result.step_run.status == StepRunStatus.SUCCEEDED
    assert result.step_run.target_type == "shot"
    # 每次生成都记录一条 ModelInvocation
    assert len(invocations.invocations) == 1
    assert invocations.invocations[0].step_run_id == result.step_run.id


def test_step_run_carries_input_and_output_snapshot() -> None:
    service = _service(ModelInvocationService())
    sb = _storyboard(shot_count=1)

    result = service.generate_shot(sb.shots[0], stage_run_id="sr-1")

    assert result.step_run.input_snapshot["image_prompt"] == "prompt-0"
    assert result.step_run.output_snapshot["image_artifact_id"] == result.artifact.id


def test_batch_generates_image_per_shot() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    sb = _storyboard(shot_count=3)

    batch = service.generate_storyboard(sb, stage_run_id="sr-1")

    assert len(batch.generated) == 3
    assert len(invocations.invocations) == 3
    assert all(shot.image_artifact_id is not None for shot in sb.shots)


def test_locked_shot_is_skipped() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    sb = _storyboard(shot_count=2)
    sb.shots[0].lock()

    batch = service.generate_storyboard(sb, stage_run_id="sr-1")

    assert len(batch.skipped) == 1
    assert batch.skipped[0].shot_id == sb.shots[0].id
    assert sb.shots[0].image_artifact_id is None
    # 仅未锁定的镜头触发了模型调用
    assert len(invocations.invocations) == 1


def test_single_shot_rerun_replaces_artifact() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    sb = _storyboard(shot_count=1)
    shot = sb.shots[0]

    first = service.generate_shot(shot, stage_run_id="sr-1")
    second = service.rerun_shot(shot, stage_run_id="sr-2")

    assert second.succeeded is True
    assert second.artifact.id != first.artifact.id
    assert shot.image_artifact_id == second.artifact.id
    assert len(invocations.invocations) == 2


def test_locked_shot_rerun_does_not_overwrite() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    sb = _storyboard(shot_count=1)
    shot = sb.shots[0]

    first = service.generate_shot(shot, stage_run_id="sr-1")
    shot.lock()
    rerun = service.rerun_shot(shot, stage_run_id="sr-2")

    assert rerun.skipped is True
    assert shot.image_artifact_id == first.artifact.id
    assert len(invocations.invocations) == 1


def test_failed_image_call_fails_step_run() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations, gateway=FakeImageGateway(fail=True))
    sb = _storyboard(shot_count=1)
    shot = sb.shots[0]

    result = service.generate_shot(shot, stage_run_id="sr-1")

    assert result.succeeded is False
    assert result.step_run.status == StepRunStatus.FAILED
    assert shot.image_artifact_id is None
    assert invocations.invocations[0].status == InvocationStatus.FAILED
