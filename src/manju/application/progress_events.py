"""进度事件（Progress Events）——工作台实时进度的应用层支撑。

对应 §16.2。把工作流执行过程中的关键节点建模为统一的 ProgressEvent，并提供一个
进程内 Broker 按 workflow_run_id 缓冲事件，供 SSE / WebSocket 接口拉取或推送。

事件类型对齐 TODO：
- stage.progress：阶段进度更新。
- approval.requested：阶段进入等待审批。
- artifact.generated：产物生成。
- artifact.locked：产物锁定。
- workflow.completed：工作流完成。

真实部署可用 Redis Pub/Sub 等替换 Broker，本实现保持纯内存、可测试。
"""
import logging
import queue
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

logger = logging.getLogger("manju.workflow")


class ProgressEventType(StrEnum):
    """进度事件类型。"""

    STAGE_PROGRESS = "stage.progress"
    STAGE_NODE = "stage.node"
    APPROVAL_REQUESTED = "approval.requested"
    ARTIFACT_GENERATED = "artifact.generated"
    ARTIFACT_LOCKED = "artifact.locked"
    WORKFLOW_COMPLETED = "workflow.completed"


@dataclass(frozen=True)
class ProgressEvent:
    """进度事件值对象：标识一次工作流进展，附带载荷。"""

    workflow_run_id: str
    event_type: ProgressEventType
    payload: dict[str, object] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_sse(self) -> str:
        """序列化为 SSE 文本帧：event 行 + data 行，以空行结束。"""
        import json

        data = json.dumps(
            {
                "workflow_run_id": self.workflow_run_id,
                "payload": self.payload,
                "occurred_at": self.occurred_at.isoformat(),
            },
            ensure_ascii=False,
        )
        return f"event: {self.event_type}\ndata: {data}\n\n"


class ProgressEventBroker:
    """进程内进度事件 Broker：按 workflow_run_id 缓冲并回放事件。

    除历史缓冲外，维护每个运行的实时订阅者队列，支持 SSE 长连接：发布事件时
    同步投递给所有在线订阅者，实现「回放历史 + 持续推送新事件」。
    """

    def __init__(self) -> None:
        self._buffers: dict[str, list[ProgressEvent]] = defaultdict(list)
        self._subscribers: dict[str, list[queue.Queue[ProgressEvent]]] = defaultdict(list)

    def publish(self, event: ProgressEvent) -> ProgressEvent:
        """发布一个进度事件到对应运行的缓冲区，并投递给在线订阅者。"""
        self._buffers[event.workflow_run_id].append(event)
        subscribers = list(self._subscribers.get(event.workflow_run_id, []))
        for q in subscribers:
            q.put(event)
        logger.debug(
            "发布事件 %s → run %s，订阅者 %d，载荷 %s",
            event.event_type,
            event.workflow_run_id,
            len(subscribers),
            event.payload,
        )
        return event

    def subscribe(self, workflow_run_id: str) -> queue.Queue[ProgressEvent]:
        """注册一个实时订阅者队列；调用方负责在断开时 unsubscribe。"""
        q: queue.Queue[ProgressEvent] = queue.Queue()
        self._subscribers[workflow_run_id].append(q)
        logger.debug(
            "新增订阅者 run %s，当前在线 %d",
            workflow_run_id,
            len(self._subscribers[workflow_run_id]),
        )
        return q

    def unsubscribe(self, workflow_run_id: str, q: queue.Queue[ProgressEvent]) -> None:
        """注销订阅者队列，避免连接泄漏。"""
        subscribers = self._subscribers.get(workflow_run_id)
        if subscribers and q in subscribers:
            subscribers.remove(q)
            logger.debug(
                "注销订阅者 run %s，剩余在线 %d",
                workflow_run_id,
                len(subscribers),
            )

    def publish_event(
        self,
        workflow_run_id: str,
        event_type: ProgressEventType,
        payload: dict[str, object] | None = None,
    ) -> ProgressEvent:
        """构建并发布一个进度事件。"""
        return self.publish(
            ProgressEvent(
                workflow_run_id=workflow_run_id,
                event_type=event_type,
                payload=payload or {},
            )
        )

    def history(self, workflow_run_id: str) -> list[ProgressEvent]:
        """返回某运行已缓冲的全部进度事件（按发生顺序）。"""
        return list(self._buffers.get(workflow_run_id, []))

    def clear(self, workflow_run_id: str | None = None) -> None:
        if workflow_run_id is None:
            self._buffers.clear()
        else:
            self._buffers.pop(workflow_run_id, None)
