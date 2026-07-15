"""§21 多模态知识资产(ImageAsset / VideoAsset)持久化往返测试。

路径 Y:子项(tags/embedding/segments/frames)随聚合 JSON 整存。
验证显式列 + 子项整存的存取往返、审核态升迁(upsert)、子实体完整重建。
"""
from manju.domain.image_knowledge import (
    ImageAsset,
    ImageEmbedding,
    ImageTag,
    ImageType,
)
from manju.domain.knowledge import ReviewStatus
from manju.domain.video_knowledge import (
    VideoAsset,
    VideoEmbedding,
    VideoFrame,
    VideoTag,
    VideoType,
)
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


# --- ImageAsset -------------------------------------------------------------

def test_image_asset_round_trip() -> None:
    uow = build_uow()
    asset = ImageAsset.create(
        title="末世废墟参考",
        image_type=ImageType.PNG,
        uri="s3://img/1.png",
        tags=(ImageTag(name="末世"), ImageTag(name="废墟")),
        width=1024,
        height=768,
    )
    asset.set_ocr_text("断壁残垣")
    asset.attach_embedding(ImageEmbedding(vector_id=asset.id, model="clip", dim=512))
    with uow:
        uow.image_assets.add(asset)
        uow.commit()
    with uow:
        got = uow.image_assets.get(asset.id)
        assert got is not None
        assert got.title == "末世废墟参考"
        assert got.image_type == ImageType.PNG
        assert got.uri == "s3://img/1.png"
        assert got.ocr_text == "断壁残垣"
        assert {t.name for t in got.tags} == {"末世", "废墟"}
        assert got.embedding is not None
        assert got.embedding.vector_id == asset.id
        assert got.embedding.dim == 512
        assert got.width == 1024
        assert got.height == 768
        assert got.status == ReviewStatus.DRAFT


def test_image_asset_upsert_updates_status() -> None:
    uow = build_uow()
    asset = ImageAsset.create(title="t", image_type=ImageType.JPEG, uri="u")
    asset.attach_embedding(ImageEmbedding(vector_id=asset.id, model="m", dim=8))
    with uow:
        uow.image_assets.add(asset)
        uow.commit()
    asset.submit_for_review()
    asset.approve()
    with uow:
        uow.image_assets.add(asset)
        uow.commit()
    with uow:
        got = uow.image_assets.get(asset.id)
        assert got.status == ReviewStatus.APPROVED
        assert got.is_approved is True


def test_image_asset_list_approved() -> None:
    uow = build_uow()
    a1 = ImageAsset.create(title="a1", image_type=ImageType.PNG, uri="u1")
    a1.attach_embedding(ImageEmbedding(vector_id=a1.id, model="m", dim=8))
    a1.submit_for_review()
    a1.approve()
    a2 = ImageAsset.create(title="a2", image_type=ImageType.PNG, uri="u2")  # 仍 DRAFT
    with uow:
        uow.image_assets.add(a1)
        uow.image_assets.add(a2)
        uow.commit()
    with uow:
        approved = uow.image_assets.list_approved()
        assert {a.id for a in approved} == {a1.id}


def test_image_asset_get_missing() -> None:
    uow = build_uow()
    with uow:
        assert uow.image_assets.get("nope") is None


# --- VideoAsset（含 VideoSegment 子实体）------------------------------------

def test_video_asset_round_trip_with_segments() -> None:
    uow = build_uow()
    asset = VideoAsset.create(
        title="打斗镜头集",
        video_type=VideoType.MP4,
        uri="s3://vid/1.mp4",
        duration_ms=60000,
        tags=(VideoTag(name="打斗"),),
    )
    seg = asset.add_segment(
        start_ms=0,
        end_ms=5000,
        subtitle="第一记重拳",
        frames=(VideoFrame(timecode_ms=1000, uri="s3://frame/1.png"),),
        tags=(VideoTag(name="打斗"),),
    )
    seg.attach_embedding(VideoEmbedding(vector_id=seg.id, model="v", dim=256))
    asset.add_segment(start_ms=5000, end_ms=12000, subtitle="追逐")
    with uow:
        uow.video_assets.add(asset)
        uow.commit()
    with uow:
        got = uow.video_assets.get(asset.id)
        assert got is not None
        assert got.title == "打斗镜头集"
        assert got.video_type == VideoType.MP4
        assert got.duration_ms == 60000
        assert {t.name for t in got.tags} == {"打斗"}
        assert len(got.segments) == 2
        s0 = got.segments[0]
        assert s0.index == 0
        assert s0.asset_id == asset.id
        assert s0.start_ms == 0 and s0.end_ms == 5000
        assert s0.subtitle == "第一记重拳"
        assert len(s0.frames) == 1
        assert s0.frames[0].timecode_ms == 1000
        assert s0.frames[0].uri == "s3://frame/1.png"
        assert {t.name for t in s0.tags} == {"打斗"}
        assert s0.embedding is not None and s0.embedding.dim == 256
        assert got.segments[1].subtitle == "追逐"
        assert got.segments[1].embedding is None


def test_video_asset_upsert_updates_status() -> None:
    uow = build_uow()
    asset = VideoAsset.create(
        title="t", video_type=VideoType.MOV, uri="u", duration_ms=10000
    )
    asset.add_segment(start_ms=0, end_ms=1000)
    with uow:
        uow.video_assets.add(asset)
        uow.commit()
    asset.submit_for_review()
    asset.approve()
    with uow:
        uow.video_assets.add(asset)
        uow.commit()
    with uow:
        got = uow.video_assets.get(asset.id)
        assert got.status == ReviewStatus.APPROVED
        assert len(got.segments) == 1


def test_video_asset_list_approved() -> None:
    uow = build_uow()
    a1 = VideoAsset.create(title="a1", video_type=VideoType.MP4, uri="u1", duration_ms=5000)
    a1.add_segment(start_ms=0, end_ms=1000)
    a1.submit_for_review()
    a1.approve()
    a2 = VideoAsset.create(title="a2", video_type=VideoType.MP4, uri="u2", duration_ms=5000)
    with uow:
        uow.video_assets.add(a1)
        uow.video_assets.add(a2)
        uow.commit()
    with uow:
        approved = uow.video_assets.list_approved()
        assert {a.id for a in approved} == {a1.id}
