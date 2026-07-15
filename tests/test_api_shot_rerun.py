import pytest
from fastapi.testclient import TestClient

from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard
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


def _seed_storyboard(container: Container, locked: bool = False) -> str:
    storyboard = Storyboard.create(episode_id="ep-1")
    scene = storyboard.add_scene(location="江南城", time_of_day="day")
    shot = storyboard.add_shot(
        scene_id=scene.id, duration_sec=3.0, dramatic_purpose="开场",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM), image_prompt="龙傲天立于城门",
    )
    if locked:
        shot.lock()
    container.storyboards.add(storyboard)
    return shot.id


def test_rerun_shot_image_success(client: TestClient, container: Container) -> None:
    shot_id = _seed_storyboard(container)
    resp = client.post(f"/shots/{shot_id}/steps/image/rerun")
    assert resp.status_code == 200
    body = resp.json()
    assert body["shot_id"] == shot_id
    assert body["succeeded"] is True
    assert body["skipped"] is False
    assert body["image_artifact_id"]

    # 产物已持久化
    assert container.uow.artifacts.get(body["image_artifact_id"]) is not None

    # 发布了 artifact.generated 事件
    events = client.get(f"/workflow-runs/{shot_id}/events").json()
    assert [e["event_type"] for e in events] == ["artifact.generated"]


def test_rerun_locked_shot_is_skipped(client: TestClient, container: Container) -> None:
    shot_id = _seed_storyboard(container, locked=True)
    resp = client.post(f"/shots/{shot_id}/steps/image/rerun")
    assert resp.status_code == 200
    body = resp.json()
    assert body["skipped"] is True
    assert body["succeeded"] is False
    assert body["image_artifact_id"] is None


def test_rerun_unknown_shot_404(client: TestClient) -> None:
    assert client.post("/shots/missing/steps/image/rerun").status_code == 404


def test_rerun_unsupported_step_422(client: TestClient, container: Container) -> None:
    shot_id = _seed_storyboard(container)
    resp = client.post(f"/shots/{shot_id}/steps/audio/rerun")
    assert resp.status_code == 422


def test_rerun_shot_video_success(client: TestClient, container: Container) -> None:
    shot_id = _seed_storyboard(container)
    resp = client.post(f"/shots/{shot_id}/steps/video/rerun")
    assert resp.status_code == 200
    body = resp.json()
    assert body["succeeded"] is True
    assert body["skipped"] is False
    assert body["video_artifact_id"]
    assert container.uow.artifacts.get(body["video_artifact_id"]) is not None


def test_rerun_records_model_invocation(client: TestClient, container: Container) -> None:
    shot_id = _seed_storyboard(container)
    client.post(f"/shots/{shot_id}/steps/image/rerun")
    # 图片生成必经 ModelInvocationService，记录一次调用
    assert len(container.image_invocation_service.invocations) == 1
