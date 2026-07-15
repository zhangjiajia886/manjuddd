"""视频知识库领域模型与入库/检索服务测试（§18.2）。"""
import pytest

from manju.application.knowledge.video_ports import (
    FakeFrameExtractor,
    FakeSubtitleRecognizer,
    FakeVideoSegmentEmbedder,
)
from manju.application.knowledge.video_service import (
    VIDEO_COLLECTION,
    VideoIngestionService,
    VideoRetrievalService,
)
from manju.application.vector_index import VectorHit
from manju.domain.knowledge import ReviewStatus
from manju.domain.video_knowledge import (
    VideoAsset,
    VideoFrame,
    VideoTag,
    VideoType,
)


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


# --- 领域模型 ---------------------------------------------------------------

def test_video_asset_lifecycle_and_segments() -> None:
    asset = VideoAsset.create(
        title="末世逃亡", video_type=VideoType.MP4, uri="s3://v.mp4", duration_ms=10000,
        tags=(VideoTag(name="末世"),),
    )
    seg = asset.add_segment(start_ms=0, end_ms=3000, subtitle="奔跑")
    assert seg.index == 0
    assert seg.duration_ms == 3000
    asset.add_segment(start_ms=3000, end_ms=6000, subtitle="爆炸")
    asset.submit_for_review()
    asset.approve()
    assert asset.is_approved


def test_segment_overlap_rejected() -> None:
    asset = VideoAsset.create(
        title="t", video_type=VideoType.MP4, uri="u", duration_ms=10000
    )
    asset.add_segment(start_ms=0, end_ms=3000)
    with pytest.raises(ValueError, match="overlaps"):
        asset.add_segment(start_ms=2000, end_ms=5000)


def test_segment_exceeds_duration_rejected() -> None:
    asset = VideoAsset.create(
        title="t", video_type=VideoType.MP4, uri="u", duration_ms=5000
    )
    with pytest.raises(ValueError, match="exceeds video duration"):
        asset.add_segment(start_ms=0, end_ms=6000)


def test_timecode_index_locates_segment() -> None:
    asset = VideoAsset.create(
        title="t", video_type=VideoType.MP4, uri="u", duration_ms=10000
    )
    asset.add_segment(start_ms=0, end_ms=3000, subtitle="A")
    asset.add_segment(start_ms=3000, end_ms=6000, subtitle="B")
    assert asset.segment_at(1500).subtitle == "A"
    assert asset.segment_at(3000).subtitle == "B"  # 左闭右开
    assert asset.segment_at(9000) is None


def test_cannot_add_segment_after_submit() -> None:
    asset = VideoAsset.create(
        title="t", video_type=VideoType.MP4, uri="u", duration_ms=10000
    )
    asset.add_segment(start_ms=0, end_ms=3000)
    asset.submit_for_review()
    with pytest.raises(ValueError, match="Only draft"):
        asset.add_segment(start_ms=3000, end_ms=4000)


def test_video_frame_validation() -> None:
    with pytest.raises(ValueError, match="timecode_ms"):
        VideoFrame(timecode_ms=-1, uri="u")


# --- 抽帧/字幕 Port ---------------------------------------------------------

def test_fake_frame_extractor_interval() -> None:
    frames = FakeFrameExtractor().extract(b"x", duration_ms=3000, interval_ms=1000)
    assert [f.timecode_ms for f in frames] == [0, 1000, 2000]


def test_fake_subtitle_recognizer_cues() -> None:
    cues = FakeSubtitleRecognizer(cue_count=2).recognize(
        "奔跑 躲避 爆炸 逃离".encode("utf-8"), duration_ms=4000
    )
    assert len(cues) == 2
    assert cues[0].start_ms == 0
    assert cues[-1].end_ms == 4000


# --- 入库服务 ---------------------------------------------------------------

def _service(index) -> VideoIngestionService:
    return VideoIngestionService(
        FakeFrameExtractor(), FakeSubtitleRecognizer(cue_count=2),
        FakeVideoSegmentEmbedder(), index,
    )


def test_ingest_builds_segments_with_frames() -> None:
    index = _StubIndex()
    asset = _service(index).ingest(
        title="末世", video_type=VideoType.MP4, uri="u",
        raw="奔跑 躲避 爆炸 逃离".encode("utf-8"), duration_ms=4000,
        frame_interval_ms=1000,
    )
    assert len(asset.segments) == 2
    # 每个片段落入区间的关键帧
    assert all(s.embedding is not None for s in asset.segments)
    assert len(index.records[VIDEO_COLLECTION]) == 2
    # 片段帧时间码落在片段区间内
    for seg in asset.segments:
        for fr in seg.frames:
            assert seg.start_ms <= fr.timecode_ms < seg.end_ms


def test_ingest_without_subtitle_rejected() -> None:
    index = _StubIndex()
    with pytest.raises(ValueError, match="no subtitle cues"):
        _service(index).ingest(
            title="t", video_type=VideoType.MP4, uri="u", raw=b"", duration_ms=4000
        )


# --- 检索服务 ---------------------------------------------------------------

def _approve(asset: VideoAsset) -> VideoAsset:
    asset.submit_for_review()
    asset.approve()
    return asset


def test_search_segments_only_approved() -> None:
    index = _StubIndex()
    ingest = _service(index)
    a = ingest.ingest(
        title="a", video_type=VideoType.MP4, uri="ua",
        raw="奔跑 爆炸".encode("utf-8"), duration_ms=4000,
    )
    b = ingest.ingest(
        title="b", video_type=VideoType.MP4, uri="ub",
        raw="对话 静默".encode("utf-8"), duration_ms=4000,
    )
    _approve(a)  # b 仍是 DRAFT

    retrieval = VideoRetrievalService(FakeVideoSegmentEmbedder(), index)
    hits = retrieval.search_segments(query="奔跑", assets=[a, b])
    asset_ids = {c.asset_id for c in hits}
    assert a.id in asset_ids
    assert b.id not in asset_ids  # 未审定不命中


def test_search_segments_filter_by_tags() -> None:
    index = _StubIndex()
    ingest = _service(index)
    a = ingest.ingest(
        title="a", video_type=VideoType.MP4, uri="ua",
        raw="奔跑 爆炸".encode("utf-8"), duration_ms=4000,
        tags=(VideoTag(name="末世"),),
    )
    _approve(a)
    retrieval = VideoRetrievalService(FakeVideoSegmentEmbedder(), index)
    assert retrieval.search_segments(query="奔跑", assets=[a], required_tags={"机甲"}) == []
    assert len(retrieval.search_segments(query="奔跑", assets=[a], required_tags={"末世"})) >= 1
