"""视频知识入库与镜头片段检索用例。

VideoIngestionService 编排入库链路：抽帧 → 字幕识别 → 按字幕条目切镜头片段（落帧 + 时间码）
→ 片段嵌入 → 写入向量索引，产出 DRAFT 态 VideoAsset，需经人工审核（approve）方可被生产检索。

VideoRetrievalService 实现镜头片段检索：用查询文本/参考片段向量召回相似片段，回连到内存中的
VideoSegment 做审核态与标签过滤，产出 VideoCitation。

服务只依赖应用层 Port（FrameExtractor / SubtitleRecognizer / VideoSegmentEmbedder / VectorIndex），
具体实现由 infrastructure 注入。
"""
from manju.application.knowledge.video_ports import (
    FrameExtractor,
    SubtitleRecognizer,
    VideoSegmentEmbedder,
)
from manju.application.vector_index import VectorIndex, VectorRecord
from manju.domain.video_knowledge import (
    VideoAsset,
    VideoCitation,
    VideoEmbedding,
    VideoFrame,
    VideoSegment,
    VideoTag,
    VideoType,
)

VIDEO_COLLECTION = "video_segments"


class VideoIngestionService:
    """视频入库服务：把上传视频抽帧、识字幕、切片段并写入向量索引。"""

    def __init__(
        self,
        frame_extractor: FrameExtractor,
        subtitle_recognizer: SubtitleRecognizer,
        embedder: VideoSegmentEmbedder,
        vector_index: VectorIndex,
    ) -> None:
        self._frame_extractor = frame_extractor
        self._subtitle_recognizer = subtitle_recognizer
        self._embedder = embedder
        self._vector_index = vector_index

    def ingest(
        self,
        title: str,
        video_type: VideoType,
        uri: str,
        raw: bytes,
        duration_ms: int,
        frame_interval_ms: int = 1000,
        tags: tuple[VideoTag, ...] = (),
    ) -> VideoAsset:
        """抽帧、识字幕、按字幕条目切镜头片段，嵌入并写向量索引。

        无字幕条目（无有效语音/文本）时拒绝入库，避免产生无可检索片段的空资产。
        """
        asset = VideoAsset.create(
            title=title, video_type=video_type, uri=uri,
            duration_ms=duration_ms, tags=tags,
        )
        frames = self._frame_extractor.extract(raw, duration_ms, frame_interval_ms)
        cues = self._subtitle_recognizer.recognize(raw, duration_ms)
        if not cues:
            raise ValueError("video produced no subtitle cues")

        records: list[VectorRecord] = []
        for cue in cues:
            seg_frames = tuple(
                VideoFrame(timecode_ms=f.timecode_ms, uri=f.uri)
                for f in frames
                if cue.start_ms <= f.timecode_ms < cue.end_ms
            )
            segment = asset.add_segment(
                start_ms=cue.start_ms, end_ms=cue.end_ms,
                subtitle=cue.text, frames=seg_frames, tags=tags or asset.tags,
            )
            frame_uris = tuple(f.uri for f in seg_frames)
            vector = self._embedder.embed(cue.text, frame_uris)
            segment.attach_embedding(
                VideoEmbedding(
                    vector_id=segment.id, model=self._embedder.model, dim=self._embedder.dim
                )
            )
            records.append(
                VectorRecord(
                    id=segment.id,
                    vector=vector,
                    metadata={
                        "asset_id": asset.id,
                        "segment_index": segment.index,
                        "start_ms": segment.start_ms,
                    },
                )
            )

        self._vector_index.upsert(VIDEO_COLLECTION, records)
        return asset


class VideoRetrievalService:
    """镜头片段检索服务：按文本查询向量召回并做审核态/标签过滤。"""

    def __init__(self, embedder: VideoSegmentEmbedder, vector_index: VectorIndex) -> None:
        self._embedder = embedder
        self._vector_index = vector_index

    def search_segments(
        self,
        query: str,
        assets: list[VideoAsset],
        top_k: int = 5,
        required_tags: set[str] | None = None,
        approved_only: bool = True,
    ) -> list[VideoCitation]:
        """以文本查询召回相似镜头片段。

        approved_only 默认仅命中审定资产的片段；required_tags 限定片段标签。
        """
        seg_index, asset_index = self._build_segment_index(assets, approved_only)
        if not seg_index:
            return []

        query_vector = self._embedder.embed(query, ())
        hits = self._vector_index.search(VIDEO_COLLECTION, query_vector, top_k=top_k)

        required = required_tags or set()
        citations: list[VideoCitation] = []
        for hit in hits:
            segment = seg_index.get(hit.id)
            if segment is None:
                continue
            if not segment.matches_tags(required):
                continue
            asset = asset_index[segment.asset_id]
            citations.append(VideoCitation.from_segment(asset, segment, score=hit.score))
        return citations

    @staticmethod
    def _build_segment_index(
        assets: list[VideoAsset], approved_only: bool
    ) -> tuple[dict[str, VideoSegment], dict[str, VideoAsset]]:
        seg_index: dict[str, VideoSegment] = {}
        asset_index: dict[str, VideoAsset] = {}
        for asset in assets:
            if approved_only and not asset.is_approved:
                continue
            asset_index[asset.id] = asset
            for segment in asset.segments:
                seg_index[segment.id] = segment
        return seg_index, asset_index
