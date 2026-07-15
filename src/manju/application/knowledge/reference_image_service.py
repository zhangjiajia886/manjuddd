"""ReferenceImageInjector——image_generate 阶段参考图注入用例（§18.1）。

图片 RAG 落到生成阶段的汇聚点：为 image_generate 阶段，依据查询图（或镜头基准图）从
图片知识库以图搜图，召回审定通过的相似参考图，自动排除失败图复盘集合（反面规避），
产出可注入生成上下文的参考图引用列表。

这是文本 RAG `build_context_package` 注入 knowledge_context 的图像对应物：Agent 不自由
取图，参考图必须来自审定知识库且不含已知失败图。
"""
from dataclasses import dataclass

from manju.application.knowledge.image_service import ImageRetrievalService
from manju.domain.image_knowledge import FailureCaseImage, ImageAsset, ImageCitation


@dataclass(frozen=True)
class ReferenceImageContext:
    """参考图注入上下文：注入 image_generate 阶段的参考图引用与来源 URI。"""

    stage_name: str
    shot_id: str
    references: tuple[ImageCitation, ...]

    @property
    def reference_uris(self) -> tuple[str, ...]:
        return tuple(c.uri for c in self.references)

    @property
    def has_reference(self) -> bool:
        return bool(self.references)


class ReferenceImageInjector:
    """参考图注入服务：为 image_generate 阶段召回并注入审定参考图。"""

    def __init__(self, retrieval: ImageRetrievalService) -> None:
        self._retrieval = retrieval

    def build_reference_context(
        self,
        shot_id: str,
        query_image: bytes,
        assets: list[ImageAsset],
        ocr_text: str = "",
        top_k: int = 3,
        required_tags: set[str] | None = None,
        failure_cases: list[FailureCaseImage] | None = None,
        stage_name: str = "image_generate",
    ) -> ReferenceImageContext:
        """以查询图召回审定参考图，排除失败图复盘集合后注入阶段上下文。"""
        exclude = {fc.asset_id for fc in (failure_cases or [])}
        citations = self._retrieval.search_by_image(
            raw=query_image,
            assets=assets,
            ocr_text=ocr_text,
            top_k=top_k,
            required_tags=required_tags,
            approved_only=True,
            exclude_asset_ids=exclude,
        )
        return ReferenceImageContext(
            stage_name=stage_name,
            shot_id=shot_id,
            references=tuple(citations),
        )
