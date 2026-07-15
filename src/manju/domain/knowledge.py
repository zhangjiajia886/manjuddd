"""知识库上下文（Knowledge Context）领域模型。

承载 RAG 文本知识库的核心领域概念：
- KnowledgeSource：知识来源聚合根（一篇文档），持有若干 KnowledgeChunk。
- KnowledgeChunk：语义切块实体，是检索与引用的最小单元。
- KnowledgeTag：标签值对象，用于检索过滤。
- KnowledgeEmbedding：向量引用对象，指向外部向量索引中的记录。
- KnowledgePolicy：知识检索策略，绑定 Stage，固定检索范围（标签 / 审核态 / top_k）。
- KnowledgeCitation：检索命中的引用值对象，供 Agent 输出溯源。
- KnowledgeUsage：一次检索使用记录实体，记录哪个 StageRun 用了哪些 Chunk。
- KnowledgeReview：人工审核记录。

本模块只表达领域概念与不变量，不依赖任何框架、ORM 或向量库 SDK。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class DocumentType(StrEnum):
    """知识文档类型。"""

    PDF = "pdf"
    WORD = "word"
    MARKDOWN = "markdown"
    TXT = "txt"


class ReviewStatus(StrEnum):
    """知识来源的人工审核状态。"""

    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True)
class KnowledgeTag:
    """知识标签值对象：用于检索过滤的归一化标签。"""

    name: str

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("KnowledgeTag.name is required")
        object.__setattr__(self, "name", self.name.strip().lower())


@dataclass(frozen=True)
class KnowledgeEmbedding:
    """向量引用对象：指向外部向量索引中的一条记录，不持有原始向量。"""

    vector_id: str
    model: str
    dim: int

    def __post_init__(self) -> None:
        if not self.vector_id:
            raise ValueError("KnowledgeEmbedding.vector_id is required")
        if self.dim <= 0:
            raise ValueError("KnowledgeEmbedding.dim must be positive")


@dataclass
class KnowledgeChunk:
    """语义切块实体：检索与引用的最小单元。"""

    id: str
    source_id: str
    index: int
    text: str
    tags: tuple[KnowledgeTag, ...] = ()
    embedding: KnowledgeEmbedding | None = None

    def __post_init__(self) -> None:
        if not self.text or not self.text.strip():
            raise ValueError("KnowledgeChunk.text is required")
        if self.index < 0:
            raise ValueError("KnowledgeChunk.index must be non-negative")

    def attach_embedding(self, embedding: KnowledgeEmbedding) -> None:
        """绑定向量引用，使该块可参与向量检索。"""
        self.embedding = embedding

    def tag_names(self) -> set[str]:
        return {tag.name for tag in self.tags}

    def matches_tags(self, required: set[str]) -> bool:
        """是否包含全部所需标签；required 为空表示不限标签。"""
        return required.issubset(self.tag_names())


@dataclass
class KnowledgeSource:
    """知识来源聚合根：一篇被切块、可审核、可检索的文档。"""

    id: str
    title: str
    doc_type: DocumentType
    status: ReviewStatus = ReviewStatus.DRAFT
    tags: tuple[KnowledgeTag, ...] = ()
    chunks: list[KnowledgeChunk] = field(default_factory=list)
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("KnowledgeSource.title is required")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        title: str,
        doc_type: DocumentType,
        tags: tuple[KnowledgeTag, ...] = (),
    ) -> "KnowledgeSource":
        return cls(id=str(uuid4()), title=title, doc_type=doc_type, tags=tags)

    def add_chunk(
        self,
        text: str,
        tags: tuple[KnowledgeTag, ...] = (),
        embedding: KnowledgeEmbedding | None = None,
    ) -> KnowledgeChunk:
        """追加一个切块。切块 index 在来源内连续递增。

        来源进入审核或已审定后不允许再切块，避免内容与审核态不一致。
        """
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft knowledge source can add chunks")
        chunk = KnowledgeChunk(
            id=str(uuid4()),
            source_id=self.id,
            index=len(self.chunks),
            text=text,
            tags=tags or self.tags,
            embedding=embedding,
        )
        self.chunks.append(chunk)
        return chunk

    def submit_for_review(self) -> None:
        """提交人工审核：要求至少有一个切块。"""
        if not self.chunks:
            raise ValueError("Cannot submit knowledge source without chunks")
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft knowledge source can be submitted")
        self.status = ReviewStatus.UNDER_REVIEW

    def approve(self) -> None:
        """审核通过：仅审核中的来源可被通过。"""
        if self.status != ReviewStatus.UNDER_REVIEW:
            raise ValueError("Only under-review knowledge source can be approved")
        self.status = ReviewStatus.APPROVED

    def reject(self) -> None:
        """审核驳回：仅审核中的来源可被驳回，驳回后退回草稿可再编辑。"""
        if self.status != ReviewStatus.UNDER_REVIEW:
            raise ValueError("Only under-review knowledge source can be rejected")
        self.status = ReviewStatus.REJECTED

    @property
    def is_approved(self) -> bool:
        return self.status == ReviewStatus.APPROVED


@dataclass
class KnowledgeReview:
    """人工审核记录实体：记录审阅人对某来源的处置。"""

    id: str
    source_id: str
    reviewer_id: str
    decision: ReviewStatus
    comment: str = ""

    def __post_init__(self) -> None:
        if self.decision not in {ReviewStatus.APPROVED, ReviewStatus.REJECTED}:
            raise ValueError("KnowledgeReview.decision must be approved or rejected")

    @classmethod
    def record(
        cls,
        source_id: str,
        reviewer_id: str,
        decision: ReviewStatus,
        comment: str = "",
    ) -> "KnowledgeReview":
        return cls(
            id=str(uuid4()),
            source_id=source_id,
            reviewer_id=reviewer_id,
            decision=decision,
            comment=comment,
        )


@dataclass(frozen=True)
class KnowledgePolicy:
    """知识检索策略：绑定某个 Stage，固定该阶段的知识检索范围。

    Agent 不能自由检索，必须经由绑定到 Stage 的 KnowledgePolicy 约束：
    - allowed_tags：检索仅限带这些标签的块（空表示不限）。
    - approved_only：是否只检索审核通过的来源（默认仅审定知识）。
    - top_k：单次检索返回的最大命中数。
    """

    id: str
    stage_name: str
    allowed_tags: tuple[KnowledgeTag, ...] = ()
    approved_only: bool = True
    top_k: int = 5

    def __post_init__(self) -> None:
        if not self.stage_name:
            raise ValueError("KnowledgePolicy.stage_name is required")
        if self.top_k <= 0:
            raise ValueError("KnowledgePolicy.top_k must be positive")

    @classmethod
    def create(
        cls,
        stage_name: str,
        allowed_tags: tuple[KnowledgeTag, ...] = (),
        approved_only: bool = True,
        top_k: int = 5,
    ) -> "KnowledgePolicy":
        return cls(
            id=str(uuid4()),
            stage_name=stage_name,
            allowed_tags=allowed_tags,
            approved_only=approved_only,
            top_k=top_k,
        )

    def required_tag_names(self) -> set[str]:
        return {tag.name for tag in self.allowed_tags}


@dataclass(frozen=True)
class KnowledgeCitation:
    """知识引用值对象：检索命中的可溯源引用，供 Agent 输出。"""

    source_id: str
    chunk_id: str
    snippet: str
    score: float

    @classmethod
    def from_chunk(cls, chunk: KnowledgeChunk, score: float) -> "KnowledgeCitation":
        return cls(
            source_id=chunk.source_id,
            chunk_id=chunk.id,
            snippet=chunk.text,
            score=score,
        )


@dataclass
class KnowledgeUsage:
    """知识使用记录实体：记录一次检索被哪个 StageRun 使用、命中哪些块。"""

    id: str
    stage_run_id: str
    policy_id: str
    query: str
    citations: tuple[KnowledgeCitation, ...] = ()
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.stage_run_id:
            raise ValueError("KnowledgeUsage.stage_run_id is required")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def record(
        cls,
        stage_run_id: str,
        policy_id: str,
        query: str,
        citations: tuple[KnowledgeCitation, ...] = (),
    ) -> "KnowledgeUsage":
        return cls(
            id=str(uuid4()),
            stage_run_id=stage_run_id,
            policy_id=policy_id,
            query=query,
            citations=citations,
        )
