"""小说知识库 RAG 流式问答服务测试（二期）。

验证：
- FakeTextEmbedder 中文 bigram 分词使语义检索能区分相关/无关片段；
- NovelKnowledgeQAService 先产 sources、再流式 delta、最后 done；
- 无命中（未入库）时给出友好提示而非空流；
- 网关异常被转为 error 事件而非抛出。
"""
from collections.abc import Iterator

from manju.application.knowledge.ingestion_ports import FakeTextEmbedder
from manju.application.model_governance.gateways import GatewayRequest
from manju.application.novel.novel_knowledge_service import (
    NovelChunkStrategy,
    NovelKnowledgeService,
)
from manju.application.novel.novel_qa_service import NovelKnowledgeQAService
from manju.domain.novel import Novel
from manju.infrastructure.vector_index_adapter import InMemoryVectorIndex


class _StubStreamGateway:
    """逐字产出固定回答的流式网关桩，记录收到的 prompt 以校验上下文注入。"""

    def __init__(self, pieces: list[str]) -> None:
        self._pieces = pieces
        self.last_request: GatewayRequest | None = None

    def invoke(self, request: GatewayRequest):  # pragma: no cover - 未用
        raise NotImplementedError

    def stream(self, request: GatewayRequest) -> Iterator[str]:
        self.last_request = request
        yield from self._pieces


class _RaisingGateway:
    def invoke(self, request: GatewayRequest):  # pragma: no cover - 未用
        raise NotImplementedError

    def stream(self, request: GatewayRequest) -> Iterator[str]:
        raise RuntimeError("provider boom")
        yield  # pragma: no cover - 使其成为生成器


def _novel() -> Novel:
    raw = (
        "第1章 雨夜\n少年走进雨夜遇见神秘人，约定三日后再会。\n"
        "第2章 线索\n他发现了一封旧信，揭开身世的秘密。\n"
        "第3章 决战\n主角第一次反击，击败追兵保住性命。"
    )
    return Novel.create(title="测试小说", raw_content=raw)


def _indexed_service() -> tuple[NovelKnowledgeService, Novel]:
    embedder = FakeTextEmbedder()
    service = NovelKnowledgeService(InMemoryVectorIndex(), embedder)
    novel = _novel()
    service.index(novel, NovelChunkStrategy.BY_CHAPTER)
    return service, novel


# -- 分词检索质量 -----------------------------------------------------------

def test_chinese_tokenizer_ranks_relevant_chapter_first():
    service, novel = _indexed_service()
    hits = service.search(novel.id, "主角第一次反击", top_k=3)
    assert hits
    # 含「反击」的第3章应排在最前，而非随机命中
    assert hits[0].chapter_number == 3
    assert "反击" in hits[0].snippet


def test_chinese_tokenizer_distinguishes_topics():
    service, novel = _indexed_service()
    hits = service.search(novel.id, "旧信 身世 秘密", top_k=1)
    assert hits and hits[0].chapter_number == 2


# -- RAG 流式问答 -----------------------------------------------------------

def test_ask_stream_emits_sources_then_deltas_then_done():
    service, novel = _indexed_service()
    qa = NovelKnowledgeQAService(service)
    gateway = _StubStreamGateway(["主角", "第一次", "反击。"])

    events = list(
        qa.ask_stream(
            novel_id=novel.id,
            question="主角第一次反击发生在哪一章？",
            gateway=gateway,
            provider_id="bailian",
            model_id="qwen-plus",
            top_k=3,
        )
    )

    assert events[0].type == "sources"
    assert events[0].sources  # 至少命中一个片段
    deltas = [e.text for e in events if e.type == "delta"]
    assert "".join(deltas) == "主角第一次反击。"
    assert events[-1].type == "done"
    # 上下文确实把原著片段注入到了 user prompt
    assert gateway.last_request is not None
    user_msg = gateway.last_request.payload["messages"][1]["content"]
    assert "原著片段" in user_msg


def test_ask_stream_without_index_returns_friendly_hint():
    embedder = FakeTextEmbedder()
    service = NovelKnowledgeService(InMemoryVectorIndex(), embedder)
    qa = NovelKnowledgeQAService(service)
    gateway = _StubStreamGateway(["不应被调用"])

    events = list(
        qa.ask_stream(
            novel_id="missing-novel",
            question="任何问题",
            gateway=gateway,
            provider_id="bailian",
            model_id="qwen-plus",
        )
    )

    assert events[0].type == "sources" and not events[0].sources
    assert any(e.type == "delta" and "未检索到" in (e.text or "") for e in events)
    assert events[-1].type == "done"
    assert gateway.last_request is None  # 无命中不应调用 LLM


def test_ask_stream_gateway_error_becomes_error_event():
    service, novel = _indexed_service()
    qa = NovelKnowledgeQAService(service)

    events = list(
        qa.ask_stream(
            novel_id=novel.id,
            question="主角第一次反击？",
            gateway=_RaisingGateway(),
            provider_id="bailian",
            model_id="qwen-plus",
        )
    )

    assert events[0].type == "sources"
    assert events[-1].type == "error"
    assert "boom" in (events[-1].message or "")


def test_ask_stream_blank_question_errors():
    service, novel = _indexed_service()
    qa = NovelKnowledgeQAService(service)
    events = list(
        qa.ask_stream(
            novel_id=novel.id,
            question="   ",
            gateway=_StubStreamGateway([]),
            provider_id="bailian",
            model_id="qwen-plus",
        )
    )
    assert events == [events[0]] and events[0].type == "error"
