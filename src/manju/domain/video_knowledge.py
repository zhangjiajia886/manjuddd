"""视频知识库（Video Knowledge Context）领域模型。

承载 RAG 视频知识库的核心领域概念，与图片 ImageAsset 同构但面向视频时间轴：
- VideoAsset：视频知识资产聚合根（一段入库视频），持有若干镜头片段 VideoSegment。
- VideoSegment：镜头片段实体，是检索与参考注入的最小单元，带时间码区间、抽帧关键帧、
  字幕文本与向量引用。
- VideoFrame：抽帧关键帧值对象，记录帧在视频中的时间码与帧图 URI。
- TimecodeIndex：时间码索引，按时间定位命中的镜头片段（O(n) 区间查找，n 为片段数）。
- VideoTag / VideoEmbedding：标签与向量引用值对象。
- VideoCitation：镜头片段检索命中值对象，供 storyboard / video_generate / compose 参考注入。

复用文本/图片知识库的 ReviewStatus 审核态：视频同样需审定后方可进入生产检索。
本模块只表达领域概念与不变量，不依赖任何框架、ORM 或向量库 SDK。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from manju.domain.knowledge import ReviewStatus


class VideoType(StrEnum):
    """视频资产容器类型。"""

    MP4 = "mp4"
    MOV = "mov"
    WEBM = "webm"


@dataclass(frozen=True)
class VideoTag:
    """视频标签值对象：用于片段检索过滤的归一化标签。"""

    name: str

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("VideoTag.name is required")
        object.__setattr__(self, "name", self.name.strip().lower())


@dataclass(frozen=True)
class VideoEmbedding:
    """视频片段向量引用对象：指向外部向量索引中的一条记录，不持有原始向量。"""

    vector_id: str
    model: str
    dim: int

    def __post_init__(self) -> None:
        if not self.vector_id:
            raise ValueError("VideoEmbedding.vector_id is required")
        if self.dim <= 0:
            raise ValueError("VideoEmbedding.dim must be positive")


@dataclass(frozen=True)
class VideoFrame:
    """抽帧关键帧值对象：某时间码处的帧图引用。"""

    timecode_ms: int
    uri: str

    def __post_init__(self) -> None:
        if self.timecode_ms < 0:
            raise ValueError("VideoFrame.timecode_ms must be non-negative")
        if not self.uri:
            raise ValueError("VideoFrame.uri is required")


@dataclass
class VideoSegment:
    """镜头片段实体：带时间码区间的可检索最小单元。"""

    id: str
    asset_id: str
    index: int
    start_ms: int
    end_ms: int
    subtitle: str = ""
    frames: tuple[VideoFrame, ...] = ()
    tags: tuple[VideoTag, ...] = ()
    embedding: VideoEmbedding | None = None

    def __post_init__(self) -> None:
        if self.index < 0:
            raise ValueError("VideoSegment.index must be non-negative")
        if self.start_ms < 0:
            raise ValueError("VideoSegment.start_ms must be non-negative")
        if self.end_ms <= self.start_ms:
            raise ValueError("VideoSegment.end_ms must be greater than start_ms")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms

    def contains_timecode(self, timecode_ms: int) -> bool:
        """时间码是否落在该片段区间内（左闭右开）。"""
        return self.start_ms <= timecode_ms < self.end_ms

    def attach_embedding(self, embedding: VideoEmbedding) -> None:
        self.embedding = embedding

    def tag_names(self) -> set[str]:
        return {tag.name for tag in self.tags}

    def matches_tags(self, required: set[str]) -> bool:
        """是否包含全部所需标签；required 为空表示不限标签。"""
        return required.issubset(self.tag_names())


@dataclass
class VideoAsset:
    """视频知识资产聚合根：一段可抽帧、可识字幕、可审核、可检索的视频。"""

    id: str
    title: str
    video_type: VideoType
    uri: str
    duration_ms: int
    status: ReviewStatus = ReviewStatus.DRAFT
    tags: tuple[VideoTag, ...] = ()
    segments: list[VideoSegment] = field(default_factory=list)
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.title or not self.title.strip():
            raise ValueError("VideoAsset.title is required")
        if not self.uri:
            raise ValueError("VideoAsset.uri is required")
        if self.duration_ms <= 0:
            raise ValueError("VideoAsset.duration_ms must be positive")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        title: str,
        video_type: VideoType,
        uri: str,
        duration_ms: int,
        tags: tuple[VideoTag, ...] = (),
    ) -> "VideoAsset":
        return cls(
            id=str(uuid4()),
            title=title,
            video_type=video_type,
            uri=uri,
            duration_ms=duration_ms,
            tags=tags,
        )

    def add_segment(
        self,
        start_ms: int,
        end_ms: int,
        subtitle: str = "",
        frames: tuple[VideoFrame, ...] = (),
        tags: tuple[VideoTag, ...] = (),
        embedding: VideoEmbedding | None = None,
    ) -> VideoSegment:
        """追加一个镜头片段。片段 index 在资产内连续递增，区间不得超出视频时长且不得与已有片段重叠。

        资产进入审核或已审定后不允许再切片，避免内容与审核态不一致。
        """
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft video asset can add segments")
        if end_ms > self.duration_ms:
            raise ValueError("segment end exceeds video duration")
        for existing in self.segments:
            if start_ms < existing.end_ms and existing.start_ms < end_ms:
                raise ValueError("segment overlaps an existing segment")
        segment = VideoSegment(
            id=str(uuid4()),
            asset_id=self.id,
            index=len(self.segments),
            start_ms=start_ms,
            end_ms=end_ms,
            subtitle=subtitle,
            frames=frames,
            tags=tags or self.tags,
            embedding=embedding,
        )
        self.segments.append(segment)
        return segment

    def submit_for_review(self) -> None:
        """提交人工审核：要求至少有一个片段。"""
        if not self.segments:
            raise ValueError("Cannot submit video asset without segments")
        if self.status != ReviewStatus.DRAFT:
            raise ValueError("Only draft video asset can be submitted")
        self.status = ReviewStatus.UNDER_REVIEW

    def approve(self) -> None:
        if self.status != ReviewStatus.UNDER_REVIEW:
            raise ValueError("Only under-review video asset can be approved")
        self.status = ReviewStatus.APPROVED

    def reject(self) -> None:
        if self.status != ReviewStatus.UNDER_REVIEW:
            raise ValueError("Only under-review video asset can be rejected")
        self.status = ReviewStatus.REJECTED

    @property
    def is_approved(self) -> bool:
        return self.status == ReviewStatus.APPROVED

    def segment_at(self, timecode_ms: int) -> VideoSegment | None:
        """按时间码定位命中的镜头片段（时间码索引的核心查询）。"""
        for segment in self.segments:
            if segment.contains_timecode(timecode_ms):
                return segment
        return None


@dataclass(frozen=True)
class VideoCitation:
    """镜头片段检索命中值对象：可溯源引用，供视频参考注入。"""

    asset_id: str
    segment_id: str
    uri: str
    start_ms: int
    end_ms: int
    subtitle: str
    score: float

    @classmethod
    def from_segment(
        cls, asset: VideoAsset, segment: VideoSegment, score: float
    ) -> "VideoCitation":
        return cls(
            asset_id=asset.id,
            segment_id=segment.id,
            uri=asset.uri,
            start_ms=segment.start_ms,
            end_ms=segment.end_ms,
            subtitle=segment.subtitle,
            score=score,
        )
