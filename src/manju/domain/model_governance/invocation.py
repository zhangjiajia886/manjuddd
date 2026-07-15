"""ModelInvocation——记录每一次模型调用（包括 Fake 调用）。"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class InvocationStatus(StrEnum):
    """调用状态：进行中、成功、失败。"""

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass
class ModelInvocation:
    id: str
    call_point_id: str
    provider_id: str
    model_id: str
    status: InvocationStatus = InvocationStatus.PENDING
    input_snapshot: dict[str, object] = field(default_factory=dict)
    output_snapshot: dict[str, object] | None = None
    latency_ms: float | None = None
    cost: float | None = None
    error_message: str | None = None
    stage_run_id: str | None = None
    step_run_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def start(
        cls,
        call_point_id: str,
        provider_id: str,
        model_id: str,
        input_snapshot: dict[str, object] | None = None,
        stage_run_id: str | None = None,
        step_run_id: str | None = None,
    ) -> "ModelInvocation":
        """创建一条处于 PENDING 状态的调用记录。"""
        return cls(
            id=str(uuid4()),
            call_point_id=call_point_id,
            provider_id=provider_id,
            model_id=model_id,
            input_snapshot=dict(input_snapshot or {}),
            stage_run_id=stage_run_id,
            step_run_id=step_run_id,
        )

    def succeed(
        self,
        output_snapshot: dict[str, object],
        latency_ms: float,
        cost: float = 0.0,
    ) -> None:
        """标记调用成功，记录输出、耗时与成本。"""
        self.status = InvocationStatus.SUCCEEDED
        self.output_snapshot = output_snapshot
        self.latency_ms = latency_ms
        self.cost = cost

    def fail(self, error_message: str, latency_ms: float | None = None) -> None:
        """标记调用失败，记录错误信息。"""
        self.status = InvocationStatus.FAILED
        self.error_message = error_message
        self.latency_ms = latency_ms
