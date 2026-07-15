from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env.local",
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    app_name: str = "14-ddd-manju"
    app_env: str = "local"
    app_debug: bool = False
    app_config_profile: str = "ddd-local"
    ddd_project_code: str = "14dddmanju"
    ddd_resource_prefix: str = "ddd_manju"

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "manju_ddd"
    mysql_table_prefix: str = "ddd_"

    redis_url: str = "redis://localhost:6379/14"
    redis_max_connections: int = 20
    redis_key_prefix: str = "ddd_manju:"

    milvus_address: str = "127.0.0.1:19530"
    milvus_token: str = ""
    milvus_collection_prefix: str = "ddd_manju_"

    workflow_template_prefix: str = "ddd_"
    workflow_run_prefix: str = "dddrun_"
    artifact_storage_prefix: str = "ddd_manju/artifacts"
    knowledge_collection_prefix: str = "ddd_manju_knowledge_"
    model_invocation_trace_prefix: str = "ddd_model_invocation_"
    hermes_trace_prefix: str = "ddd_hermes_"
    # 分镜阶段产出的镜头数量：真实 LLM 按此数量拆解结构化镜头并落库，供审批后批量合成。
    storyboard_shot_count: int = 30

    use_mock: bool = False
    # 小说域（上传/分析/知识库入库）持久化开关：开启后落库，进程重启数据不丢失；
    # 关闭则沿用进程内内存存储（测试默认走内存路径）。
    novel_persistence_enabled: bool = True
    # 持久化后端：mysql 走 Settings 的 MySQL 连接；sqlite 走本地文件（零依赖兜底）。
    novel_persistence_backend: str = "mysql"
    novel_persistence_sqlite_path: str = "var/novel_store.sqlite3"
    # 创作域（项目/剧集/工作流/分镜/产物/合成/成片/台词/小说）统一持久化开关：
    # 开启后整条创作链路落库（接入 SQLAlchemyUnitOfWork），进程重启可完整恢复；
    # 关闭则沿用进程内内存仓储（测试默认走内存路径，不触碰数据库）。
    creative_persistence_enabled: bool = False
    # 创作域持久化后端：mysql 走 Settings 的 MySQL 连接；sqlite 走本地文件（零依赖兜底）。
    creative_persistence_backend: str = "mysql"
    creative_persistence_sqlite_path: str = "var/creative_store.sqlite3"
    smart_planner_enabled: bool = True
    model_router_enabled: bool = True
    hermes_agent_enabled: bool = True
    ddd_workflow_enabled: bool = True
    ddd_rag_enabled: bool = True
    ddd_model_governance_enabled: bool = True

    bailian_api_key: str = ""
    bailian_api_base: str = ""
    bailian_workspace_id: str = ""
    # 百炼异步图片合成基址（DashScope 原生 API，非 OpenAI 兼容）
    bailian_dashscope_base: str = "https://dashscope.aliyuncs.com"
    bailian_image_model: str = "wanx2.1-t2i-turbo"
    # 百炼文本向量模型（OpenAI 兼容 /embeddings）；配置了 bailian_api_key 时
    # 小说知识库优先用其做真实语义向量化，否则回退离线 FakeTextEmbedder。
    bailian_embedding_model: str = "text-embedding-v3"

    aipro_api_key: str = ""
    aipro_base_url: str = ""
    aipro_default_model: str = ""

    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_custcode: str = ""
    llm_componentcode: str = ""

    mmp_model: str = ""
    mmp_base_url: str = ""
    mmp_api_key: str = ""
    mmp_custcode: str = ""
    mmp_componentcode: str = ""

    embedding_model: str = ""
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_custcode: str = ""
    embedding_componentcode: str = ""
    embedding_dim: int = 1024

    southgrid_tts_host: str = ""
    southgrid_tts_model: str = ""
    southgrid_tts_speaker: str = ""

    l1_llm_binding: str = ""
    l1_llm_model: str = ""
    l1_llm_binding_host: str = ""
    l1_llm_binding_api_key: str = ""
    l1_llm_custcode: str = ""
    l1_llm_componentcode: str = ""

    jimeng_enabled: bool = False
    jimeng_ak: str = ""
    jimeng_sk: str = ""
    jimeng_region: str = "cn-north-1"
    jimeng_host: str = "visual.volcengineapi.com"
    jimeng_timeout: int = 300
    jimeng_default_width: int = 768
    jimeng_default_height: int = 1024
    jimeng_legacy_req_key: str = ""

    comfyui_url: str = ""
    comfyui_timeout: int = 600
    comfyui_enabled: bool = False

    ark_api_key: str = ""
    ark_video_model: str = ""
    ark_base_url: str = ""

    kling_api_key: str = ""
    vidu_api_key: str = ""

    fish_api_url: str = ""
    fish_api_key: str = ""
    fish_default_voice: str = ""

    soul_flashhead_space: str = ""
    soul_podcast_url: str = ""
    soul_podcast_space: str = ""
    soul_singer_space: str = ""
    soul_api_timeout: int = 300
    soul_hf_token: str = ""
    soul_enabled: bool = False
    soul_midi_editor_url: str = ""

    # 媒体合成后端：real 走真实网关（字幕本地生成 + ffmpeg 合成，有凭据时含 TTS），
    # fake 仅供单元测试隔离（产出 fake:// 不落字节）。默认 real，dev/prod 不造假数据。
    media_backend: str = "real"
    # 媒体字节本地落地目录（真实产物写入此处，供文件服务端点回流）。
    media_storage_dir: str = "var/media"
    # ffmpeg 可执行路径（compose 步真实合成成片）。
    media_ffmpeg_bin: str = "ffmpeg"

    @property
    def sqlalchemy_database_url(self) -> str:
        password = f":{self.mysql_password}" if self.mysql_password else ""
        return (
            f"mysql+pymysql://{self.mysql_user}{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
        )

    @property
    def public_runtime_config(self) -> dict[str, str | int | bool]:
        return {
            "app_name": self.app_name,
            "app_env": self.app_env,
            "app_config_profile": self.app_config_profile,
            "ddd_project_code": self.ddd_project_code,
            "ddd_resource_prefix": self.ddd_resource_prefix,
            "mysql_database": self.mysql_database,
            "mysql_table_prefix": self.mysql_table_prefix,
            "redis_url": self.redis_url,
            "redis_key_prefix": self.redis_key_prefix,
            "milvus_address": self.milvus_address,
            "milvus_collection_prefix": self.milvus_collection_prefix,
            "hermes_agent_enabled": self.hermes_agent_enabled,
            "ddd_workflow_enabled": self.ddd_workflow_enabled,
            "ddd_rag_enabled": self.ddd_rag_enabled,
            "ddd_model_governance_enabled": self.ddd_model_governance_enabled,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
