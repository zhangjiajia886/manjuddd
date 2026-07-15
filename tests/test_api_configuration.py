"""设置中心（Configuration Context）领域、装配与 API 测试（C1 只读）。

覆盖：
- SecretValue 脱敏：未设置/短值/长值掩码正确，绝不回显完整明文。
- DotenvConfigStore.load：按字段规格组装聚合，secret 字段不带明文 value。
- RuntimeConfig 聚合：按分类组织、查询。
- GET /config：分类分组、secret 仅出 is_set+masked，明文不出现在响应体。
"""
import pytest
from fastapi.testclient import TestClient

from manju.bootstrap.settings import Settings
from manju.domain.configuration.runtime_config import (
    ConfigCategory,
    ConfigValueType,
    SecretValue,
)
from manju.infrastructure.configuration_store import DotenvConfigStore
from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


_SECRET = "sk-supersecret-abcd1234"


def _settings() -> Settings:
    return Settings(
        bailian_api_key=_SECRET,
        mysql_password="",
        app_name="测试应用",
        ddd_model_governance_enabled=True,
    )


# -- 领域：SecretValue 脱敏 --------------------------------------------------

def test_secret_value_unset() -> None:
    sv = SecretValue.from_raw("")
    assert sv.is_set is False
    assert sv.masked == ""


def test_secret_value_masks_tail_only() -> None:
    sv = SecretValue.from_raw(_SECRET)
    assert sv.is_set is True
    assert sv.masked == "…1234"
    assert _SECRET not in sv.masked


def test_secret_value_short_raw() -> None:
    sv = SecretValue.from_raw("ab")
    assert sv.is_set is True
    assert sv.masked == "…ab"


# -- 基础设施：DotenvConfigStore.load --------------------------------------

def test_store_load_secret_field_has_no_plaintext() -> None:
    config = DotenvConfigStore().load(_settings())
    field = config.get("bailian_api_key")
    assert field is not None
    assert field.value_type == ConfigValueType.SECRET
    assert field.value is None
    assert field.secret_view is not None
    assert field.secret_view.is_set is True
    assert field.secret_view.masked == "…1234"


def test_store_load_unset_secret() -> None:
    config = DotenvConfigStore().load(_settings())
    field = config.get("mysql_password")
    assert field is not None and field.secret_view is not None
    assert field.secret_view.is_set is False


def test_store_load_plain_and_bool_fields() -> None:
    config = DotenvConfigStore().load(_settings())
    app_name = config.get("app_name")
    flag = config.get("ddd_model_governance_enabled")
    assert app_name is not None and app_name.value == "测试应用"
    assert flag is not None and flag.value is True
    assert flag.value_type == ConfigValueType.BOOL


def test_aggregate_groups_by_category() -> None:
    config = DotenvConfigStore().load(_settings())
    llm_keys = {f.key for f in config.by_category(ConfigCategory.LLM_PROVIDER)}
    assert "bailian_api_key" in llm_keys
    assert ConfigCategory.DATABASE in config.categories()


# -- 接口：GET /config ------------------------------------------------------

@pytest.fixture()
def client(monkeypatch):
    # config_service property 运行时 import get_settings，patch 模块属性即注入测试配置。
    monkeypatch.setattr("manju.bootstrap.settings.get_settings", _settings)
    set_container(Container())
    yield TestClient(create_app())
    reset_container()


def test_get_config_groups_and_masks_secret(client: TestClient) -> None:
    resp = client.get("/config")
    assert resp.status_code == 200
    body = resp.json()
    assert _SECRET not in resp.text  # 明文绝不出现在响应体

    fields = {
        f["key"]: f
        for cat in body["categories"]
        for f in cat["fields"]
    }
    secret_field = fields["bailian_api_key"]
    assert secret_field["value"] is None
    assert secret_field["secret"]["is_set"] is True
    assert secret_field["secret"]["masked"] == "…1234"

    plain_field = fields["app_name"]
    assert plain_field["value"] == "测试应用"
    assert plain_field["secret"] is None


def test_get_model_tests_groups_items_by_category(client: TestClient) -> None:
    resp = client.get("/model-tests")
    assert resp.status_code == 200
    body = resp.json()

    categories = {c["category"]: c for c in body["categories"]}
    assert "tts" in categories
    assert "image" in categories
    assert "video" in categories

    image_items = {item["id"]: item for item in categories["image"]["items"]}
    assert image_items["image.bailian"]["configured"] is True
    assert image_items["image.bailian"]["ready"] is True

    video_items = {item["id"]: item for item in categories["video"]["items"]}
    assert video_items["video.bailian"]["supported"] is False
    assert video_items["video.bailian"]["ready"] is False


def test_run_model_test_returns_missing_config_failure(client: TestClient) -> None:
    resp = client.post("/model-tests/video.ark/run")
    assert resp.status_code == 200
    body = resp.json()
    assert body["item_id"] == "video.ark"
    assert body["succeeded"] is False
    assert body["summary"] == "缺少必要配置，未执行真实测试"
    assert "ark_api_key" in body["error"]
