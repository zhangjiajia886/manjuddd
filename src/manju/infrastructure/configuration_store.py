"""配置存取适配器（infrastructure 层）。

C1 仅实现只读 load：依据字段规格表把 Settings 当前值组装为领域聚合
RuntimeConfig，secret 字段经 SecretValue 脱敏。写回 .env.local（apply/diff）
在 C2 引入，故此处不触碰文件系统。

字段规格表是 infrastructure 的职责——它知道 Settings 的具体字段名与语义，
领域层只消费组装好的 ConfigField，不感知 pydantic_settings。
"""
from __future__ import annotations

from dataclasses import dataclass

from manju.bootstrap.settings import Settings
from manju.domain.configuration.runtime_config import (
    ConfigCategory,
    ConfigField,
    ConfigValueType,
    RuntimeConfig,
    SecretValue,
)


@dataclass(frozen=True)
class _FieldSpec:
    """单个 Settings 字段的元数据：决定分类、类型、展示名与是否需重启。"""

    key: str
    category: ConfigCategory
    value_type: ConfigValueType
    label: str
    description: str = ""
    editable: bool = True
    requires_restart: bool = False


# 连接 / 持久化 / 前缀类在进程启动时建立或固化，改后需重启生效（requires_restart）。
# 凭据与功能开关在运行时按需读取，改后清缓存即可，标记为无需重启。
_C = ConfigCategory
_T = ConfigValueType
_FIELD_SPECS: tuple[_FieldSpec, ...] = (
    # -- 应用 --
    _FieldSpec("app_name", _C.APP, _T.STRING, "应用名称", requires_restart=True),
    _FieldSpec("app_env", _C.APP, _T.STRING, "运行环境", requires_restart=True),
    _FieldSpec("app_debug", _C.APP, _T.BOOL, "调试模式", requires_restart=True),
    _FieldSpec("app_config_profile", _C.APP, _T.STRING, "配置档位"),
    _FieldSpec("ddd_project_code", _C.APP, _T.STRING, "项目代号"),
    _FieldSpec("ddd_resource_prefix", _C.APP, _T.STRING, "资源前缀"),
    _FieldSpec("storyboard_shot_count", _C.APP, _T.INT, "分镜镜头数"),
    _FieldSpec("use_mock", _C.APP, _T.BOOL, "Mock 模式"),
    # -- 数据库 / 缓存 / 向量库 --
    _FieldSpec("mysql_host", _C.DATABASE, _T.STRING, "MySQL 主机", requires_restart=True),
    _FieldSpec("mysql_port", _C.DATABASE, _T.INT, "MySQL 端口", requires_restart=True),
    _FieldSpec("mysql_user", _C.DATABASE, _T.STRING, "MySQL 用户", requires_restart=True),
    _FieldSpec("mysql_password", _C.DATABASE, _T.SECRET, "MySQL 密码", requires_restart=True),
    _FieldSpec("mysql_database", _C.DATABASE, _T.STRING, "MySQL 库名", requires_restart=True),
    _FieldSpec("mysql_table_prefix", _C.DATABASE, _T.STRING, "表前缀", requires_restart=True),
    _FieldSpec("redis_url", _C.DATABASE, _T.URL, "Redis 连接", requires_restart=True),
    _FieldSpec("redis_max_connections", _C.DATABASE, _T.INT, "Redis 连接池上限", requires_restart=True),
    _FieldSpec("redis_key_prefix", _C.DATABASE, _T.STRING, "Redis 键前缀"),
    _FieldSpec("milvus_address", _C.DATABASE, _T.STRING, "Milvus 地址", requires_restart=True),
    _FieldSpec("milvus_token", _C.DATABASE, _T.SECRET, "Milvus Token", requires_restart=True),
    _FieldSpec("milvus_collection_prefix", _C.DATABASE, _T.STRING, "Milvus 集合前缀"),
    # -- 持久化 --
    _FieldSpec("novel_persistence_enabled", _C.PERSISTENCE, _T.BOOL, "小说域持久化", requires_restart=True),
    _FieldSpec("novel_persistence_backend", _C.PERSISTENCE, _T.STRING, "小说域后端", requires_restart=True),
    _FieldSpec("novel_persistence_sqlite_path", _C.PERSISTENCE, _T.STRING, "小说域 SQLite 路径", requires_restart=True),
    _FieldSpec("creative_persistence_enabled", _C.PERSISTENCE, _T.BOOL, "创作域持久化", requires_restart=True),
    _FieldSpec("creative_persistence_backend", _C.PERSISTENCE, _T.STRING, "创作域后端", requires_restart=True),
    _FieldSpec("creative_persistence_sqlite_path", _C.PERSISTENCE, _T.STRING, "创作域 SQLite 路径", requires_restart=True),
    # -- 功能开关 --
    _FieldSpec("smart_planner_enabled", _C.FEATURE_FLAG, _T.BOOL, "智能规划"),
    _FieldSpec("model_router_enabled", _C.FEATURE_FLAG, _T.BOOL, "模型路由"),
    _FieldSpec("hermes_agent_enabled", _C.FEATURE_FLAG, _T.BOOL, "Hermes 智能体"),
    _FieldSpec("ddd_workflow_enabled", _C.FEATURE_FLAG, _T.BOOL, "工作流"),
    _FieldSpec("ddd_rag_enabled", _C.FEATURE_FLAG, _T.BOOL, "RAG 检索"),
    _FieldSpec("ddd_model_governance_enabled", _C.FEATURE_FLAG, _T.BOOL, "模型治理"),
    # -- LLM 供应商 --
    _FieldSpec("bailian_api_key", _C.LLM_PROVIDER, _T.SECRET, "百炼 API Key"),
    _FieldSpec("bailian_api_base", _C.LLM_PROVIDER, _T.URL, "百炼 API Base"),
    _FieldSpec("bailian_workspace_id", _C.LLM_PROVIDER, _T.STRING, "百炼 Workspace"),
    _FieldSpec("bailian_image_model", _C.LLM_PROVIDER, _T.STRING, "百炼图像模型"),
    _FieldSpec("bailian_embedding_model", _C.LLM_PROVIDER, _T.STRING, "百炼向量模型"),
    _FieldSpec("aipro_api_key", _C.LLM_PROVIDER, _T.SECRET, "Aipro API Key"),
    _FieldSpec("aipro_base_url", _C.LLM_PROVIDER, _T.URL, "Aipro Base URL"),
    _FieldSpec("aipro_default_model", _C.LLM_PROVIDER, _T.STRING, "Aipro 默认模型"),
    _FieldSpec("llm_api_key", _C.LLM_PROVIDER, _T.SECRET, "LLM API Key"),
    _FieldSpec("llm_base_url", _C.LLM_PROVIDER, _T.URL, "LLM Base URL"),
    _FieldSpec("llm_model", _C.LLM_PROVIDER, _T.STRING, "LLM 模型"),
    _FieldSpec("mmp_api_key", _C.LLM_PROVIDER, _T.SECRET, "MMP API Key"),
    _FieldSpec("mmp_base_url", _C.LLM_PROVIDER, _T.URL, "MMP Base URL"),
    _FieldSpec("mmp_model", _C.LLM_PROVIDER, _T.STRING, "MMP 模型"),
    _FieldSpec("embedding_api_key", _C.LLM_PROVIDER, _T.SECRET, "Embedding API Key"),
    _FieldSpec("embedding_base_url", _C.LLM_PROVIDER, _T.URL, "Embedding Base URL"),
    _FieldSpec("embedding_model", _C.LLM_PROVIDER, _T.STRING, "Embedding 模型"),
    _FieldSpec("embedding_dim", _C.LLM_PROVIDER, _T.INT, "Embedding 维度"),
    # -- 媒体供应商 --
    _FieldSpec("media_backend", _C.MEDIA_PROVIDER, _T.STRING, "媒体后端", requires_restart=True),
    _FieldSpec("media_storage_dir", _C.MEDIA_PROVIDER, _T.STRING, "媒体落地目录", requires_restart=True),
    _FieldSpec("media_ffmpeg_bin", _C.MEDIA_PROVIDER, _T.STRING, "ffmpeg 路径"),
    _FieldSpec("jimeng_enabled", _C.MEDIA_PROVIDER, _T.BOOL, "即梦图像"),
    _FieldSpec("jimeng_ak", _C.MEDIA_PROVIDER, _T.SECRET, "即梦 AK"),
    _FieldSpec("jimeng_sk", _C.MEDIA_PROVIDER, _T.SECRET, "即梦 SK"),
    _FieldSpec("comfyui_url", _C.MEDIA_PROVIDER, _T.URL, "ComfyUI 地址"),
    _FieldSpec("comfyui_enabled", _C.MEDIA_PROVIDER, _T.BOOL, "ComfyUI 开关"),
    _FieldSpec("ark_api_key", _C.MEDIA_PROVIDER, _T.SECRET, "Ark API Key"),
    _FieldSpec("ark_video_model", _C.MEDIA_PROVIDER, _T.STRING, "Ark 视频模型"),
    _FieldSpec("ark_base_url", _C.MEDIA_PROVIDER, _T.URL, "Ark Base URL"),
    _FieldSpec("kling_api_key", _C.MEDIA_PROVIDER, _T.SECRET, "Kling API Key"),
    _FieldSpec("vidu_api_key", _C.MEDIA_PROVIDER, _T.SECRET, "Vidu API Key"),
    _FieldSpec("fish_api_url", _C.MEDIA_PROVIDER, _T.URL, "Fish TTS 地址"),
    _FieldSpec("fish_api_key", _C.MEDIA_PROVIDER, _T.SECRET, "Fish API Key"),
    _FieldSpec("fish_default_voice", _C.MEDIA_PROVIDER, _T.STRING, "Fish 默认音色"),
    _FieldSpec("southgrid_tts_host", _C.MEDIA_PROVIDER, _T.STRING, "南网 TTS 主机"),
    _FieldSpec("southgrid_tts_model", _C.MEDIA_PROVIDER, _T.STRING, "南网 TTS 模型"),
    _FieldSpec("soul_enabled", _C.MEDIA_PROVIDER, _T.BOOL, "Soul 开关"),
    _FieldSpec("soul_hf_token", _C.MEDIA_PROVIDER, _T.SECRET, "Soul HF Token"),
    # -- 资源前缀 --
    _FieldSpec("workflow_template_prefix", _C.PREFIX, _T.STRING, "工作流模板前缀"),
    _FieldSpec("workflow_run_prefix", _C.PREFIX, _T.STRING, "工作流运行前缀"),
    _FieldSpec("artifact_storage_prefix", _C.PREFIX, _T.STRING, "产物存储前缀"),
    _FieldSpec("knowledge_collection_prefix", _C.PREFIX, _T.STRING, "知识库集合前缀"),
    _FieldSpec("model_invocation_trace_prefix", _C.PREFIX, _T.STRING, "模型调用留痕前缀"),
    _FieldSpec("hermes_trace_prefix", _C.PREFIX, _T.STRING, "Hermes 留痕前缀"),
)


class DotenvConfigStore:
    """以 Settings（.env.local 后端）为数据源的配置存取适配器。

    C1 仅实现 load（只读、脱敏）。apply/diff 写回在 C2 引入。
    """

    def __init__(self, field_specs: tuple[_FieldSpec, ...] = _FIELD_SPECS) -> None:
        self._specs = field_specs

    def load(self, settings: Settings) -> RuntimeConfig:
        """据字段规格表读取 Settings 当前值，组装脱敏后的 RuntimeConfig。"""
        fields: list[ConfigField] = []
        for spec in self._specs:
            raw = getattr(settings, spec.key, None)
            if spec.value_type == ConfigValueType.SECRET:
                fields.append(
                    ConfigField(
                        key=spec.key,
                        category=spec.category,
                        value_type=spec.value_type,
                        label=spec.label,
                        description=spec.description,
                        secret_view=SecretValue.from_raw(str(raw or "")),
                        editable=spec.editable,
                        requires_restart=spec.requires_restart,
                    )
                )
            else:
                fields.append(
                    ConfigField(
                        key=spec.key,
                        category=spec.category,
                        value_type=spec.value_type,
                        label=spec.label,
                        description=spec.description,
                        value=raw,
                        editable=spec.editable,
                        requires_restart=spec.requires_restart,
                    )
                )
        return RuntimeConfig(fields=fields)
