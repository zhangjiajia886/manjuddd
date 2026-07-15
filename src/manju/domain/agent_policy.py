"""AgentPolicy 聚合：固化 Agent 的能力边界与质量门禁。

约束某个 Agent 允许/禁止的动作、可用工具、可调用的模型调用点、最大迭代次数
以及质量门禁，并支持按版本启用/停用。Domain 层不依赖任何外部框架。
"""
from dataclasses import dataclass, field
from uuid import uuid4


@dataclass(frozen=True)
class QualityGate:
    """质量门禁值对象：定义最低质量分与最大重试次数。"""

    min_quality_score: float = 0.0
    max_retries: int = 3

    def passes(self, quality_score: float | None) -> bool:
        """判断给定质量分是否通过门禁；缺省分仅在无最低要求时通过。"""
        if quality_score is None:
            return self.min_quality_score <= 0.0
        return quality_score >= self.min_quality_score


@dataclass
class AgentPolicy:
    id: str
    policy_id: str
    policy_version: int
    allowed_actions: frozenset[str] = field(default_factory=frozenset)
    forbidden_actions: frozenset[str] = field(default_factory=frozenset)
    tool_allowlist: frozenset[str] = field(default_factory=frozenset)
    model_call_points: frozenset[str] = field(default_factory=frozenset)
    max_iterations: int = 1
    quality_gate: QualityGate = field(default_factory=QualityGate)
    enabled: bool = True

    @classmethod
    def create(
        cls,
        policy_id: str,
        policy_version: int,
        allowed_actions: set[str] | None = None,
        forbidden_actions: set[str] | None = None,
        tool_allowlist: set[str] | None = None,
        model_call_points: set[str] | None = None,
        max_iterations: int = 1,
        quality_gate: QualityGate | None = None,
    ) -> "AgentPolicy":
        """工厂方法：创建策略并生成唯一 id，校验最大迭代次数合法。"""
        if max_iterations < 1:
            raise ValueError("max_iterations must be at least 1")
        return cls(
            id=str(uuid4()),
            policy_id=policy_id,
            policy_version=policy_version,
            allowed_actions=frozenset(allowed_actions or set()),
            forbidden_actions=frozenset(forbidden_actions or set()),
            tool_allowlist=frozenset(tool_allowlist or set()),
            model_call_points=frozenset(model_call_points or set()),
            max_iterations=max_iterations,
            quality_gate=quality_gate or QualityGate(),
        )

    def allows_action(self, action: str) -> bool:
        """判断动作是否被允许：先看黑名单，再看白名单（白名单非空时生效）。"""
        if action in self.forbidden_actions:
            return False
        if self.allowed_actions and action not in self.allowed_actions:
            return False
        return True

    def ensure_action_allowed(self, action: str) -> None:
        """校验动作合法，不合法时抛出异常（供执行前强制拦截）。"""
        if action in self.forbidden_actions:
            raise ValueError(f"Action {action} is forbidden by policy {self.policy_id}")
        if self.allowed_actions and action not in self.allowed_actions:
            raise ValueError(f"Action {action} is not allowed by policy {self.policy_id}")

    def allows_tool(self, tool: str) -> bool:
        """判断工具是否在白名单内；白名单为空表示不限制。"""
        if not self.tool_allowlist:
            return True
        return tool in self.tool_allowlist

    def allows_model_call_point(self, call_point_id: str) -> bool:
        """判断模型调用点是否被允许；列表为空表示不限制。"""
        if not self.model_call_points:
            return True
        return call_point_id in self.model_call_points

    def disable(self) -> None:
        """停用该策略版本。"""
        self.enabled = False

    def enable(self) -> None:
        """启用该策略版本。"""
        self.enabled = True

    def snapshot(self) -> dict[str, object]:
        """导出策略快照，供 StageRun 固化当时使用的策略配置。"""
        return {
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "allowed_actions": sorted(self.allowed_actions),
            "forbidden_actions": sorted(self.forbidden_actions),
            "tool_allowlist": sorted(self.tool_allowlist),
            "model_call_points": sorted(self.model_call_points),
            "max_iterations": self.max_iterations,
            "quality_gate": {
                "min_quality_score": self.quality_gate.min_quality_score,
                "max_retries": self.quality_gate.max_retries,
            },
            "enabled": self.enabled,
        }
