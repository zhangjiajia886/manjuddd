"""GoldenParameterSet——黄金参数沉淀（§17.7）。

把某调用点经评测验证为最佳的「模型 + 提示词版本 + 调用参数」固化为可复用的黄金参数集，
作为默认绑定与新 WorkflowRun 的推荐起点。沉淀来源溯源到选择决策或试用会话，便于审计
「为什么这组参数是黄金的」。黄金参数是只读的经验结晶，更新即产生新版本，不就地篡改。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4


@dataclass
class GoldenParameterSet:
    """某调用点的黄金参数集：固化最佳模型与提示词及调用参数。"""

    id: str
    call_point_id: str
    provider_id: str
    model_id: str
    version: int
    prompt_template_id: str | None = None
    prompt_version: int | None = None
    parameters: dict[str, object] = field(default_factory=dict)
    source_decision_id: str | None = None
    comprehensive_score: float | None = None
    note: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        call_point_id: str,
        provider_id: str,
        model_id: str,
        version: int = 1,
        prompt_template_id: str | None = None,
        prompt_version: int | None = None,
        parameters: dict[str, object] | None = None,
        source_decision_id: str | None = None,
        comprehensive_score: float | None = None,
        note: str = "",
    ) -> "GoldenParameterSet":
        """工厂方法：沉淀一组黄金参数；调用点/供应商/模型必填，版本从 1 起。"""
        if not call_point_id:
            raise ValueError("call_point_id is required")
        if not provider_id or not model_id:
            raise ValueError("provider_id and model_id are required")
        if version < 1:
            raise ValueError("version must be >= 1")
        return cls(
            id=str(uuid4()),
            call_point_id=call_point_id,
            provider_id=provider_id,
            model_id=model_id,
            version=version,
            prompt_template_id=prompt_template_id,
            prompt_version=prompt_version,
            parameters=dict(parameters or {}),
            source_decision_id=source_decision_id,
            comprehensive_score=comprehensive_score,
            note=note,
        )

    def next_version(
        self,
        provider_id: str,
        model_id: str,
        prompt_template_id: str | None = None,
        prompt_version: int | None = None,
        parameters: dict[str, object] | None = None,
        source_decision_id: str | None = None,
        comprehensive_score: float | None = None,
        note: str = "",
    ) -> "GoldenParameterSet":
        """据当前集生成同一调用点的下一版黄金参数（不就地修改，保留历史）。"""
        return GoldenParameterSet.create(
            call_point_id=self.call_point_id,
            provider_id=provider_id,
            model_id=model_id,
            version=self.version + 1,
            prompt_template_id=prompt_template_id,
            prompt_version=prompt_version,
            parameters=parameters,
            source_decision_id=source_decision_id,
            comprehensive_score=comprehensive_score,
            note=note,
        )
