"""音频与合成领域、规划服务与 Stage executors 测试（§19 P2）。

覆盖 §19 四个测试项：
1. tts/bgm 音频任务可从分镜与台词生成。
2. subtitle 可生成字幕 Artifact（cue 计划 + SubtitleFile）。
3. compose 失败保留中间资产并可重试。
4. FinalVideo 可版本化。
"""
import pytest

from manju.application.composition.audio_planning_service import AudioPlanningService
from manju.application.composition.composition_service import CompositionService
from manju.application.composition.media_gateway import MediaRequest, MediaResult
from manju.application.composition.stage_executors import (
    BgmStageExecutor,
    ComposeStageExecutor,
    LipsyncStageExecutor,
    SubtitleStageExecutor,
    TtsStageExecutor,
)
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.composition import (
    AudioTask,
    AudioTaskKind,
    ComposeJob,
    ComposeStatus,
    FinalReview,
    FinalReviewDecision,
    FinalVideo,
    PlatformExportSpec,
    PublishPackage,
    SubtitleFile,
)
from manju.domain.story import DialogueLine
from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard
from manju.domain.workflow import StageRun


def _stage_run(name: str) -> StageRun:
    return StageRun(id="sr-1", workflow_run_id="wr-1", stage_name=name, executor=name)


def _storyboard_with_two_shots() -> tuple[Storyboard, dict[str, list[DialogueLine]]]:
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(location="废土", time_of_day="黄昏")
    s1 = sb.add_shot(scene_id=scene.id, duration_sec=2.0, dramatic_purpose="逃跑",
                     camera_plan=CameraPlan(shot_size=ShotSize.WIDE))
    s2 = sb.add_shot(scene_id=scene.id, duration_sec=4.0, dramatic_purpose="对峙",
                     camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP))
    dialogue = {
        s1.id: [DialogueLine(character="阿哲", text="快跑！")],
        s2.id: [
            DialogueLine(character="阿哲", text="别过来"),
            DialogueLine(character="敌人", text="无处可逃"),
        ],
    }
    return sb, dialogue


class _RecordingComposeGateway:
    def __init__(self) -> None:
        self.compose_requests: list[MediaRequest] = []

    def synthesize(self, request: MediaRequest) -> MediaResult | None:
        if request.kind == "compose":
            self.compose_requests.append(request)
            visual_segments = request.options.get("visual_segments", [])
            if not request.inputs and not visual_segments:
                return None
            return MediaResult(uri="media://final-compose", content_type="video/mp4", duration_sec=6.0)
        if request.kind == "subtitle":
            return MediaResult(uri="media://subtitle", content_type="text/vtt", duration_sec=6.0)
        return None


# --- 测试项 1：音频任务可从分镜与台词生成 -----------------------------------

def test_plan_generates_tts_and_bgm() -> None:
    sb, dialogue = _storyboard_with_two_shots()
    plan = AudioPlanningService().plan(sb, dialogue)
    assert len(plan.tts_tasks) == 3  # 1 + 2 条台词
    assert plan.bgm_task.kind == AudioTaskKind.BGM
    # 时间轴：两镜共 6000ms
    assert plan.total_duration_ms == 6000
    assert plan.bgm_task.start_ms == 0
    # 首镜单条台词覆盖整镜 [0,2000)
    first = plan.tts_tasks[0]
    assert (first.start_ms, first.end_ms) == (0, 2000)
    # 次镜两条台词均分 [2000,6000)
    assert plan.tts_tasks[2].end_ms == 6000


def test_plan_without_dialogue_rejected() -> None:
    sb, _ = _storyboard_with_two_shots()
    with pytest.raises(ValueError, match="no dialogue audio tasks"):
        AudioPlanningService().plan(sb, {})


def test_plan_without_shots_rejected() -> None:
    sb = Storyboard.create(episode_id="ep-1")
    with pytest.raises(ValueError, match="no shots"):
        AudioPlanningService().plan(sb, {})


def test_tts_audio_task_requires_text() -> None:
    with pytest.raises(ValueError, match="requires text"):
        AudioTask.tts(shot_id="s1", character="x", text="", start_ms=0, end_ms=100)


# --- 测试项 2：subtitle 可生成字幕 Artifact ----------------------------------

def test_subtitle_stage_produces_subtitle_artifact() -> None:
    sb, dialogue = _storyboard_with_two_shots()
    plan = AudioPlanningService().plan(sb, dialogue)
    result = SubtitleStageExecutor().execute(
        _stage_run("subtitle"), {"cue_count": len(plan.subtitle_cues)}
    )
    assert result.succeeded
    assert result.output_snapshot["artifact_type"] == "subtitle"
    artifact = Artifact.create(
        artifact_type=ArtifactType.SUBTITLE, uri=str(result.output_snapshot["uri"]),
        owner_type="episode", owner_id="ep-1", created_by_stage_run_id="sr-1",
    )
    sub = SubtitleFile.create(
        episode_id="ep-1", artifact_id=artifact.id, cue_count=len(plan.subtitle_cues)
    )
    assert sub.cue_count == 3


def test_tts_bgm_lipsync_stages_produce_media() -> None:
    assert TtsStageExecutor().execute(_stage_run("tts"), {}).output_snapshot["artifact_type"] == "audio"
    assert BgmStageExecutor().execute(_stage_run("bgm"), {}).output_snapshot["artifact_type"] == "audio"
    assert LipsyncStageExecutor().execute(_stage_run("lipsync"), {}).output_snapshot["artifact_type"] == "video"


# --- 测试项 3：compose 失败保留中间资产并可重试 -----------------------------

def test_compose_failure_retains_intermediates_then_retry_succeeds() -> None:
    job = ComposeJob.create(episode_id="ep-1")
    job.add_intermediate("audio-1")
    job.add_intermediate("subtitle-1")

    # 第一次：注入失败
    failing = ComposeStageExecutor(should_fail=lambda _s: "muxing failed")
    job.start()
    snapshot = {"intermediate_artifact_ids": job.intermediate_artifact_ids}
    result = failing.execute(_stage_run("compose"), snapshot)
    assert not result.succeeded
    # 失败回传的中间资产未丢
    assert result.output_snapshot["intermediate_artifact_ids"] == ["audio-1", "subtitle-1"]
    job.fail(str(result.error_message))
    assert job.status == ComposeStatus.FAILED
    assert job.can_retry
    assert job.intermediate_artifact_ids == ["audio-1", "subtitle-1"]  # 保留

    # 第二次：重试成功
    ok = ComposeStageExecutor()
    job.start()
    assert job.attempts == 2
    result2 = ok.execute(_stage_run("compose"), {"intermediate_artifact_ids": job.intermediate_artifact_ids})
    assert result2.succeeded
    final = job.complete(artifact_id="final-uri-art", duration_sec=6.0)
    assert job.status == ComposeStatus.COMPLETED
    assert final.version == 1


def test_compose_cannot_complete_without_running() -> None:
    job = ComposeJob.create(episode_id="ep-1")
    with pytest.raises(ValueError, match="Only running"):
        job.complete(artifact_id="a", duration_sec=1.0)


def test_composition_service_includes_storyboard_video_artifacts_in_compose_inputs() -> None:
    sb, dialogue = _storyboard_with_two_shots()
    shot = sb.shots[0]
    video_artifact = Artifact.create(
        artifact_type=ArtifactType.VIDEO,
        uri="media://shot-video-1",
        owner_type="shot",
        owner_id=shot.id,
        created_by_step_run_id="step-shot-video-1",
    )
    shot.attach_video(video_artifact.id)
    gateway = _RecordingComposeGateway()
    service = CompositionService(
        gateway=gateway,
        artifact_lookup=lambda artifact_id: (
            video_artifact if artifact_id == video_artifact.id else None
        ),
    )

    result = service.compose(
        storyboard=sb,
        dialogue_by_shot=dialogue,
        episode_id="ep-1",
    )

    assert result.succeeded is True
    assert gateway.compose_requests
    assert "media://shot-video-1" in gateway.compose_requests[-1].inputs


def test_composition_service_includes_storyboard_image_artifacts_as_visual_segments() -> None:
    sb, dialogue = _storyboard_with_two_shots()
    shot = sb.shots[0]
    image_artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="media://shot-image-1",
        owner_type="shot",
        owner_id=shot.id,
        created_by_step_run_id="step-shot-image-1",
    )
    shot.attach_image(image_artifact.id)
    gateway = _RecordingComposeGateway()
    service = CompositionService(
        gateway=gateway,
        artifact_lookup=lambda artifact_id: (
            image_artifact if artifact_id == image_artifact.id else None
        ),
    )

    result = service.compose(
        storyboard=sb,
        dialogue_by_shot=dialogue,
        episode_id="ep-1",
    )

    assert result.succeeded is True
    assert gateway.compose_requests
    visual_segments = gateway.compose_requests[-1].options["visual_segments"]
    assert {segment["uri"] for segment in visual_segments} == {"media://shot-image-1"}


# --- 测试项 4：FinalVideo 可版本化 ------------------------------------------

def test_final_video_versioning_on_recompose() -> None:
    job = ComposeJob.create(episode_id="ep-1")
    job.start()
    v1 = job.complete(artifact_id="art-v1", duration_sec=6.0)
    assert v1.version == 1

    # 重新合成（重剪）→ 升版，旧版本对象仍独立保留
    job.start()
    v2 = job.complete(artifact_id="art-v2", duration_sec=6.5)
    assert v2.version == 2
    assert v2.artifact_id == "art-v2"
    assert v1.version == 1  # v1 不被就地修改


def test_final_video_next_version_preserves_episode() -> None:
    v1 = FinalVideo.create(episode_id="ep-1", artifact_id="a1", duration_sec=6.0)
    v2 = v1.next_version(artifact_id="a2", duration_sec=7.0)
    assert (v2.version, v2.episode_id, v2.duration_sec) == (2, "ep-1", 7.0)


# --- 发布包与终审 -----------------------------------------------------------

def test_publish_package_rejects_overlong_video() -> None:
    spec = PlatformExportSpec(platform="douyin", width=1080, height=1920,
                              bitrate_kbps=8000, max_duration_sec=5)
    video = FinalVideo.create(episode_id="ep-1", artifact_id="a", duration_sec=6.0)
    with pytest.raises(ValueError, match="exceeds platform limit"):
        PublishPackage.create(video, spec)


def test_publish_package_accepts_within_limit() -> None:
    spec = PlatformExportSpec(platform="douyin", width=1080, height=1920,
                              bitrate_kbps=8000, max_duration_sec=60)
    video = FinalVideo.create(episode_id="ep-1", artifact_id="a", duration_sec=6.0)
    pkg = PublishPackage.create(video, spec)
    assert pkg.final_video_id == video.id


def test_final_review_record() -> None:
    review = FinalReview.record(
        final_video_id="fv-1", reviewer_id="u-1",
        decision=FinalReviewDecision.APPROVED, comment="过审",
    )
    assert review.decision == FinalReviewDecision.APPROVED
