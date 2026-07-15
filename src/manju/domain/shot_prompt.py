"""镜头提示词领域模型（ShotPrompt）。

对应 §13.1 P1。ShotPrompt 是把"分镜导演意图 + 角色一致性资产 + 连续性承接"
组装为可送入图像模型的结构化生成上下文的值对象。它是角色一致性与连续性治理
落到单镜头生成的汇聚点：

- 引用 CharacterVisualBible：锁定角色视觉锚点，避免变脸。
- 引用 CharacterReferenceAsset：携带参考图 artifact，供 reference-image 生成。
- 引用 Costume：固定服装，避免服装漂移。
- 引用 ContinuityContext：承接上一镜头的动作/情绪/光线，避免跳变。

不变量：
- 主角镜头必须绑定 CharacterVisualBible（无视觉圣经不得生成主角镜头）。
- 参考图引用必须来自角色已登记的 CharacterReferenceAsset。

本模块只表达领域概念与不变量，不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field

from manju.domain.character import (
    Character,
    CharacterReferenceAsset,
    CharacterVisualBible,
    Costume,
)
from manju.domain.continuity import ContinuityContext


@dataclass(frozen=True)
class ShotPrompt:
    """镜头提示词值对象：单镜头图像生成的结构化上下文。"""

    shot_id: str
    base_prompt: str
    visual_bible: CharacterVisualBible | None = None
    reference_asset_ids: tuple[str, ...] = ()
    costumes: tuple[Costume, ...] = ()
    continuity: ContinuityContext | None = None
    extra_keywords: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.shot_id:
            raise ValueError("ShotPrompt.shot_id is required")
        if not self.base_prompt:
            raise ValueError("ShotPrompt.base_prompt is required")

    @property
    def has_reference(self) -> bool:
        return bool(self.reference_asset_ids)

    def render_keywords(self) -> tuple[str, ...]:
        """汇聚送入模型的关键词序列：视觉锚点 + 服装 + 承接 + 额外关键词。"""
        keywords: list[str] = [self.base_prompt]
        if self.visual_bible is not None:
            keywords.append(self.visual_bible.face_anchor)
            keywords.append(self.visual_bible.hair)
            keywords.append(self.visual_bible.body_type)
            keywords.extend(self.visual_bible.visual_keywords)
        for costume in self.costumes:
            keywords.append(costume.name)
        if self.continuity is not None and not self.continuity.is_empty:
            if self.continuity.carried_action:
                keywords.append(self.continuity.carried_action)
            if self.continuity.lighting:
                keywords.append(self.continuity.lighting)
        keywords.extend(self.extra_keywords)
        return tuple(k for k in keywords if k)


class ShotPromptBuilder:
    """镜头提示词装配服务：依据角色资产与连续性上下文构建 ShotPrompt。

    强制角色一致性准入：主角必须已有视觉圣经；参考图只能取自角色登记的资产。
    """

    def build(
        self,
        shot_id: str,
        base_prompt: str,
        character: Character,
        reference_assets: tuple[CharacterReferenceAsset, ...] = (),
        costumes: tuple[Costume, ...] = (),
        continuity: ContinuityContext | None = None,
        extra_keywords: tuple[str, ...] = (),
    ) -> ShotPrompt:
        character.ensure_ready_for_shot_prompt()
        self._ensure_references_owned(character, reference_assets)
        return ShotPrompt(
            shot_id=shot_id,
            base_prompt=base_prompt,
            visual_bible=character.visual_bible,
            reference_asset_ids=tuple(asset.id for asset in reference_assets),
            costumes=costumes,
            continuity=continuity,
            extra_keywords=extra_keywords,
        )

    @staticmethod
    def _ensure_references_owned(
        character: Character,
        reference_assets: tuple[CharacterReferenceAsset, ...],
    ) -> None:
        owned = {asset.id for asset in character.reference_assets}
        for asset in reference_assets:
            if asset.id not in owned:
                raise ValueError("ShotPrompt reference must be a registered CharacterReferenceAsset")
