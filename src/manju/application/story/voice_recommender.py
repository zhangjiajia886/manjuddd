"""VoiceRecommender——按角色档案匹配声库，产出候选音色排序（A4）。

对应 `0714需求设计.md` 4.（音色）。智能音色推荐是应用层策略：读入角色档案与定位，
对声库中每个音色打分并按分数降序返回 top_k 候选。人工可在推荐结果上覆盖选择。

打分维度（加权求和，归一到 [0, 1]）：
- 性别一致性：角色推断性别与音色 gender 匹配。
- 年龄段：角色 age_range 与音色 age_range 契合。
- 性格→风格标签：角色 personality 文本与音色 style_tags 的语义（关键词）匹配度。
- 角色定位权重：主角更看重风格贴合度，配角/群演容差更大。

不做臆造：缺失维度按中性分处理，绝不无中生有地强行匹配。
"""
from dataclasses import dataclass

from manju.domain.character import CharacterProfile, CharacterRole
from manju.domain.voice import VoiceGender, VoiceLibrary, VoiceSample

# 各维度权重（主角）；配角/群演对风格贴合的权重下调，容差更大。
_WEIGHTS_BY_ROLE = {
    CharacterRole.PROTAGONIST: {"gender": 0.35, "age": 0.2, "style": 0.45},
    CharacterRole.SUPPORTING: {"gender": 0.4, "age": 0.25, "style": 0.35},
    CharacterRole.EXTRA: {"gender": 0.5, "age": 0.3, "style": 0.2},
}

# 性别关键词 → VoiceGender，用于从档案文本粗粒度推断角色性别。
_FEMALE_HINTS = ("女", "少女", "女性", "母", "姐", "妹", "娘", "female", "woman", "girl")
_MALE_HINTS = ("男", "少年", "男性", "父", "哥", "弟", "male", "man", "boy")

# 年龄段关键词归一：把中英文年龄描述映射到可比较的档位。
_AGE_BUCKETS = {
    "child": ("child", "kid", "儿童", "小孩", "幼"),
    "teen": ("teen", "少年", "少女", "青少年", "青春"),
    "youth": ("youth", "young", "青年", "年轻"),
    "adult": ("adult", "中年", "成年", "成熟"),
    "elder": ("elder", "old", "老年", "年长", "老"),
}


@dataclass(frozen=True)
class VoiceRecommendation:
    """一条推荐：音色 + 综合匹配分 + 各维度分（便于前端解释）。"""

    sample: VoiceSample
    score: float
    dimensions: dict[str, float]


class VoiceRecommender:
    """智能音色推荐：按角色档案匹配声库，产出候选排序。人工可覆盖。"""

    def recommend(
        self,
        profile: CharacterProfile,
        role: CharacterRole,
        library: VoiceLibrary,
        top_k: int = 3,
    ) -> list[VoiceRecommendation]:
        """返回按综合匹配分降序的 top_k 候选音色。声库为空时返回空列表。"""
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        weights = _WEIGHTS_BY_ROLE.get(role, _WEIGHTS_BY_ROLE[CharacterRole.SUPPORTING])
        inferred_gender = self._infer_gender(profile)
        profile_age = self._age_bucket(profile.age_range)

        scored: list[VoiceRecommendation] = []
        for sample in library.samples:
            dims = {
                "gender": self._gender_score(inferred_gender, sample.gender),
                "age": self._age_score(profile_age, sample.age_range),
                "style": self._style_score(profile, sample.style_tags),
            }
            total = sum(weights[k] * dims[k] for k in weights)
            scored.append(
                VoiceRecommendation(sample=sample, score=total, dimensions=dims)
            )
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]

    def _infer_gender(self, profile: CharacterProfile) -> VoiceGender | None:
        """从档案文本粗粒度推断角色性别；无明确线索返回 None（中性处理）。"""
        text = f"{profile.appearance} {profile.personality} {profile.background}"
        has_female = any(hint in text for hint in _FEMALE_HINTS)
        has_male = any(hint in text for hint in _MALE_HINTS)
        if has_female and not has_male:
            return VoiceGender.FEMALE
        if has_male and not has_female:
            return VoiceGender.MALE
        return None

    def _gender_score(
        self, inferred: VoiceGender | None, sample_gender: VoiceGender
    ) -> float:
        """性别一致：完全匹配 1.0；中性音色或无法推断给 0.6 中性分；相悖 0.0。"""
        if inferred is None or sample_gender == VoiceGender.NEUTRAL:
            return 0.6
        return 1.0 if inferred == sample_gender else 0.0

    def _age_bucket(self, age_range: str) -> str | None:
        """把年龄段文本归一到档位；空或无法识别返回 None。"""
        if not age_range:
            return None
        lowered = age_range.lower()
        for bucket, hints in _AGE_BUCKETS.items():
            if any(hint in lowered for hint in hints):
                return bucket
        return None

    def _age_score(self, profile_age: str | None, sample_age_range: str) -> float:
        """年龄段契合：同档 1.0；任一缺失给 0.6 中性分；不同档 0.3。"""
        sample_age = self._age_bucket(sample_age_range)
        if profile_age is None or sample_age is None:
            return 0.6
        return 1.0 if profile_age == sample_age else 0.3

    def _style_score(
        self, profile: CharacterProfile, style_tags: tuple[str, ...]
    ) -> float:
        """性格→风格标签匹配：命中的标签占比，无标签给中性分。

        命中判定为「标签作为子串出现在性格/背景文本」——标签是精炼的画像词
        （温柔/沉稳/少年感…），子串匹配足以表达贴合度，不做易误命中的字符级散射。
        """
        if not style_tags:
            return 0.5
        text = f"{profile.personality} {profile.background}"
        hits = sum(1 for tag in style_tags if tag and tag in text)
        return hits / len(style_tags)
