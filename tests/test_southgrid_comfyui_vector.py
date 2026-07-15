"""南格 / ComfyUI / 向量索引适配器单元测试。"""
import io
import json

import pytest

from manju.application.model_governance.gateways import GatewayRequest
from manju.application.vector_index import VectorRecord
from manju.infrastructure import comfyui_adapter, southgrid_adapter
from manju.infrastructure.comfyui_adapter import ComfyUIImageGateway
from manju.infrastructure.http_client import ProviderHTTPError
from manju.infrastructure.southgrid_adapter import SouthGridGateway
from manju.infrastructure.vector_index_adapter import (
    InMemoryVectorIndex,
    MilvusVectorIndex,
)


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


# --- SouthGrid ---

def test_southgrid_requires_credentials() -> None:
    with pytest.raises(ValueError, match="custcode"):
        SouthGridGateway(host="http://x", api_key="k", custcode="", componentcode="c")


def test_southgrid_invoke_sends_auth_headers(monkeypatch) -> None:
    captured = {}

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        captured["headers"] = {k.lower(): v for k, v in request.header_items()}
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return _Resp(json.dumps(
            {"choices": [{"message": {"content": "你好"}}]}
        ).encode())

    monkeypatch.setattr(southgrid_adapter.urllib.request, "urlopen", fake_urlopen)
    gw = SouthGridGateway(
        host="http://192.168.0.246:5030/ai-gateway/predict",
        api_key="key-1", custcode="1001", componentcode="0435",
    )
    result = gw.invoke(
        GatewayRequest(
            call_point_id="story.intent.analysis", provider_id="southgrid",
            model_id="Qwen3-32B", payload={"prompt": "讲故事", "task": "intent"},
        )
    )
    assert result.output["text"] == "你好"
    assert captured["headers"]["custcode"] == "1001"
    assert captured["headers"]["componentcode"] == "0435"
    assert captured["payload"]["input"] == "讲故事"
    assert "task" not in captured["payload"]


def test_southgrid_extracts_embedding(monkeypatch) -> None:
    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        return _Resp(json.dumps({"data": [{"embedding": [0.1, 0.2, 0.3]}]}).encode())

    monkeypatch.setattr(southgrid_adapter.urllib.request, "urlopen", fake_urlopen)
    gw = SouthGridGateway(host="http://x", api_key="k", custcode="c", componentcode="p")
    result = gw.invoke(
        GatewayRequest(
            call_point_id="embedding", provider_id="southgrid",
            model_id="bge-m3", payload={"input": "文本"},
        )
    )
    assert result.output["embedding"] == [0.1, 0.2, 0.3]


# --- ComfyUI ---

def test_comfyui_requires_workflow() -> None:
    gw = ComfyUIImageGateway(base_url="http://localhost:8188")
    with pytest.raises(ValueError, match="workflow"):
        gw.invoke(
            GatewayRequest(
                call_point_id="shot.image.generate", provider_id="comfyui",
                model_id="sdxl", payload={"prompt": "x"},
            )
        )


def test_comfyui_submit_and_poll(monkeypatch) -> None:
    state = {"polls": 0}

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        if request.get_method() == "POST":
            return _Resp(json.dumps({"prompt_id": "p-1"}).encode())
        state["polls"] += 1
        if state["polls"] < 2:
            return _Resp(json.dumps({}).encode())
        return _Resp(json.dumps(
            {"p-1": {"outputs": {"9": {"images": [{"filename": "out.png"}]}}}}
        ).encode())

    monkeypatch.setattr(comfyui_adapter.urllib.request, "urlopen", fake_urlopen)
    gw = ComfyUIImageGateway(base_url="http://localhost:8188", poll_interval=0)
    result = gw.invoke(
        GatewayRequest(
            call_point_id="shot.image.generate", provider_id="comfyui",
            model_id="sdxl", payload={"workflow": {"1": {"class_type": "x"}}},
        )
    )
    assert result.output["image_filenames"] == ["out.png"]
    assert state["polls"] == 2


# --- Vector index ---

def test_in_memory_vector_index_search_ranks_by_similarity() -> None:
    index = InMemoryVectorIndex()
    index.upsert("kb", [
        VectorRecord(id="a", vector=(1.0, 0.0)),
        VectorRecord(id="b", vector=(0.0, 1.0)),
        VectorRecord(id="c", vector=(0.9, 0.1)),
    ])
    hits = index.search("kb", (1.0, 0.0), top_k=2)
    assert [h.id for h in hits] == ["a", "c"]
    assert hits[0].score >= hits[1].score


def test_milvus_index_requires_address() -> None:
    with pytest.raises(ValueError, match="address"):
        MilvusVectorIndex(address="")
