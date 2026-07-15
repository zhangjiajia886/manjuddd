"""PromptAssetService——PromptAsset 生命周期的应用层用例入口。

领域层 PromptAsset 已提供 revise() / attach_score() / mark_reviewed() / lock() /
unlock() 等不变量行为（改写不覆盖旧记录，锁定后拒绝修改）。本服务把这些行为编排为
可被 API 调用的用例：在 UnitOfWork 事务内按物理 id 或 logical_id 读取聚合、执行领域
行为并持久化，确保「版本化 + 锁定保护」在写入路径上始终生效。

约定：
- 改写 / 回滚产出 version+1 新版本，旧版本保留（历史可回溯，决策3）。
- 评分 / 评审 / 锁定不改变版本号，只更新当前版本的附注或状态。
- 读取以 ``logical_id`` 定位「一条 prompt 的最新版本」，写入沿用同一 logical_id。
"""
from manju.application.ports import UnitOfWork
from manju.domain.prompt_asset import (
    PromptAsset,
    PromptScore,
    PromptTargetRef,
    PromptTemplateRef,
)


class PromptAssetNotFoundError(ValueError):
    """请求的 PromptAsset 不存在。"""


class PromptTemplateNotFoundError(ValueError):
    """请求的 PromptTemplate 不存在。"""


class PromptAssetService:
    """PromptAsset 用例：改写、锁定、评分、评审与回滚。"""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def generate(
        self,
        project_id: str,
        target_ref: PromptTargetRef,
        template_id: str,
        rendered_text: str,
        filled_values: dict[str, str] | None = None,
        negative_text: str | None = None,
        style_tags: tuple[str, ...] = (),
    ) -> PromptAsset:
        """由模板渲染产首版 PromptAsset(version=1) 并落库（写入模板血缘）。

        渲染后的正向文本由上层（如 LLM 扩写）产出；本方法负责绑定模板血缘、
        回退模板的 negative_preset，并以首版形式落库。模板不存在时抛错由接口层转 4xx。
        """
        with self._uow:
            template = self._uow.prompt_templates.get(template_id)
            if template is None:
                raise PromptTemplateNotFoundError(
                    f"prompt template {template_id} not found"
                )
            asset = PromptAsset.create_from_template(
                project_id=project_id,
                target_ref=target_ref,
                template_ref=PromptTemplateRef(
                    template_id=template.template_id, version=template.version
                ),
                rendered_text=rendered_text,
                filled_values=filled_values,
                negative_text=(
                    negative_text
                    if negative_text is not None
                    else template.negative_preset
                ),
                style_tags=style_tags,
            )
            self._uow.prompt_assets.add(asset)
            self._uow.commit()
            return asset

    def rerender_from_new_template(
        self,
        logical_id: str,
        rendered_text: str,
        new_template_version: int | None = None,
        filled_values: dict[str, str] | None = None,
    ) -> PromptAsset:
        """用（通常新版）模板重渲染，产 version+1 新版并更新 template_ref 血缘。

        新版本号缺省取当前模板最新版；重渲染后关联 Artifact 置 stale（提示可重生）。
        锁定态由领域层拒绝。
        """
        with self._uow:
            current = self._require_current(logical_id)
            template = self._uow.prompt_templates.get(
                current.template_ref.template_id, new_template_version
            )
            if template is None:
                raise PromptTemplateNotFoundError(
                    f"prompt template {current.template_ref.template_id} "
                    f"version {new_template_version} not found"
                )
            rerendered = current.rerender_from_template(
                template_ref=PromptTemplateRef(
                    template_id=template.template_id, version=template.version
                ),
                rendered_text=rendered_text,
                filled_values=filled_values,
            )
            self._uow.prompt_assets.add(rerendered)
            self._mark_related_artifacts_stale(logical_id)
            self._uow.commit()
            return rerendered

    def get_current(self, logical_id: str) -> PromptAsset:
        """按逻辑身份取最新版本。"""
        return self._require_current(logical_id)

    def list_versions(self, logical_id: str) -> list[PromptAsset]:
        """列出某条 prompt 的全部历史版本（升序）。"""
        return self._uow.prompt_assets.list_versions(logical_id)

    def list_by_project(self, project_id: str) -> list[PromptAsset]:
        """列出项目下全部 prompt 实例（各 logical_id 的记录）。"""
        return self._uow.prompt_assets.list_by_project(project_id)

    def revise(
        self,
        logical_id: str,
        rendered_text: str | None = None,
        negative_text: str | None = None,
        filled_values: dict[str, str] | None = None,
        style_tags: tuple[str, ...] | None = None,
        by_human: bool = True,
    ) -> PromptAsset:
        """人工改写当前版本，产出 version+1 新版本并落库（不覆盖旧版本）。

        锁定态由领域层拒绝（抛 ValueError），保护既有成果不被改写。
        """
        with self._uow:
            current = self._require_current(logical_id)
            revised = current.revise(
                rendered_text=rendered_text,
                negative_text=negative_text,
                filled_values=filled_values,
                style_tags=style_tags,
                by_human=by_human,
            )
            self._uow.prompt_assets.add(revised)
            self._mark_related_artifacts_stale(logical_id)
            self._uow.commit()
            return revised

    def rollback_to(self, logical_id: str, version: int) -> PromptAsset:
        """把某历史版本的内容作为新版本重新提交（version+1），不覆盖历史。

        回滚语义遵循「不可变历史」：不删除中间版本，而是以目标版本的内容派生一条最新
        版本，使当前指针回到旧内容且完整保留时间线。目标为当前最新版本时为空操作直接返回。
        """
        with self._uow:
            current = self._require_current(logical_id)
            if version == current.version:
                return current
            target = self._find_version(logical_id, version)
            restored = current.revise(
                rendered_text=target.rendered_text,
                negative_text=target.negative_text,
                filled_values=dict(target.filled_values),
                style_tags=target.style_tags,
                by_human=True,
            )
            self._uow.prompt_assets.add(restored)
            self._mark_related_artifacts_stale(logical_id)
            self._uow.commit()
            return restored

    def attach_score(
        self,
        logical_id: str,
        total: int,
        dimensions: dict[str, int] | None = None,
        advice: str = "",
    ) -> PromptAsset:
        """为当前版本挂 prompt 大师评分（不改变版本号）。"""
        with self._uow:
            current = self._require_current(logical_id)
            current.attach_score(
                PromptScore(total=total, dimensions=dict(dimensions or {}), advice=advice)
            )
            self._uow.prompt_assets.add(current)
            self._uow.commit()
            return current

    def mark_reviewed(self, logical_id: str) -> PromptAsset:
        """标记当前版本为已评审（锁定态由领域层拒绝）。"""
        with self._uow:
            current = self._require_current(logical_id)
            current.mark_reviewed()
            self._uow.prompt_assets.add(current)
            self._uow.commit()
            return current

    def lock(self, logical_id: str) -> PromptAsset:
        """锁定当前版本，使其不被后续改写或自动流程覆盖。"""
        with self._uow:
            current = self._require_current(logical_id)
            current.lock()
            self._uow.prompt_assets.add(current)
            self._uow.commit()
            return current

    def unlock(self, logical_id: str) -> PromptAsset:
        """解锁当前版本，恢复为草稿态以允许再次改写。"""
        with self._uow:
            current = self._require_current(logical_id)
            current.unlock()
            self._uow.prompt_assets.add(current)
            self._uow.commit()
            return current

    def _require_current(self, logical_id: str) -> PromptAsset:
        current = self._uow.prompt_assets.get_current(logical_id)
        if current is None:
            raise PromptAssetNotFoundError(f"prompt asset {logical_id} not found")
        return current

    def _mark_related_artifacts_stale(self, logical_id: str) -> None:
        """prompt 改写/重渲染/回滚后，把由它生成的产物置 stale（提示可重生，不自动删）。"""
        for artifact in self._uow.artifacts.list_by_prompt_asset(logical_id):
            if not artifact.stale:
                artifact.mark_stale()
                self._uow.artifacts.add(artifact)

    def _find_version(self, logical_id: str, version: int) -> PromptAsset:
        for asset in self._uow.prompt_assets.list_versions(logical_id):
            if asset.version == version:
                return asset
        raise PromptAssetNotFoundError(
            f"prompt asset {logical_id} version {version} not found"
        )
