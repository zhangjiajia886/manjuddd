"""图片知识库 §18.1 API 集成测试。

覆盖：图片上传入库、OCR、审核、以图搜图（仅审定/标签过滤）、失败图复盘反面规避、
image_generate 参考图注入。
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
    resp = client.post("/image-assets", json={
        "title": title, "image_type": "png", "uri": uri,
        "content_base64": _b64(content), "tags": tags or [],
    })
    assert resp.status_code == 201
    return resp.json()


def test_ingest_runs_ocr_and_creates_draft(client: TestClient) -> None:
    body = _ingest(client, "废土", "末世 废土 残垣", "s3://a.png")
    assert body["status"] == "draft"
    assert body["ocr_text"] == "末世 废土 残垣"
    assert body["has_embedding"] is True


def test_invalid_base64_returns_422(client: TestClient) -> None:
    resp = client.post("/image-assets", json={
        "title": "t", "image_type": "png", "uri": "u", "content_base64": "!!!notbase64",
    })
    assert resp.status_code == 422


def test_search_only_approved(client: TestClient) -> None:
    a = _ingest(client, "a", "AAA", "s3://a.png")
    _ingest(client, "b", "BBB", "s3://b.png")
    client.post(f"/image-assets/{a['id']}/approve")

    hits = client.post("/image-search", json={"content_base64": _b64("AAA")}).json()
    ids = {h["asset_id"] for h in hits}
    assert a["id"] in ids
    # 未审定的 b 不应命中
    assert all(h["title"] != "b" for h in hits)


def test_search_excludes_failure_cases(client: TestClient) -> None:
    a = _ingest(client, "a", "AAA", "s3://a.png")
    b = _ingest(client, "b", "BBB", "s3://b.png")
    client.post(f"/image-assets/{a['id']}/approve")
    client.post(f"/image-assets/{b['id']}/approve")
    # 把 a 记为失败图
    fc = client.post("/failure-case-images", json={
        "asset_id": a["id"], "reason": "手指畸形",
    })
    assert fc.status_code == 201

    hits = client.post("/image-search", json={
        "content_base64": _b64("AAA"), "exclude_failure_cases": True,
    }).json()
    ids = {h["asset_id"] for h in hits}
    assert a["id"] not in ids
    assert b["id"] in ids


def test_search_filters_by_tags(client: TestClient) -> None:
    a = _ingest(client, "a", "AAA", "s3://a.png", tags=["末世"])
    client.post(f"/image-assets/{a['id']}/approve")
    none_hit = client.post("/image-search", json={
        "content_base64": _b64("AAA"), "required_tags": ["机甲"],
    }).json()
    assert none_hit == []
    hit = client.post("/image-search", json={
        "content_base64": _b64("AAA"), "required_tags": ["末世"],
    }).json()
    assert len(hit) == 1


def test_reference_image_injection(client: TestClient) -> None:
    a = _ingest(client, "末世参考", "AAA", "s3://a.png", tags=["末世"])
    b = _ingest(client, "机甲参考", "BBB", "s3://b.png")
    client.post(f"/image-assets/{a['id']}/approve")
    client.post(f"/image-assets/{b['id']}/approve")

    resp = client.post("/image-references", json={
        "shot_id": "shot-1", "content_base64": _b64("AAA"), "top_k": 3,
    })
    assert resp.status_code == 200
    ctx = resp.json()
    assert ctx["stage_name"] == "image_generate"
    assert ctx["shot_id"] == "shot-1"
    assert any(r["uri"] == "s3://a.png" for r in ctx["references"])


def test_record_failure_for_missing_asset_404(client: TestClient) -> None:
    resp = client.post("/failure-case-images", json={
        "asset_id": "nope", "reason": "x",
    })
    assert resp.status_code == 404
