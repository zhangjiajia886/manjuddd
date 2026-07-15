"""项目引用小说 + 按分析建议生成剧集 API 测试（二期 M-B1）。"""
import pytest
from fastapi.testclient import TestClient

from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


@pytest.fixture()
def client() -> TestClient:
    set_container(Container())
    yield TestClient(create_app())
    reset_container()


_RAW = "\n".join(f"第{i}章 标题{i}\n正文内容{i}" for i in range(1, 13))


def _upload_novel(client: TestClient) -> dict:
    resp = client.post("/novels", json={"title": "源小说", "content": _RAW})
    assert resp.status_code == 201
    return resp.json()


def _create_project(client: TestClient, novel_id: str | None = None) -> dict:
    body = {
        "title": "改编项目",
        "genre": "都市",
        "platform": "douyin",
        "target_duration_sec": 90,
        "aspect_ratio": "9:16",
        "total_episodes": 12,
    }
    if novel_id:
        body["novel_id"] = novel_id
    resp = client.post("/projects", json=body)
    return resp.json() | {"_status": resp.status_code}


def test_create_project_with_novel_reference(client: TestClient) -> None:
    novel = _upload_novel(client)
    project = _create_project(client, novel["id"])
    assert project["_status"] == 201
    assert project["novel_id"] == novel["id"]
    assert project["novel_title"] == "源小说"


def test_create_project_with_missing_novel_404(client: TestClient) -> None:
    project = _create_project(client, "no-such-novel")
    assert project["_status"] == 404


def test_create_project_without_novel_still_works(client: TestClient) -> None:
    project = _create_project(client)
    assert project["_status"] == 201
    assert project["novel_id"] is None


def test_plan_from_analysis_generates_episodes_with_ranges(client: TestClient) -> None:
    novel = _upload_novel(client)
    client.post(f"/novels/{novel['id']}/analyze", json={"dimensions": []})
    project = _create_project(client, novel["id"])

    resp = client.post(
        f"/projects/{project['id']}/episodes/plan-from-analysis",
        json={"episode_numbers": []},
    )
    assert resp.status_code == 201
    episodes = resp.json()
    assert len(episodes) >= 1
    assert episodes[0]["source_chapter_range"] is not None
    assert episodes[0]["source_chapter_range"][0] == 1


def test_plan_from_analysis_subset(client: TestClient) -> None:
    novel = _upload_novel(client)
    client.post(f"/novels/{novel['id']}/analyze", json={"dimensions": []})
    project = _create_project(client, novel["id"])

    resp = client.post(
        f"/projects/{project['id']}/episodes/plan-from-analysis",
        json={"episode_numbers": [1]},
    )
    assert resp.status_code == 201
    assert len(resp.json()) == 1
    assert resp.json()[0]["episode_number"] == 1


def test_plan_from_analysis_without_novel_409(client: TestClient) -> None:
    project = _create_project(client)
    resp = client.post(
        f"/projects/{project['id']}/episodes/plan-from-analysis",
        json={"episode_numbers": []},
    )
    assert resp.status_code == 409


def test_plan_from_analysis_without_report_409(client: TestClient) -> None:
    novel = _upload_novel(client)
    project = _create_project(client, novel["id"])
    resp = client.post(
        f"/projects/{project['id']}/episodes/plan-from-analysis",
        json={"episode_numbers": []},
    )
    assert resp.status_code == 409
