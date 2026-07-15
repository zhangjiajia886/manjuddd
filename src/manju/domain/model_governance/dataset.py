"""ModelTrialDataset——调用点评测测试集相关领域模型。

对应 §17.2。为某调用点维护一组可复用的评测样本（ModelTrialCase）与评分规则
（ModelEvaluationRubric），支撑批量模型评测的标准化输入与打分口径。

- ModelEvaluationRubric：评分规则（值对象），定义各维度权重，归一化后用于加权。
- ModelTrialCase：测试样本（实体），一条标准输入及可选期望输出。
- ModelTrialDataset：测试集（聚合根），绑定调用点，维护样本集合与评分规则。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from manju.domain.model_governance.values import Modality


@dataclass(frozen=True)
class ModelEvaluationRubric:
    """评分规则值对象：各维度名称到权重的映射。

    权重非负；提供归一化以便不同测试集的评分口径可比较。
    """

    dimension_weights: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for dimension, weight in self.dimension_weights.items():
            if weight < 0:
                raise ValueError(f"weight for {dimension} must be non-negative")

    @property
    def total_weight(self) -> float:
        return sum(self.dimension_weights.values())

    def normalized_weights(self) -> dict[str, float]:
        """返回归一化后的权重；总权重为 0 时返回空映射。"""
        total = self.total_weight
        if total <= 0:
            return {}
        return {d: w / total for d, w in self.dimension_weights.items()}

    def weighted_score(self, dimension_scores: dict[str, float]) -> float:
        """按归一化权重对各维度评分加权求和。"""
        weights = self.normalized_weights()
        return sum(weights.get(d, 0.0) * s for d, s in dimension_scores.items())


@dataclass
class ModelTrialCase:
    """评测测试样本：一条标准输入及可选期望输出。"""

    id: str
    input_text: str
    expected_output: str | None = None
    tags: tuple[str, ...] = ()

    @classmethod
    def create(
        cls,
        input_text: str,
        expected_output: str | None = None,
        tags: tuple[str, ...] = (),
    ) -> "ModelTrialCase":
        """工厂方法：创建测试样本；输入文本不得为空。"""
        if not input_text:
            raise ValueError("input_text is required")
        return cls(
            id=str(uuid4()),
            input_text=input_text,
            expected_output=expected_output,
            tags=tags,
        )


@dataclass
class ModelTrialDataset:
    """调用点评测测试集（聚合根）：维护样本集合与评分规则。"""

    id: str
    call_point_id: str
    name: str
    modality: Modality
    rubric: ModelEvaluationRubric = field(default_factory=ModelEvaluationRubric)
    cases: list[ModelTrialCase] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        call_point_id: str,
        name: str,
        modality: Modality,
        rubric: ModelEvaluationRubric | None = None,
    ) -> "ModelTrialDataset":
        """工厂方法：创建测试集；调用点与名称必填。"""
        if not call_point_id:
            raise ValueError("call_point_id is required")
        if not name:
            raise ValueError("name is required")
        return cls(
            id=str(uuid4()),
            call_point_id=call_point_id,
            name=name,
            modality=modality,
            rubric=rubric or ModelEvaluationRubric(),
        )

    def add_case(self, case: ModelTrialCase) -> None:
        """加入一条测试样本，样本 id 不得重复。"""
        if any(c.id == case.id for c in self.cases):
            raise ValueError(f"case {case.id} already exists")
        self.cases.append(case)

    def set_rubric(self, rubric: ModelEvaluationRubric) -> None:
        """更新评分规则。"""
        self.rubric = rubric

    @property
    def case_count(self) -> int:
        return len(self.cases)
