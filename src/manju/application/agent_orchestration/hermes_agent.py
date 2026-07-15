from collections.abc import Callable

from manju.application.agent_orchestration.components import (
    DomainContextBuilder,
    PolicyGuard,
    ResultSummarizer,
    StageRequestPlanner,
    required_entities,
)
from manju.application.agent_orchestration.context_package import (
    AgentContextPackage,
    KnowledgePolicyRegistry,
)
from manju.application.agent_orchestration.intent import (
    EntityResolver,
    IntentClassifier,
)
from manju.application.agent_orchestration.policy import (
    HermesAgentPolicy,
    WorkflowRouter,
)
from manju.application.agent_orchestration.types import (
    HermesDecision,
    HermesDecisionType,
    HermesIntent,
    HermesTrace,
    ResolvedEntities,
)
from manju.application.knowledge.retrieval_service import KnowledgeRetrievalService
from manju.domain.artifact import Artifact
from manju.domain.knowledge import KnowledgeSource


class HermesAgent:
    def __init__(
        self,
        policy: HermesAgentPolicy | None = None,
        artifact_lookup: Callable[[str], Artifact | None] | None = None,
        knowledge_registry: KnowledgePolicyRegistry | None = None,
        knowledge_retrieval: KnowledgeRetrievalService | None = None,
        knowledge_source_provider: Callable[[], list[KnowledgeSource]] | None = None,
    ) -> None:
        self._policy = policy or HermesAgentPolicy()
        self._classifier = IntentClassifier()
        self._resolver = EntityResolver()
        self._router = WorkflowRouter()
        self._context_builder = DomainContextBuilder()
        self._guard = PolicyGuard(self._policy)
        self._planner = StageRequestPlanner()
        self._summarizer = ResultSummarizer()
        self._artifact_lookup = artifact_lookup or (lambda artifact_id: None)
        self._knowledge_registry = knowledge_registry
        self._knowledge_retrieval = knowledge_retrieval
        self._knowledge_source_provider = knowledge_source_provider or (lambda: [])
        self._traces: list[HermesTrace] = []

    @property
    def traces(self) -> list[HermesTrace]:
        return list(self._traces)

    def handle(
        self,
        user_input: str,
        context: dict[str, object] | None = None,
    ) -> HermesDecision:
        intent = self._classifier.classify(user_input)
        entities = self._resolver.resolve(user_input, context)

        decision = self._decide(user_input, intent, entities, context or {})
        self._traces.append(HermesTrace.from_decision(user_input, decision))
        return decision

    def build_context_package(
        self,
        decision: HermesDecision,
        query: str,
        stage_run_id: str,
    ) -> AgentContextPackage:
        """为可执行决策装配 Agent 上下文包。

        知识上下文只能经由绑定到 stage 的 KnowledgePolicy 检索；未配置策略、
        未配置检索服务，或决策不可执行时，知识上下文为空。检索命中会记录
        一条 KnowledgeUsage 以便溯源。
        """
        if decision.decision_type != HermesDecisionType.EXECUTE or decision.stage_request is None:
            raise ValueError("Only executable decision can build a context package")

        stage_request = decision.stage_request
        domain_context = dict(stage_request.context)

        if self._knowledge_registry is None or self._knowledge_retrieval is None:
            return AgentContextPackage(
                stage_name=stage_request.stage_name,
                domain_context=domain_context,
            )

        policy = self._knowledge_registry.for_stage(stage_request.stage_name)
        if policy is None:
            return AgentContextPackage(
                stage_name=stage_request.stage_name,
                domain_context=domain_context,
            )

        usage = self._knowledge_retrieval.search_and_record(
            policy=policy,
            query=query,
            sources=self._knowledge_source_provider(),
            stage_run_id=stage_run_id,
        )
        return AgentContextPackage(
            stage_name=stage_request.stage_name,
            domain_context=domain_context,
            knowledge_context=usage.citations,
            knowledge_usage=usage,
        )

    def summarize_result(
        self,
        intent: HermesIntent,
        stage_outputs: list[dict[str, object]],
    ) -> HermesDecision:
        message = self._summarizer.summarize(intent, stage_outputs)
        decision = HermesDecision(
            decision_type=HermesDecisionType.SUMMARY,
            intent=intent,
            message=message,
        )
        self._traces.append(HermesTrace.from_decision("<result_summary>", decision))
        return decision

    def _decide(
        self,
        user_input: str,
        intent: HermesIntent,
        entities: ResolvedEntities,
        context: dict[str, object],
    ) -> HermesDecision:
        intent_error = self._guard.check_intent(intent)
        if intent_error:
            return HermesDecision(
                decision_type=HermesDecisionType.REJECT,
                intent=intent,
                message=intent_error,
                entities=entities,
            )

        missing = entities.missing(required_entities(intent))
        if missing:
            return HermesDecision(
                decision_type=HermesDecisionType.ASK_FOR_INFO,
                intent=intent,
                message=f"缺少必要信息：{', '.join(missing)}",
                entities=entities,
                missing_fields=missing,
            )

        stage_name = self._router.route(intent, entities.stage_name)
        if stage_name is None:
            return HermesDecision(
                decision_type=HermesDecisionType.REJECT,
                intent=intent,
                message=f"无法为意图 {intent} 找到可路由的 Stage",
                entities=entities,
            )

        stage_error = self._guard.check_stage(stage_name)
        if stage_error:
            return HermesDecision(
                decision_type=HermesDecisionType.REJECT,
                intent=intent,
                message=stage_error,
                entities=entities,
            )

        artifact = (
            self._artifact_lookup(entities.artifact_id) if entities.artifact_id else None
        )
        lock_error = self._guard.check_artifact_lock(artifact)
        if lock_error:
            return HermesDecision(
                decision_type=HermesDecisionType.REJECT,
                intent=intent,
                message=lock_error,
                entities=entities,
            )

        domain_context = self._context_builder.build(entities, context.get("extra"))
        workflow_run_id = str(context.get("workflow_run_id", ""))
        stage_request = self._planner.plan(
            workflow_run_id=workflow_run_id,
            stage_name=stage_name,
            intent=intent,
            entities=entities,
            context=domain_context,
        )
        return HermesDecision(
            decision_type=HermesDecisionType.EXECUTE,
            intent=intent,
            message=f"已规划阶段执行请求：{stage_name}",
            entities=entities,
            stage_request=stage_request,
        )
