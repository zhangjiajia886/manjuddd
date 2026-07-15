"""§11.2/§11.3 知识库文件上传与关键词检索 API 测试。

覆盖 PDF/Word/Markdown/TXT 文件上传入库（按扩展名推断类型）、空文件与非法扩展名
拒绝，以及 /knowledge-search/keyword 关键词检索受 KnowledgePolicy 约束的命中行为。
"""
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


def _upload(client: TestClient, filename: str, content: bytes):
    return client.post(
        "/knowledge-sources/upload",
        files={"file": (filename, content, "application/octet-stream")},
    )


def test_upload_markdown_creates_source(client: TestClient) -> None:
    resp = _upload(
        client, "剧本规范.md",
        "# 标题\n\n第一段内容。\n\n第二段内容。".encode("utf-8"),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["doc_type"] == "markdown"
    assert body["title"] == "剧本规范.md"
    assert body["status"] == "draft"
    assert body["chunk_count"] >= 1


def test_upload_txt_creates_source(client: TestClient) -> None:
    resp = _upload(client, "notes.txt", b"hello world\n\nsecond paragraph")
    assert resp.status_code == 201
    assert resp.json()["doc_type"] == "txt"


def test_upload_pdf_doc_type_inferred(client: TestClient) -> None:
    resp = _upload(client, "manual.pdf", "PDF 占位文本内容。\n\n第二段。".encode("utf-8"))
    assert resp.status_code == 201
    assert resp.json()["doc_type"] == "pdf"


def test_upload_word_doc_type_inferred(client: TestClient) -> None:
    resp = _upload(client, "spec.docx", "Word 占位文本。\n\n段落二。".encode("utf-8"))
    assert resp.status_code == 201
    assert resp.json()["doc_type"] == "word"


def test_upload_rejects_unknown_extension(client: TestClient) -> None:
    resp = _upload(client, "image.png", b"binary")
    assert resp.status_code == 422


def test_upload_rejects_no_extension(client: TestClient) -> None:
    resp = _upload(client, "README", b"content")
    assert resp.status_code == 422


def test_upload_rejects_empty_file(client: TestClient) -> None:
    resp = _upload(client, "empty.txt", b"")
    assert resp.status_code == 422


def _seed_approved_source(client: TestClient, content: bytes, filename: str = "doc.txt") -> str:
    resp = _upload(client, filename, content)
    source_id = resp.json()["id"]
    client.post(f"/knowledge-sources/{source_id}/approve")
    return source_id


def test_keyword_search_hits_matching_chunk(client: TestClient) -> None:
    _seed_approved_source(
        client,
        "幻想冒险题材的开场钩子。\n\n反转结局的情绪释放设计。".encode("utf-8"),
    )
    resp = client.post(
        "/knowledge-search/keyword",
        json={"query": "反转", "stage_name": "storyboard", "approved_only": True},
    )
    assert resp.status_code == 200
    citations = resp.json()
    assert len(citations) >= 1
    assert any("反转" in c["snippet"] for c in citations)


def test_keyword_search_no_match_returns_empty(client: TestClient) -> None:
    _seed_approved_source(client, "只有这一段文字。\n\n另一段也无关。".encode("utf-8"))
    resp = client.post(
        "/knowledge-search/keyword",
        json={"query": "不存在的词", "stage_name": "storyboard"},
    )
    assert resp.status_code == 200
    assert resp.json() == []


def test_keyword_search_excludes_unapproved_when_approved_only(client: TestClient) -> None:
    # 上传但不审定
    _upload(client, "draft.txt", "草稿里的关键词命中。\n\n第二段。".encode("utf-8"))
    resp = client.post(
        "/knowledge-search/keyword",
        json={"query": "关键词", "stage_name": "storyboard", "approved_only": True},
    )
    assert resp.status_code == 200
    assert resp.json() == []


def test_keyword_search_includes_unapproved_when_not_approved_only(client: TestClient) -> None:
    _upload(client, "draft.txt", "草稿里的关键词命中。\n\n第二段。".encode("utf-8"))
    resp = client.post(
        "/knowledge-search/keyword",
        json={"query": "关键词", "stage_name": "storyboard", "approved_only": False},
    )
    assert resp.status_code == 200
    assert len(resp.json()) >= 1
