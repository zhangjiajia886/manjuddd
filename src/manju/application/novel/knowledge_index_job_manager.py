"""小说知识库入库异步任务管理器（M-A3 入库异步化）。

长篇小说（数百上千章）入库需逐块向量化（真实 embedder 为逐块 HTTP 调用）并写入
向量索引，整体耗时可达分钟级，远超 HTTP/前端同步等待窗口，直接同步入库会超时。
本管理器把一次入库封装为后台任务（线程执行），接口层立即返回 job_id，前端轮询
任务进度（按章节推进），彻底摆脱长连接等待。

约束：
- 仅依赖 application 层服务与领域对象，不感知 HTTP/具体后端。
- 进程内单例、内存态；入库结果（向量）由向量索引落库，小说状态由仓储落库。
"""
from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from manju.application.novel.novel_knowledge_service import (
    NovelChunkStrategy,
    NovelKnowledgeService,
)
from manju.application.ports import NovelRepository
from manju.domain.novel import Novel


class IndexStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class IndexJob:
    """一次知识库入库任务的状态快照。

    total/completed 以章节计数表达进度；chunk_count 在完成后填充已写入块数。
    """

    job_id: str
    novel_id: str
    total: int
    status: IndexStatus = IndexStatus.QUEUED
    completed: int = 0
    chunk_count: int = 0
    error: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


# 由调用方提供：构造本次入库使用的知识库服务（可能依赖运行期解析的 embedder）。
ServiceBuilder = Callable[[], NovelKnowledgeService]


class NovelKnowledgeIndexJobManager:
    """管理小说知识库入库后台任务的生命周期与进度查询（进程内、线程安全）。"""

    def __init__(self, novel_repository: NovelRepository) -> None:
        self._novel_repo = novel_repository
        self._jobs: dict[str, IndexJob] = {}
        self._lock = threading.Lock()

    def start(
        self,
        novel: Novel,
        chunk_strategy: str,
        service_builder: ServiceBuilder,
    ) -> IndexJob:
        """创建并在后台线程启动一次入库任务，立即返回任务快照。"""
        job = IndexJob(
            job_id=uuid.uuid4().hex,
            novel_id=novel.id,
            total=max(len(novel.chapters), 1),
        )
        with self._lock:
            self._jobs[job.job_id] = job

        thread = threading.Thread(
            target=self._run,
            args=(job.job_id, novel, chunk_strategy, service_builder),
            name=f"novel-index-{job.job_id[:8]}",
            daemon=True,
        )
        thread.start()
        return self.get(job.job_id)

    def get(self, job_id: str) -> IndexJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job is not None else None

    # -- 内部 --------------------------------------------------------------
    def _run(
        self,
        job_id: str,
        novel: Novel,
        chunk_strategy: str,
        service_builder: ServiceBuilder,
    ) -> None:
        self._update(job_id, status=IndexStatus.RUNNING)
        try:
            service = service_builder()
        except Exception as exc:  # noqa: BLE001 - 构造服务失败 = 任务级失败
            self._update(job_id, status=IndexStatus.FAILED, error=str(exc))
            return

        def _on_progress(done: int, total: int) -> None:
            self._update(job_id, completed=done)

        try:
            strategy = chunk_strategy or NovelChunkStrategy.BY_CHAPTER
            count = service.index(novel, strategy, on_progress=_on_progress)
            # 入库完成后写回小说状态（持久化模式下状态变更需显式落库）。
            self._novel_repo.add(novel)
            self._update(
                job_id,
                status=IndexStatus.COMPLETED,
                chunk_count=count,
            )
        except Exception as exc:  # noqa: BLE001 - 兜底，任务级失败
            self._update(job_id, status=IndexStatus.FAILED, error=str(exc))
        finally:
            # 后台 daemon 线程结束：释放本线程的持久化 session（scoped_session 线程局部），
            # 防止陈旧身份映射累积与连接泄漏。内存仓储无此方法，安全跳过。
            release = getattr(self._novel_repo, "remove_session", None)
            if callable(release):
                release()

    def _update(
        self,
        job_id: str,
        *,
        status: IndexStatus | None = None,
        completed: int | None = None,
        chunk_count: int | None = None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            if status is not None:
                job.status = status
            if completed is not None:
                job.completed = completed
            if chunk_count is not None:
                job.chunk_count = chunk_count
            if error is not None:
                job.error = error
            job.updated_at = datetime.now(UTC)

    @staticmethod
    def _snapshot(job: IndexJob) -> IndexJob:
        return IndexJob(
            job_id=job.job_id,
            novel_id=job.novel_id,
            total=job.total,
            status=job.status,
            completed=job.completed,
            chunk_count=job.chunk_count,
            error=job.error,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
