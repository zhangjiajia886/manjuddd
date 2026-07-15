from fastapi import APIRouter

from manju.bootstrap.settings import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
    }


@router.get("/runtime-config")
def runtime_config() -> dict[str, str | int | bool]:
    return get_settings().public_runtime_config
