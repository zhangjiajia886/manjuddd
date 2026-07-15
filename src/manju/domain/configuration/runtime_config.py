"""配置域聚合：RuntimeConfig / ConfigField 与值对象 SecretValue。

按 DDD 风格把「运行时配置」建模为聚合：一组 ConfigField 的一致性边界。
聚合只负责分类组织、读取脱敏视图与（后续 C2 才用的）变更校验/差分，
不读环境变量、不碰文件系统——加载与落盘由 infrastructure 的 ConfigStore 完成。

secret 字段以 SecretValue 表达，读路径只暴露「是否已设置」与掩码尾段，
从类型层面杜绝凭据明文外泄。
"""
from dataclasses import dataclass, field
from enum import StrEnum


class ConfigCategory(StrEnum):
    """配置分类：决定前端「设置中心」的分组与排序。"""

    APP = "app"
    DATABASE = "database"
    PERSISTENCE = "persistence"
    FEATURE_FLAG = "feature_flag"
    LLM_PROVIDER = "llm_provider"
    MEDIA_PROVIDER = "media_provider"
    PREFIX = "prefix"


class ConfigValueType(StrEnum):
    """配置值类型：驱动校验规则与前端控件选择。"""

    STRING = "string"
    SECRET = "secret"
    INT = "int"
    BOOL = "bool"
    URL = "url"


@dataclass(frozen=True)
class SecretValue:
    """凭据值对象：只携带「是否已设置」与掩码，绝不在读路径回显明文。"""

    is_set: bool
    masked: str

    @classmethod
    def from_raw(cls, raw: str) -> "SecretValue":
        """由原始明文派生脱敏视图：未设置→空；已设置→仅保留尾 4 位。"""
        if not raw:
            return cls(is_set=False, masked="")
        tail = raw[-4:] if len(raw) >= 4 else raw
        return cls(is_set=True, masked=f"…{tail}")


@dataclass(frozen=True)
class ConfigField:
    """单条配置项（实体）。

    secret 字段的 value 恒为 None，仅以 secret_view 表达；非 secret 字段
    secret_view 恒为 None。editable=False 表示派生/只读项（如数据库连接串）。
    """

    key: str
    category: ConfigCategory
    value_type: ConfigValueType
    label: str
    description: str = ""
    value: object | None = None
    secret_view: SecretValue | None = None
    editable: bool = True
    requires_restart: bool = False

    @property
    def is_secret(self) -> bool:
        """是否凭据类字段。"""
        return self.value_type == ConfigValueType.SECRET


@dataclass
class RuntimeConfig:
    """运行时配置聚合根：一组 ConfigField 的一致性边界。

    职责：按分类组织字段、提供按 key/分类的查询。变更校验与差分在 C2 引入，
    当前 C1 仅承载只读组织能力。聚合不持有 Settings 实例，避免耦合基础设施。
    """

    fields: list[ConfigField] = field(default_factory=list)

    def get(self, key: str) -> ConfigField | None:
        """按 key 查找配置项；不存在返回 None。"""
        for f in self.fields:
            if f.key == key:
                return f
        return None

    def by_category(self, category: ConfigCategory) -> list[ConfigField]:
        """返回某分类下的全部配置项，保持加入顺序。"""
        return [f for f in self.fields if f.category == category]

    def categories(self) -> list[ConfigCategory]:
        """返回当前包含的分类列表（按 ConfigCategory 声明顺序去重）。"""
        present = {f.category for f in self.fields}
        return [c for c in ConfigCategory if c in present]
