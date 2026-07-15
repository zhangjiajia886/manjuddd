"""进度事件 HTTP 端点：SSE 流与历史查询。

GET /workflow-runs/{run_id}/events/stream 以 text/event-stream 推送该运行的进度事件
（stage.progress / approval.requested / artifact.generated / artifact.locked /
workflow.completed）。

实现为长连接：先回放当前缓冲的历史事件，随后订阅 Broker 持续推送新事件，并周期性
发送 SSE 注释心跳维持连接、防止前端误判断线而重连。客户端断开时注销订阅者，避免泄漏。
"""
import logging
import queue
from collections.abc import Iterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from manju.interfaces.api.container import Container, get_container

router = APIRouter(tags=["progress-events"])

logger = logging.getLogger("manju.workflow")

# 心跳间隔（秒）：无新事件时周期发送 SSE 注释帧维持连接，需小于前端/代理空闲超时。
_HEARTBEAT_INTERVAL_SEC = 15.0


@router.get("/workflow-runs/{run_id}/events/stream")
def stream_events(
    run_id: str, container: Container = Depends(get_container)
) -> StreamingResponse:
    broker = container.progress_broker
    history = broker.history(run_id)
    subscriber = broker.subscribe(run_id)
    logger.info("SSE 已连接 run %s，回放 %d 条历史事件", run_id, len(history))

    def _generate() -> Iterator[str]:
        try:
            # 1) 先回放历史，让刚进页面的用户看到已发生的进展
            for event in history:
                yield event.to_sse()
            # 2) 持续推送新事件；无事件时按间隔发送心跳维持连接
            while True:
                try:
                    event = subscriber.get(timeout=_HEARTBEAT_INTERVAL_SEC)
                    yield event.to_sse()
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            broker.unsubscribe(run_id, subscriber)
            logger.info("SSE 断开 run %s", run_id)

    return StreamingResponse(_generate(), media_type="text/event-stream")


@router.get("/workflow-runs/{run_id}/events")
def list_events(
    run_id: str, container: Container = Depends(get_container)
) -> list[dict[str, object]]:
    return [
        {
            "event_type": str(event.event_type),
            "workflow_run_id": event.workflow_run_id,
            "payload": event.payload,
            "occurred_at": event.occurred_at.isoformat(),
        }
        for event in container.progress_broker.history(run_id)
    ]
