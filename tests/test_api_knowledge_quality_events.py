import pytest
from fastapi.testclient import TestClient

from manju.domain.artifact import Artifact, ArtifactType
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
# Quality Reviews
# ---------------------------------------------------------------------------

def _seed_artifact(container: Container, owner_type: str = "shot") -> Artifact:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE, uri="storage://shot-1.png",
        owner_type=owner_type, owner_id="run-1", created_by_step_run_id="step-1",
    )
    with container.uow:
        container.uow.artifacts.add(artifact)
        container.uow.commit()
    return artifact


def test_create_quality_review(client: TestClient, container: Container) -> None:
    artifact = _seed_artifact(container)
    resp = client.post(
        "/quality-reviews",
        json={
            "artifact_id": artifact.id,
            "source": "reviewer_score",
            "reviewer_id": "u-1",
            "comment": "ok",
            "metric_scores": [
                {"metric": "character_consistency", "score": 0.9},
                {"metric": "face_quality", "score": 0.8},
            ],
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["artifact_id"] == artifact.id
    assert body["metric_scores"]["character_consistency"] == 0.9


def test_create_quality_review_missing_artifact_404(client: TestClient) -> None:
    resp = client.post(
        "/quality-reviews",
        json={"artifact_id": "missing", "source": "reviewer_score"},
    )
    assert resp.status_code == 404


def test_create_quality_review_invalid_source_422(client: TestClient, container: Container) -> None:
    artifact = _seed_artifact(container)
    resp = client.post(
        "/quality-reviews",
        json={"artifact_id": artifact.id, "source": "bogus"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Knowledge
# ---------------------------------------------------------------------------

def _create_source(client: TestClient, tags: list[str] | None = None) -> dict:
    resp = client.post(
        "/knowledge-sources",
        json={"title": "设定集", "doc_type": "txt", "tags": tags or ["lore"]},
    )
    assert resp.status_code == 201
    return resp.json()


def test_create_and_ingest_knowledge_source(client: TestClient) -> None:
    source = _create_source(client)
    assert source["status"] == "draft"
    assert source["chunk_count"] == 0

    ingest = client.post(
        f"/knowledge-sources/{source['id']}/ingest",
        json={"content": "第一段设定。\n\n第二段设定。"},
    )
    assert ingest.status_code == 200
    assert ingest.json()["chunk_count"] == 2


def test_ingest_missing_source_404(client: TestClient) -> None:
    resp = client.post(
        "/knowledge-sources/missing/ingest", json={"content": "x"}
    )
    assert resp.status_code == 404


def test_create_source_invalid_doc_type_422(client: TestClient) -> None:
    resp = client.post(
        "/knowledge-sources", json={"title": "x", "doc_type": "bogus"}
    )
    assert resp.status_code == 422


def test_knowledge_search_only_returns_approved(client: TestClient) -> None:
    source = _create_source(client, tags=["lore"])
    client.post(
        f"/knowledge-sources/{source['id']}/ingest",
        json={"content": "龙傲天是男主角。\n\n他住在江南城。"},
    )

    # 未审定时，approved_only 检索不命中
    pending = client.post(
        "/knowledge-search",
        json={"query": "龙傲天", "stage_name": "shot_prompt", "allowed_tags": ["lore"]},
    )
    assert pending.status_code == 200
    assert pending.json() == []

    # 审定后可命中
    assert client.post(f"/knowledge-sources/{source['id']}/approve").status_code == 200
    approved = client.post(
        "/knowledge-search",
        json={"query": "龙傲天", "stage_name": "shot_prompt", "allowed_tags": ["lore"]},
    )
    assert approved.status_code == 200
    assert len(approved.json()) >= 1
    assert all("source_id" in c for c in approved.json())


# ---------------------------------------------------------------------------
# Progress Events
# ---------------------------------------------------------------------------

def test_artifact_lock_emits_event_and_stream(client: TestClient, container: Container) -> None:
    artifact = _seed_artifact(container, owner_type="shot")
    assert client.post(f"/artifacts/{artifact.id}/lock").status_code == 200

    events = client.get(f"/workflow-runs/{artifact.owner_id}/events")
    assert events.status_code == 200
    payload = events.json()
    assert len(payload) == 1
    assert payload[0]["event_type"] == "artifact.locked"
    assert payload[0]["payload"]["artifact_id"] == artifact.id

    # SSE 端点是无限长连接（回放历史后持续心跳），TestClient 的传输层会同步等待整个
    # ASGI 调用结束，对永不返回的流必然死锁。故直接测端点生成器：异步迭代
    # StreamingResponse 的 body_iterator 取出回放的历史帧，命中目标事件即停止，
    # 不经过阻塞的 HTTP 传输。
    import asyncio

    from manju.interfaces.api.events import stream_events

    response = stream_events(artifact.owner_id, container=container)

    async def _first_locked_frame() -> bool:
        async for chunk in response.body_iterator:
            if "event: artifact.locked" in chunk:
                return True
        return False

    assert asyncio.run(_first_locked_frame())


def test_events_empty_for_unknown_run(client: TestClient) -> None:
    resp = client.get("/workflow-runs/unknown/events")
    assert resp.status_code == 200
    assert resp.json() == []
