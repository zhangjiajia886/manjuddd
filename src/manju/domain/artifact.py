from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class ArtifactType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    SUBTITLE = "subtitle"
    PROJECT_FILE = "project_file"


class ArtifactStatus(StrEnum):
    CREATED = "created"
    LOCKED = "locked"
    ARCHIVED = "archived"


@dataclass
class Artifact:
    id: str
    artifact_type: ArtifactType
    uri: str
    owner_type: str
    owner_id: str
    created_by_stage_run_id: str | None = None
    created_by_step_run_id: str | None = None
    status: ArtifactStatus = ArtifactStatus.CREATED
    quality_score: float | None = None
    created_at: datetime | None = None
    # -- 合成过程资产归属（支撑按小说/任务/步骤/镜头聚合查看与重跑）。均可空，向后兼容。
    novel_id: str | None = None
    compose_job_id: str | None = None
    compose_step: str | None = None
    shot_id: str | None = None
    revision: int = 1
    editable_payload: dict | None = None
    # -- 媒体元数据（真实产物的 MIME / 时长 / 字节数）。留空资产不产出，故均可空。
    media_content_type: str | None = None
    media_duration_sec: float | None = None
    media_byte_size: int | None = None
    # -- prompt 血缘：产物由哪条 PromptAsset 的哪个版本生成，用于溯源与失效标记。均可空，向后兼容。
    source_prompt_asset_id: str | None = None
    prompt_version: int | None = None
    stale: bool = False  # 上游 prompt 变更后置 True，提示「可重新生成」，但不删除旧产物

    def __post_init__(self) -> None:
        if not self.owner_type or not self.owner_id:
            raise ValueError("Artifact owner_type and owner_id are required")
        if (
            not self.created_by_stage_run_id
            and not self.created_by_step_run_id
            and not self.source_prompt_asset_id
        ):
            raise ValueError(
                "Artifact must reference a StageRun, StepRun or source PromptAsset"
            )
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        artifact_type: ArtifactType,
        uri: str,
        owner_type: str,
        owner_id: str,
        created_by_stage_run_id: str | None = None,
        created_by_step_run_id: str | None = None,
        novel_id: str | None = None,
        compose_job_id: str | None = None,
        compose_step: str | None = None,
        shot_id: str | None = None,
        revision: int = 1,
        editable_payload: dict | None = None,
        media_content_type: str | None = None,
        media_duration_sec: float | None = None,
        media_byte_size: int | None = None,
        source_prompt_asset_id: str | None = None,
        prompt_version: int | None = None,
    ) -> "Artifact":
        return cls(
            id=str(uuid4()),
            artifact_type=artifact_type,
            uri=uri,
            owner_type=owner_type,
            owner_id=owner_id,
            created_by_stage_run_id=created_by_stage_run_id,
            created_by_step_run_id=created_by_step_run_id,
            novel_id=novel_id,
            compose_job_id=compose_job_id,
            compose_step=compose_step,
            shot_id=shot_id,
            revision=revision,
            editable_payload=editable_payload,
            media_content_type=media_content_type,
            media_duration_sec=media_duration_sec,
            media_byte_size=media_byte_size,
            source_prompt_asset_id=source_prompt_asset_id,
            prompt_version=prompt_version,
        )

    def lock(self) -> None:
        self.status = ArtifactStatus.LOCKED

    def score(self, quality_score: float) -> None:
        if quality_score < 0 or quality_score > 100:
            raise ValueError("Artifact quality score must be between 0 and 100")
        self.quality_score = quality_score

    def archive(self) -> None:
        self.status = ArtifactStatus.ARCHIVED

    def mark_stale(self) -> None:
        """上游 prompt 变更后标记为过期（不删除，仅提示可重新生成）。"""
        self.stale = True

    def mark_fresh(self) -> None:
        """重新生成或确认仍有效后清除过期标记。"""
        self.stale = False

    def ensure_can_replace(self) -> None:
        if self.status == ArtifactStatus.ARCHIVED:
            raise ValueError("Archived artifact cannot be replaced")
        if self.status == ArtifactStatus.LOCKED:
            raise ValueError("Locked artifact cannot be replaced")

    def soft_delete(self) -> None:
        """软删除（默认删除语义）：归档保留记录，可审计、可恢复。"""
        self.archive()

    def ensure_can_hard_delete(self) -> None:
        """硬删除前置校验：锁定态禁止物理删除（避免误删已确认产物）。"""
        if self.status == ArtifactStatus.LOCKED:
            raise ValueError("Locked artifact cannot be hard-deleted")
