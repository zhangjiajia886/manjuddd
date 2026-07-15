from dataclasses import dataclass
from typing import Protocol

from manju.domain.workflow import StageRun


@dataclass(frozen=True)
class StageResult:
    output_snapshot: dict[str, object]
    requires_approval: bool = False
    error_message: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.error_message is None


class StageExecutor(Protocol):
    stage_name: str

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        pass


class StageExecutorRegistry:
    def __init__(self) -> None:
        self._executors: dict[str, StageExecutor] = {}

    def register(self, executor: StageExecutor) -> None:
        self._executors[executor.stage_name] = executor

    def get(self, stage_name: str) -> StageExecutor:
        try:
            return self._executors[stage_name]
        except KeyError as exc:
            raise ValueError("StageExecutor not registered") from exc


@dataclass(frozen=True)
class FakeStageExecutor:
    stage_name: str
    requires_approval: bool = False

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        return StageResult(
            output_snapshot={
                "stage_run_id": stage_run.id,
                "stage_name": self.stage_name,
                "input_snapshot": input_snapshot,
            },
            requires_approval=self.requires_approval,
        )


class IntentStageExecutor(FakeStageExecutor):
    def __init__(self) -> None:
        super().__init__(stage_name="intent")


class StructureStageExecutor(FakeStageExecutor):
    def __init__(self) -> None:
        super().__init__(stage_name="structure")


class EpisodeScriptStageExecutor(FakeStageExecutor):
    def __init__(self) -> None:
        super().__init__(stage_name="episode_script")


class StoryboardStageExecutor(FakeStageExecutor):
    def __init__(self) -> None:
        super().__init__(stage_name="storyboard", requires_approval=True)
