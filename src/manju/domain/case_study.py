"""CaseStudy 成功案例库领域模型。

与 image_knowledge.FailureCaseImage（失败图复盘）正反对应：CaseStudy 沉淀优秀
成片/分镜/工作流产出及其亮点，供后续创作学习与复用。聚合根持有 CaseHighlight
值对象子项，按路径 Y 随聚合整存。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class CaseStudyCategory(StrEnum):
    """案例分类：标识沉淀的优秀产出属于哪一创作环节。"""

    STORYBOARD = "storyboard"
    IMAGE = "image"
    VIDEO = "video"
    FULL_EPISODE = "full_episode"
    WORKFLOW = "workflow"


@dataclass(frozen=True)
class CaseHighlight:
    """案例亮点值对象：记录某一可借鉴维度及其说明。"""

    aspect: str
    note: str = ""

    def __post_init__(self) -> None:
        if not self.aspect or not self.aspect.strip():
            raise ValueError("CaseHighlight.aspect is required")


@dataclass
class CaseStudy:
    """成功案例聚合根：沉淀优秀产出供学习复用，维护亮点与评分。"""

    id: str
    title: str
    category: CaseStudyCategory
    summary: str = ""
    project_id: str | None = None
    episode_id: str | None = None
    workflow_run_id: str | None = None
    rating: int = 0
    highlights: list[CaseHighlight] = field(default_factory=list)
    tags: tuple[str, ...] = ()
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("CaseStudy.title is required")
        if not 0 <= self.rating <= 5:
            raise ValueError("CaseStudy.rating must be within 0..5")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        title: str,
        category: CaseStudyCategory,
        summary: str = "",
        project_id: str | None = None,
        episode_id: str | None = None,
        workflow_run_id: str | None = None,
        rating: int = 0,
        tags: tuple[str, ...] = (),
    ) -> "CaseStudy":
        return cls(
            id=str(uuid4()),
            title=title,
            category=category,
            summary=summary,
            project_id=project_id,
            episode_id=episode_id,
            workflow_run_id=workflow_run_id,
            rating=rating,
            tags=tags,
        )

    def add_highlight(self, aspect: str, note: str = "") -> CaseHighlight:
        """新增一条可借鉴亮点。"""
        highlight = CaseHighlight(aspect=aspect, note=note)
        self.highlights.append(highlight)
        return highlight

    def update_rating(self, rating: int) -> None:
        """更新案例评分（0..5），用于检索时按优秀程度排序。"""
        if not 0 <= rating <= 5:
            raise ValueError("CaseStudy.rating must be within 0..5")
        self.rating = rating
