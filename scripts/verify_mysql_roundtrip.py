#!/usr/bin/env python
"""真实 MySQL 端到端往返验证：小说 / 分析 / 向量 三类数据写入后重开连接读回。

验证应用层经 MySQL 持久化真正可用（区别于 SQLite 测试）。会写入并随后删除
本次验证数据（按 novel_id 精确清理），不影响其它记录。
用法：python scripts/verify_mysql_roundtrip.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from sqlalchemy import delete  # noqa: E402

from manju.application.knowledge.ingestion_ports import FakeTextEmbedder  # noqa: E402
from manju.application.novel.analysis_ports import FakeNovelAnalyzer  # noqa: E402
from manju.application.novel.analysis_service import NovelAnalysisService  # noqa: E402
from manju.application.novel.novel_knowledge_service import (  # noqa: E402
    NovelChunkStrategy,
    NovelKnowledgeService,
)
from manju.bootstrap.settings import get_settings  # noqa: E402
from manju.domain.novel import AnalysisStatus, Novel  # noqa: E402
from manju.infrastructure.sql_persistence import (  # noqa: E402
    SqlNovelAnalysisRepository,
    SqlNovelRepository,
    SqlStore,
    SqlVectorIndex,
)


def main() -> None:
    settings = get_settings()
    url = settings.sqlalchemy_database_url
    prefix = settings.mysql_table_prefix
    print(f"[db] {url} (prefix={prefix})")

    store = SqlStore(url, table_prefix=prefix, create_tables=False)
    novel = Novel.create(
        title="MySQL端到端验证",
        author="验证甲",
        raw_content="第1章 雨夜\n少年走进雨夜遇见神秘人。\n第2章 线索\n他发现一封旧信揭开秘密。",
    )
    nid = novel.id

    # 1) 小说写入 + 分析（含状态写回） + 入库
    SqlNovelRepository(store).add(novel)
    NovelAnalysisService(
        FakeNovelAnalyzer(),
        SqlNovelAnalysisRepository(store),
        novel_repository=SqlNovelRepository(store),
    ).analyze(novel)
    NovelKnowledgeService(SqlVectorIndex(store), FakeTextEmbedder()).index(
        novel, NovelChunkStrategy.BY_CHAPTER
    )

    # 2) 重开连接（模拟进程重启）读回
    store2 = SqlStore(url, table_prefix=prefix, create_tables=False)
    got = SqlNovelRepository(store2).get(nid)
    report = SqlNovelAnalysisRepository(store2).get(nid)
    hits = NovelKnowledgeService(SqlVectorIndex(store2), FakeTextEmbedder()).search(
        nid, "线索 旧信", top_k=2
    )

    print(f"[novel]   title={got.title} author={got.author} chapters={got.chapter_count}")
    print(f"[status]  analysis={got.analysis_status} (期望 {AnalysisStatus.COMPLETED})")
    print(f"[report]  complete={report.is_complete} dims={len(report.completed_dimensions)}")
    print(f"[vector]  hits={len(hits)} top_snippet={hits[0].snippet if hits else None}")

    ok = (
        got.analysis_status == AnalysisStatus.COMPLETED
        and report.is_complete
        and len(hits) >= 1
    )

    # 3) 清理本次验证数据
    with store.engine.begin() as conn:
        conn.execute(delete(store.novels).where(store.novels.c.id == nid))
        conn.execute(delete(store.analyses).where(store.analyses.c.novel_id == nid))
        conn.execute(
            delete(store.vectors).where(
                store.vectors.c.collection == f"novel-knowledge:{nid}"
            )
        )
    print("[cleanup] 已删除本次验证数据")
    print("[result]  ", "PASS ✅" if ok else "FAIL ❌")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
