"""视频知识库 §18.2 API 集成测试。

覆盖：视频上传入库（抽帧+字幕+切片段）、审核、镜头片段检索（仅审定/标签过滤）、
storyboard/video_generate/compose 阶段视频参考注入及越界拒绝。
"""
import base64

import pytest
from fastapi.testclient import TestClient

from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


@pytest.fixture()
def container() -> Container:
    c = Container()
    set_container(c)
    yield c
    reset_container()


@pytest.fixture()
def client(container: Container) -> TestClient:
    return TestClient(create_app())


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _ingest(client: TestClient, title: str, content: str, uri: str, tags=None) -> dict:
    resp = client.post("/video-assets", json={
        "title": title, "video_type": "mp4", "uri": uri,
        "content_base64": _b64(content), "duration_ms": 4000,
        "frame_interval_ms": 1000, "tags": tags or [],
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_ingest_builds_segments(client: TestClient) -> None:
    body = _ingest(client, "末世逃亡", "奔跑 躲避 爆炸", "s3://v.mp4")
    assert body["status"] == "draft"
    assert len(body["segments"]) >= 1
    assert all(s["has_embedding"] for s in body["segments"])
    # 片段带抽帧
    assert any(s["frame_count"] >= 1 for s in body["segments"])


def test_ingest_without_subtitle_409(client: TestClient) -> None:
    resp = client.post("/video-assets", json={
        "title": "t", "video_type": "mp4", "uri": "u",
        "content_base64": _b64("   "), "duration_ms": 4000,
    })
    assert resp.status_code == 409


def test_invalid_base64_422(client: TestClient) -> None:
    resp = client.post("/video-assets", json={
        "title": "t", "video_type": "mp4", "uri": "u",
        "content_base64": "!!!notbase64", "duration_ms": 4000,
    })
    assert resp.status_code == 422


def test_segment_search_only_approved(client: TestClient) -> None:
    a = _ingest(client, "a", "奔跑 爆炸", "s3://a.mp4")
    _ingest(client, "b", "对话 静默", "s3://b.mp4")
    client.post(f"/video-assets/{a['id']}/approve")

    hits = client.post("/video-segment-search", json={"query": "奔跑"}).json()
    asset_ids = {h["asset_id"] for h in hits}
    assert a["id"] in asset_ids
    # 未审定 b 不命中
    assert all(h["asset_id"] != "b" for h in hits)


def test_segment_search_filter_tags(client: TestClient) -> None:
    a = _ingest(client, "a", "奔跑 爆炸", "s3://a.mp4", tags=["末世"])
    client.post(f"/video-assets/{a['id']}/approve")
    assert client.post("/video-segment-search", json={
        "query": "奔跑", "required_tags": ["机甲"],
    }).json() == []
    assert len(client.post("/video-segment-search", json={
        "query": "奔跑", "required_tags": ["末世"],
    }).json()) >= 1


def test_video_reference_injection_allowed_stages(client: TestClient) -> None:
    a = _ingest(client, "末世逃亡", "奔跑 爆炸", "s3://a.mp4")
    client.post(f"/video-assets/{a['id']}/approve")
    for stage in ("storyboard", "video_generate", "compose"):
        resp = client.post("/video-references", json={"stage_name": stage, "query": "奔跑"})
        assert resp.status_code == 200
        assert resp.json()["stage_name"] == stage


def test_video_reference_rejects_disallowed_stage(client: TestClient) -> None:
    resp = client.post("/video-references", json={
        "stage_name": "intent_classify", "query": "x",
    })
    assert resp.status_code == 422


def test_approve_missing_asset_404(client: TestClient) -> None:
    assert client.post("/video-assets/nope/approve").status_code == 404
