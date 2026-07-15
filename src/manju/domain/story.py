"""编剧策划上下文（Story Planning Context）领域模型。

承载从创意意图到剧本节拍的文本链路核心对象：
- CreativeIntent：意图识别结果，分析题材、卖点、目标受众。
- DramaticStructure：戏剧结构拆解，包含若干 StructureBeat。
- EpisodeScript：单集剧本，包含台词、Beat 与情绪曲线。

本模块只表达领域概念与不变量，不依赖任何框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4


class ScriptStatus(StrEnum):
    """剧本状态。"""

    DRAFT = "draft"
    REVIEWED = "reviewed"
    LOCKED = "locked"


@dataclass(frozen=True)
class CreativeIntent:
    """创意意图值对象：意图识别阶段的结构化产物。"""

    genre: str
    selling_points: tuple[str, ...]
    target_audience: str
    tone: str
    platform: str

    def __post_init__(self) -> None:
        if not self.genre:
            raise ValueError("CreativeIntent.genre is required")
        if not self.selling_points:
            raise ValueError("CreativeIntent must have at least one selling point")


@dataclass(frozen=True)
class StructureBeat:
    """戏剧结构中的单个节拍。"""

    index: int
    name: str
    purpose: str
    emotion: str


@dataclass(frozen=True)
class DramaticStructure:
    """戏剧结构值对象：结构拆解阶段产物。

    beats 必须按 index 连续且唯一，确保节奏可追溯。
    """

    beats: tuple[StructureBeat, ...]
    hook: str

    def __post_init__(self) -> None:
        if not self.beats:
            raise ValueError("DramaticStructure must have at least one beat")
        indexes = [beat.index for beat in self.beats]
        if indexes != list(range(1, len(indexes) + 1)):
            raise ValueError("StructureBeat index must be continuous and start from 1")


@dataclass(frozen=True)
class DialogueLine:
    """单条台词。"""

    character: str
    text: str
    emotion: str = ""


@dataclass
class Beat:
    """剧本节拍实体：承载一段剧情的台词与情绪推进。"""

    id: str
    index: int
    summary: str
    emotion_in: str
    emotion_out: str
    dialogue_lines: list[DialogueLine] = field(default_factory=list)

    def add_dialogue(self, character: str, text: str, emotion: str = "") -> DialogueLine:
        line = DialogueLine(character=character, text=text, emotion=emotion)
        self.dialogue_lines.append(line)
        return line


@dataclass
class EpisodeScript:
    """单集剧本实体：编剧链路的核心产物。

    剧本归属于一个 Episode，包含若干 Beat。Beat index 必须连续且唯一。
    剧本锁定后不允许继续追加节拍。
    """

    id: str
    episode_id: str
    creative_intent: CreativeIntent
    structure: DramaticStructure
    beats: list[Beat] = field(default_factory=list)
    status: ScriptStatus = ScriptStatus.DRAFT

    @classmethod
    def create(
        cls,
        episode_id: str,
        creative_intent: CreativeIntent,
        structure: DramaticStructure,
    ) -> "EpisodeScript":
        return cls(
            id=str(uuid4()),
            episode_id=episode_id,
            creative_intent=creative_intent,
            structure=structure,
        )

    def add_beat(
        self,
        summary: str,
        emotion_in: str,
        emotion_out: str,
    ) -> Beat:
        if self.status == ScriptStatus.LOCKED:
            raise ValueError("Locked script cannot add beat")
        beat = Beat(
            id=str(uuid4()),
            index=len(self.beats) + 1,
            summary=summary,
            emotion_in=emotion_in,
            emotion_out=emotion_out,
        )
        self.beats.append(beat)
        return beat

    def lock(self) -> None:
        if not self.beats:
            raise ValueError("Cannot lock script without beats")
        self.status = ScriptStatus.LOCKED
