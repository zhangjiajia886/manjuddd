# DDD 领域漫剧实施计划

## 1. 实施目标

基于 `14dddmanju` 的 DDD 领域设计，实施一个 Python 后端主导的 AI 漫剧生产系统。系统以领域模型为核心，以 Workflow 为生产编排，以模型调用点治理 LLM、图像、视频、音频与合成能力，支持从 IP/小说到成片交付的完整链路。

实施目标：

- 建立清晰的 DDD 分层架构。
- 固化 Project、Episode、Character、Storyboard、Shot、Artifact、WorkflowRun 等核心聚合。
- 实现可恢复、可审批、可局部重跑的漫剧生成 Workflow。
- 将模型调用从散落接口改造成统一 ModelCallPoint。
- 支持单 Shot 级别的图像、视频生成与锁定。
- 支持质量评测、版本回放、成本与耗时记录。

## 2. DDD 总体架构流程图

```mermaid
flowchart TB
  User[创作者 / AI 漫剧导演 / 技术运营者]
  UI[Web 工作台 / 审批台 / 测试台]

  subgraph Interfaces[接口层 interfaces]
    API[FastAPI REST / SSE / WebSocket]
    DTO[Pydantic DTO / Request / Response]
  end

  subgraph Application[应用层 application]
    CommandHandlers[Command Handlers]
    QueryHandlers[Query Handlers]
    WorkflowApp[WorkflowApplicationService]
    StoryApp[StoryPlanningApplicationService]
    CharacterApp[CharacterApplicationService]
    StoryboardApp[StoryboardApplicationService]
    MediaApp[MediaGenerationApplicationService]
    DeliveryApp[DeliveryApplicationService]
  end

  subgraph Domain[领域层 domain]
    ProjectCtx[Project Context\nProject / Episode / NovelChapter]
    StoryCtx[Story Planning Context\nCreativeIntent / DramaticStructure / EpisodeScript]
    CharacterCtx[Character Context\nCharacter / VisualBible / ReferenceAsset]
    StoryboardCtx[Storyboard Context\nStoryboard / Shot / ShotPrompt]
    MediaCtx[媒体生成上下文\nMediaTask / Artifact]
    ModelGovCtx[模型治理上下文\nModelProvider / ModelCapability / ModelCallPoint / ModelBinding / ModelInvocation]
    WorkflowCtx[Workflow Context\nWorkflowTemplate / WorkflowRun / StageRun / ApprovalGate]
    DeliveryCtx[Delivery Context\nCompositionPlan / RenderJob / FinalVideo]
    Events[Domain Events]
  end

  subgraph Infrastructure[基础设施层 infrastructure]
    Repos[Repositories / UnitOfWork]
    DB[(PostgreSQL / MySQL)]
    Storage[(S3 / OSS / MinIO)]
    Queue[Celery / RQ / Arq]
    Outbox[DB Outbox / Redis Stream]
    ModelClients[Model Clients\nLLM / Image / Video / Audio]
  end

  User --> UI --> API --> DTO --> CommandHandlers
  API --> QueryHandlers

  CommandHandlers --> WorkflowApp
  CommandHandlers --> StoryApp
  CommandHandlers --> CharacterApp
  CommandHandlers --> StoryboardApp
  CommandHandlers --> MediaApp
  CommandHandlers --> DeliveryApp

  WorkflowApp --> WorkflowCtx
  StoryApp --> StoryCtx
  CharacterApp --> CharacterCtx
  StoryboardApp --> StoryboardCtx
  MediaApp --> MediaCtx
  DeliveryApp --> DeliveryCtx

  WorkflowCtx --> ProjectCtx
  WorkflowCtx --> StoryCtx
  WorkflowCtx --> CharacterCtx
  WorkflowCtx --> StoryboardCtx
  WorkflowCtx --> MediaCtx
  WorkflowCtx --> DeliveryCtx
  WorkflowCtx --> Events

  Events --> Outbox --> UI
  Application --> Repos --> DB
  MediaCtx --> Storage
  MediaCtx --> ModelClients
  WorkflowApp --> Queue
```

## 3. DDD 限界上下文关系图

```mermaid
flowchart LR
  Project[IP 与项目上下文\nProject / Episode / NovelChapter]
  Story[编剧策划上下文\nCreativeIntent / DramaticStructure / EpisodeScript]
  Character[角色与世界观上下文\nCharacter / VisualBible / ReferenceAsset]
  Storyboard[分镜导演上下文\nStoryboard / Shot / ShotPrompt]
  Media[媒体生成上下文\nArtifact / MediaTask]
  ModelGov[模型治理上下文\nModelProvider / ModelCapability / ModelCallPoint / ModelBinding / ModelInvocation]
  Workflow[工作流编排上下文\nWorkflowRun / StageRun / ApprovalGate]
  Delivery[成片交付上下文\nCompositionPlan / FinalVideo / PublishPackage]

  Project -->|提供 IP、章节、集数目标| Story
  Story -->|输出剧本、节拍、情绪曲线| Character
  Story -->|输出剧本、台词、节奏| Storyboard
  Character -->|提供角色视觉圣经、参考图、一致性参数| Storyboard
  Workflow -->|固定 Stage 的模型绑定快照| ModelGov
  Media -->|按调用点申请模型执行| ModelGov
  Storyboard -->|输出 Shot、Prompt、DialogueLine| Media
  ModelGov -->|返回调用结果、成本、健康状态| Media
  Media -->|输出 Image / Video / Audio Artifact| Delivery
  Delivery -->|输出最终成片与发布包| Project

  Workflow -.编排.-> Project
  Workflow -.编排.-> Story
  Workflow -.编排.-> Character
  Workflow -.编排.-> Storyboard
  Workflow -.编排.-> Media
  Workflow -.编排.-> Delivery
```

## 4. 漫剧生成全流程图

```mermaid
flowchart TB
  Start([开始])
  Input[输入小说 / 创意 / IP 设定]
  ProjectCreate[创建 Project]
  NovelImport[导入 SourceNovel / NovelChapter]
  EpisodePlan[生成 EpisodePlan]
  EpisodeSelect[选择 Episode]

  Intent[intent\n意图识别]
  Structure[structure\n结构拆解]
  Script[episode_script\n剧本与节拍]

  CharacterProfile[character_profile\n角色设定]
  VisualBible[visual_bible\n角色视觉圣经]
  RefImage[reference_image\n角色参考图]
  RefApprove{角色参考图审批}
  RefLock[锁定角色一致性资产]

  Storyboard[storyboard\n分镜编排]
  StoryboardApprove{分镜审批}
  ShotPrompt[shot_prompt\n单镜头 Prompt]

  ImageGen[image_generate\n分镜出图]
  ImageReview{图片评分 / 审批}
  ImageLock[锁定优质图片]

  VideoGen[video_generate\n图生视频]
  VideoReview{视频评分 / 审批}
  VideoLock[锁定优质视频]

  TTS[tts\n配音合成]
  Subtitle[subtitle\n字幕生成]
  BGM[bgm\n背景音乐]
  Lipsync[lipsync\n口型同步]

  Compose[compose\n合成导出]
  FinalReview{成片终审}
  Publish[发布包 / FinalVideo]
  End([结束])

  Start --> Input --> ProjectCreate --> NovelImport --> EpisodePlan --> EpisodeSelect
  EpisodeSelect --> Intent --> Structure --> Script
  Script --> CharacterProfile --> VisualBible --> RefImage --> RefApprove
  RefApprove -->|通过| RefLock --> Storyboard
  RefApprove -->|拒绝| VisualBible
  Script --> Storyboard
  Storyboard --> StoryboardApprove
  StoryboardApprove -->|通过| ShotPrompt
  StoryboardApprove -->|拒绝| Storyboard

  ShotPrompt --> ImageGen --> ImageReview
  ImageReview -->|通过| ImageLock --> VideoGen
  ImageReview -->|拒绝/重跑| ImageGen

  VideoGen --> VideoReview
  VideoReview -->|通过| VideoLock
  VideoReview -->|拒绝/重跑| VideoGen

  VideoLock --> TTS
  VideoLock --> Subtitle
  VideoLock --> BGM
  TTS --> Lipsync
  Subtitle --> Compose
  BGM --> Compose
  Lipsync --> Compose
  Compose --> FinalReview
  FinalReview -->|通过| Publish --> End
  FinalReview -->|拒绝| Compose
```

## 5. Workflow 执行与断点续跑流程图

```mermaid
flowchart TB
  RunStart[StartWorkflowRunCommand]
  LoadTemplate[加载 WorkflowTemplate]
  CreateRun[创建 WorkflowRun / StageRun]
  FindStage[查找 next_runnable_stage]
  HasStage{是否存在可运行阶段}
  CheckDeps{依赖是否完成}
  CheckCache{是否已有锁定 Artifact / 已完成 StepRun}
  SkipStage[跳过并复用结果]
  ExecuteStage[执行 StageExecutor]
  SaveInput[保存 input_snapshot]
  ModelCall[调用 ModelCallPoint]
  SaveInvocation[保存 ModelInvocation]
  SaveOutput[保存 output_snapshot / Artifact]
  NeedApproval{是否需要审批}
  WaitApproval[StageRun = waiting_approval]
  Approve{审批通过?}
  CompleteStage[StageRun = completed]
  FailStage[StageRun = failed]
  Retry{是否允许重试}
  CompleteRun[WorkflowRun = completed]

  RunStart --> LoadTemplate --> CreateRun --> FindStage --> HasStage
  HasStage -->|否| CompleteRun
  HasStage -->|是| CheckDeps
  CheckDeps -->|否| FailStage
  CheckDeps -->|是| CheckCache
  CheckCache -->|是| SkipStage --> CompleteStage --> FindStage
  CheckCache -->|否| SaveInput --> ExecuteStage --> ModelCall --> SaveInvocation --> SaveOutput --> NeedApproval
  NeedApproval -->|是| WaitApproval --> Approve
  Approve -->|通过| CompleteStage --> FindStage
  Approve -->|拒绝| FailStage
  NeedApproval -->|否| CompleteStage --> FindStage
  ExecuteStage -->|异常| FailStage --> Retry
  Retry -->|是| ExecuteStage
  Retry -->|否| FindStage
```

## 6. 单 Shot 局部重跑流程图

```mermaid
flowchart TB
  UserAction[用户选择某个 Shot 重跑]
  LoadShot[加载 Shot]
  CheckShotLock{Shot 是否锁定}
  Stop[禁止覆盖，要求先解锁]
  SelectTarget{重跑目标}
  RerunPrompt[重写 shot_prompt]
  RerunImage[重跑 image_generate]
  RerunVideo[重跑 video_generate]
  ReadRefs[读取角色参考图 / 风格预设 / 上游产物]
  ExecuteStep[创建 StepRun 并执行]
  SaveArtifact[保存新 Artifact]
  Review[人工评分 / 审批]
  LockNew[锁定新产物]
  UpdateShot[更新 Shot 关联 artifact_id]
  Done[完成局部重跑]

  UserAction --> LoadShot --> CheckShotLock
  CheckShotLock -->|是| Stop
  CheckShotLock -->|否| SelectTarget
  SelectTarget -->|Prompt| RerunPrompt --> ReadRefs
  SelectTarget -->|Image| RerunImage --> ReadRefs
  SelectTarget -->|Video| RerunVideo --> ReadRefs
  ReadRefs --> ExecuteStep --> SaveArtifact --> Review
  Review -->|通过| LockNew --> UpdateShot --> Done
  Review -->|拒绝| SelectTarget
```

## 7. 领域对象到数据表映射

| 领域对象 | 类型 | 建议表 | 说明 |
| --- | --- | --- | --- |
| Project | 聚合根 | projects | 漫剧项目主数据 |
| NovelChapter | 实体 | novel_chapters | 小说章节与摘要 |
| Episode | 聚合根 | episodes | 分集 |
| Character | 聚合根 | characters | 角色主数据 |
| CharacterVisualBible | 实体/值对象 | character_visual_bibles | 角色视觉圣经 |
| Storyboard | 聚合根 | storyboards | 分镜表版本 |
| Shot | 实体 | shots | 单镜头，最小创作单元 |
| Artifact | 聚合根 | artifacts | 文本、图片、视频、音频产物 |
| WorkflowTemplate | 聚合根 | workflow_templates | 工作流模板版本 |
| WorkflowRun | 聚合根 | workflow_runs | 工作流运行实例 |
| StageRun | 实体 | stage_runs | 阶段运行事实 |
| StepRun | 实体 | step_runs | Shot 级或子步骤运行事实 |
| ApprovalGate | 实体 | approval_gates | 人工审批门禁 |
| ModelCallPoint | 聚合根 | model_call_points | 模型调用点定义 |
| ModelBinding | 实体 | model_bindings | 调用点与模型绑定 |
| ModelInvocation | 实体 | model_invocations | 每次模型调用记录 |
| QualityReview | 实体 | quality_reviews | 评分、意见、通过状态 |

## 8. 实施阶段计划

### 8.1 阶段一：项目骨架与领域内核

目标：搭建 Python DDD 工程骨架，形成可运行的后端基础。

交付：

- FastAPI 项目结构。
- domain/application/infrastructure/interfaces 分层。
- Project、Episode、Artifact、WorkflowRun、StageRun 基础领域模型。
- Repository Port 与 UnitOfWork Port。
- 数据库迁移框架。

验收标准：

- 可以创建 Project 与 Episode。
- 可以创建 WorkflowTemplate 与 WorkflowRun。
- Domain 层不依赖 FastAPI、SQLAlchemy、外部模型 SDK。

### 8.2 阶段二：Workflow Orchestrator

目标：实现可编排、可恢复的工作流执行引擎。

交付：

- WorkflowTemplate 加载。
- StageRun 初始化。
- next_runnable_stage 判断。
- 依赖检查。
- StageExecutor 注册表。
- StageRun 状态机。
- 领域事件与进度推送。

验收标准：

- 可以从模板创建运行实例。
- 可以按依赖顺序执行 Stage。
- 失败后可保留上下文并继续恢复。

### 8.3 阶段三：Text Planning Workflow

目标：跑通从 IP 到分镜的文本链路。

交付：

- intent：生成 CreativeIntent。
- structure：生成 DramaticStructure。
- episode_script：生成 EpisodeScript 与 Beat。
- storyboard：生成 Storyboard 与 Shot。
- LLMGateway 与 ModelInvocation 记录。

验收标准：

- 输入项目与小说后，可以生成完整分镜表。
- 每次 LLM 调用保存输入、输出、耗时、模型 ID。
- Storyboard 可版本化。

### 8.4 阶段四：Character Consistency Workflow

目标：建立角色一致性资产。

交付：

- CharacterProfile 生成。
- CharacterVisualBible 生成。
- 角色参考图生成。
- 角色审批与锁定。
- 一致性参数包 consistency_pack。

验收标准：

- 每个主要角色有视觉圣经。
- 每个主要角色有可锁定参考图。
- Shot Prompt 能引用角色一致性资产。

### 8.5 阶段五：Shot Media Workflow

目标：实现单 Shot 级别的图像、视频生成与局部重跑。

交付：

- shot_prompt 生成。
- image_generate 执行。
- image_review 评分与锁定。
- video_generate 执行。
- video_review 评分与锁定。
- ExecuteShotStepCommand。

验收标准：

- 可以单独重跑某个 Shot 的图片或视频。
- 锁定 Artifact 不会被普通重跑覆盖。
- 每个 Shot 能追踪 image_artifact_id 与 video_artifact_id。

### 8.6 阶段六：Audio & Composition Workflow

目标：完成从镜头资产到成片的交付链路。

交付：

- tts 配音。
- subtitle 字幕。
- bgm 背景音乐。
- lipsync 口型同步。
- compose 合成导出。
- FinalReview 终审。

验收标准：

- 可以基于视频与台词生成完整音频资产。
- 可以合成 FinalVideo。
- 可以生成发布包。

### 8.7 阶段七：模型评测与生产治理

目标：沉淀模型参数、质量评分、成本和稳定性数据。

交付：

- workflow_test_cases。
- model_invocation 横向对比。
- prompt/version A/B 测试。
- quality_reviews 面板。
- 成本、耗时、失败率统计。

验收标准：

- 能比较不同模型在同一调用点的质量表现。
- 能为调用点选择默认模型。
- 能沉淀黄金参数。

## 9. API 实施清单

| API | 用途 |
| --- | --- |
| POST /projects | 创建项目 |
| POST /projects/{project_id}/novel/import | 导入小说 |
| POST /projects/{project_id}/episodes/plan | 生成分集计划 |
| POST /workflow-runs | 启动工作流 |
| GET /workflow-runs/{run_id} | 查询工作流状态 |
| POST /workflow-runs/{run_id}/next | 执行下一阶段 |
| POST /workflow-runs/{run_id}/pause | 暂停工作流 |
| POST /workflow-runs/{run_id}/resume | 恢复工作流 |
| POST /workflow-runs/{run_id}/stages/{stage_name}/rerun | 重跑阶段 |
| POST /shots/{shot_id}/steps/{step_name}/rerun | 单 Shot 重跑 |
| POST /approval-gates/{gate_id}/approve | 审批通过 |
| POST /approval-gates/{gate_id}/reject | 审批拒绝 |
| POST /artifacts/{artifact_id}/lock | 锁定产物 |
| POST /quality-reviews | 提交质量评分 |
| GET /model-call-points | 查询模型调用点 |
| PUT /model-bindings/{call_point_id} | 绑定调用点模型 |

## 10. 关键验收里程碑

| 里程碑 | 核心验证 |
| --- | --- |
| M1 领域骨架完成 | Project/Episode/WorkflowRun 可创建 |
| M2 Workflow 可运行 | StageRun 可按依赖顺序执行 |
| M3 文本链路完成 | 小说能生成 Storyboard 与 Shot |
| M4 角色一致性完成 | 角色视觉圣经与参考图可锁定 |
| M5 单 Shot 媒体完成 | 单镜头图片/视频可局部重跑 |
| M6 成片链路完成 | 可以导出 FinalVideo |
| M7 模型治理完成 | 可评测模型、选择默认模型、沉淀参数 |

## 11. 实施原则

- 先做领域闭环，再扩展模型能力。
- Workflow 只编排，不承载具体创作逻辑。
- Agent 承载创作策略，ModelCallPoint 承载模型治理。
- StageRun 记录执行事实，Artifact 记录可复用资产。
- Shot 是最小创作单元，必须支持局部重跑。
- 角色参考图和优质镜头必须优先支持锁定。
- 所有模型调用必须保存输入、输出、耗时、成本与错误。

## 12. 推荐最小可交付版本

第一版 MVP 聚焦一个可验证闭环：

```text
Project
  -> NovelImport
  -> Episode
  -> WorkflowRun
  -> intent
  -> structure
  -> episode_script
  -> storyboard
  -> character_visual_bible
  -> reference_image
  -> shot_prompt
  -> image_generate
  -> artifact_lock
```

MVP 暂不强求视频、音频、合成一次完成，但必须完成以下能力：

- DDD 分层清晰。
- WorkflowRun 可执行。
- StageRun 可持久化。
- ModelInvocation 可追踪。
- Artifact 可锁定。
- Shot 可局部重跑。

## 13. 核心聚合设计明细

### 13.1 Project 聚合

聚合根：`Project`

聚合内对象：

- `NovelChapter`
- `Episode`
- `PlatformProfile`

核心字段：

| 字段 | 说明 |
| --- | --- |
| id | 项目 ID |
| title | 项目名称 |
| genre | 题材 |
| synopsis | 项目简介 |
| target_platform | 目标平台 |
| status | 项目状态 |
| created_at | 创建时间 |
| updated_at | 更新时间 |

领域行为：

- `import_source_novel()`：导入小说或大纲。
- `plan_episodes()`：生成分集计划。
- `activate_episode()`：激活某一集进入生产。
- `archive()`：归档项目。

领域不变量：

- 同一 Project 下 Episode 编号不可重复。
- 已归档 Project 不允许启动新的 WorkflowRun。
- NovelChapter 只能通过 Project 导入或更新。

### 13.2 Episode 聚合

聚合根：`Episode`

关联对象：

- `CreativeIntent`
- `DramaticStructure`
- `EpisodeScript`
- `StoryboardId`
- `FinalVideoId`

领域行为：

- `mark_planned()`：标记已完成分集规划。
- `attach_storyboard()`：绑定分镜版本。
- `mark_ready_for_render()`：标记可进入成片阶段。
- `publish_final_video()`：绑定最终成片。

领域不变量：

- Episode 必须归属于一个 Project。
- Episode 未完成剧本前不能进入 Storyboard 阶段。
- Episode 只能绑定一个当前有效 Storyboard，但可以保留历史版本。

### 13.3 Character 聚合

聚合根：`Character`

聚合内对象：

- `CharacterProfile`
- `CharacterVisualBible`
- `CharacterReferenceAsset`
- `VoiceProfile`

领域行为：

- `update_profile()`：更新角色文字设定。
- `generate_visual_bible()`：生成视觉圣经。
- `bind_reference_asset()`：绑定参考图。
- `lock_visual_identity()`：锁定角色视觉身份。

领域不变量：

- 主角必须拥有 VisualBible 才能进入 Shot Prompt 阶段。
- 已锁定角色视觉身份后，普通生成流程不得覆盖参考图。
- CharacterReferenceAsset 必须引用 ArtifactId。

### 13.4 Storyboard 聚合

聚合根：`Storyboard`

聚合内对象：

- `Shot`
- `ShotPrompt`
- `DialogueLine`
- `CameraPlan`

领域行为：

- `add_shot()`：新增镜头。
- `reorder_shots()`：调整镜头顺序。
- `rewrite_shot_prompt()`：重写镜头 Prompt。
- `lock_shot()`：锁定镜头。
- `attach_image()`：绑定图片产物。
- `attach_video()`：绑定视频产物。

领域不变量：

- Shot index 在同一 Storyboard 内必须连续且唯一。
- 已锁定 Shot 不允许普通重跑覆盖 Prompt、图片或视频。
- Storyboard 总时长必须满足 PlatformProfile 的时长约束。

### 13.5 Artifact 聚合

聚合根：`Artifact`

领域行为：

- `lock()`：锁定产物。
- `score()`：写入质量评分。
- `replace_uri()`：替换存储地址。
- `archive()`：归档历史产物。

领域不变量：

- Artifact 必须有 `owner_type` 与 `owner_id`。
- Artifact 必须记录 `created_by_stage_run_id` 或 `created_by_step_run_id`。
- locked Artifact 不允许被覆盖，只能创建新版本。

### 13.6 WorkflowRun 聚合

聚合根：`WorkflowRun`

聚合内对象：

- `StageRun`
- `StepRun`
- `ApprovalGate`
- `ArtifactDependency`

领域行为：

- `start()`：启动运行。
- `next_runnable_stage()`：查找下一可运行阶段。
- `complete_stage()`：完成阶段。
- `fail_stage()`：标记失败。
- `request_approval()`：创建审批门禁。
- `rerun_stage()`：重跑阶段。
- `rerun_shot_step()`：重跑单镜头步骤。

领域不变量：

- StageRun 只能属于一个 WorkflowRun。
- StageRun 依赖未完成时不能运行。
- waiting_approval 状态不能自动进入下一阶段。
- 历史 WorkflowRun 必须绑定创建时的 WorkflowTemplate 版本。

## 14. 状态机设计

### 14.1 WorkflowRun 状态机

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> running: start
  running --> paused: pause
  paused --> running: resume
  running --> completed: all stages completed
  running --> failed: unrecoverable failure
  running --> cancelled: cancel
  paused --> cancelled: cancel
  failed --> running: retry / resume
  completed --> [*]
  cancelled --> [*]
```

### 14.2 StageRun 状态机

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> running: dependencies ready
  running --> waiting_approval: approval required
  waiting_approval --> completed: approved
  waiting_approval --> failed: rejected
  running --> completed: success
  running --> failed: error
  pending --> skipped: cache hit / locked artifact
  failed --> running: retry
  completed --> [*]
  skipped --> [*]
```

### 14.3 Artifact 状态机

```mermaid
stateDiagram-v2
  [*] --> created
  created --> reviewed: quality reviewed
  reviewed --> locked: accepted
  created --> locked: direct lock
  reviewed --> replaced: rerun selected another artifact
  locked --> archived: archive project/version
  replaced --> archived: cleanup
```

### 14.4 ApprovalGate 状态机

```mermaid
stateDiagram-v2
  [*] --> requested
  requested --> approved: approve
  requested --> rejected: reject
  requested --> expired: timeout
  approved --> [*]
  rejected --> [*]
  expired --> [*]
```

## 15. WorkflowTemplate 与 Stage 配置规范

WorkflowTemplate 必须版本化。每次创建 WorkflowRun 时，复制或快照模板内容，避免后续模板变更影响历史运行。

### 15.1 WorkflowTemplate 字段

| 字段 | 说明 |
| --- | --- |
| template_id | 模板 ID |
| version | 模板版本 |
| name | 模板名称 |
| platform | 目标平台 |
| description | 模板说明 |
| stages | 阶段配置列表 |
| default_model_bindings | 默认模型绑定 |
| created_at | 创建时间 |
| enabled | 是否启用 |

### 15.2 WorkflowStage 字段

| 字段 | 说明 |
| --- | --- |
| stage_name | 阶段名称 |
| label | 展示名称 |
| stage_type | EPISODE_LEVEL / CHARACTER_LEVEL / SHOT_LEVEL / ASSEMBLY_LEVEL |
| executor | StageExecutor 名称 |
| agent_type | Agent 类型 |
| depends_on | 依赖阶段 |
| input_contract | 输入契约 |
| output_contract | 输出契约 |
| approval_policy | 审批策略 |
| retry_policy | 重试策略 |
| cache_policy | 缓存策略 |
| parallel_policy | 并发策略 |

### 15.3 模板示例

```yaml
template_id: standard_short_drama
version: 1
name: 标准短剧生产流
platform: douyin
stages:
  - stage_name: intent
    stage_type: EPISODE_LEVEL
    executor: IntentStageExecutor
    agent_type: PlanAgent
    depends_on: []
    approval_policy: auto
  - stage_name: storyboard
    stage_type: EPISODE_LEVEL
    executor: StoryboardStageExecutor
    agent_type: StoryboardDirectorAgent
    depends_on: [episode_script, visual_bible]
    approval_policy: manual
  - stage_name: image_generate
    stage_type: SHOT_LEVEL
    executor: ShotImageStageExecutor
    agent_type: ImageDirectorAgent
    depends_on: [storyboard, reference_image]
    approval_policy: review_required
    parallel_policy:
      max_concurrency: 4
```

## 16. Model Governance Context 治理方案

### 16.1 上下文定位

`Model Governance Context` 是独立限界上下文，不属于 `Media Context` 的内部实现。

它负责把“用哪个模型、怎么调用、调用是否健康、结果是否可靠、成本是否可控、是否能绑定到生产 Workflow”变成可建模、可测试、可追溯的领域能力。

核心边界：

- `Model Governance Context` 管模型供应商、模型能力、调用点、绑定、调用事实、试用评测和选择决策。
- `Media Context` 只负责媒体任务和 Artifact，不直接选择供应商和模型。
- `Workflow Context` 只通过快照引用模型绑定，不直接调用模型 SDK。
- `Infrastructure` 只实现具体 Provider Adapter、Secret 读取、HTTP 签名和轮询。

### 16.2 核心领域对象

| 对象 | 类型 | 说明 |
| --- | --- | --- |
| ModelProvider | 半充血聚合根 | 模型供应商，如 bailian / aipro / southgrid / jimeng / fish / hajimi |
| ModelCapability | 轻充血实体 | 某个模型具备的模态、调用方式、输入输出能力 |
| ModelCatalog / ModelRegistry | 查询模型 | 大规模模型目录，用于同步百炼、火山、哈吉米等供应商的模型清单 |
| ModelCallPoint | 聚合根 | 标准业务调用点，如 `shot.image.generate` |
| ModelBinding | 实体 | 调用点绑定的模型、参数、预算和策略 |
| WorkflowModelBinding | 实体 | 某个 Workflow 对调用点的覆盖绑定 |
| ModelInvocation | 实体 | 每一次模型调用事实 |
| ModelProbeResult | 实体 | 单模型单接口探测结果 |
| ModelTrialSession | 聚合根 | 某个调用点的一次批量模型试用会话 |
| ModelTrialResult | 实体 | 某个模型在试用中的输出、评分、成本和错误 |
| ModelTrialDataset | 聚合根 | 调用点评测测试集 |
| ModelTrialCase | 实体 | 测试集中单条样本 |
| ModelEvaluationRubric | 值对象 | 调用点评分规则 |
| ModelSelectionPolicy | 值对象 | 选择默认模型的规则 |
| ModelSelectionDecision | 实体 | 选择某模型作为绑定的决策记录 |
| ModelHealthStatus | 值对象 | healthy / degraded / unavailable |

### 16.3 混合式充血模型原则

Model Governance Context 采用混合式充血模型：

```text
模型目录轻量化
模型治理充血化
模型调用基础设施适配器外置
```

设计原因：百炼、火山、哈吉米等供应商可能各有几十到几百个模型。如果把所有模型都塞进 `ModelProvider` 聚合，会形成过大的聚合边界，导致加载、校验、事务和并发都变复杂。

因此采用三层：

| 层 | 对象 | 设计方式 | 说明 |
| --- | --- | --- | --- |
| Registry 层 | ModelCatalog / ModelRegistry / ModelCapability | 轻量目录 | 批量同步和查询几百个模型 |
| Governance 层 | ModelCallPoint / ModelBinding / ModelTrialSession / ModelSelectionDecision | 充血模型 | 承载绑定、评测、选择、预算、质量等业务规则 |
| Runtime 层 | ModelInvocation / ModelBindingSnapshot / ProviderAdapter | 事实与适配 | 运行时只读取绑定快照并记录调用事实 |

充血程度判断：

| 对象 | 模式 | 原因 |
| --- | --- | --- |
| ModelProvider | 半充血 | 管启用、禁用、健康状态、供应商级策略 |
| ModelCapability | 轻充血 | 管能力匹配，如模态、参考图、结构化输出、异步模式 |
| ModelCatalog / ModelRegistry | 偏贫血 | 主要用于模型列表同步、查询、筛选 |
| ModelCallPoint | 充血 | 管业务调用点约束、Schema、预算、质量要求 |
| ModelBinding | 充血 | 管生产绑定校验、启停、替换和快照 |
| WorkflowModelBinding | 充血 | 管 Workflow 级覆盖绑定和历史快照 |
| ModelTrialSession | 充血 | 管批量评测流程、结果汇总和排序 |
| ModelSelectionDecision | 充血 | 管候选淘汰、胜出选择和晋级生产绑定 |
| ModelInvocation | 中等 | 管调用事实、状态、成本、错误、回放依据 |

### 16.4 ModelProvider

`ModelProvider` 表达供应商的生产可用性，不保存真实密钥。

| 字段 | 说明 |
| --- | --- |
| provider_id | 供应商 ID |
| display_name | 展示名称 |
| supported_modalities | 支持 llm / image / video / audio / embedding |
| auth_type | api_key / ak_sk / bearer / internal_gateway |
| enabled | 是否启用 |
| health_status | 健康状态 |
| rate_limit_policy | 限流策略 |
| cost_policy | 成本策略 |
| last_probe_at | 最近探测时间 |

约束：

- 禁止在领域对象中保存 API Key、AK、SK、Token。
- 供应商 disabled 时，其模型不能被新绑定到生产调用点。
- 供应商 unavailable 时，Workflow 不能选择它作为默认执行模型。

### 16.5 ModelCapability

`ModelCapability` 描述具体模型能做什么，是模型绑定校验的依据。

| 字段 | 说明 |
| --- | --- |
| provider_id | 供应商 ID |
| model_id | 模型 ID |
| modality | llm / image / video / audio / embedding |
| supported_call_modes | sync / async_polling / stream |
| output_types | text / image_url / video_url / audio / embedding |
| supports_system_prompt | 是否支持 system prompt |
| supports_structured_output | 是否支持结构化输出 |
| supports_reference_image | 是否支持参考图 |
| supports_multi_image | 是否支持多参考图 |
| supports_seed | 是否支持 seed |
| max_input_tokens | 最大输入 token |
| max_output_tokens | 最大输出 token |
| default_timeout_ms | 默认超时 |
| available | 是否可用 |

约束：

- `ModelBinding` 的 modality 必须被 `ModelCapability` 支持。
- 需要参考图的调用点不能绑定不支持 reference image 的模型。
- 需要结构化输出的调用点不能绑定不支持结构化输出或无法通过 ContractValidator 的模型。
- 异步媒体模型必须声明 `async_polling` 调用模式。

### 16.6 ModelCallPoint 调用点清单

| 调用点 | 模态 | 用途 | 默认 Agent |
| --- | --- | --- | --- |
| story.intent.analysis | LLM | 分析题材、卖点、目标平台 | PlanAgent |
| story.structure.build | LLM | 生成戏剧结构 | PlanAgent |
| story.episode_script.write | LLM | 生成剧本与节拍 | ScriptAgent |
| character.profile.generate | LLM | 生成角色设定 | CharacterDirectorAgent |
| character.visual_bible.generate | LLM | 生成角色视觉圣经 | CharacterDirectorAgent |
| character.reference.image | Image | 生成角色参考图 | ImageDirectorAgent |
| storyboard.shot.build | LLM | 生成 Shot 列表 | StoryboardDirectorAgent |
| shot.prompt.optimize | LLM | 优化单镜头 Prompt | PromptEngineerAgent |
| shot.image.generate | Image | 镜头出图 | ImageDirectorAgent |
| shot.video.generate | Video | 图生视频 | VideoDirectorAgent |
| audio.tts.generate | Audio | 配音 | VoiceDirectorAgent |
| audio.bgm.generate | Audio | 背景音乐 | VoiceDirectorAgent |
| delivery.compose.render | Local | 合成导出 | ComposeAgent |

### 16.7 治理字段

| 字段 | 说明 |
| --- | --- |
| call_point_id | 调用点 ID |
| modality | LLM / Image / Video / Audio / Local |
| purpose | 调用目的 |
| default_model | 默认模型 |
| candidate_models | 候选模型 |
| input_schema | 输入 Schema |
| output_schema | 输出 Schema |
| latency_budget_ms | 延迟预算 |
| cost_budget | 成本预算 |
| retry_policy | 重试策略 |
| quality_metric | 质量指标 |

### 16.8 模型调用记录

每次模型调用必须生成 `ModelInvocation`：

| 字段 | 说明 |
| --- | --- |
| id | 调用记录 ID |
| call_point_id | 调用点 |
| provider | 模型供应商 |
| model_id | 模型 ID |
| input_snapshot | 输入快照 |
| output_snapshot | 输出快照 |
| latency_ms | 耗时 |
| cost | 成本 |
| status | success / failed |
| error_message | 错误信息 |
| created_by_stage_run_id | 来源 StageRun |

### 16.9 模型选择领域规则

`ModelSelectionPolicy` 负责判断某个模型是否能成为调用点默认模型。

必须满足：

- 模型所属 `ModelProvider.enabled = true`。
- 模型所属 `ModelProvider.health_status != unavailable`。
- 模型对应 `ModelCapability.available = true`。
- 模型模态必须匹配 `ModelCallPoint.modality`。
- 模型输出类型必须满足 `ModelCallPoint.output_schema`。
- 结构化输出调用点必须通过 ContractValidator。
- 需要参考图的调用点必须绑定支持参考图的模型。
- 平均成本不能超过 `cost_budget`。
- 平均耗时不能超过 `latency_budget_ms`。
- 成功率必须达到调用点最低要求。
- 质量分必须达到调用点最低要求。

违反任一规则时，不能形成生产 `ModelBinding` 或 `WorkflowModelBinding`。

### 16.10 Probe 与健康状态闭环

`ModelProbeResult` 不是临时调试日志，而是模型健康状态的事实来源。

```text
ModelProbeResult
  -> ModelProvider.health_status
  -> ModelCapability.available
  -> ModelBinding.usable
  -> WorkflowRun 执行前校验
```

Probe 需要记录：

| 字段 | 说明 |
| --- | --- |
| provider_id | 供应商 ID |
| model_id | 模型 ID |
| modality | 模态 |
| request_snapshot | 脱敏后的请求快照 |
| response_snapshot | 脱敏后的响应快照 |
| latency_ms | 耗时 |
| status | success / failed |
| error_category | authentication / rate_limit / schema / timeout / provider_error |
| probed_at | 探测时间 |

### 16.11 领域层与基础设施边界

| 能力 | 所属层 | 说明 |
| --- | --- | --- |
| ModelCatalog / ModelRegistry | Domain/Application | 大规模模型目录同步、查询和筛选，不承载生产绑定规则 |
| ModelProvider | Domain | 供应商可用性和治理状态 |
| ModelCapability | Domain | 模型能力声明和绑定校验依据 |
| ModelCallPoint | Domain | 业务调用点 |
| ModelBinding | Domain | 调用点绑定模型和策略 |
| ModelInvocation | Domain | 模型调用事实 |
| ModelTrialSession | Domain | 批量试用会话 |
| ModelSelectionDecision | Domain | 选择默认模型的决策事实 |
| Provider Adapter | Infrastructure | 具体 HTTP、SDK、签名、轮询 |
| Secret / Credential | Infrastructure | API Key、AK、SK、Token |
| Settings / Config | Infrastructure | 环境变量读取 |

领域层禁止依赖具体模型 SDK、HTTP Client、环境变量和密钥。

## 17. 数据表字段级设计

### 17.1 workflow_runs

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| template_id | varchar | 模板 ID |
| template_version | int | 模板版本 |
| template_snapshot | json | 模板快照 |
| project_id | uuid | 项目 ID |
| episode_id | uuid | 集 ID |
| status | varchar | 状态 |
| current_stage_name | varchar | 当前阶段 |
| started_at | datetime | 开始时间 |
| completed_at | datetime | 完成时间 |
| error_message | text | 错误信息 |

### 17.2 stage_runs

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| workflow_run_id | uuid | 工作流运行 ID |
| stage_name | varchar | 阶段名 |
| status | varchar | 状态 |
| input_snapshot | json | 输入快照 |
| output_snapshot | json | 输出快照 |
| model_binding_snapshot | json | 模型绑定快照 |
| started_at | datetime | 开始时间 |
| completed_at | datetime | 完成时间 |
| error_message | text | 错误信息 |

### 17.3 step_runs

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| stage_run_id | uuid | 阶段运行 ID |
| workflow_run_id | uuid | 工作流运行 ID |
| shot_id | uuid | Shot ID |
| step_name | varchar | 步骤名 |
| status | varchar | 状态 |
| input_snapshot | json | 输入快照 |
| output_snapshot | json | 输出快照 |
| artifact_id | uuid | 产物 ID |
| error_message | text | 错误信息 |

### 17.4 artifacts

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| owner_type | varchar | Project / Episode / Shot / Character |
| owner_id | uuid | 所属对象 ID |
| artifact_type | varchar | text / image / video / audio / subtitle |
| uri | text | 存储地址 |
| metadata | json | 元数据 |
| checksum | varchar | 文件校验 |
| created_by_stage_run_id | uuid | 来源 StageRun |
| created_by_step_run_id | uuid | 来源 StepRun |
| locked | bool | 是否锁定 |
| quality_score | numeric | 质量评分 |
| created_at | datetime | 创建时间 |

### 17.5 model_invocations

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| call_point_id | varchar | 调用点 ID |
| provider | varchar | 供应商 |
| model_id | varchar | 模型 ID |
| input_snapshot | json | 输入快照 |
| output_snapshot | json | 输出快照 |
| latency_ms | int | 耗时 |
| cost | numeric | 成本 |
| status | varchar | 状态 |
| error_message | text | 错误信息 |
| stage_run_id | uuid | 阶段运行 ID |
| step_run_id | uuid | 步骤运行 ID |
| created_at | datetime | 创建时间 |

## 18. 事件与 Outbox 设计

### 18.1 领域事件清单

| 事件 | 触发时机 | 用途 |
| --- | --- | --- |
| ProjectCreated | Project 创建后 | 审计、通知 |
| NovelImported | 小说导入后 | 触发分集计划 |
| EpisodePlanned | 分集计划完成 | 更新进度 |
| WorkflowRunStarted | 工作流启动 | 前端进度 |
| StageRunStarted | 阶段启动 | 前端进度 |
| StageRunCompleted | 阶段完成 | 调度下一阶段 |
| StageRunFailed | 阶段失败 | 告警、重试 |
| ApprovalRequested | 需要审批 | 审批台提醒 |
| ApprovalApproved | 审批通过 | 继续执行 |
| ApprovalRejected | 审批拒绝 | 标记失败或回退 |
| ArtifactLocked | 产物锁定 | 防止覆盖 |
| FinalVideoRendered | 成片生成 | 通知交付 |

### 18.2 事件结构

```json
{
  "event_id": "uuid",
  "event_type": "StageRunCompleted",
  "aggregate_id": "workflow_run_id",
  "aggregate_type": "WorkflowRun",
  "payload": {},
  "occurred_at": "2026-06-09T23:00:00Z"
}
```

### 18.3 outbox_events

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| event_type | varchar | 事件类型 |
| aggregate_id | uuid | 聚合 ID |
| aggregate_type | varchar | 聚合类型 |
| payload | json | 事件内容 |
| status | varchar | pending / published / failed |
| retry_count | int | 重试次数 |
| occurred_at | datetime | 发生时间 |
| published_at | datetime | 发布时间 |

## 19. 测试策略

| 测试类型 | 覆盖范围 | 示例 |
| --- | --- | --- |
| Domain 单元测试 | 聚合行为、状态机、不变量 | Artifact 锁定后不可覆盖 |
| Application 测试 | Command Handler、Use Case | StartWorkflowRunCommand 创建 StageRun |
| Workflow 测试 | 依赖、审批、重跑、恢复 | StageRun 失败后恢复执行 |
| Infrastructure 测试 | Repository、Gateway、Storage | ModelInvocation 持久化 |
| Golden Case 测试 | 固定输入生成稳定结构 | 小说样例生成 Storyboard |
| 回放测试 | 使用 ModelInvocation 快照 | 不调用模型重放输出 |

测试优先级：

- P0：WorkflowRun、StageRun、Artifact、ApprovalGate 状态机。
- P0：Stage 依赖检查与断点续跑。
- P0：Shot 局部重跑与锁定保护。
- P1：模型调用 Fake Client 与回放。
- P1：端到端 MVP 流程。

## 20. 异常、重试、幂等与补偿

### 20.1 错误分类

| 类型 | 示例 | 策略 |
| --- | --- | --- |
| 可重试错误 | 网络超时、模型限流、临时 5xx | 按 retry_policy 重试 |
| 不可重试错误 | 输入 Schema 错误、依赖产物缺失 | StageRun failed |
| 人工拒绝 | 审批驳回、质量不达标 | 回退到指定阶段 |
| 系统取消 | 用户取消、项目归档 | WorkflowRun cancelled |

### 20.2 幂等键设计

| 场景 | 幂等键 |
| --- | --- |
| 启动工作流 | project_id + episode_id + template_id + template_version |
| 执行阶段 | workflow_run_id + stage_name + attempt_no |
| 单 Shot 重跑 | shot_id + step_name + requested_at |
| 模型调用 | stage_run_id/step_run_id + call_point_id + input_hash |
| 产物保存 | owner_type + owner_id + artifact_type + checksum |

### 20.3 补偿策略

- 模型调用失败：记录 `ModelInvocation` failed，不创建有效 Artifact。
- Artifact 上传失败：StageRun 保持 failed，允许重试。
- 审批拒绝：保留候选 Artifact，当前 Shot 不切换引用。
- 合成失败：保留中间视频、音频、字幕资产，重跑 compose。
- 队列任务重复执行：通过幂等键复用已有结果。

## 21. 权限与人工协作设计

| 角色 | 权限 |
| --- | --- |
| Creator | 创建项目、导入小说、启动工作流、提交修改 |
| Director | 审批角色、分镜、镜头、成片，锁定关键产物 |
| Reviewer | 评分、驳回、填写质量意见 |
| Operator | 配置模型调用点、模板、默认参数、查看成本 |
| Admin | 用户、团队、权限、系统配置 |

审批对象：

- 角色设定审批。
- 角色参考图审批。
- Storyboard 审批。
- Shot 图片审批。
- Shot 视频审批。
- FinalVideo 终审。

## 22. 前端工作台实施计划

| 页面 | 核心能力 |
| --- | --- |
| 项目页 | 项目、小说、章节、分集管理 |
| Workflow 运行页 | 阶段进度、日志、失败原因、暂停恢复 |
| 分镜工作台 | Shot 列表、Prompt、图片、视频、重跑 |
| 角色一致性页 | 角色设定、视觉圣经、参考图、锁定 |
| 审批台 | 审批角色、分镜、图片、视频、成片 |
| 模型配置台 | ModelCallPoint、ModelBinding、参数配置 |
| 评测台 | 测试集、模型对比、质量评分、成本统计 |

前端进度事件建议：

```json
{
  "type": "stage.progress",
  "workflow_run_id": "uuid",
  "stage_name": "image_generate",
  "status": "running",
  "progress": 0.42,
  "message": "正在生成第 8 个镜头图片"
}
```

## 23. 非功能要求

| 类型 | 要求 |
| --- | --- |
| 性能 | Shot 图像/视频阶段支持并发，默认并发数由模板控制 |
| 可靠性 | StageRun、StepRun、ModelInvocation 必须可恢复 |
| 可观测性 | 所有阶段记录日志、耗时、错误、模型调用 ID |
| 安全性 | 文件 URI 不直接暴露永久公开地址，接口需要鉴权 |
| 成本控制 | 调用点配置预算、重试上限、并发上限 |
| 存储策略 | 原始上传、生成资产、最终成片分层存储 |
| 数据合规 | 用户上传小说与生成内容需要审计记录 |

## 24. 阶段优先级、工期与风险

| 阶段 | 优先级 | 依赖 | 预计工期 | 主要风险 | MVP 必须 |
| --- | --- | --- | --- | --- | --- |
| 项目骨架与领域内核 | P0 | 无 | 3-5 天 | 聚合边界不清 | 是 |
| Workflow Orchestrator | P0 | 领域内核 | 5-8 天 | 状态机与恢复复杂 | 是 |
| Text Planning Workflow | P0 | Orchestrator、LLMGateway | 5-8 天 | LLM 输出不稳定 | 是 |
| Character Consistency | P0 | Text Planning、ImageGateway | 5-8 天 | 角色一致性质量 | 是 |
| Shot Media Workflow | P0 | Storyboard、角色资产 | 7-12 天 | 生成耗时与成本高 | 是 |
| Audio & Composition | P1 | Shot 视频资产 | 5-10 天 | 合成链路依赖多 | 否 |
| 模型评测与治理 | P1 | ModelInvocation | 5-10 天 | 指标体系不稳定 | 否 |
| 权限与工作台完善 | P1 | 核心 API | 5-10 天 | 前端交互复杂 | 否 |

## 25. 从现有项目迁移策略

迁移原则：先兼容现有概念，再逐步领域化。

迁移步骤：

1. 保留现有 8 阶段名称：`intent`、`structure`、`character`、`storyboard`、`image`、`video`、`audio`、`compose`。
2. 将静态 workflow 配置迁移为 `WorkflowTemplate`。
3. 将模型配置迁移为 `ModelCallPoint` 与 `ModelBinding`。
4. 将现有执行记录迁移为 `WorkflowRun`、`StageRun`、`StepRun`。
5. 将已有中间结果迁移为 `Artifact`。
6. 前端先接入新的 Workflow 查询与执行 API，再逐步替换旧执行接口。
7. 新旧系统并行一段时间，通过相同输入对比产物质量。

兼容映射：

| 旧概念 | 新领域对象 |
| --- | --- |
| workflow static config | WorkflowTemplate |
| workflow execution | WorkflowRun |
| stage execution | StageRun |
| callPoint | ModelCallPoint |
| generated result | Artifact |
| shot image/video task | StepRun |
| manual review | ApprovalGate / QualityReview |

## 26. Agent、HermesAgent 与 Workflow 确定性固化设计

### 26.1 评估结论

当前文档已经把 Agent、Workflow、ModelCallPoint 分开，但还需要进一步强调：Agent 不能作为自由发挥的黑盒入口，必须被 WorkflowTemplate、StageDefinition、Input/Output Contract、Policy、PromptVersion、ModelBinding 等技术结构固定住。否则同一个业务阶段会因为不同 Agent 实现、不同 Prompt、不同模型参数而产生不可追溯、不可复现、不可治理的结果。

确定性设计目标：

- HermesAgent 固定自然语言入口的意图识别、领域对象定位、流程路由和策略守卫。
- Workflow 固定生产顺序和依赖关系。
- Stage 固定业务阶段职责。
- Agent 固定创作策略边界。
- ModelCallPoint 固定模型调用入口。
- Contract 固定输入输出结构。
- Policy 固定审批、重试、缓存、并发、回退规则。
- Snapshot 固定每次运行的模板、Prompt、模型参数和输入输出。

### 26.2 HermesAgent 不直接驱动业务

`HermesAgent` 是用户自然语言入口的轻量领域协调 Agent，不是超级 Agent，也不是创作 Agent。它负责把用户请求翻译成结构化的 `HermesDecision` 或 `StageExecutionRequest`。

它可以做：

- 识别用户意图。
- 定位项目、分集、镜头、产物、运行记录。
- 判断应该进入哪个 Workflow / Stage。
- 组装 `AgentContextPackage`。
- 检查 `AgentPolicy`、`KnowledgePolicy`、`ApprovalPolicy`、`ArtifactLockPolicy`。
- 请求 `StageExecutor` 执行。
- 汇总执行结果并解释给用户。

它不能做：

- 直接写入 `Project`、`Storyboard`、`Artifact` 等聚合。
- 绕过 `WorkflowRun` 状态机推进阶段。
- 绕过 `ApprovalGate` 或锁定规则覆盖产物。
- 自己选择供应商并直接调用业务模型 SDK。
- 让 RAG 脱离 `KnowledgePolicy` 自由检索。

推荐链路：

```text
用户自然语言
  -> HermesAgent
  -> IntentClassifier
  -> EntityResolver
  -> WorkflowRouter
  -> DomainContextBuilder
  -> PolicyGuard
  -> StageExecutor
  -> Bound Agent
  -> ContractValidator
  -> Domain Service
  -> Artifact / StageRun
  -> HermesAgent ResultSummarizer
```

### 26.3 Agent 不直接驱动业务

错误模式：

```text
用户请求 -> Agent 自主判断 -> Agent 自己调用模型 -> Agent 自己决定下一步 -> 直接写入结果
```

问题：

- 执行路径不稳定。
- 中间结果不可审计。
- 失败后难以恢复。
- Prompt 与模型参数不可治理。
- Agent 容易越过领域规则修改产物。

正确模式：

```text
WorkflowTemplate
  -> StageDefinition
  -> StageExecutor
  -> AgentPolicy
  -> ModelCallPoint
  -> ModelInvocation
  -> Contract Validator
  -> Domain Service
  -> Artifact / StageRun
```

Agent 只能在 StageExecutor 内作为“策略执行者”存在，不能拥有 Workflow 控制权，不能直接决定跨阶段流转，不能绕过 ApprovalGate 和 Artifact 锁定规则。

### 26.4 Agent 固化层级

| 固化层 | 固化对象 | 作用 |
| --- | --- | --- |
| HermesAgentPolicy | 意图范围、追问规则、允许路由目标 | 固定自然语言入口边界 |
| WorkflowTemplate | 阶段顺序、依赖、并发 | 固定生产路线 |
| StageDefinition | 阶段职责、输入输出、审批 | 固定业务边界 |
| StageExecutor | 执行入口、事务边界 | 固定执行方式 |
| AgentPolicy | Agent 类型、策略版本、允许动作 | 固定创作行为范围 |
| PromptTemplate | Prompt 版本、变量、输出格式 | 固定提示词结构 |
| ModelCallPoint | 调用点、模型模态、质量指标 | 固定模型入口 |
| ModelBinding | 供应商、模型、参数 | 固定模型选择 |
| ContractValidator | JSON Schema / Pydantic Schema | 固定输入输出结构 |
| Snapshot | 模板、Prompt、模型、输入输出 | 固定可回放证据 |

### 26.5 AgentPolicy 设计

AgentPolicy 是 Agent 可控性的核心。每个 Stage 必须绑定一个 AgentPolicy，而不是只绑定一个 Agent 名称。

建议字段：

| 字段 | 说明 |
| --- | --- |
| policy_id | 策略 ID |
| policy_version | 策略版本 |
| agent_type | Agent 类型 |
| stage_name | 所属 Stage |
| allowed_actions | 允许动作 |
| forbidden_actions | 禁止动作 |
| prompt_template_id | Prompt 模板 ID |
| output_schema | 输出 Schema |
| max_iterations | 最大内部迭代次数 |
| tool_allowlist | 允许调用的工具 |
| model_call_points | 允许使用的模型调用点 |
| quality_gate | 质量门禁 |

示例：

```yaml
policy_id: storyboard_director_v1
policy_version: 1
agent_type: StoryboardDirectorAgent
stage_name: storyboard
allowed_actions:
  - generate_shot_list
  - rewrite_shot_prompt
  - estimate_duration
forbidden_actions:
  - call_image_model
  - update_final_video
  - bypass_approval
prompt_template_id: storyboard_prompt_v3
output_schema: StoryboardOutputSchema
max_iterations: 2
tool_allowlist:
  - llm.generate_structured_json
model_call_points:
  - storyboard.shot.build
quality_gate:
  min_shot_count: 6
  max_total_duration_sec: 75
```

### 26.6 StageDefinition 固定 Agent

StageDefinition 必须显式声明 AgentPolicy、PromptTemplate、ModelCallPoint 和 Contract。

```yaml
stage_name: storyboard
stage_type: EPISODE_LEVEL
executor: StoryboardStageExecutor
agent_policy_id: storyboard_director_v1
input_contract: StoryboardInputSchema
output_contract: StoryboardOutputSchema
model_call_points:
  - storyboard.shot.build
approval_policy:
  mode: manual
  gate: storyboard_review
retry_policy:
  max_attempts: 2
cache_policy:
  reuse_when_input_hash_match: true
snapshot_policy:
  snapshot_prompt: true
  snapshot_model_binding: true
  snapshot_input_output: true
```

这意味着 Storyboard 阶段即使内部使用 Agent，也只能在固定的阶段、固定的输入、固定的输出、固定的模型调用点和固定的审批策略内运行。

### 26.7 HermesAgent、Workflow Agent 与 Creative Agent 分离

系统中应区分四类 Agent：

| 类型 | 职责 | 是否允许创作 | 是否允许控制流程 |
| --- | --- | --- | --- |
| HermesAgent | 理解用户意图、定位领域对象、路由 Workflow / Stage、组装上下文、解释结果 | 否 | 有限，只能请求执行 |
| WorkflowAgent | 解释模板、检查依赖、调度 Stage、处理恢复 | 否 | 是，但只能按模板 |
| CreativeAgent | 完成剧本、角色、分镜、Prompt 等创作任务 | 是 | 否 |
| ReviewAgent | 质量检查、评分、发现问题 | 有限 | 否 |
| OperatorAgent | 推荐模型、分析成本、评测结果 | 否 | 否 |

`HermesAgent` 站在用户入口处，但不能直接调度所有事情。它只能产生受控的执行计划，真正执行由 `WorkflowAgent`、`StageExecutor` 和绑定的领域 Agent 完成。

WorkflowAgent 不能写业务产物，只能调度 StageRun。CreativeAgent 不能调度下一阶段，只能返回符合 Contract 的结构化输出。

### 26.8 确定性执行流程图

```mermaid
flowchart TB
  User[用户自然语言]
  Hermes[HermesAgent]
  Intent[IntentClassifier]
  Resolver[EntityResolver]
  Router[WorkflowRouter]
  Guard[PolicyGuard]
  Start[StartWorkflowRunCommand]
  Template[WorkflowTemplate Snapshot]
  StageDef[StageDefinition]
  Policy[AgentPolicy Snapshot]
  Input[Build Input Snapshot]
  ValidateInput{Input Contract Valid?}
  Executor[StageExecutor]
  Agent[Bound Agent]
  Prompt[PromptTemplate Snapshot]
  MCP[ModelCallPoint]
  Binding[ModelBinding Snapshot]
  Invoke[ModelInvocation]
  ValidateOutput{Output Contract Valid?}
  DomainApply[Domain Service Apply Result]
  Artifact[Artifact / StageRun Output]
  Approval{Approval Required?}
  Done[Complete StageRun]
  Fail[Fail StageRun]

  User --> Hermes --> Intent --> Resolver --> Router --> Guard --> Start
  Start --> Template --> StageDef --> Policy --> Input --> ValidateInput
  ValidateInput -->|否| Fail
  ValidateInput -->|是| Executor --> Agent --> Prompt --> MCP --> Binding --> Invoke --> ValidateOutput
  ValidateOutput -->|否| Fail
  ValidateOutput -->|是| DomainApply --> Artifact --> Approval
  Approval -->|是| Done
  Approval -->|否| Done
  Done --> Hermes
  Fail --> Hermes
```

这张图强调：`HermesAgent` 在 Workflow 之前完成理解和派工，进入执行后必须服从 Workflow、StageDefinition、AgentPolicy、ModelCallPoint、Contract 和 DomainService。

### 26.9 快照与回放要求

每次 StageRun 必须保存以下快照：

| 快照 | 用途 |
| --- | --- |
| workflow_template_snapshot | 回放历史 Workflow 路线 |
| stage_definition_snapshot | 回放阶段配置 |
| agent_policy_snapshot | 回放 Agent 行为边界 |
| prompt_template_snapshot | 回放 Prompt 内容 |
| model_binding_snapshot | 回放模型与参数 |
| input_snapshot | 回放输入 |
| output_snapshot | 回放输出 |
| validation_result_snapshot | 排查结构化输出失败 |

回放模式分两种：

- dry replay：不调用模型，只使用 `ModelInvocation.output_snapshot` 重放领域写入。
- live replay：使用相同 Prompt、模型绑定和输入再次调用模型，用于对比模型稳定性。

### 26.10 Agent 输出必须结构化

Agent 输出不得直接以自然语言进入领域对象。所有 Agent 输出必须通过 ContractValidator。

示例：

```json
{
  "storyboard_id": "uuid",
  "version": 1,
  "shots": [
    {
      "index": 1,
      "duration_sec": 4,
      "scene_desc": "女主在雨夜巷口回头",
      "characters": ["female_lead"],
      "shot_size": "medium_close_up",
      "camera_move": "slow_push_in",
      "emotion": "suspense",
      "dialogue": "你终于来了。",
      "image_prompt": "...",
      "video_prompt": "..."
    }
  ]
}
```

ContractValidator 负责检查：

- 必填字段是否存在。
- 枚举值是否合法。
- Shot 时长是否在范围内。
- Shot index 是否连续。
- characters 是否能映射到已存在 Character。
- Prompt 是否包含必要角色一致性引用。

### 26.11 确定性与创造性的边界

系统不是消灭创造性，而是把创造性限制在可治理的边界内。

| 区域 | 是否确定 | 说明 |
| --- | --- | --- |
| Workflow 顺序 | 必须确定 | 由模板固定 |
| Stage 输入输出 | 必须确定 | 由 Contract 固定 |
| Agent 可用工具 | 必须确定 | 由 AgentPolicy 固定 |
| 模型调用点 | 必须确定 | 由 ModelCallPoint 固定 |
| Prompt 结构 | 必须确定 | 由 PromptTemplate 固定 |
| 模型采样结果 | 不完全确定 | 通过参数、seed、候选、评分治理 |
| 创意表达 | 允许变化 | 但必须通过输出 Schema 与质量门禁 |

### 26.12 新增数据表

#### agent_policies

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| policy_id | varchar | 策略 ID |
| policy_version | int | 策略版本 |
| agent_type | varchar | Agent 类型 |
| stage_name | varchar | 所属阶段 |
| allowed_actions | json | 允许动作 |
| forbidden_actions | json | 禁止动作 |
| prompt_template_id | varchar | Prompt 模板 |
| output_schema | json | 输出 Schema |
| max_iterations | int | 最大迭代次数 |
| tool_allowlist | json | 工具白名单 |
| model_call_points | json | 允许调用点 |
| enabled | bool | 是否启用 |

#### prompt_templates

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | uuid | 主键 |
| template_id | varchar | Prompt 模板 ID |
| version | int | 版本 |
| stage_name | varchar | 所属阶段 |
| content | text | Prompt 内容 |
| variables | json | 变量定义 |
| output_schema | json | 输出 Schema |
| enabled | bool | 是否启用 |

### 26.13 新增 API

| API | 用途 |
| --- | --- |
| GET /agent-policies | 查询 AgentPolicy |
| POST /agent-policies | 创建 AgentPolicy |
| PUT /agent-policies/{policy_id}/versions/{version} | 更新指定策略版本 |
| POST /agent-policies/{policy_id}/versions/{version}/enable | 启用策略版本 |
| GET /prompt-templates | 查询 PromptTemplate |
| POST /prompt-templates | 创建 PromptTemplate |
| POST /stage-runs/{stage_run_id}/dry-replay | 基于快照干跑回放 |
| POST /stage-runs/{stage_run_id}/live-replay | 基于快照真实回放 |

### 26.14 实施优先级调整

原阶段二 Workflow Orchestrator 中必须提前加入 Agent 固化能力：

- StageDefinition 必须绑定 `agent_policy_id`。
- StageExecutor 必须从 AgentPolicy 创建 Agent。
- StageRun 必须保存 AgentPolicy、PromptTemplate、ModelBinding 快照。
- ModelInvocation 必须引用 AgentPolicy 版本。
- ContractValidator 必须在模型调用前后执行。

MVP 中必须纳入：

- `agent_policies` 表。
- `prompt_templates` 表。
- StageDefinition 绑定 AgentPolicy。
- StageRun 快照 AgentPolicy。
- Agent 输出结构化校验。

## 27. 导演语言与分镜领域模型

### 27.1 补充原因

漫剧生成不能只把剧本切成 Shot 列表。专业生产中，Storyboard 必须表达导演语言：场次、景别、机位、运动、表演、节奏、转场、构图和连续性。否则系统只能生成“图片集合”，无法生成具有镜头叙事和情绪推进的漫剧。

### 27.2 Storyboard 聚合扩展

建议结构：

```text
Storyboard
  -> Scene
  -> Shot
  -> CameraPlan
  -> PerformancePlan
  -> CompositionPlan
  -> LightingPlan
  -> RhythmPlan
  -> DialogueLine
  -> ContinuityRule
```

### 27.3 新增领域对象

| 对象 | 类型 | 说明 |
| --- | --- | --- |
| Scene | 实体 | 场次，承载地点、时间、角色、戏剧目标 |
| Shot | 实体 | 镜头，最小创作与重跑单元 |
| CameraPlan | 值对象 | 景别、机位、镜头运动 |
| PerformancePlan | 值对象 | 角色动作、表情、情绪、表演节奏 |
| CompositionPlan | 值对象 | 构图、主体位置、前中后景 |
| LightingPlan | 值对象 | 光线、色温、氛围、明暗关系 |
| RhythmPlan | 值对象 | 镜头时长、停顿、转场节奏 |
| ContinuityRule | 值对象 | 连续性约束 |
| VisualStyleGuide | 值对象 | 全片画风规范 |

### 27.4 Shot 字段扩展

| 字段 | 说明 |
| --- | --- |
| scene_id | 所属场次 |
| shot_index | 镜头序号 |
| duration_sec | 镜头时长 |
| dramatic_purpose | 镜头戏剧目的 |
| shot_size | 景别 |
| camera_angle | 机位角度 |
| camera_movement | 镜头运动 |
| action_in | 承接前一镜头的动作入口 |
| action_out | 留给后一镜头的动作出口 |
| emotion_in | 情绪入口 |
| emotion_out | 情绪出口 |
| dialogue_lines | 台词 |
| composition_plan | 构图计划 |
| lighting_plan | 光线计划 |
| continuity_tags | 连续性标签 |

### 27.5 导演语言枚举

| 维度 | 示例 |
| --- | --- |
| 景别 | extreme_wide / wide / medium / close_up / extreme_close_up |
| 机位 | eye_level / low_angle / high_angle / over_shoulder / pov |
| 镜头运动 | static / push_in / pull_out / pan / tilt / tracking / handheld |
| 转场 | cut / fade / whip_pan / match_cut / flashback |
| 情绪 | suspense / romance / anger / fear / relief / shock |
| 节奏 | fast / normal / slow / pause / beat_hold |

## 28. 连续性治理设计

### 28.1 连续性问题

AI 漫剧生产中，质量失败通常不是单个镜头，而是镜头之间不连续：角色变脸、服装变化、场景漂移、光线跳变、动作接不上、情绪断裂、镜头跳轴。

连续性必须成为领域规则，而不是靠 Prompt 临时描述。

### 28.2 Continuity Context

建议新增 `ContinuityContext`，可放在 Storyboard Context 内，也可独立成上下文。

核心对象：

| 对象 | 说明 |
| --- | --- |
| ContinuityRuleSet | 连续性规则集合 |
| SceneContinuity | 场次连续性 |
| CharacterContinuity | 角色连续性 |
| CostumeContinuity | 服装连续性 |
| LocationContinuity | 地点连续性 |
| LightingContinuity | 光线连续性 |
| ActionContinuity | 动作连续性 |
| EmotionContinuity | 情绪连续性 |

### 28.3 连续性规则

| 维度 | 规则 |
| --- | --- |
| 角色 | 同一角色必须引用同一 CharacterVisualBible 和 ReferenceAsset |
| 服装 | 同一 Scene 内 Costume 必须一致，除非剧情标记换装 |
| 地点 | 同一 Scene 使用同一 LocationBible |
| 光线 | 同一 Scene 使用同一 LightingPlan |
| 动作 | 后一 Shot 的 action_in 必须承接前一 Shot 的 action_out |
| 情绪 | emotion_in 必须承接上一镜头 emotion_out |
| 轴线 | 对话镜头必须遵守 180 度轴线规则 |
| 道具 | 关键 Prop 的位置和状态必须连续 |

### 28.4 连续性检查流程

```mermaid
flowchart TB
  Storyboard[Storyboard]
  BuildContext[构建 ContinuityContext]
  CheckScene[检查 Scene 连续性]
  CheckCharacter[检查角色 / 服装 / 道具]
  CheckAction[检查动作与情绪承接]
  CheckCamera[检查轴线与镜头方向]
  Report[ContinuityReport]
  Pass{是否通过}
  Revise[生成修改建议]
  Approve[进入审批]

  Storyboard --> BuildContext --> CheckScene --> CheckCharacter --> CheckAction --> CheckCamera --> Report --> Pass
  Pass -->|是| Approve
  Pass -->|否| Revise --> Storyboard
```

### 28.5 ContinuityReport

| 字段 | 说明 |
| --- | --- |
| report_id | 报告 ID |
| storyboard_id | 分镜 ID |
| shot_id | 问题镜头 |
| severity | low / medium / high / blocking |
| issue_type | character / costume / location / action / emotion / camera_axis |
| description | 问题描述 |
| suggested_fix | 修改建议 |
| blocking | 是否阻塞下游生成 |

## 29. 多候选生成与导演选择机制

### 29.1 补充原因

真实漫剧生产不会一次生成一个结果就采用。合理流程是生成多个候选，自动评分初筛，再由导演选择并锁定采用。

### 29.2 新增领域对象

| 对象 | 类型 | 说明 |
| --- | --- | --- |
| CandidateSet | 聚合根 | 某次生成产生的候选集合 |
| CandidateArtifact | 实体 | 候选产物，引用 Artifact |
| SelectionDecision | 实体 | 导演选择决策 |
| RejectReason | 值对象 | 淘汰原因 |
| AutoQualityScore | 值对象 | 自动评分结果 |

### 29.3 候选生成流程

```mermaid
flowchart TB
  Start[生成请求]
  BuildPrompt[构建 Prompt / Seed / 参数]
  GenerateN[生成 N 个候选]
  SaveSet[保存 CandidateSet]
  AutoScore[自动质量评分]
  Filter[过滤明显失败候选]
  DirectorSelect[导演选择]
  Lock[锁定选中 Artifact]
  Bind[绑定到 Shot]
  Reject[记录 RejectReason]

  Start --> BuildPrompt --> GenerateN --> SaveSet --> AutoScore --> Filter --> DirectorSelect
  DirectorSelect -->|选中| Lock --> Bind
  DirectorSelect -->|淘汰| Reject
```

### 29.4 SelectionDecision 字段

| 字段 | 说明 |
| --- | --- |
| id | 决策 ID |
| candidate_set_id | 候选集合 ID |
| selected_artifact_id | 选中产物 |
| rejected_artifact_ids | 淘汰产物 |
| decision_by | 决策人 |
| decision_reason | 选择原因 |
| preserve_constraints | 后续重跑要保留的约束 |
| created_at | 决策时间 |

### 29.5 适用 Stage

| Stage | 候选策略 |
| --- | --- |
| reference_image | 每个角色生成 4-8 个候选 |
| image_generate | 每个 Shot 生成 2-4 个候选 |
| video_generate | 重点镜头生成 2 个候选，普通镜头 1 个 |
| bgm | 按情绪生成 2-3 个候选 |
| compose | 可以生成不同节奏版本 |

## 30. AgentContextPackage 与 ChangeSet 设计

### 30.1 AgentContextPackage

Agent 不能自由读取全局数据，必须由 StageExecutor 构建固定上下文包。

| 字段 | 说明 |
| --- | --- |
| project_context | 项目、题材、平台 |
| episode_context | 当前集信息、目标时长 |
| story_context | 剧本、节拍、情绪曲线 |
| character_context | 角色设定、视觉圣经、参考图 |
| world_context | 世界观、地点、道具、服装 |
| style_context | 画风、镜头语言、色彩规范 |
| continuity_context | 连续性约束 |
| stage_input | 当前 Stage 输入 |
| constraints | 成本、时长、格式、平台约束 |

上下文包必须进入 `input_snapshot`，用于回放与审计。

### 30.2 ChangeSet

Agent 不直接修改领域对象，只提出变更集，由 Domain Service 应用。

```text
Agent Output
  -> ProposedChangeSet
  -> ContractValidator
  -> DomainService.apply(change_set)
  -> Aggregate emits events
```

### 30.3 ProposedChangeSet 字段

| 字段 | 说明 |
| --- | --- |
| change_set_id | 变更集 ID |
| target_aggregate_type | 目标聚合类型 |
| target_aggregate_id | 目标聚合 ID |
| operations | 变更操作列表 |
| reason | 变更原因 |
| generated_by_agent_policy | AgentPolicy 版本 |
| source_stage_run_id | 来源 StageRun |
| requires_approval | 是否需要审批 |

### 30.4 变更操作类型

| 操作 | 说明 |
| --- | --- |
| add_scene | 新增场次 |
| add_shot | 新增镜头 |
| update_shot_prompt | 更新镜头 Prompt |
| attach_artifact | 绑定产物 |
| update_character_profile | 更新角色设定 |
| update_visual_bible | 更新视觉圣经 |
| lock_artifact | 锁定产物 |
| mark_for_rerun | 标记重跑 |

### 30.5 ChangeSet 审批

高风险 ChangeSet 必须审批：

- 修改角色视觉身份。
- 删除或重排大量 Shot。
- 替换已锁定 Artifact。
- 修改成片版本。
- 修改平台导出规格。

## 31. 并发控制与任务调度设计

### 31.1 并发风险

| 风险 | 后果 |
| --- | --- |
| 重复执行同一 StageRun | 重复扣费、重复产物 |
| 多人同时重跑同一 Shot | 产物引用错乱 |
| 后台任务晚返回 | 覆盖新的人工选择 |
| 锁定后任务返回 | 覆盖 locked Artifact |
| 模型供应商限流 | 大面积失败 |

### 31.2 控制策略

| 策略 | 说明 |
| --- | --- |
| 乐观锁 | 聚合表增加 version 字段 |
| 分布式锁 | workflow_run_id / shot_id 维度加锁 |
| 幂等键 | 防止重复任务写入 |
| 当前版本检查 | 后台任务返回时检查 StageRun 是否仍有效 |
| locked 检查 | 写入前检查 Artifact / Shot 是否锁定 |
| 队列限流 | 按模型供应商、项目、用户限流 |

### 31.3 队列设计

| 队列 | 任务 | 优先级 | 并发建议 |
| --- | --- | --- | --- |
| workflow_queue | 调度 StageRun | 高 | 低并发，高可靠 |
| llm_queue | 剧本、分镜、Prompt | 中 | 中并发 |
| image_queue | 角色图、分镜图 | 高 | 按供应商限流 |
| video_queue | 图生视频 | 高 | 低并发，强限流 |
| audio_queue | TTS、BGM | 中 | 中并发 |
| compose_queue | 合成导出 | 中 | 低并发 |
| review_queue | 自动质量检查 | 低 | 可延迟 |

### 31.4 后台任务完成写入流程

```mermaid
flowchart TB
  Done[模型任务完成]
  Load[加载 StageRun / StepRun]
  CheckCurrent{是否当前有效版本}
  CheckLock{目标 Shot / Artifact 是否锁定}
  Save[保存 Artifact]
  Bind[绑定到目标对象]
  Event[发布事件]
  Drop[丢弃晚返回结果或保存为候选]

  Done --> Load --> CheckCurrent
  CheckCurrent -->|否| Drop
  CheckCurrent -->|是| CheckLock
  CheckLock -->|是| Drop
  CheckLock -->|否| Save --> Bind --> Event
```

## 32. 质量评分体系

### 32.1 QualityMetric

| 维度 | 说明 | 适用对象 |
| --- | --- | --- |
| character_consistency | 角色脸、服装、发型是否一致 | image / video |
| style_consistency | 是否符合全片画风 | image / video |
| composition_quality | 构图是否合理 | image |
| motion_stability | 视频运动是否稳定 | video |
| face_quality | 脸部是否崩坏 | image / video |
| hand_quality | 手部是否异常 | image / video |
| text_artifact | 是否出现错误文字 | image / video |
| story_relevance | 是否符合剧情和镜头目的 | all |
| emotion_accuracy | 情绪是否准确 | image / video / audio |
| audio_naturalness | 配音自然度 | audio |
| platform_fit | 是否适合目标平台 | final_video |

### 32.2 评分来源

| 来源 | 说明 |
| --- | --- |
| auto_score | 自动模型评分 |
| reviewer_score | 审核员评分 |
| director_score | 导演评分 |
| audience_proxy_score | 模拟用户吸引力评分 |

### 32.3 质量门禁

| Stage | 通过条件 |
| --- | --- |
| reference_image | character_consistency >= 0.8 且 face_quality >= 0.75 |
| image_generate | story_relevance >= 0.75 且 style_consistency >= 0.75 |
| video_generate | motion_stability >= 0.7 且 character_consistency >= 0.75 |
| tts | audio_naturalness >= 0.75 且 emotion_accuracy >= 0.7 |
| compose | platform_fit >= 0.8 且无 blocking issue |

## 33. 世界观、场景、道具与服装资产设计

### 33.1 补充原因

角色一致性只是漫剧一致性的一部分。专业生产还需要地点、服装、道具、世界观规则，否则镜头间场景和物件会漂移。

### 33.2 新增对象

| 对象 | 类型 | 说明 |
| --- | --- | --- |
| WorldBible | 聚合根 | 世界观视觉和叙事规则 |
| Location | 实体 | 地点，如雨夜巷口、皇宫大殿 |
| LocationBible | 值对象 | 地点视觉设定 |
| Costume | 实体 | 角色服装 |
| Prop | 实体 | 关键道具 |
| SceneStyle | 值对象 | 场景风格 |
| ColorPalette | 值对象 | 色彩规范 |

### 33.3 Prompt 引用规则

ShotPrompt 必须引用：

- `CharacterVisualBible`
- `CharacterReferenceAsset`
- `LocationBible`
- `Costume`
- `Prop`
- `VisualStyleGuide`
- `ContinuityContext`

## 34. MVP-0 与 MVP-1 拆分

### 34.1 MVP-0：纯文本 DDD + Workflow

目标：验证 DDD 架构、Workflow 确定性和 Agent 固化机制。

范围：

```text
Project
  -> NovelImport
  -> Episode
  -> intent
  -> structure
  -> episode_script
  -> storyboard
  -> ContinuityReport
  -> ApprovalGate
```

必须交付：

- WorkflowRun 可执行。
- StageRun 可恢复。
- AgentPolicy 可固定 Agent。
- PromptTemplate 可快照。
- ContractValidator 可验证输出。
- Storyboard 可人工审批。
- ContinuityReport 可生成。

### 34.2 MVP-1：角色 + 单 Shot 图片

目标：验证视觉一致性、多候选、导演选择、锁定保护和局部重跑。

范围：

```text
CharacterVisualBible
  -> reference_image
  -> shot_prompt
  -> image_candidate_set
  -> quality_review
  -> selection_decision
  -> artifact_lock
```

必须交付：

- 角色视觉圣经。
- 角色参考图候选生成。
- 单 Shot 图片候选生成。
- 自动评分与人工选择。
- Artifact 锁定。
- Shot 局部重跑。
- ModelInvocation 成本与耗时记录。

### 34.3 MVP 收敛原则

- MVP-0 不接视频模型。
- MVP-0 不接合成链路。
- MVP-1 只做图片，不做视频。
- 所有生成结果必须结构化保存。
- 所有人工决策必须形成领域对象。

## 35. 漫剧经验知识库与 RAG 实施设计

### 35.1 目标

将已有的图片、PDF、Word、视频、Prompt 笔记、失败案例、导演复盘、成片案例等漫剧生产经验，沉淀为可检索、可引用、可复用的知识库。

RAG 不替代 DDD，也不替代 Workflow。RAG 是 `Knowledge Context`，用于为 Agent、PromptTemplate、QualityReview、ModelCallPoint 和 Workflow Stage 提供专业经验依据。

核心目标：

```text
经验资料 -> KnowledgeSource -> KnowledgeChunk / KnowledgeAsset -> 检索 -> AgentContextPackage -> StageRun / KnowledgeUsage -> 新经验反哺知识库
```

### 35.2 新增限界上下文

新增 `Knowledge Context`。

职责：

- 管理原始经验资料。
- 解析 PDF、Word、图片、视频、音频、Markdown、表格。
- 生成文本、图片、多模态向量。
- 维护标签、版权、权限、审核状态。
- 为 Workflow Stage 提供受控检索。
- 记录知识被哪个 Agent、哪个 Stage、哪个 Prompt 使用。
- 将生产过程中的优质产物和失败案例反哺为知识。

### 35.3 核心对象到数据表映射

| 领域对象 | 类型 | 建议表 | 说明 |
| --- | --- | --- | --- |
| KnowledgeSource | 聚合根 | knowledge_sources | 原始资料，如 PDF、Word、图片、视频 |
| KnowledgeChunk | 实体 | knowledge_chunks | 语义切块后的知识片段 |
| KnowledgeAsset | 实体 | knowledge_assets | 图片、视频、音频、Prompt 等资产 |
| KnowledgeTag | 值对象 | knowledge_tags | 题材、镜头、情绪、质量问题等标签 |
| KnowledgeEmbedding | 值对象 | knowledge_embeddings | 向量索引引用 |
| KnowledgeCitation | 值对象 | knowledge_citations | 来源、页码、时间码、截图坐标 |
| KnowledgeUsage | 实体 | knowledge_usages | Stage / Agent 使用知识记录 |
| KnowledgeReview | 实体 | knowledge_reviews | 知识审核与可用性判断 |
| KnowledgePolicy | 聚合根 | knowledge_policies | Stage 检索策略 |
| CaseStudy | 聚合根 | case_studies | 完整作品案例复盘 |
| FailureCase | 聚合根 | failure_cases | 失败案例与修复方案 |

### 35.4 资料入库 Workflow

```mermaid
flowchart TB
  Upload[上传 PDF / Word / 图片 / 视频]
  Source[创建 KnowledgeSource]
  Parse[解析文本 / OCR / 抽帧 / 表格]
  Normalize[清洗与格式化]
  Chunk[生成 KnowledgeChunk]
  Tag[自动标签 + 人工标签]
  Embed[生成文本 / 图像 Embedding]
  Review[KnowledgeReview 审核]
  Index[写入关键词索引 / 向量索引]
  Ready[进入可检索知识库]

  Upload --> Source --> Parse --> Normalize --> Chunk --> Tag --> Embed --> Review --> Index --> Ready
```

### 35.5 KnowledgePolicy 固定检索

RAG 必须和 Agent 一样被 Workflow 固定。每个 Stage 只能按 `KnowledgePolicy` 检索知识，不能让 Agent 自由搜索全库。

示例：

```yaml
stage_name: storyboard
knowledge_policy_id: storyboard_rag_v1
query_templates:
  - "{genre} {emotion} 开场钩子 分镜 节奏"
  - "{scene_type} {characters} 对话镜头 构图"
filters:
  stage: storyboard
  approved_only: true
  visibility: project_or_team
top_k: 5
citation_required: true
allowed_source_types:
  - pdf
  - word
  - image
  - case_study
```

### 35.6 AgentContextPackage 扩展

`AgentContextPackage` 增加 `knowledge_context`。

```text
AgentContextPackage
  -> project_context
  -> episode_context
  -> story_context
  -> character_context
  -> world_context
  -> continuity_context
  -> knowledge_context
  -> stage_input
  -> constraints
```

`knowledge_context` 包含：

- retrieved_chunks
- retrieved_assets
- citations
- relevance_scores
- usage_rules
- forbidden_usage_notes

### 35.7 多模态检索

| 检索类型 | 用途 |
| --- | --- |
| 关键词检索 | 查模型名、项目名、Prompt 片段 |
| 向量检索 | 找语义相似经验 |
| 标签过滤 | 限定题材、阶段、镜头类型、质量问题 |
| 以图搜图 | 找相似构图、角色、服装、画风 |
| 视频时间码检索 | 找某段镜头、节奏、表演参考 |
| 混合检索 | 关键词 + 向量 + 标签 + 权限综合排序 |

### 35.8 失败案例沉淀

失败案例必须结构化保存。

| 字段 | 说明 |
| --- | --- |
| failure_type | 失败类型 |
| stage_name | 发生阶段 |
| input_prompt | 输入 Prompt |
| model_binding | 模型与参数 |
| bad_artifact_id | 失败产物 |
| root_cause | 根因分析 |
| fix_strategy | 修复策略 |
| fixed_artifact_id | 修复后产物 |
| reviewer_notes | 人工复盘 |

常见失败类型：

- character_drift：角色漂移。
- style_drift：画风漂移。
- bad_hands：手部异常。
- face_collapse：脸崩。
- motion_jitter：视频抖动。
- camera_axis_error：跳轴。
- continuity_break：连续性断裂。
- prompt_overload：Prompt 过载。

### 35.9 新增 API

| API | 用途 |
| --- | --- |
| POST /knowledge-sources | 上传知识来源 |
| GET /knowledge-sources | 查询知识来源 |
| POST /knowledge-sources/{id}/ingest | 解析并入库 |
| POST /knowledge-search | 混合检索 |
| POST /knowledge-assets/search-by-image | 以图搜图 |
| POST /knowledge-reviews | 审核知识片段 |
| GET /knowledge-policies | 查询知识策略 |
| POST /knowledge-policies | 创建知识策略 |
| GET /stage-runs/{id}/knowledge-usages | 查询阶段知识引用 |
| POST /artifacts/{id}/promote-to-knowledge | 将产物沉淀为知识 |

### 35.10 权限、版权与脱敏

知识库必须记录资料权限和版权。

| 字段 | 说明 |
| --- | --- |
| visibility | private / team / project / public |
| license_type | 自有 / 授权 / 参考 / 禁止商用 |
| copyright_owner | 权利归属 |
| allowed_usage | 可检索 / 可生产参考 / 可训练 / 禁止外发 |
| redaction_status | 是否已脱敏 |
| sensitive_level | 敏感级别 |

未审核、无权限、版权不清晰的知识不能进入生产 Workflow。

### 35.11 MVP 拆分

MVP-0：文档知识库。

- 上传 PDF、Word、Markdown、TXT。
- 文本抽取。
- 语义切块。
- 标签与审核。
- 向量检索。
- 在 storyboard / shot_prompt 阶段注入知识。

MVP-1：图片案例知识库。

- 上传图片。
- OCR。
- 图片标签。
- 图像 embedding。
- 以图搜图。
- 失败图复盘。
- 给 image_generate 阶段提供参考图和负面案例。

MVP-2：视频案例知识库。

- 上传视频。
- 抽帧。
- 字幕识别。
- 时间码索引。
- 镜头片段检索。
- 给 storyboard / video_generate / compose 阶段提供参考。

## 36. 13-nextgen 现有接口、MySQL 与模型试用迁移设计

### 36.1 补充目标

`13-nextgen-manju` 已经存在一套可运行的 Next.js API、MySQL 记录表、模型试用页和工作流模型配置能力。进入 `14dddmanju` Python DDD 开发时，不应简单丢弃这些能力，而应领域化迁移为 `ModelTrial Context` 与 `Model Governance` 的一部分。

补充目标：

- 梳理现有 API 与调用方式。
- 将现有 MySQL 表迁移为 DDD 中的模型试用、模型评测和工作流模型绑定能力。
- 支持“某个调用点批量测试多个模型，选出最优模型”。
- 支持“某个模型对某个接口一对一调试”。
- 支持把试用结果保存为 `ModelInvocation`、`ModelTrialSession`、`ModelTrialResult`、`ModelBinding`。
- 支持把试用评分结果一键写入 Workflow 的默认模型配置。

### 36.2 现有 MySQL 访问方式

`13-nextgen-manju` 使用 `mysql2/promise` 建立 MySQL 连接池，并通过 `query()`、`execute()` 两个函数访问数据库。

现有环境变量：

| 变量 | 说明 |
| --- | --- |
| MYSQL_HOST | MySQL 主机 |
| MYSQL_PORT | MySQL 端口 |
| MYSQL_USER | MySQL 用户 |
| MYSQL_PASSWORD | MySQL 密码 |
| MYSQL_DATABASE | 数据库名 |

迁移要求：

- Python 版本使用 SQLAlchemy 2.x + Alembic 管理表结构。
- 保留现有表结构语义，但改为 Repository / UnitOfWork 管理。
- 不在 Domain 层读取环境变量。
- 不在 Domain 层直接执行 SQL。
- 所有数据库访问必须通过 Repository Port。

### 36.3 现有模型试用相关表

现有 `13-nextgen-manju` 已有三类核心表能力。

#### model_trial_sessions

用途：记录一次模型试用会话。

| 字段 | 说明 |
| --- | --- |
| id | 会话 ID |
| call_point_id | 调用点 ID |
| call_point_label | 调用点展示名称 |
| modality | llm / image / video / audio |
| input_text | 试用输入 |
| model_ids | 本次参与测试的模型列表 |
| created_at | 创建时间 |

#### model_trial_results

用途：记录每个模型在一次试用会话中的输出、耗时、成本和评分。

| 字段 | 说明 |
| --- | --- |
| id | 结果 ID |
| session_id | 试用会话 ID |
| model_id | 模型 ID |
| platform | 平台，如 bailian / aipro / southgrid / jimeng / fish |
| output | 模型输出文本或 URL |
| output_type | text / image / video / audio |
| latency_ms | 耗时 |
| cost_cny | 成本 |
| quality_score | 质量评分 |
| prompt_tokens | 输入 token |
| completion_tokens | 输出 token |
| raw_response | 原始响应或评分明细 |
| error | 错误信息 |
| created_at | 创建时间 |

#### workflow_model_configs

用途：记录某个 Workflow 的某个调用点使用哪个模型。

| 字段 | 说明 |
| --- | --- |
| workflow_id | 工作流 ID |
| call_point_id | 调用点 ID |
| model_id | 模型 ID |
| quality_score | 试用评分 |
| source | trial / manual |
| updated_at | 更新时间 |

DDD 迁移对应：

| 旧表 | 新领域对象 |
| --- | --- |
| model_trial_sessions | ModelTrialSession |
| model_trial_results | ModelTrialResult / ModelInvocation |
| workflow_model_configs | WorkflowModelBinding / ModelBinding |

### 36.4 现有 API 与调用方式

| API | 方法 | 调用方式 | 当前用途 | DDD 迁移目标 |
| --- | --- | --- | --- | --- |
| /api/trial/run | POST | `{ callPointId, callPointLabel, modality, inputText, modelIds, refImages? }` | 批量试用多个模型 | `POST /model-trials/run` |
| /api/trial/history | GET | `?callPointId=&limit=` | 查询试用历史并按模型聚合 | `GET /model-trials/history` |
| /api/workflow/config | GET | `?workflowId=` | 查询工作流调用点模型绑定 | `GET /workflow-model-bindings` |
| /api/workflow/config | PATCH | `{ workflowId, callPointId, modelId, qualityScore?, source }` | 将模型绑定到 Workflow 调用点 | `PUT /workflow-model-bindings/{workflow_id}/{call_point_id}` |
| /api/workflow/execute | POST | `{ episodeId, projectId, workflowId, targetStageName?, targetShotId?, forceRerun? }` | SSE 执行工作流或局部阶段 | `POST /workflow-runs/{id}/execute` |
| /api/workflow/shot-action | POST | `{ action, shotId, patch? }` | lock / unlock / approve / reject / update Shot | `POST /shots/{shot_id}/actions` |
| /api/workflow/reset | POST | `{ episodeId }` | 重置工作流状态 | `POST /workflow-runs/{id}/reset` |
| /api/workflow/list | GET | 无 | 查询可用工作流模板 | `GET /workflow-templates` |
| /api/data/projects | GET | 无 | 查询项目 | `GET /projects` |
| /api/data/episodes | GET | `?epId=` | 查询分集 | `GET /episodes` |
| /api/data/characters | GET | 查询角色 | `GET /characters` |
| /api/data/scenes | GET | 查询场景 / 镜头相关数据 | `GET /storyboards/{id}/scenes` |
| /api/data/call-points | GET | 查询模型调用点 | `GET /model-call-points` |
| /api/models/list | GET | 查询模型列表 | `GET /models` |
| /api/models/probe | GET | 探测模型可用性 | `POST /models/probe` |
| /api/projects/create | POST | 创建项目与初始数据 | `POST /projects` |
| /api/projects/parse-novel | POST | `{ text }` | 解析小说文本 | `POST /novels/parse` |
| /api/fish/voices | GET | 查询 Fish 音色 | `GET /audio/voices` |
| /api/copilot/chat | POST | Copilot 对话 | `POST /copilot/chat` |

迁移原则：

- API 名称改为 DDD 资源语义。
- 现有接口行为先兼容，再逐步替换。
- 调用点 ID 要映射到 `ModelCallPoint.call_point_id`。
- Workflow 模型配置要映射到 `ModelBinding` 或 `WorkflowModelBinding`。
- 试用结果要同时形成 `ModelTrialResult` 和 `ModelInvocation`。

### 36.5 现有模型供应商与环境变量分组

以下只记录变量名和用途，不在文档中记录密钥值。

| 分组 | 环境变量 | 用途 |
| --- | --- | --- |
| 阿里云百炼 LLM | BAILIAN_API_KEY / BAILIAN_API_BASE / BAILIAN_WORKSPACE_ID | OpenAI 兼容文本模型、图片、视频、TTS |
| AIPRO 聚合平台 | AIPRO_API_KEY / AIPRO_BASE_URL / AIPRO_DEFAULT_MODEL | Claude / GPT / Gemini 聚合调用 |
| 南格 LLM | LLM_MODEL / LLM_BASE_URL / LLM_API_KEY / LLM_CUSTCODE / LLM_COMPONENTCODE | 内网主 LLM |
| 南格 VL | MMP_MODEL / MMP_BASE_URL / MMP_API_KEY / MMP_CUSTCODE / MMP_COMPONENTCODE | 多模态视觉模型 |
| Embedding | EMBEDDING_MODEL / EMBEDDING_BASE_URL / EMBEDDING_API_KEY / EMBEDDING_DIM | RAG 向量化 |
| 南格 TTS | SOUTHGRID_TTS_HOST / SOUTHGRID_TTS_MODEL / SOUTHGRID_TTS_SPEAKER | 内网 TTS |
| L1 轻量 LLM | L1_LLM_BINDING / L1_LLM_MODEL / L1_LLM_BINDING_HOST | 快速规划小模型 |
| 即梦 Jimeng | JIMENG_ENABLED / JIMENG_AK / JIMENG_SK / JIMENG_REGION / JIMENG_HOST | 火山视觉图像 / 视频生成 |
| ComfyUI | COMFYUI_URL / COMFYUI_TIMEOUT / COMFYUI_ENABLED | ComfyUI 图像工作流 |
| 火山方舟 ARK | ARK_API_KEY / ARK_VIDEO_MODEL / ARK_BASE_URL | Seedance 视频生成 |
| Kling / Vidu | KLING_API_KEY / VIDU_API_KEY | 外部视频模型 |
| Fish Audio | FISH_API_URL / FISH_API_KEY / FISH_DEFAULT_VOICE | TTS 与音色克隆 |
| Soul AI Lab | SOUL_* | Podcast / Singer / FlashHead 等能力 |
| Redis | REDIS_URL / REDIS_MAX_CONNECTIONS / REDIS_KEY_PREFIX | 队列、缓存、进度，DDD 环境必须使用独立 DB 或 key 前缀 |
| Milvus | MILVUS_ADDRESS / MILVUS_TOKEN / MILVUS_COLLECTION_PREFIX | RAG 向量库，DDD 环境必须使用独立 collection 前缀 |
| MySQL | MYSQL_HOST / MYSQL_PORT / MYSQL_USER / MYSQL_PASSWORD / MYSQL_DATABASE / MYSQL_TABLE_PREFIX | 关系数据库，DDD 环境使用独立库名或表前缀 |
| DDD 运行前缀 | DDD_RESOURCE_PREFIX / WORKFLOW_TEMPLATE_PREFIX / WORKFLOW_RUN_PREFIX / ARTIFACT_STORAGE_PREFIX / KNOWLEDGE_COLLECTION_PREFIX / MODEL_INVOCATION_TRACE_PREFIX / HERMES_TRACE_PREFIX | 与 `13-nextgen-manju` 的运行资源隔离 |
| 功能开关 | USE_MOCK / SMART_PLANNER_ENABLED / MODEL_ROUTER_ENABLED / HERMES_AGENT_ENABLED / DDD_WORKFLOW_ENABLED / DDD_RAG_ENABLED / DDD_MODEL_GOVERNANCE_ENABLED | 模拟、智能规划、模型路由、Hermes、Workflow、RAG、模型治理开关 |

安全要求：

- `.env`、`.env.local` 不进入 Git。
- DDD 本地环境必须使用独立 `MYSQL_DATABASE`、`REDIS_URL` DB 编号或 `REDIS_KEY_PREFIX`、`MILVUS_COLLECTION_PREFIX`，避免污染 `13-nextgen-manju` 数据。
- 文档只记录变量名，不记录真实密钥值。
- Python 版本统一通过 Settings / Config 对象读取环境变量。
- ModelProviderCredential 不进入 Domain 聚合。
- 生产日志不得输出完整 API Key、AK、SK、Token。

### 36.6 现有模型调用分发能力

`13-nextgen-manju` 中 `/api/trial/run` 已经具备按模型 ID 分发到不同供应商的能力。

现有调用方式抽象：

| 模型类型 | 调用方式 | 平台 |
| --- | --- | --- |
| OpenAI 兼容 LLM | `/chat/completions` | bailian / aipro |
| 南格 LLM | 内网 `/ai-gateway/predict` | southgrid |
| 即梦图片 / 视频 | 火山 HMAC 签名 + 提交任务 + 轮询 | jimeng |
| 百炼图片 | compatible-mode `/images/generations` 或 DashScope async task | bailian |
| 百炼视频 | DashScope video-generation async task | bailian |
| Kling 视频 | text2video 提交 + 轮询 | kling |
| Vidu 视频 | text2video 提交 + 轮询 | vidu |
| 百炼 TTS | DashScope text2audio | bailian-tts |
| Fish TTS | `/v1/tts` | fish |
| 南格 TTS | 内网 TTS gateway | sg-tts |

DDD 迁移方式：

```text
ModelGateway Port
  -> LLMGateway
  -> ImageModelGateway
  -> VideoModelGateway
  -> AudioModelGateway
  -> EmbeddingGateway
  -> Provider Adapter
  -> ModelInvocation
```

每个供应商实现一个 Adapter：

- BailianModelAdapter
- AiproModelAdapter
- SouthGridModelAdapter
- JimengModelAdapter
- ArkVideoModelAdapter
- FishAudioAdapter
- ComfyUIAdapter
- MilvusVectorAdapter

### 36.7 新增 ModelTrial Context

建议新增 `ModelTrial Context`，也可以作为 `Model Governance` 的子上下文。

核心对象：

| 对象 | 类型 | 说明 |
| --- | --- | --- |
| ModelTrialSession | 聚合根 | 一次针对某调用点的模型试用会话 |
| ModelTrialResult | 实体 | 某个模型在本次会话中的输出、耗时、成本、评分 |
| ModelProbeResult | 实体 | 某个模型接口连通性、认证、响应格式探测结果 |
| ModelTrialDataset | 聚合根 | 某个调用点的批量测试样本集 |
| ModelTrialCase | 实体 | 单条测试输入样本 |
| ModelEvaluationRubric | 值对象 | 调用点评分规则 |
| ModelSelectionDecision | 实体 | 选择某模型作为默认绑定的决策 |

### 36.8 两种模型试用模式

#### 模式一：调用点批量评测

目标：测试某个调用点用哪个模型最好。

```text
选择 call_point_id
  -> 选择 N 个候选模型
  -> 选择或输入测试样本集
  -> 并行调用模型
  -> 自动评分 / 人工评分
  -> 记录 ModelTrialSession / ModelTrialResult
  -> 生成排序
  -> 选择最佳模型
  -> 写入 ModelBinding / WorkflowModelBinding
```

适用场景：

- `story.intent.analysis` 比较 Qwen、Claude、GPT、Gemini。
- `storyboard.shot.build` 比较长文本规划模型。
- `shot.image.generate` 比较即梦、百炼图像、ComfyUI。
- `audio.tts.generate` 比较 Fish、百炼 TTS、南格 TTS。

#### 模式二：单模型单接口调试

目标：对每个模型的每个接口做一对一调试。

```text
选择 provider
  -> 选择 model_id
  -> 选择 modality
  -> 填写原始请求参数
  -> 执行 Probe / Trial
  -> 查看 request_snapshot / response_snapshot / error
  -> 保存调试记录
```

适用场景：

- 验证 API Key 是否可用。
- 验证模型 ID 是否正确。
- 验证图片模型是否支持参考图。
- 验证视频模型异步任务轮询是否正常。
- 验证 TTS 音色 ID 是否可用。
- 验证响应格式是否符合解析器。

### 36.9 新增 API 设计

| API | 用途 |
| --- | --- |
| GET /models | 查询已配置模型列表 |
| POST /models/probe | 单模型单接口连通性调试 |
| POST /model-trials/run | 针对调用点批量试用多个模型 |
| GET /model-trials/history | 查询模型试用历史 |
| GET /model-trials/{session_id}/results | 查询试用结果 |
| POST /model-trials/{session_id}/select | 选择最佳模型并形成决策 |
| POST /model-trial-datasets | 创建某调用点测试集 |
| POST /model-trial-datasets/{id}/cases | 添加测试样本 |
| GET /model-bindings | 查询调用点模型绑定 |
| PUT /model-bindings/{call_point_id} | 设置调用点默认模型 |
| PUT /workflow-model-bindings/{workflow_id}/{call_point_id} | 设置某 Workflow 的调用点模型 |

### 36.10 数据表补充

| 表 | 说明 |
| --- | --- |
| model_trial_sessions | 试用会话 |
| model_trial_results | 试用结果 |
| model_probe_results | 单模型接口探测结果 |
| model_trial_datasets | 调用点测试集 |
| model_trial_cases | 测试样本 |
| model_evaluation_rubrics | 评分规则 |
| model_selection_decisions | 模型选择决策 |
| workflow_model_bindings | Workflow 级模型绑定 |

### 36.11 与 Workflow 的关系

模型试用结果不能直接绕过治理写入生产 Workflow。必须形成 `ModelSelectionDecision`。

```text
ModelTrialResult
  -> ModelSelectionDecision
  -> ModelBinding / WorkflowModelBinding
  -> WorkflowTemplate Snapshot
  -> WorkflowRun 使用快照执行
```

约束：

- 历史 WorkflowRun 使用创建时的模型绑定快照。
- 新模型绑定只影响新 WorkflowRun。
- 修改 WorkflowModelBinding 必须记录操作人、来源和评分依据。
- 自动选择默认模型必须满足最低质量分、最大成本、最大延迟限制。

### 36.12 评分与排序规则

模型试用排序不只看质量分。

建议综合分：

```text
综合分 = 质量分 * 0.55 + 稳定性分 * 0.20 + 成本分 * 0.15 + 延迟分 * 0.10
```

维度：

| 维度 | 说明 |
| --- | --- |
| quality_score | 自动评分或人工评分 |
| success_rate | 成功率 |
| avg_latency_ms | 平均耗时 |
| avg_cost_cny | 平均成本 |
| output_schema_pass_rate | 输出契约通过率 |
| human_accept_rate | 人工接受率 |

## 37. 开发就绪评估与准入结论

### 37.1 文档覆盖评估

基于 `14-ddd-manju领域设计实现方案.md`、`漫剧rag设计.md`、`实施计划教程.md` 与当前实施计划的交叉检查，当前文档已经覆盖进入开发阶段所需的核心内容。

| 评估项 | 状态 | 说明 |
| --- | --- | --- |
| DDD 分层架构 | 已具备 | 已明确 interfaces / application / domain / infrastructure 分层与依赖方向 |
| 限界上下文 | 已具备 | Project、Story、Character、Storyboard、Media、Workflow、Delivery、Knowledge 已覆盖 |
| 核心聚合 | 已具备 | Project、Episode、Character、Storyboard、Artifact、WorkflowRun、KnowledgeSource 等已定义 |
| Workflow 编排 | 已具备 | WorkflowTemplate、WorkflowRun、StageRun、StepRun、ApprovalGate 已覆盖 |
| Agent 确定性 | 已具备 | AgentPolicy、PromptTemplate、ContractValidator、Snapshot 已覆盖 |
| 模型治理 | 已具备 | ModelCallPoint、ModelBinding、ModelInvocation 已覆盖 |
| 漫剧导演能力 | 已具备 | Scene、Shot、CameraPlan、PerformancePlan、RhythmPlan、ContinuityContext 已覆盖 |
| 媒体资产管理 | 已具备 | Artifact、CandidateSet、SelectionDecision、QualityReview、锁定机制已覆盖 |
| RAG 知识库 | 已具备 | Knowledge Context、KnowledgePolicy、KnowledgeUsage、FailureCase、CaseStudy 已覆盖 |
| 异步与恢复 | 已具备 | Queue、Outbox、幂等、补偿、断点续跑已覆盖 |
| 测试策略 | 已具备 | Domain、Application、Workflow、Infrastructure、Golden Case、Replay 测试已覆盖 |
| MVP 拆分 | 已具备 | MVP-0、MVP-1、RAG MVP-0/1/2 已覆盖 |

### 37.2 可以进入开发阶段的理由

可以进入开发阶段，但必须按 MVP 分层推进，不应一次性实现完整视频、音频、合成和多模态 RAG。

准入理由：

- 核心领域对象已经明确。
- Workflow 执行事实和恢复机制已经明确。
- Agent 不自由驱动业务的边界已经明确。
- 模型调用统一治理方式已经明确。
- 文本链路、角色链路、单 Shot 图片链路的 MVP 范围已经明确。
- RAG 知识库已经明确为 Knowledge Context，不会污染核心 Workflow。
- 测试、幂等、锁定、审批、回放等生产级约束已经进入计划。

### 37.3 开发阶段限制

进入开发阶段后，必须遵守以下限制：

- 第一阶段只实现领域骨架和 Workflow MVP，不接真实视频生成。
- 真实模型调用必须先通过 Gateway / Port 抽象，开发期优先使用 Fake Client。
- Agent 输出必须结构化，不能直接写领域对象。
- RAG 先做文本知识库 MVP，不先做完整图片和视频多模态。
- 所有数据库迁移必须跟领域对象同步设计。
- 每个聚合行为必须先有领域测试。
- 每个 Workflow Stage 必须有输入输出契约和快照。
- 所有 Artifact 写入必须具备 owner、来源 StageRun / StepRun、锁定状态。

### 37.4 推荐开发顺序

推荐开发顺序：

```text
项目骨架
  -> Domain 基础模型
  -> Repository / UnitOfWork Port
  -> WorkflowTemplate / WorkflowRun / StageRun
  -> Fake Model Gateway
  -> Text Planning MVP
  -> AgentPolicy / PromptTemplate / ContractValidator
  -> Storyboard / ContinuityReport
  -> Artifact / ApprovalGate / Outbox
  -> Knowledge Context 文本 RAG MVP
  -> Character VisualBible MVP
  -> Shot Image MVP
  -> CandidateSet / SelectionDecision / QualityReview
  -> 模型治理与评测
```

### 37.5 开发准入结论

结论：可以进入开发阶段。

进入开发阶段的前提是以 `ddd漫剧生成todo.md` 作为执行清单，按 P0 / P1 / P2 优先级逐项完成，并在每个阶段完成后用测试和验收条件确认，不跳过 Workflow、AgentPolicy、Artifact、ModelInvocation、KnowledgeUsage 等关键追踪对象。

## 38. 最终落地检查清单

- 是否所有核心聚合都有明确状态和领域行为。
- 是否所有 Stage 都有输入输出契约。
- 是否所有 Agent 都被 StageDefinition 和 AgentPolicy 固定。
- 是否 CreativeAgent 不能控制 Workflow 流转。
- 是否 WorkflowAgent 不能直接写业务产物。
- 是否所有 PromptTemplate、AgentPolicy、ModelBinding 都有版本快照。
- 是否所有模型调用都经过 ModelCallPoint。
- 是否所有模型调用都记录 ModelInvocation。
- 是否所有 Agent 输出都经过 ContractValidator。
- 是否 Agent 输出以 ChangeSet 形式应用到领域对象。
- 是否 Storyboard 表达 Scene、Shot、CameraPlan、PerformancePlan、RhythmPlan。
- 是否存在 ContinuityContext 和 ContinuityReport。
- 是否多候选生成、自动评分、导演选择、锁定采用形成闭环。
- 是否有角色、地点、服装、道具、世界观资产。
- 是否有 Knowledge Context 和 RAG 知识库。
- 是否 PDF、Word、图片、视频等生产经验能入库并切分为 KnowledgeChunk。
- 是否每个 Stage 通过 KnowledgePolicy 固定检索策略。
- 是否 RAG 检索结果进入 AgentContextPackage.knowledge_context。
- 是否记录 KnowledgeUsage 和 KnowledgeCitation。
- 是否失败案例、优质产物、导演选择理由能反哺知识库。
- 是否知识库具备权限、版权、脱敏和审核机制。
- 是否所有产物都记录 Artifact 并可追溯来源。
- 是否锁定产物不会被普通重跑覆盖。
- 是否 WorkflowRun 可以暂停、恢复、失败重试。
- 是否单 Shot 可以独立重跑。
- 是否审批事件能驱动 Workflow 继续或回退。
- 是否有 Golden Case 验证文本到分镜链路。
- 是否有模型成本、耗时、失败率统计。
