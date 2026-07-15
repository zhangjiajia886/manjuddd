from fastapi.testclient import TestClient

from manju.interfaces.api.main import create_app


def test_health_check() -> None:
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["app"] == "14-ddd-manju"


def test_runtime_config_does_not_expose_secrets() -> None:
    client = TestClient(create_app())

    response = client.get("/runtime-config")

    assert response.status_code == 200
    payload = response.json()
    assert "bailian_api_key" not in payload
    assert "aipro_api_key" not in payload
    assert payload["mysql_database"] == "manju_ddd"
    assert payload["redis_key_prefix"] == "ddd_manju:"
    assert payload["milvus_collection_prefix"] == "ddd_manju_"
