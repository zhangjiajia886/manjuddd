#!/usr/bin/env python
"""迁移旧小说域数据（novel_store）到创作域统一库（creative_store 的 ddd_novels）。

背景：开启创作域持久化（creative_persistence_enabled）后，小说读取源从
``var/novel_store.sqlite3`` 切到 ``var/creative_store.sqlite3`` 的 ddd_* 表，
导致旧库里的小说在后台不可见（数据未丢，只是读取源变了）。

本脚本把旧库的 novels / novel_analyses 复制到创作域库，让历史小说在新库可见。
两库 JSON 序列化格式一致（同一套 to_dict/from_dict），仅表名前缀不同，逐行整存即可。

幂等：目标库已存在同 id 的行则跳过。旧库只读、不删，作可逆兜底。
向量表旧库为空，无需迁移。

用法：
  python scripts/migrate_novels_to_creative.py
  python scripts/migrate_novels_to_creative.py --source var/novel_store.sqlite3 \
      --target var/creative_store.sqlite3 --overwrite
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from manju.bootstrap.settings import get_settings  # noqa: E402


def _copy_table(
    src: sqlite3.Connection,
    dst: sqlite3.Connection,
    src_table: str,
    dst_table: str,
    columns: list[str],
    key: str,
    overwrite: bool,
) -> tuple[int, int]:
    """按主键把 src_table 的行整存到 dst_table。返回 (迁移数, 跳过数)。"""
    col_list = ", ".join(columns)
    rows = src.execute(f"SELECT {col_list} FROM {src_table}").fetchall()
    migrated = skipped = 0
    for row in rows:
        key_value = row[columns.index(key)]
        exists = dst.execute(
            f"SELECT 1 FROM {dst_table} WHERE {key} = ?", (key_value,)
        ).fetchone()
        if exists and not overwrite:
            skipped += 1
            continue
        placeholders = ", ".join("?" for _ in columns)
        verb = "INSERT OR REPLACE" if overwrite else "INSERT"
        dst.execute(
            f"{verb} INTO {dst_table} ({col_list}) VALUES ({placeholders})",
            row,
        )
        migrated += 1
        print(f"  migrated {dst_table}: {key_value}")
    return migrated, skipped


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (name,)
        ).fetchone()
        is not None
    )


def _table_columns(conn: sqlite3.Connection, name: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({name})").fetchall()}


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source",
        default=settings.novel_persistence_sqlite_path,
        help="旧小说库 sqlite 路径",
    )
    parser.add_argument(
        "--target",
        default=settings.creative_persistence_sqlite_path,
        help="创作域统一库 sqlite 路径",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="目标已存在同 id 时覆盖（默认跳过）",
    )
    args = parser.parse_args()

    if not os.path.exists(args.source):
        print(f"[skip] 旧库不存在：{args.source}")
        return
    if not os.path.exists(args.target):
        print(
            f"[error] 创作域库不存在：{args.target}\n"
            "        请先以开启创作域持久化的方式启动一次后端以建表。"
        )
        sys.exit(1)

    src = sqlite3.connect(args.source)
    dst = sqlite3.connect(args.target)
    try:
        # 旧库表名无前缀（novels / novel_analyses），目标库为 ddd_ 前缀。
        plan = [
            ("novels", "ddd_novels", ["id", "data", "summary"], "id"),
            ("novel_analyses", "ddd_novel_analyses", ["novel_id", "data"], "novel_id"),
        ]
        total_migrated = total_skipped = 0
        for src_table, dst_table, wanted_columns, key in plan:
            if not _has_table(src, src_table):
                print(f"[skip] 旧库无表 {src_table}")
                continue
            if not _has_table(dst, dst_table):
                print(f"[skip] 目标库无表 {dst_table}")
                continue
            # 只迁移双方共有的列：旧库可能缺 summary（新增前写入），
            # 缺失时目标库列表页会回退解析 data 兜底，不影响可见性。
            src_cols = _table_columns(src, src_table)
            dst_cols = _table_columns(dst, dst_table)
            columns = [c for c in wanted_columns if c in src_cols and c in dst_cols]
            if key not in columns:
                print(f"[skip] {src_table} 缺主键列 {key}")
                continue
            migrated, skipped = _copy_table(
                src, dst, src_table, dst_table, columns, key, args.overwrite
            )
            total_migrated += migrated
            total_skipped += skipped
        dst.commit()
        print(f"[done] migrated={total_migrated} skipped={total_skipped}")
    finally:
        src.close()
        dst.close()


if __name__ == "__main__":
    main()
