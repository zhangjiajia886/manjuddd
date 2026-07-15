"""image_generate 阶段参考图注入测试（§18.1）。"""
from manju.application.knowledge.image_ports import FakeImageEmbedder, FakeOCR
from manju.application.knowledge.image_service import (
    ImageIngestionService,
    ImageRetrievalService,
)
from manju.application.knowledge.reference_image_service import ReferenceImageInjector
from manju.application.vector_index import VectorHit
from manju.domain.image_knowledge import FailureCaseImage, ImageAsset, ImageTag, ImageType


class _StubIndex:
    def __init__(self) -> None:
        self.records: dict[str, list] = {}
        self._order: list[str] = []

    def upsert(self, collection: str, records: list) -> int:
        self.records.setdefault(collection, []).extend(records)
        self._order.extend(r.id for r in records)
        return len(records)

    def search(self, collection, query_vector, top_k=5) -> list[VectorHit]:
        return [
            VectorHit(id=aid, score=1.0 - i * 0.1)
            for i, aid in enumerate(self._order[:top_k])
        ]


def _approved(asset: ImageAsset) -> ImageAsset:
    asset.submit_for_review()
    asset.approve()
    return asset


def _setup() -> tuple[ReferenceImageInjector, list[ImageAsset]]:
    index = _StubIndex()
    ingest = ImageIngestionService(FakeOCR(), FakeImageEmbedder(), index)
    a = _approved(ingest.ingest(
        title="末世废土参考", image_type=ImageType.PNG, uri="s3://a.png",
        raw=b"AAA", tags=(ImageTag(name="末世"),),
    ))
    b = _approved(ingest.ingest(
        title="机甲参考", image_type=ImageType.PNG, uri="s3://b.png", raw=b"BBB",
    ))
    injector = ReferenceImageInjector(ImageRetrievalService(FakeImageEmbedder(), index))
    return injector, [a, b]


def test_injects_approved_references() -> None:
    injector, assets = _setup()
    ctx = injector.build_reference_context(
        shot_id="shot-1", query_image=b"AAA", assets=assets, top_k=3
    )
    assert ctx.stage_name == "image_generate"
    assert ctx.has_reference
    assert "s3://a.png" in ctx.reference_uris


def test_excludes_failure_cases() -> None:
    injector, assets = _setup()
    failures = [FailureCaseImage.record(asset_id=assets[0].id, reason="畸形")]
    ctx = injector.build_reference_context(
        shot_id="shot-1", query_image=b"AAA", assets=assets,
        failure_cases=failures, top_k=3,
    )
    uris = ctx.reference_uris
    assert "s3://a.png" not in uris  # 失败图被反面规避
    assert "s3://b.png" in uris


def test_filters_by_required_tags() -> None:
    injector, assets = _setup()
    ctx = injector.build_reference_context(
        shot_id="shot-1", query_image=b"AAA", assets=assets,
        required_tags={"末世"}, top_k=3,
    )
    assert ctx.reference_uris == ("s3://a.png",)
