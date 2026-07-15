"""ArtifactService——Artifact 锁定与替换的应用层用例入口。

领域层 Artifact 已提供 lock() / ensure_can_replace() / score() 等不变量行为，
本服务负责把这些行为编排为可被 API/Workflow 调用的用例：在 UnitOfWork 事务内
读取聚合、执行领域行为并持久化，确保锁定保护规则在写入路径上始终生效。
"""
from manju.application.ports import UnitOfWork
from manju.domain.artifact import Artifact
from manju.application.composition.media_gateway import MediaGateway, MediaRequest, SubtitleCue
from manju.application.composition.media_store import MediaStore
from manju.domain.composition import ComposeJob


class ArtifactNotFoundError(ValueError):
    """请求的 Artifact 不存在。"""


class ArtifactService:
    """Artifact 锁定 API：锁定、替换保护与质量评分。"""

    def __init__(
        self,
        uow: UnitOfWork,
        media_store: MediaStore | None = None,
        media_gateway: MediaGateway | None = None,
        compose_jobs: dict[str, ComposeJob] | None = None,
    ) -> None:
        self._uow = uow
        self._media_store = media_store
        self._media_gateway = media_gateway
        self._compose_jobs = compose_jobs

    def lock_artifact(self, artifact_id: str) -> Artifact:
        """锁定 Artifact，使其后续不可被普通替换覆盖。"""
        with self._uow:
            artifact = self._require(artifact_id)
            artifact.lock()
            self._uow.artifacts.add(artifact)
            self._uow.commit()
            return artifact

    def replace_artifact(self, artifact_id: str, new_uri: str) -> Artifact:
        """替换 Artifact 的产物 URI；若已锁定则拒绝，保护既有成果。"""
        with self._uow:
            artifact = self._require(artifact_id)
            artifact.ensure_can_replace()
            artifact.uri = new_uri
            self._uow.artifacts.add(artifact)
            self._uow.commit()
            return artifact

    def score_artifact(self, artifact_id: str, quality_score: float) -> Artifact:
        """为 Artifact 记录质量评分，使评分可追溯到产物。"""
        with self._uow:
            artifact = self._require(artifact_id)
            artifact.score(quality_score)
            self._uow.artifacts.add(artifact)
            self._uow.commit()
            return artifact

    def replace_compose_artifact(
        self,
        artifact_id: str,
        data: bytes,
        content_type: str,
    ) -> Artifact:
        """版本化替换合成资产：旧版 archived，新版 revision+1 落真实媒体。"""
        if self._media_store is None:
            raise ValueError("MediaStore is required for artifact replacement")
        with self._uow:
            artifact = self._require(artifact_id)
            artifact.ensure_can_replace()
            replacement = Artifact.create(
                artifact_type=artifact.artifact_type,
                uri="pending://replacement",
                owner_type=artifact.owner_type,
                owner_id=artifact.owner_id,
                created_by_stage_run_id=artifact.created_by_stage_run_id,
                created_by_step_run_id=artifact.created_by_step_run_id,
                novel_id=artifact.novel_id,
                compose_job_id=artifact.compose_job_id,
                compose_step=artifact.compose_step,
                shot_id=artifact.shot_id,
                revision=artifact.revision + 1,
                editable_payload=artifact.editable_payload,
                media_content_type=content_type,
            )
            stored = self._media_store.save_bytes(replacement.id, data, content_type)
            artifact.archive()
            replacement.uri = stored.uri
            replacement.media_content_type = stored.content_type
            replacement.media_byte_size = stored.byte_size
            replacement.media_duration_sec = artifact.media_duration_sec
            self._uow.artifacts.add(artifact)
            self._uow.artifacts.add(replacement)
            self._sync_compose_final_video(artifact, replacement)
            self._uow.commit()
            return replacement

    def rerun_compose_artifact(self, artifact_id: str) -> Artifact:
        """版本化重跑单条合成资产：按 editable_payload 重建媒体请求并重产。"""
        if self._media_gateway is None:
            raise ValueError("MediaGateway is required for artifact rerun")
        with self._uow:
            artifact = self._require(artifact_id)
            artifact.ensure_can_replace()
            payload = artifact.editable_payload or {}
            if not payload.get("kind"):
                raise ValueError("Artifact editable payload is missing rerun kind")
            request = self._media_request_from_payload(payload)
            media = self._media_gateway.synthesize(request)
            if media is None:
                raise ValueError(f"Artifact step {artifact.compose_step} could not be rerun")
            artifact.archive()
            replacement = Artifact.create(
                artifact_type=artifact.artifact_type,
                uri=media.uri,
                owner_type=artifact.owner_type,
                owner_id=artifact.owner_id,
                created_by_stage_run_id=artifact.created_by_stage_run_id,
                created_by_step_run_id=artifact.created_by_step_run_id,
                novel_id=artifact.novel_id,
                compose_job_id=artifact.compose_job_id,
                compose_step=artifact.compose_step,
                shot_id=artifact.shot_id,
                revision=artifact.revision + 1,
                editable_payload=artifact.editable_payload,
                media_content_type=media.content_type,
                media_duration_sec=media.duration_sec,
                media_byte_size=media.byte_size,
            )
            self._uow.artifacts.add(artifact)
            self._uow.artifacts.add(replacement)
            self._sync_compose_final_video(artifact, replacement)
            self._uow.commit()
            return replacement

    def _require(self, artifact_id: str) -> Artifact:
        artifact = self._uow.artifacts.get(artifact_id)
        if artifact is None:
            raise ArtifactNotFoundError(f"artifact {artifact_id} not found")
        return artifact

    def _media_request_from_payload(self, payload: dict) -> MediaRequest:
        kind = str(payload.get("kind", ""))
        if kind == "subtitle":
            if not payload.get("cues"):
                raise ValueError("Subtitle artifact is missing cues for rerun")
            return MediaRequest(
                kind=kind,
                cues=[
                    SubtitleCue(
                        start_ms=int(cue.get("start_ms", 0) or 0),
                        end_ms=int(cue.get("end_ms", 0) or 0),
                        text=str(cue.get("text", "")),
                        character=str(cue.get("character", "")),
                    )
                    for cue in payload.get("cues", [])
                ],
            )
        if kind == "compose":
            inputs = [
                str(item.get("uri", ""))
                for item in payload.get("inputs", [])
                if str(item.get("uri", ""))
            ]
            visual_segments = [
                segment
                for segment in payload.get("visual_segments", [])
                if isinstance(segment, dict) and str(segment.get("uri", ""))
            ]
            if not inputs and not visual_segments:
                raise ValueError("Compose artifact is missing upstream inputs for rerun")
            return MediaRequest(
                kind=kind,
                inputs=inputs,
                duration_ms=int(payload.get("duration_ms", 0) or 0),
                options={"visual_segments": visual_segments},
            )
        return MediaRequest(
            kind=kind,
            text=str(payload.get("text", "")),
            voice=(
                str(payload["voice"])
                if payload.get("voice") is not None
                else None
            ),
            shot_id=(
                str(payload["shot_id"])
                if payload.get("shot_id") is not None
                else None
            ),
            character=str(payload.get("character", "")),
            inputs=[str(item) for item in payload.get("inputs", [])],
            duration_ms=int(payload.get("duration_ms", 0) or 0),
        )

    def _sync_compose_final_video(self, previous: Artifact, replacement: Artifact) -> None:
        if previous.compose_step != "compose" or not previous.compose_job_id:
            return
        if self._compose_jobs is None:
            raise ValueError("Compose job store is required for compose artifact updates")
        job = self._compose_jobs.get(previous.compose_job_id)
        if job is None or job.final_video is None:
            raise ValueError(f"compose job {previous.compose_job_id} not found")
        job.final_video = job.final_video.next_version(
            artifact_id=replacement.id,
            duration_sec=replacement.media_duration_sec or job.final_video.duration_sec,
        )
        self._compose_jobs[job.id] = job

    def get_compose_job(self, compose_job_id: str) -> ComposeJob | None:
        if self._compose_jobs is None:
            return None
        return self._compose_jobs.get(compose_job_id)
