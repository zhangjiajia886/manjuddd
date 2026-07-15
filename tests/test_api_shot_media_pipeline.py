"""镜头级批量出图/出视频主链端点集成测试（§13 后端缺口补齐）。

覆盖：
- POST /workflow-runs/{run_id}/generate-images：逐镜出图并绑定，产出后跑质量门禁，
  未过门禁的产出沉淀到失败案例库（image_assets + failure_case_images）。
- POST /workflow-runs/{run_id}/generate-videos：逐镜出视频并绑定回镜头。
"""
import pytest
from fastapi.testclient import TestClient

from manju.application.quality_gate_service import QualityGateService
from manju.domain.artifact import Artifact
from manju.domain.quality import MetricScore, QualityMetric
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


def _seed_run_with_storyboard(container: Container) -> str:
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(location="江南城", time_of_day="day")
    sb.add_shot(scene_id=scene.id, duration_sec=2.0, dramatic_purpose="开场",
                camera_plan=CameraPlan(shot_size=ShotSize.WIDE), image_prompt="龙傲天立城门")
    sb.add_shot(scene_id=scene.id, duration_sec=4.0, dramatic_purpose="对峙",
                camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP), image_prompt="剑拔弩张")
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


class _AllPassScorer:
    def score(self, artifact: Artifact):  # noqa: ARG002
        return [MetricScore(metric=m, score=0.95) for m in QualityMetric]


class _AllFailScorer:
    def score(self, artifact: Artifact):  # noqa: ARG002
        return [MetricScore(metric=m, score=0.0) for m in QualityMetric]


def test_generate_images_all_pass_no_failure_case(
    client: TestClient, container: Container, monkeypatch
) -> None:
    run_id = _seed_run_with_storyboard(container)
    monkeypatch.setattr(
        Container, "quality_gate_service",
        property(lambda self: QualityGateService(scorer=_AllPassScorer())),
    )

    resp = client.post(f"/workflow-runs/{run_id}/generate-images")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["shot_count"] == 2
    assert body["generated_count"] == 2
    assert body["gate_failed_count"] == 0
    assert all(r["gate_passed"] is True for r in body["results"])
    assert all(r["image_artifact_id"] for r in body["results"])
    # 全过门禁：失败案例库为空。
    assert len(container.failure_case_images) == 0
    # 产物已落库。
    for r in body["results"]:
        assert container.uow.artifacts.get(r["image_artifact_id"]) is not None


def test_generate_images_gate_fail_records_failure_cases(
    client: TestClient, container: Container, monkeypatch
) -> None:
    run_id = _seed_run_with_storyboard(container)
    monkeypatch.setattr(
        Container, "quality_gate_service",
        property(lambda self: QualityGateService(scorer=_AllFailScorer())),
    )

    resp = client.post(f"/workflow-runs/{run_id}/generate-images")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["generated_count"] == 2
    assert body["gate_failed_count"] == 2
    assert all(r["gate_passed"] is False for r in body["results"])
    assert all(r["failure_case_id"] for r in body["results"])
    # 未过门禁：每镜沉淀一条图资产与失败复盘。
    assert len(container.failure_case_images) == 2
    assert len(container.image_assets) == 2


def test_generate_videos_binds_video_artifacts(
    client: TestClient, container: Container
) -> None:
    run_id = _seed_run_with_storyboard(container)
    resp = client.post(f"/workflow-runs/{run_id}/generate-videos")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["shot_count"] == 2
    assert body["generated_count"] == 2
    assert body["failed_count"] == 0
    assert all(r["succeeded"] is True for r in body["results"])
    assert all(r["video_artifact_id"] for r in body["results"])
    for r in body["results"]:
        assert container.uow.artifacts.get(r["video_artifact_id"]) is not None
