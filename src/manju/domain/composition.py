"""音频与合成上下文（Composition Context）领域模型（§19 P2）。

承载从分镜到成片的音频生成与合成链路核心概念：
- AudioTask：音频任务实体（tts 配音 / bgm 配乐），由分镜镜头 + 台词派生，记录配音文本、
  角色、时间码与产出音频 Artifact 引用。
- SubtitleFile：字幕文件实体，由台词时间轴生成，对应一个 subtitle 类型 Artifact。
- ComposeJob：合成任务聚合根，编排「画面 + 配音 + 字幕 + 配乐 + 口型」合成为成片；失败时
  保留已产出的中间资产引用并支持重试，不丢弃已完成产物。
- FinalVideo：最终成片实体，可版本化（每次重新合成产生新版本，旧版本保留可追溯）。
- PublishPackage：发布包实体，绑定成片与平台导出规格，供分发。
- PlatformExportSpec：平台导出规格值对象（分辨率 / 码率 / 容器 / 时长上限）。
- FinalReview：终审记录实体，记录终审决策。

本模块只表达领域概念与不变量，不依赖框架、ORM 或媒体 SDK。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class AudioTaskKind(StrEnum):
    """音频任务类型。"""

    TTS = "tts"
    BGM = "bgm"


class AudioTaskStatus(StrEnum):
    """音频任务状态。"""

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ComposeStatus(StrEnum):
    """合成任务状态机。"""

    PENDING = "pending"
    RUNNING = "running"
    FAILED = "failed"
    COMPLETED = "completed"


class FinalReviewDecision(StrEnum):
    """终审决策。"""

    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True)
class ComposeLogEntry:
    """合成链路的一条步骤日志（持久化随 ComposeJob 整存，供 UI 按时间线回放）。

    step 为阶段标识（plan/tts/bgm/lipsync/subtitle/compose），title 为中文步骤名，
    detail 为明细（数量/时长/产物引用），status 为 ok/failed，artifact_ids 为该步产出的
    资产 id（支撑「按步骤定位资产」与重跑）。
    """

    step: str
    title: str
    detail: str
    status: str = "ok"
    artifact_ids: list[str] = field(default_factory=list)


@dataclass
class AudioTask:
    """音频任务实体：一条配音（tts）或一段配乐（bgm）的生成任务。"""

    id: str
    kind: AudioTaskKind
    shot_id: str | None
    character: str
    text: str
    start_ms: int
    end_ms: int
    status: AudioTaskStatus = AudioTaskStatus.PENDING
    audio_artifact_id: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        if self.end_ms <= self.start_ms:
            raise ValueError("AudioTask.end_ms must be greater than start_ms")
        if self.kind == AudioTaskKind.TTS and not self.text:
            raise ValueError("tts AudioTask requires text")

    @classmethod
    def tts(
        cls, shot_id: str, character: str, text: str, start_ms: int, end_ms: int
    ) -> "AudioTask":
        return cls(
            id=str(uuid4()), kind=AudioTaskKind.TTS, shot_id=shot_id,
            character=character, text=text, start_ms=start_ms, end_ms=end_ms,
        )

    @classmethod
    def bgm(cls, start_ms: int, end_ms: int, text: str = "") -> "AudioTask":
        return cls(
            id=str(uuid4()), kind=AudioTaskKind.BGM, shot_id=None,
            character="", text=text, start_ms=start_ms, end_ms=end_ms,
        )

    def succeed(self, audio_artifact_id: str) -> None:
        """标记任务成功并绑定产出音频 Artifact。"""
        if not audio_artifact_id:
            raise ValueError("audio_artifact_id is required to succeed")
        self.status = AudioTaskStatus.SUCCEEDED
        self.audio_artifact_id = audio_artifact_id
        self.error_message = None

    def fail(self, error_message: str) -> None:
        self.status = AudioTaskStatus.FAILED
        self.error_message = error_message


@dataclass
class SubtitleFile:
    """字幕文件实体：由台词时间轴生成，对应一个 subtitle Artifact。"""

    id: str
    episode_id: str
    artifact_id: str
    cue_count: int

    def __post_init__(self) -> None:
        if not self.artifact_id:
            raise ValueError("SubtitleFile.artifact_id is required")
        if self.cue_count <= 0:
            raise ValueError("SubtitleFile.cue_count must be positive")

    @classmethod
    def create(cls, episode_id: str, artifact_id: str, cue_count: int) -> "SubtitleFile":
        return cls(
            id=str(uuid4()), episode_id=episode_id,
            artifact_id=artifact_id, cue_count=cue_count,
        )


@dataclass(frozen=True)
class PlatformExportSpec:
    """平台导出规格值对象：分辨率、码率、容器格式与时长上限。"""

    platform: str
    width: int
    height: int
    bitrate_kbps: int
    container: str = "mp4"
    max_duration_sec: int | None = None

    def __post_init__(self) -> None:
        if not self.platform:
            raise ValueError("PlatformExportSpec.platform is required")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("PlatformExportSpec dimensions must be positive")
        if self.bitrate_kbps <= 0:
            raise ValueError("PlatformExportSpec.bitrate_kbps must be positive")

    def accepts_duration(self, duration_sec: float) -> bool:
        """成片时长是否在平台时长上限内（无上限恒为真）。"""
        if self.max_duration_sec is None:
            return True
        return duration_sec <= self.max_duration_sec


@dataclass
class FinalVideo:
    """最终成片实体：可版本化，每次重新合成产生新版本。"""

    id: str
    episode_id: str
    version: int
    artifact_id: str
    duration_sec: float
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.version < 1:
            raise ValueError("FinalVideo.version must be >= 1")
        if not self.artifact_id:
            raise ValueError("FinalVideo.artifact_id is required")
        if self.duration_sec <= 0:
            raise ValueError("FinalVideo.duration_sec must be positive")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls, episode_id: str, artifact_id: str, duration_sec: float, version: int = 1
    ) -> "FinalVideo":
        return cls(
            id=str(uuid4()), episode_id=episode_id, version=version,
            artifact_id=artifact_id, duration_sec=duration_sec,
        )

    def next_version(self, artifact_id: str, duration_sec: float) -> "FinalVideo":
        """据当前成片生成下一版（不就地修改，保留历史版本可追溯）。"""
        return FinalVideo.create(
            episode_id=self.episode_id, artifact_id=artifact_id,
            duration_sec=duration_sec, version=self.version + 1,
        )


@dataclass
class ComposeJob:
    """合成任务聚合根：编排画面/配音/字幕/配乐/口型合成为成片。

    失败时保留已产出的中间资产引用（intermediate_artifact_ids）并可重试，避免丢弃已完成产物。
    成功时产出 FinalVideo。状态机：pending → running →（failed ⇄ running）→ completed。
    """

    id: str
    episode_id: str
    status: ComposeStatus = ComposeStatus.PENDING
    intermediate_artifact_ids: list[str] = field(default_factory=list)
    final_video: FinalVideo | None = None
    attempts: int = 0
    error_message: str | None = None
    # 冗余小说归属（episode→project→novel 解析），支撑「按小说聚合查资产」。
    novel_id: str | None = None
    # 步骤日志（随聚合整存，重查可回放）。
    logs: list[ComposeLogEntry] = field(default_factory=list)

    @classmethod
    def create(cls, episode_id: str, novel_id: str | None = None) -> "ComposeJob":
        if not episode_id:
            raise ValueError("ComposeJob.episode_id is required")
        return cls(id=str(uuid4()), episode_id=episode_id, novel_id=novel_id)

    def set_logs(self, logs: list[ComposeLogEntry]) -> None:
        """以本次合成的步骤日志覆盖旧日志（重跑/重剪时反映最新一轮）。"""
        self.logs = list(logs)

    def add_intermediate(self, artifact_id: str) -> None:
        """登记一个中间资产引用（配音/字幕/配乐/口型轨道等），失败重试时保留。"""
        if artifact_id and artifact_id not in self.intermediate_artifact_ids:
            self.intermediate_artifact_ids.append(artifact_id)

    def start(self) -> None:
        """开始一次合成：

        - pending/failed：首次合成或失败重试。
        - completed：重剪（recompose），将在已有成片上升版。
        running 态不可重入。递增尝试次数。
        """
        if self.status == ComposeStatus.RUNNING:
            raise ValueError("Running compose job cannot start again")
        self.status = ComposeStatus.RUNNING
        self.attempts += 1
        self.error_message = None

    def fail(self, error_message: str) -> None:
        """合成失败：转 failed，保留已登记的中间资产以便重试。"""
        if self.status != ComposeStatus.RUNNING:
            raise ValueError("Only running compose job can fail")
        self.status = ComposeStatus.FAILED
        self.error_message = error_message

    def complete(self, artifact_id: str, duration_sec: float) -> FinalVideo:
        """合成成功：产出 FinalVideo（首次为 v1，重试成功在已有成片上升版）。"""
        if self.status != ComposeStatus.RUNNING:
            raise ValueError("Only running compose job can complete")
        if self.final_video is None:
            self.final_video = FinalVideo.create(
                episode_id=self.episode_id, artifact_id=artifact_id,
                duration_sec=duration_sec,
            )
        else:
            self.final_video = self.final_video.next_version(artifact_id, duration_sec)
        self.status = ComposeStatus.COMPLETED
        self.error_message = None
        return self.final_video

    @property
    def can_retry(self) -> bool:
        return self.status == ComposeStatus.FAILED


@dataclass
class PublishPackage:
    """发布包实体：绑定成片与平台导出规格，供分发。"""

    id: str
    final_video_id: str
    export_spec: PlatformExportSpec

    @classmethod
    def create(
        cls, final_video: FinalVideo, export_spec: PlatformExportSpec
    ) -> "PublishPackage":
        """据成片与平台规格创建发布包；成片时长须满足平台时长上限。"""
        if not export_spec.accepts_duration(final_video.duration_sec):
            raise ValueError("final video duration exceeds platform limit")
        return cls(
            id=str(uuid4()), final_video_id=final_video.id, export_spec=export_spec
        )


@dataclass
class FinalReview:
    """终审记录实体：记录终审决策与意见。"""

    id: str
    final_video_id: str
    reviewer_id: str
    decision: FinalReviewDecision
    comment: str = ""

    @classmethod
    def record(
        cls,
        final_video_id: str,
        reviewer_id: str,
        decision: FinalReviewDecision,
        comment: str = "",
    ) -> "FinalReview":
        if not final_video_id:
            raise ValueError("FinalReview.final_video_id is required")
        if not reviewer_id:
            raise ValueError("FinalReview.reviewer_id is required")
        return cls(
            id=str(uuid4()), final_video_id=final_video_id,
            reviewer_id=reviewer_id, decision=decision, comment=comment,
        )
