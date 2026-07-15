import pytest
from fastapi.testclient import TestClient

from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.workflow import WorkflowStage, WorkflowTemplate
from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


def _template() -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id="standard_short_drama", version=1, name="标准短剧", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent", stage_type="EPISODE_LEVEL", executor="IntentExec",
                agent_type="PlanAgent", agent_policy_id="plan_v1",
            ),
        ],
    )


@pytest.fixture()
def client() -> TestClient:
    container = Container()
    container.register_template(_template())
    set_container(container)
    yield TestClient(create_app())
    reset_container()


def _create_project(client: TestClient) -> dict:
    resp = client.post(
        "/projects",
        json={
            "title": "逆袭人生", "genre": "都市", "synopsis": "翻身",
            "platform": "douyin", "target_duration_sec": 90, "aspect_ratio": "9:16",
            "total_episodes": 30,
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_create_project(client: TestClient) -> None:
    body = _create_project(client)
    assert body["id"]
    assert body["title"] == "逆袭人生"
    assert body["status"] == "draft"


def test_import_novel_and_plan_episodes(client: TestClient) -> None:
    project = _create_project(client)
    pid = project["id"]

    novel = client.post(
        f"/projects/{pid}/novel/import",
        json={"chapter_number": 1, "title": "第一章", "content": "正文", "summary": "梗概"},
    )
    assert novel.status_code == 201
    assert novel.json()["chapter_number"] == 1

    episodes = client.post(
        f"/projects/{pid}/episodes/plan",
        json={"episodes": [
            {"episode_number": 1, "title": "开端", "synopsis": "起"},
            {"episode_number": 2, "title": "发展", "synopsis": "承"},
        ]},
    )
    assert episodes.status_code == 201
    assert len(episodes.json()) == 2


def test_plan_episodes_duplicate_number_conflict(client: TestClient) -> None:
    project = _create_project(client)
    pid = project["id"]
    resp = client.post(
        f"/projects/{pid}/episodes/plan",
        json={"episodes": [
            {"episode_number": 1, "title": "a", "synopsis": ""},
            {"episode_number": 1, "title": "b", "synopsis": ""},
        ]},
    )
    assert resp.status_code == 409


def test_import_novel_missing_project_404(client: TestClient) -> None:
    resp = client.post(
        "/projects/missing/novel/import",
        json={"chapter_number": 1, "title": "x", "content": "y"},
    )
    assert resp.status_code == 404


def test_list_projects(client: TestClient) -> None:
    assert client.get("/projects").json() == []
    a = _create_project(client)
    b = _create_project(client)
    listed = client.get("/projects")
    assert listed.status_code == 200
    ids = {p["id"] for p in listed.json()}
    assert ids == {a["id"], b["id"]}


def test_get_project(client: TestClient) -> None:
    project = _create_project(client)
    resp = client.get(f"/projects/{project['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == project["id"]


def test_get_project_404(client: TestClient) -> None:
    assert client.get("/projects/missing").status_code == 404


def test_list_project_episodes(client: TestClient) -> None:
    project = _create_project(client)
    pid = project["id"]
    assert client.get(f"/projects/{pid}/episodes").json() == []
    client.post(
        f"/projects/{pid}/episodes/plan",
        json={"episodes": [
            {"episode_number": 1, "title": "开端", "synopsis": "起"},
            {"episode_number": 2, "title": "发展", "synopsis": "承"},
        ]},
    )
    eps = client.get(f"/projects/{pid}/episodes")
    assert eps.status_code == 200
    assert [e["episode_number"] for e in eps.json()] == [1, 2]


def test_list_project_episodes_missing_project_404(client: TestClient) -> None:
    assert client.get("/projects/missing/episodes").status_code == 404


def test_create_and_get_workflow_run(client: TestClient) -> None:
    project = _create_project(client)
    create = client.post(
        "/workflow-runs",
        json={"template_id": "standard_short_drama", "project_id": project["id"]},
    )
    assert create.status_code == 201
    run = create.json()
    assert run["status"] == "created"
    assert run["version"] == 0
    assert [s["stage_name"] for s in run["stages"]] == ["intent"]

    got = client.get(f"/workflow-runs/{run['id']}")
    assert got.status_code == 200
    assert got.json()["id"] == run["id"]


def test_create_workflow_run_is_idempotent(client: TestClient) -> None:
    project = _create_project(client)
    payload = {"template_id": "standard_short_drama", "project_id": project["id"], "episode_id": "e-1"}
    first = client.post("/workflow-runs", json=payload).json()
    second = client.post("/workflow-runs", json=payload).json()
    assert first["id"] == second["id"]


def test_create_workflow_run_unknown_template_404(client: TestClient) -> None:
    project = _create_project(client)
    resp = client.post(
        "/workflow-runs",
        json={"template_id": "unknown", "project_id": project["id"]},
    )
    assert resp.status_code == 404


def test_get_workflow_run_404(client: TestClient) -> None:
    assert client.get("/workflow-runs/missing").status_code == 404


def test_list_workflow_runs_with_filter(client: TestClient) -> None:
    project = _create_project(client)
    assert client.get("/workflow-runs").json() == []
    run = client.post(
        "/workflow-runs",
        json={"template_id": "standard_short_drama", "project_id": project["id"]},
    ).json()

    listed = client.get("/workflow-runs")
    assert listed.status_code == 200
    assert [r["id"] for r in listed.json()] == [run["id"]]

    by_project = client.get("/workflow-runs", params={"project_id": project["id"]})
    assert [r["id"] for r in by_project.json()] == [run["id"]]

    other = client.get("/workflow-runs", params={"project_id": "nope"})
    assert other.json() == []


def test_pause_created_run_conflict(client: TestClient) -> None:
    project = _create_project(client)
    run = client.post(
        "/workflow-runs",
        json={"template_id": "standard_short_drama", "project_id": project["id"]},
    ).json()
    # CREATED 状态不能直接 pause
    resp = client.post(f"/workflow-runs/{run['id']}/pause")
    assert resp.status_code == 409


def test_lock_artifact(client: TestClient) -> None:
    from manju.interfaces.api.container import get_container

    container = get_container()
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE, uri="storage://shot-1.png",
        owner_type="shot", owner_id="shot-1", created_by_step_run_id="step-1",
    )
    with container.uow:
        container.uow.artifacts.add(artifact)
        container.uow.commit()

    resp = client.post(f"/artifacts/{artifact.id}/lock")
    assert resp.status_code == 200
    assert resp.json()["status"] == "locked"


def test_lock_missing_artifact_404(client: TestClient) -> None:
    assert client.post("/artifacts/missing/lock").status_code == 404


def test_get_artifact(client: TestClient) -> None:
    from manju.interfaces.api.container import get_container

    container = get_container()
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE, uri="storage://shot-2.png",
        owner_type="shot", owner_id="shot-2", created_by_step_run_id="step-2",
    )
    with container.uow:
        container.uow.artifacts.add(artifact)
        container.uow.commit()

    resp = client.get(f"/artifacts/{artifact.id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == artifact.id
    assert resp.json()["uri"] == "storage://shot-2.png"


def test_get_artifact_404(client: TestClient) -> None:
    assert client.get("/artifacts/missing").status_code == 404
