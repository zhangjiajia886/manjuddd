"""过程资产展示与版本化管理集成测试。

覆盖：合成后过程资产落库并回填 novel_id；按 job 查询任务详情（步骤日志带 artifact_ids、
过程资产带步骤归属）；按小说聚合全部合成任务与成片；单条资产详情；404 校验；
单条资产 replace/rerun 版本化与 locked 拒绝。
"""
import pytest
from fastapi.testclient import TestClient
from pathlib import Path

from manju.domain.project import (
    Episode,
    PlatformProfile,
    Project,
)
from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard
from manju.infrastructure.local_media_store import LocalMediaStore
from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


@pytest.fixture()
def container(tmp_path: Path) -> Container:
    c = Container()
    c._media_store = LocalMediaStore(tmp_path)
    set_container(c)
    yield c
    reset_container()


@pytest.fixture()
def client(container: Container) -> TestClient:
    return TestClient(create_app())


def _seed_novel_project_episode(container: Container) -> str:
    """建 novel → project(novel_id) → episode(ep-1) 链路，返回 novel_id。

    让 ``_resolve_novel_id`` 能由 episode_id=ep-1 解析出小说归属。
    """
    novel_id = "novel-1"
    project = Project.create(
        title="测试漫剧", genre="玄幻", synopsis="少年觉醒。",
        target_platform=PlatformProfile(
            platform="douyin", target_duration_sec=60, aspect_ratio="9:16"
        ),
        total_episodes=12, novel_id=novel_id,
    )
    episode = Episode(
        id="ep-1", project_id=project.id, episode_number=1,
        title="第一集", synopsis="开场",
    )
    with container.uow:
        container.uow.projects.add(project)
        container.uow.episodes.add(episode)
        container.uow.commit()
    return novel_id


def _seed_storyboard(container: Container) -> tuple[str, list[dict]]:
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(location="废土", time_of_day="黄昏")
    s1 = sb.add_shot(scene_id=scene.id, duration_sec=2.0, dramatic_purpose="逃跑",
                     camera_plan=CameraPlan(shot_size=ShotSize.WIDE))
    s2 = sb.add_shot(scene_id=scene.id, duration_sec=4.0, dramatic_purpose="对峙",
                     camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP))
    container.storyboards.add(sb)
    dialogue = [
        {"shot_id": s1.id, "character": "阿哲", "text": "快跑！"},
        {"shot_id": s2.id, "character": "阿哲", "text": "别过来"},
        {"shot_id": s2.id, "character": "敌人", "text": "无处可逃"},
    ]
    return sb.id, dialogue


def _compose(client: TestClient, sb_id: str, dialogue: list[dict]) -> dict:
    resp = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_compose_backfills_novel_id_on_artifacts(
    client: TestClient, container: Container
) -> None:
    """合成后过程资产经 episode→project→novel 解析回填 novel_id。"""
    novel_id = _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)

    detail = client.get(f"/compose-jobs/{body['job_id']}").json()
    assert detail["novel_id"] == novel_id
    assert len(detail["artifacts"]) == 7  # 6 中间 + 1 成片
    assert all(a["novel_id"] == novel_id for a in detail["artifacts"])


def test_compose_job_detail_persists_logs_with_artifact_ids(
    client: TestClient, container: Container
) -> None:
    """刷新后按 job 查询：步骤日志持久化回放，且每步带 artifact_ids 归属。"""
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)

    detail = client.get(f"/compose-jobs/{body['job_id']}").json()
    steps = [log["step"] for log in detail["logs"]]
    assert steps == ["plan", "tts", "bgm", "lipsync", "subtitle", "compose"]
    # plan 步无产物；其余步均关联其产出资产。
    by_step = {log["step"]: log for log in detail["logs"]}
    assert by_step["plan"]["artifact_ids"] == []
    assert len(by_step["tts"]["artifact_ids"]) == 3
    assert len(by_step["compose"]["artifact_ids"]) == 1


def test_compose_artifacts_carry_step_attribution(
    client: TestClient, container: Container
) -> None:
    """过程资产带 compose_step / compose_job_id 归属，供按步骤分组展示。"""
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)
    job_id = body["job_id"]

    artifacts = client.get(f"/compose-jobs/{job_id}/artifacts").json()
    steps = sorted({a["compose_step"] for a in artifacts})
    assert steps == ["bgm", "compose", "lipsync", "subtitle", "tts"]
    assert all(a["compose_job_id"] == job_id for a in artifacts)


def test_novel_compose_artifacts_aggregation(
    client: TestClient, container: Container
) -> None:
    """按小说聚合：返回其全部合成任务与成片，过程资产挂在对应任务下。"""
    novel_id = _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    _compose(client, sb_id, dialogue)

    agg = client.get(f"/novels/{novel_id}/compose-artifacts").json()
    assert agg["novel_id"] == novel_id
    assert len(agg["jobs"]) == 1
    job = agg["jobs"][0]
    assert job["status"] == "completed"
    assert len(job["artifacts"]) == 7
    assert len(agg["final_videos"]) == 1
    assert agg["final_videos"][0]["version"] == 1


def test_artifact_detail_endpoint(
    client: TestClient, container: Container
) -> None:
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)
    artifact_id = body["intermediate_artifact_ids"][0]

    detail = client.get(f"/artifacts/{artifact_id}/detail").json()
    assert detail["id"] == artifact_id
    assert detail["compose_step"] is not None
    assert "editable_payload" in detail


def test_compose_without_novel_link_leaves_novel_id_none(
    client: TestClient, container: Container
) -> None:
    """无 novel 链路时 novel_id 为空，端点仍可正常返回（向后兼容）。"""
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)

    detail = client.get(f"/compose-jobs/{body['job_id']}").json()
    assert detail["novel_id"] is None
    assert all(a["novel_id"] is None for a in detail["artifacts"])


def test_compose_job_404(client: TestClient) -> None:
    assert client.get("/compose-jobs/nope").status_code == 404
    assert client.get("/compose-jobs/nope/artifacts").status_code == 404


def test_artifact_detail_404(client: TestClient) -> None:
    assert client.get("/artifacts/nope/detail").status_code == 404


def test_novel_compose_artifacts_empty(client: TestClient) -> None:
    """无任何合成的 novel：返回空聚合而非 404。"""
    agg = client.get("/novels/novel-x/compose-artifacts").json()
    assert agg == {"novel_id": "novel-x", "jobs": [], "final_videos": []}


def test_replace_compose_artifact_archives_old_revision_via_api(
    client: TestClient, container: Container
) -> None:
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)
    artifact_id = next(
        a["id"]
        for a in client.get(f"/compose-jobs/{body['job_id']}/artifacts").json()
        if a["compose_step"] == "subtitle"
    )

    resp = client.post(
        f"/artifacts/{artifact_id}/replace",
        files={
            "file": (
                "subtitle.vtt",
                "WEBVTT\n\n1\n00:00:00.000 --> 00:00:01.000\n旁白：替换版\n",
                "text/vtt",
            )
        },
    )
    assert resp.status_code == 200, resp.text
    replaced = resp.json()
    assert replaced["revision"] == 2
    assert replaced["status"] == "created"
    assert replaced["content_type"] == "text/vtt"
    old = client.get(f"/artifacts/{artifact_id}/detail").json()
    assert old["status"] == "archived"
    events = client.get("/workflow-runs/ep-1/events").json()
    assert events[-1]["event_type"] == "artifact.generated"
    assert events[-1]["payload"]["artifact_id"] == replaced["id"]
    assert events[-1]["payload"]["compose_step"] == "subtitle"
    assert events[-1]["payload"]["revision"] == 2


def test_rerun_compose_artifact_creates_new_revision_via_api(
    client: TestClient, container: Container
) -> None:
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)
    artifact_id = next(
        a["id"]
        for a in client.get(f"/compose-jobs/{body['job_id']}/artifacts").json()
        if a["compose_step"] == "subtitle"
    )

    resp = client.post(f"/artifacts/{artifact_id}/rerun")
    assert resp.status_code == 200, resp.text
    rerun = resp.json()
    assert rerun["revision"] == 2
    assert rerun["content_type"] == "text/vtt"
    # 测试环境 conftest 强制 MEDIA_BACKEND=fake，rerun 经网关产 fake:// 占位，不可播。
    assert rerun["playable"] is False
    old = client.get(f"/artifacts/{artifact_id}/detail").json()
    assert old["status"] == "archived"
    events = client.get("/workflow-runs/ep-1/events").json()
    assert events[-1]["event_type"] == "artifact.generated"
    assert events[-1]["payload"]["artifact_id"] == rerun["id"]
    assert events[-1]["payload"]["compose_step"] == "subtitle"
    assert events[-1]["payload"]["revision"] == 2


def test_replace_locked_compose_artifact_is_rejected_via_api(
    client: TestClient, container: Container
) -> None:
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)
    artifact_id = next(
        a["id"]
        for a in client.get(f"/compose-jobs/{body['job_id']}/artifacts").json()
        if a["compose_step"] == "subtitle"
    )
    assert client.post(f"/artifacts/{artifact_id}/lock").status_code == 200

    resp = client.post(
        f"/artifacts/{artifact_id}/replace",
        files={"file": ("subtitle.vtt", "WEBVTT\n", "text/vtt")},
    )
    assert resp.status_code == 409
    assert "Locked artifact cannot be replaced" in resp.text


def test_rerun_compose_final_video_updates_job_version_via_api(
    client: TestClient, container: Container
) -> None:
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    body = _compose(client, sb_id, dialogue)
    job_id = body["job_id"]
    compose_artifact_id = next(
        a["id"]
        for a in client.get(f"/compose-jobs/{job_id}/artifacts").json()
        if a["compose_step"] == "compose"
    )

    resp = client.post(f"/artifacts/{compose_artifact_id}/rerun")
    assert resp.status_code == 200, resp.text
    rerun = resp.json()
    assert rerun["revision"] == 2

    job = client.get(f"/compose-jobs/{job_id}").json()
    assert job["final_video"]["version"] == 2
    assert job["final_video"]["artifact_id"] == rerun["id"]


# -- 项目级聚合（B1）-----------------------------------------------------

def test_project_compose_artifacts_groups_by_episode(
    client: TestClient, container: Container
) -> None:
    """按项目聚合：剧集分组、其下任务带过程资产与成片，刷新可见。"""
    novel_id = _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    _compose(client, sb_id, dialogue)

    project_id = container.uow.episodes.get("ep-1").project_id
    agg = client.get(f"/projects/{project_id}/compose-artifacts").json()

    assert agg["project_id"] == project_id
    assert agg["novel_id"] == novel_id
    assert len(agg["episodes"]) == 1
    ep = agg["episodes"][0]
    assert ep["episode_id"] == "ep-1"
    assert ep["episode_number"] == 1
    assert ep["title"] == "第一集"
    assert len(ep["jobs"]) == 1
    job = ep["jobs"][0]
    assert job["status"] == "completed"
    assert len(job["artifacts"]) == 7
    assert job["final_video"]["version"] == 1


def test_project_compose_artifacts_does_not_leak_across_projects(
    client: TestClient, container: Container
) -> None:
    """跨项目隔离：他项目剧集的资产不串入本项目聚合。"""
    _seed_novel_project_episode(container)
    sb_id, dialogue = _seed_storyboard(container)
    _compose(client, sb_id, dialogue)

    # 另建一个空项目（无任何合成）。
    other = Project.create(
        title="另一部", genre="都市", synopsis="无关。",
        target_platform=PlatformProfile(
            platform="douyin", target_duration_sec=60, aspect_ratio="9:16"
        ),
        total_episodes=1, novel_id="novel-2",
    )
    with container.uow:
        container.uow.projects.add(other)
        container.uow.commit()

    agg = client.get(f"/projects/{other.id}/compose-artifacts").json()
    assert agg["project_id"] == other.id
    assert agg["episodes"] == []


def test_project_compose_artifacts_empty_project(
    client: TestClient, container: Container
) -> None:
    """已存在但无合成的项目：返回空 episodes 而非 404。"""
    project = Project.create(
        title="空项目", genre="玄幻", synopsis="尚未合成。",
        target_platform=PlatformProfile(
            platform="douyin", target_duration_sec=60, aspect_ratio="9:16"
        ),
        total_episodes=1, novel_id="novel-3",
    )
    with container.uow:
        container.uow.projects.add(project)
        container.uow.commit()

    agg = client.get(f"/projects/{project.id}/compose-artifacts").json()
    assert agg == {"project_id": project.id, "novel_id": "novel-3", "episodes": []}


def test_project_compose_artifacts_404_for_missing_project(client: TestClient) -> None:
    assert client.get("/projects/nope/compose-artifacts").status_code == 404
