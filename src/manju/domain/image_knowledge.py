"""图片知识库（Image Knowledge Context）领域模型。

承载 RAG 图片知识库的核心领域概念，与文本 KnowledgeSource 同构但面向图像：
- ImageAsset：图片知识资产聚合根（一张入库图片），持有 OCR 文本、标签与向量引用。
- ImageTag：图片标签值对象，用于以图搜图的标签过滤。
- ImageEmbedding：图像向量引用对象，指向外部向量索引中的记录，不持有原始向量。
- FailureCaseImage：失败图复盘实体，沉淀「生成失败 / 被否的图」及其原因，供反面检索规避。

复用文本知识库的 ReviewStatus 审核态：图片同样需审定后方可进入生产检索。
本模块只表达领域概念与不变量，不依赖任何框架、ORM 或向量库 SDK。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from manju.domain.knowledge import ReviewStatus


class ImageType(StrEnum):
    """图片资产类型。"""

    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"


@dataclass(frozen=True)
class ImageTag:
    """图片标签值对象：用于以图搜图过滤的归一化标签。"""

    name: str

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("ImageTag.name is required")
        object.__setattr__(self, "name", self.name.strip().lower())


@dataclass(frozen=True)
class ImageEmbedding:
    """图像向量引用对象：指向外部向量索引中的一条记录，不持有原始向量。"""

    vector_id: str
    model: str
    dim: int

    def __post_init__(self) -> None:
        if not self.vector_id:
            raise ValueError("ImageEmbedding.vector_id is required")
        if self.dim <= 0:
            raise ValueError("ImageEmbedding.dim must be positive")


@dataclass
class ImageAsset:
    """图片知识资产聚合根：一张可 OCR、可打标、可审核、可检索的图片。"""

    id: str
    title: str
    image_type: ImageType
    uri: str
    status: ReviewStatus = ReviewStatus.DRAFT
    ocr_text: str = ""
    tags: tuple[ImageTag, ...] = ()
    embedding: ImageEmbedding | None = None
    width: int | None = None
    height: int | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("ImageAsset.title is required")
        if not self.uri:
            raise ValueError("ImageAsset.uri is required")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        title: str,
        image_type: ImageType,
        uri: str,
        tags: tuple[ImageTag, ...] = (),
        width: int | None = None,
        height: int | None = None,
    ) -> "ImageAsset":
        return cls(
            id=str(uuid4()),
            title=title,
            image_type=image_type,
            uri=uri,
            tags=tags,
            width=width,
            height=height,
        )

    def set_ocr_text(self, text: str) -> None:
        """写入 OCR 识别文本；仅草稿态可修改，避免与审核态不一致。"""
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft image asset can set ocr text")
        self.ocr_text = text

    def add_tags(self, tags: tuple[ImageTag, ...]) -> None:
        """追加标签（去重）；仅草稿态可修改。"""
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft image asset can add tags")
        merged = list(self.tags)
        for tag in tags:
            if tag not in merged:
                merged.append(tag)
        self.tags = tuple(merged)

    def attach_embedding(self, embedding: ImageEmbedding) -> None:
        """绑定图像向量引用，使该图可参与以图搜图。仅草稿态可绑定。"""
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft image asset can attach embedding")
        self.embedding = embedding

    def submit_for_review(self) -> None:
        """提交人工审核：要求已具备向量引用，否则无法被检索。"""
        if self.embedding is None:
            raise ValueError("Cannot submit image asset without embedding")
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft image asset can be submitted")
        self.status = ReviewStatus.UNDER_REVIEW

    def approve(self) -> None:
        """审核通过：仅审核中的资产可被通过。"""
        if self.status != ReviewStatus.UNDER_REVIEW:
            raise ValueError("Only under-review image asset can be approved")
        self.status = ReviewStatus.APPROVED

    def reject(self) -> None:
        """审核驳回：仅审核中的资产可被驳回，驳回后退回草稿可再编辑。"""
        if self.status != ReviewStatus.UNDER_REVIEW:
            raise ValueError("Only under-review image asset can be rejected")
        self.status = ReviewStatus.REJECTED

    @property
    def is_approved(self) -> bool:
        return self.status == ReviewStatus.APPROVED

    def tag_names(self) -> set[str]:
        return {tag.name for tag in self.tags}

    def matches_tags(self, required: set[str]) -> bool:
        """是否包含全部所需标签；required 为空表示不限标签。"""
        return required.issubset(self.tag_names())


@dataclass(frozen=True)
class ImageCitation:
    """图片检索命中值对象：以图搜图的可溯源引用，供参考图注入。"""

    asset_id: str
    uri: str
    title: str
    score: float

    @classmethod
    def from_asset(cls, asset: ImageAsset, score: float) -> "ImageCitation":
        return cls(asset_id=asset.id, uri=asset.uri, title=asset.title, score=score)


@dataclass
class FailureCaseImage:
    """失败图复盘实体：沉淀生成失败或被否的图及原因，供反面规避。"""

    id: str
    asset_id: str
    reason: str
    stage_run_id: str | None = None
    shot_id: str | None = None
    tags: tuple[ImageTag, ...] = ()
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.asset_id:
            raise ValueError("FailureCaseImage.asset_id is required")
        if not self.reason or not self.reason.strip():
            raise ValueError("FailureCaseImage.reason is required")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def record(
        cls,
        asset_id: str,
        reason: str,
        stage_run_id: str | None = None,
        shot_id: str | None = None,
        tags: tuple[ImageTag, ...] = (),
    ) -> "FailureCaseImage":
        return cls(
            id=str(uuid4()),
            asset_id=asset_id,
            reason=reason,
            stage_run_id=stage_run_id,
            shot_id=shot_id,
            tags=tags,
        )
