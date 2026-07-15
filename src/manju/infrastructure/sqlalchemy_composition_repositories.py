"""合成域 ORM 仓储（收编游离 dict：compose_jobs / final_videos / shot_dialogues）。

这三类数据原以进程内 ``dict`` 暂存（重启即丢），且调用方以 dict 下标/``get`` 语义直接
读写、不包 ``with`` 事务块。为「持久化 + 调用方零改动」，这里提供 **dict 风格适配器**：

- ``__setitem__`` / ``get`` / ``__contains__`` / ``__getitem__`` 与原 dict 行为一致；
- 写操作自动提交（短事务），契合「裸调用、无 with 块」的现有用法；
- 底层绑定 ``scoped_session``（线程局部），后台线程与请求线程各自独立 session，线程安全。

序列化为聚合 → ORM 行的显式映射；ComposeJob 内嵌的 FinalVideo 随任务整存。
"""
from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy.orm import Session

from manju.domain.composition import (
    ComposeJob,
    ComposeLogEntry,
    ComposeStatus,
    FinalReview,
    FinalReviewDecision,
    FinalVideo,
    PlatformExportSpec,
    PublishPackage,
)
from manju.infrastructure.orm_models import (
    ComposeJobORM,
    FinalReviewORM,
    FinalVideoORM,
    PublishPackageORM,
    ShotDialogueORM,
)


# -- 序列化 / 反序列化 -------------------------------------------------------

def _final_video_to_dict(fv: FinalVideo) -> dict:
    return {
        "id": fv.id,
        "episode_id": fv.episode_id,
        "version": fv.version,
        "artifact_id": fv.artifact_id,
        "duration_sec": fv.duration_sec,
        "created_at": fv.created_at.isoformat() if fv.created_at else None,
    }


def _final_video_from_dict(data: dict) -> FinalVideo:
    created_raw = data.get("created_at")
    return FinalVideo(
        id=data["id"],
        episode_id=data["episode_id"],
        version=data["version"],
        artifact_id=data["artifact_id"],
        duration_sec=data["duration_sec"],
        created_at=datetime.fromisoformat(created_raw) if created_raw else None,
    )


def _logs_to_json(logs: list[ComposeLogEntry]) -> str | None:
    """步骤日志整存为 JSON（无日志返回 None，与可空列一致）。"""
    if not logs:
        return None
    return json.dumps(
        [
            {
                "step": e.step, "title": e.title, "detail": e.detail,
                "status": e.status, "artifact_ids": list(e.artifact_ids),
            }
            for e in logs
        ],
        ensure_ascii=False,
    )


def _logs_from_json(raw: str | None) -> list[ComposeLogEntry]:
    if not raw:
        return []
    return [
        ComposeLogEntry(
            step=item["step"], title=item["title"], detail=item["detail"],
            status=item.get("status", "ok"),
            artifact_ids=list(item.get("artifact_ids", [])),
        )
        for item in json.loads(raw)
    ]


def _compose_job_from_orm(row: ComposeJobORM) -> ComposeJob:
    final_video = (
        _final_video_from_dict(json.loads(row.final_video_json))
        if row.final_video_json
        else None
    )
    return ComposeJob(
        id=row.id,
        episode_id=row.episode_id,
        status=ComposeStatus(row.status),
        intermediate_artifact_ids=list(json.loads(row.intermediate_artifact_ids_json)),
        final_video=final_video,
        attempts=row.attempts,
        error_message=row.error_message,
        novel_id=row.novel_id,
        logs=_logs_from_json(row.logs_json),
    )


# -- 仓储（dict 风格适配器，自动提交） --------------------------------------

class SQLAlchemyComposeJobStore:
    """ComposeJob 的 dict 风格仓储：``store[job.id] = job`` / ``store.get(id)``。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def __setitem__(self, job_id: str, job: ComposeJob) -> None:
        final_video_json = (
            json.dumps(_final_video_to_dict(job.final_video), ensure_ascii=False)
            if job.final_video is not None
            else None
        )
        existing = self._session.get(ComposeJobORM, job_id)
        if existing:
            existing.episode_id = job.episode_id
            existing.status = str(job.status)
            existing.attempts = job.attempts
            existing.error_message = job.error_message
            existing.intermediate_artifact_ids_json = json.dumps(
                list(job.intermediate_artifact_ids), ensure_ascii=False
            )
            existing.final_video_json = final_video_json
            existing.novel_id = job.novel_id
            existing.logs_json = _logs_to_json(job.logs)
        else:
            self._session.add(
                ComposeJobORM(
                    id=job_id,
                    episode_id=job.episode_id,
                    status=str(job.status),
                    attempts=job.attempts,
                    error_message=job.error_message,
                    intermediate_artifact_ids_json=json.dumps(
                        list(job.intermediate_artifact_ids), ensure_ascii=False
                    ),
                    final_video_json=final_video_json,
                    novel_id=job.novel_id,
                    logs_json=_logs_to_json(job.logs),
                )
            )
        self._session.commit()

    def get(self, job_id: str, default: ComposeJob | None = None) -> ComposeJob | None:
        row = self._session.get(ComposeJobORM, job_id)
        return _compose_job_from_orm(row) if row else default

    def __getitem__(self, job_id: str) -> ComposeJob:
        job = self.get(job_id)
        if job is None:
            raise KeyError(job_id)
        return job

    def __contains__(self, job_id: str) -> bool:
        return self._session.get(ComposeJobORM, job_id) is not None


class SQLAlchemyFinalVideoStore:
    """FinalVideo 的 dict 风格仓储：``store[fv.id] = fv`` / ``store.get(id)``。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def __setitem__(self, final_video_id: str, fv: FinalVideo) -> None:
        existing = self._session.get(FinalVideoORM, final_video_id)
        if existing:
            existing.episode_id = fv.episode_id
            existing.version = fv.version
            existing.artifact_id = fv.artifact_id
            existing.duration_sec = fv.duration_sec
            existing.created_at = fv.created_at
        else:
            self._session.add(
                FinalVideoORM(
                    id=final_video_id,
                    episode_id=fv.episode_id,
                    version=fv.version,
                    artifact_id=fv.artifact_id,
                    duration_sec=fv.duration_sec,
                    created_at=fv.created_at,
                )
            )
        self._session.commit()

    def get(
        self, final_video_id: str, default: FinalVideo | None = None
    ) -> FinalVideo | None:
        row = self._session.get(FinalVideoORM, final_video_id)
        if row is None:
            return default
        return FinalVideo(
            id=row.id,
            episode_id=row.episode_id,
            version=row.version,
            artifact_id=row.artifact_id,
            duration_sec=row.duration_sec,
            created_at=row.created_at,
        )

    def __getitem__(self, final_video_id: str) -> FinalVideo:
        fv = self.get(final_video_id)
        if fv is None:
            raise KeyError(final_video_id)
        return fv

    def __contains__(self, final_video_id: str) -> bool:
        return self._session.get(FinalVideoORM, final_video_id) is not None

    def _row_to_domain(self, row: FinalVideoORM) -> FinalVideo:
        return FinalVideo(
            id=row.id,
            episode_id=row.episode_id,
            version=row.version,
            artifact_id=row.artifact_id,
            duration_sec=row.duration_sec,
            created_at=row.created_at,
        )

    def list_all(self) -> list[FinalVideo]:
        rows = self._session.query(FinalVideoORM).all()
        return [self._row_to_domain(row) for row in rows]

    def list_by_episode(self, episode_id: str) -> list[FinalVideo]:
        rows = (
            self._session.query(FinalVideoORM)
            .filter(FinalVideoORM.episode_id == episode_id)
            .all()
        )
        return [self._row_to_domain(row) for row in rows]


class SQLAlchemyFinalReviewStore:
    """FinalReview 的 dict 风格仓储：``store[review.id] = review`` / ``list_by_final_video``。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def __setitem__(self, review_id: str, review: FinalReview) -> None:
        existing = self._session.get(FinalReviewORM, review_id)
        if existing:
            existing.final_video_id = review.final_video_id
            existing.reviewer_id = review.reviewer_id
            existing.decision = str(review.decision)
            existing.comment = review.comment
        else:
            self._session.add(
                FinalReviewORM(
                    id=review_id,
                    final_video_id=review.final_video_id,
                    reviewer_id=review.reviewer_id,
                    decision=str(review.decision),
                    comment=review.comment,
                )
            )
        self._session.commit()

    def _row_to_domain(self, row: FinalReviewORM) -> FinalReview:
        return FinalReview(
            id=row.id,
            final_video_id=row.final_video_id,
            reviewer_id=row.reviewer_id,
            decision=FinalReviewDecision(row.decision),
            comment=row.comment,
        )

    def get(self, review_id: str, default: FinalReview | None = None) -> FinalReview | None:
        row = self._session.get(FinalReviewORM, review_id)
        return self._row_to_domain(row) if row else default

    def list_by_final_video(self, final_video_id: str) -> list[FinalReview]:
        rows = (
            self._session.query(FinalReviewORM)
            .filter(FinalReviewORM.final_video_id == final_video_id)
            .all()
        )
        return [self._row_to_domain(row) for row in rows]

    def __contains__(self, review_id: str) -> bool:
        return self._session.get(FinalReviewORM, review_id) is not None


class SQLAlchemyPublishPackageStore:
    """PublishPackage 的 dict 风格仓储：``store[pkg.id] = pkg`` / ``list_all``。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def __setitem__(self, package_id: str, package: PublishPackage) -> None:
        spec = package.export_spec
        existing = self._session.get(PublishPackageORM, package_id)
        if existing:
            existing.final_video_id = package.final_video_id
            existing.platform = spec.platform
            existing.width = spec.width
            existing.height = spec.height
            existing.bitrate_kbps = spec.bitrate_kbps
            existing.container = spec.container
            existing.max_duration_sec = spec.max_duration_sec
        else:
            self._session.add(
                PublishPackageORM(
                    id=package_id,
                    final_video_id=package.final_video_id,
                    platform=spec.platform,
                    width=spec.width,
                    height=spec.height,
                    bitrate_kbps=spec.bitrate_kbps,
                    container=spec.container,
                    max_duration_sec=spec.max_duration_sec,
                )
            )
        self._session.commit()

    def _row_to_domain(self, row: PublishPackageORM) -> PublishPackage:
        return PublishPackage(
            id=row.id,
            final_video_id=row.final_video_id,
            export_spec=PlatformExportSpec(
                platform=row.platform,
                width=row.width,
                height=row.height,
                bitrate_kbps=row.bitrate_kbps,
                container=row.container,
                max_duration_sec=row.max_duration_sec,
            ),
        )

    def get(self, package_id: str, default: PublishPackage | None = None) -> PublishPackage | None:
        row = self._session.get(PublishPackageORM, package_id)
        return self._row_to_domain(row) if row else default

    def list_all(self) -> list[PublishPackage]:
        rows = self._session.query(PublishPackageORM).all()
        return [self._row_to_domain(row) for row in rows]

    def __contains__(self, package_id: str) -> bool:
        return self._session.get(PublishPackageORM, package_id) is not None


class SQLAlchemyShotDialogueStore:
    """镜头台词的 dict 风格仓储：``store[shot_id] = (角色, 文本, 情绪)``。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def __setitem__(self, shot_id: str, value: tuple[str, str, str]) -> None:
        character, text, emotion = value
        existing = self._session.get(ShotDialogueORM, shot_id)
        if existing:
            existing.character = character
            existing.text = text
            existing.emotion = emotion
        else:
            self._session.add(
                ShotDialogueORM(
                    shot_id=shot_id,
                    character=character,
                    text=text,
                    emotion=emotion,
                )
            )
        self._session.commit()

    def get(
        self, shot_id: str, default: tuple[str, str, str] | None = None
    ) -> tuple[str, str, str] | None:
        row = self._session.get(ShotDialogueORM, shot_id)
        if row is None:
            return default
        return (row.character, row.text, row.emotion)

    def __getitem__(self, shot_id: str) -> tuple[str, str, str]:
        entry = self.get(shot_id)
        if entry is None:
            raise KeyError(shot_id)
        return entry

    def __contains__(self, shot_id: str) -> bool:
        return self._session.get(ShotDialogueORM, shot_id) is not None


__all__ = [
    "SQLAlchemyComposeJobStore",
    "SQLAlchemyFinalVideoStore",
    "SQLAlchemyFinalReviewStore",
    "SQLAlchemyPublishPackageStore",
    "SQLAlchemyShotDialogueStore",
]
