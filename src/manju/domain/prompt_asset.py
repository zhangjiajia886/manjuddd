"""PromptAsset 聚合：把「每一条具体提示词」提升为一等领域实体。

对应 `0714学完漫剧后的首次设计.md` 第二节层2。PromptAsset 是由某个
PromptTemplate 版本渲染、绑定到具体角色/场景/镜头的可管理实体：

- 可独立版本化：每次改写 version+1，不覆盖旧记录（历史可回溯）。
- 可评分：挂 PromptScore，承载 prompt 大师的评估结果。
- 可锁定：锁定后不被自动流程覆盖，与 Shot.lock / 角色视觉锁定治理一致。

本模块只表达领域概念与不变量，不依赖框架、ORM 或模型 SDK。

`PromptKind` 定义在本模块并被 `prompt_template.py` 复用（单向依赖，无循环）。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class PromptKind(StrEnum):
    """提示词种类：贯穿模板与实例，决定扩写风格与目标对象。"""

    CHARACTER = "character"            # 角色立绘 prompt
    CHARACTER_SHEET = "character_sheet"  # 角色三视图 prompt
    SCENE = "scene"                    # 场景图 prompt
    STORYBOARD = "storyboard"          # 分镜脚本 prompt
    VIDEO = "video"                    # 镜头视频 prompt


class PromptAssetStatus(StrEnum):
    """prompt 实体状态。"""

    DRAFT = "draft"
    REVIEWED = "reviewed"
    LOCKED = "locked"


@dataclass(frozen=True)
class PromptTargetRef:
    """绑定目标值对象：这条 prompt 属于哪个角色/场景/镜头/集。"""

    kind: PromptKind
    target_id: str

    def __post_init__(self) -> None:
        if not self.target_id:
            raise ValueError("PromptTargetRef.target_id is required")


@dataclass(frozen=True)
class PromptTemplateRef:
    """模板血缘值对象：溯源自哪个模板哪个版本。"""

    template_id: str
    version: int

    def __post_init__(self) -> None:
        if not self.template_id:
            raise ValueError("PromptTemplateRef.template_id is required")
        if self.version < 1:
            raise ValueError("PromptTemplateRef.version must be >= 1")


@dataclass(frozen=True)
class PromptScore:
    """prompt 大师评分值对象：总分 + 各维度分 + 改进建议。"""

    total: int
    dimensions: dict[str, int] = field(default_factory=dict)
    advice: str = ""

    def __post_init__(self) -> None:
        if not 0 <= self.total <= 100:
            raise ValueError("PromptScore.total must be within [0, 100]")


@dataclass
class PromptAsset:
    """提示词实体聚合根：一条由模板渲染、绑定到具体对象的可管理 prompt。

    改写不覆盖旧记录——``revise`` 返回一个 version+1 的新实体，调用方
    负责把新旧版本一并持久化，实现「历史可回溯」（决策3）。
    """

    id: str
    project_id: str
    logical_id: str  # 逻辑实体身份：同一 prompt 的多版本共享，用于聚合版本历史
    kind: PromptKind
    target_ref: PromptTargetRef
    template_ref: PromptTemplateRef
    rendered_text: str
    filled_values: dict[str, str] = field(default_factory=dict)
    negative_text: str = ""
    style_tags: tuple[str, ...] = ()
    score: PromptScore | None = None
    status: PromptAssetStatus = PromptAssetStatus.DRAFT
    version: int = 1
    edited_by_human: bool = False
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.rendered_text:
            raise ValueError("PromptAsset.rendered_text is required")
        if self.version < 1:
            raise ValueError("PromptAsset.version must be >= 1")
        if self.target_ref.kind != self.kind:
            raise ValueError("PromptAsset.kind must match target_ref.kind")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create_from_template(
        cls,
        project_id: str,
        target_ref: PromptTargetRef,
        template_ref: PromptTemplateRef,
        rendered_text: str,
        filled_values: dict[str, str] | None = None,
        negative_text: str = "",
        style_tags: tuple[str, ...] = (),
    ) -> "PromptAsset":
        """工厂：由模板渲染产出首个版本（version=1）。kind 取自 target_ref。"""
        return cls(
            id=str(uuid4()),
            project_id=project_id,
            logical_id=str(uuid4()),
            kind=target_ref.kind,
            target_ref=target_ref,
            template_ref=template_ref,
            rendered_text=rendered_text,
            filled_values=dict(filled_values or {}),
            negative_text=negative_text,
            style_tags=style_tags,
        )

    @property
    def is_locked(self) -> bool:
        return self.status == PromptAssetStatus.LOCKED

    def revise(
        self,
        rendered_text: str | None = None,
        negative_text: str | None = None,
        filled_values: dict[str, str] | None = None,
        style_tags: tuple[str, ...] | None = None,
        by_human: bool = True,
    ) -> "PromptAsset":
        """产出改写后的新版本（version+1），不修改当前实体（不覆盖旧记录）。

        锁定态不可改写。新版本沿用同一 ``logical_id``，携带新的物理 ``id``。
        评分不随改写延续——新版本需重新评分。
        """
        self._ensure_not_locked()
        new_text = rendered_text if rendered_text is not None else self.rendered_text
        if not new_text:
            raise ValueError("revised rendered_text cannot be empty")
        return PromptAsset(
            id=str(uuid4()),
            project_id=self.project_id,
            logical_id=self.logical_id,
            kind=self.kind,
            target_ref=self.target_ref,
            template_ref=self.template_ref,
            rendered_text=new_text,
            filled_values=(
                dict(filled_values) if filled_values is not None else dict(self.filled_values)
            ),
            negative_text=(
                negative_text if negative_text is not None else self.negative_text
            ),
            style_tags=style_tags if style_tags is not None else self.style_tags,
            score=None,
            status=PromptAssetStatus.DRAFT,
            version=self.version + 1,
            edited_by_human=by_human,
        )

    def rerender_from_template(
        self,
        template_ref: PromptTemplateRef,
        rendered_text: str,
        filled_values: dict[str, str] | None = None,
    ) -> "PromptAsset":
        """用（通常是新版）模板重渲染，产出新版本，更新 template_ref 血缘。"""
        self._ensure_not_locked()
        if not rendered_text:
            raise ValueError("rerendered rendered_text cannot be empty")
        return PromptAsset(
            id=str(uuid4()),
            project_id=self.project_id,
            logical_id=self.logical_id,
            kind=self.kind,
            target_ref=self.target_ref,
            template_ref=template_ref,
            rendered_text=rendered_text,
            filled_values=(
                dict(filled_values) if filled_values is not None else dict(self.filled_values)
            ),
            negative_text=self.negative_text,
            style_tags=self.style_tags,
            score=None,
            status=PromptAssetStatus.DRAFT,
            version=self.version + 1,
            edited_by_human=False,
        )

    def attach_score(self, score: PromptScore) -> None:
        """挂 prompt 大师评分。评分不改变版本，只是对当前版本的评估附注。"""
        self.score = score

    def mark_reviewed(self) -> None:
        if self.status == PromptAssetStatus.LOCKED:
            raise ValueError("Locked PromptAsset cannot be marked reviewed")
        self.status = PromptAssetStatus.REVIEWED

    def lock(self) -> None:
        self.status = PromptAssetStatus.LOCKED

    def unlock(self) -> None:
        if self.status == PromptAssetStatus.LOCKED:
            self.status = PromptAssetStatus.DRAFT

    def _ensure_not_locked(self) -> None:
        if self.is_locked:
            raise ValueError("Locked PromptAsset cannot be modified")
