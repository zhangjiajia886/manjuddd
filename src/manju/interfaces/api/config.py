"""设置中心 HTTP 端点（Configuration Context）。

GET /config 返回按分类组织的运行时配置；secret 字段仅出「是否已设置 + 掩码尾段」，
绝不回显明文。写回端点（PUT /config）在 C2 引入。
"""
from fastapi import APIRouter, Depends

from manju.domain.configuration.runtime_config import ConfigField, RuntimeConfig
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    ConfigCategoryResponse,
    ConfigFieldResponse,
    RuntimeConfigResponse,
    SecretViewResponse,
)

router = APIRouter(tags=["configuration"])


def _present_field(field: ConfigField) -> ConfigFieldResponse:
    secret = None
    if field.secret_view is not None:
        secret = SecretViewResponse(
            is_set=field.secret_view.is_set, masked=field.secret_view.masked
        )
    return ConfigFieldResponse(
        key=field.key,
        category=str(field.category),
        value_type=str(field.value_type),
        label=field.label,
        description=field.description,
        value=None if field.is_secret else field.value,
        secret=secret,
        editable=field.editable,
        requires_restart=field.requires_restart,
    )


def _present_config(config: RuntimeConfig) -> RuntimeConfigResponse:
    categories = [
        ConfigCategoryResponse(
            category=str(category),
            fields=[_present_field(f) for f in config.by_category(category)],
        )
        for category in config.categories()
    ]
    return RuntimeConfigResponse(categories=categories)


@router.get("/config", response_model=RuntimeConfigResponse)
def get_runtime_config(
    container: Container = Depends(get_container),
) -> RuntimeConfigResponse:
    """返回运行时配置（按分类分组，secret 已脱敏）。"""
    return _present_config(container.config_service.get_runtime_config())
