"""字幕格式化——由字幕条目时间轴渲染为 WebVTT 文本（纯算法，无外部依赖）。

WebVTT 是浏览器 ``<track>`` 与 ``<video>`` 原生支持的字幕格式，便于前端真实预览。
本模块只做确定性的文本渲染，可独立单元测试，不触碰 ffmpeg 或文件系统。
"""
from collections.abc import Sequence

from manju.application.composition.media_gateway import SubtitleCue


def _fmt_timestamp(ms: int) -> str:
    """毫秒 → WebVTT 时间码 ``HH:MM:SS.mmm``。"""
    if ms < 0:
        ms = 0
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def render_webvtt(cues: Sequence[SubtitleCue]) -> str:
    """把字幕条目渲染为 WebVTT 文本。

    每条 cue 输出一个时间码区间块，角色名以 ``角色：文本`` 形式前置（无角色则仅文本）。
    """
    lines: list[str] = ["WEBVTT", ""]
    for index, cue in enumerate(cues, start=1):
        body = f"{cue.character}：{cue.text}" if cue.character else cue.text
        lines.append(str(index))
        lines.append(f"{_fmt_timestamp(cue.start_ms)} --> {_fmt_timestamp(cue.end_ms)}")
        lines.append(body)
        lines.append("")
    return "\n".join(lines)
