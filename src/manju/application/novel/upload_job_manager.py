"""小说上传异步任务管理器（上传体验优化）。

长篇小说（数 MB、上万章）上传时，解码 + 切章 + 落库整体耗时可达数十秒，远超
HTTP/前端的合理同步等待窗口。本管理器把一次上传封装为后台任务（线程执行），
接口层立即返回 job_id，前端轮询任务阶段与进度，避免请求超时与界面卡死。

约束：
- 仅依赖 application 层服务与领域对象，不感知 HTTP/具体后端。
- 进程内单例、内存态（任务状态本身无需持久化；小说成品由仓储落库）。
- 文件字节由接口层在请求协程内读取后传入，切章/落库在后台线程执行。
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from manju.application.ports import NovelRepository
from manju.domain.novel import ChapterSplitStrategy, Novel


class UploadStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class UploadStage(StrEnum):
    QUEUED = "queued"        # 排队中
    DECODING = "decoding"    # 解码文件编码
    SPLITTING = "splitting"  # 切分章节
    SAVING = "saving"        # 写入数据库
    DONE = "done"            # 完成


# 各阶段在整体进度中的累计百分比（切章完成即知章节数，进度主要由阶段驱动）。
_STAGE_PROGRESS: dict[UploadStage, int] = {
    UploadStage.QUEUED: 0,
    UploadStage.DECODING: 15,
    UploadStage.SPLITTING: 45,
    UploadStage.SAVING: 70,
    UploadStage.DONE: 100,
}


@dataclass
class UploadJob:
    """一次上传任务的状态快照。"""

    job_id: str
    status: UploadStatus = UploadStatus.QUEUED
    stage: UploadStage = UploadStage.QUEUED
    progress: int = 0           # 0-100 整体进度
    novel_id: str = ""          # 完成后填充
    title: str = ""
    chapter_count: int = 0      # 切章完成后填充
    error: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def decode_upload(raw: bytes) -> str:
    """将上传文件字节解码为文本，按常见中文编码顺序兜底。

    长篇小说多为 UTF-8 / GBK / GB18030 编码；逐一尝试，全部失败则以 UTF-8
    忽略非法字节兜底，保证不因个别坏字节导致整本上传失败。
    """
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


class NovelUploadJobManager:
    """管理小说上传后台任务的生命周期与进度查询（进程内、线程安全）。"""

    def __init__(self, repository: NovelRepository) -> None:
        self._repository = repository
        self._jobs: dict[str, UploadJob] = {}
        self._lock = threading.Lock()

    def start(
        self,
        raw: bytes,
        title: str,
        author: str,
        split_strategy: str,
    ) -> UploadJob:
        """创建并在后台线程启动一次上传任务，立即返回任务快照。"""
        job = UploadJob(job_id=uuid.uuid4().hex)
        with self._lock:
            self._jobs[job.job_id] = job

        thread = threading.Thread(
            target=self._run,
            args=(job.job_id, raw, title, author, split_strategy),
            name=f"novel-upload-{job.job_id[:8]}",
            daemon=True,
        )
        thread.start()
        return self.get(job.job_id)

    def get(self, job_id: str) -> UploadJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job is not None else None

    # -- 内部 --------------------------------------------------------------
    def _run(
        self,
        job_id: str,
        raw: bytes,
        title: str,
        author: str,
        split_strategy: str,
    ) -> None:
        try:
            self._update(job_id, status=UploadStatus.RUNNING, stage=UploadStage.DECODING)
            content = decode_upload(raw)

            self._update(job_id, stage=UploadStage.SPLITTING)
            resolved_title = title.strip() or "未命名小说"
            strategy = (
                ChapterSplitStrategy(split_strategy)
                if split_strategy in ("auto", "single")
                else ChapterSplitStrategy.AUTO
            )
            novel = Novel.create(
                title=resolved_title,
                author=author,
                raw_content=content,
                split_strategy=strategy,
            )

            self._update(
                job_id,
                stage=UploadStage.SAVING,
                chapter_count=novel.chapter_count,
                title=novel.title,
            )
            self._repository.add(novel)

            self._update(
                job_id,
                status=UploadStatus.COMPLETED,
                stage=UploadStage.DONE,
                novel_id=novel.id,
            )
        except Exception as exc:  # noqa: BLE001 - 兜底，任务级失败
            self._update(job_id, status=UploadStatus.FAILED, error=str(exc))
        finally:
            # 后台 daemon 线程结束：释放本线程的持久化 session（scoped_session 线程局部），
            # 防止陈旧身份映射累积与连接泄漏。内存仓储无此方法，安全跳过。
            release = getattr(self._repository, "remove_session", None)
            if callable(release):
                release()

    def _update(
        self,
        job_id: str,
        *,
        status: UploadStatus | None = None,
        stage: UploadStage | None = None,
        novel_id: str | None = None,
        title: str | None = None,
        chapter_count: int | None = None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            if status is not None:
                job.status = status
            if stage is not None:
                job.stage = stage
                job.progress = _STAGE_PROGRESS.get(stage, job.progress)
            if novel_id is not None:
                job.novel_id = novel_id
            if title is not None:
                job.title = title
            if chapter_count is not None:
                job.chapter_count = chapter_count
            if error is not None:
                job.error = error
            job.updated_at = datetime.now(UTC)

    @staticmethod
    def _snapshot(job: UploadJob) -> UploadJob:
        return UploadJob(
            job_id=job.job_id,
            status=job.status,
            stage=job.stage,
            progress=job.progress,
            novel_id=job.novel_id,
            title=job.title,
            chapter_count=job.chapter_count,
            error=job.error,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
