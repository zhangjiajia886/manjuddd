import pytest
from fastapi.testclient import TestClient

from manju.application.stage_executor import FakeStageExecutor
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.callpoint import ModelCallPoint
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.workflow import WorkflowStage, WorkflowTemplate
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


# ---------------------------------------------------------------------------
# Model Governance
# ---------------------------------------------------------------------------

def _seed_call_point_and_models(container: Container) -> None:
    container.model_call_points.add(
        ModelCallPoint.create(
            call_point_id="story.intent.analysis", name="意图分析", modality=Modality.TEXT,
        )
    )
    container.model_providers.add(ModelProvider.create(provider_id="bailian", name="百炼"))
    container.model_capabilities.add(
        ModelCapability.create(
            model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
            output_types={OutputType.TEXT, OutputType.JSON}, supports_structured_output=True,
        )
    )


def test_list_call_points_initially_without_default_binding(
    client: TestClient, container: Container
) -> None:
    _seed_call_point_and_models(container)
    resp = client.get("/model-call-points")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["call_point_id"] == "story.intent.analysis"
    assert body[0]["default_binding"] is None


def test_put_model_binding_sets_default(client: TestClient, container: Container) -> None:
    _seed_call_point_and_models(container)
    resp = client.put(
        "/model-bindings/story.intent.analysis",
        json={"provider_id": "bailian", "model_id": "qwen", "is_default": True},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider_id"] == "bailian"
    assert body["model_id"] == "qwen"
    assert body["is_default"] is True

    listed = client.get("/model-call-points").json()
    assert listed[0]["default_binding"]["model_id"] == "qwen"


def test_put_binding_unknown_call_point_404(client: TestClient, container: Container) -> None:
    _seed_call_point_and_models(container)
    resp = client.put(
        "/model-bindings/unknown",
        json={"provider_id": "bailian", "model_id": "qwen"},
    )
    assert resp.status_code == 404


def test_put_binding_unknown_provider_404(client: TestClient, container: Container) -> None:
    _seed_call_point_and_models(container)
    resp = client.put(
        "/model-bindings/story.intent.analysis",
        json={"provider_id": "ghost", "model_id": "qwen"},
    )
    assert resp.status_code == 404


def test_put_binding_modality_mismatch_422(client: TestClient, container: Container) -> None:
    # 调用点要求 IMAGE，但能力只支持 TEXT -> 领域校验失败 -> 422
    container.model_call_points.add(
        ModelCallPoint.create(
            call_point_id="image.shot.generate", name="出图", modality=Modality.IMAGE,
        )
    )
    container.model_providers.add(ModelProvider.create(provider_id="bailian", name="百炼"))
    container.model_capabilities.add(
        ModelCapability.create(
            model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
            output_types={OutputType.TEXT},
        )
    )
    resp = client.put(
        "/model-bindings/image.shot.generate",
        json={"provider_id": "bailian", "model_id": "qwen"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Drive next
# ---------------------------------------------------------------------------

def _template() -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id="standard_short_drama", version=1, name="标准短剧", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent", stage_type="EPISODE_LEVEL", executor="IntentExec",
                agent_type="PlanAgent", agent_policy_id="plan_v1",
            ),
            WorkflowStage(
                stage_name="storyboard", stage_type="EPISODE_LEVEL", executor="SbExec",
                agent_type="SbAgent", agent_policy_id="sb_v1", depends_on=("intent",),
            ),
        ],
    )


def _create_run(client: TestClient) -> dict:
    project = client.post(
        "/projects",
        json={
            "title": "x", "genre": "都市", "synopsis": "",
            "platform": "douyin", "target_duration_sec": 90, "total_episodes": 10,
        },
    ).json()
    return client.post(
        "/workflow-runs",
        json={"template_id": "standard_short_drama", "project_id": project["id"]},
    ).json()


def test_drive_next_without_executor_returns_409(client: TestClient, container: Container) -> None:
    container.register_template(_template())
    run = _create_run(client)
    resp = client.post(f"/workflow-runs/{run['id']}/next")
    assert resp.status_code == 409


def test_drive_next_completes_when_no_approval(client: TestClient, container: Container) -> None:
    container.register_template(_template())
    container.stage_executors.register(FakeStageExecutor(stage_name="intent"))
    container.stage_executors.register(FakeStageExecutor(stage_name="storyboard"))
    run = _create_run(client)

    resp = client.post(f"/workflow-runs/{run['id']}/next")
    assert resp.status_code == 200
    assert resp.json()["status"] == "completed"

    events = client.get(f"/workflow-runs/{run['id']}/events").json()
    types = [e["event_type"] for e in events]
    assert "stage.progress" in types
    assert "workflow.completed" in types


def test_drive_next_waits_for_approval(client: TestClient, container: Container) -> None:
    container.register_template(_template())
    container.stage_executors.register(FakeStageExecutor(stage_name="intent"))
    container.stage_executors.register(
        FakeStageExecutor(stage_name="storyboard", requires_approval=True)
    )
    run = _create_run(client)

    resp = client.post(f"/workflow-runs/{run['id']}/next")
    assert resp.status_code == 200
    assert resp.json()["status"] == "waiting_approval"

    events = client.get(f"/workflow-runs/{run['id']}/events").json()
    types = [e["event_type"] for e in events]
    assert "approval.requested" in types
