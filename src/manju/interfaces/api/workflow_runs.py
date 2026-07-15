"""WorkflowRun 相关 HTTP 端点：创建、查询、驱动、暂停/恢复、阶段重跑与审批。

驱动（/next）依赖 StageExecutorRegistry。容器未注册执行器时返回 409，提示需先
配置执行器，避免无意义的空驱动。审批端点直接调用 WorkflowRun 聚合的审批行为。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status

from manju.application.progress_events import ProgressEventType
from manju.domain.workflow import WorkflowRun, WorkflowRunStatus, WorkflowTemplate
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.api.workflow_i18n import stage_zh, status_zh
from manju.interfaces.schemas.api_models import (
    ApprovalDecisionRequest,
    CreateWorkflowRunRequest,
    StageRunResponse,
    WorkflowRunResponse,
    WorkflowTemplateResponse,
    WorkflowTemplateStageResponse,
)

router = APIRouter(tags=["workflow-runs"])

logger = logging.getLogger("manju.workflow")


def _present_template(template: WorkflowTemplate) -> WorkflowTemplateResponse:
    return WorkflowTemplateResponse(
        template_id=template.template_id,
        version=template.version,
        name=template.name,
        platform=template.platform,
        enabled=template.enabled,
        stages=[
            WorkflowTemplateStageResponse(
                stage_name=s.stage_name,
                stage_type=s.stage_type,
                approval_policy=s.approval_policy,
                depends_on=list(s.depends_on),
            )
            for s in template.stages
        ],
    )


def _present_stage_run(s) -> StageRunResponse:
    snapshot = s.output_snapshot or {}
    return StageRunResponse(
        stage_name=s.stage_name,
        status=str(s.status),
        label=snapshot.get("label"),
        result=snapshot.get("result"),
        error_message=s.error_message,
    )


def _present_run(run: WorkflowRun) -> WorkflowRunResponse:
    return WorkflowRunResponse(
        id=run.id,
        template_id=run.template_id,
        project_id=run.project_id,
        episode_id=run.episode_id,
        status=str(run.status),
        version=run.version,
        stages=[_present_stage_run(s) for s in run.stage_runs],
    )


def _require_run(container: Container, run_id: str) -> WorkflowRun:
    run = container.uow.workflow_runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="workflow run not found")
    return run


def _save(container: Container, run: WorkflowRun) -> None:
    with container.uow:
        container.uow.workflow_runs.add(run)
        container.uow.commit()


@router.get("/workflow-templates", response_model=list[WorkflowTemplateResponse])
def list_workflow_templates(
    container: Container = Depends(get_container),
) -> list[WorkflowTemplateResponse]:
    """列出已注册的工作流模板，供前端动态选择，避免写死不存在的 template_id。"""
    return [_present_template(t) for t in container.templates.values()]


@router.post(
    "/workflow-runs", response_model=WorkflowRunResponse, status_code=status.HTTP_201_CREATED
)
def create_workflow_run(
    payload: CreateWorkflowRunRequest,
    container: Container = Depends(get_container),
) -> WorkflowRunResponse:
    template = container.get_template(payload.template_id)
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="workflow template not found"
        )
    run = container.workflow_start_service.start(
        template, project_id=payload.project_id, episode_id=payload.episode_id
    )
    return _present_run(run)


@router.get("/workflow-runs", response_model=list[WorkflowRunResponse])
def list_workflow_runs(
    project_id: str | None = None,
    episode_id: str | None = None,
    container: Container = Depends(get_container),
) -> list[WorkflowRunResponse]:
    """列出工作流运行，可按 project_id / episode_id 过滤。"""
    runs = container.uow.workflow_runs.list_all()
    if project_id is not None:
        runs = [r for r in runs if r.project_id == project_id]
    if episode_id is not None:
        runs = [r for r in runs if r.episode_id == episode_id]
    return [_present_run(r) for r in runs]


@router.get("/workflow-runs/{run_id}", response_model=WorkflowRunResponse)
def get_workflow_run(
    run_id: str, container: Container = Depends(get_container)
) -> WorkflowRunResponse:
    return _present_run(_require_run(container, run_id))


@router.post("/workflow-runs/{run_id}/next", response_model=WorkflowRunResponse)
def drive_next(
    run_id: str, container: Container = Depends(get_container)
) -> WorkflowRunResponse:
    """驱动工作流推进到下一个阻塞点（等待审批 / 失败 / 完成）。

    依赖已注册的 StageExecutor；缺少执行器时返回 409。驱动过程中按结果发布
    stage.progress / approval.requested / workflow.completed 进度事件。
    """
    run = _require_run(container, run_id)
    logger.info(
        "开始驱动运行 %s，当前状态「%s」",
        run_id,
        status_zh(str(run.status)),
    )
    try:
        result = container.workflow_engine.run_until_blocked(run)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    _save(container, run)

    if result.executed:
        logger.info(
            "本次驱动执行 %d 个阶段：%s",
            len(result.executed),
            "、".join(
                f"{stage_zh(r.stage_name)}({status_zh(str(r.status))})"
                for r in result.executed
            ),
        )
    else:
        logger.info("本次驱动无可执行阶段（可能已完成或等待审批）")

    for record in result.executed:
        container.progress_broker.publish_event(
            workflow_run_id=run.id,
            event_type=ProgressEventType.STAGE_PROGRESS,
            payload={"stage_name": record.stage_name, "status": str(record.status)},
        )
        if record.requires_approval:
            container.progress_broker.publish_event(
                workflow_run_id=run.id,
                event_type=ProgressEventType.APPROVAL_REQUESTED,
                payload={"stage_name": record.stage_name},
            )
    if run.status == WorkflowRunStatus.COMPLETED:
        container.progress_broker.publish_event(
            workflow_run_id=run.id, event_type=ProgressEventType.WORKFLOW_COMPLETED
        )
    logger.info("驱动结束，运行 %s 状态「%s」", run_id, status_zh(str(run.status)))
    return _present_run(run)


@router.post("/workflow-runs/{run_id}/pause", response_model=WorkflowRunResponse)
def pause_workflow_run(
    run_id: str, container: Container = Depends(get_container)
) -> WorkflowRunResponse:
    run = _require_run(container, run_id)
    try:
        run.pause()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    _save(container, run)
    return _present_run(run)


@router.post("/workflow-runs/{run_id}/resume", response_model=WorkflowRunResponse)
def resume_workflow_run(
    run_id: str, container: Container = Depends(get_container)
) -> WorkflowRunResponse:
    run = _require_run(container, run_id)
    try:
        run.resume()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    _save(container, run)
    return _present_run(run)


@router.post("/workflow-runs/{run_id}/stages/{stage_name}/rerun", response_model=WorkflowRunResponse)
def rerun_stage(
    run_id: str, stage_name: str, container: Container = Depends(get_container)
) -> WorkflowRunResponse:
    run = _require_run(container, run_id)
    try:
        run.rerun_stage(stage_name)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    _save(container, run)
    return _present_run(run)


@router.post("/workflow-runs/{run_id}/stages/{stage_name}/approve", response_model=WorkflowRunResponse)
def approve_stage(
    run_id: str,
    stage_name: str,
    payload: ApprovalDecisionRequest,
    container: Container = Depends(get_container),
) -> WorkflowRunResponse:
    run = _require_run(container, run_id)
    try:
        run.approve_stage(stage_name, reviewer_id=payload.reviewer_id, comment=payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    _save(container, run)
    logger.info(
        "审批通过：阶段「%s」，审批人 %s",
        stage_zh(stage_name),
        payload.reviewer_id,
    )
    container.progress_broker.publish_event(
        workflow_run_id=run.id,
        event_type=ProgressEventType.STAGE_PROGRESS,
        payload={"stage_name": stage_name, "decision": "approved"},
    )
    if run.status == WorkflowRunStatus.COMPLETED:
        container.progress_broker.publish_event(
            workflow_run_id=run.id, event_type=ProgressEventType.WORKFLOW_COMPLETED
        )
    return _present_run(run)


@router.post("/workflow-runs/{run_id}/stages/{stage_name}/reject", response_model=WorkflowRunResponse)
def reject_stage(
    run_id: str,
    stage_name: str,
    payload: ApprovalDecisionRequest,
    container: Container = Depends(get_container),
) -> WorkflowRunResponse:
    run = _require_run(container, run_id)
    try:
        run.reject_stage(stage_name, reviewer_id=payload.reviewer_id, comment=payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    _save(container, run)
    logger.info(
        "审批驳回：阶段「%s」，审批人 %s",
        stage_zh(stage_name),
        payload.reviewer_id,
    )
    return _present_run(run)
