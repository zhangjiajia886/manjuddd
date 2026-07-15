"""ReferenceVideoInjector——视频参考注入用例（§18.2）。

视频 RAG 落到生成阶段的汇聚点：为 storyboard / video_generate / compose 阶段，依据查询文本
（分镜意图 / 镜头描述）从视频知识库检索审定通过的相似镜头片段，产出可注入生成上下文的
镜头片段引用列表（带时间码区间与字幕）。

这是图片 RAG ReferenceImageInjector 的视频对应物：Agent 不自由取片段，视频参考必须来自
审定知识库。仅允许 §18.2 约定的三个阶段注入，其余阶段拒绝，保持参考注入治理边界清晰。
"""
from dataclasses import dataclass

from manju.application.knowledge.video_service import VideoRetrievalService
from manju.domain.video_knowledge import VideoAsset, VideoCitation

ALLOWED_VIDEO_REFERENCE_STAGES = frozenset(
    {"storyboard", "video_generate", "compose"}
)


@dataclass(frozen=True)
class ReferenceVideoContext:
    """视频参考注入上下文：注入指定阶段的镜头片段引用。"""

    stage_name: str
    query: str
    references: tuple[VideoCitation, ...]

    @property
    def reference_segment_ids(self) -> tuple[str, ...]:
        return tuple(c.segment_id for c in self.references)

    @property
    def has_reference(self) -> bool:
        return bool(self.references)


class ReferenceVideoInjector:
    """视频参考注入服务：为 storyboard/video_generate/compose 阶段召回并注入审定镜头片段。"""

    def __init__(self, retrieval: VideoRetrievalService) -> None:
        self._retrieval = retrieval

    def build_reference_context(
        self,
        stage_name: str,
        query: str,
        assets: list[VideoAsset],
        top_k: int = 3,
        required_tags: set[str] | None = None,
    ) -> ReferenceVideoContext:
        """按阶段与查询召回审定镜头片段并注入上下文。

        阶段必须属于 ALLOWED_VIDEO_REFERENCE_STAGES，否则拒绝，避免参考注入越界。
        """
        if stage_name not in ALLOWED_VIDEO_REFERENCE_STAGES:
            raise ValueError(f"stage {stage_name} does not allow video reference injection")
        citations = self._retrieval.search_segments(
            query=query,
            assets=assets,
            top_k=top_k,
            required_tags=required_tags,
            approved_only=True,
        )
        return ReferenceVideoContext(
            stage_name=stage_name,
            query=query,
            references=tuple(citations),
        )
