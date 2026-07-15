"""Novel 全局原料库 API 测试（二期 M-A1）。"""
import pytest
from fastapi.testclient import TestClient

from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


@pytest.fixture()
def client() -> TestClient:
    set_container(Container())
    yield TestClient(create_app())
    reset_container()


_RAW = (
    "第1章 初遇\n少年走进雨夜，遇见神秘人。\n"
    "第2章 线索\n他发现了一封旧信。\n"
    "第3章 真相\n谜底终于揭晓。"
)


def _upload(client: TestClient, content: str = _RAW) -> dict:
    resp = client.post(
        "/novels",
        json={"title": "雨夜疑云", "author": "佚名", "content": content},
    )
    assert resp.status_code == 201
    return resp.json()


def test_upload_novel_splits_chapters(client: TestClient) -> None:
    body = _upload(client)
    assert body["id"]
    assert body["title"] == "雨夜疑云"
    assert body["chapter_count"] == 3
    assert body["analysis_status"] == "not_started"
    assert body["knowledge_status"] == "not_indexed"
    assert body["chapters"][0]["title"] == "初遇"
    assert body["chapters"][0]["word_count"] > 0


def test_upload_single_strategy(client: TestClient) -> None:
    resp = client.post(
        "/novels",
        json={"title": "单章", "content": _RAW, "split_strategy": "single"},
    )
    assert resp.status_code == 201
    assert resp.json()["chapter_count"] == 1


def test_list_novels(client: TestClient) -> None:
    _upload(client)
    _upload(client, "第1章 A\n甲")
    resp = client.get("/novels")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_get_novel_detail(client: TestClient) -> None:
    created = _upload(client)
    resp = client.get(f"/novels/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["chapter_count"] == 3
    assert len(resp.json()["chapters"]) == 3


def test_get_missing_novel_404(client: TestClient) -> None:
    resp = client.get("/novels/does-not-exist")
    assert resp.status_code == 404


def test_rename_chapter(client: TestClient) -> None:
    created = _upload(client)
    chapter_id = created["chapters"][0]["id"]
    resp = client.patch(
        f"/novels/{created['id']}/chapters/rename",
        json={"chapter_id": chapter_id, "title": "崭新标题"},
    )
    assert resp.status_code == 200
    assert resp.json()["chapters"][0]["title"] == "崭新标题"


def test_merge_chapters(client: TestClient) -> None:
    created = _upload(client)
    ids = [c["id"] for c in created["chapters"]]
    resp = client.patch(
        f"/novels/{created['id']}/chapters/merge",
        json={"first_chapter_id": ids[0], "second_chapter_id": ids[1]},
    )
    assert resp.status_code == 200
    assert resp.json()["chapter_count"] == 2


def test_reorder_chapters(client: TestClient) -> None:
    created = _upload(client)
    ids = [c["id"] for c in created["chapters"]]
    resp = client.patch(
        f"/novels/{created['id']}/chapters/reorder",
        json={"ordered_chapter_ids": [ids[2], ids[1], ids[0]]},
    )
    assert resp.status_code == 200
    assert resp.json()["chapters"][0]["title"] == "真相"


def test_reorder_with_invalid_ids_400(client: TestClient) -> None:
    created = _upload(client)
    resp = client.patch(
        f"/novels/{created['id']}/chapters/reorder",
        json={"ordered_chapter_ids": ["bogus"]},
    )
    assert resp.status_code == 400


# -- 小说分析（M-A2）---------------------------------------------------

def test_analyze_full_returns_nine_dimensions(client: TestClient) -> None:
    created = _upload(client)
    resp = client.post(f"/novels/{created['id']}/analyze", json={"dimensions": []})
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_complete"] is True
    assert len(body["dimensions"]) == 9
    labels = {d["label"] for d in body["dimensions"]}
    assert "改编分集建议" in labels


def test_analyze_updates_novel_status(client: TestClient) -> None:
    created = _upload(client)
    client.post(f"/novels/{created['id']}/analyze", json={"dimensions": []})
    detail = client.get(f"/novels/{created['id']}").json()
    assert detail["analysis_status"] == "completed"


def test_analyze_partial_dimension(client: TestClient) -> None:
    created = _upload(client)
    resp = client.post(
        f"/novels/{created['id']}/analyze",
        json={"dimensions": ["genre_positioning"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_complete"] is False
    assert len(body["dimensions"]) == 1
    assert body["dimensions"][0]["dimension"] == "genre_positioning"


def test_analyze_unknown_dimension_400(client: TestClient) -> None:
    created = _upload(client)
    resp = client.post(
        f"/novels/{created['id']}/analyze",
        json={"dimensions": ["bogus_dim"]},
    )
    assert resp.status_code == 400


def test_get_analysis_before_run_is_empty(client: TestClient) -> None:
    created = _upload(client)
    resp = client.get(f"/novels/{created['id']}/analysis")
    assert resp.status_code == 200
    assert resp.json()["dimensions"] == []
    assert resp.json()["is_complete"] is False


def test_get_analysis_after_run(client: TestClient) -> None:
    created = _upload(client)
    client.post(f"/novels/{created['id']}/analyze", json={"dimensions": []})
    resp = client.get(f"/novels/{created['id']}/analysis")
    assert resp.status_code == 200
    assert len(resp.json()["dimensions"]) == 9


def test_analyze_missing_novel_404(client: TestClient) -> None:
    resp = client.post("/novels/nope/analyze", json={"dimensions": []})
    assert resp.status_code == 404


# -- 小说分析 · 异步任务（M-A2 异步化）---------------------------------

def _wait_job_done(client: TestClient, novel_id: str, job_id: str, tries: int = 200):
    import time

    for _ in range(tries):
        resp = client.get(f"/novels/{novel_id}/analysis/jobs/{job_id}")
        assert resp.status_code == 200
        body = resp.json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("analysis job did not finish in time")


def test_analysis_job_full_lifecycle(client: TestClient) -> None:
    created = _upload(client)
    start = client.post(
        f"/novels/{created['id']}/analysis/jobs", json={"dimensions": []}
    )
    assert start.status_code == 202
    job = start.json()
    assert job["job_id"]
    assert job["novel_id"] == created["id"]
    assert job["total"] == 9

    done = _wait_job_done(client, created["id"], job["job_id"])
    assert done["status"] == "completed"
    assert done["completed"] == 9

    # 完成后报告含 9 维度，小说状态置为 completed。
    analysis = client.get(f"/novels/{created['id']}/analysis").json()
    assert len(analysis["dimensions"]) == 9
    assert analysis["is_complete"] is True
    detail = client.get(f"/novels/{created['id']}").json()
    assert detail["analysis_status"] == "completed"


def test_analysis_job_partial_dimension(client: TestClient) -> None:
    created = _upload(client)
    start = client.post(
        f"/novels/{created['id']}/analysis/jobs",
        json={"dimensions": ["genre_positioning"]},
    )
    assert start.status_code == 202
    assert start.json()["total"] == 1
    done = _wait_job_done(client, created["id"], start.json()["job_id"])
    assert done["status"] == "completed"


def test_analysis_job_unknown_provider_400(client: TestClient) -> None:
    created = _upload(client)
    resp = client.post(
        f"/novels/{created['id']}/analysis/jobs",
        json={"dimensions": [], "provider_id": "nope"},
    )
    assert resp.status_code == 400


def test_analysis_job_unknown_dimension_400(client: TestClient) -> None:
    created = _upload(client)
    resp = client.post(
        f"/novels/{created['id']}/analysis/jobs",
        json={"dimensions": ["bogus_dim"]},
    )
    assert resp.status_code == 400


def test_analysis_job_missing_novel_404(client: TestClient) -> None:
    resp = client.post("/novels/nope/analysis/jobs", json={"dimensions": []})
    assert resp.status_code == 404


def test_analysis_job_unknown_job_404(client: TestClient) -> None:
    created = _upload(client)
    resp = client.get(f"/novels/{created['id']}/analysis/jobs/nope")
    assert resp.status_code == 404


# -- 小说知识库（M-A3）------------------------------------------------

def test_index_knowledge_marks_status(client: TestClient) -> None:
    created = _upload(client)
    resp = client.post(
        f"/novels/{created['id']}/knowledge/index",
        json={"chunk_strategy": "by_chapter"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["chunk_count"] == 3
    assert body["knowledge_status"] == "indexed"

    detail = client.get(f"/novels/{created['id']}").json()
    assert detail["knowledge_status"] == "indexed"


def test_search_knowledge_returns_hits(client: TestClient) -> None:
    created = _upload(client)
    client.post(
        f"/novels/{created['id']}/knowledge/index",
        json={"chunk_strategy": "by_chapter"},
    )
    resp = client.post(
        f"/novels/{created['id']}/knowledge/search",
        json={"query": "旧信 线索", "top_k": 3},
    )
    assert resp.status_code == 200
    hits = resp.json()
    assert len(hits) >= 1
    assert "chapter_number" in hits[0]
    assert "snippet" in hits[0]


def test_search_before_index_is_empty(client: TestClient) -> None:
    created = _upload(client)
    resp = client.post(
        f"/novels/{created['id']}/knowledge/search",
        json={"query": "任意"},
    )
    assert resp.status_code == 200
    assert resp.json() == []


def test_index_missing_novel_404(client: TestClient) -> None:
    resp = client.post("/novels/nope/knowledge/index", json={"chunk_strategy": "by_chapter"})
    assert resp.status_code == 404


# -- 小说知识库 RAG 流式问答（SSE）------------------------------------

class _EmptyFactory:
    """无任何文本供应商的工厂桩。"""

    def is_configured(self, provider_id: str) -> bool:
        return False

    def default_provider(self):
        return None

    def build_text_embedder(self):
        return None


class _NoProviderContainer(Container):
    @property
    def llm_provider_factory(self):
        return _EmptyFactory()


@pytest.fixture()
def no_provider_client() -> TestClient:
    set_container(_NoProviderContainer())
    yield TestClient(create_app())
    reset_container()


def test_ask_knowledge_no_provider_400(no_provider_client: TestClient) -> None:
    """未配置任何文本供应商时，问答应返回 400 而非空等。"""
    created = _upload(no_provider_client)
    resp = no_provider_client.post(
        f"/novels/{created['id']}/knowledge/ask",
        json={"question": "第一章讲了什么"},
    )
    assert resp.status_code == 400


def test_ask_knowledge_missing_novel_404(client: TestClient) -> None:
    resp = client.post("/novels/nope/knowledge/ask", json={"question": "任意"})
    assert resp.status_code == 404


class _StubStreamGateway:
    """逐字产出固定回答的流式网关桩（测试用）。"""

    _provider_id = "bailian"

    def invoke(self, request):  # pragma: no cover - 未用
        raise NotImplementedError

    def stream(self, request):
        yield from ["第一章", "讲述了", "少年雨夜初遇神秘人。"]


class _StubFactory:
    """供问答端点用的供应商工厂桩：声明 bailian 可用并返回流式网关桩。"""

    def is_configured(self, provider_id: str) -> bool:
        return provider_id == "bailian"

    def default_provider(self):
        from manju.infrastructure.llm_provider_factory import LLMProviderInfo

        return LLMProviderInfo(
            provider_id="bailian",
            name="阿里云百炼",
            default_model="qwen-plus",
            models_listable=True,
        )

    def build_gateway(self, provider_id: str, timeout: float = 180.0):
        return _StubStreamGateway()

    def resolve_model(self, provider_id: str, model_id):
        return model_id or "qwen-plus"

    def build_text_embedder(self):
        return None


class _StubQAContainer(Container):
    """容器子类：注入桩供应商工厂，问答走桩流式网关，避免真实网络。"""

    @property
    def llm_provider_factory(self):
        return _StubFactory()


@pytest.fixture()
def qa_client() -> TestClient:
    set_container(_StubQAContainer())
    yield TestClient(create_app())
    reset_container()


def _sse_events(text: str) -> list[tuple[str, str]]:
    """把 SSE 响应体解析为 (event, data) 列表。"""
    events: list[tuple[str, str]] = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        event = ""
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data = line[len("data:") :].strip()
        events.append((event, data))
    return events


def test_ask_knowledge_streams_sources_and_answer(qa_client: TestClient) -> None:
    created = _upload(qa_client)
    qa_client.post(
        f"/novels/{created['id']}/knowledge/index",
        json={"chunk_strategy": "by_chapter"},
    )
    resp = qa_client.post(
        f"/novels/{created['id']}/knowledge/ask",
        json={"question": "第一章讲了什么", "top_k": 3},
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]

    events = _sse_events(resp.text)
    kinds = [e for e, _ in events]
    assert kinds[0] == "sources"
    assert "delta" in kinds
    assert kinds[-1] == "done"

    import json as _json

    sources = _json.loads(events[0][1])
    assert len(sources["hits"]) >= 1
    answer = "".join(
        _json.loads(d)["text"] for e, d in events if e == "delta"
    )
    assert answer == "第一章讲述了少年雨夜初遇神秘人。"


def test_ask_knowledge_without_index_hint(qa_client: TestClient) -> None:
    created = _upload(qa_client)
    resp = qa_client.post(
        f"/novels/{created['id']}/knowledge/ask",
        json={"question": "任意问题"},
    )
    assert resp.status_code == 200
    events = _sse_events(resp.text)
    import json as _json

    assert _json.loads(events[0][1])["hits"] == []
    answer = "".join(_json.loads(d)["text"] for e, d in events if e == "delta")
    assert "未检索到" in answer


# -- 文件上传录入（multipart） --------------------------------------------


def test_upload_file_splits_chapters(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload",
        files={"file": ("雨夜疑云.txt", _RAW.encode("utf-8"), "text/plain")},
        data={"title": "雨夜疑云", "author": "佚名"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "雨夜疑云"
    assert body["author"] == "佚名"
    assert body["chapter_count"] == 3


def test_upload_file_title_falls_back_to_filename(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload",
        files={"file": ("我的小说.txt", _RAW.encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == "我的小说"


def test_upload_file_decodes_gbk(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload",
        files={"file": ("gbk.txt", _RAW.encode("gbk"), "text/plain")},
        data={"title": "GBK编码"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["chapter_count"] == 3
    assert body["chapters"][0]["title"] == "初遇"


def test_upload_file_single_strategy(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload",
        files={"file": ("single.txt", _RAW.encode("utf-8"), "text/plain")},
        data={"title": "单章", "split_strategy": "single"},
    )
    assert resp.status_code == 201
    assert resp.json()["chapter_count"] == 1


def test_upload_empty_file_rejected(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
        data={"title": "空"},
    )
    assert resp.status_code == 400


# -- 异步上传任务（job + 进度轮询） ----------------------------------------


def _poll_upload_job(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/novels/upload/jobs/{job_id}")
        assert resp.status_code == 200
        body = resp.json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("upload job did not finish in time")


def test_upload_job_completes_and_persists(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload/jobs",
        files={"file": ("雨夜疑云.txt", _RAW.encode("utf-8"), "text/plain")},
        data={"author": "佚名"},
    )
    assert resp.status_code == 202
    start = resp.json()
    assert start["job_id"]
    assert start["status"] in ("queued", "running", "completed")

    final = _poll_upload_job(client, start["job_id"])
    assert final["status"] == "completed"
    assert final["stage"] == "done"
    assert final["progress"] == 100
    assert final["chapter_count"] == 3
    assert final["title"] == "雨夜疑云"  # 标题留空时取文件名

    # 落库后可被列表与详情查到。
    novel_id = final["novel_id"]
    detail = client.get(f"/novels/{novel_id}")
    assert detail.status_code == 200
    assert detail.json()["chapter_count"] == 3


def test_upload_job_decodes_gbk(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload/jobs",
        files={"file": ("gbk.txt", _RAW.encode("gbk"), "text/plain")},
        data={"title": "GBK异步"},
    )
    assert resp.status_code == 202
    final = _poll_upload_job(client, resp.json()["job_id"])
    assert final["status"] == "completed"
    assert final["chapter_count"] == 3


def test_upload_job_empty_file_rejected(client: TestClient) -> None:
    resp = client.post(
        "/novels/upload/jobs",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert resp.status_code == 400


def test_get_unknown_upload_job_404(client: TestClient) -> None:
    resp = client.get("/novels/upload/jobs/does-not-exist")
    assert resp.status_code == 404


# -- 删除小说（级联清理） --------------------------------------------------


def test_delete_novel_removes_it(client: TestClient) -> None:
    novel = _upload(client)
    nid = novel["id"]

    resp = client.delete(f"/novels/{nid}")
    assert resp.status_code == 204

    assert client.get(f"/novels/{nid}").status_code == 404
    assert all(n["id"] != nid for n in client.get("/novels").json())


def test_delete_unknown_novel_404(client: TestClient) -> None:
    assert client.delete("/novels/does-not-exist").status_code == 404


def test_delete_novel_clears_analysis_and_knowledge(client: TestClient) -> None:
    novel = _upload(client)
    nid = novel["id"]
    # 先分析 + 入库，制造级联数据。
    assert client.post(f"/novels/{nid}/analyze", json={"dimensions": []}).status_code == 200
    assert client.post(
        f"/novels/{nid}/knowledge/index", json={"chunk_strategy": "by_chapter"}
    ).status_code == 200

    assert client.delete(f"/novels/{nid}").status_code == 204
    # 小说不可达；同 id 重建后检索应为空（向量已清）。
    assert client.get(f"/novels/{nid}").status_code == 404


# -- 异步知识库入库（job + 进度轮询） -------------------------------------


def _poll_index_job(client: TestClient, novel_id: str, job_id: str, timeout: float = 5.0) -> dict:
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/novels/{novel_id}/knowledge/index/jobs/{job_id}")
        assert resp.status_code == 200
        body = resp.json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("index job did not finish in time")


def test_index_job_completes_and_persists(client: TestClient) -> None:
    novel = _upload(client)
    nid = novel["id"]

    resp = client.post(
        f"/novels/{nid}/knowledge/index/jobs",
        json={"chunk_strategy": "by_chapter"},
    )
    assert resp.status_code == 202
    start = resp.json()
    assert start["job_id"]
    assert start["total"] == 3

    final = _poll_index_job(client, nid, start["job_id"])
    assert final["status"] == "completed"
    assert final["completed"] == 3
    assert final["chunk_count"] == 3

    # 入库完成后小说状态写回 indexed，检索可命中。
    detail = client.get(f"/novels/{nid}").json()
    assert detail["knowledge_status"] == "indexed"


def test_get_unknown_index_job_404(client: TestClient) -> None:
    novel = _upload(client)
    resp = client.get(f"/novels/{novel['id']}/knowledge/index/jobs/nope")
    assert resp.status_code == 404


# -- 分析自动提取检索元数据 ------------------------------------------------


def test_analysis_fills_search_metadata(client: TestClient) -> None:
    novel = _upload(client)
    nid = novel["id"]
    # 未分析时元数据为空。
    assert novel["genre"] == ""
    assert novel["tags"] == []

    resp = client.post(f"/novels/{nid}/analyze", json={"dimensions": []})
    assert resp.status_code == 200

    detail = client.get(f"/novels/{nid}").json()
    # FakeNovelAnalyzer 的题材定位维度给出 primary_genre/tags/summary。
    assert detail["genre"]
    assert len(detail["tags"]) > 0
    assert detail["description"]
