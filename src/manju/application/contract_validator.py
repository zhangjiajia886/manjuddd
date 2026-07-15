"""ContractValidator：对 Stage 输入/输出进行契约校验。

支持两种校验方式：Pydantic 模型优先，其次 JSON Schema；两者都未提供时默认通过。
StageContractEnforcer 在校验失败时会将 StageRun 标记为失败，并记录校验快照。
"""
from dataclasses import dataclass, field
from typing import Any

from manju.domain.workflow import StageRun


@dataclass(frozen=True)
class ValidationResult:
    """校验结果值对象：是否通过、错误列表与校验后的载荷。"""

    valid: bool
    errors: tuple[str, ...] = ()
    validated_payload: dict[str, Any] | None = None

    def snapshot(self) -> dict[str, object]:
        """导出校验结果快照（不含载荷本体）。"""
        return {
            "valid": self.valid,
            "errors": list(self.errors),
        }


@dataclass
class ContractValidator:
    input_schema: dict[str, Any] | None = None
    output_schema: dict[str, Any] | None = None
    pydantic_input_model: type | None = None
    pydantic_output_model: type | None = None

    def validate_input(self, payload: dict[str, Any]) -> ValidationResult:
        """校验输入载荷。"""
        return self._validate(payload, self.input_schema, self.pydantic_input_model)

    def validate_output(self, payload: dict[str, Any]) -> ValidationResult:
        """校验输出载荷。"""
        return self._validate(payload, self.output_schema, self.pydantic_output_model)

    def _validate(
        self,
        payload: dict[str, Any],
        schema: dict[str, Any] | None,
        pydantic_model: type | None,
    ) -> ValidationResult:
        """校验分发：Pydantic 模型优先，其次 JSON Schema，都未提供时默认通过。"""
        if pydantic_model is not None:
            return self._validate_pydantic(payload, pydantic_model)
        if schema is not None:
            return self._validate_json_schema(payload, schema)
        return ValidationResult(valid=True, validated_payload=dict(payload))

    def _validate_pydantic(self, payload: dict[str, Any], model: type) -> ValidationResult:
        """使用 Pydantic 模型校验，实例化失败即视为不通过。"""
        try:
            instance = model(**payload)
        except Exception as exc:
            return ValidationResult(valid=False, errors=(str(exc),))
        dump = getattr(instance, "model_dump", None)
        validated = dump() if callable(dump) else dict(payload)
        return ValidationResult(valid=True, validated_payload=validated)

    def _validate_json_schema(
        self,
        payload: dict[str, Any],
        schema: dict[str, Any],
    ) -> ValidationResult:
        """使用简化 JSON Schema 校验：检查 required 字段与 properties 类型。"""
        errors: list[str] = []
        required = schema.get("required", [])
        properties: dict[str, Any] = schema.get("properties", {})

        for field_name in required:
            if field_name not in payload:
                errors.append(f"Missing required field: {field_name}")

        for field_name, rule in properties.items():
            if field_name not in payload:
                continue
            expected_type = rule.get("type")
            if expected_type and not self._type_matches(payload[field_name], expected_type):
                errors.append(
                    f"Field {field_name} expected type {expected_type}, "
                    f"got {type(payload[field_name]).__name__}"
                )

        if errors:
            return ValidationResult(valid=False, errors=tuple(errors))
        return ValidationResult(valid=True, validated_payload=dict(payload))

    @staticmethod
    def _type_matches(value: Any, expected_type: str) -> bool:
        """将 JSON Schema 类型映射为 Python 类型并判断匹配（bool 不视为 integer/number）。"""
        mapping: dict[str, type | tuple[type, ...]] = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        expected = mapping.get(expected_type)
        if expected is None:
            return True
        if expected_type == "integer" and isinstance(value, bool):
            return False
        if expected_type == "number" and isinstance(value, bool):
            return False
        return isinstance(value, expected)


@dataclass
class StageContractEnforcer:
    """Stage 契约执行器：调用校验并在失败时将 StageRun 标记为失败。"""

    validator: ContractValidator
    validation_snapshots: list[dict[str, object]] = field(default_factory=list)

    def enforce_input(self, stage_run: StageRun, payload: dict[str, Any]) -> ValidationResult:
        """执行输入契约校验。"""
        return self._enforce(stage_run, payload, self.validator.validate_input, "input")

    def enforce_output(self, stage_run: StageRun, payload: dict[str, Any]) -> ValidationResult:
        """执行输出契约校验。"""
        return self._enforce(stage_run, payload, self.validator.validate_output, "output")

    def _enforce(
        self,
        stage_run: StageRun,
        payload: dict[str, Any],
        validate,
        contract_kind: str,
    ) -> ValidationResult:
        """执行校验、记录快照，并在不通过时标记 StageRun 失败。"""
        result = validate(payload)
        snapshot = {"contract": contract_kind, **result.snapshot()}
        self.validation_snapshots.append(snapshot)
        if not result.valid:
            stage_run.fail(f"{contract_kind} contract validation failed: {list(result.errors)}")
        return result
