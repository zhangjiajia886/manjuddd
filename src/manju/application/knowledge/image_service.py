"""图片知识入库与以图搜图检索用例。

ImageIngestionService 编排入库链路：OCR 识别 → 自动/显式标签 → 图像嵌入 → 写入向量索引，
产出 DRAFT 态 ImageAsset，需经人工审核（approve）方可被生产检索。

ImageRetrievalService 实现以图搜图：用查询图（+可选 OCR 文本）的向量召回，回连到内存中的
ImageAsset 做审核态与标签过滤，产出 ImageCitation。失败图复盘集合可作为反面规避过滤。

服务只依赖应用层 Port（OCRPort / ImageEmbedder / VectorIndex），具体实现由 infrastructure 注入。
"""
from manju.application.knowledge.image_ports import ImageEmbedder, OCRPort
from manju.application.vector_index import VectorHit, VectorIndex, VectorRecord
from manju.domain.image_knowledge import (
    ImageAsset,
    ImageCitation,
    ImageEmbedding,
    ImageTag,
    ImageType,
)

IMAGE_COLLECTION = "image_assets"


class ImageIngestionService:
    """图片入库服务：把上传图片转为可检索的 ImageAsset。"""

    def __init__(
        self,
        ocr: OCRPort,
        embedder: ImageEmbedder,
        vector_index: VectorIndex,
    ) -> None:
        self._ocr = ocr
        self._embedder = embedder
        self._vector_index = vector_index

    def ingest(
        self,
        title: str,
        image_type: ImageType,
        uri: str,
        raw: bytes,
        tags: tuple[ImageTag, ...] = (),
        run_ocr: bool = True,
        width: int | None = None,
        height: int | None = None,
    ) -> ImageAsset:
        """OCR、打标、嵌入并构建图片资产，同时写入向量索引。"""
        asset = ImageAsset.create(
            title=title, image_type=image_type, uri=uri, tags=tags,
            width=width, height=height,
        )
        ocr_text = ""
        if run_ocr:
            ocr_text = self._ocr.recognize(raw, str(image_type)).text
            asset.set_ocr_text(ocr_text)

        vector = self._embedder.embed(raw, ocr_text)
        asset.attach_embedding(
            ImageEmbedding(
                vector_id=asset.id, model=self._embedder.model, dim=self._embedder.dim
            )
        )
        self._vector_index.upsert(
            IMAGE_COLLECTION,
            [
                VectorRecord(
                    id=asset.id,
                    vector=vector,
                    metadata={"asset_id": asset.id, "uri": uri},
                )
            ],
        )
        return asset


class ImageRetrievalService:
    """以图搜图检索服务：按向量召回并做审核态/标签过滤。"""

    def __init__(self, embedder: ImageEmbedder, vector_index: VectorIndex) -> None:
        self._embedder = embedder
        self._vector_index = vector_index

    def search_by_image(
        self,
        raw: bytes,
        assets: list[ImageAsset],
        ocr_text: str = "",
        top_k: int = 5,
        required_tags: set[str] | None = None,
        approved_only: bool = True,
        exclude_asset_ids: set[str] | None = None,
    ) -> list[ImageCitation]:
        """以查询图召回相似图。

        approved_only 默认仅命中审定资产；required_tags 限定标签；exclude_asset_ids 用于
        排除失败图复盘集合，实现反面规避。
        """
        index = self._build_asset_index(assets, approved_only)
        if not index:
            return []

        query_vector = self._embedder.embed(raw, ocr_text)
        # 多取一些候选，过滤后再截断到 top_k
        hits: list[VectorHit] = self._vector_index.search(
            IMAGE_COLLECTION, query_vector, top_k=top_k + len(exclude_asset_ids or set())
        )

        required = required_tags or set()
        excluded = exclude_asset_ids or set()
        citations: list[ImageCitation] = []
        for hit in hits:
            if hit.id in excluded:
                continue
            asset = index.get(hit.id)
            if asset is None:
                continue
            if not asset.matches_tags(required):
                continue
            citations.append(ImageCitation.from_asset(asset, score=hit.score))
            if len(citations) >= top_k:
                break
        return citations

    @staticmethod
    def _build_asset_index(
        assets: list[ImageAsset], approved_only: bool
    ) -> dict[str, ImageAsset]:
        index: dict[str, ImageAsset] = {}
        for asset in assets:
            if approved_only and not asset.is_approved:
                continue
            index[asset.id] = asset
        return index
