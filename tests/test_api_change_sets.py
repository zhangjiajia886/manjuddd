"""Agent 变更集 §24/§30 API 集成测试。

覆盖：提交低风险直接应用、高风险需审批后应用、未审批应用 409、驳回后应用 409、
契约校验失败 422、查询与 404。
"""
import pytest
from fastapi.testclient import TestClient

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


def _propose(client: TestClient, operations: list[dict]) -> dict:
    resp = client.post("/change-sets", json={
        "target_aggregate_type": "storyboard",
        "target_aggregate_id": "sb-1",
        "operations": operations,
        "reason": "agent 建议",
        "generated_by_agent_policy": "storyboard_director_v1",
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_low_risk_change_set_applies_directly(client: TestClient, container: Container) -> None:
    cs = _propose(client, [{"op_type": "add_shot", "payload": {"affected_count": 1}}])
    assert cs["requires_approval"] is False
    applied = client.post(f"/change-sets/{cs['id']}/apply").json()
    assert applied["status"] == "applied"
    # 经 applier 落地
    assert len(container.change_applier.applied) == 1


def test_high_risk_requires_approval_before_apply(client: TestClient) -> None:
    cs = _propose(client, [{"op_type": "update_visual_bible", "payload": {}}])
    assert cs["requires_approval"] is True
    # 未审批应用 → 409
    assert client.post(f"/change-sets/{cs['id']}/apply").status_code == 409
    # 审批后应用成功
    ap = client.post(f"/change-sets/{cs['id']}/approve", json={"reviewer_id": "rev-1"})
    assert ap.status_code == 200 and ap.json()["status"] == "approved"
    applied = client.post(f"/change-sets/{cs['id']}/apply")
    assert applied.status_code == 200 and applied.json()["status"] == "applied"


def test_rejected_change_set_cannot_apply(client: TestClient) -> None:
    cs = _propose(client, [{"op_type": "add_scene", "payload": {}}])
    client.post(f"/change-sets/{cs['id']}/reject", json={"reviewer_id": "rev-1", "comment": "不合理"})
    assert client.post(f"/change-sets/{cs['id']}/apply").status_code == 409


def test_replace_locked_artifact_is_high_risk(client: TestClient) -> None:
    cs = _propose(client, [{"op_type": "attach_artifact", "payload": {"replaces_locked": True}}])
    assert cs["requires_approval"] is True


def test_valid_op_payload_accepted(client: TestClient) -> None:
    # 契约校验失败路径已在 test_change_set.py 服务层覆盖；此处验证合法载荷收单成功。
    resp = client.post("/change-sets", json={
        "target_aggregate_type": "storyboard", "target_aggregate_id": "sb-1",
        "operations": [{"op_type": "update_shot_prompt", "payload": {"shot_id": "s1"}}],
    })
    assert resp.status_code == 201


def test_invalid_op_type_422(client: TestClient) -> None:
    resp = client.post("/change-sets", json={
        "target_aggregate_type": "storyboard", "target_aggregate_id": "sb-1",
        "operations": [{"op_type": "delete_everything", "payload": {}}],
    })
    assert resp.status_code == 422


def test_get_and_404(client: TestClient) -> None:
    cs = _propose(client, [{"op_type": "add_scene", "payload": {}}])
    assert client.get(f"/change-sets/{cs['id']}").json()["id"] == cs["id"]
    assert client.get("/change-sets/nope").status_code == 404
