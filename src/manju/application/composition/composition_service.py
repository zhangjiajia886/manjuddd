"""CompositionService——音频与合成链路编排用例（§19 P2）。

编排成片生产全链路：音频规划（tts/bgm/字幕）→ 各 Stage executor 产出媒体 Artifact →
ComposeJob 合成成片。合成失败时保留已产出的中间 Artifact 引用，ComposeJob 转 failed 可重试；
成功时产出可版本化的 FinalVideo。

本服务复用既有 StageExecutor 与 Artifact 领域，不直接触碰媒体字节，媒体由 Fake 网关模拟。
"""
from collections.abc import Callable
from dataclasses import dataclass, field

from manju.application.composition.audio_planning_service import (
    AudioPlan,
    AudioPlanningService,
)
from manju.application.composition.media_gateway import (
    FakeMediaGateway,
    MediaGateway,
    SubtitleCue,
)
from manju.application.composition.stage_executors import (
    BgmStageExecutor,
    ComposeStageExecutor,
    LipsyncStageExecutor,
    SubtitleStageExecutor,
    TtsStageExecutor,
)
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.composition import (
    ComposeJob,
    ComposeLogEntry,
    FinalVideo,
    SubtitleFile,
)
from manju.domain.story import DialogueLine
from manju.domain.storyboard import Storyboard
from manju.domain.workflow import StageRun

_ARTIFACT_TYPE = {
    "audio": ArtifactType.AUDIO,
    "subtitle": ArtifactType.SUBTITLE,
    "video": ArtifactType.VIDEO,
}


@dataclass
class CompositionResult:
    """合成结果：合成任务、产出 Artifact 列表与（成功时）字幕文件、成片，以及步骤日志。"""

    job: ComposeJob
    artifacts: list[Artifact]
    subtitle_file: SubtitleFile | None = None
    logs: list[ComposeLogEntry] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return self.job.final_video is not None and self.job.status.value == "completed"

    @property
    def final_video(self) -> FinalVideo | None:
        return self.job.final_video


class CompositionService:
    """成片生产编排服务。"""

    def __init__(
        self,
        gateway: MediaGateway | None = None,
        artifact_lookup: Callable[[str], Artifact | None] | None = None,
    ) -> None:
        gw = gateway or FakeMediaGateway()
        self._planner = AudioPlanningService()
        self._tts = TtsStageExecutor(gw)
        self._subtitle = SubtitleStageExecutor(gw)
        self._bgm = BgmStageExecutor(gw)
        self._lipsync = LipsyncStageExecutor(gw)
        self._gateway = gw
        self._artifact_lookup = artifact_lookup or (lambda _artifact_id: None)

    def plan_audio(
        self,
        storyboard: Storyboard,
        dialogue_by_shot: dict[str, list[DialogueLine]],
    ) -> AudioPlan:
        return self._planner.plan(storyboard, dialogue_by_shot)

    def compose(
        self,
        storyboard: Storyboard,
        dialogue_by_shot: dict[str, list[DialogueLine]],
        episode_id: str,
        job: ComposeJob | None = None,
        should_fail: Callable[[dict[str, object]], str | None] | None = None,
        novel_id: str | None = None,
    ) -> CompositionResult:
        """运行完整合成链路，产出成片或在失败时保留中间资产可重试。

        传入既有 failed 的 job 即为重试：保留其已登记的中间资产，复用其升版逻辑。
        novel_id 为冗余小说归属，写入 job 与各过程资产，支撑按小说聚合查看。
        """
        plan = self._planner.plan(storyboard, dialogue_by_shot)
        compose_job = job or ComposeJob.create(episode_id=episode_id, novel_id=novel_id)
        if novel_id and compose_job.novel_id is None:
            compose_job.novel_id = novel_id
        job_novel_id = compose_job.novel_id
        artifacts: list[Artifact] = []
        logs: list[ComposeLogEntry] = [
            ComposeLogEntry(
                step="plan",
                title="音频规划",
                detail=(
                    f"配音任务 {len(plan.tts_tasks)} 条 · 字幕条目 "
                    f"{len(plan.subtitle_cues)} 条 · 总时长 {plan.total_duration_ms / 1000:.1f}s"
                ),
            )
        ]

        # 配音 / 配乐 / 字幕 / 口型 产出中间 Artifact 并登记到 job
        subtitle_file, av_artifacts = self._run_intermediate_stages(
            plan, episode_id, compose_job, artifacts, logs, job_novel_id
        )
        av_artifacts = self._merge_storyboard_visual_artifacts(storyboard, av_artifacts)

        # 合成：仅以真实音视频轨道（audio/video）作为 ffmpeg 输入；无轨道则合成留空。
        composer = ComposeStageExecutor(self._gateway, should_fail=should_fail)
        compose_job.start()
        sr = StageRun(id="sr-compose", workflow_run_id=episode_id,
                      stage_name="compose", executor="compose")
        result = composer.execute(
            sr,
            {
                "intermediate_artifact_ids": compose_job.intermediate_artifact_ids,
                "inputs": [artifact.uri for artifact in av_artifacts],
                "visual_segments": [
                    {
                        "uri": artifact.uri,
                        "duration_ms": int(round(shot.duration_sec * 1000)),
                    }
                    for shot in storyboard.shots
                    for artifact in self._storyboard_visual_artifacts_for_shot(shot)
                ],
                "duration_ms": plan.total_duration_ms,
            },
        )
        if not result.succeeded:
            compose_job.fail(str(result.error_message))
            logs.append(
                ComposeLogEntry(
                    step="compose", title="成片合成",
                    detail=f"失败：{result.error_message}", status="failed",
                )
            )
            compose_job.set_logs(logs)
            return CompositionResult(job=compose_job, artifacts=artifacts,
                                     subtitle_file=subtitle_file, logs=logs)

        final_artifact = self._artifact_from_snapshot(
            result.output_snapshot,
            episode_id,
            compose_job.id,
            "compose",
            job_novel_id,
            editable_payload={
                "kind": "compose",
                "duration_ms": plan.total_duration_ms,
                "visual_segments": [
                    {
                        "uri": artifact.uri,
                        "duration_ms": int(round(shot.duration_sec * 1000)),
                    }
                    for shot in storyboard.shots
                    for artifact in self._storyboard_visual_artifacts_for_shot(shot)
                ],
                "inputs": [
                    {
                        "artifact_id": artifact.id,
                        "compose_step": artifact.compose_step,
                        "shot_id": artifact.shot_id,
                        "uri": artifact.uri,
                    }
                    for artifact in av_artifacts
                ],
            },
        )
        artifacts.append(final_artifact)
        duration_sec = plan.total_duration_ms / 1000
        compose_job.complete(artifact_id=final_artifact.id, duration_sec=duration_sec)
        fv = compose_job.final_video
        logs.append(
            ComposeLogEntry(
                step="compose", title="成片合成",
                detail=(
                    f"v{fv.version if fv else 1} · {duration_sec:.1f}s · {final_artifact.uri}"
                ),
                artifact_ids=[final_artifact.id],
            )
        )
        compose_job.set_logs(logs)
        return CompositionResult(job=compose_job, artifacts=artifacts,
                                 subtitle_file=subtitle_file, logs=logs)

    def _merge_storyboard_visual_artifacts(
        self,
        storyboard: Storyboard,
        av_artifacts: list[Artifact],
    ) -> list[Artifact]:
        merged = list(av_artifacts)
        seen_ids = {artifact.id for artifact in merged}
        for shot in storyboard.shots:
            for artifact in self._storyboard_visual_artifacts_for_shot(shot):
                if artifact.id in seen_ids:
                    continue
                merged.append(artifact)
                seen_ids.add(artifact.id)
        return merged

    def _storyboard_visual_artifacts_for_shot(self, shot) -> list[Artifact]:
        artifacts: list[Artifact] = []
        for artifact_id, expected_type in (
            (shot.video_artifact_id, ArtifactType.VIDEO),
            (shot.image_artifact_id, ArtifactType.IMAGE),
        ):
            if not artifact_id:
                continue
            artifact = self._artifact_lookup(artifact_id)
            if artifact is None or artifact.artifact_type != expected_type:
                continue
            artifacts.append(artifact)
        return artifacts

    def _run_intermediate_stages(
        self,
        plan: AudioPlan,
        episode_id: str,
        compose_job: ComposeJob,
        artifacts: list[Artifact],
        logs: list[ComposeLogEntry],
        novel_id: str | None = None,
    ) -> tuple[SubtitleFile | None, list[Artifact]]:
        """产出配音/配乐/字幕/口型中间资产。

        「一切以真实为主」：网关留空（返回 skipped）的步骤不产出 Artifact，仅记 skipped 日志。
        返回（字幕文件或 None, 可供合成的真实音视频轨道 Artifact 列表）。
        """
        av_artifacts: list[Artifact] = []

        tts_ids: list[str] = []
        tts_skips = 0
        for task in plan.tts_tasks:
            artifact = self._produce(
                self._tts,
                {"text": task.text, "character": task.character, "shot_id": task.shot_id},
                episode_id, compose_job, artifacts, "tts", novel_id, task.shot_id,
            )
            if artifact is None:
                tts_skips += 1
                continue
            tts_ids.append(artifact.id)
            av_artifacts.append(artifact)
        logs.append(self._stage_log(
            "tts", "配音合成 (TTS)", tts_ids,
            done_detail=f"{len(tts_ids)} 条语音轨道",
            skip_count=tts_skips, total=len(plan.tts_tasks),
            skip_detail="TTS 网关未配置或无凭据，配音未产出",
        ))

        bgm = self._produce(
            self._bgm, {"duration_ms": plan.total_duration_ms},
            episode_id, compose_job, artifacts, "bgm", novel_id,
        )
        if bgm is not None:
            av_artifacts.append(bgm)
        logs.append(self._stage_log(
            "bgm", "配乐合成 (BGM)", [bgm.id] if bgm else [],
            done_detail="1 条背景音乐", skip_count=0 if bgm else 1, total=1,
            skip_detail="BGM 网关未接入，配乐未产出",
        ))

        lipsync = self._produce(
            self._lipsync, {}, episode_id, compose_job, artifacts, "lipsync", novel_id,
        )
        if lipsync is not None:
            av_artifacts.append(lipsync)
        logs.append(self._stage_log(
            "lipsync", "口型对齐 (Lip-sync)", [lipsync.id] if lipsync else [],
            done_detail="1 条口型视频", skip_count=0 if lipsync else 1, total=1,
            skip_detail="口型网关未接入，口型视频未产出",
        ))

        subtitle_artifact = self._produce(
            self._subtitle,
            {"cues": plan.subtitle_cues, "cue_count": len(plan.subtitle_cues)},
            episode_id, compose_job, artifacts, "subtitle", novel_id,
        )
        logs.append(self._stage_log(
            "subtitle", "字幕生成", [subtitle_artifact.id] if subtitle_artifact else [],
            done_detail=f"{len(plan.subtitle_cues)} 条字幕",
            skip_count=0 if subtitle_artifact else 1, total=1,
            skip_detail="无字幕条目，字幕未产出",
        ))

        subtitle_file = (
            SubtitleFile.create(
                episode_id=episode_id, artifact_id=subtitle_artifact.id,
                cue_count=len(plan.subtitle_cues),
            )
            if subtitle_artifact is not None and plan.subtitle_cues
            else None
        )
        return subtitle_file, av_artifacts

    @staticmethod
    def _stage_log(
        step: str,
        title: str,
        artifact_ids: list[str],
        done_detail: str,
        skip_count: int,
        total: int,
        skip_detail: str,
    ) -> ComposeLogEntry:
        """根据是否有产出生成 ok 或 skipped 步骤日志。"""
        if artifact_ids:
            detail = done_detail
            if skip_count:
                detail += f"（{skip_count}/{total} 留空：{skip_detail}）"
            return ComposeLogEntry(step=step, title=title, detail=detail,
                                   artifact_ids=artifact_ids)
        return ComposeLogEntry(step=step, title=title, detail=skip_detail,
                               status="skipped")

    def _produce(
        self,
        executor: object,
        input_snapshot: dict[str, object],
        episode_id: str,
        compose_job: ComposeJob,
        artifacts: list[Artifact],
        compose_step: str,
        novel_id: str | None = None,
        shot_id: str | None = None,
    ) -> Artifact | None:
        sr = StageRun(id=f"sr-{executor.stage_name}", workflow_run_id=episode_id,  # type: ignore[attr-defined]
                      stage_name=executor.stage_name, executor=executor.stage_name)  # type: ignore[attr-defined]
        result = executor.execute(sr, input_snapshot)  # type: ignore[attr-defined]
        if result.output_snapshot.get("skipped") or "uri" not in result.output_snapshot:
            return None
        artifact = self._artifact_from_snapshot(
            result.output_snapshot,
            episode_id,
            compose_job.id,
            compose_step,
            novel_id,
            shot_id,
            editable_payload=_editable_payload_for_step(compose_step, input_snapshot),
        )
        artifacts.append(artifact)
        compose_job.add_intermediate(artifact.id)
        return artifact

    @staticmethod
    def _artifact_from_snapshot(
        snapshot: dict[str, object],
        episode_id: str,
        compose_job_id: str | None = None,
        compose_step: str | None = None,
        novel_id: str | None = None,
        shot_id: str | None = None,
        editable_payload: dict[str, object] | None = None,
    ) -> Artifact:
        artifact_type = _ARTIFACT_TYPE[str(snapshot["artifact_type"])]
        duration = snapshot.get("duration_sec")
        byte_size = snapshot.get("byte_size")
        return Artifact.create(
            artifact_type=artifact_type, uri=str(snapshot["uri"]),
            owner_type="episode", owner_id=episode_id,
            created_by_stage_run_id=str(snapshot.get("stage_run_id", "")) or None,
            novel_id=novel_id, compose_job_id=compose_job_id, compose_step=compose_step,
            shot_id=shot_id,
            editable_payload=editable_payload,
            media_content_type=(
                str(snapshot["content_type"]) if snapshot.get("content_type") else None
            ),
            media_duration_sec=float(duration) if duration is not None else None,
            media_byte_size=int(byte_size) if byte_size is not None else None,
        )


def _editable_payload_for_step(
    compose_step: str,
    input_snapshot: dict[str, object],
) -> dict[str, object]:
    if compose_step == "subtitle":
        return {
            "kind": compose_step,
            "cue_count": int(input_snapshot.get("cue_count", 0) or 0),
            "cues": [
                {
                    "start_ms": int(cue.start_ms),
                    "end_ms": int(cue.end_ms),
                    "text": str(cue.text),
                    "character": str(cue.character),
                }
                for cue in (input_snapshot.get("cues", ()) or ())
            ],
        }
    payload: dict[str, object] = {"kind": compose_step}
    for key, value in input_snapshot.items():
        if key == "inputs":
            payload[key] = [str(item) for item in (value or ())]
        else:
            payload[key] = value
    return payload
