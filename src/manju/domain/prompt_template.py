"""PromptTemplate 聚合：管理提示词模板的版本、变量与输出结构。

支持从模板体中提取 ``{{var}}`` 变量、渲染填值，并生成快照供 StageRun 固化。
"""
import re
from dataclasses import dataclass, field
from uuid import uuid4

from manju.domain.prompt_asset import PromptKind

# 匹配 ``{{ 变量名 }}`` 占位符的正则
_VARIABLE_PATTERN = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@dataclass
class PromptTemplate:
    id: str
    template_id: str
    version: int
    body: str
    variables: tuple[str, ...] = ()
    output_schema: dict[str, object] = field(default_factory=dict)
    enabled: bool = True
    # -- 漫剧流水线扩展（均可空，向后兼容既有模板）。
    kind: PromptKind = PromptKind.STORYBOARD  # 模板种类，决定扩写风格与目标对象
    style_preset: str = ""                     # 统一风格约束（如「3D精品/UE5/Octane」）
    positive_prefix: str = ""                  # 通用正面词前缀（(((masterpiece))) 等）
    negative_preset: str = ""                  # 负面词组（教程 A–F 组之一）

    @classmethod
    def create(
        cls,
        template_id: str,
        version: int,
        body: str,
        variables: list[str] | None = None,
        output_schema: dict[str, object] | None = None,
        kind: PromptKind = PromptKind.STORYBOARD,
        style_preset: str = "",
        positive_prefix: str = "",
        negative_preset: str = "",
    ) -> "PromptTemplate":
        """工厂方法：未显式声明变量时从模板体提取；模板体引用未声明变量时报错。"""
        declared = tuple(variables) if variables is not None else cls._extract_variables(body)
        missing = [name for name in cls._extract_variables(body) if name not in declared]
        if missing:
            raise ValueError(f"Prompt body references undeclared variables: {missing}")
        return cls(
            id=str(uuid4()),
            template_id=template_id,
            version=version,
            body=body,
            variables=declared,
            output_schema=output_schema or {},
            kind=kind,
            style_preset=style_preset,
            positive_prefix=positive_prefix,
            negative_preset=negative_preset,
        )

    @staticmethod
    def _extract_variables(body: str) -> tuple[str, ...]:
        """从模板体中按出现顺序提取去重后的变量名。"""
        seen: list[str] = []
        for match in _VARIABLE_PATTERN.finditer(body):
            name = match.group(1)
            if name not in seen:
                seen.append(name)
        return tuple(seen)

    def render(self, values: dict[str, object]) -> str:
        """用给定值渲染模板；缺少变量值时报错。"""
        missing = [name for name in self.variables if name not in values]
        if missing:
            raise ValueError(f"Missing values for prompt variables: {missing}")

        def _replace(match: re.Match[str]) -> str:
            return str(values[match.group(1)])

        return _VARIABLE_PATTERN.sub(_replace, self.body)

    def snapshot(self) -> dict[str, object]:
        """导出模板快照，供 StageRun 固化当时使用的提示词版本。"""
        return {
            "template_id": self.template_id,
            "version": self.version,
            "body": self.body,
            "variables": list(self.variables),
            "output_schema": dict(self.output_schema),
            "kind": str(self.kind),
            "style_preset": self.style_preset,
            "positive_prefix": self.positive_prefix,
            "negative_preset": self.negative_preset,
        }
