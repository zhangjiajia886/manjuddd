"""真实媒体网关——dev/prod 的唯一媒体实现（MediaGateway Port 的真实适配）。

「一切以真实为主，不造假数据」原则下各步策略：
- subtitle：由字幕条目时间轴本地生成真实 WebVTT 字节（纯算法，无外部依赖），落 MediaStore。
- compose：有真实上游轨道（音/视频本地路径）时用 ffmpeg 合成 mp4；无轨道则返回 None（留空）。
- tts：注入了真实 TTS 网关（如 Fish/SouthGrid）时合成音频字节落库；未注入则返回 None。
- bgm / lipsync：暂未接入真实能力，返回 None（留空），待后续接入。

返回 None 即「该步无能力产出」，由编排层据此不产出 Artifact 并记录留空原因；绝不回退占位媒体。
"""
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from manju.application.composition.media_gateway import (
    MediaRequest,
    MediaResult,
)
from manju.application.composition.media_store import MediaStore
from manju.application.composition.subtitle_format import render_webvtt

# TTS 网关签名：据文本/音色合成音频，返回 (音频字节, content_type)；无能力时抛错或返回 None。
TtsSynthesizer = Callable[[MediaRequest], tuple[bytes, str] | None]


class RealMediaGateway:
    """真实媒体网关。

    media_store 用于落地产物字节并取上游本地路径；ffmpeg_bin 为 ffmpeg 可执行路径；
    tts_synthesizer 为可选的真实 TTS 合成器（注入则 tts 步走真实合成，否则留空）。
    """

    def __init__(
        self,
        media_store: MediaStore,
        ffmpeg_bin: str = "ffmpeg",
        tts_synthesizer: TtsSynthesizer | None = None,
        key_factory: Callable[[], str] | None = None,
    ) -> None:
        self._store = media_store
        self._ffmpeg = ffmpeg_bin
        self._tts = tts_synthesizer
        self._key = key_factory or (lambda: uuid4().hex)

    def synthesize(self, request: MediaRequest) -> MediaResult | None:
        if request.kind == "subtitle":
            return self._subtitle(request)
        if request.kind == "tts":
            return self._tts_audio(request)
        if request.kind == "compose":
            return self._compose(request)
        # bgm / lipsync：暂无真实能力，留空。
        return None

    # -- subtitle：本地生成真实 WebVTT ------------------------------------
    def _subtitle(self, request: MediaRequest) -> MediaResult | None:
        if not request.cues:
            return None
        text = render_webvtt(request.cues)
        data = text.encode("utf-8")
        stored = self._store.save_bytes(self._key(), data, "text/vtt")
        duration_ms = max((c.end_ms for c in request.cues), default=0)
        return MediaResult(
            uri=stored.uri,
            content_type=stored.content_type,
            duration_sec=duration_ms / 1000 if duration_ms else None,
            byte_size=stored.byte_size,
        )

    # -- tts：注入了真实合成器才产出 --------------------------------------
    def _tts_audio(self, request: MediaRequest) -> MediaResult | None:
        if self._tts is None or not request.text:
            return None
        produced = self._tts(request)
        if produced is None:
            return None
        data, content_type = produced
        stored = self._store.save_bytes(self._key(), data, content_type)
        return MediaResult(
            uri=stored.uri,
            content_type=stored.content_type,
            byte_size=stored.byte_size,
        )

    # -- compose：ffmpeg 合成真实上游轨道 ---------------------------------
    def _compose(self, request: MediaRequest) -> MediaResult | None:
        key = self._key()
        with tempfile.TemporaryDirectory() as tmp:
            local_inputs = [
                p for uri in request.inputs
                if (p := self._store.local_path_for(str(uri))) is not None
            ]
            local_inputs.extend(self._materialize_visual_segments(request, Path(tmp)))
            if not local_inputs:
                return None
            out_path = Path(tmp) / f"{key}.mp4"
            self._run_ffmpeg(local_inputs, out_path)
            data = out_path.read_bytes()
        stored = self._store.save_bytes(key, data, "video/mp4")
        duration_sec = request.duration_ms / 1000 if request.duration_ms else None
        return MediaResult(
            uri=stored.uri,
            content_type=stored.content_type,
            duration_sec=duration_sec,
            byte_size=stored.byte_size,
        )

    def _materialize_visual_segments(self, request: MediaRequest, tmp_dir: Path) -> list[Path]:
        visual_segments = request.options.get("visual_segments", [])
        if not isinstance(visual_segments, list):
            return []
        rendered: list[Path] = []
        for index, segment in enumerate(visual_segments):
            if not isinstance(segment, dict):
                continue
            uri = str(segment.get("uri", ""))
            duration_ms = int(segment.get("duration_ms", 0) or 0)
            src = self._store.local_path_for(uri)
            if src is None:
                continue
            suffix = src.suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
                continue
            out_path = tmp_dir / f"visual-{index}.mp4"
            self._render_still_video(src, out_path, duration_ms)
            rendered.append(out_path)
        return rendered

    def _render_still_video(self, src: Path, out_path: Path, duration_ms: int) -> None:
        bin_path = shutil.which(self._ffmpeg) or self._ffmpeg
        duration_sec = max(duration_ms, 1) / 1000
        cmd = [
            bin_path,
            "-y",
            "-loop", "1",
            "-t", f"{duration_sec:.3f}",
            "-i", str(src),
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
            "-r", "25",
            str(out_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not out_path.exists():
            raise RuntimeError(f"ffmpeg still render failed: {proc.stderr.strip()[:500]}")

    def _run_ffmpeg(self, inputs: list[Path], out_path: Path) -> None:
        bin_path = shutil.which(self._ffmpeg) or self._ffmpeg
        cmd: list[str] = [bin_path, "-y"]
        for src in inputs:
            cmd += ["-i", str(src)]
        # 简单串接：把各输入按出现顺序映射到输出（具体滤镜在 D 阶段细化）。
        cmd += ["-movflags", "+faststart", str(out_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not out_path.exists():
            raise RuntimeError(f"ffmpeg compose failed: {proc.stderr.strip()[:500]}")
