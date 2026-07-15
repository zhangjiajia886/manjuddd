"""批量模型评测 API 测试（§17.3）。"""
import pytest
from fastapi.testclient import TestClient

from manju.domain.model_governance.callpoint import ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


@pytest.fixture()
def container() -> Container:
    c = Container()
    _seed(c)
    set_container(c)
    yield c
    reset_container()


@pytest.fixture()
def client(container: Container) -> TestClient:
    return TestClient(create_app())


def _seed(c: Container) -> None:
    call_point = ModelCallPoint.create(
        call_point_id="intent_classify", name="意图分析", modality=Modality.TEXT,
    )
    c.model_call_points.add(call_point)
    for model_id, provider_id in [("qwen-max", "bailian"), ("claude-opus-4-6", "aipro")]:
        c.model_providers.add(ModelProvider.create(provider_id=provider_id, name=provider_id))
        c.model_capabilities.add(ModelCapability.create(
            model_id=model_id, provider_id=provider_id, modality=Modality.TEXT,
            output_types={OutputType.TEXT},
        ))


def test_run_trial_returns_results(client: TestClient, container: Container) -> None:
    resp = client.post("/model-trials/run", json={
        "call_point_id": "intent_classify",
        "input_text": "龙傲天穿越末世",
        "model_ids": ["qwen-max", "claude-opus-4-6"],
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["call_point_id"] == "intent_classify"
    assert len(body["results"]) == 2
    assert all(r["succeeded"] for r in body["results"])
    # 会话已暂存于容器
    assert body["session_id"] in container.trial_sessions
    # 每个模型同步生成 ModelInvocation
    assert len(container.trial_invocation_service.invocations) == 2


def test_run_trial_unknown_call_point_404(client: TestClient) -> None:
    resp = client.post("/model-trials/run", json={
        "call_point_id": "ghost", "input_text": "x", "model_ids": ["qwen-max"],
    })
    assert resp.status_code == 404


def test_run_trial_unroutable_model_marked_failed(client: TestClient) -> None:
    resp = client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "x",
        "model_ids": ["qwen-max", "ghost-model"],
    })
    assert resp.status_code == 201
    results = {r["model_id"]: r for r in resp.json()["results"]}
    assert results["ghost-model"]["succeeded"] is False
    assert results["qwen-max"]["succeeded"] is True


def test_manual_score_then_select_writes_binding(client: TestClient, container: Container) -> None:
    run = client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "x",
        "model_ids": ["qwen-max", "claude-opus-4-6"],
    }).json()
    sid = run["session_id"]

    client.post(f"/model-trials/{sid}/score", json={"model_id": "qwen-max", "score": 7.0})
    scored = client.post(
        f"/model-trials/{sid}/score", json={"model_id": "claude-opus-4-6", "score": 9.0}
    ).json()
    assert scored["ranked_model_ids"][0] == "claude-opus-4-6"

    sel = client.post(f"/model-trials/{sid}/select", json={"write_binding": True})
    assert sel.status_code == 200
    body = sel.json()
    assert body["model_id"] == "claude-opus-4-6"
    assert body["binding_written"] is True
    # 决策与默认绑定均已落地
    assert body["decision_id"] in container.selection_decisions
    default = container.model_bindings.find_default_for_call_point("intent_classify")
    assert default is not None
    assert default.model_id == "claude-opus-4-6"


def test_score_unknown_model_404(client: TestClient) -> None:
    sid = client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "x", "model_ids": ["qwen-max"],
    }).json()["session_id"]
    resp = client.post(f"/model-trials/{sid}/score", json={"model_id": "nope", "score": 5.0})
    assert resp.status_code == 404


def test_select_on_unknown_session_404(client: TestClient) -> None:
    assert client.post("/model-trials/missing/select", json={}).status_code == 404
