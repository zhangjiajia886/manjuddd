#!/usr/bin/env python
"""回填 ddd_novels.summary 列（列表页读写分离优化的一次性数据迁移）。

summary 列新增前写入的小说，其 summary 为 NULL，列表查询会回退解析整本 data 兜底。
本脚本为这些行补齐 summary（标题/作者/章节数/字数/状态的 JSON），让列表页对历史
数据也走轻量快路径。幂等：已有 summary 的行跳过。
用法：python scripts/backfill_novel_summary.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from sqlalchemy import select, update  # noqa: E402

from manju.bootstrap.settings import get_settings  # noqa: E402
from manju.infrastructure.sql_persistence import (  # noqa: E402
    SqlStore,
    _novel_from_dict,
    _summary_to_dict,
)


def main() -> None:
    settings = get_settings()
    url = settings.sqlalchemy_database_url
    store = SqlStore(url, table_prefix=settings.mysql_table_prefix, create_tables=False)
    t = store.novels

    filled = 0
    skipped = 0
    with store.engine.begin() as conn:
        rows = conn.execute(select(t.c.id, t.c.data, t.c.summary)).fetchall()
        for nid, data_json, summary_json in rows:
            if summary_json:
                skipped += 1
                continue
            novel = _novel_from_dict(json.loads(data_json))
            summary = json.dumps(_summary_to_dict(novel), ensure_ascii=False)
            conn.execute(update(t).where(t.c.id == nid).values(summary=summary))
            filled += 1
            print(f"  filled: {novel.title} ({nid})")

    print(f"[done] filled={filled} skipped={skipped} total={filled + skipped}")


if __name__ == "__main__":
    main()
