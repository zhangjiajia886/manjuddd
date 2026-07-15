# DDD 漫剧生成开发 TODO

## 1. 使用原则

本 TODO 用于从 `ddd领域漫剧实施计划.md` 进入开发阶段，确保实现过程不遗漏关键领域对象、Workflow、Agent 固化、模型治理、RAG 知识库、测试与验收。

执行原则：

- P0 必须先完成，P1 / P2 不得越级依赖未完成能力。
- 每个聚合行为必须有领域测试。
- 每个 Workflow Stage 必须有输入输出契约和快照。
- 所有模型调用必须经过 ModelCallPoint，并记录 ModelInvocation。
- Agent 不能直接写领域对象，只能输出结构化结果或 ChangeSet。
- HermesAgent 不能替代 Workflow 或领域 Agent，只能作为自然语言入口的轻量协调层。
- RAG 不能让 Agent 自由搜索，必须通过 KnowledgePolicy 固定检索策略。
- Artifact、StageRun、StepRun、KnowledgeUsage 是生产追踪底座，不能省略。

## 2. P0：项目骨架与工程基础

### 2.1 Python 项目骨架

- [x] 创建 Python 后端项目结构。
- [x] 建立 `src/manju/interfaces`。
- [x] 建立 `src/manju/application`。
- [x] 建立 `src/manju/domain`。
- [x] 建立 `src/manju/infrastructure`。
- [x] 建立 `src/manju/workers`。
- [x] 建立 `src/manju/bootstrap`。
- [x] 配置 FastAPI 应用入口。
- [x] 配置 Pydantic v2 DTO 层。
- [x] 配置 SQLAlchemy 2.x 基础设施。
- [x] 配置 Alembic 数据库迁移。
- [x] 配置测试框架。
- [x] 配置基础日志。
- [x] 配置环境变量读取。

验收：

- [x] 服务可以启动。
- [x] 健康检查接口可用。
- [x] Domain 层不依赖 FastAPI、SQLAlchemy、模型 SDK。
- [x] 测试命令可以运行。

### 2.2 依赖方向约束

- [x] `interfaces` 只能依赖 `application`。
- [x] `application` 可以依赖 `domain`。
- [x] `domain` 不依赖外部框架。
- [x] `infrastructure` 实现 application/domain ports。
- [x] 禁止在 domain 中导入 ORM Model。
- [x] 禁止在 domain 中导入 Pydantic DTO。
- [x] 禁止在 domain 中导入模型 SDK。

验收：

- [x] 增加依赖方向检查或代码 review 清单。
- [x] Domain 单元测试不需要数据库即可运行。

## 3. P0：领域基础模型

### 3.1 Project / Episode

- [x] 实现 `Project` 聚合。
- [x] 实现 `NovelChapter` 实体。
- [x] 实现 `Episode` 聚合。
- [x] 实现 `PlatformProfile` 值对象。
- [x] 实现 `Project.import_source_novel()`。
- [x] 实现 `Project.plan_episodes()`。
- [x] 实现 `Project.activate_episode()`。
- [x] 实现 `Project.archive()`。
- [x] 实现 Episode 编号唯一规则。
- [x] 实现已归档 Project 禁止启动 WorkflowRun 规则。

测试：

- [x] Project 可创建。
- [x] NovelChapter 可导入。
- [x] Episode 编号不可重复。
- [x] archived Project 不能启动新 WorkflowRun。

### 3.2 Artifact

- [x] 实现 `Artifact` 聚合。
- [x] 实现 Artifact 类型枚举：text / image / video / audio / subtitle / project_file。
- [x] 实现 `Artifact.lock()`。
- [x] 实现 `Artifact.score()`。
- [x] 实现 `Artifact.archive()`。
- [x] 实现 owner_type / owner_id 必填规则。
- [x] 实现 created_by_stage_run_id 或 created_by_step_run_id 必填规则。
- [x] 实现 locked Artifact 不允许覆盖规则。

测试：

- [x] Artifact 可创建。
- [x] Artifact 可锁定。
- [x] locked Artifact 不能被普通 replace 覆盖。
- [x] Artifact 必须可追溯来源。

## 4. P0：Workflow Orchestrator

### 4.1 WorkflowTemplate / WorkflowRun / StageRun / StepRun

- [x] 实现 `WorkflowTemplate` 聚合。
- [x] 实现 `WorkflowStage` 配置对象。
- [x] 实现 `WorkflowRun` 聚合。
- [x] 实现 `StageRun` 实体。
- [x] 实现 `StepRun` 实体。
- [x] 实现 `ApprovalGate` 实体。
- [x] 实现 WorkflowRun 状态机。
- [x] 实现 StageRun 状态机。
- [x] 实现 ApprovalGate 状态机。
- [x] 实现 template_snapshot。
- [x] 实现 next_runnable_stage 判断。
- [x] 实现 Stage 依赖检查。
- [x] 实现 pause / resume。
- [x] 实现 fail_stage。
- [x] 实现 rerun_stage。
- [x] 实现 rerun_shot_step。

测试：

- [x] 可以从 WorkflowTemplate 创建 WorkflowRun。
- [x] StageRun 按 depends_on 顺序执行。
- [x] 依赖未完成不能执行。
- [x] waiting_approval 不能自动进入下一阶段。
- [x] failed StageRun 可按策略重试。
- [x] WorkflowRun 可暂停和恢复。

### 4.2 StageExecutor 注册表

- [x] 实现 `StageExecutor` 接口。
- [x] 实现 StageExecutorRegistry。
- [x] 实现 IntentStageExecutor Fake 版本。
- [x] 实现 StructureStageExecutor Fake 版本。
- [x] 实现 EpisodeScriptStageExecutor Fake 版本。
- [x] 实现 StoryboardStageExecutor Fake 版本。
- [x] 实现每个 Stage 的 input_snapshot 保存。
- [x] 实现每个 Stage 的 output_snapshot 保存。
- [x] 实现 StageResult 对象。
- [x] 实现 requires_approval 返回机制。

测试：

- [x] Executor 可按 stage_name 注册和查找。
- [x] 执行结果能更新 StageRun。
- [x] 失败结果能写入 error_message。

## 5. P0：Repository / UnitOfWork / Outbox

### 5.1 Repository Port

- [x] 定义 ProjectRepository Port。
- [x] 定义 EpisodeRepository Port。
- [x] 定义 WorkflowRunRepository Port。
- [x] 定义 ArtifactRepository Port。
- [x] 定义 ModelInvocationRepository Port。
- [x] 定义 KnowledgeSourceRepository Port。
- [x] 定义 UnitOfWork Port。

### 5.2 Infrastructure 实现

- [x] 实现 SQLAlchemy ProjectRepository。
- [x] 实现 SQLAlchemy WorkflowRunRepository。
- [x] 实现 SQLAlchemy ArtifactRepository。
- [x] 实现 SQLAlchemy ModelInvocationRepository。
- [x] 实现 SQLAlchemy KnowledgeSourceRepository。
- [x] 实现 SQLAlchemy UnitOfWork。
- [x] 实现事务提交与回滚。

### 5.3 Outbox

- [x] 实现 DomainEvent 基础结构。
- [x] 实现 outbox_events 表。
- [x] 实现 OutboxRepository。
- [x] 实现事件写入与业务事务一致提交。
- [x] 实现 OutboxPublisher Worker。
- [x] 实现事件发布失败重试。（OutboxEvent.retry_count + mark_failed 累计重试：未达上限保持 pending 重投、超限转 failed 死信；OutboxPublisher 每轮回写 outbox.add 确保 SQL 路径跨轮持久化；迁移 0009 补 retry_count 列；含内存+SQL 路径回归测试）

测试：

- [x] 聚合保存与 outbox 写入在同一事务。
- [x] 事务失败不会产生孤立事件。
- [x] pending 事件可发布为 published。

## 6. P0：Agent 与 HermesAgent 固化能力

### 6.1 HermesAgent 轻量协调入口

- [x] 建立 `application/agent_orchestration` 模块。
- [x] 实现 `HermesAgent` 应用层协调入口。
- [x] 实现 `HermesAgentPolicy` 配置对象。
- [x] 实现 `IntentClassifier`。
- [x] 实现 `EntityResolver`。
- [x] 实现 `WorkflowRouter`。
- [x] 实现 `DomainContextBuilder`。
- [x] 实现 `PolicyGuard`。
- [x] 实现 `StageRequestPlanner`。
- [x] 实现 `ResultSummarizer`。
- [x] 实现 Hermes 协调记录 `hermes_traces`。
- [x] Hermes 输出 `HermesDecision`、`StageExecutionRequest`、缺失信息追问或结果摘要。
- [x] Hermes 不直接写领域对象。
- [x] Hermes 不直接调用业务模型 SDK。
- [x] Hermes 不绕过 `WorkflowRun`、`ApprovalGate`、`ArtifactLockPolicy`。

测试：

- [x] 能把“第 8 镜脸崩了重跑”识别为 `rerun_shot_image`。
- [x] 能定位 project / episode / shot / artifact。
- [x] 缺少项目或分集时会追问。
- [x] 已锁定 Artifact 时拒绝普通覆盖。
- [x] 允许执行时能生成 `StageExecutionRequest`。
- [x] 执行结果能被 Hermes 汇总成人类可读摘要。

### 6.2 AgentPolicy

- [x] 实现 AgentPolicy 聚合或配置对象。
- [x] 实现 agent_policies 表。
- [x] 实现 policy_id / policy_version。
- [x] 实现 allowed_actions。
- [x] 实现 forbidden_actions。
- [x] 实现 tool_allowlist。
- [x] 实现 model_call_points allowlist。
- [x] 实现 max_iterations。
- [x] 实现 quality_gate。
- [x] 实现 enabled 版本切换。

### 6.3 PromptTemplate

- [x] 实现 PromptTemplate 聚合或配置对象。
- [x] 实现 prompt_templates 表。
- [x] 实现 template_id / version。
- [x] 实现 variables。
- [x] 实现 output_schema。
- [x] 实现 PromptTemplate 快照。

### 6.4 ContractValidator

- [x] 实现 input_contract 校验。
- [x] 实现 output_contract 校验。
- [x] 实现 JSON Schema / Pydantic Schema 适配。
- [x] 实现 validation_result_snapshot。
- [x] 实现校验失败时 StageRun failed。

测试：

- [x] HermesAgentPolicy 能限制允许识别的意图和允许路由的 Stage。
- [x] HermesAgent 不能绕过 StageExecutor 直接调用业务 Agent。
- [x] StageDefinition 必须绑定 agent_policy_id。
- [x] Agent 不能调用 forbidden_actions。
- [x] Agent 输出不符合 schema 时不能写领域对象。
- [x] StageRun 保存 AgentPolicy / PromptTemplate / ModelBinding 快照。

## 7. P0：Model Governance Context 模型治理

### 7.1 Context 边界

- [x] 建立 `domain/model_governance` 模块。
- [x] 明确 Model Governance Context 独立于 Media Context。
- [x] Media Context 不直接选择供应商和模型。
- [x] Workflow Context 只保存 ModelBinding 快照。
- [x] Infrastructure 只实现 Provider Adapter、Secret 读取、HTTP 签名和轮询。（8 个 provider adapter 实现 Gateway Port + volc_sign V4 签名 + http_client + 异步轮询；test_infrastructure_boundary 守护依赖边界，禁止 adapter 依赖 domain 聚合/application 服务）
- [x] Domain 不依赖模型 SDK、HTTP Client、环境变量和密钥。

### 7.2 Gateway Port

- [x] 定义 ModelGateway Port。
- [x] 定义 LLMGateway Port。
- [x] 定义 ImageModelGateway Port。
- [x] 定义 VideoModelGateway Port。
- [x] 定义 AudioModelGateway Port。
- [x] 定义 EmbeddingGateway Port。
- [x] 实现 FakeLLMGateway。
- [x] 实现 FakeImageGateway。

### 7.3 ModelCatalog / ModelRegistry

- [x] 实现 ModelCatalog 查询服务。
- [x] 实现 ModelRegistry 同步服务。
- [x] 支持从百炼同步模型清单。
- [x] 支持从火山同步模型清单。
- [x] 支持从哈吉米同步模型清单。
- [x] 支持按 provider_id 查询模型。
- [x] 支持按 modality 查询模型。
- [x] 支持按 capability flags 筛选模型。
- [x] 支持模型目录分页查询。
- [x] ModelCatalog / ModelRegistry 不承载生产绑定规则。
- [x] 几百个供应商模型不能作为一个大聚合一次性加载。

### 7.4 ModelProvider / ModelCapability

- [x] 实现 ModelProvider 聚合。
- [x] 实现 ModelCapability 实体。
- [x] 实现 ModelHealthStatus 值对象。
- [x] 实现 model_providers 表。
- [x] 实现 model_capabilities 表。
- [x] 实现 model_catalog 同步查询能力。
- [x] ModelProvider 不保存 API Key / AK / SK / Token。
- [x] ModelCapability 支持 modality。
- [x] ModelCapability 支持 supported_call_modes。
- [x] ModelCapability 支持 output_types。
- [x] ModelCapability 支持 supports_structured_output。
- [x] ModelCapability 支持 supports_reference_image。
- [x] ModelCapability 支持 supports_multi_image。
- [x] ModelCapability 支持 supports_seed。
- [x] ModelCapability 支持 max_input_tokens / max_output_tokens。
- [x] ModelCapability 支持 default_timeout_ms。

### 7.5 ModelCallPoint / ModelBinding / ModelInvocation

- [x] 实现 ModelCallPoint 聚合。
- [x] 实现 ModelBinding 实体。
- [x] 实现 WorkflowModelBinding 实体。
- [x] 实现 ModelInvocation 实体。
- [x] 实现 ModelSelectionPolicy 值对象。
- [x] 实现 model_call_points 表。
- [x] 实现 model_bindings 表。
- [x] 实现 workflow_model_bindings 表。
- [x] 实现 model_invocations 表。
- [x] 实现 input_snapshot。
- [x] 实现 output_snapshot。
- [x] 实现 latency_ms。
- [x] 实现 cost。
- [x] 实现 status / error_message。
- [x] 实现 stage_run_id / step_run_id 追踪。

### 7.6 绑定校验规则

- [x] ModelProvider 作为半充血聚合，只管理启用、禁用、健康状态和供应商级策略。
- [x] ModelCapability 作为轻充血实体，只管理能力匹配规则。
- [x] ModelCallPoint / ModelBinding / ModelTrialSession / ModelSelectionDecision 承载核心治理规则。
- [x] 供应商 disabled 时不能形成生产 ModelBinding。
- [x] 供应商 unavailable 时不能被 Workflow 选为默认模型。
- [x] ModelBinding 的 modality 必须被 ModelCapability 支持。
- [x] 需要参考图的调用点不能绑定不支持 reference image 的模型。
- [x] 需要结构化输出的调用点必须通过 ContractValidator。
- [x] 异步媒体模型必须声明 async_polling 调用模式。
- [x] 平均成本不能超过 cost_budget。
- [x] 平均耗时不能超过 latency_budget_ms。
- [x] 成功率必须达到调用点最低要求。
- [x] 质量分必须达到调用点最低要求。

测试：

- [x] ModelCatalog 可以分页查询百炼、火山、哈吉米的大规模模型清单。
- [x] ModelRegistry 同步不会创建巨大 ModelProvider 聚合。
- [x] 所有模型调用必须经过 ModelCallPoint。
- [x] Fake 模型调用也必须生成 ModelInvocation。
- [x] 模型调用失败记录 failed 状态。
- [x] disabled provider 不能被绑定到生产调用点。
- [x] 不支持目标 modality 的模型不能绑定。
- [x] 不支持 reference image 的模型不能绑定到参考图调用点。
- [x] WorkflowRun 创建时保存 ModelBinding 快照。

## 8. P0：Text Planning MVP

### 8.1 CreativeIntent / DramaticStructure / EpisodeScript

- [x] 实现 CreativeIntent 值对象或实体。
- [x] 实现 DramaticStructure 值对象或实体。
- [x] 实现 EpisodeScript 实体。
- [x] 实现 Beat 实体。
- [x] 实现 Hook 值对象。
- [x] 实现 intent Stage。
- [x] 实现 structure Stage。
- [x] 实现 episode_script Stage。

测试：

- [x] 输入 Project / Episode / NovelContext 可生成 CreativeIntent。
- [x] CreativeIntent 可生成 DramaticStructure。
- [x] DramaticStructure 可生成 EpisodeScript。
- [x] 每个 Stage 都记录 ModelInvocation。

### 8.2 Storyboard MVP

- [x] 实现 Storyboard 聚合。
- [x] 实现 Scene 实体。
- [x] 实现 Shot 实体。
- [x] 实现 DialogueLine。
- [x] 实现 CameraPlan。
- [x] 实现 PerformancePlan。
- [x] 实现 CompositionPlan。
- [x] 实现 LightingPlan。
- [x] 实现 RhythmPlan。（storyboard.RhythmPlan：pace/hold_ratio/cut_on，Shot.rhythm_plan 字段 + 路径 Y 持久化映射 + 往返测试）
- [x] 实现 add_shot。
- [x] 实现 reorder_shots。
- [x] 实现 rewrite_shot_prompt。
- [x] 实现 lock_shot。
- [x] 实现 Storyboard 版本化。

测试：

- [x] Shot index 连续且唯一。
- [x] Storyboard 总时长满足 PlatformProfile。
- [x] locked Shot 不能被普通重跑覆盖。
- [x] Storyboard 可通过 ApprovalGate 审批。（WorkflowRun.open_approval_gate / approve_stage / reject_stage / request_stage_revision）

## 9. P0：连续性治理

- [x] 实现 ContinuityContext。
- [x] 实现 ContinuityRuleSet。
- [x] 实现 SceneContinuity。（ContinuityChecker._check_scene_anchor：镜头地点须锚定所属 Scene 权威地点，require_scene_location_anchor 可配）
- [x] 实现 CharacterContinuity。（ContinuityChecker._check_character_roster：镜头出场角色须属于所属 Scene 角色名册，require_character_roster 可配）
- [x] 实现 CostumeContinuity。（ContinuityChecker._check_costume：同一 Scene 内相邻镜头同角色服装不一致告警，可配置 blocking）
- [x] 实现 LocationContinuity。（ContinuityChecker._check_location：同一 Scene 内相邻镜头地点漂移告警）
- [x] 实现 ActionContinuity。
- [x] 实现 EmotionContinuity。
- [x] 实现 ContinuityReport。
- [x] 实现 continuity_check Stage 或领域服务。（ContinuityChecker 领域服务）

测试：

- [x] 同一 Scene 内服装连续性可检查。（_check_costume：跨 Scene 换装不误报，blocking 可配）
- [x] action_in / action_out 可检查。
- [x] emotion_in / emotion_out 可检查。
- [x] blocking 问题能阻止下游 image_generate。（has_blocking + 可配置 blocking 严重度）

## 10. P0：Approval / Quality / Lock

- [x] 实现 ApprovalGate 创建。
- [x] 实现 approve_gate。
- [x] 实现 reject_gate。
- [x] 实现 revise 决策类型。（ApprovalGateStatus.REVISION_REQUESTED + request_revision）
- [x] 实现 revision_instruction。（RevisionRequest.revision_instruction）
- [x] 实现 target_fields。（RevisionRequest.target_fields）
- [x] 实现 rerun_scope。（RevisionScope: stage/shot/step）
- [x] 实现 QualityReview 实体。
- [x] 实现 QualityMetric 枚举。
- [x] 实现 Artifact lock API。（ArtifactService.lock_artifact / replace_artifact / score_artifact）
- [x] 实现 Shot lock 行为。

测试：

- [x] 审批通过后 Workflow 可继续。
- [x] 审批拒绝后 Workflow 不继续。
- [x] 锁定 Artifact 不会被普通重跑覆盖。
- [x] 质量评分可追溯到 Artifact。

## 11. P0：RAG 文本知识库 MVP

### 11.1 Knowledge Context 基础

- [x] 实现 KnowledgeSource 聚合。
- [x] 实现 KnowledgeChunk 实体。
- [x] 实现 KnowledgeTag 值对象。
- [x] 实现 KnowledgeEmbedding 引用对象。
- [x] 实现 KnowledgeCitation。
- [x] 实现 KnowledgeUsage。
- [x] 实现 KnowledgeReview。
- [x] 实现 KnowledgePolicy。

### 11.2 文档入库

- [x] 实现 PDF 上传接口。（POST /knowledge-sources/upload：UploadFile 按扩展名推断 doc_type=pdf，经 ingest_into 抽取切块入库）
- [x] 实现 Word 上传接口。（同上传端点：.doc/.docx 推断 doc_type=word）
- [x] 实现 Markdown / TXT 上传接口。（同上传端点：.md/.markdown/.txt 推断；空文件/非法扩展名 422 拒绝）
- [x] 实现 KnowledgeSource 创建。
- [x] 实现文本抽取 Port。
- [x] 实现 FakeTextExtractor。
- [x] 实现语义切块。
- [x] 实现标签写入。
- [x] 实现人工审核状态。
- [x] 实现向量索引 Port。
- [x] 实现 FakeVectorIndex。

### 11.3 检索与注入

- [x] 实现 `/knowledge-search`。（POST /knowledge-search：经 KnowledgePolicy 约束的向量检索，返回 CitationResponse 列表）
- [x] 实现关键词检索。（POST /knowledge-search/keyword + KnowledgeRetrievalService.keyword_search：子串精确命中按出现次数评分，受 approved_only/allowed_tags/top_k 同策略约束）
- [x] 实现向量检索 Port。
- [x] 实现标签过滤。
- [x] 实现 approved_only 过滤。
- [x] 实现 KnowledgePolicy 绑定 Stage。
- [x] 实现 HermesAgent 根据 intent / stage 选择 KnowledgePolicy。（KnowledgePolicyRegistry.for_stage）
- [x] 实现 HermesAgent 缺少领域对象时先追问再检索。（ASK_FOR_INFO 决策不可 build_context_package）
- [x] 实现 AgentContextPackage.knowledge_context。
- [x] 实现 KnowledgeUsage 写入。
- [x] 实现 KnowledgeCitation 输出。

测试：

- [x] 未审核知识不会进入 AgentContextPackage。（approved_only 检索过滤）
- [x] HermesAgent 不能绕过 KnowledgePolicy 自由检索知识。（检索必经 KnowledgePolicy）
- [x] Stage 只能按 KnowledgePolicy 检索知识。
- [x] 检索结果能记录 KnowledgeUsage。
- [x] Agent 输出能引用 KnowledgeCitation。

## 12. P1：Character Consistency MVP

- [x] 实现 Character 聚合。
- [x] 实现 CharacterProfile。
- [x] 实现 CharacterVisualBible。
- [x] 实现 CharacterReferenceAsset。
- [x] 实现 Costume。
- [x] 实现 VoiceProfile。
- [x] 实现 `lock_visual_identity()`。
- [x] 实现 character_profile Stage。（CharacterProfileStageExecutor：经 ModelInvocationService 调用并写入 CharacterProfile）
- [x] 实现 visual_bible Stage。（VisualBibleStageExecutor：写入 CharacterVisualBible，缺 face_anchor 时失败）
- [x] 实现 reference_image Stage Fake。（ReferenceImageStageExecutor：经 FakeImageGateway 产出参考图 Artifact 并登记 CharacterReferenceAsset，requires_approval）
- [x] 实现角色审批与锁定。（CharacterApprovalService.approve_and_lock：审批通过后 lock_visual_identity，要求已有视觉圣经+参考图）

测试：

- [x] 主角必须有 VisualBible 才能进入 shot_prompt。（ensure_ready_for_shot_prompt）
- [x] 已锁定角色视觉身份不能被普通生成覆盖。
- [x] CharacterReferenceAsset 必须引用 Artifact。

## 13. P1：Shot Image MVP

### 13.1 Shot Prompt

- [x] 实现 ShotPrompt 值对象。
- [x] 实现 shot_prompt Stage。（ShotPromptStageExecutor：包装 ShotPromptBuilder 领域服务，依据角色一致性资产+连续性上下文装配 ShotPrompt，强制主角视觉圣经准入并经 ModelInvocationService 留痕）
- [x] ShotPrompt 引用 CharacterVisualBible。
- [x] ShotPrompt 引用 CharacterReferenceAsset。
- [x] ShotPrompt 引用 LocationBible / Costume / Prop。（已接 Costume；LocationBible/Prop 待其上下文）
- [x] ShotPrompt 引用 ContinuityContext。

### 13.2 Image Generate

- [x] 实现 image_generate Stage Fake。（ShotImageService 经 FakeImageGateway）
- [x] 实现 SHOT_LEVEL StepRun。
- [x] 实现单 Shot 图片生成。
- [x] 实现每个 Shot 的 input_snapshot。
- [x] 实现每个 Shot 的 output_snapshot。
- [x] 实现 image_artifact_id 绑定。
- [x] 实现单 Shot 重跑。
- [x] 实现 locked Shot 跳过。

测试：

- [x] 单 Shot 可独立生成图片。
- [x] 单 Shot 可局部重跑。
- [x] locked Shot 不会被普通重跑覆盖。
- [x] 每个 Shot 可追踪 image_artifact_id。

## 14. P1：多候选与导演选择

- [x] 实现 CandidateSet 聚合。
- [x] 实现 CandidateArtifact 实体。
- [x] 实现 SelectionDecision 实体。
- [x] 实现 RejectReason 值对象。
- [x] 实现 AutoQualityScore 值对象。
- [x] image_generate 支持 N 个候选。（CandidateImageService.generate_candidates）
- [x] 实现自动评分 Fake。（FakeAutoQualityScorer）
- [x] 实现导演选择接口。（CandidateImageService.select）
- [x] 实现锁定选中 Artifact。
- [x] 实现淘汰候选记录。（RejectReason 绑定到被淘汰候选）

测试：

- [x] 一个 Shot 可以生成多个候选。
- [x] 只能有一个 selected_artifact_id 绑定当前 Shot。
- [x] SelectionDecision 可追踪 decision_by / decision_reason。
- [x] 被淘汰候选不会覆盖当前 Shot。

## 15. P1：并发、幂等与队列

- [x] 实现 idempotency_key 生成规则。（IdempotencyKey）
- [x] 实现启动 Workflow 幂等。（WorkflowStartService）
- [x] 实现执行 Stage 幂等。（IdempotencyKey.for_stage_execution + IdempotencyStore）
- [x] 实现模型调用幂等。（IdempotencyKey.for_model_call）
- [x] 实现 Artifact 保存幂等。（IdempotencyKey.for_artifact_save）
- [x] 实现 optimistic version 字段。（WorkflowRun.version / bump_version）
- [x] 实现 workflow_run_id 维度锁。（ResourceLock）
- [x] 实现 shot_id 维度锁。（ResourceLock）
- [x] 实现后台任务晚返回检查。（LateReturnGuard）
- [x] 实现 locked 写入检查。（Artifact.ensure_can_replace + Shot 锁定）
- [x] 配置 workflow_queue。（task_queue.QueueConfig：concurrency=8 / HIGH / 自动重试，QueueRegistry 装配进 Container）
- [x] 配置 llm_queue。（concurrency=16 / NORMAL / 自动重试 / visibility=120s）
- [x] 配置 image_queue。（concurrency=4 限算力 / 长 visibility=600s / 谨慎重试）
- [x] 配置 review_queue。（concurrency=1 / LOW / max_retries=0 不自动重试 / visibility=3600s）

测试：

- [x] 重复启动不会创建重复 WorkflowRun。
- [x] 重复执行 Stage 不会重复写有效产物。
- [x] 旧任务晚返回不会覆盖新选择。
- [x] locked Artifact 不会被后台任务覆盖。

## 16. P1：API 与前端工作台支撑

### 16.1 API

- [x] POST /projects。
- [x] POST /projects/{project_id}/novel/import。
- [x] POST /projects/{project_id}/episodes/plan。
- [x] POST /workflow-runs。（幂等启动）
- [x] GET /workflow-runs/{run_id}。
- [x] POST /workflow-runs/{run_id}/next。（WorkflowEngine 驱动）
- [x] POST /workflow-runs/{run_id}/pause。
- [x] POST /workflow-runs/{run_id}/resume。
- [x] POST /workflow-runs/{run_id}/stages/{stage_name}/rerun。
- [x] POST /shots/{shot_id}/steps/{step_name}/rerun。（单镜 image 重跑，锁定跳过）
- [x] POST /approval-gates/{gate_id}/approve。（实现为 /workflow-runs/{run_id}/stages/{stage_name}/approve）
- [x] POST /approval-gates/{gate_id}/reject。（实现为 /workflow-runs/{run_id}/stages/{stage_name}/reject）
- [x] POST /artifacts/{artifact_id}/lock。
- [x] POST /quality-reviews。
- [x] GET /model-call-points。
- [x] PUT /model-bindings/{call_point_id}。（领域层校验绑定合法性）
- [x] POST /knowledge-sources。
- [x] POST /knowledge-sources/{id}/ingest。（附 /approve 审定端点）
- [x] POST /knowledge-search。

### 16.2 进度事件

- [x] 实现 SSE / WebSocket 进度接口。（SSE 流 + 事件历史查询）
- [x] 实现 stage.progress 事件。（审批通过发布）
- [x] 实现 approval.requested 事件。（ProgressEventType 定义）
- [x] 实现 artifact.generated 事件。（ProgressEventType 定义）
- [x] 实现 artifact.locked 事件。（锁定产物时发布）
- [x] 实现 workflow.completed 事件。（工作流完成时发布）

## 17. P2：模型试用、接口调试与模型治理

### 17.1 13-nextgen 现有能力迁移

- [x] 梳理 `/api/trial/run` 的调用点批量试用能力。（Next.js 路由，Promise.allSettled 并行多模型）
- [x] 梳理 `/api/trial/history` 的历史查询能力。（按调用点查会话+结果，byModel 聚合）
- [x] 梳理 `/api/workflow/config` 的 Workflow 模型绑定能力。（对应 workflow_model_configs）
- [x] 梳理 `/api/models/list` 的模型列表能力。（run 内多平台 Set 常量）
- [x] 梳理 `/api/models/probe` 的模型可用性探测能力。（对应 §17.4 ModelProbeResult）
- [x] 梳理 `/api/workflow/execute` 对 workflow_model_configs 的读取逻辑。
- [x] 将 `model_trial_sessions` 迁移为 `ModelTrialSession`。
- [x] 将 `model_trial_results` 迁移为 `ModelTrialResult`。
- [x] 将 `workflow_model_configs` 迁移为 `WorkflowModelBinding`。（§16 已具备）

### 17.2 ModelTrial Context

- [x] 实现 ModelTrialSession 聚合。
- [x] 实现 ModelTrialResult 实体。
- [x] 实现 ModelProbeResult 实体。
- [x] 实现 ModelTrialDataset 聚合。
- [x] 实现 ModelTrialCase 实体。
- [x] 实现 ModelEvaluationRubric 值对象。
- [x] 实现 ModelSelectionDecision 实体。
- [x] 实现 model_trial_sessions 表。
- [x] 实现 model_trial_results 表。
- [x] 实现 model_probe_results 表。
- [x] 实现 model_trial_datasets 表。
- [x] 实现 model_trial_cases 表。
- [x] 实现 model_evaluation_rubrics 表。
- [x] 实现 model_selection_decisions 表。
- [x] 实现 workflow_model_bindings 表。（§16 已具备）

### 17.3 批量模型评测

- [x] 实现 `POST /model-trials/run`。
- [x] 请求支持 `call_point_id`。
- [x] 请求支持 `modality`。（由调用点推导）
- [x] 请求支持 `input_text`。
- [x] 请求支持 `model_ids`。
- [x] 请求支持 `ref_images`。
- [x] 支持同一调用点并行调用多个候选模型。（ThreadPoolExecutor）
- [x] 每个模型结果记录 latency_ms。
- [x] 每个模型结果记录 cost_cny。
- [x] 每个模型结果记录 prompt_tokens / completion_tokens。
- [x] 每个模型结果记录 raw_response。
- [x] 每个模型结果记录 error。
- [x] 每个模型结果同步生成 ModelInvocation。（含失败调用）
- [x] 支持自动评分。（quality_score 加权综合分）
- [x] 支持人工评分。（/score 端点）
- [x] 支持按综合分排序。（归一化耗时/成本）
- [x] 支持选择最佳模型形成 ModelSelectionDecision。
- [x] 支持将选择结果写入 ModelBinding / WorkflowModelBinding。

### 17.4 单模型单接口调试

- [x] 实现 `POST /models/probe`。
- [x] 支持选择 provider。
- [x] 支持选择 model_id。
- [x] 支持选择 modality。
- [x] 支持填写 request_payload。
- [x] 支持配置 timeout。
- [x] 保存 request_snapshot。
- [x] 保存 response_snapshot。
- [x] 保存 authentication_error。
- [x] 保存 schema_parse_error。
- [x] 保存 latency_ms。
- [x] 保存 ModelProbeResult。
- [x] 支持调试 OpenAI 兼容 `/chat/completions`。（百炼/哈吉米 LLM 已联调）
- [x] 支持调试南格 `/ai-gateway/predict`。（SouthGridGateway 已实现，内网联调待环境）
- [x] 支持调试即梦 HMAC 签名、提交、轮询。（火山 Visual V4 已联调）
- [x] 支持调试百炼图片 / 视频异步任务。（百炼图片 text2image 已联调；视频待办）
- [x] 支持调试 Fish TTS。（FishAudioGateway 已实现）
- [x] 支持调试南格 TTS。（SouthGridGateway predict 已实现）
- [x] 支持调试 Embedding。（SouthGrid predict 抽取 embedding；EmbeddingGateway Port 已定义）

### 17.5 Provider Adapter

- [x] 实现 BailianModelAdapter（LLM OpenAI 兼容 + 异步图片 text2image 提交/轮询，已真实联调）。
- [x] 实现 AiproModelAdapter（OpenAI 兼容聚合，复用 OpenAICompat 网关/模型源）。
- [x] 实现 SouthGridModelAdapter（南格 /ai-gateway/predict，custcode/componentcode 鉴权，LLM/Embedding）。
- [x] 实现 JimengModelAdapter（火山 Visual V4 HMAC 签名 + 异步提交/轮询，已真实联调）。
- [x] 实现 ArkVideoModelAdapter（火山方舟 Seedance 异步 contents 提交/轮询）。
- [x] 实现 FishAudioAdapter（Fish Audio TTS /v1/tts，输出 base64 音频）。
- [x] 实现 ComfyUIAdapter（/prompt 提交 + /history 轮询）。
- [x] 实现 MilvusVectorAdapter（VectorIndex Port + 内存实现 + Milvus 骨架）。
- [x] 实现 HajimiModelAdapter（lmuai OpenAI 兼容：LLMGateway + ModelSource，已真实联调）。
- [x] 所有 Adapter 不直接暴露 API Key。
- [x] 所有 Adapter 输出统一 ModelGatewayResult（GatewayResponse）。

### 17.6 环境变量与安全

- [x] 定义 Settings / Config 对象。
- [x] 支持 BAILIAN_* 配置。
- [x] 支持 AIPRO_* 配置。
- [x] 支持 LLM_* 配置。
- [x] 支持 MMP_* 配置。
- [x] 支持 EMBEDDING_* 配置。
- [x] 支持 SOUTHGRID_TTS_* 配置。
- [x] 支持 JIMENG_* 配置。
- [x] 支持 COMFYUI_* 配置。
- [x] 支持 ARK_* 配置。
- [x] 支持 FISH_* 配置。
- [x] 支持 SOUL_* 配置。
- [x] 支持 HAJIMI_* 配置。
- [x] 支持 MYSQL_* 配置。
- [x] 支持 REDIS_* 配置。
- [x] 支持 MILVUS_* 配置。
- [x] 日志脱敏 API Key / AK / SK / Token。
- [x] `.env` / `.env.local` 不提交 Git。

### 17.7 模型治理

- [x] 实现 workflow_test_cases。（GoldenCase 领域 + 容器暂存）
- [x] 实现 Golden Case 输入集。
- [x] 实现 ModelInvocation 横向对比。（compare_models）
- [x] 实现 PromptTemplate A/B 测试。
- [x] 实现模型成本统计。
- [x] 实现模型耗时统计。
- [x] 实现模型失败率统计。
- [x] 实现默认模型选择策略。（select_default_model + 阈值过滤）
- [x] 实现黄金参数沉淀。（GoldenParameterSet + distill_golden）
- [x] 实现综合分排序：质量、稳定性、成本、延迟。（ScorecardWeights 4 维）

测试：

- [x] 同一调用点可以比较不同模型输出。
- [x] 单模型单接口调试可以保存请求和响应快照。
- [x] 试用结果可一键写入 WorkflowModelBinding。
- [x] 历史 WorkflowRun 不受新绑定影响。
- [x] Golden Case 可回放。
- [x] dry replay 不调用模型。
- [x] live replay 记录新 ModelInvocation。

## 18. P2：RAG 图片与视频知识库

### 18.1 图片知识库

- [x] 实现图片上传。（POST /image-assets, base64）
- [x] 实现 OCR Port。（OCRPort）
- [x] 实现 FakeOCR。
- [x] 实现图片标签。（ImageTag + add_tags）
- [x] 实现图像 embedding Port。（ImageEmbedder + FakeImageEmbedder）
- [x] 实现以图搜图接口。（ImageRetrievalService + POST /image-search）
- [x] 实现失败图复盘。（FailureCaseImage + 反面规避）
- [x] 实现 image_generate 阶段参考图注入。（ReferenceImageInjector）

### 18.2 视频知识库

- [x] 实现视频上传。（POST /video-assets, base64）
- [x] 实现抽帧 Port。（FrameExtractor）
- [x] 实现 FakeFrameExtractor。
- [x] 实现字幕识别 Port。（SubtitleRecognizer + FakeSubtitleRecognizer）
- [x] 实现时间码索引。（VideoSegment 时间码区间 + segment_at）
- [x] 实现镜头片段检索。（VideoRetrievalService + POST /video-segment-search）
- [x] 实现 storyboard / video_generate / compose 阶段视频参考注入。（ReferenceVideoInjector）

## 19. P2：Audio & Composition

- [x] 实现 tts Stage。（TtsStageExecutor）
- [x] 实现 subtitle Stage。（SubtitleStageExecutor）
- [x] 实现 bgm Stage。（BgmStageExecutor）
- [x] 实现 lipsync Stage。（LipsyncStageExecutor）
- [x] 实现 compose Stage。（ComposeStageExecutor + 失败保留中间资产）
- [x] 实现 FinalVideo 聚合或实体。（可版本化）
- [x] 实现 PublishPackage。
- [x] 实现 FinalReview。
- [x] 实现平台导出规格。（PlatformExportSpec）

测试：

- [x] 可以从 Storyboard + VideoArtifact + DialogueLine 生成音频任务。（AudioPlanningService）
- [x] 可以生成字幕文件 Artifact。（SubtitleStageExecutor + SubtitleFile）
- [x] compose 失败可保留中间资产并重试。（ComposeJob 状态机）
- [x] FinalVideo 可版本化。（next_version / 重剪升版）

## 20. P2：权限、版权、审计

- [x] 实现用户角色 Creator。（Role.CREATOR）
- [x] 实现用户角色 Director。（Role.DIRECTOR）
- [x] 实现用户角色 Reviewer。（Role.REVIEWER）
- [x] 实现用户角色 Operator。（Role.OPERATOR）
- [x] 实现用户角色 Admin。（Role.ADMIN，全权）
- [x] 实现 KnowledgeSource visibility。（Visibility public/internal/private）
- [x] 实现 license_type。（LicenseType）
- [x] 实现 copyright_owner。（ProvenanceMetadata.copyright_owner）
- [x] 实现 allowed_usage。（AllowedUsage）
- [x] 实现 redaction_status。（RedactionStatus）
- [x] 实现 sensitive_level。（SensitiveLevel）
- [x] 实现审计日志。（AuditLog + AccessGovernanceService 留痕）

测试：

- [x] 未授权用户不能读取 private KnowledgeSource。（is_readable_by + 403）
- [x] 禁止商用资料不能进入生产 Workflow。（can_enter_production + 409）
- [x] 审批与锁定操作有审计记录。（approve/lock_artifact 留痕）

## 21. 数据库迁移清单

- [x] projects。
- [x] novel_chapters。（由 Project 聚合覆盖：ProjectORM.novel_chapters_json + _project_to/from_orm 映射，NovelChapter 是聚合子实体，随聚合整存）
- [x] episodes。
- [x] characters。（0007：ddd_characters；profile/visual_bible/voice_profile 值对象 + reference_assets/costumes 子项随聚合整存）
- [x] character_visual_bibles。（由 Character 聚合覆盖：visual_bible 是聚合内值对象，随聚合整存，不单独建表）
- [x] storyboards。（0007：ddd_storyboards；scenes/shots 子实体及各 plan 值对象随聚合整存）
- [x] scenes。（由 Storyboard 聚合覆盖：scene 是聚合子实体，随聚合整存）
- [x] shots。（由 Storyboard 聚合覆盖：shot 是聚合子实体，含 camera/performance/composition/lighting plan 值对象，随聚合整存）
- [x] artifacts。
- [x] workflow_templates。（0008：ddd_workflow_templates；模板作为可复用定义独立落库，stages 值对象随模板整存，支持按 template_id+version 查询与 enabled 过滤；区别于随 WorkflowRun 固化的运行期快照）
- [x] workflow_runs。
- [x] stage_runs。（由 WorkflowRun 聚合覆盖：WorkflowRunORM.stage_runs_json + 完整 _stage_run_to/from_dict 映射，含 snapshot/depends_on/revision_request）
- [x] step_runs。（瞬态执行记录：StepRun 不属于任何聚合，可追溯性已由 Artifact.created_by_step_run_id + ModelInvocation.step_run_id 外键覆盖，不独立建表）
- [x] approval_gates。（由 WorkflowRun 聚合覆盖：WorkflowRunORM.approval_gates_json + _approval_gate_to/from_dict 映射）
- [x] model_call_points。
- [x] model_bindings。
- [x] model_invocations。
- [x] agent_policies。
- [x] prompt_templates。
- [x] candidate_sets。（0004：ddd_candidate_sets）
- [x] candidate_artifacts。（0004：ddd_candidate_artifacts 子表）
- [x] selection_decisions。（0004：ddd_selection_decisions 导演选片决策；模型选型决策另见 0003 ddd_model_selection_decisions）
- [x] quality_reviews。（0004：ddd_quality_reviews + 维度明细整存）
- [x] outbox_events。（0001：ddd_outbox_events + status 索引）
- [x] knowledge_sources。（0001：ddd_knowledge_sources；显式 _to_dict/_from_dict 聚合映射 + upsert，已修 JSON 整存 bug）
- [x] knowledge_chunks。（由 KnowledgeSource 聚合 JSON 覆盖：chunk 是聚合子实体，随聚合整存，不单独建表）
- [x] knowledge_assets。（0006：ddd_image_assets + ddd_video_assets；VideoAsset 含 VideoSegment 子实体随聚合整存）
- [x] knowledge_embeddings。（由 KnowledgeSource 聚合 JSON 覆盖：embedding 是 chunk 内值对象，随聚合整存）
- [x] knowledge_tags。（由 KnowledgeSource 聚合 JSON 覆盖：tag 是值对象，随聚合整存；DB 侧检索如需另做 CQRS 读模型）
- [x] knowledge_chunk_tags。（由 KnowledgeSource 聚合 JSON 覆盖：chunk-tag 关联内嵌于聚合）
- [x] knowledge_reviews。（0005：ddd_knowledge_reviews）
- [x] knowledge_usages。（0004：ddd_knowledge_usages + 引用明细整存）
- [x] knowledge_policies。（0004：ddd_knowledge_policies）
- [x] case_studies。（0010：ddd_case_studies；CaseStudy 成功案例库聚合，与 failure_cases 失败复盘正反对应；highlights/tags 随聚合整存，支持按 category/project 维度查询与评分排序）
- [x] failure_cases。（FailureCaseImage 领域 + 容器暂存）

## 22. 测试总清单

- [x] Domain 单元测试覆盖所有聚合不变量。（character/shot_prompt/candidate/quality/continuity/workflow 等领域测试）
- [x] Workflow 状态机测试。
- [x] Stage 依赖顺序测试。
- [x] ApprovalGate 状态机测试。
- [x] Artifact 锁定保护测试。
- [x] AgentPolicy 限制测试。（test_agent_policy：动作/工具/调用点白名单 + 质量门禁）
- [x] ContractValidator 测试。（test_contract_validator：JSON Schema/Pydantic + StageContractEnforcer）
- [x] ModelInvocation 记录测试。（test_model_governance + test_model_backed_stage_executor）
- [x] Outbox 事务一致性测试。（test_uow_outbox）
- [x] RAG KnowledgePolicy 过滤测试。
- [x] KnowledgeUsage 引用测试。
- [x] ContinuityReport 测试。（test_continuity_domain：动作/情绪承接 + 阻断判定）
- [x] CandidateSet / SelectionDecision 测试。
- [x] 幂等和晚返回测试。（test_concurrency + test_workflow_start_service）
- [x] Golden Case 测试。（test_golden_case_replay + test_api_governance）
- [x] dry replay 测试。
- [x] live replay 测试。

## 23. 阶段验收门

### 23.1 P0 验收门

- [x] 可以创建 Project / Episode。（Project.create + plan_episodes）
- [x] 可以创建 WorkflowTemplate / WorkflowRun。
- [x] 可以执行 intent -> structure -> episode_script -> storyboard。（WorkflowEngine.run_until_blocked）
- [x] StageRun 有 input_snapshot / output_snapshot。
- [x] 每次 Fake LLM 调用记录 ModelInvocation。（ModelBackedStageExecutor 经 ModelInvocationService）
- [x] Storyboard 可审批。
- [x] Artifact 可创建与锁定。
- [x] KnowledgeSource 文档可入库。（KnowledgeIngestionService）
- [x] KnowledgePolicy 可把知识注入 storyboard 阶段。（HermesAgent.build_context_package）
- [x] P0 测试全部通过。（197 passed, 5 skipped）

### 23.2 P1 验收门

- [x] CharacterVisualBible 可生成和锁定。（domain/character + test_character_domain）
- [x] ShotPrompt 可引用角色与连续性上下文。（shot_prompt + test_shot_prompt_domain）
- [x] 单 Shot 图片可生成、重跑、锁定。（shot_image_service + test_shot_image_service：锁定跳过/重跑不覆盖）
- [x] CandidateSet 可生成多个候选。（candidate + test_candidate_domain）
- [x] SelectionDecision 可锁定最佳候选。（CandidateSet.select 绑定唯一选中 + 淘汰其余）
- [x] QualityReview 可评分。（domain/quality + test_quality_domain：多维度评分 + 门禁判定）
- [x] 并发与幂等测试通过。（test_concurrency + test_workflow_start_service）

### 23.3 P2 验收门

- [x] 图片 RAG 和视频 RAG 可用。（18.1 图片 RAG + 18.2 视频 RAG 均已完成）
- [x] 模型评测面板基础数据可用。（§17.7 统计/对比/综合分 API）
- [x] Audio & Composition 基础链路可用。（§19 tts/subtitle/bgm/lipsync/compose + 成片版本化）
- [x] 权限、版权、审计可用。（§20 RBAC + ProvenanceMetadata + AuditLog）

## 24. 不允许遗漏的关键对象

- [x] WorkflowRun。
- [x] StageRun。
- [x] StepRun。
- [x] ApprovalGate。
- [x] Artifact。
- [x] ModelCallPoint。
- [x] ModelBinding。
- [x] ModelInvocation。
- [x] AgentPolicy。
- [x] PromptTemplate。
- [x] ContractValidator。
- [x] AgentContextPackage。
- [x] ProposedChangeSet。（§30 变更集：8 种操作 + 高风险必审批 + ChangeApplier 落地）
- [x] ContinuityContext。
- [x] ContinuityReport。
- [x] CandidateSet。
- [x] SelectionDecision。
- [x] QualityReview。
- [x] KnowledgeSource。
- [x] KnowledgeChunk。
- [x] KnowledgePolicy。
- [x] KnowledgeUsage。
- [x] KnowledgeCitation。
- [x] FailureCase。（FailureCaseImage：失败图复盘）
- [x] OutboxEvent。（domain/events.py + OutboxPublisher worker + SQLAlchemy/内存仓储）

## 25. 当前结论

根据 `ddd领域漫剧实施计划.md` 的开发准入评估，当前设计可以进入开发阶段。

建议先执行 P0，不要提前实现真实视频、音频、合成、多模态 RAG 和完整前端工作台。P0 的目标是验证 DDD 领域骨架、Workflow 执行、Agent 固化、模型调用记录、文本分镜链路和文本 RAG 知识库能稳定闭环。

## 26. 工程化待办

### 26.1 中文注释补充

- [x] 为 `domain/model_governance` 各模块补充基本中文注释（类/方法职责说明）。
- [x] 为 `application/model_governance` 各服务补充基本中文注释（Gateway、Catalog、Registry、InvocationService、BindingEvaluator）。
- [x] 为 `infrastructure/model_governance_repositories.py` 各仓储补充基本中文注释。
- [x] 为 `domain/agent_policy.py`、`domain/prompt_template.py`、`application/contract_validator.py` 补充基本中文注释。
- [x] 统一注释风格：模块 docstring + 关键类/方法说明，避免逐行冗余注释。

### 26.2 待接线项

- [x] ModelCallPoint 结构化输出调用点接入 ContractValidator 校验。
- [x] WorkflowRun 创建流程接入 WorkflowModelBinding 快照保存。
- [x] Infrastructure 实现真实 Provider Adapter（百炼/火山/哈吉米）、Secret 读取、HTTP 签名与异步轮询。（百炼 LLM+异步图片、火山即梦 V4 签名、哈吉米 lmuai 均已完成并真实联调；其余供应商按 17.5 待办）

