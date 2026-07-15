"""视频知识入库链路的应用层 Port 与 Fake 实现。

定义抽帧、字幕识别、片段嵌入三个抽象 Port，并提供本地开发与测试用的 Fake 实现。
真实实现（ffmpeg 抽帧 / ASR 字幕 / 多模态片段嵌入）位于 infrastructure，按 Port 注入。
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ExtractedFrame:
    """抽帧结果：时间码与帧图 URI。"""

    timecode_ms: int
    uri: str


@dataclass(frozen=True)
class SubtitleCue:
    """字幕条目：时间码区间与文本。"""

    start_ms: int
    end_ms: int
    text: str


class FrameExtractor(Protocol):
    """抽帧 Port：把视频按时间间隔抽取关键帧。"""

    def extract(self, raw: bytes, duration_ms: int, interval_ms: int) -> list[ExtractedFrame]:
        ...


class SubtitleRecognizer(Protocol):
    """字幕识别 Port：从视频识别带时间码的字幕条目。"""

    def recognize(self, raw: bytes, duration_ms: int) -> list[SubtitleCue]:
        ...


class VideoSegmentEmbedder(Protocol):
    """视频片段嵌入 Port：把片段（关键帧 + 字幕文本）编码为向量。"""

    model: str
    dim: int

    def embed(self, subtitle: str, frame_uris: tuple[str, ...]) -> tuple[float, ...]:
        ...


class FakeFrameExtractor:
    """Fake 抽帧：按固定间隔生成确定性关键帧引用，供本地与测试使用。"""

    def __init__(self, frame_uri_prefix: str = "fake://frame") -> None:
        self._prefix = frame_uri_prefix

    def extract(
        self, raw: bytes, duration_ms: int, interval_ms: int
    ) -> list[ExtractedFrame]:
        if interval_ms <= 0:
            raise ValueError("interval_ms must be positive")
        frames: list[ExtractedFrame] = []
        timecode = 0
        while timecode < duration_ms:
            frames.append(
                ExtractedFrame(timecode_ms=timecode, uri=f"{self._prefix}/{timecode}.png")
            )
            timecode += interval_ms
        return frames


class FakeSubtitleRecognizer:
    """Fake 字幕识别：按固定窗口把解码文本切成带时间码的字幕条目。

    把字节按 UTF-8 解码为文本，按行/空白切分均匀铺到时间轴；测试可传入文本字节模拟 ASR。
    """

    def __init__(self, cue_count: int = 3) -> None:
        if cue_count <= 0:
            raise ValueError("cue_count must be positive")
        self._cue_count = cue_count

    def recognize(self, raw: bytes, duration_ms: int) -> list[SubtitleCue]:
        text = raw.decode("utf-8", errors="ignore").strip()
        if not text:
            return []
        tokens = text.split()
        if not tokens:
            return []
        count = min(self._cue_count, len(tokens))
        window = duration_ms // count
        per_cue = max(1, len(tokens) // count)
        cues: list[SubtitleCue] = []
        for i in range(count):
            start = i * window
            end = duration_ms if i == count - 1 else (i + 1) * window
            chunk = tokens[i * per_cue : (i + 1) * per_cue] if i < count - 1 else tokens[i * per_cue :]
            cues.append(SubtitleCue(start_ms=start, end_ms=end, text=" ".join(chunk)))
        return cues


class FakeVideoSegmentEmbedder:
    """Fake 视频片段嵌入：基于字幕文本与帧 URI 的确定性向量，供离线检索与测试。"""

    def __init__(self, dim: int = 16, model: str = "fake-video-embed-v1") -> None:
        if dim <= 0:
            raise ValueError("dim must be positive")
        self.dim = dim
        self.model = model

    def embed(self, subtitle: str, frame_uris: tuple[str, ...]) -> tuple[float, ...]:
        buckets = [0.0] * self.dim
        for token in subtitle.split():
            buckets[self._stable_bucket(token)] += 1.0
        for uri in frame_uris:
            buckets[self._stable_bucket(uri)] += 0.5
        return tuple(buckets)

    def _stable_bucket(self, token: str) -> int:
        acc = 0
        for ch in token:
            acc = (acc * 31 + ord(ch)) % 1_000_000_007
        return acc % self.dim
