"""小说域 SQL 持久化层测试：上传 / 分析 / 知识库入库三类数据落库往返。

核心验证「重启不丢」：写入后新建一个指向同一库的 store（模拟进程重启），
仍能读回同一份数据；并验证与现有应用服务集成时状态正确写回。

后端用 SQLite 文件（等价覆盖 SQLAlchemy Core 路径，CI 无需 MySQL 服务）。
"""
from manju.application.knowledge.ingestion_ports import FakeTextEmbedder
from manju.application.novel.analysis_ports import FakeNovelAnalyzer
from manju.application.novel.analysis_service import NovelAnalysisService
from manju.application.novel.novel_knowledge_service import (
    NovelChunkStrategy,
    NovelKnowledgeService,
)
from manju.domain.novel import AnalysisStatus, KnowledgeStatus, Novel
from manju.infrastructure.sql_persistence import (
    SqlNovelAnalysisRepository,
    SqlNovelRepository,
    SqlStore,
    SqlVectorIndex,
)


def _url(tmp_path) -> str:
    return f"sqlite:///{tmp_path / 'store.sqlite3'}"


def _store(tmp_path) -> SqlStore:
    return SqlStore(_url(tmp_path))


def _novel() -> Novel:
    raw = (
        "第1章 雨夜\n少年走进雨夜遇见神秘人。\n"
        "第2章 线索\n他发现了一封旧信揭开秘密。\n"
        "第3章 真相\n谜底终于揭晓真相大白。"
    )
    return Novel.create(title="持久化测试", author="作者甲", raw_content=raw)


def test_novel_roundtrip_survives_reopen(tmp_path):
    url = _url(tmp_path)
    novel = _novel()
    SqlNovelRepository(SqlStore(url)).add(novel)

    # 新建 store 指向同一库 = 模拟进程重启。
    repo = SqlNovelRepository(SqlStore(url))
    loaded = repo.get(novel.id)
    assert loaded is not None
    assert loaded.title == "持久化测试"
    assert loaded.author == "作者甲"
    assert loaded.chapter_count == 3
    assert loaded.chapters[1].title == "线索"
    assert [n.id for n in repo.list_all()] == [novel.id]


def test_list_summaries_returns_lightweight_view(tmp_path):
    url = _url(tmp_path)
    SqlNovelRepository(SqlStore(url)).add(_novel())

    # 重开连接，确保读的是落库的 summary 列而非内存对象。
    summaries = SqlNovelRepository(SqlStore(url)).list_summaries()
    assert len(summaries) == 1
    s = summaries[0]
    assert s.title == "持久化测试"
    assert s.author == "作者甲"
    assert s.chapter_count == 3
    assert s.word_count > 0


def test_novel_status_update_is_persisted(tmp_path):
    url = _url(tmp_path)
    repo = SqlNovelRepository(SqlStore(url))
    novel = _novel()
    repo.add(novel)

    novel.mark_analysis_completed()
    novel.mark_knowledge_indexed()
    repo.add(novel)  # 显式写回

    reloaded = SqlNovelRepository(SqlStore(url)).get(novel.id)
    assert reloaded.analysis_status == AnalysisStatus.COMPLETED
    assert reloaded.knowledge_status == KnowledgeStatus.INDEXED


def test_analysis_report_roundtrip(tmp_path):
    url = _url(tmp_path)
    novel = _novel()
    service = NovelAnalysisService(
        FakeNovelAnalyzer(),
        SqlNovelAnalysisRepository(SqlStore(url)),
        novel_repository=SqlNovelRepository(SqlStore(url)),
    )
    analysis = service.analyze(novel)
    assert analysis.is_complete

    reloaded = SqlNovelAnalysisRepository(SqlStore(url)).get(novel.id)
    assert reloaded is not None
    assert reloaded.is_complete
    assert len(reloaded.completed_dimensions) == 9


def test_analysis_writes_back_novel_status(tmp_path):
    url = _url(tmp_path)
    novel_repo = SqlNovelRepository(SqlStore(url))
    novel = _novel()
    novel_repo.add(novel)

    service = NovelAnalysisService(
        FakeNovelAnalyzer(),
        SqlNovelAnalysisRepository(SqlStore(url)),
        novel_repository=novel_repo,
    )
    service.analyze(novel)

    # 持久化模式下分析完成状态应已写回小说仓储。
    reloaded = SqlNovelRepository(SqlStore(url)).get(novel.id)
    assert reloaded.analysis_status == AnalysisStatus.COMPLETED


def test_vector_index_roundtrip_and_search(tmp_path):
    url = _url(tmp_path)
    novel = _novel()
    service = NovelKnowledgeService(SqlVectorIndex(SqlStore(url)), FakeTextEmbedder())
    count = service.index(novel, NovelChunkStrategy.BY_CHAPTER)
    assert count == 3

    # 重开连接后检索仍命中（向量已落库）。
    reopened = NovelKnowledgeService(SqlVectorIndex(SqlStore(url)), FakeTextEmbedder())
    hits = reopened.search(novel.id, "线索 旧信", top_k=3)
    assert len(hits) >= 1
    assert hits[0].snippet


def test_vector_index_isolated_per_collection(tmp_path):
    store = _store(tmp_path)
    service = NovelKnowledgeService(SqlVectorIndex(store), FakeTextEmbedder())
    a = _novel()
    b = Novel.create(title="另一本", raw_content="第1章 别的\n完全不同的内容。")
    service.index(a)
    service.index(b)
    hits = service.search(b.id, "内容", top_k=10)
    assert len(hits) == 1
