"""AssetService——图片/视频资产的逐个生成、重生成与删除用例。

对应 `0714需求设计.md` 4.3。核心约束（成本护栏）：
- **逐个生成**：图片/视频/首尾帧过渡一律单个生成，不提供批量接口。
- 生成产物落为 Artifact，写 prompt 血缘（source_prompt_asset_id / prompt_version）。
- ``regenerate``：prompt 不变，重调模型产新 Artifact，旧的 archive()。
- ``soft_delete``（默认）：归档保留记录，可审计、可恢复。
- ``hard_delete``（二次确认后）：锁定态禁删，先清存储文件再物理删行。

生成能力经 ``AssetGenerationGateway`` 抽象注入（阶段6 即梦客户端实现），本服务只做
「取 prompt 当前版 → 调网关 → 落 Artifact + 血缘」的编排，不直接依赖具体模型 SDK。
"""
from dataclasses import dataclass
from typing import Protocol

from manju.application.composition.media_store import MediaStore
from manju.application.ports import UnitOfWork
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.prompt_asset import PromptAsset, PromptKind


@dataclass(frozen=True)
class GeneratedAsset:
    """生成网关产物：媒体 URI 与元数据。"""

    uri: str
    artifact_type: ArtifactType
    content_type: str | None = None
    duration_sec: float | None = None
    byte_size: int | None = None


class AssetGenerationGateway(Protocol):
    """把 prompt 文本生成为图片/视频资产的能力（阶段6 即梦客户端实现）。

    实现方按 ``PromptKind`` 选择对应的文生图 / 图生视频 req_key，逐个提交并轮询至完成，
    返回可回取的媒体 URI 与元数据。
    """

    def generate(
        self, kind: PromptKind, prompt_text: str, negative_text: str
    ) -> GeneratedAsset:
        ...


class AssetPromptNotFoundError(ValueError):
    """请求的源 PromptAsset 不存在。"""


class AssetNotFoundError(ValueError):
    """请求的 Artifact 不存在。"""


# PromptKind → 产物类型：角色/场景/分镜出图，视频出视频。
_ARTIFACT_TYPE_BY_KIND = {
    PromptKind.CHARACTER: ArtifactType.IMAGE,
    PromptKind.CHARACTER_SHEET: ArtifactType.IMAGE,
    PromptKind.SCENE: ArtifactType.IMAGE,
    PromptKind.STORYBOARD: ArtifactType.IMAGE,
    PromptKind.VIDEO: ArtifactType.VIDEO,
}


class AssetService:
    """图片/视频资产逐个生成与生命周期管理。"""

    def __init__(
        self,
        uow: UnitOfWork,
        gateway: AssetGenerationGateway,
        media_store: MediaStore | None = None,
    ) -> None:
        self._uow = uow
        self._gateway = gateway
        self._media_store = media_store

    def generate(self, prompt_logical_id: str) -> Artifact:
        """逐个生成：取 PromptAsset 当前版 → 调网关 → 落 Artifact（写血缘）。"""
        with self._uow:
            prompt = self._uow.prompt_assets.get_current(prompt_logical_id)
            if prompt is None:
                raise AssetPromptNotFoundError(
                    f"prompt asset {prompt_logical_id} not found"
                )
            generated = self._gateway.generate(
                kind=prompt.kind,
                prompt_text=prompt.rendered_text,
                negative_text=prompt.negative_text,
            )
            artifact = self._build_artifact(prompt, generated)
            self._uow.artifacts.add(artifact)
            self._uow.commit()
            return artifact

    def regenerate(self, artifact_id: str) -> Artifact:
        """prompt 不变，重调模型产新 Artifact（revision+1）；旧的 archive()。"""
        with self._uow:
            previous = self._require_artifact(artifact_id)
            previous.ensure_can_replace()
            if not previous.source_prompt_asset_id:
                raise ValueError(
                    f"artifact {artifact_id} has no source prompt asset to regenerate"
                )
            prompt = self._uow.prompt_assets.get_current(
                previous.source_prompt_asset_id
            )
            if prompt is None:
                raise AssetPromptNotFoundError(
                    f"prompt asset {previous.source_prompt_asset_id} not found"
                )
            generated = self._gateway.generate(
                kind=prompt.kind,
                prompt_text=prompt.rendered_text,
                negative_text=prompt.negative_text,
            )
            previous.archive()
            replacement = self._build_artifact(
                prompt, generated, revision=previous.revision + 1
            )
            self._uow.artifacts.add(previous)
            self._uow.artifacts.add(replacement)
            self._uow.commit()
            return replacement

    def soft_delete(self, artifact_id: str) -> Artifact:
        """软删除（默认）：归档保留记录，可审计、可恢复。"""
        with self._uow:
            artifact = self._require_artifact(artifact_id)
            artifact.soft_delete()
            self._uow.artifacts.add(artifact)
            self._uow.commit()
            return artifact

    def hard_delete(self, artifact_id: str) -> None:
        """硬删除（二次确认后）：锁定态禁删；先清存储文件再物理删行。"""
        with self._uow:
            artifact = self._require_artifact(artifact_id)
            artifact.ensure_can_hard_delete()
            if self._media_store is not None and artifact.uri:
                self._media_store.remove(artifact.uri)
            self._uow.artifacts.delete(artifact_id)
            self._uow.commit()

    def _build_artifact(
        self,
        prompt: PromptAsset,
        generated: GeneratedAsset,
        revision: int = 1,
    ) -> Artifact:
        """据 prompt 血缘与生成产物组装 Artifact；owner 取 prompt 的目标对象。"""
        artifact = Artifact(
            id=_new_id(),
            artifact_type=generated.artifact_type
            or _ARTIFACT_TYPE_BY_KIND.get(prompt.kind, ArtifactType.IMAGE),
            uri=generated.uri,
            owner_type=str(prompt.kind),
            owner_id=prompt.target_ref.target_id,
            revision=revision,
            media_content_type=generated.content_type,
            media_duration_sec=generated.duration_sec,
            media_byte_size=generated.byte_size,
            source_prompt_asset_id=prompt.logical_id,
            prompt_version=prompt.version,
        )
        return artifact

    def _require_artifact(self, artifact_id: str) -> Artifact:
        artifact = self._uow.artifacts.get(artifact_id)
        if artifact is None:
            raise AssetNotFoundError(f"artifact {artifact_id} not found")
        return artifact


def _new_id() -> str:
    from uuid import uuid4

    return str(uuid4())
