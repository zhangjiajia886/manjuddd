"""图片知识库领域模型与入库/检索服务测试（§18.1）。"""
import pytest

from manju.application.knowledge.image_ports import FakeImageEmbedder, FakeOCR
from manju.application.knowledge.image_service import (
    IMAGE_COLLECTION,
    ImageIngestionService,
    ImageRetrievalService,
)
from manju.application.vector_index import VectorHit
from manju.domain.image_knowledge import (
    FailureCaseImage,
    ImageAsset,
    ImageEmbedding,
    ImageTag,
    ImageType,
)
from manju.domain.knowledge import ReviewStatus


class _StubIndex:
    """可控向量索引：记录 upsert，按预设顺序返回命中。"""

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


# --- 领域模型 ---------------------------------------------------------------

def test_image_asset_lifecycle() -> None:
    asset = ImageAsset.create(
        title="末世废土", image_type=ImageType.PNG, uri="s3://x.png",
        tags=(ImageTag(name="末世"),),
    )
    assert asset.status == ReviewStatus.DRAFT
    asset.set_ocr_text("废土 残垣")
    asset.attach_embedding(ImageEmbedding(vector_id=asset.id, model="m", dim=16))
    asset.submit_for_review()
    asset.approve()
    assert asset.is_approved


def test_submit_requires_embedding() -> None:
    asset = ImageAsset.create(title="t", image_type=ImageType.PNG, uri="u")
    with pytest.raises(ValueError, match="without embedding"):
        asset.submit_for_review()


def test_non_draft_cannot_mutate() -> None:
    asset = ImageAsset.create(title="t", image_type=ImageType.PNG, uri="u")
    asset.attach_embedding(ImageEmbedding(vector_id=asset.id, model="m", dim=16))
    asset.submit_for_review()
    with pytest.raises(ValueError, match="Only draft"):
        asset.set_ocr_text("x")


def test_add_tags_dedup() -> None:
    asset = ImageAsset.create(title="t", image_type=ImageType.PNG, uri="u")
    asset.add_tags((ImageTag(name="末世"), ImageTag(name="末世"), ImageTag(name="机甲")))
    assert asset.tag_names() == {"末世", "机甲"}


def test_failure_case_image_record() -> None:
    fc = FailureCaseImage.record(asset_id="a1", reason="手指畸形", shot_id="shot-3")
    assert fc.asset_id == "a1"
    assert fc.shot_id == "shot-3"
    with pytest.raises(ValueError, match="reason"):
        FailureCaseImage.record(asset_id="a1", reason="")


# --- 入库服务 ---------------------------------------------------------------

def _service(index) -> ImageIngestionService:
    return ImageIngestionService(FakeOCR(), FakeImageEmbedder(), index)


def test_ingest_runs_ocr_and_writes_vector() -> None:
    index = _StubIndex()
    asset = _service(index).ingest(
        title="废土", image_type=ImageType.PNG, uri="u",
        raw="末世 废土 残垣".encode("utf-8"),
    )
    assert asset.ocr_text == "末世 废土 残垣"
    assert asset.embedding is not None
    assert len(index.records[IMAGE_COLLECTION]) == 1


def test_ingest_can_skip_ocr() -> None:
    index = _StubIndex()
    asset = _service(index).ingest(
        title="t", image_type=ImageType.PNG, uri="u", raw=b"\x89PNG", run_ocr=False,
    )
    assert asset.ocr_text == ""
    assert asset.embedding is not None


# --- 检索服务 ---------------------------------------------------------------

def _approved(asset: ImageAsset) -> ImageAsset:
    asset.submit_for_review()
    asset.approve()
    return asset


def test_search_by_image_only_approved() -> None:
    index = _StubIndex()
    ingest = _service(index)
    a = ingest.ingest(title="a", image_type=ImageType.PNG, uri="ua", raw=b"AAA")
    b = ingest.ingest(title="b", image_type=ImageType.PNG, uri="ub", raw=b"BBB")
    _approved(a)  # b 仍是 DRAFT

    retrieval = ImageRetrievalService(FakeImageEmbedder(), index)
    hits = retrieval.search_by_image(raw=b"AAA", assets=[a, b])
    ids = {c.asset_id for c in hits}
    assert a.id in ids
    assert b.id not in ids  # 未审定不命中


def test_search_excludes_failure_cases() -> None:
    index = _StubIndex()
    ingest = _service(index)
    a = _approved(ingest.ingest(title="a", image_type=ImageType.PNG, uri="ua", raw=b"AAA"))
    b = _approved(ingest.ingest(title="b", image_type=ImageType.PNG, uri="ub", raw=b"BBB"))

    retrieval = ImageRetrievalService(FakeImageEmbedder(), index)
    hits = retrieval.search_by_image(
        raw=b"AAA", assets=[a, b], exclude_asset_ids={a.id}, top_k=5
    )
    ids = {c.asset_id for c in hits}
    assert a.id not in ids  # 失败图被反面规避
    assert b.id in ids


def test_search_filters_by_tags() -> None:
    index = _StubIndex()
    ingest = _service(index)
    a = ingest.ingest(
        title="a", image_type=ImageType.PNG, uri="ua", raw=b"AAA",
        tags=(ImageTag(name="末世"),),
    )
    _approved(a)
    retrieval = ImageRetrievalService(FakeImageEmbedder(), index)
    assert retrieval.search_by_image(raw=b"AAA", assets=[a], required_tags={"机甲"}) == []
    assert len(retrieval.search_by_image(raw=b"AAA", assets=[a], required_tags={"末世"})) == 1
