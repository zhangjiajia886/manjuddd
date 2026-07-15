"""ModelTrial 上下文的 SQLAlchemy 仓储（§17.2）。

负责在试用/探测/评测领域对象与 ORM 表之间转换。聚合根与其子实体分表存储：
ModelTrialSession 与其 ModelTrialResult 分表；ModelTrialDataset 与其 ModelTrialCase 分表。
复杂字段以 JSON 序列化。
"""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from manju.domain.model_governance.dataset import (
    ModelEvaluationRubric,
    ModelTrialCase,
    ModelTrialDataset,
)
from manju.domain.model_governance.decision import ModelSelectionDecision
from manju.domain.model_governance.trial import (
    ModelProbeResult,
    ModelTrialResult,
    ModelTrialSession,
)
from manju.domain.model_governance.values import Modality
from manju.infrastructure.orm_models import (
    ModelEvaluationRubricORM,
    ModelProbeResultORM,
    ModelSelectionDecisionORM,
    ModelTrialCaseORM,
    ModelTrialDatasetORM,
    ModelTrialResultORM,
    ModelTrialSessionORM,
)


def _upsert(session: Session, orm_cls, pk: str, orm) -> None:
    """根据主键上插：存在则逐字段更新，否则新增。"""
    existing = session.get(orm_cls, pk)
    if existing:
        for k, v in vars(orm).items():
            if not k.startswith("_"):
                setattr(existing, k, v)
    else:
        session.add(orm)


# ---------------------------------------------------------------------------
# ModelTrialSession / ModelTrialResult
# ---------------------------------------------------------------------------

class SQLAlchemyModelTrialSessionRepository:
    """试用会话仓储：会话与其结果分表存取。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, trial_session: ModelTrialSession) -> None:
        orm = ModelTrialSessionORM(
            id=trial_session.id,
            call_point_id=trial_session.call_point_id,
            call_point_label=trial_session.call_point_label,
            modality=str(trial_session.modality),
            input_text=trial_session.input_text,
            model_ids_json=json.dumps(list(trial_session.model_ids), ensure_ascii=False),
            created_at=trial_session.created_at,
        )
        _upsert(self._session, ModelTrialSessionORM, trial_session.id, orm)
        for result in trial_session.results:
            self._add_result(trial_session.id, result)

    def _add_result(self, session_id: str, result: ModelTrialResult) -> None:
        orm = ModelTrialResultORM(
            id=result.id, session_id=session_id, model_id=result.model_id,
            platform=result.platform, output=result.output, output_type=result.output_type,
            latency_ms=result.latency_ms, cost_cny=result.cost_cny,
            prompt_tokens=result.prompt_tokens, completion_tokens=result.completion_tokens,
            quality_score=result.quality_score, comprehensive_score=result.comprehensive_score,
            raw_response_json=(
                json.dumps(result.raw_response, ensure_ascii=False)
                if result.raw_response is not None else None
            ),
            error=result.error, created_at=result.created_at,
        )
        _upsert(self._session, ModelTrialResultORM, result.id, orm)

    def get(self, session_id: str) -> ModelTrialSession | None:
        row = self._session.get(ModelTrialSessionORM, session_id)
        if not row:
            return None
        result_rows = self._session.execute(
            select(ModelTrialResultORM).where(ModelTrialResultORM.session_id == session_id)
        ).scalars().all()
        trial_session = ModelTrialSession(
            id=row.id, call_point_id=row.call_point_id, call_point_label=row.call_point_label,
            modality=Modality(row.modality), input_text=row.input_text,
            model_ids=tuple(json.loads(row.model_ids_json)),
            results=[self._result_from_orm(r) for r in result_rows],
            created_at=row.created_at,
        )
        return trial_session

    def list_for_call_point(self, call_point_id: str, limit: int = 20) -> list[ModelTrialSession]:
        rows = self._session.execute(
            select(ModelTrialSessionORM)
            .where(ModelTrialSessionORM.call_point_id == call_point_id)
            .order_by(ModelTrialSessionORM.created_at.desc())
            .limit(limit)
        ).scalars().all()
        return [s for s in (self.get(r.id) for r in rows) if s is not None]

    @staticmethod
    def _result_from_orm(row: ModelTrialResultORM) -> ModelTrialResult:
        return ModelTrialResult(
            id=row.id, model_id=row.model_id, platform=row.platform, output=row.output,
            output_type=row.output_type, latency_ms=row.latency_ms, cost_cny=row.cost_cny,
            prompt_tokens=row.prompt_tokens, completion_tokens=row.completion_tokens,
            quality_score=row.quality_score, comprehensive_score=row.comprehensive_score,
            raw_response=json.loads(row.raw_response_json) if row.raw_response_json else None,
            error=row.error, created_at=row.created_at,
        )


# ---------------------------------------------------------------------------
# ModelProbeResult
# ---------------------------------------------------------------------------

class SQLAlchemyModelProbeResultRepository:
    """探测结果仓储：单模型单接口探测结果存取。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, probe: ModelProbeResult) -> None:
        orm = ModelProbeResultORM(
            id=probe.id, provider_id=probe.provider_id, model_id=probe.model_id,
            modality=str(probe.modality),
            request_snapshot_json=json.dumps(probe.request_snapshot, ensure_ascii=False),
            response_snapshot_json=(
                json.dumps(probe.response_snapshot, ensure_ascii=False)
                if probe.response_snapshot is not None else None
            ),
            latency_ms=probe.latency_ms, authentication_error=probe.authentication_error,
            schema_parse_error=probe.schema_parse_error, error=probe.error,
            created_at=probe.created_at,
        )
        _upsert(self._session, ModelProbeResultORM, probe.id, orm)

    def get(self, probe_id: str) -> ModelProbeResult | None:
        row = self._session.get(ModelProbeResultORM, probe_id)
        if not row:
            return None
        return ModelProbeResult(
            id=row.id, provider_id=row.provider_id, model_id=row.model_id,
            modality=Modality(row.modality),
            request_snapshot=json.loads(row.request_snapshot_json),
            response_snapshot=(
                json.loads(row.response_snapshot_json) if row.response_snapshot_json else None
            ),
            latency_ms=row.latency_ms, authentication_error=row.authentication_error,
            schema_parse_error=row.schema_parse_error, error=row.error, created_at=row.created_at,
        )


# ---------------------------------------------------------------------------
# ModelTrialDataset / ModelTrialCase / ModelEvaluationRubric
# ---------------------------------------------------------------------------

class SQLAlchemyModelTrialDatasetRepository:
    """评测测试集仓储：测试集与其样本分表存取。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, dataset: ModelTrialDataset) -> None:
        orm = ModelTrialDatasetORM(
            id=dataset.id, call_point_id=dataset.call_point_id, name=dataset.name,
            modality=str(dataset.modality),
            rubric_json=json.dumps(dataset.rubric.dimension_weights, ensure_ascii=False),
            created_at=dataset.created_at,
        )
        _upsert(self._session, ModelTrialDatasetORM, dataset.id, orm)
        for case in dataset.cases:
            self._add_case(dataset.id, case)

    def _add_case(self, dataset_id: str, case: ModelTrialCase) -> None:
        orm = ModelTrialCaseORM(
            id=case.id, dataset_id=dataset_id, input_text=case.input_text,
            expected_output=case.expected_output,
            tags_json=json.dumps(list(case.tags), ensure_ascii=False),
        )
        _upsert(self._session, ModelTrialCaseORM, case.id, orm)

    def get(self, dataset_id: str) -> ModelTrialDataset | None:
        row = self._session.get(ModelTrialDatasetORM, dataset_id)
        if not row:
            return None
        case_rows = self._session.execute(
            select(ModelTrialCaseORM).where(ModelTrialCaseORM.dataset_id == dataset_id)
        ).scalars().all()
        return ModelTrialDataset(
            id=row.id, call_point_id=row.call_point_id, name=row.name,
            modality=Modality(row.modality),
            rubric=ModelEvaluationRubric(dimension_weights=json.loads(row.rubric_json)),
            cases=[
                ModelTrialCase(
                    id=c.id, input_text=c.input_text, expected_output=c.expected_output,
                    tags=tuple(json.loads(c.tags_json)),
                )
                for c in case_rows
            ],
            created_at=row.created_at,
        )


class SQLAlchemyModelEvaluationRubricRepository:
    """评分规则仓储：按调用点存取评分规则（独立存储，便于复用）。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, rubric_id: str, call_point_id: str, rubric: ModelEvaluationRubric) -> None:
        orm = ModelEvaluationRubricORM(
            id=rubric_id, call_point_id=call_point_id,
            dimension_weights_json=json.dumps(rubric.dimension_weights, ensure_ascii=False),
        )
        _upsert(self._session, ModelEvaluationRubricORM, rubric_id, orm)

    def get(self, rubric_id: str) -> ModelEvaluationRubric | None:
        row = self._session.get(ModelEvaluationRubricORM, rubric_id)
        if not row:
            return None
        return ModelEvaluationRubric(dimension_weights=json.loads(row.dimension_weights_json))


# ---------------------------------------------------------------------------
# ModelSelectionDecision
# ---------------------------------------------------------------------------

class SQLAlchemyModelSelectionDecisionRepository:
    """模型选择决策仓储：存取决策并支持按调用点查询最新。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, decision: ModelSelectionDecision) -> None:
        orm = ModelSelectionDecisionORM(
            id=decision.id, call_point_id=decision.call_point_id,
            provider_id=decision.provider_id, model_id=decision.model_id,
            trial_session_id=decision.trial_session_id, trial_result_id=decision.trial_result_id,
            comprehensive_score=decision.comprehensive_score, reason=decision.reason,
            decided_by=decision.decided_by, created_at=decision.created_at,
        )
        _upsert(self._session, ModelSelectionDecisionORM, decision.id, orm)

    def get(self, decision_id: str) -> ModelSelectionDecision | None:
        row = self._session.get(ModelSelectionDecisionORM, decision_id)
        return self._from_orm(row) if row else None

    def find_latest_for_call_point(self, call_point_id: str) -> ModelSelectionDecision | None:
        row = self._session.execute(
            select(ModelSelectionDecisionORM)
            .where(ModelSelectionDecisionORM.call_point_id == call_point_id)
            .order_by(ModelSelectionDecisionORM.created_at.desc())
        ).scalars().first()
        return self._from_orm(row) if row else None

    @staticmethod
    def _from_orm(row: ModelSelectionDecisionORM) -> ModelSelectionDecision:
        return ModelSelectionDecision(
            id=row.id, call_point_id=row.call_point_id, provider_id=row.provider_id,
            model_id=row.model_id, trial_session_id=row.trial_session_id,
            trial_result_id=row.trial_result_id, comprehensive_score=row.comprehensive_score,
            reason=row.reason, decided_by=row.decided_by, created_at=row.created_at,
        )
