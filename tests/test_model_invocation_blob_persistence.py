"""SQLAlchemyModelInvocationRepository（占位 JSON blob 实现）回归测试。

钉死并防回归:该仓储原用 json.dumps(vars(invocation)) 整存，因 created_at(datetime)
无法 JSON 序列化而必崩，且 add 用 if not existing 无法更新。
本测试验证显式 _to_dict 映射 + upsert 正确。

注:生产链路实际使用 governance_model_invocations(显式列仓储)，此占位实现仍属
UoW.model_invocations Port 契约的一部分，修复保证其至少可用。
"""
from manju.domain.model_governance.invocation import ModelInvocation
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def test_model_invocation_blob_round_trip() -> None:
    uow = build_uow()
    inv = ModelInvocation.start(
        call_point_id="cp", provider_id="p", model_id="m", input_snapshot={"x": 1}
    )
    with uow:
        uow.model_invocations.add(inv)
        uow.commit()
    with uow:
        got = uow.model_invocations.get(inv.id)
        assert got is not None
        assert got["call_point_id"] == "cp"
        assert got["status"] == "pending"
        assert got["input_snapshot"] == {"x": 1}
        assert got["created_at"] is not None


def test_model_invocation_blob_upsert_updates() -> None:
    uow = build_uow()
    inv = ModelInvocation.start(call_point_id="cp", provider_id="p", model_id="m")
    with uow:
        uow.model_invocations.add(inv)
        uow.commit()
    inv.succeed(output_snapshot={"text": "ok"}, latency_ms=12.0, cost=0.001)
    with uow:
        uow.model_invocations.add(inv)
        uow.commit()
    with uow:
        got = uow.model_invocations.get(inv.id)
        assert got["status"] == "succeeded"
        assert got["latency_ms"] == 12.0
        assert got["output_snapshot"] == {"text": "ok"}


def test_model_invocation_blob_get_missing() -> None:
    uow = build_uow()
    with uow:
        assert uow.model_invocations.get("nope") is None
