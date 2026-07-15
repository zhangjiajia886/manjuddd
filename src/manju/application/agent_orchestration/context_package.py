"""AgentContextPackage 与 KnowledgePolicyRegistry——Agent 上下文装配与知识策略路由。

- AgentContextPackage：喂给业务 Agent 的只读上下文包，聚合领域上下文与知识上下文。
  知识上下文只能来自受 KnowledgePolicy 约束的检索结果，未审核知识不会进入。
- KnowledgePolicyRegistry：按 stage_name 路由 KnowledgePolicy，是 Agent 检索知识的
  唯一入口，确保 Agent 不能绕过策略自由检索。
"""
from dataclasses import dataclass, field

from manju.domain.knowledge import KnowledgeCitation, KnowledgePolicy, KnowledgeUsage


@dataclass(frozen=True)
class AgentContextPackage:
    """Agent 上下文包：领域上下文 + 受策略约束的知识上下文。"""

    stage_name: str
    domain_context: dict[str, object] = field(default_factory=dict)
    knowledge_context: tuple[KnowledgeCitation, ...] = ()
    knowledge_usage: KnowledgeUsage | None = None

    @property
    def has_knowledge(self) -> bool:
        return bool(self.knowledge_context)


class KnowledgePolicyRegistry:
    """知识策略注册表：按 stage 路由 KnowledgePolicy。

    每个 stage 至多绑定一个策略；未注册策略的 stage 不允许检索知识，
    以此保证 Agent 只能按 KnowledgePolicy 检索。
    """

    def __init__(self, policies: list[KnowledgePolicy] | None = None) -> None:
        self._by_stage: dict[str, KnowledgePolicy] = {}
        for policy in policies or []:
            self.register(policy)

    def register(self, policy: KnowledgePolicy) -> None:
        self._by_stage[policy.stage_name] = policy

    def for_stage(self, stage_name: str) -> KnowledgePolicy | None:
        return self._by_stage.get(stage_name)
