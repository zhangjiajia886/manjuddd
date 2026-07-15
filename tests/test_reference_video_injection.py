"""storyboard / video_generate / compose 阶段视频参考注入测试（§18.2）。"""
import pytest

from manju.application.knowledge.reference_video_service import ReferenceVideoInjector
from manju.application.knowledge.video_ports import (
    FakeFrameExtractor,
    FakeSubtitleRecognizer,
    FakeVideoSegmentEmbedder,
)
from manju.application.knowledge.video_service import (
    VideoIngestionService,
    VideoRetrievalService,
)
from manju.application.vector_index import VectorHit
from manju.domain.video_knowledge import VideoAsset, VideoTag, VideoType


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
            VectorHit(id=sid, score=1.0 - i * 0.1)
            for i, sid in enumerate(self._order[:top_k])
        ]


def _approve(asset: VideoAsset) -> VideoAsset:
    asset.submit_for_review()
    asset.approve()
    return asset


def _setup() -> tuple[ReferenceVideoInjector, list[VideoAsset]]:
    index = _StubIndex()
    ingest = VideoIngestionService(
        FakeFrameExtractor(), FakeSubtitleRecognizer(cue_count=2),
        FakeVideoSegmentEmbedder(), index,
    )
    a = _approve(ingest.ingest(
        title="末世逃亡", video_type=VideoType.MP4, uri="s3://a.mp4",
        raw="奔跑 爆炸".encode("utf-8"), duration_ms=4000,
        tags=(VideoTag(name="末世"),),
    ))
    injector = ReferenceVideoInjector(VideoRetrievalService(FakeVideoSegmentEmbedder(), index))
    return injector, [a]


def test_inject_into_storyboard() -> None:
    injector, assets = _setup()
    ctx = injector.build_reference_context(
        stage_name="storyboard", query="奔跑", assets=assets, top_k=3
    )
    assert ctx.has_reference
    assert ctx.stage_name == "storyboard"
    assert len(ctx.reference_segment_ids) >= 1


def test_inject_into_video_generate_and_compose() -> None:
    injector, assets = _setup()
    for stage in ("video_generate", "compose"):
        ctx = injector.build_reference_context(
            stage_name=stage, query="爆炸", assets=assets
        )
        assert ctx.stage_name == stage


def test_reject_disallowed_stage() -> None:
    injector, assets = _setup()
    with pytest.raises(ValueError, match="does not allow video reference"):
        injector.build_reference_context(
            stage_name="intent_classify", query="x", assets=assets
        )


def test_filter_by_tags() -> None:
    injector, assets = _setup()
    none_hit = injector.build_reference_context(
        stage_name="storyboard", query="奔跑", assets=assets, required_tags={"机甲"}
    )
    assert none_hit.references == ()
    hit = injector.build_reference_context(
        stage_name="storyboard", query="奔跑", assets=assets, required_tags={"末世"}
    )
    assert hit.has_reference
