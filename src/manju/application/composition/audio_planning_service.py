"""AudioPlanningService——从分镜与台词派生音频任务与字幕（§19 P2）。

把 Storyboard 的镜头按时长铺到时间轴，为携带台词（DialogueLine）的镜头派生 TTS 配音任务，
并为整集派生一段 BGM 配乐任务；同时据台词时间轴产出字幕条目（cue）。音频任务的产出
（音频/字幕 Artifact）由各 Stage executor 在执行时回填，本服务只负责领域编排，不触碰媒体。
"""
from dataclasses import dataclass

from manju.domain.composition import AudioTask
from manju.domain.story import DialogueLine
from manju.domain.storyboard import Storyboard


@dataclass(frozen=True)
class SubtitleCuePlan:
    """字幕条目计划：时间码区间、角色与文本。"""

    start_ms: int
    end_ms: int
    character: str
    text: str


@dataclass(frozen=True)
class AudioPlan:
    """音频规划结果：TTS 任务、BGM 任务与字幕条目计划。"""

    tts_tasks: tuple[AudioTask, ...]
    bgm_task: AudioTask
    subtitle_cues: tuple[SubtitleCuePlan, ...]

    @property
    def total_duration_ms(self) -> int:
        return self.bgm_task.end_ms


class AudioPlanningService:
    """音频规划服务：分镜 + 台词 → 音频任务 + 字幕条目。"""

    def plan(
        self,
        storyboard: Storyboard,
        dialogue_by_shot: dict[str, list[DialogueLine]],
    ) -> AudioPlan:
        """按镜头顺序铺时间轴，派生 TTS / BGM 任务与字幕条目。

        dialogue_by_shot 把 shot_id 映射到其台词列表；同一镜头内的多条台词均分镜头时长。
        无任何台词时拒绝规划，避免产生无配音的空音频计划。
        """
        if not storyboard.shots:
            raise ValueError("storyboard has no shots to plan audio")

        tts_tasks: list[AudioTask] = []
        cues: list[SubtitleCuePlan] = []
        cursor_ms = 0
        for shot in storyboard.shots:
            shot_ms = int(shot.duration_sec * 1000)
            lines = dialogue_by_shot.get(shot.id, [])
            if lines:
                slice_ms = max(1, shot_ms // len(lines))
                for i, line in enumerate(lines):
                    start = cursor_ms + i * slice_ms
                    end = cursor_ms + shot_ms if i == len(lines) - 1 else start + slice_ms
                    tts_tasks.append(
                        AudioTask.tts(
                            shot_id=shot.id, character=line.character,
                            text=line.text, start_ms=start, end_ms=end,
                        )
                    )
                    cues.append(
                        SubtitleCuePlan(
                            start_ms=start, end_ms=end,
                            character=line.character, text=line.text,
                        )
                    )
            cursor_ms += shot_ms

        if not tts_tasks:
            raise ValueError("storyboard produced no dialogue audio tasks")

        bgm_task = AudioTask.bgm(start_ms=0, end_ms=cursor_ms)
        return AudioPlan(
            tts_tasks=tuple(tts_tasks),
            bgm_task=bgm_task,
            subtitle_cues=tuple(cues),
        )
