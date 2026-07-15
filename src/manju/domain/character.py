"""角色一致性领域模型（Character Consistency Context）。

对应 §12 P1。AI 漫剧最常见的质量崩坏是"角色变脸"：同一角色在不同镜头里
长相、服装、声线发生漂移。本上下文把角色的视觉与声音身份固化为可锁定的领域资产：

- Character：角色聚合根，持有档案、视觉圣经、参考资产、服装与声纹。
- CharacterProfile：角色档案值对象（性格、外貌等设定）。
- CharacterVisualBible：视觉圣经值对象，固定角色的视觉锚点，是镜头生成的依据。
- CharacterReferenceAsset：参考图资产实体，必须引用一个已落库的 Artifact。
- Costume：服装值对象。
- VoiceProfile：声纹值对象。

核心不变量：
- 主角进入 shot_prompt 前必须拥有 CharacterVisualBible。
- 视觉身份一经锁定（lock_visual_identity），普通生成不得覆盖。
- CharacterReferenceAsset 必须引用 Artifact（artifact_id 不能为空）。

本模块只表达领域概念与不变量，不依赖任何框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4


class CharacterRole(StrEnum):
    """角色定位。"""

    PROTAGONIST = "protagonist"
    SUPPORTING = "supporting"
    EXTRA = "extra"


class VisualIdentityStatus(StrEnum):
    """角色视觉身份状态。"""

    DRAFT = "draft"
    LOCKED = "locked"


@dataclass(frozen=True)
class CharacterProfile:
    """角色档案值对象：承载性格与外貌设定。"""

    personality: str
    appearance: str
    age_range: str = ""
    background: str = ""

    def __post_init__(self) -> None:
        if not self.personality:
            raise ValueError("CharacterProfile.personality is required")
        if not self.appearance:
            raise ValueError("CharacterProfile.appearance is required")


@dataclass(frozen=True)
class CharacterVisualBible:
    """视觉圣经值对象：固定角色视觉锚点，作为镜头生成的统一依据。"""

    face_anchor: str
    hair: str
    body_type: str
    visual_keywords: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.face_anchor:
            raise ValueError("CharacterVisualBible.face_anchor is required")


@dataclass(frozen=True)
class Costume:
    """服装值对象。"""

    name: str
    description: str
    scene_scope: str = ""

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("Costume.name is required")


@dataclass(frozen=True)
class VoiceProfile:
    """声纹值对象：固定角色的音色与语速等声音身份。"""

    timbre: str
    speed: str = "normal"
    language: str = "zh"

    def __post_init__(self) -> None:
        if not self.timbre:
            raise ValueError("VoiceProfile.timbre is required")


@dataclass
class CharacterReferenceAsset:
    """角色参考图资产实体：必须引用一个已落库的 Artifact。"""

    id: str
    character_id: str
    artifact_id: str
    description: str = ""

    def __post_init__(self) -> None:
        if not self.artifact_id:
            raise ValueError("CharacterReferenceAsset must reference an Artifact")

    @classmethod
    def create(
        cls,
        character_id: str,
        artifact_id: str,
        description: str = "",
    ) -> "CharacterReferenceAsset":
        return cls(
            id=str(uuid4()),
            character_id=character_id,
            artifact_id=artifact_id,
            description=description,
        )


@dataclass
class Character:
    """角色聚合根：固化角色的视觉与声音身份，保证跨镜头一致性。"""

    id: str
    project_id: str
    name: str
    role: CharacterRole
    profile: CharacterProfile | None = None
    visual_bible: CharacterVisualBible | None = None
    voice_profile: VoiceProfile | None = None
    reference_assets: list[CharacterReferenceAsset] = field(default_factory=list)
    costumes: list[Costume] = field(default_factory=list)
    visual_identity_status: VisualIdentityStatus = VisualIdentityStatus.DRAFT

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("Character.name is required")

    @classmethod
    def create(
        cls,
        project_id: str,
        name: str,
        role: CharacterRole = CharacterRole.SUPPORTING,
    ) -> "Character":
        return cls(id=str(uuid4()), project_id=project_id, name=name, role=role)

    @property
    def is_protagonist(self) -> bool:
        return self.role == CharacterRole.PROTAGONIST

    @property
    def has_visual_bible(self) -> bool:
        return self.visual_bible is not None

    @property
    def is_visual_identity_locked(self) -> bool:
        return self.visual_identity_status == VisualIdentityStatus.LOCKED

    def set_profile(self, profile: CharacterProfile) -> None:
        self.profile = profile

    def set_visual_bible(self, visual_bible: CharacterVisualBible) -> None:
        """设定或更新视觉圣经；锁定后不得修改。"""
        self._ensure_not_locked()
        self.visual_bible = visual_bible

    def set_voice_profile(self, voice_profile: VoiceProfile) -> None:
        self.voice_profile = voice_profile

    def add_costume(self, costume: Costume) -> None:
        self.costumes.append(costume)

    def add_reference_asset(
        self,
        artifact_id: str,
        description: str = "",
    ) -> CharacterReferenceAsset:
        """新增参考图资产；锁定后不得新增，避免覆盖既定视觉身份。"""
        self._ensure_not_locked()
        asset = CharacterReferenceAsset.create(
            character_id=self.id, artifact_id=artifact_id, description=description
        )
        self.reference_assets.append(asset)
        return asset

    def lock_visual_identity(self) -> None:
        """锁定视觉身份：要求已有视觉圣经与至少一张参考图。

        锁定后视觉圣经与参考图不可再被普通生成覆盖。
        """
        if self.visual_bible is None:
            raise ValueError("Cannot lock visual identity without a CharacterVisualBible")
        if not self.reference_assets:
            raise ValueError("Cannot lock visual identity without a reference asset")
        self.visual_identity_status = VisualIdentityStatus.LOCKED

    def ensure_ready_for_shot_prompt(self) -> None:
        """进入 shot_prompt 的准入校验：主角必须有视觉圣经。"""
        if self.is_protagonist and not self.has_visual_bible:
            raise ValueError("Protagonist must have a CharacterVisualBible before shot_prompt")

    def _ensure_not_locked(self) -> None:
        if self.is_visual_identity_locked:
            raise ValueError("Locked visual identity cannot be modified by plain generation")
