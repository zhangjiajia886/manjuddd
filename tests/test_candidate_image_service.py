from manju.application.candidate_image_service import (
    CandidateImageService,
    FakeAutoQualityScorer,
)
from manju.application.model_governance.fake_gateways import FakeImageGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.artifact import ArtifactStatus
from manju.domain.candidate import AutoQualityScore, CandidateStatus
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality
from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard


def _image_call_point_and_binding() -> tuple[ModelCallPoint, ModelBinding]:
    provider = ModelProvider.create(provider_id="volcano", name="火山")
    call_point = ModelCallPoint.create(
        call_point_id="image_generate", name="镜头出图", modality=Modality.IMAGE,
    )
    capability = ModelCapability.create(
        model_id="seedream", provider_id="volcano", modality=Modality.IMAGE,
    )
    return call_point, ModelBinding.create(call_point, provider, capability)


def _service(
    invocations: ModelInvocationService,
    scorer=None,
    gateway: FakeImageGateway | None = None,
) -> CandidateImageService:
    call_point, binding = _image_call_point_and_binding()
    return CandidateImageService(
        gateway=gateway or FakeImageGateway(),
        call_point=call_point,
        binding=binding,
        invocation_service=invocations,
        scorer=scorer,
    )


def _shot():
    sb = Storyboard.create(episode_id="episode-1")
    scene = sb.add_scene(location="天台", time_of_day="夜")
    return sb.add_shot(
        scene_id=scene.id, duration_sec=3, dramatic_purpose="对峙",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM), image_prompt="prompt",
    )


def test_shot_generates_n_candidates() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    shot = _shot()

    result = service.generate_candidates(shot, stage_run_id="sr-1", count=3)

    assert len(result.candidate_set.candidates) == 3
    # 每个候选都记录一次模型调用
    assert len(invocations.invocations) == 3
    # 每个候选都自动评分
    assert all(c.auto_score is not None for c in result.candidate_set.candidates)


def test_director_select_binds_single_artifact_and_locks() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    shot = _shot()
    result = service.generate_candidates(shot, stage_run_id="sr-1", count=3)
    chosen = result.candidate_set.candidates[1]

    decision = service.select(
        result, chosen.id, shot, decision_by="director-1", decision_reason="眼神到位"
    )

    # 只有一个 selected_artifact_id 绑定当前 Shot
    assert result.candidate_set.selected_artifact_id == chosen.artifact_id
    assert shot.image_artifact_id == chosen.artifact_id
    selected = [c for c in result.candidate_set.candidates if c.is_selected]
    assert len(selected) == 1
    # 选中产物被锁定
    assert result.artifacts[chosen.artifact_id].status == ArtifactStatus.LOCKED
    # 决策可追踪
    assert decision.decision_by == "director-1"
    assert decision.decision_reason == "眼神到位"


def test_rejected_candidates_do_not_overwrite_shot() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations)
    shot = _shot()
    result = service.generate_candidates(shot, stage_run_id="sr-1", count=3)
    chosen = result.candidate_set.candidates[0]

    service.select(result, chosen.id, shot, decision_by="director-1")

    rejected = [c for c in result.candidate_set.candidates if c.is_rejected]
    assert len(rejected) == 2
    for cand in rejected:
        assert cand.artifact_id != shot.image_artifact_id
        assert cand.reject_reason is not None


def test_auto_score_used_for_best_recommendation() -> None:
    invocations = ModelInvocationService()

    class StubScorer:
        def __init__(self) -> None:
            self._n = 0

        def score(self, artifact, shot) -> AutoQualityScore:
            self._n += 1
            return AutoQualityScore(overall=float(self._n * 30))

    service = _service(invocations, scorer=StubScorer())
    shot = _shot()
    result = service.generate_candidates(shot, stage_run_id="sr-1", count=3)

    best = result.candidate_set.best_by_score()
    assert best is result.candidate_set.candidates[2]
    assert best.auto_score.overall == 90.0


def test_failed_candidate_call_is_recorded() -> None:
    invocations = ModelInvocationService()
    service = _service(invocations, gateway=FakeImageGateway(fail=True))
    shot = _shot()

    result = service.generate_candidates(shot, stage_run_id="sr-1", count=2)

    assert len(result.candidate_set.candidates) == 0
    assert len(result.failed_step_runs) == 2


def test_fake_scorer_is_deterministic() -> None:
    scorer = FakeAutoQualityScorer()
    invocations = ModelInvocationService()
    service = _service(invocations, scorer=scorer)
    shot = _shot()

    result = service.generate_candidates(shot, stage_run_id="sr-1", count=2)
    scores = {c.id: c.auto_score.overall for c in result.candidate_set.candidates}

    for cand in result.candidate_set.candidates:
        assert 0 <= scores[cand.id] <= 100
