"""ModelSelectionDecision——模型选择决策实体。

对应 §17.2 / §17.3。记录「从某次试用会话中选定某调用点的最佳模型」这一决策，
作为后续写入 ModelBinding / WorkflowModelBinding 的依据与溯源。决策本身不直接修改
绑定，由应用层据此调用绑定仓储，保持职责单一。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4


@dataclass
class ModelSelectionDecision:
    """模型选择决策：为某调用点选定供应商+模型，并溯源到试用会话。"""

    id: str
    call_point_id: str
    provider_id: str
    model_id: str
    trial_session_id: str | None = None
    trial_result_id: str | None = None
    comprehensive_score: float | None = None
    reason: str = ""
    decided_by: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        call_point_id: str,
        provider_id: str,
        model_id: str,
        trial_session_id: str | None = None,
        trial_result_id: str | None = None,
        comprehensive_score: float | None = None,
        reason: str = "",
        decided_by: str | None = None,
    ) -> "ModelSelectionDecision":
        """工厂方法：创建一条选择决策；调用点/供应商/模型必填。"""
        if not call_point_id:
            raise ValueError("call_point_id is required")
        if not provider_id or not model_id:
            raise ValueError("provider_id and model_id are required")
        return cls(
            id=str(uuid4()),
            call_point_id=call_point_id,
            provider_id=provider_id,
            model_id=model_id,
            trial_session_id=trial_session_id,
            trial_result_id=trial_result_id,
            comprehensive_score=comprehensive_score,
            reason=reason,
            decided_by=decided_by,
        )
