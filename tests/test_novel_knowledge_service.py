"""小说知识库应用服务测试（二期 M-A3）。"""
from manju.application.knowledge.ingestion_ports import FakeTextEmbedder
from manju.application.novel.novel_knowledge_service import (
    NovelChunkStrategy,
    NovelKnowledgeService,
    _MAX_CHUNK_CHARS,
)
from manju.domain.novel import KnowledgeStatus, Novel
from manju.infrastructure.vector_index_adapter import InMemoryVectorIndex


def _novel() -> Novel:
    raw = (
        "第1章 雨夜\n少年走进雨夜遇见神秘人。\n"
        "第2章 线索\n他发现了一封旧信揭开秘密。\n"
        "第3章 真相\n谜底终于揭晓真相大白。"
    )
    return Novel.create(title="测试", raw_content=raw)


def _service() -> NovelKnowledgeService:
    return NovelKnowledgeService(InMemoryVectorIndex(), FakeTextEmbedder())


def test_index_by_chapter_marks_status():
    novel = _novel()
    service = _service()
    count = service.index(novel, NovelChunkStrategy.BY_CHAPTER)
    assert count == 3
    assert novel.knowledge_status == KnowledgeStatus.INDEXED


def test_index_by_paragraph_produces_more_blocks():
    raw = "第1章 标题\n第一段。\n\n第二段。\n\n第三段。"
    novel = Novel.create(title="多段", raw_content=raw)
    service = _service()
    count = service.index(novel, NovelChunkStrategy.BY_PARAGRAPH)
    assert count == 3


def test_search_returns_hits_with_metadata():
    novel = _novel()
    service = _service()
    service.index(novel)
    hits = service.search(novel.id, "线索 旧信", top_k=3)
    assert len(hits) >= 1
    top = hits[0]
    assert top.chapter_number >= 1
    assert top.snippet
    assert top.chunk_id


def test_search_isolated_per_novel():
    service = _service()
    a = _novel()
    b = Novel.create(title="另一本", raw_content="第1章 别的\n完全不同的内容。")
    service.index(a)
    service.index(b)
    # 检索 b 的命名空间，不应混入 a 的章节。
    hits = service.search(b.id, "内容", top_k=10)
    assert all("别的" in h.chapter_title or h.snippet for h in hits)
    # b 只有 1 章，命中不超过 1 块。
    assert len(hits) == 1


def test_search_empty_when_not_indexed():
    service = _service()
    hits = service.search("never-indexed", "任意", top_k=5)
    assert hits == []


def test_long_chapter_split_into_multiple_chunks():
    # 超长章节（远超单块上限）必须被二次切分，避免 embedding 超 token 报错。
    long_body = "这是一段测试正文。" * 800  # 约 7200 字，远超上限
    raw = f"第1章 巨章\n{long_body}"
    novel = Novel.create(title="长章", raw_content=raw)
    service = _service()
    count = service.index(novel, NovelChunkStrategy.BY_CHAPTER)
    assert count > 1
    # 检索仍可命中，且每块长度不超过上限。
    hits = service.search(novel.id, "测试正文", top_k=20)
    assert hits
    assert all(len(h.snippet) <= _MAX_CHUNK_CHARS for h in hits)


def test_enforce_limit_respects_boundary_and_cap():
    block = "句一。" * 1000  # 3000 字
    pieces = NovelKnowledgeService._enforce_limit(block)
    assert len(pieces) >= 2
    assert all(len(p) <= _MAX_CHUNK_CHARS for p in pieces)
    # 无损：拼接后字符数与原文一致（仅在边界处去除空白）。
    assert sum(len(p) for p in pieces) == len(block)
