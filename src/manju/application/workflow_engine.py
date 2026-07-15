"""WorkflowEngine——工作流执行驱动器。

把 StageExecutor 与 WorkflowRun 领域聚合编排起来，驱动 stage 逐个执行：
- 取下一个依赖已满足的可运行阶段 → 执行 → 写入快照并更新状态。
- 执行失败：阶段 FAILED，整个 WorkflowRun FAILED，停止驱动。
- 执行成功且 requires_approval：阶段进入 WAITING_APPROVAL，自动开启 ApprovalGate，
  并把 WorkflowRun 置为 WAITING_APPROVAL，停止驱动等待人工审批。
- 全部阶段落定：WorkflowRun COMPLETED。

引擎只依赖 StageExecutorRegistry 与领域聚合，不触碰持久化；持久化由调用方在 UoW 中完成。
"""
from dataclasses import dataclass
import logging

from manju.application.stage_executor import StageExecutorRegistry
from manju.domain.workflow import (
    StageRun,
    StageRunStatus,
    WorkflowRun,
    WorkflowRunStatus,
)

logger = logging.getLogger("manju.workflow")


@dataclass(frozen=True)
class StageExecutionRecord:
    """单个阶段被驱动一次的结果记录。"""

    stage_name: str
    status: StageRunStatus
    requires_approval: bool


@dataclass(frozen=True)
class WorkflowDriveResult:
    """一次驱动（run_until_blocked）的汇总结果。"""

    workflow_status: WorkflowRunStatus
    executed: tuple[StageExecutionRecord, ...]

    @property
    def waiting_approval(self) -> bool:
        return self.workflow_status == WorkflowRunStatus.WAITING_APPROVAL


class WorkflowEngine:
    """工作流执行驱动器：按依赖顺序推进阶段，遇审批/失败/完成即停。"""

    def __init__(self, registry: StageExecutorRegistry) -> None:
        self._registry = registry

    def execute_stage(self, workflow_run: WorkflowRun, stage_run: StageRun) -> StageExecutionRecord:
        """执行单个阶段并据结果更新阶段与工作流状态。

        成功且需审批时自动开门并把工作流置为等待审批；失败则整体失败。
        """
        executor = self._registry.get(stage_run.stage_name)
        input_snapshot = self._build_input_snapshot(workflow_run, stage_run)

        logger.info("执行阶段「%s」…", stage_run.stage_name)
        stage_run.start(input_snapshot)
        result = executor.execute(stage_run, input_snapshot)

        if not result.succeeded:
            workflow_run.fail_stage(stage_run.stage_name, result.error_message or "stage failed")
            logger.info("阶段「%s」执行失败：%s", stage_run.stage_name, result.error_message)
            return StageExecutionRecord(
                stage_name=stage_run.stage_name,
                status=stage_run.status,
                requires_approval=False,
            )

        stage_run.succeed(result.output_snapshot, requires_approval=result.requires_approval)
        if result.requires_approval:
            workflow_run.open_approval_gate(stage_run.stage_name)
            workflow_run.status = WorkflowRunStatus.WAITING_APPROVAL

        logger.info(
            "阶段「%s」结果：%s，是否需审批 %s",
            stage_run.stage_name,
            str(stage_run.status),
            "是" if result.requires_approval else "否",
        )
        return StageExecutionRecord(
            stage_name=stage_run.stage_name,
            status=stage_run.status,
            requires_approval=result.requires_approval,
        )

    def run_until_blocked(self, workflow_run: WorkflowRun) -> WorkflowDriveResult:
        """持续驱动可运行阶段，直到等待审批 / 失败 / 全部完成。

        进入时若工作流尚未开始则自动 start；驱动结束时若所有阶段已落定则 complete。
        """
        if workflow_run.status == WorkflowRunStatus.CREATED:
            workflow_run.start()

        executed: list[StageExecutionRecord] = []
        while True:
            stage_run = workflow_run.next_runnable_stage()
            if stage_run is None:
                break
            record = self.execute_stage(workflow_run, stage_run)
            executed.append(record)
            if workflow_run.status != WorkflowRunStatus.RUNNING:
                # 等待审批或失败，停止驱动
                break

        if (
            workflow_run.status == WorkflowRunStatus.RUNNING
            and workflow_run.all_stages_settled()
        ):
            workflow_run.complete()

        return WorkflowDriveResult(
            workflow_status=workflow_run.status,
            executed=tuple(executed),
        )

    @staticmethod
    def _build_input_snapshot(
        workflow_run: WorkflowRun,
        stage_run: StageRun,
    ) -> dict[str, object]:
        """装配阶段输入快照：携带上游依赖阶段的输出，保证链路可追溯。"""
        upstream_outputs = {
            item.stage_name: item.output_snapshot
            for item in workflow_run.stage_runs
            if item.stage_name in stage_run.depends_on
            and item.status == StageRunStatus.SUCCEEDED
        }
        return {
            "workflow_run_id": workflow_run.id,
            "project_id": workflow_run.project_id,
            "episode_id": workflow_run.episode_id,
            "stage_name": stage_run.stage_name,
            "upstream_outputs": upstream_outputs,
        }
