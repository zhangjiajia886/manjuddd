from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class StaleVersionError(Exception):
    """乐观并发冲突：聚合的当前版本与期望版本不符，说明发生了并发写入。"""


class WorkflowRunStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    WAITING_APPROVAL = "waiting_approval"
    FAILED = "failed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class StageRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class StepRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ApprovalGateStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVISION_REQUESTED = "revision_requested"
    EXPIRED = "expired"


class RevisionScope(StrEnum):
    """修订重跑范围：决定打回后需要重新执行的粒度。"""

    STAGE = "stage"
    SHOT = "shot"
    STEP = "step"


@dataclass(frozen=True)
class RevisionRequest:
    """修订请求值对象：承载审批打回时的修订指令与范围。"""

    revision_instruction: str
    target_fields: tuple[str, ...] = ()
    rerun_scope: RevisionScope = RevisionScope.STAGE

    def __post_init__(self) -> None:
        if not self.revision_instruction:
            raise ValueError("RevisionRequest must carry a revision_instruction")


@dataclass(frozen=True)
class WorkflowStage:
    stage_name: str
    stage_type: str
    executor: str
    agent_type: str
    agent_policy_id: str
    depends_on: tuple[str, ...] = ()
    approval_policy: str = "auto"
    prompt_template_id: str | None = None
    model_call_point_id: str | None = None

    def __post_init__(self) -> None:
        if not self.agent_policy_id:
            raise ValueError("StageDefinition must bind an agent_policy_id")


@dataclass
class WorkflowTemplate:
    id: str
    template_id: str
    version: int
    name: str
    platform: str
    stages: list[WorkflowStage]
    enabled: bool = True

    @classmethod
    def create(
        cls,
        template_id: str,
        version: int,
        name: str,
        platform: str,
        stages: list[WorkflowStage],
    ) -> "WorkflowTemplate":
        stage_names = [stage.stage_name for stage in stages]
        if len(stage_names) != len(set(stage_names)):
            raise ValueError("Workflow stage_name must be unique")
        return cls(
            id=str(uuid4()),
            template_id=template_id,
            version=version,
            name=name,
            platform=platform,
            stages=stages,
        )

    def snapshot(self) -> dict[str, object]:
        return {
            "template_id": self.template_id,
            "version": self.version,
            "name": self.name,
            "platform": self.platform,
            "stages": [
                {
                    "stage_name": stage.stage_name,
                    "stage_type": stage.stage_type,
                    "executor": stage.executor,
                    "agent_type": stage.agent_type,
                    "agent_policy_id": stage.agent_policy_id,
                    "prompt_template_id": stage.prompt_template_id,
                    "model_call_point_id": stage.model_call_point_id,
                    "depends_on": list(stage.depends_on),
                    "approval_policy": stage.approval_policy,
                }
                for stage in self.stages
            ],
        }

    def create_run(self, project_id: str, episode_id: str | None = None) -> "WorkflowRun":
        stage_runs = [
            StageRun(
                id=str(uuid4()),
                workflow_run_id="",
                stage_name=stage.stage_name,
                executor=stage.executor,
                agent_policy_id=stage.agent_policy_id,
                prompt_template_id=stage.prompt_template_id,
                model_call_point_id=stage.model_call_point_id,
                depends_on=stage.depends_on,
                approval_policy=stage.approval_policy,
            )
            for stage in self.stages
        ]
        workflow_run = WorkflowRun(
            id=str(uuid4()),
            template_id=self.template_id,
            template_version=self.version,
            project_id=project_id,
            episode_id=episode_id,
            template_snapshot=self.snapshot(),
            stage_runs=stage_runs,
        )
        for stage_run in workflow_run.stage_runs:
            stage_run.workflow_run_id = workflow_run.id
        return workflow_run


@dataclass
class StageRun:
    id: str
    workflow_run_id: str
    stage_name: str
    executor: str
    agent_policy_id: str | None = None
    prompt_template_id: str | None = None
    model_call_point_id: str | None = None
    depends_on: tuple[str, ...] = ()
    approval_policy: str = "auto"
    status: StageRunStatus = StageRunStatus.PENDING
    input_snapshot: dict[str, object] | None = None
    output_snapshot: dict[str, object] | None = None
    agent_policy_snapshot: dict[str, object] | None = None
    prompt_template_snapshot: dict[str, object] | None = None
    model_binding_snapshot: dict[str, object] | None = None
    error_message: str | None = None
    revision_request: "RevisionRequest | None" = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def bind_snapshots(
        self,
        agent_policy_snapshot: dict[str, object] | None = None,
        prompt_template_snapshot: dict[str, object] | None = None,
        model_binding_snapshot: dict[str, object] | None = None,
    ) -> None:
        if agent_policy_snapshot is not None:
            self.agent_policy_snapshot = agent_policy_snapshot
        if prompt_template_snapshot is not None:
            self.prompt_template_snapshot = prompt_template_snapshot
        if model_binding_snapshot is not None:
            self.model_binding_snapshot = model_binding_snapshot

    def start(self, input_snapshot: dict[str, object] | None = None) -> None:
        if self.status not in {StageRunStatus.PENDING, StageRunStatus.FAILED}:
            raise ValueError("Only pending or failed stage can start")
        self.status = StageRunStatus.RUNNING
        self.input_snapshot = input_snapshot
        self.error_message = None
        self.started_at = datetime.now(UTC)

    def succeed(
        self,
        output_snapshot: dict[str, object] | None = None,
        requires_approval: bool = False,
    ) -> None:
        if self.status != StageRunStatus.RUNNING:
            raise ValueError("Only running stage can succeed")
        self.output_snapshot = output_snapshot
        self.finished_at = datetime.now(UTC)
        self.status = (
            StageRunStatus.WAITING_APPROVAL if requires_approval else StageRunStatus.SUCCEEDED
        )

    def fail(self, error_message: str) -> None:
        self.status = StageRunStatus.FAILED
        self.error_message = error_message
        self.finished_at = datetime.now(UTC)

    def approve(self) -> None:
        if self.status != StageRunStatus.WAITING_APPROVAL:
            raise ValueError("Only waiting approval stage can be approved")
        self.status = StageRunStatus.SUCCEEDED

    def reject(self, error_message: str = "") -> None:
        """审批拒绝：阶段进入 FAILED，由 WorkflowRun 决定暂停流程。"""
        if self.status != StageRunStatus.WAITING_APPROVAL:
            raise ValueError("Only waiting approval stage can be rejected")
        self.status = StageRunStatus.FAILED
        self.error_message = error_message or "rejected by approval gate"
        self.finished_at = datetime.now(UTC)

    def request_revision(self, revision_request: "RevisionRequest") -> None:
        """审批打回修订：固化修订请求并将阶段重置为 PENDING 以便重跑。"""
        if self.status != StageRunStatus.WAITING_APPROVAL:
            raise ValueError("Only waiting approval stage can request revision")
        self.revision_request = revision_request
        self.status = StageRunStatus.PENDING
        self.error_message = None
        self.finished_at = None


@dataclass
class StepRun:
    id: str
    stage_run_id: str
    target_type: str
    target_id: str
    status: StepRunStatus = StepRunStatus.PENDING
    input_snapshot: dict[str, object] | None = None
    output_snapshot: dict[str, object] | None = None
    error_message: str | None = None

    def start(self, input_snapshot: dict[str, object] | None = None) -> None:
        self.status = StepRunStatus.RUNNING
        self.input_snapshot = input_snapshot
        self.error_message = None

    def succeed(self, output_snapshot: dict[str, object] | None = None) -> None:
        self.status = StepRunStatus.SUCCEEDED
        self.output_snapshot = output_snapshot

    def fail(self, error_message: str) -> None:
        self.status = StepRunStatus.FAILED
        self.error_message = error_message


@dataclass
class ApprovalGate:
    id: str
    workflow_run_id: str
    stage_run_id: str
    status: ApprovalGateStatus = ApprovalGateStatus.PENDING
    reviewer_id: str | None = None
    comment: str | None = None
    revision_request: RevisionRequest | None = None

    @classmethod
    def create(cls, workflow_run_id: str, stage_run_id: str) -> "ApprovalGate":
        """工厂方法：为等待审批的阶段创建待审门。"""
        return cls(
            id=str(uuid4()),
            workflow_run_id=workflow_run_id,
            stage_run_id=stage_run_id,
        )

    def approve(self, reviewer_id: str, comment: str = "") -> None:
        if self.status != ApprovalGateStatus.PENDING:
            raise ValueError("Only pending approval gate can be approved")
        self.status = ApprovalGateStatus.APPROVED
        self.reviewer_id = reviewer_id
        self.comment = comment

    def reject(self, reviewer_id: str, comment: str = "") -> None:
        if self.status != ApprovalGateStatus.PENDING:
            raise ValueError("Only pending approval gate can be rejected")
        self.status = ApprovalGateStatus.REJECTED
        self.reviewer_id = reviewer_id
        self.comment = comment

    def request_revision(
        self,
        reviewer_id: str,
        revision_request: RevisionRequest,
        comment: str = "",
    ) -> None:
        """打回修订：记录修订请求与审阅人，供上游阶段重跑。"""
        if self.status != ApprovalGateStatus.PENDING:
            raise ValueError("Only pending approval gate can request revision")
        self.status = ApprovalGateStatus.REVISION_REQUESTED
        self.reviewer_id = reviewer_id
        self.revision_request = revision_request
        self.comment = comment


@dataclass
class WorkflowRun:
    id: str
    template_id: str
    template_version: int
    project_id: str
    template_snapshot: dict[str, object]
    episode_id: str | None = None
    status: WorkflowRunStatus = WorkflowRunStatus.CREATED
    stage_runs: list[StageRun] = field(default_factory=list)
    approval_gates: list[ApprovalGate] = field(default_factory=list)
    version: int = 0

    def bump_version(self, expected_version: int) -> None:
        """乐观并发：校验期望版本后自增。版本不符说明有并发写入，拒绝本次更新。"""
        if self.version != expected_version:
            raise StaleVersionError(
                f"workflow run {self.id} expected version {expected_version}, "
                f"but found {self.version}"
            )
        self.version += 1

    def start(self) -> None:
        if self.status != WorkflowRunStatus.CREATED:
            raise ValueError("Only created workflow run can start")
        self.status = WorkflowRunStatus.RUNNING

    def pause(self) -> None:
        if self.status != WorkflowRunStatus.RUNNING:
            raise ValueError("Only running workflow run can pause")
        self.status = WorkflowRunStatus.PAUSED

    def resume(self) -> None:
        if self.status != WorkflowRunStatus.PAUSED:
            raise ValueError("Only paused workflow run can resume")
        self.status = WorkflowRunStatus.RUNNING

    def complete(self) -> None:
        """标记工作流完成：要求所有阶段均已成功或被跳过。"""
        if self.status != WorkflowRunStatus.RUNNING:
            raise ValueError("Only running workflow run can complete")
        if not self.all_stages_settled():
            raise ValueError("All stages must be succeeded or skipped to complete")
        self.status = WorkflowRunStatus.COMPLETED

    def all_stages_settled(self) -> bool:
        """是否所有阶段都已落定为成功或跳过。"""
        return all(
            stage_run.status in {StageRunStatus.SUCCEEDED, StageRunStatus.SKIPPED}
            for stage_run in self.stage_runs
        )

    def next_runnable_stage(self) -> StageRun | None:
        if self.status != WorkflowRunStatus.RUNNING:
            return None
        for stage_run in self.stage_runs:
            if stage_run.status != StageRunStatus.PENDING:
                continue
            if self.dependencies_satisfied(stage_run):
                return stage_run
        return None

    def dependencies_satisfied(self, stage_run: StageRun) -> bool:
        completed = {
            item.stage_name
            for item in self.stage_runs
            if item.status == StageRunStatus.SUCCEEDED
        }
        return all(dependency in completed for dependency in stage_run.depends_on)

    def fail_stage(self, stage_name: str, error_message: str) -> StageRun:
        stage_run = self.stage_run(stage_name)
        stage_run.fail(error_message)
        self.status = WorkflowRunStatus.FAILED
        return stage_run

    def rerun_stage(self, stage_name: str) -> StageRun:
        stage_run = self.stage_run(stage_name)
        if stage_run.status != StageRunStatus.FAILED:
            raise ValueError("Only failed stage can be rerun")
        stage_run.status = StageRunStatus.PENDING
        stage_run.error_message = None
        self.status = WorkflowRunStatus.RUNNING
        return stage_run

    def rerun_shot_step(self, stage_run_id: str, shot_id: str) -> StepRun:
        return StepRun(
            id=str(uuid4()),
            stage_run_id=stage_run_id,
            target_type="shot",
            target_id=shot_id,
        )

    def open_approval_gate(self, stage_name: str) -> ApprovalGate:
        """为等待审批的阶段开启审批门。

        要求阶段处于 WAITING_APPROVAL；同一阶段不重复开启 PENDING 门。
        """
        stage_run = self.stage_run(stage_name)
        if stage_run.status != StageRunStatus.WAITING_APPROVAL:
            raise ValueError("Only waiting approval stage can open an approval gate")
        existing = self._pending_gate_for(stage_run.id)
        if existing is not None:
            return existing
        gate = ApprovalGate.create(self.id, stage_run.id)
        self.approval_gates.append(gate)
        return gate

    def approve_stage(self, stage_name: str, reviewer_id: str, comment: str = "") -> StageRun:
        """审批通过：关闭审批门并使阶段成功，流程保持运行以便下游继续。"""
        stage_run = self.stage_run(stage_name)
        gate = self._require_pending_gate(stage_run.id)
        gate.approve(reviewer_id, comment)
        stage_run.approve()
        return stage_run

    def reject_stage(self, stage_name: str, reviewer_id: str, comment: str = "") -> StageRun:
        """审批拒绝：关闭审批门、阶段进入 FAILED，并暂停整个流程。"""
        stage_run = self.stage_run(stage_name)
        gate = self._require_pending_gate(stage_run.id)
        gate.reject(reviewer_id, comment)
        stage_run.reject(comment)
        self.status = WorkflowRunStatus.PAUSED
        return stage_run

    def request_stage_revision(
        self,
        stage_name: str,
        reviewer_id: str,
        revision_request: RevisionRequest,
        comment: str = "",
    ) -> StageRun:
        """审批打回修订：关闭审批门并将阶段重置为 PENDING 以便按修订指令重跑。"""
        stage_run = self.stage_run(stage_name)
        gate = self._require_pending_gate(stage_run.id)
        gate.request_revision(reviewer_id, revision_request, comment)
        stage_run.request_revision(revision_request)
        self.status = WorkflowRunStatus.RUNNING
        return stage_run

    def _pending_gate_for(self, stage_run_id: str) -> ApprovalGate | None:
        for gate in self.approval_gates:
            if (
                gate.stage_run_id == stage_run_id
                and gate.status == ApprovalGateStatus.PENDING
            ):
                return gate
        return None

    def _require_pending_gate(self, stage_run_id: str) -> ApprovalGate:
        gate = self._pending_gate_for(stage_run_id)
        if gate is None:
            raise ValueError("No pending approval gate for this stage")
        return gate

    def stage_run(self, stage_name: str) -> StageRun:
        for stage_run in self.stage_runs:
            if stage_run.stage_name == stage_name:
                return stage_run
        raise ValueError("StageRun not found")
