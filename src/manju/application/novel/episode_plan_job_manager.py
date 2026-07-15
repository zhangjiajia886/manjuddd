"""项目分集生成后台任务管理器。

按目标集数（可达上百集）调用真实 LLM 分批生成分集方案，整体耗时可达分钟级，
超出 HTTP/前端的合理等待窗口。本管理器把一次分集生成封装为后台任务（线程执行），
接口层立即返回 job_id，前端轮询进度，结束后从后端拉取真实剧集列表。

约束：
- 仅依赖 application 层生成器与领域对象，不感知 HTTP/具体供应商。
- 进程内单例、内存态（与项目/剧集仓储一致）；线程安全由内部锁保证。
- 「生成 → 应用到项目并持久化」中持久化由接口层注入的回调完成，保持本管理器纯粹。
"""
from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from manju.application.novel.episode_plan_generator import EpisodePlanGenerator
from manju.domain.novel import Novel
from manju.domain.project import EpisodeSuggestion


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class EpisodePlanJob:
    """一次分集生成任务的状态快照。

    total/completed 以「集」计数表达进度（目标集数 / 已生成集数）。
    """

    job_id: str
    project_id: str
    total: int
    status: JobStatus = JobStatus.QUEUED
    completed: int = 0
    error: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


# 由调用方提供：按本次任务选定模型构造生成器（可能抛错），延迟到后台线程执行。
GeneratorBuilder = Callable[[], EpisodePlanGenerator]
# 由接口层提供：把生成的分集建议应用到项目并持久化（含清空旧剧集）。
PlanApplier = Callable[[list[EpisodeSuggestion]], None]


class EpisodePlanJobManager:
    """管理项目分集生成后台任务的生命周期与状态查询（进程内、线程安全）。"""

    def __init__(self) -> None:
        self._jobs: dict[str, EpisodePlanJob] = {}
        self._lock = threading.Lock()

    def start(
        self,
        project_id: str,
        novel: Novel,
        target_episode_count: int,
        generator_builder: GeneratorBuilder,
        plan_applier: PlanApplier,
    ) -> EpisodePlanJob:
        """创建并在后台线程启动一次分集生成任务，立即返回任务快照。"""
        job = EpisodePlanJob(
            job_id=uuid.uuid4().hex,
            project_id=project_id,
            total=target_episode_count,
        )
        with self._lock:
            self._jobs[job.job_id] = job

        thread = threading.Thread(
            target=self._run,
            args=(
                job.job_id,
                novel,
                target_episode_count,
                generator_builder,
                plan_applier,
            ),
            name=f"episode-plan-{job.job_id[:8]}",
            daemon=True,
        )
        thread.start()
        return self.get(job.job_id)  # 返回快照副本

    def get(self, job_id: str) -> EpisodePlanJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job is not None else None

    # -- 内部 --------------------------------------------------------------
    def _run(
        self,
        job_id: str,
        novel: Novel,
        target_episode_count: int,
        generator_builder: GeneratorBuilder,
        plan_applier: PlanApplier,
    ) -> None:
        self._update(job_id, status=JobStatus.RUNNING)
        try:
            generator = generator_builder()
        except Exception as exc:  # noqa: BLE001 - 构造生成器失败 = 任务级失败
            self._update(job_id, status=JobStatus.FAILED, error=str(exc))
            return

        def _on_progress(completed: int, _total: int) -> None:
            self._update(job_id, completed=completed)

        try:
            suggestions = generator.generate(
                novel, target_episode_count, on_progress=_on_progress
            )
            plan_applier(suggestions)
            self._update(
                job_id, status=JobStatus.COMPLETED, completed=len(suggestions)
            )
        except Exception as exc:  # noqa: BLE001 - 兜底，任务级失败
            self._update(job_id, status=JobStatus.FAILED, error=str(exc))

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
    def _snapshot(job: EpisodePlanJob) -> EpisodePlanJob:
        return EpisodePlanJob(
            job_id=job.job_id,
            project_id=job.project_id,
            total=job.total,
            status=job.status,
            completed=job.completed,
            error=job.error,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
