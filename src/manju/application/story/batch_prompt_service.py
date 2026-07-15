"""BatchPromptService——只批量产 prompt 实例（LLM 文本，成本低）。

对应 `0714需求设计.md` 4.2。关键约束（成本护栏）：
- **只批量 prompt**：一次为多个目标对象（角色/场景/镜头 id）产出 prompt 实例。
- **不提供批量图片/视频**：图片/视频一律逐分镜生成（见 AssetService），控成本。

编排语义：
- ``mode="skip_existing"``（默认）：目标已有 prompt 实例则跳过，不重复生成。
- ``mode="force"``：无视已有实例，强制新建一版首版 prompt。
- 单项失败不阻断整体：逐个 target 独立事务提交，失败记入 ``BatchResult.failed``。

渲染解耦：单个目标的正向/负向提示词由注入的 ``PromptRenderer`` 产出（通常是 LLM
扩写实现），本服务只负责「批量循环 + 落库编排 + 结果收集」，不直接依赖模型 SDK。
"""
from dataclasses import dataclass, field
from typing import Protocol

from manju.application.ports import UnitOfWork
from manju.domain.prompt_asset import (
    PromptAsset,
    PromptKind,
    PromptTargetRef,
    PromptTemplateRef,
)
from manju.domain.prompt_template import PromptTemplate


@dataclass(frozen=True)
class RenderedPrompt:
    """渲染产物：单个目标的最终正向/负向提示词与回填值。"""

    rendered_text: str
    negative_text: str = ""
    filled_values: dict[str, str] = field(default_factory=dict)


class PromptRenderer(Protocol):
    """把「模板 + 目标身份」渲染为最终 prompt 文本的策略（通常由 LLM 扩写实现）。"""

    def render(
        self, template: PromptTemplate, kind: PromptKind, target_id: str
    ) -> RenderedPrompt:
        ...


@dataclass
class BatchItemResult:
    """单个目标的批量结果条目。"""

    target_id: str
    logical_id: str | None = None
    error: str | None = None


@dataclass
class BatchResult:
    """批量产 prompt 的汇总结果：成功 / 失败 / 跳过。"""

    succeeded: list[BatchItemResult] = field(default_factory=list)
    failed: list[BatchItemResult] = field(default_factory=list)
    skipped: list[BatchItemResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.succeeded) + len(self.failed) + len(self.skipped)


class BatchPromptTemplateNotFoundError(ValueError):
    """批量所用的 PromptTemplate 不存在。"""


class BatchPromptService:
    """仅批量产 prompt 实例；不处理图片/视频资产（成本约束）。"""

    def __init__(self, uow: UnitOfWork, renderer: PromptRenderer) -> None:
        self._uow = uow
        self._renderer = renderer

    def batch_generate_prompts(
        self,
        project_id: str,
        kind: PromptKind,
        target_ids: list[str],
        template_id: str,
        mode: str = "skip_existing",
    ) -> BatchResult:
        """为一批目标对象批量产出 prompt 实例（首版），返回成功/失败/跳过汇总。

        单项失败不阻断后续目标；每个目标独立提交，保证部分成功可落库。
        """
        if mode not in ("skip_existing", "force"):
            raise ValueError(f"unsupported batch mode: {mode}")
        template = self._uow.prompt_templates.get(template_id)
        if template is None:
            raise BatchPromptTemplateNotFoundError(
                f"prompt template {template_id} not found"
            )
        template_ref = PromptTemplateRef(
            template_id=template.template_id, version=template.version
        )

        result = BatchResult()
        for target_id in target_ids:
            if mode == "skip_existing" and self._has_existing(kind, target_id):
                result.skipped.append(BatchItemResult(target_id=target_id))
                continue
            try:
                asset = self._generate_one(
                    project_id, kind, target_id, template, template_ref
                )
                result.succeeded.append(
                    BatchItemResult(target_id=target_id, logical_id=asset.logical_id)
                )
            except Exception as exc:  # noqa: BLE001 - 单项失败不阻断批量
                result.failed.append(
                    BatchItemResult(target_id=target_id, error=str(exc))
                )
        return result

    def _has_existing(self, kind: PromptKind, target_id: str) -> bool:
        return bool(self._uow.prompt_assets.list_by_target(kind, target_id))

    def _generate_one(
        self,
        project_id: str,
        kind: PromptKind,
        target_id: str,
        template: PromptTemplate,
        template_ref: PromptTemplateRef,
    ) -> PromptAsset:
        rendered = self._renderer.render(template, kind, target_id)
        if not rendered.rendered_text:
            raise ValueError("renderer produced empty rendered_text")
        with self._uow:
            asset = PromptAsset.create_from_template(
                project_id=project_id,
                target_ref=PromptTargetRef(kind=kind, target_id=target_id),
                template_ref=template_ref,
                rendered_text=rendered.rendered_text,
                filled_values=rendered.filled_values,
                negative_text=rendered.negative_text or template.negative_preset,
            )
            self._uow.prompt_assets.add(asset)
            self._uow.commit()
            return asset
