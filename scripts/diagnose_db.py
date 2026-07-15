#!/usr/bin/env python
"""诊断 MySQL 迁移与表状态。

只读检查，不改动数据库：
- 列出 alembic_version 实际记录的版本
- 列出当前库里所有表
- 对比 ORM 元数据声明的全部表，找出缺失项
用法：python scripts/diagnose_db.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from sqlalchemy import create_engine, inspect, text  # noqa: E402

from manju.bootstrap.settings import get_settings  # noqa: E402
import manju.infrastructure.orm_models  # noqa: F401,E402  注册 ORM 表
from manju.infrastructure.database import Base  # noqa: E402


def main() -> None:
    settings = get_settings()
    url = settings.sqlalchemy_database_url
    print(f"[db] url = {url}")
    engine = create_engine(url)

    with engine.connect() as conn:
        # alembic 版本
        try:
            rows = conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()
            print(f"[alembic_version] rows = {[r[0] for r in rows] or '空（迁移从未 apply）'}")
        except Exception as exc:  # noqa: BLE001
            print(f"[alembic_version] 不存在: {exc}")

    inspector = inspect(engine)
    actual = set(inspector.get_table_names())
    declared = set(Base.metadata.tables.keys())

    print(f"\n[实际表 {len(actual)}]")
    for name in sorted(actual):
        print(f"  - {name}")

    missing = sorted(declared - actual)
    print(f"\n[ORM 声明但缺失 {len(missing)}]")
    for name in missing:
        print(f"  - {name}")

    extra = sorted(actual - declared - {"alembic_version"})
    print(f"\n[库中存在但 ORM 未声明 {len(extra)}]（含小说持久化层 create_all 建的表，属正常）")
    for name in extra:
        print(f"  - {name}")

    engine.dispose()


if __name__ == "__main__":
    main()
