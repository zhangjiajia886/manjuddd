"""声库领域模型（Voice Library Context）——A4。

把「可选音色」提升为一等领域资产，供角色配音时选择与推荐：

- VoiceSample：声库条目值对象，一个可选音色（供应商侧音色 ID + 画像标签）。
- VoiceLibrary：声库聚合根，持有一组可选音色，作用域可为全局或某项目。

音色推荐（按角色档案匹配声库）是应用层策略，见
``application/story/voice_recommender.py``；本模块只表达领域概念与不变量，
不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4


class VoiceGender(StrEnum):
    """音色性别取向。"""

    MALE = "male"
    FEMALE = "female"
    NEUTRAL = "neutral"


@dataclass(frozen=True)
class VoiceSample:
    """声库条目：一个可选音色。"""

    id: str
    provider: str          # TTS 供应商
    voice_id: str          # 供应商侧音色 ID
    name: str
    gender: VoiceGender
    age_range: str = ""
    style_tags: tuple[str, ...] = ()   # 温柔/沉稳/少年感…
    language: str = "zh"

    def __post_init__(self) -> None:
        if not self.provider:
            raise ValueError("VoiceSample.provider is required")
        if not self.voice_id:
            raise ValueError("VoiceSample.voice_id is required")
        if not self.name:
            raise ValueError("VoiceSample.name is required")

    @classmethod
    def create(
        cls,
        provider: str,
        voice_id: str,
        name: str,
        gender: VoiceGender,
        age_range: str = "",
        style_tags: tuple[str, ...] = (),
        language: str = "zh",
    ) -> "VoiceSample":
        return cls(
            id=str(uuid4()),
            provider=provider,
            voice_id=voice_id,
            name=name,
            gender=gender,
            age_range=age_range,
            style_tags=tuple(style_tags),
            language=language,
        )


@dataclass
class VoiceLibrary:
    """声库聚合根：持有一组可选音色，作用域为全局或某项目。"""

    id: str
    scope: str  # "global" | project_id
    samples: list[VoiceSample] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.scope:
            raise ValueError("VoiceLibrary.scope is required")

    @classmethod
    def create(cls, scope: str) -> "VoiceLibrary":
        return cls(id=str(uuid4()), scope=scope)

    def add_sample(self, sample: VoiceSample) -> None:
        """加入一个音色；同一 provider+voice_id 已存则拒绝重复。"""
        if any(
            s.provider == sample.provider and s.voice_id == sample.voice_id
            for s in self.samples
        ):
            raise ValueError(
                f"voice {sample.provider}/{sample.voice_id} already in library"
            )
        self.samples.append(sample)

    def remove_sample(self, sample_id: str) -> None:
        self.samples = [s for s in self.samples if s.id != sample_id]

    def get_sample(self, sample_id: str) -> VoiceSample | None:
        return next((s for s in self.samples if s.id == sample_id), None)
