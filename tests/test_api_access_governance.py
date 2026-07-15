"""权限、版权、审计 §20 API 集成测试。

覆盖：建用户、未授权读 private 返回 403 并留审计、禁商用生产准入 409 并留审计、
审批/锁定成功留审计、审计日志查询、无权审批 403。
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


def _new_user(client: TestClient, name: str, roles: list[str]) -> str:
    resp = client.post("/users", json={"name": name, "roles": roles})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_create_user_exposes_permissions(client: TestClient) -> None:
    resp = client.post("/users", json={"name": "阿创", "roles": ["creator"]})
    assert resp.status_code == 201
    body = resp.json()
    assert "write_knowledge" in body["permissions"]
    assert "approve" not in body["permissions"]


def test_invalid_role_422(client: TestClient) -> None:
    assert client.post("/users", json={"name": "x", "roles": ["wizard"]}).status_code == 422


def test_creator_cannot_read_private_403_and_audited(client: TestClient) -> None:
    uid = _new_user(client, "阿创", ["creator"])
    resp = client.post("/access/read-knowledge", json={
        "user_id": uid, "source_id": "ks-1",
        "provenance": {"visibility": "private"},
    })
    assert resp.status_code == 403
    logs = client.get("/audit-logs", params={
        "target_type": "knowledge_source", "target_id": "ks-1"
    }).json()
    assert logs[0]["action"] == "access_denied"
    assert logs[0]["succeeded"] is False


def test_reviewer_reads_private_204(client: TestClient) -> None:
    uid = _new_user(client, "阿审", ["reviewer"])
    resp = client.post("/access/read-knowledge", json={
        "user_id": uid, "source_id": "ks-1",
        "provenance": {"visibility": "private"},
    })
    assert resp.status_code == 204


def test_reference_only_blocked_from_production_409_and_audited(client: TestClient) -> None:
    uid = _new_user(client, "阿创", ["creator"])
    resp = client.post("/access/admit-production", json={
        "user_id": uid, "source_id": "ks-9",
        "provenance": {"license_type": "reference_only", "allowed_usage": "reference_only"},
    })
    assert resp.status_code == 409
    logs = client.get("/audit-logs").json()
    assert any(log["action"] == "production_denied" for log in logs)


def test_licensed_commercial_admitted_204(client: TestClient) -> None:
    uid = _new_user(client, "阿创", ["creator"])
    resp = client.post("/access/admit-production", json={
        "user_id": uid, "source_id": "ks-2",
        "provenance": {
            "license_type": "licensed_commercial", "copyright_owner": "素材库",
            "allowed_usage": "production", "sensitive_level": "restricted",
            "redaction_status": "redacted",
        },
    })
    assert resp.status_code == 204


def test_approve_and_lock_audited(client: TestClient) -> None:
    reviewer = _new_user(client, "阿审", ["reviewer"])
    director = _new_user(client, "阿导", ["director"])

    ap = client.post("/access/approve", json={
        "user_id": reviewer, "target_type": "storyboard", "target_id": "sb-1", "comment": "过审"
    })
    assert ap.status_code == 200
    assert ap.json()["action"] == "approve"

    lk = client.post("/access/lock", json={
        "user_id": director, "target_type": "artifact", "target_id": "art-1"
    })
    assert lk.status_code == 200
    assert lk.json()["action"] == "lock"

    assert len(client.get("/audit-logs").json()) >= 2


def test_unauthorized_approve_403(client: TestClient) -> None:
    uid = _new_user(client, "阿创", ["creator"])
    resp = client.post("/access/approve", json={
        "user_id": uid, "target_type": "storyboard", "target_id": "sb-1"
    })
    assert resp.status_code == 403


def test_action_with_unknown_user_404(client: TestClient) -> None:
    resp = client.post("/access/approve", json={
        "user_id": "nope", "target_type": "storyboard", "target_id": "sb-1"
    })
    assert resp.status_code == 404
