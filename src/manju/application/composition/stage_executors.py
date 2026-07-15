"""音频与合成 Stage executors（§19 P2）。

把 tts / subtitle / bgm / lipsync / compose 五个阶段接入既有 StageExecutor 骨架。各执行器
依赖 MediaGateway Port 产出对应媒体，并把产物引用与媒体元数据写入 output_snapshot。

「一切以真实为主，不造假数据」：网关能真实产出则回填 uri/content_type/媒体元数据；
网关返回 None（无能力，如无凭据的 TTS、未接入的 BGM/lipsync）时，executor 返回 skipped
StageResult（output_snapshot 不含 uri），由编排层据此不产出 Artifact 并记录留空原因。

compose 阶段编排前序音视频轨道合成成片：注入失败时返回失败 StageResult 但保留已产出的
中间资产引用，供 ComposeJob 重试，不丢弃已完成产物。

FakeMediaGateway 仅供单元测试隔离（从 media_gateway 模块导入并在此 re-export 以兼容存量引用）。
"""
from collections.abc import Callable

from manju.application.composition.media_gateway import (
    FakeMediaGateway,
    MediaGateway,
    MediaRequest,
    MediaResult,
)
from manju.application.stage_executor import StageResult
from manju.domain.workflow import StageRun

__all__ = [
    "FakeMediaGateway",
    "TtsStageExecutor",
    "SubtitleStageExecutor",
    "BgmStageExecutor",
    "LipsyncStageExecutor",
    "ComposeStageExecutor",
]


def _skipped_result(stage_name: str, stage_run: StageRun, reason: str) -> StageResult:
    """构造一条「该步未产出媒体」的成功但留空 StageResult（不含 uri）。

    succeeded 仍为 True（步骤本身正常执行，只是无能力产出），编排层凭 output_snapshot 无 uri
    判定留空，记 skipped 日志，不产出 Artifact。
    """
    return StageResult(
        output_snapshot={
            "stage_name": stage_name,
            "skipped": True,
            "skip_reason": reason,
            "stage_run_id": stage_run.id,
        },
    )


def _media_result(
    stage_name: str,
    artifact_type: str,
    media: MediaResult,
    stage_run: StageRun,
    extra: dict[str, object] | None = None,
    requires_approval: bool = False,
) -> StageResult:
    snapshot: dict[str, object] = {
        "stage_name": stage_name,
        "artifact_type": artifact_type,
        "uri": media.uri,
        "content_type": media.content_type,
        "duration_sec": media.duration_sec,
        "byte_size": media.byte_size,
        "stage_run_id": stage_run.id,
    }
    if extra:
        snapshot.update(extra)
    return StageResult(output_snapshot=snapshot, requires_approval=requires_approval)


class TtsStageExecutor:
    """配音阶段：为台词生成配音音频 Artifact 引用。"""

    stage_name = "tts"

    def __init__(self, gateway: MediaGateway | None = None) -> None:
        self._gateway = gateway or FakeMediaGateway()

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        media = self._gateway.synthesize(
            MediaRequest(
                kind="tts",
                text=str(input_snapshot.get("text", "")),
                voice=input_snapshot.get("voice"),  # type: ignore[arg-type]
                shot_id=input_snapshot.get("shot_id"),  # type: ignore[arg-type]
                character=str(input_snapshot.get("character", "")),
            )
        )
        if media is None:
            return _skipped_result(
                self.stage_name, stage_run, "TTS 网关未配置或无可用凭据，配音未产出"
            )
        return _media_result(self.stage_name, "audio", media, stage_run)


class SubtitleStageExecutor:
    """字幕阶段：据台词时间轴生成字幕文件 Artifact 引用。"""

    stage_name = "subtitle"

    def __init__(self, gateway: MediaGateway | None = None) -> None:
        self._gateway = gateway or FakeMediaGateway()

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        cues = input_snapshot.get("cues", ()) or ()
        media = self._gateway.synthesize(MediaRequest(kind="subtitle", cues=cues))  # type: ignore[arg-type]
        if media is None:
            return _skipped_result(self.stage_name, stage_run, "无字幕条目，字幕未产出")
        return _media_result(
            self.stage_name, "subtitle", media, stage_run,
            extra={"cue_count": input_snapshot.get("cue_count", 0)},
        )


class BgmStageExecutor:
    """配乐阶段：生成 BGM 音频 Artifact 引用。"""

    stage_name = "bgm"

    def __init__(self, gateway: MediaGateway | None = None) -> None:
        self._gateway = gateway or FakeMediaGateway()

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        media = self._gateway.synthesize(
            MediaRequest(
                kind="bgm",
                duration_ms=int(input_snapshot.get("duration_ms", 0) or 0),
            )
        )
        if media is None:
            return _skipped_result(self.stage_name, stage_run, "BGM 网关未接入，配乐未产出")
        return _media_result(self.stage_name, "audio", media, stage_run)


class LipsyncStageExecutor:
    """口型阶段：据配音与画面生成口型对齐视频 Artifact 引用。"""

    stage_name = "lipsync"

    def __init__(self, gateway: MediaGateway | None = None) -> None:
        self._gateway = gateway or FakeMediaGateway()

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        media = self._gateway.synthesize(
            MediaRequest(
                kind="lipsync",
                inputs=input_snapshot.get("inputs", ()) or (),  # type: ignore[arg-type]
            )
        )
        if media is None:
            return _skipped_result(
                self.stage_name, stage_run, "口型网关未接入，口型视频未产出"
            )
        return _media_result(self.stage_name, "video", media, stage_run)


class ComposeStageExecutor:
    """合成阶段：把画面/配音/字幕/配乐/口型合成为成片 Artifact 引用。

    合成可能失败（可注入 should_fail 回调模拟）；失败时返回失败 StageResult，并在
    output_snapshot.intermediate_artifact_ids 中回传已产出的中间资产，供 ComposeJob 保留重试。
    若网关返回 None（无真实上游轨道可合），同样以失败 StageResult 表达，避免产出占位成片。
    需要终审，故 requires_approval=True。
    """

    stage_name = "compose"
    requires_approval = True

    def __init__(
        self,
        gateway: MediaGateway | None = None,
        should_fail: Callable[[dict[str, object]], str | None] | None = None,
    ) -> None:
        self._gateway = gateway or FakeMediaGateway()
        self._should_fail = should_fail or (lambda _snapshot: None)

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        intermediates = list(input_snapshot.get("intermediate_artifact_ids", []) or [])
        error = self._should_fail(input_snapshot)
        if error:
            return self._failed(stage_run, intermediates, error)
        media = self._gateway.synthesize(
            MediaRequest(
                kind="compose",
                inputs=input_snapshot.get("inputs", ()) or (),  # type: ignore[arg-type]
                duration_ms=int(input_snapshot.get("duration_ms", 0) or 0),
                options={
                    "visual_segments": list(input_snapshot.get("visual_segments", []) or [])
                },
            )
        )
        if media is None:
            return self._failed(
                stage_run, intermediates, "无可用的真实媒体轨道，成片未产出"
            )
        return _media_result(
            self.stage_name, "video", media, stage_run,
            extra={"intermediate_artifact_ids": intermediates},
            requires_approval=self.requires_approval,
        )

    def _failed(
        self, stage_run: StageRun, intermediates: list[str], error: str
    ) -> StageResult:
        return StageResult(
            output_snapshot={
                "stage_name": self.stage_name,
                "intermediate_artifact_ids": intermediates,
                "stage_run_id": stage_run.id,
            },
            error_message=error,
        )
