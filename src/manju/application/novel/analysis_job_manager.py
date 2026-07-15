"""小说分析异步任务管理器（二期 M-A2 异步化）。

长篇小说全维度分析需多次调用真实 LLM，整体耗时可达分钟级，超出 HTTP/前端的合理
等待窗口。本管理器把一次分析封装为后台任务（线程执行），接口层立即返回 job_id，
前端轮询 job 状态与增量进度，彻底摆脱长连接等待。

约束：
- 仅依赖 application 层服务与领域对象，不感知 HTTP/具体供应商。
- 进程内单例、内存态（与现有 InMemory 仓储一致）；线程安全由内部锁保证。
"""
from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from manju.application.novel.analysis_ports import NovelAnalyzer
from manju.application.novel.analysis_service import NovelAnalysisService
from manju.domain.novel import Novel
from manju.domain.novel_analysis import AnalysisDimension, NovelAnalysis


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class AnalysisJob:
    """一次分析任务的状态快照。

    total/completed 以维度计数表达进度；error 仅在任务级失败时填充
    （单维度失败不算任务失败，记在各维度结果里）。
    """

    job_id: str
    novel_id: str
    total: int
    status: JobStatus = JobStatus.QUEUED
    completed: int = 0
    error: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


# 由调用方提供：按本次任务选定模型构造分析器（可能抛错），延迟到后台线程执行。
AnalyzerBuilder = Callable[[], NovelAnalyzer | None]


class AnalysisJobManager:
    """管理小说分析后台任务的生命周期与状态查询（进程内、线程安全）。"""

    def __init__(self, service: NovelAnalysisService) -> None:
        self._service = service
        self._jobs: dict[str, AnalysisJob] = {}
        self._lock = threading.Lock()

    def start(
        self,
        novel: Novel,
        dimensions: list[AnalysisDimension] | None,
        analyzer_builder: AnalyzerBuilder,
    ) -> AnalysisJob:
        """创建并在后台线程启动一次分析任务，立即返回任务快照。"""
        total = len(dimensions) if dimensions else len(AnalysisDimension.all())
        job = AnalysisJob(
            job_id=uuid.uuid4().hex,
            novel_id=novel.id,
            total=total,
        )
        with self._lock:
            self._jobs[job.job_id] = job

        thread = threading.Thread(
            target=self._run,
            args=(job.job_id, novel, dimensions, analyzer_builder),
            name=f"novel-analysis-{job.job_id[:8]}",
            daemon=True,
        )
        thread.start()
        return self.get(job.job_id)  # 返回快照副本

    def get(self, job_id: str) -> AnalysisJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job is not None else None

    # -- 内部 --------------------------------------------------------------
    def _run(
        self,
        job_id: str,
        novel: Novel,
        dimensions: list[AnalysisDimension] | None,
        analyzer_builder: AnalyzerBuilder,
    ) -> None:
        self._update(job_id, status=JobStatus.RUNNING)
        try:
            analyzer = analyzer_builder()
        except Exception as exc:  # noqa: BLE001 - 构造分析器失败 = 任务级失败
            self._update(job_id, status=JobStatus.FAILED, error=str(exc))
            return

        def _on_progress(analysis: NovelAnalysis) -> None:
            done = sum(
                1
                for r in analysis.dimensions.values()
                if r.status.value in ("completed", "failed")
            )
            self._update(job_id, completed=done)

        try:
            self._service.analyze(
                novel,
                dimensions,
                analyzer=analyzer,
                on_progress=_on_progress,
            )
            self._update(job_id, status=JobStatus.COMPLETED)
        except Exception as exc:  # noqa: BLE001 - 兜底，任务级失败
            self._update(job_id, status=JobStatus.FAILED, error=str(exc))
        finally:
            # 后台 daemon 线程结束：释放本线程的持久化 session（scoped_session 线程局部），
            # 防止陈旧身份映射累积与连接泄漏。内存态服务无此方法，安全跳过。
            release = getattr(self._service, "remove_sessions", None)
            if callable(release):
                release()

    def _update(
        self,
        job_id: str,
        *,
        status: JobStatus | None = None,
        completed: int | None = None,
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
            if error is not None:
                job.error = error
            job.updated_at = datetime.now(UTC)

    @staticmethod
    def _snapshot(job: AnalysisJob) -> AnalysisJob:
        return AnalysisJob(
            job_id=job.job_id,
            novel_id=job.novel_id,
            total=job.total,
            status=job.status,
            completed=job.completed,
            error=job.error,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
