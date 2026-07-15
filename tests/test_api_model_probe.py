"""单模型单接口调试 API 测试（§17.4）。"""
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


def test_probe_text_model_success(client: TestClient, container: Container) -> None:
    resp = client.post("/models/probe", json={
        "provider_id": "bailian", "model_id": "qwen-max", "modality": "text",
        "request_payload": {"prompt": "hi"}, "timeout": 30.0,
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["succeeded"] is True
    assert body["response_snapshot"]["text"].startswith("fake-llm:")
    assert body["request_snapshot"] == {"payload": {"prompt": "hi"}, "timeout": 30.0}
    assert body["authentication_error"] is None
    # 探测结果已暂存
    assert body["probe_id"] in container.probe_results


def test_probe_image_model_success(client: TestClient) -> None:
    resp = client.post("/models/probe", json={
        "provider_id": "jimeng", "model_id": "jimeng_t2i_v40", "modality": "image",
    })
    assert resp.status_code == 200
    assert resp.json()["response_snapshot"]["image_uri"].startswith("fake://image/")


def test_probe_invalid_modality_422(client: TestClient) -> None:
    resp = client.post("/models/probe", json={
        "provider_id": "bailian", "model_id": "qwen-max", "modality": "hologram",
    })
    assert resp.status_code == 422


def test_probe_missing_model_id_422(client: TestClient) -> None:
    resp = client.post("/models/probe", json={
        "provider_id": "bailian", "modality": "text",
    })
    assert resp.status_code == 422
