import pytest

from manju.application.agent_orchestration.context_package import KnowledgePolicyRegistry
from manju.application.agent_orchestration.hermes_agent import HermesAgent
from manju.application.agent_orchestration.types import HermesDecisionType, HermesIntent
from manju.application.knowledge.ingestion_ports import (
    FakeTextEmbedder,
    FakeTextExtractor,
    ParagraphChunker,
)
from manju.application.knowledge.ingestion_service import KnowledgeIngestionService
from manju.application.knowledge.retrieval_service import KnowledgeRetrievalService
from manju.domain.knowledge import DocumentType, KnowledgePolicy, KnowledgeSource, KnowledgeTag

_DOC = (
    "剧本台词要前置冲突钩子\n\n"
    "第一集结尾留悬念反转\n\n"
    "情绪曲线每 30 秒递进"
).encode("utf-8")


def _build_knowledge() -> tuple[KnowledgeRetrievalService, list[KnowledgeSource]]:
    embedder = FakeTextEmbedder(dim=16)
    from manju.infrastructure.vector_index_adapter import InMemoryVectorIndex

    index = InMemoryVectorIndex()
    ingestion = KnowledgeIngestionService(
        extractor=FakeTextExtractor(),
        chunker=ParagraphChunker(max_chars=200),
        embedder=embedder,
        vector_index=index,
    )
    source = ingestion.ingest(
        title="编剧手册", doc_type=DocumentType.MARKDOWN, raw=_DOC,
        tags=(KnowledgeTag(name="编剧"),),
    )
    retrieval = KnowledgeRetrievalService(embedder=embedder, vector_index=index)
    return retrieval, [source]


def _ctx() -> dict[str, object]:
    return {
        "project_id": "project-1",
        "episode_id": "episode-1",
        "workflow_run_id": "wf-1",
    }


def _script_agent(**kwargs) -> HermesAgent:
    return HermesAgent(**kwargs)


def test_context_package_without_registry_has_no_knowledge() -> None:
    agent = _script_agent()
    decision = agent.handle("生成第一集剧本台词", context=_ctx())
    assert decision.decision_type == HermesDecisionType.EXECUTE

    package = agent.build_context_package(decision, query="钩子", stage_run_id="sr-1")
    assert package.has_knowledge is False
    assert package.knowledge_usage is None


def test_stage_without_policy_cannot_retrieve_knowledge() -> None:
    retrieval, sources = _build_knowledge()
    # 审定知识，但 registry 未给该 stage 绑定策略
    sources[0].submit_for_review()
    sources[0].approve()
    agent = _script_agent(
        knowledge_registry=KnowledgePolicyRegistry(),
        knowledge_retrieval=retrieval,
        knowledge_source_provider=lambda: sources,
    )
    decision = agent.handle("生成第一集剧本台词", context=_ctx())

    package = agent.build_context_package(decision, query="钩子", stage_run_id="sr-1")
    assert package.has_knowledge is False


def test_unapproved_knowledge_not_in_context_package() -> None:
    retrieval, sources = _build_knowledge()  # 来源未审核
    policy = KnowledgePolicy.create(stage_name="episode_script")
    agent = _script_agent(
        knowledge_registry=KnowledgePolicyRegistry([policy]),
        knowledge_retrieval=retrieval,
        knowledge_source_provider=lambda: sources,
    )
    decision = agent.handle("生成第一集剧本台词", context=_ctx())

    package = agent.build_context_package(decision, query="钩子 冲突", stage_run_id="sr-1")
    assert package.knowledge_context == ()
    # 仍记录了一次使用（命中为空）
    assert package.knowledge_usage is not None
    assert package.knowledge_usage.citations == ()


def test_approved_knowledge_enters_context_and_records_usage() -> None:
    retrieval, sources = _build_knowledge()
    sources[0].submit_for_review()
    sources[0].approve()
    policy = KnowledgePolicy.create(stage_name="episode_script", top_k=3)
    agent = _script_agent(
        knowledge_registry=KnowledgePolicyRegistry([policy]),
        knowledge_retrieval=retrieval,
        knowledge_source_provider=lambda: sources,
    )
    decision = agent.handle("生成第一集剧本台词", context=_ctx())

    package = agent.build_context_package(
        decision, query="冲突 钩子 悬念", stage_run_id="sr-1"
    )
    assert package.has_knowledge is True
    assert package.knowledge_usage is not None
    assert package.knowledge_usage.stage_run_id == "sr-1"
    assert package.knowledge_usage.policy_id == policy.id
    assert all(c.source_id == sources[0].id for c in package.knowledge_context)


def test_non_executable_decision_cannot_build_package() -> None:
    agent = _script_agent()
    decision = agent.handle("生成剧本", context={"project_id": "project-1"})
    assert decision.decision_type == HermesDecisionType.ASK_FOR_INFO

    with pytest.raises(ValueError, match="executable"):
        agent.build_context_package(decision, query="x", stage_run_id="sr-1")
