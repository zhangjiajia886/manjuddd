"""模型治理 §17.7 API 与集成测试。

覆盖测试项：
- 同一调用点可以比较不同模型输出。
- 试用结果可一键写入 WorkflowModelBinding。
- 历史 WorkflowRun 不受新绑定影响。
- Golden Case 可回放 / dry replay 不调用模型 / live replay 记录新 ModelInvocation。
"""
import pytest
from fastapi.testclient import TestClient

from manju.application.workflow_run_factory import WorkflowRunFactory
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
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
    c.model_call_points.add(ModelCallPoint.create(
        call_point_id="intent_classify", name="意图分析", modality=Modality.TEXT,
    ))
    for model_id, provider_id in [("qwen-max", "bailian"), ("claude-opus-4-6", "aipro")]:
        c.model_providers.add(ModelProvider.create(provider_id=provider_id, name=provider_id))
        c.model_capabilities.add(ModelCapability.create(
            model_id=model_id, provider_id=provider_id, modality=Modality.TEXT,
            output_types={OutputType.TEXT},
        ))


def test_compare_models_after_trial(client: TestClient) -> None:
    # 先跑批量试用产生 ModelInvocation
    client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "龙傲天穿越末世",
        "model_ids": ["qwen-max", "claude-opus-4-6"],
    })
    resp = client.get("/model-governance/intent_classify/compare")
    assert resp.status_code == 200
    rows = {r["model_id"]: r for r in resp.json()}
    assert set(rows) == {"qwen-max", "claude-opus-4-6"}
    assert len(rows["qwen-max"]["sample_outputs"]) >= 1
    assert rows["qwen-max"]["stats"]["total_calls"] == 1


def test_stats_and_scorecards_endpoints(client: TestClient) -> None:
    client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "x",
        "model_ids": ["qwen-max", "claude-opus-4-6"],
    })
    stats = client.get("/model-governance/intent_classify/stats").json()
    assert all(s["success_rate"] == 1.0 for s in stats)
    cards = client.get("/model-governance/intent_classify/scorecards").json()
    assert len(cards) == 2


def test_golden_case_dry_and_live_replay(client: TestClient, container: Container) -> None:
    # 创建黄金样本并固化基线
    created = client.post("/golden-cases", json={
        "call_point_id": "intent_classify", "name": "末世样本",
        "input_payload": {"prompt": "龙傲天穿越末世"},
        "baseline_output": {"text": "题材=末世"},
    })
    assert created.status_code == 201

    # dry replay 不调用模型
    dry = client.post("/golden-cases/replay", json={
        "call_point_id": "intent_classify", "mode": "dry",
    })
    assert dry.status_code == 200
    assert dry.json()[0]["model_invoked"] is False
    assert len(container.trial_invocation_service.invocations) == 0

    # live replay 记录新 ModelInvocation
    live = client.post("/golden-cases/replay", json={
        "call_point_id": "intent_classify", "mode": "live", "model_id": "qwen-max",
    })
    assert live.status_code == 200
    body = live.json()[0]
    assert body["model_invoked"] is True
    assert body["invocation_id"] is not None
    assert len(container.trial_invocation_service.invocations) == 1


def test_live_replay_without_model_id_422(client: TestClient) -> None:
    client.post("/golden-cases", json={
        "call_point_id": "intent_classify", "name": "s", "input_payload": {"prompt": "x"},
    })
    resp = client.post("/golden-cases/replay", json={
        "call_point_id": "intent_classify", "mode": "live",
    })
    assert resp.status_code == 422


def test_prompt_ab_test_endpoint(client: TestClient) -> None:
    resp = client.post("/prompt-ab-tests", json={
        "call_point_id": "intent_classify", "model_id": "qwen-max",
        "variant_a": {"template_id": "intent", "version": 1, "body": "简洁：{{text}}"},
        "variant_b": {"template_id": "intent", "version": 2, "body": "详细：{{text}}"},
        "inputs": [{"text": "末世"}, {"text": "校园"}],
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["variant_a"]["total"] == 2
    assert body["variant_b"]["total"] == 2


def test_select_default_model_with_policy(client: TestClient) -> None:
    client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "x",
        "model_ids": ["qwen-max", "claude-opus-4-6"],
    })
    resp = client.post("/model-governance/intent_classify/select-default", json={
        "min_success_rate": 0.5,
        "quality_scores": {"qwen-max": 6.0, "claude-opus-4-6": 9.0},
        "weights": {"quality": 1.0, "stability": 1.0},
    })
    assert resp.status_code == 200
    assert resp.json()["model_id"] == "claude-opus-4-6"


def test_select_default_returns_409_when_policy_unmet(client: TestClient) -> None:
    client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "x", "model_ids": ["qwen-max"],
    })
    resp = client.post("/model-governance/intent_classify/select-default", json={
        "latency_budget_ms": 0.0001,
    })
    assert resp.status_code == 409


def test_trial_selection_writes_workflow_binding_isolating_history(
    client: TestClient, container: Container
) -> None:
    """试用结果一键写入默认绑定后，历史 WorkflowRun 的绑定快照不受影响。"""
    # 历史：用旧默认绑定（qwen-max）固化一个 WorkflowRun 快照
    call_point = container.model_call_points.get("intent_classify")
    old_provider = container.model_providers.get("bailian")
    old_capability = container.model_capabilities.get_for_model("bailian", "qwen-max")
    old_binding = ModelBinding.create(call_point, old_provider, old_capability, is_default=True)
    factory = WorkflowRunFactory()
    factory.register_binding(old_binding)
    historical_snapshot = factory.default_bindings["intent_classify"].snapshot()
    assert historical_snapshot["model_id"] == "qwen-max"

    # 试用后一键写入新默认绑定（claude）
    run = client.post("/model-trials/run", json={
        "call_point_id": "intent_classify", "input_text": "x",
        "model_ids": ["qwen-max", "claude-opus-4-6"],
    }).json()
    sid = run["session_id"]
    client.post(f"/model-trials/{sid}/score", json={"model_id": "claude-opus-4-6", "score": 9.0})
    client.post(f"/model-trials/{sid}/score", json={"model_id": "qwen-max", "score": 5.0})
    sel = client.post(f"/model-trials/{sid}/select", json={"write_binding": True})
    assert sel.json()["binding_written"] is True

    # 新默认绑定已切换为 claude
    new_default = container.model_bindings.find_default_for_call_point("intent_classify")
    assert new_default.model_id == "claude-opus-4-6"
    # 历史快照仍为 qwen-max，不受新绑定影响
    assert historical_snapshot["model_id"] == "qwen-max"
