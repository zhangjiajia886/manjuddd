from fastapi import FastAPI

from manju.bootstrap.logging import configure_logging
from manju.bootstrap.settings import get_settings
from manju.interfaces.api.access import router as access_router
from manju.interfaces.api.artifacts import router as artifacts_router
from manju.interfaces.api.change_sets import router as change_sets_router
from manju.interfaces.api.characters import router as characters_router
from manju.interfaces.api.composition import router as composition_router
from manju.interfaces.api.config import router as config_router
from manju.interfaces.api.events import router as events_router
from manju.interfaces.api.governance import router as governance_router
from manju.interfaces.api.health import router as health_router
from manju.interfaces.api.image_knowledge import router as image_knowledge_router
from manju.interfaces.api.knowledge import router as knowledge_router
from manju.interfaces.api.model_governance import router as model_governance_router
from manju.interfaces.api.model_trials import router as model_trials_router
from manju.interfaces.api.models import router as models_router
from manju.interfaces.api.novels import router as novels_router
from manju.interfaces.api.projects import router as projects_router
from manju.interfaces.api.prompt_templates import router as prompt_templates_router
from manju.interfaces.api.quality_reviews import router as quality_reviews_router
from manju.interfaces.api.scripts import router as scripts_router
from manju.interfaces.api.shots import router as shots_router
from manju.interfaces.api.video_knowledge import router as video_knowledge_router
from manju.interfaces.api.workflow_runs import router as workflow_runs_router


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.app_debug)

    app = FastAPI(
        title=settings.app_name,
        debug=settings.app_debug,
        version="0.1.0",
    )
    app.include_router(health_router)
    app.include_router(projects_router)
    app.include_router(novels_router)
    app.include_router(workflow_runs_router)
    app.include_router(artifacts_router)
    app.include_router(shots_router)
    app.include_router(characters_router)
    app.include_router(quality_reviews_router)
    app.include_router(knowledge_router)
    app.include_router(image_knowledge_router)
    app.include_router(video_knowledge_router)
    app.include_router(composition_router)
    app.include_router(access_router)
    app.include_router(change_sets_router)
    app.include_router(model_governance_router)
    app.include_router(governance_router)
    app.include_router(model_trials_router)
    app.include_router(models_router)
    app.include_router(config_router)
    app.include_router(events_router)
    app.include_router(prompt_templates_router)
    app.include_router(scripts_router)

    @app.on_event("startup")
    def _warm_container_and_seed() -> None:
        """进程启动即构建 Container，触发持久化装配与 prompt 模板 seed。

        get_container() 首次调用才装配持久化并 seed 模板；若等首个 HTTP 请求触发，
        模板入库时机不确定。启动钩子里主动预热，保证服务就绪时模板已落库。
        持久化态下 seed 后需释放启动线程的 session，避免长驻陈旧身份映射。
        """
        from manju.interfaces.api.container import get_container

        container = get_container()
        uow = container.uow
        remove = getattr(uow, "remove", None)
        if callable(remove):
            remove()

    @app.middleware("http")
    async def _remove_session_after_request(request, call_next):
        """请求结束释放当前线程的 UoW session（持久化态）。

        scoped_session 长驻形态下，请求线程池的 session 若不释放会累积陈旧身份映射、
        读不到其它线程的提交，并泄漏连接。每个请求结束 remove()，下次请求获得全新
        事务（读新鲜）。内存态 UoW 无 session_registry，跳过。
        """
        from manju.interfaces.api.container import get_container

        try:
            return await call_next(request)
        finally:
            uow = get_container().uow
            remove = getattr(uow, "remove", None)
            if callable(remove):
                remove()

    return app
