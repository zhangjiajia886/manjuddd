"""幂等键领域模型（Idempotency）。

对应 §15 P1。分布式队列驱动的工作流会出现"同一意图被投递多次"：重复启动
WorkflowRun、重复执行 Stage、重复调用模型、重复保存 Artifact。本模块把"同一业务
意图"归一化为一个确定性 IdempotencyKey，使重复操作可被去重到同一结果。

设计要点：
- IdempotencyKey 由参与去重的维度按稳定顺序拼接后做 SHA-256，保证同输入同键。
- 不同操作族用不同前缀（scope），避免跨族碰撞。
- 纯领域逻辑，不依赖框架；具体去重存储由应用层 Port 提供。
"""
import hashlib
import json
from dataclasses import dataclass


def _digest(scope: str, parts: tuple[object, ...]) -> str:
    payload = json.dumps([scope, *parts], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IdempotencyKey:
    """幂等键值对象：标识一次可去重的业务操作。"""

    scope: str
    value: str

    def __post_init__(self) -> None:
        if not self.scope:
            raise ValueError("IdempotencyKey.scope is required")
        if not self.value:
            raise ValueError("IdempotencyKey.value is required")

    def __str__(self) -> str:
        return f"{self.scope}:{self.value}"

    @classmethod
    def for_workflow_start(
        cls,
        template_id: str,
        template_version: int,
        project_id: str,
        episode_id: str | None = None,
    ) -> "IdempotencyKey":
        """启动工作流的幂等键：同一模板版本 + 项目 + 集 只应启动一个 WorkflowRun。"""
        scope = "workflow_start"
        return cls(
            scope=scope,
            value=_digest(scope, (template_id, template_version, project_id, episode_id or "")),
        )

    @classmethod
    def for_stage_execution(cls, workflow_run_id: str, stage_name: str) -> "IdempotencyKey":
        """执行阶段的幂等键：同一运行内同一阶段的一次有效执行。"""
        scope = "stage_execution"
        return cls(scope=scope, value=_digest(scope, (workflow_run_id, stage_name)))

    @classmethod
    def for_model_call(cls, call_point_id: str, payload: dict[str, object]) -> "IdempotencyKey":
        """模型调用的幂等键：同一调用点 + 同一载荷视为同一调用。"""
        scope = "model_call"
        normalized = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        return cls(scope=scope, value=_digest(scope, (call_point_id, normalized)))

    @classmethod
    def for_artifact_save(
        cls,
        owner_type: str,
        owner_id: str,
        step_run_id: str,
    ) -> "IdempotencyKey":
        """保存产物的幂等键：同一归属 + 同一 StepRun 只应落一份有效产物。"""
        scope = "artifact_save"
        return cls(scope=scope, value=_digest(scope, (owner_type, owner_id, step_run_id)))
