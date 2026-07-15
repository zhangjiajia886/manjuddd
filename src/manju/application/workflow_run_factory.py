"""WorkflowRunFactory：从 WorkflowTemplate 创建 WorkflowRun 并固化模型绑定快照。

实施计划要求历史 WorkflowRun 必须绑定创建时的模型绑定快照，避免后续绑定变更
影响历史运行。本工厂在创建 WorkflowRun 时，按每个 Stage 的 model_call_point_id
从默认 ModelBinding 生成 WorkflowModelBinding 快照。
"""
from dataclasses import dataclass, field

from manju.domain.model_governance.callpoint import (
    ModelBinding,
    WorkflowModelBinding,
)
from manju.domain.workflow import WorkflowRun, WorkflowTemplate


@dataclass
class WorkflowRunFactory:
    """工作流运行工厂：创建 WorkflowRun 并生成模型绑定快照。

    default_bindings 按 call_point_id 索引默认绑定。创建运行时，遍历模板各
    Stage 的 model_call_point_id，为命中的调用点生成 WorkflowModelBinding。
    """

    default_bindings: dict[str, ModelBinding] = field(default_factory=dict)

    def register_binding(self, binding: ModelBinding) -> None:
        """注册某调用点的默认绑定。"""
        self.default_bindings[binding.call_point_id] = binding

    def create_run(
        self,
        template: WorkflowTemplate,
        project_id: str,
        episode_id: str | None = None,
    ) -> tuple[WorkflowRun, list[WorkflowModelBinding]]:
        """创建 WorkflowRun，并为各 Stage 调用点生成绑定快照列表。

        对命中默认绑定的 Stage：
        - 将绑定快照固化到 StageRun.model_binding_snapshot，保证执行期可追溯；
        - 同一调用点只生成一份工作流级 WorkflowModelBinding，避免重复快照。
        """
        run = template.create_run(project_id=project_id, episode_id=episode_id)

        snapshots: list[WorkflowModelBinding] = []
        seen: set[str] = set()
        for stage_run in run.stage_runs:
            call_point_id = stage_run.model_call_point_id
            if not call_point_id:
                continue
            binding = self.default_bindings.get(call_point_id)
            if binding is None:
                continue
            stage_run.bind_snapshots(model_binding_snapshot=binding.snapshot())
            if call_point_id in seen:
                continue
            snapshots.append(WorkflowModelBinding.from_binding(run.id, binding))
            seen.add(call_point_id)

        return run, snapshots
