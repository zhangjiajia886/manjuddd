"""WorkflowStartService——幂等地启动 WorkflowRun 的应用层用例。

对应 §15 P1。队列重投会导致同一"启动工作流"意图被处理多次。本服务用
IdempotencyKey.for_workflow_start 去重：同一模板版本 + 项目 + 集 只会创建并
持久化一个 WorkflowRun，重复请求返回首个已创建的运行，绝不产生重复运行。

创建经 WorkflowRunFactory 固化模型绑定快照，并在 UnitOfWork 事务内持久化。
"""
from manju.application.concurrency import IdempotencyStore
from manju.application.ports import UnitOfWork
from manju.application.workflow_run_factory import WorkflowRunFactory
from manju.domain.idempotency import IdempotencyKey
from manju.domain.workflow import WorkflowRun, WorkflowTemplate


class WorkflowStartService:
    """幂等启动工作流：保证同一启动意图只创建一个 WorkflowRun。"""

    def __init__(
        self,
        uow: UnitOfWork,
        factory: WorkflowRunFactory,
        idempotency_store: IdempotencyStore,
    ) -> None:
        self._uow = uow
        self._factory = factory
        self._idempotency = idempotency_store

    def start(
        self,
        template: WorkflowTemplate,
        project_id: str,
        episode_id: str | None = None,
    ) -> WorkflowRun:
        """幂等地创建 WorkflowRun；重复启动返回首个已创建运行。"""
        key = IdempotencyKey.for_workflow_start(
            template_id=template.template_id,
            template_version=template.version,
            project_id=project_id,
            episode_id=episode_id,
        )
        existing_id = self._idempotency.get(key)
        if existing_id is not None:
            run = self._uow.workflow_runs.get(str(existing_id))
            if run is not None:
                return run

        with self._uow:
            run, _snapshots = self._factory.create_run(
                template, project_id=project_id, episode_id=episode_id
            )
            stored_id = self._idempotency.put_if_absent(key, run.id)
            if stored_id != run.id:
                # 并发下他人已抢先创建：复用首个运行，丢弃本次
                self._uow.rollback()
                winner = self._uow.workflow_runs.get(str(stored_id))
                if winner is not None:
                    return winner
            self._uow.workflow_runs.add(run)
            self._uow.commit()
            return run
