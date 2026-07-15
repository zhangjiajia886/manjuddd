from pathlib import Path

import pytest

from manju.application.artifact_service import ArtifactNotFoundError, ArtifactService
from manju.application.composition.media_gateway import MediaRequest, MediaResult
from manju.infrastructure.local_media_store import LocalMediaStore
from manju.infrastructure.real_media_gateway import RealMediaGateway
from manju.domain.artifact import Artifact, ArtifactStatus, ArtifactType
from manju.domain.composition import ComposeJob
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


class _StubMediaGateway:
    def synthesize(self, request: MediaRequest) -> MediaResult | None:
        if request.kind != "compose":
            return None
        return MediaResult(
            uri="media://compose-rerun-v2",
            content_type="video/mp4",
            duration_sec=1.2,
            byte_size=123,
        )


def _seed_artifact(uow: SQLAlchemyUnitOfWork) -> str:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://shot-1.png",
        owner_type="shot",
        owner_id="shot-1",
        created_by_step_run_id="step-1",
    )
    with uow:
        uow.artifacts.add(artifact)
        uow.commit()
    return artifact.id


def test_lock_artifact_persists_locked_status() -> None:
    uow = build_uow()
    artifact_id = _seed_artifact(uow)
    service = ArtifactService(uow)

    locked = service.lock_artifact(artifact_id)
    assert locked.status == ArtifactStatus.LOCKED

    with uow:
        reloaded = uow.artifacts.get(artifact_id)
    assert reloaded.status == ArtifactStatus.LOCKED


def test_replace_artifact_updates_uri_when_unlocked() -> None:
    uow = build_uow()
    artifact_id = _seed_artifact(uow)
    service = ArtifactService(uow)

    replaced = service.replace_artifact(artifact_id, "storage://shot-1-v2.png")
    assert replaced.uri == "storage://shot-1-v2.png"

    with uow:
        reloaded = uow.artifacts.get(artifact_id)
    assert reloaded.uri == "storage://shot-1-v2.png"


def test_replace_locked_artifact_is_rejected() -> None:
    uow = build_uow()
    artifact_id = _seed_artifact(uow)
    service = ArtifactService(uow)
    service.lock_artifact(artifact_id)

    with pytest.raises(ValueError, match="Locked artifact cannot be replaced"):
        service.replace_artifact(artifact_id, "storage://shot-1-v2.png")

    # 锁定保护：原 URI 未被覆盖
    with uow:
        reloaded = uow.artifacts.get(artifact_id)
    assert reloaded.uri == "storage://shot-1.png"


def test_score_artifact_persists_quality_score() -> None:
    uow = build_uow()
    artifact_id = _seed_artifact(uow)
    service = ArtifactService(uow)

    scored = service.score_artifact(artifact_id, 88.5)
    assert scored.quality_score == 88.5

    with uow:
        reloaded = uow.artifacts.get(artifact_id)
    assert reloaded.quality_score == 88.5


def test_lock_missing_artifact_raises() -> None:
    uow = build_uow()
    service = ArtifactService(uow)

    with pytest.raises(ArtifactNotFoundError, match="not found"):
        service.lock_artifact("missing-id")


def test_replace_compose_artifact_archives_old_revision(tmp_path: Path) -> None:
    uow = build_uow()
    artifact = Artifact.create(
        artifact_type=ArtifactType.SUBTITLE,
        uri="media://old-subtitle",
        owner_type="episode",
        owner_id="ep-1",
        created_by_stage_run_id="sr-subtitle",
        compose_job_id="job-1",
        compose_step="subtitle",
        revision=1,
        editable_payload={
            "kind": "subtitle",
            "cue_count": 1,
            "cues": [
                {"start_ms": 0, "end_ms": 1000, "text": "你好", "character": "旁白"}
            ],
        },
        media_content_type="text/vtt",
    )
    with uow:
        uow.artifacts.add(artifact)
        uow.commit()

    service = ArtifactService(uow, media_store=LocalMediaStore(tmp_path))
    replaced = service.replace_compose_artifact(
        artifact.id,
        data="WEBVTT\n\n1\n00:00:00.000 --> 00:00:01.000\n旁白：新版\n".encode("utf-8"),
        content_type="text/vtt",
    )

    assert replaced.id != artifact.id
    assert replaced.revision == 2
    assert replaced.media_content_type == "text/vtt"
    with uow:
        old = uow.artifacts.get(artifact.id)
        new = uow.artifacts.get(replaced.id)
    assert old.status == ArtifactStatus.ARCHIVED
    assert new is not None and new.status == ArtifactStatus.CREATED


def test_rerun_compose_artifact_regenerates_subtitle_revision(tmp_path: Path) -> None:
    uow = build_uow()
    artifact = Artifact.create(
        artifact_type=ArtifactType.SUBTITLE,
        uri="media://old-subtitle",
        owner_type="episode",
        owner_id="ep-1",
        created_by_stage_run_id="sr-subtitle",
        compose_job_id="job-1",
        compose_step="subtitle",
        revision=1,
        editable_payload={
            "kind": "subtitle",
            "cue_count": 1,
            "cues": [
                {"start_ms": 0, "end_ms": 1200, "text": "你好", "character": "旁白"}
            ],
        },
    )
    with uow:
        uow.artifacts.add(artifact)
        uow.commit()

    media_store = LocalMediaStore(tmp_path)
    service = ArtifactService(
        uow,
        media_store=media_store,
        media_gateway=RealMediaGateway(media_store=media_store, key_factory=lambda: "rerun-subtitle"),
    )
    rerun = service.rerun_compose_artifact(artifact.id)

    assert rerun.id != artifact.id
    assert rerun.revision == 2
    assert rerun.uri.startswith("media://")
    data, content_type = media_store.open_stream(rerun.uri)
    assert content_type == "text/vtt"
    assert "WEBVTT" in data.decode("utf-8")


def test_rerun_compose_artifact_updates_compose_job_final_video(tmp_path: Path) -> None:
    uow = build_uow()
    job = ComposeJob.create(episode_id="ep-1")
    job.start()
    job.complete(artifact_id="art-v1", duration_sec=1.2)

    artifact = Artifact.create(
        artifact_type=ArtifactType.VIDEO,
        uri="media://old-compose",
        owner_type="episode",
        owner_id="ep-1",
        created_by_stage_run_id="sr-compose",
        compose_job_id=job.id,
        compose_step="compose",
        revision=1,
        editable_payload={
            "kind": "compose",
            "duration_ms": 1200,
            "inputs": [{"uri": "media://upstream-track"}],
        },
        media_content_type="video/mp4",
        media_duration_sec=1.2,
    )
    with uow:
        uow.artifacts.add(artifact)
        uow.commit()

    service = ArtifactService(
        uow,
        media_store=LocalMediaStore(tmp_path),
        media_gateway=_StubMediaGateway(),
        compose_jobs={job.id: job},
    )

    rerun = service.rerun_compose_artifact(artifact.id)

    assert rerun.revision == 2
    assert job.final_video is not None
    assert job.final_video.version == 2
    assert job.final_video.artifact_id == rerun.id


def test_replace_archived_artifact_is_rejected(tmp_path: Path) -> None:
    uow = build_uow()
    artifact = Artifact.create(
        artifact_type=ArtifactType.SUBTITLE,
        uri="media://old-subtitle",
        owner_type="episode",
        owner_id="ep-1",
        created_by_stage_run_id="sr-subtitle",
        compose_job_id="job-1",
        compose_step="subtitle",
    )
    artifact.archive()
    with uow:
        uow.artifacts.add(artifact)
        uow.commit()

    service = ArtifactService(uow, media_store=LocalMediaStore(tmp_path))
    with pytest.raises(ValueError, match="Archived artifact cannot be replaced"):
        service.replace_compose_artifact(
            artifact.id,
            data=b"WEBVTT\n",
            content_type="text/vtt",
        )
