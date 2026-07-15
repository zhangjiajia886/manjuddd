"""Golden Case 输入集与回放领域模型（§17.7）。

Golden Case（workflow_test_cases）是为某调用点沉淀的「黄金输入样本」，用于回归校验
模型/提示词变更不破坏既有效果。回放分两种模式：

- dry replay：不调用模型，仅回放黄金输入与已记录的基线输出，用于检视样本本身。
- live replay：真实调用模型并记录一条新的 ModelInvocation，用于对比新旧输出。

领域层只定义样本与回放结果的结构与不变量，真实调用由应用层经网关完成。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class ReplayMode(StrEnum):
    """回放模式：dry 不调用模型，live 调用并记录调用。"""

    DRY = "dry"
    LIVE = "live"


@dataclass
class GoldenCase:
    """某调用点的黄金输入样本（workflow_test_cases 条目）。"""

    id: str
    call_point_id: str
    name: str
    input_payload: dict[str, object] = field(default_factory=dict)
    baseline_output: dict[str, object] | None = None
    tags: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        call_point_id: str,
        name: str,
        input_payload: dict[str, object] | None = None,
        baseline_output: dict[str, object] | None = None,
        tags: list[str] | tuple[str, ...] = (),
    ) -> "GoldenCase":
        """工厂方法：创建黄金输入样本；调用点与名称必填。"""
        if not call_point_id:
            raise ValueError("call_point_id is required")
        if not name:
            raise ValueError("name is required")
        return cls(
            id=str(uuid4()),
            call_point_id=call_point_id,
            name=name,
            input_payload=dict(input_payload or {}),
            baseline_output=dict(baseline_output) if baseline_output is not None else None,
            tags=tuple(tags),
        )

    def set_baseline(self, output: dict[str, object]) -> None:
        """固化基线输出，作为后续回放对比的黄金参照。"""
        self.baseline_output = dict(output)


@dataclass(frozen=True)
class ReplayResult:
    """单个黄金样本的回放结果。"""

    case_id: str
    call_point_id: str
    mode: ReplayMode
    model_invoked: bool
    output: dict[str, object] | None
    baseline_output: dict[str, object] | None
    invocation_id: str | None = None
    matches_baseline: bool | None = None

    @classmethod
    def dry(cls, case: GoldenCase) -> "ReplayResult":
        """dry 回放：不调用模型，回放基线输出。"""
        return cls(
            case_id=case.id,
            call_point_id=case.call_point_id,
            mode=ReplayMode.DRY,
            model_invoked=False,
            output=dict(case.baseline_output) if case.baseline_output is not None else None,
            baseline_output=(
                dict(case.baseline_output) if case.baseline_output is not None else None
            ),
        )

    @classmethod
    def live(
        cls,
        case: GoldenCase,
        output: dict[str, object],
        invocation_id: str,
    ) -> "ReplayResult":
        """live 回放：记录真实调用输出，并与基线比对。"""
        matches: bool | None = None
        if case.baseline_output is not None:
            matches = output == case.baseline_output
        return cls(
            case_id=case.id,
            call_point_id=case.call_point_id,
            mode=ReplayMode.LIVE,
            model_invoked=True,
            output=dict(output),
            baseline_output=(
                dict(case.baseline_output) if case.baseline_output is not None else None
            ),
            invocation_id=invocation_id,
            matches_baseline=matches,
        )
