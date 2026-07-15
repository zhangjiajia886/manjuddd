# 14-ddd-manju 领域设计实现方案

## 1. 目标

基于 `13-nextgen-manju` 当前的漫剧生成系统，重构为 Python 后端主导的 DDD 领域架构，核心目标是把“小说/创意 → 剧集 → 分镜 → 图像 → 视频 → 音频 → 成片”的长链路拆成可编排、可回放、可测试、可人工审批、可局部重跑的领域流程。

`HermesAgent` 作为用户与 DDD 漫剧生产系统之间的轻量领域协调入口，负责把自然语言请求转换为受控的 Workflow / Stage 执行请求。它不替代 Workflow、领域 Agent、Model Governance 或 RAG，而是在它们之前完成意图识别、领域对象定位、流程路由、上下文组装、策略检查和结果解释。

重点不是简单迁移技术栈，而是建立稳定的漫剧生产领域模型：

- 以领域对象表达漫剧生产，而不是以接口脚本堆流程。
- 以 Workflow 编排阶段，而不是硬编码线性执行。
- 以 Stage/Task/Artifact 固化中间产物，而不是只保存最终结果。
- 以模型调用点 Model Call Point 管理 LLM、图像、视频、音频模型。
- 以人工审批和锁定机制保证角色、画风、分镜连续性。

## 2. 产品定位与导演视角

`14-ddd-manju` 的定位不是“生成工具”，而是“AI 漫剧生产中台”。系统需要同时服务三个角色：

- 创作者：输入小说、脑洞、角色设定，得到可控的短剧成片。
- AI 漫剧导演：控制节奏、镜头、表演、画面、声音与情绪。
- 技术运营者：配置模型、评测质量、管理失败重试与成本。

导演视角下，漫剧生产不是一次性调用模型，而是连续的创作决策链：

```text
故事判断 -> 戏剧结构 -> 角色调度 -> 镜头设计 -> 画面执行 -> 运动执行 -> 声音表演 -> 剪辑交付
```

在这个链路中，`HermesAgent` 不负责直接创作剧本、分镜、图片或视频，而是负责把导演的自然语言意图翻译成系统可执行的结构化动作：选择项目、分集、镜头、产物，匹配 Workflow / Stage，检查锁定、审批、权限和策略边界，再把任务交给对应的 StageExecutor 与领域 Agent。

DDD 设计必须让这些创作决策成为清晰的领域对象，而不是散落在 prompt 字符串和接口参数中。

## 3. 当前系统抽象

当前 `13-nextgen-manju` 已有 8 阶段工作流：

1. intent：意图识别
2. structure：结构拆解
3. character：角色生成
4. storyboard：分镜编排
5. image：分镜出图
6. video：图生视频
7. audio：配音合成
8. compose：合成导出

已有模板包括：

- 标准抖音短剧：完整 8 阶段，60 秒。
- 极速快手短剧：精简 5 阶段，30 秒。
- B 站精品剧集：增加口型同步、BGM。
- 国漫风格：替换图像模型与风格参数。

DDD 重构后，这些阶段不再只是前端静态配置，而应成为领域中的 WorkflowTemplate、WorkflowStage、StageRun、Artifact 与 ModelBinding。

## 4. 战略设计：限界上下文

### 4.1 IP 与项目上下文 Project Context

负责管理原始 IP、小说、项目、集数计划。

核心对象：

- Project：漫剧项目。
- SourceNovel：原著文本或大纲。
- NovelChapter：章节。
- EpisodePlan：分集规划。
- PlatformProfile：平台目标，如抖音、快手、B站。

职责：

- 管理项目元信息。
- 维护小说章节与摘要。
- 生成或保存分集计划。
- 为创作上下文提供原始素材。

### 4.2 编剧策划上下文 Story Planning Context

负责把 IP 与小说转成适合短视频平台的剧集结构。

核心对象：

- CreativeIntent：创作意图。
- DramaticStructure：三幕/节奏结构。
- EpisodeScript：单集剧本。
- Beat：剧情节拍。
- Hook：开场钩子。

职责：

- 分析题材、冲突、情绪曲线。
- 生成单集三幕结构。
- 约束平台节奏和时长。
- 输出后续分镜所需的剧本文本。

### 4.3 角色与世界观上下文 Character Context

负责角色设定、一致性资产、世界观元素。

核心对象：

- Character：角色。
- CharacterProfile：角色设定。
- CharacterVisualBible：角色视觉圣经。
- CharacterReferenceAsset：角色参考图。
- WorldSetting：世界观。

职责：

- 生成角色文字设定。
- 生成角色视觉 prompt。
- 绑定角色参考图、LoRA、风格 token。
- 保证跨镜头、跨集一致性。

### 4.4 分镜导演上下文 Storyboard Context

负责把剧本变成可拍摄、可生成的镜头计划。

核心对象：

- Storyboard：分镜表。
- Shot：镜头。
- ShotComposition：构图。
- ShotPrompt：镜头生成 prompt。
- CameraPlan：镜头运动。
- DialogueLine：台词。

职责：

- 生成镜头序列。
- 控制时长、景别、情绪、节奏。
- 生成图像/视频模型需要的 prompt。
- 支持单镜头锁定、重写、重跑。

### 4.5 媒体生成上下文 Media Generation Context

负责图像、视频、音频、BGM、口型等媒体任务与产物管理。

核心对象：

- MediaTask：媒体生成任务。
- ImageArtifact：图像产物。
- VideoArtifact：视频产物。
- AudioArtifact：音频产物。

职责：

- 根据分镜、角色参考和模型调用结果创建媒体产物。
- 管理媒体任务状态、重试、取消和人工评分。
- 维护图像、视频、音频、字幕等 Artifact。
- 不直接选择供应商、不直接保存密钥、不直接调用模型 SDK。

### 4.6 模型治理上下文 Model Governance Context

负责模型供应商、模型能力、调用点、绑定、调用事实、试用评测、健康状态和选择决策。

核心对象：

- ModelProvider：模型供应商，半充血聚合根。
- ModelCapability：模型能力，轻充血实体。
- ModelCatalog / ModelRegistry：模型目录，用于同步和查询百炼、火山、哈吉米等大规模模型清单。
- ModelCallPoint：模型调用点。
- ModelBinding：调用点模型绑定。
- WorkflowModelBinding：Workflow 级模型绑定。
- ModelInvocation：模型调用记录。
- ModelProbeResult：单模型单接口探测结果。
- ModelTrialSession：批量模型试用会话。
- ModelTrialResult：试用结果。
- ModelTrialDataset：调用点评测测试集。
- ModelTrialCase：测试样本。
- ModelEvaluationRubric：评分规则。
- ModelSelectionPolicy：模型选择规则。
- ModelSelectionDecision：模型选择决策。
- ModelHealthStatus：模型健康状态。

职责：

- 管理供应商启用状态和健康状态。
- 管理模型能力声明和调用点绑定校验。
- 管理大规模模型目录同步、查询和筛选，但不把几百个模型塞进单个 Provider 聚合。
- 保证所有模型调用经过 ModelCallPoint。
- 保存输入、输出、耗时、成本、错误和来源 StageRun / StepRun。
- 支持单模型单接口 Probe。
- 支持同一调用点批量评测多个模型。
- 根据质量、稳定性、成本、延迟形成模型选择决策。
- 为 WorkflowTemplate / WorkflowRun 提供可快照的模型绑定。
- 保证领域层不依赖具体模型 SDK、HTTP Client、环境变量和密钥。

边界：

- Model Governance Context 采用混合式充血模型：模型目录轻量化、模型治理充血化、模型调用基础设施适配器外置。
- ModelCatalog / ModelRegistry 偏贫血，负责同步和查询几百个模型。
- ModelProvider 半充血，只管供应商启用、禁用、健康状态和供应商级策略。
- ModelCapability 轻充血，只管能力匹配，如模态、参考图、结构化输出、异步模式。
- ModelCallPoint、ModelBinding、WorkflowModelBinding、ModelTrialSession、ModelSelectionDecision 充血，承载生产绑定、评测、选择、预算、质量等业务规则。
- Provider Adapter、HTTP 签名、异步轮询、Secret 读取属于 Infrastructure。
- Media Context 只消费模型调用结果，不直接决定默认模型。
- Workflow Context 只保存模型绑定快照，不直接调用模型 SDK。

### 4.7 工作流编排上下文 Workflow Context

负责阶段定义、依赖、执行实例、审批、断点续跑。

核心对象：

- WorkflowTemplate：工作流模板。
- WorkflowStage：阶段定义。
- WorkflowRun：工作流运行实例。
- StageRun：阶段运行实例。
- StepRun：更细粒度步骤运行。
- ApprovalGate：审批门禁。
- ArtifactDependency：产物依赖。

职责：

- 根据模板创建运行实例。
- 判断阶段依赖是否满足。
- 调度领域服务执行阶段。
- 管理暂停、失败、恢复、局部重跑。
- 管理人工审批。

### 4.8 成片交付上下文 Delivery Context

负责合成、导出、平台适配、成片版本。

核心对象：

- CompositionPlan：合成计划。
- RenderJob：渲染任务。
- FinalVideo：成片。
- PublishPackage：发布包。
- PlatformExportSpec：平台导出规范。

职责：

- 合并视频、音频、字幕、BGM。
- 输出不同比例和码率。
- 管理成片版本。

### 4.9 HermesAgent 协调入口

`HermesAgent` 不单独成为一个限界上下文，也不建议设计成聚合根。它更适合放在应用层的 agent orchestration 模块中，作为自然语言入口到领域动作之间的协调组件。

核心职责：

- 识别用户意图，如新建项目、生成剧本、重跑镜头、审批产物、比较模型。
- 定位领域对象，如 `project_id`、`episode_id`、`shot_id`、`artifact_id`、`workflow_run_id`。
- 根据 `WorkflowTemplate` 和 `WorkflowStage` 路由到正确阶段。
- 组装 `AgentContextPackage`，包含项目、分集、角色、分镜、知识、模型绑定和策略快照。
- 检查 `AgentPolicy`、`KnowledgePolicy`、`ApprovalPolicy`、`ArtifactLockPolicy` 和权限边界。
- 通过 `StageExecutor` 请求执行，不直接写领域对象，不直接调用业务模型 SDK。
- 汇总 `StageRun`、`StepRun`、`Artifact`、`KnowledgeUsage`、`ModelInvocation` 结果并解释给用户。

推荐关系：

```mermaid
flowchart TB
  User[用户 / 导演自然语言] --> Hermes[HermesAgent\n领域协调入口]
  Hermes --> Intent[IntentClassifier\n意图识别]
  Hermes --> Resolver[EntityResolver\n领域对象定位]
  Hermes --> Router[WorkflowRouter\nWorkflow / Stage 路由]
  Hermes --> Builder[DomainContextBuilder\n上下文组装]
  Hermes --> Guard[PolicyGuard\n策略与权限检查]

  Guard --> Executor[StageExecutor]
  Executor --> Agent[Creative / Review / Operator Agent]
  Agent --> Contract[ContractValidator]
  Contract --> DomainService[DomainService]
  DomainService --> Aggregate[Project / Storyboard / Artifact / WorkflowRun]
  Aggregate --> Hermes
  Hermes --> Result[用户可读结果和下一步建议]
```

边界原则：

- `HermesAgent` 可以使用 LLM 做意图识别和结果摘要，但不能绕过 `ModelCallPoint` 执行业务模型调用。
- `HermesAgent` 可以推荐 Workflow / Stage，但不能替代 `WorkflowRun` 状态机。
- `HermesAgent` 可以准备上下文，但不能让 RAG 脱离 `KnowledgePolicy` 自由搜索。
- `HermesAgent` 可以请求局部重跑，但不能覆盖已锁定或已审批的 `Artifact`。
- `HermesAgent` 可以调用领域 Agent，但必须通过 `StageExecutor`、`AgentPolicy` 和 `ContractValidator`。

## 5. Python DDD 分层架构

推荐使用 FastAPI + SQLAlchemy 2.x + Pydantic + Celery/RQ/Arq + PostgreSQL/MySQL + 对象存储。

目录建议：

```text
src/manju/
  interfaces/
    api/
    schemas/
  application/
    agent_orchestration/
      hermes_agent.py
      intent_classifier.py
      entity_resolver.py
      workflow_router.py
      domain_context_builder.py
      policy_guard.py
      result_summarizer.py
    commands/
    queries/
    handlers/
    services/
  domain/
    project/
    story/
    character/
    storyboard/
    media/
    model_governance/
    knowledge/
    workflow/
    delivery/
  infrastructure/
    persistence/
    model_clients/
    storage/
    queue/
    events/
  workers/
  bootstrap/
```

依赖方向：

```text
interfaces -> application -> domain
infrastructure -> application/domain ports
```

Domain 不依赖 FastAPI、数据库、模型 SDK。

## 6. 核心领域模型

### 6.1 Project 聚合

聚合根：Project

字段：

- id
- title
- genre
- synopsis
- target_platform
- total_episodes
- status

实体：

- NovelChapter
- Episode

关键行为：

- import_source_novel()
- plan_episodes()
- activate_episode()

### 6.2 Episode 聚合

聚合根：Episode

字段：

- id
- project_id
- episode_number
- title
- synopsis
- source_chapter_range
- status

关联产物：

- CreativeIntent
- DramaticStructure
- EpisodeScript
- Storyboard
- FinalVideo

关键行为：

- mark_planned()
- attach_storyboard()
- mark_ready_for_render()

### 6.3 Character 聚合

聚合根：Character

字段：

- id
- project_id
- name
- importance
- profile
- visual_bible_id
- consistency_status

值对象：

- CharacterAppearance
- Costume
- VoiceProfile
- ColorPalette

关键行为：

- update_profile()
- bind_reference_asset()
- lock_visual_identity()

### 6.4 Storyboard 聚合

聚合根：Storyboard

字段：

- id
- episode_id
- version
- total_duration_sec
- status

实体：Shot

Shot 字段：

- id
- index
- scene_desc
- shot_size
- camera_move
- emotion
- duration_sec
- characters
- dialogue
- image_prompt
- video_prompt
- image_artifact_id
- video_artifact_id
- lock_state

关键行为：

- add_shot()
- reorder_shots()
- rewrite_shot_prompt()
- lock_shot()
- unlock_shot()
- attach_image()
- attach_video()

### 6.5 Artifact 聚合

聚合根：Artifact

类型：

- TEXT
- IMAGE
- VIDEO
- AUDIO
- SUBTITLE
- PROJECT_FILE

字段：

- id
- owner_type
- owner_id
- artifact_type
- uri
- metadata
- checksum
- created_by_stage_run_id
- quality_score
- locked

关键行为：

- lock()
- score()
- replace_uri()

### 6.6 Workflow 聚合

聚合根：WorkflowRun

字段：

- id
- template_id
- project_id
- episode_id
- status
- current_stage_id
- started_at
- completed_at

实体：StageRun、StepRun、ApprovalGate

StageRun 字段：

- id
- stage_name
- status
- input_snapshot
- output_snapshot
- model_binding
- started_at
- completed_at
- error

关键行为：

- start()
- pause()
- resume()
- complete_stage()
- fail_stage()
- request_approval()
- approve_gate()
- reject_gate()
- rerun_stage()
- rerun_shot_step()

## 7. Workflow 领域设计

### 7.1 阶段定义

WorkflowStage 应包含：

- stage_name
- label
- stage_type
- agent_type
- default_model_id
- depends_on
- input_contract
- output_contract
- approval_policy
- retry_policy
- cache_policy

阶段类型：

- EPISODE_LEVEL：整集级，如 intent、structure、storyboard。
- CHARACTER_LEVEL：角色级，如 character_design、character_image。
- SHOT_LEVEL：分镜级，如 image、video。
- ASSEMBLY_LEVEL：合成级，如 audio、compose。

### 7.2 标准工作流

```text
intent
  -> structure
  -> character_design
  -> character_reference_image
  -> storyboard
  -> shot_image
  -> shot_video
  -> tts_audio
  -> bgm
  -> lipsync
  -> compose
```

### 7.3 四个微工作流

#### Text Planning Workflow

输入：Project、Episode、NovelContext

阶段：

```text
intent -> structure -> episode_script -> storyboard
```

输出：CreativeIntent、DramaticStructure、EpisodeScript、Storyboard。

#### Character Consistency Workflow

输入：Project、CharacterProfile、StylePreset

阶段：

```text
character_profile -> visual_bible -> reference_image -> consistency_pack
```

输出：角色视觉圣经、角色参考图、一致性参数。

#### Shot Media Workflow

输入：Shot、CharacterReference、StylePreset

阶段：

```text
shot_prompt -> image_generate -> image_review -> video_generate -> video_review
```

输出：Shot 图像与视频。

这是最高频的局部重跑区域，必须支持单 Shot 级别运行。

#### Audio Composition Workflow

输入：Storyboard、VideoArtifact、DialogueLine

阶段：

```text
tts -> subtitle -> bgm -> lipsync -> compose -> export
```

输出：FinalVideo、字幕、发布包。

## 8. Agent、HermesAgent 与模型调用点设计

### 8.1 阶段输入输出契约

每个 Stage 必须有明确的输入输出契约，避免模型输出直接污染下游领域对象。

| Stage | 输入 | 输出 | 领域落点 | 审批策略 |
| --- | --- | --- | --- | --- |
| intent | Project、Episode、NovelContext、PlatformProfile | CreativeIntent | Story Planning | 自动通过 |
| structure | CreativeIntent、NovelContext、EpisodeSpec | DramaticStructure | Story Planning | 自动通过 |
| episode_script | DramaticStructure、CharacterProfiles | EpisodeScript、Beat 列表 | Story Planning | 可选人工审批 |
| character_profile | Project、Script、已有角色 | CharacterProfile | Character | 人工审批 |
| visual_bible | CharacterProfile、StylePreset | CharacterVisualBible | Character | 人工审批 |
| reference_image | CharacterVisualBible、ImageModelBinding | CharacterReferenceAsset | Character/Media | 人工审批并锁定 |
| storyboard | EpisodeScript、CharacterVisualBible、PlatformProfile | Storyboard、Shot 列表 | Storyboard | 人工审批 |
| shot_prompt | Shot、CharacterReferenceAsset、StylePreset | ShotPrompt | Storyboard | 自动通过 |
| image_generate | ShotPrompt、ImageModelBinding | ImageArtifact | Media | 人工评分，可锁定 |
| video_generate | ImageArtifact、ShotPrompt、VideoModelBinding | VideoArtifact | Media | 人工评分，可锁定 |
| tts | DialogueLine、VoiceProfile | AudioArtifact | Media | 自动通过 |
| bgm | EpisodeTone、Duration | AudioArtifact | Media | 自动通过 |
| lipsync | VideoArtifact、AudioArtifact | VideoArtifact | Media | 自动通过 |
| compose | Storyboard、VideoArtifacts、AudioArtifacts、Subtitle | FinalVideo | Delivery | 人工终审 |

### 8.2 Agent 类型

- HermesAgent：轻量领域协调入口，负责意图识别、领域对象定位、Workflow / Stage 路由、上下文组装、策略检查和结果解释。
- PlanAgent：意图、结构、剧集计划。
- ScriptAgent：剧本与台词。
- CharacterDirectorAgent：角色设定与视觉圣经。
- StoryboardDirectorAgent：分镜导演。
- PromptEngineerAgent：图像/视频 prompt 优化。
- ImageDirectorAgent：图像生成与评价。
- VideoDirectorAgent：图生视频与运动控制。
- VoiceDirectorAgent：配音、声线、情绪。
- ComposeAgent：剪辑合成。
- ReviewAgent：质量检查。

`HermesAgent` 与其他 Agent 的区别是：其他 Agent 负责在固定阶段内完成专业任务，`HermesAgent` 负责把用户请求派发到正确阶段。它输出的是 `HermesDecision`、`StageExecutionRequest`、缺失信息追问或结果摘要，不直接输出最终业务产物。

### 8.3 ModelCallPoint

每个模型调用点必须领域化建模：

- call_point_id
- modality：llm/image/video/audio/local
- purpose
- default_model
- candidate_models
- input_schema
- output_schema
- latency_budget_ms
- cost_budget
- quality_metric

示例：

- story.intent.analysis：LLM
- story.structure.build：LLM
- character.visual_bible.generate：LLM
- character.reference.image：Image
- storyboard.shot.build：LLM
- shot.image.generate：Image
- shot.video.generate：Video
- audio.tts.generate：Audio
- delivery.compose.render：Local

## 9. 应用服务设计

关键 Command：

- CreateProjectCommand
- ImportNovelCommand
- PlanEpisodeCommand
- StartWorkflowRunCommand
- ExecuteStageCommand
- ExecuteShotStepCommand
- ApproveGateCommand
- RejectGateCommand
- LockArtifactCommand
- RerunStageCommand
- RerunShotCommand

关键 Application Service：

- WorkflowApplicationService
- StoryPlanningApplicationService
- CharacterApplicationService
- StoryboardApplicationService
- MediaGenerationApplicationService
- DeliveryApplicationService

Orchestrator 只做编排，不写具体业务 prompt；业务 prompt 放在对应领域服务/Agent 策略中。

## 10. 持久化设计

核心表：

- projects
- novel_chapters
- episodes
- characters
- character_visual_bibles
- storyboards
- shots
- artifacts
- workflow_templates
- workflow_runs
- stage_runs
- step_runs
- approval_gates
- model_call_points
- model_bindings
- model_invocations
- quality_reviews

关键原则：

- 每次模型调用必须保存输入快照和输出快照。
- 每个产物必须知道由哪个 stage_run/step_run 生成。
- 锁定产物不会被普通 rerun 覆盖。
- workflow template 版本化，避免历史运行被新模板污染。

## 11. 事件设计

领域事件：

- ProjectCreated
- NovelImported
- EpisodePlanned
- WorkflowRunStarted
- StageRunStarted
- StageRunCompleted
- StageRunFailed
- ApprovalRequested
- ApprovalApproved
- ApprovalRejected
- ShotImageGenerated
- ShotVideoGenerated
- ArtifactLocked
- FinalVideoRendered

事件用途：

- 推送前端进度。
- 触发异步任务。
- 记录审计日志。
- 支持失败恢复。

## 12. Python 实现建议

### 12.1 技术选型

- API：FastAPI
- DTO：Pydantic v2
- ORM：SQLAlchemy 2.x
- DB：PostgreSQL 或 MySQL
- 异步任务：Celery/RQ/Arq
- 对象存储：S3/OSS/本地 MinIO
- 工作流执行：自研轻量 Orchestrator，后续可迁移 Temporal
- 事件：Redis Stream / DB outbox

### 12.2 端口接口

Domain/Application 定义 Port：

- LLMGateway
- ImageModelGateway
- VideoModelGateway
- AudioModelGateway
- ObjectStorage
- EventPublisher
- WorkflowRunRepository
- ArtifactRepository

Infrastructure 实现这些 Port。

### 12.3 领域模型代码草案

Python 领域模型建议优先使用 `dataclass` 或 Pydantic-free 的普通类，保持 Domain 纯净。DTO 与 ORM 模型放到 interfaces/infrastructure。

```python
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import UUID

class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"

class StageStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"

class ArtifactType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    SUBTITLE = "subtitle"
    PROJECT_FILE = "project_file"

@dataclass(frozen=True)
class ModelCallPointId:
    value: str

@dataclass
class ModelBinding:
    call_point_id: ModelCallPointId
    provider: str
    model_id: str
    parameters: dict[str, Any] = field(default_factory=dict)

@dataclass
class StageRun:
    id: UUID
    stage_name: str
    status: StageStatus
    input_snapshot: dict[str, Any]
    output_snapshot: dict[str, Any] | None = None
    model_binding: ModelBinding | None = None
    error_message: str | None = None

    def start(self) -> None:
        self.status = StageStatus.RUNNING

    def complete(self, output_snapshot: dict[str, Any]) -> None:
        self.output_snapshot = output_snapshot
        self.status = StageStatus.COMPLETED

    def fail(self, error_message: str) -> None:
        self.error_message = error_message
        self.status = StageStatus.FAILED

@dataclass
class Artifact:
    id: UUID
    artifact_type: ArtifactType
    owner_type: str
    owner_id: UUID
    uri: str
    metadata: dict[str, Any]
    created_by_stage_run_id: UUID
    locked: bool = False
    quality_score: float | None = None

    def lock(self) -> None:
        self.locked = True

    def score(self, value: float) -> None:
        self.quality_score = value
```

### 12.4 Orchestrator 伪代码

```python
class WorkflowOrchestrator:
    def __init__(self, workflow_repo, stage_executor, event_publisher):
        self.workflow_repo = workflow_repo
        self.stage_executor = stage_executor
        self.event_publisher = event_publisher

    async def execute_next(self, workflow_run_id):
        workflow_run = await self.workflow_repo.get(workflow_run_id)
        stage_run = workflow_run.next_runnable_stage()
        if stage_run is None:
            workflow_run.complete()
            await self.workflow_repo.save(workflow_run)
            return

        stage_run.start()
        await self.workflow_repo.save(workflow_run)
        await self.event_publisher.publish("StageRunStarted", stage_run.id)

        result = await self.stage_executor.execute(stage_run)
        if result.requires_approval:
            workflow_run.request_approval(stage_run.id, result.approval_payload)
        else:
            stage_run.complete(result.output_snapshot)

        await self.workflow_repo.save(workflow_run)
```

## 13. 分阶段落地计划

### 阶段一：领域骨架

目标：建立 Python DDD 基础结构。

交付：

- FastAPI 项目骨架。
- domain/application/infrastructure/interfaces 分层。
- Project、Episode、WorkflowRun、StageRun、Artifact 基础模型。
- 工作流模板读取与创建运行实例。

### 阶段二：Text Planning Workflow

目标：先跑通 intent、structure、storyboard。

交付：

- LLMGateway。
- PlanAgent、StoryboardDirectorAgent。
- 输入输出快照持久化。
- SSE/WebSocket 进度事件。

### 阶段三：Character Consistency Workflow

目标：角色一致性领域成型。

交付：

- CharacterVisualBible。
- CharacterReferenceAsset。
- 角色图生成。
- 人工审批与锁定。

### 阶段四：Shot Media Workflow

目标：单镜头图像/视频可独立重跑。

交付：

- Shot 级 StepRun。
- 单 Shot 出图。
- 单 Shot 图生视频。
- 锁定跳过机制。
- 质量评分。

### 阶段五：Audio & Composition Workflow

目标：完成成片链路。

交付：

- TTS。
- 字幕。
- BGM。
- 合成导出。
- 发布包。

### 阶段六：测试与模型评测平台

目标：沉淀稳定模型参数。

交付：

- workflow_test_cases。
- model_invocation 对比。
- prompt/version A/B 测试。
- 质量评分面板。

## 14. 关键设计原则

- Workflow 是领域能力，不是前端配置。
- StageRun 是执行事实，Artifact 是可复用资产。
- Shot 是漫剧生产的最小创作单元。
- CharacterVisualBible 是一致性的核心资产。
- ModelCallPoint 是模型治理的核心入口。
- Model Governance Context 是独立领域上下文，不属于 Media Context 的内部实现。
- ModelProvider、ModelCapability、ModelBinding、ModelInvocation、ModelTrial 和 ModelSelectionDecision 必须按领域对象建模。
- ApprovalGate 是人机协作的边界。
- 锁定机制优先保护人工筛选过的优质产物。

## 15. 推荐第一版最小闭环

第一版不要一次实现所有模型，建议先做：

```text
Project
  -> Episode
  -> WorkflowRun
  -> intent
  -> structure
  -> storyboard
  -> shot_image 单镜头生成
  -> artifact lock
```

## 16. 漫剧经验知识库与 RAG 领域设计

真实漫剧生产经验是系统的核心资产。图片、PDF、Word、分镜稿、Prompt 笔记、失败案例、导演复盘和成片案例，都应沉淀为可检索、可引用、可复用的知识库，而不是散落在个人文件夹中。

建议新增 `Knowledge Context`，作为 DDD 中的知识限界上下文。

核心目标：
◊
```text
把个人漫剧生产经验，转化为可被 Workflow、Agent、PromptTemplate、QualityReview 使用的领域知识资产。
```

### 16.1 Knowledge Context 职责

`Knowledge Context` 不直接生成产物，也不直接修改领域对象。它只提供经过权限、审核和策略约束的参考知识。

它服务于：

- `Story Planning Context`：检索爆款结构、题材节奏、开场钩子经验。
- `Character Context`：检索角色设定、服装、画风、表情参考。
- `Storyboard Context`：检索分镜、构图、镜头语言、节奏案例。
- `Media Context`：检索出图参数、失败案例、修复策略。
- `Workflow Context`：通过 `KnowledgePolicy` 固定每个 Stage 如何检索知识。
- `Model Governance`：沉淀模型参数、Prompt、质量表现和失败复盘。

### 16.2 核心领域对象

| 对象 | 类型 | 说明 |
| --- | --- | --- |
| KnowledgeSource | 聚合根 | 原始知识来源，如 PDF、Word、图片、视频、笔记 |
| KnowledgeChunk | 实体 | 从来源中切分出的知识片段 |
| KnowledgeAsset | 实体 | 可复用图片、分镜图、参考视频、Prompt 片段 |
| KnowledgeTag | 值对象 | 题材、场景、镜头、情绪、质量问题标签 |
| KnowledgeEmbedding | 值对象 | 文本或图像向量表示 |
| KnowledgeCitation | 值对象 | 来源、页码、时间码、截图坐标 |
| KnowledgeUsage | 实体 | Workflow / Agent 使用知识的记录 |
| KnowledgeReview | 实体 | 人工确认知识是否可用于生产 |
| CaseStudy | 聚合根 | 完整作品或生产案例复盘 |
| FailureCase | 聚合根 | 失败案例、根因和修复策略 |

### 16.3 与 Agent 和 Workflow 的关系

RAG 不能让 Agent 自由搜索。每个 Stage 必须通过 `KnowledgePolicy` 固定检索策略。

```yaml
stage_name: storyboard
knowledge_policy:
  enabled: true
  query_templates:
    - "{genre} {emotion} 开场钩子 分镜 节奏"
    - "{scene_type} {characters} 对话镜头 构图"
  filters:
    stage: storyboard
    approved_only: true
  top_k: 5
  citation_required: true
```

检索结果进入 `AgentContextPackage.knowledge_context`，Agent 输出必须记录 `KnowledgeCitation`，并生成 `KnowledgeUsage`。

### 16.4 关键原则

- RAG 只提供参考、约束和示例，不直接修改领域对象。
- RAG 必须被 `WorkflowStage`、`AgentPolicy`、`KnowledgePolicy` 固定。
- 未审核、无权限、版权不清晰的资料不能进入生产上下文。
- 生产中的优质产物、失败案例、导演选择理由要反哺知识库。
- 每次知识引用都必须可追溯到原始来源、页码、时间码或截图区域。

