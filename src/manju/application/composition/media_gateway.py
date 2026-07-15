"""媒体网关 Port——合成链路与具体媒体实现之间的抽象边界。

合成编排（CompositionService / Stage executors）只依赖本模块的 Protocol 与值对象；
真实媒体实现（字幕本地生成、TTS、ffmpeg 合成等）由 infrastructure 层适配，按容器注入。

核心契约（用户要求「一切以真实为主，不造假数据」）：
- 能真实产出的步骤返回携带可访问 URI 的 ``MediaResult``。
- 暂无能力的步骤（无凭据的 TTS、未接入的 BGM/lipsync 等）返回 ``None`` 表示「留空」，
  由编排层据此不产出 Artifact 并记录 ``skipped`` 原因；绝不回退占位/样例媒体。

``FakeMediaGateway`` 仅供单元测试隔离使用（产出确定性 ``fake://`` URI，不落字节、不触外部），
绝不出现在 dev/prod 运行路径。
"""
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class SubtitleCue:
    """字幕条目：时间码区间、角色与文本（用于本地生成 .vtt/.srt）。"""

    start_ms: int
    end_ms: int
    character: str
    text: str


@dataclass(frozen=True)
class MediaRequest:
    """媒体合成请求。

    kind 为步骤类型（tts/bgm/lipsync/subtitle/compose）；其余字段按步骤选择性填充：
    - tts：text（必填）、voice、shot_id、character。
    - subtitle：cues（字幕条目时间轴）。
    - compose / lipsync：inputs（上游资产的本地落地路径，供 ffmpeg/模型读取）。
    - bgm / compose：duration_ms（总时长）。
    options 透传额外参数，不参与契约稳定性约束。
    """

    kind: str
    text: str = ""
    voice: str | None = None
    shot_id: str | None = None
    character: str = ""
    cues: Sequence[SubtitleCue] = ()
    inputs: Sequence[str] = ()
    duration_ms: int = 0
    options: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class MediaResult:
    """媒体合成结果：落地后可访问的 URI 与媒体元数据。

    uri 为内部可解析 URI（真实实现产出 ``media://{key}``；Fake 产出 ``fake://...``）。
    content_type 为 MIME 类型（audio/mpeg、video/mp4、text/vtt …），供文件服务端点与前端播放器使用。
    """

    uri: str
    content_type: str
    duration_sec: float | None = None
    byte_size: int | None = None


class MediaGateway(Protocol):
    """媒体网关 Port：据请求产出真实媒体；无能力时返回 None（留空）。"""

    def synthesize(self, request: MediaRequest) -> MediaResult | None:
        ...


# 各步骤的 Fake content-type，仅用于测试桩产出确定性元数据。
_FAKE_CONTENT_TYPE = {
    "tts": "audio/mpeg",
    "bgm": "audio/mpeg",
    "lipsync": "video/mp4",
    "subtitle": "text/vtt",
    "compose": "video/mp4",
}


@dataclass(frozen=True)
class FakeMediaGateway:
    """Fake 媒体网关：返回确定性 ``fake://`` 产物，供单元测试打通合成链路。

    不落字节、不访问外部、绝不进 dev/prod；产物 ``playable=False``，文件服务端点对其返回 404。
    """

    def synthesize(self, request: MediaRequest) -> MediaResult:
        content_type = _FAKE_CONTENT_TYPE.get(request.kind, "application/octet-stream")
        return MediaResult(
            uri=f"fake://{request.kind}/{uuid4().hex}",
            content_type=content_type,
        )
