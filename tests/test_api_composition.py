"""音频与合成 §19 API 集成测试。

覆盖：完整合成成片、模拟失败保留中间资产、携 job_id 重试成功、重剪升版、404 校验。
"""
import pytest
from fastapi.testclient import TestClient

from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard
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


def test_compose_success_produces_final_video(client: TestClient, container: Container) -> None:
    sb_id, dialogue = _seed_storyboard(container)
    resp = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "completed"
    assert body["final_video"]["version"] == 1
    assert body["final_video"]["duration_sec"] == 6.0
    assert body["subtitle_artifact_id"] is not None
    # 中间资产：3 tts + 1 bgm + 1 lipsync + 1 subtitle = 6
    assert len(body["intermediate_artifact_ids"]) == 6


def test_compose_failure_retains_intermediates_then_retry(client: TestClient, container: Container) -> None:
    sb_id, dialogue = _seed_storyboard(container)
    # 第一次：模拟失败
    fail = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
        "simulate_failure": True,
    }).json()
    assert fail["status"] == "failed"
    assert fail["final_video"] is None
    assert len(fail["intermediate_artifact_ids"]) == 6  # 中间资产保留
    assert fail["attempts"] == 1
    job_id = fail["job_id"]

    # 第二次：携 job_id 重试成功
    ok = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
        "job_id": job_id,
    }).json()
    assert ok["job_id"] == job_id
    assert ok["status"] == "completed"
    assert ok["attempts"] == 2
    assert ok["final_video"]["version"] == 1


def test_recompose_bumps_version(client: TestClient, container: Container) -> None:
    sb_id, dialogue = _seed_storyboard(container)
    first = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
    }).json()
    job_id = first["job_id"]
    # 重剪：复用 completed job
    second = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
        "job_id": job_id,
    }).json()
    assert second["final_video"]["version"] == 2


def test_compose_storyboard_404(client: TestClient) -> None:
    resp = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": "nope",
        "dialogue": [{"shot_id": "s", "character": "c", "text": "t"}],
    })
    assert resp.status_code == 404


def test_compose_without_dialogue_match_409(client: TestClient, container: Container) -> None:
    sb_id, _ = _seed_storyboard(container)
    # 台词 shot_id 不匹配任何镜头 → 无 tts 任务 → 409
    resp = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id,
        "dialogue": [{"shot_id": "unknown", "character": "c", "text": "t"}],
    })
    assert resp.status_code == 409


def test_compose_response_includes_step_logs(client: TestClient, container: Container) -> None:
    """合成响应带步骤日志：音频规划→配音→配乐→口型→字幕→成片，供 UI 时间线展示。"""
    sb_id, dialogue = _seed_storyboard(container)
    body = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
    }).json()
    steps = [log["step"] for log in body["logs"]]
    assert steps == ["plan", "tts", "bgm", "lipsync", "subtitle", "compose"]
    assert all(log["status"] == "ok" for log in body["logs"])
    # 成片日志明细含成片版本与时长。
    assert "v1" in body["logs"][-1]["detail"]


def test_compose_failure_log_marked_failed(client: TestClient, container: Container) -> None:
    sb_id, dialogue = _seed_storyboard(container)
    body = client.post("/compose", json={
        "episode_id": "ep-1", "storyboard_id": sb_id, "dialogue": dialogue,
        "simulate_failure": True,
    }).json()
    compose_log = body["logs"][-1]
    assert compose_log["step"] == "compose"
    assert compose_log["status"] == "failed"


def _seed_run_with_storyboard(container: Container) -> str:
    """建一个关联剧集 ep-1 的运行 + 同剧集分镜（镜头无台词），返回 run_id。"""
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(location="废土", time_of_day="黄昏")
    sb.add_shot(scene_id=scene.id, duration_sec=2.0, dramatic_purpose="逃跑",
                camera_plan=CameraPlan(shot_size=ShotSize.WIDE))
    sb.add_shot(scene_id=scene.id, duration_sec=4.0, dramatic_purpose="对峙",
                camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP))
    container.storyboards.add(sb)

    template = WorkflowTemplate.create(
        template_id="standard", version=1, name="标准流", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent", stage_type="EPISODE_LEVEL",
                executor="IntentStageExecutor", agent_type="IntentAgent",
                agent_policy_id="intent_policy", approval_policy="auto",
            ),
        ],
    )
    run = template.create_run(project_id="p-1", episode_id="ep-1")
    with container.uow:
        container.uow.workflow_runs.add(run)
        container.uow.commit()
    return run.id


def test_compose_all_without_dialogue_leaves_blank_and_409(
    client: TestClient, container: Container
) -> None:
    """镜头无台词时不补任何假数据：预览角色/台词为空，批量合成因无配音任务报 409。"""
    run_id = _seed_run_with_storyboard(container)

    # 预览：缺台词的镜头保持为空，绝不填充假数据。
    preview = client.get(f"/workflow-runs/{run_id}/storyboard-preview").json()
    assert preview["shot_count"] == 2
    assert all(shot["dialogue"] == "" for shot in preview["shots"])
    assert all(shot["character"] == "" for shot in preview["shots"])

    # 批量合成：无台词 → 无配音任务 → 409，不产出成片。
    resp = client.post(f"/workflow-runs/{run_id}/compose-all")
    assert resp.status_code == 409

