# Hermes 独立分析：自研 Agent 与 HermesAgent 的区别、轻量性与工作架构

## 1. 先给结论

在漫剧 DDD 系统里，`HermesAgent` 不是替代所有 Agent 的超级 Agent。

它更适合被设计成：

```text
一个轻量的领域协调 Agent。
```

它的职责不是直接生成剧本、分镜、图片、视频，而是：

```text
听懂用户要做什么
找到对应业务对象
判断应该进入哪个 Workflow / Stage
组装上下文
检查策略边界
把任务交给真正的领域 Agent
最后把结果解释给用户
```

一句话：

```text
自己写的业务 Agent 负责“干活”。
IntentClassifier 负责“听懂一句话”。
HermesAgent 负责“派活、控边界、讲清楚结果”。
```

所以，如果你想重写一个意图识别 Agent，它更适合作为 `HermesAgent` 内部的 `IntentClassifier`，而不是完整替代 `HermesAgent`。

## 2. 自己写的 Agent 是什么

这里说的“自己写的 Agent”，通常是指面向具体业务任务的领域 Agent。

比如：

| 自研 Agent | 负责什么 |
| --- | --- |
| `StoryPlannerAgent` | 规划故事结构、分集大纲、剧情节拍 |
| `EpisodeScriptAgent` | 生成某一集剧本 |
| `StoryboardDirectorAgent` | 把剧本拆成镜头和分镜 |
| `ShotPromptAgent` | 把镜头转换成图片 / 视频 Prompt |
| `ImageGenerationAgent` | 管理图片生成候选和重跑 |
| `QualityReviewAgent` | 做质量评分和问题检查 |
| `ModelTrialAgent` | 比较不同模型的效果、成本和稳定性 |

它们的特点是：

- **任务具体**：只负责某个阶段。
- **领域能力强**：懂剧本、分镜、角色、镜头、模型评测。
- **输出业务内容**：可能输出剧本、分镜、Prompt、评分、候选图结果。
- **必须被约束**：不能自己决定跨阶段流程，不能绕过审批和锁定。

通俗理解：

```text
自研 Agent = 各个工种的专业工人。
```

比如分镜导演 Agent 就像分镜师，图片 Agent 就像画师，质检 Agent 就像审核老师。

## 3. HermesAgent 是什么

`HermesAgent` 更像“制片主任 + 场务调度 + 导演助理”。

它不负责直接画图，也不负责直接写入最终业务对象。

它负责：

```text
用户说一句自然语言
Hermes 判断这句话属于哪个业务动作
Hermes 找到项目、分集、镜头、产物
Hermes 匹配 Workflow 和 Stage
Hermes 组装 AgentContextPackage
Hermes 检查 AgentPolicy、KnowledgePolicy、ArtifactLockPolicy
Hermes 请求 StageExecutor 执行
Hermes 汇总 StageRun / StepRun 结果
Hermes 用人话告诉用户结果和下一步
```

通俗理解：

```text
HermesAgent = 智能派单员。
```

它的核心价值不是“会创作”，而是“把事情派到正确的人、正确的流程、正确的上下文里”。

## 4. HermesAgent 的优点是什么

`HermesAgent` 的优点不是比普通 Agent 更会生成内容，而是更适合做 DDD 系统里的受控入口。

核心优点：

| 优点 | 说明 |
| --- | --- |
| 自然语言入口统一 | 用户不用记 API、Stage 名称和对象 ID，可以用自然语言表达生产意图 |
| 领域对象定位 | 能把“这个镜头”“第 8 镜”“刚才那张图”映射到 `project_id`、`episode_id`、`shot_id`、`artifact_id` |
| Workflow 路由 | 能判断请求应该进入哪个 `WorkflowTemplate`、`StageDefinition` 或 `StageExecutor` |
| 策略守卫 | 在执行前检查权限、锁定、审批、AgentPolicy、KnowledgePolicy 和模型治理边界 |
| 上下文组装 | 为下游 Agent 准备 `AgentContextPackage`，避免每个业务 Agent 自己到处查数据 |
| 职责隔离 | 让 CreativeAgent 专心创作，让 ReviewAgent 专心质检，让 Model Governance 专心管模型 |
| 可追踪审计 | 记录用户原话、意图、目标对象、路由结果、策略判断和执行结果 |
| 可替换扩展 | 内部的 `IntentClassifier`、`EntityResolver`、`WorkflowRouter` 都可以单独替换或升级 |

通俗说：

```text
HermesAgent 的优势不是“大而全”，而是“入口清楚、派工准确、边界可控、过程可追踪”。
```

## 5. 能不能重写一个意图识别 Agent 替换 HermesAgent

可以重写，但要分两种情况。

### 5.1 只替换意图识别能力

可以。

你可以自研一个 `IntentClassifier`，专门负责：

```text
用户说了什么 -> 识别 intent -> 抽取参数 -> 输出结构化 JSON
```

例如：

```json
{
  "intent": "rerun_shot_image",
  "episode_no": 3,
  "shot_no": 8,
  "reason": "face_broken"
}
```

这种能力可以替换 `HermesAgent` 内部的意图识别模块。

但它还不能完整替换 `HermesAgent`，因为它没有负责：

- 领域对象解析。
- Workflow / Stage 路由。
- 权限、锁定、审批检查。
- RAG 知识策略选择。
- 模型调用点桥接。
- AgentContextPackage 组装。
- StageExecutionRequest 生成。
- 执行结果解释。

### 5.2 完整替换 HermesAgent

也可以，但你重写的就不是一个简单的“意图识别 Agent”，而是新的“领域协调 Agent”。

它必须具备：

```text
IntentClassifier
EntityResolver
WorkflowRouter
DomainContextBuilder
PolicyGuard
StageRequestPlanner
ResultSummarizer
TraceRecorder
```

如果这些都实现了，本质上就是你自研版的 `HermesAgent`。

推荐设计是：

```text
HermesAgent = 协调外壳
IntentClassifier = HermesAgent 内部可替换模块
```

也就是：

```mermaid
flowchart TB
  User[用户自然语言] --> Hermes[HermesAgent]
  Hermes --> Intent[自研 IntentClassifier]
  Intent --> Entity[EntityResolver]
  Entity --> Router[WorkflowRouter]
  Router --> Guard[PolicyGuard]
  Guard --> Executor[StageExecutor]
  Executor --> Agent[业务 Agent]
  Agent --> Result[结构化结果]
  Result --> Hermes
```

## 6. 自研 Agent 与 HermesAgent 的核心区别

| 对比项 | 自研业务 Agent | HermesAgent |
| --- | --- | --- |
| 角色定位 | 专业执行者 | 协调入口 |
| 主要目标 | 完成某个创作或检查任务 | 把用户意图转成安全的业务执行请求 |
| 是否直接创作 | 是 | 一般不直接创作 |
| 是否控制 Workflow | 否 | 有限控制，只能按模板路由 |
| 是否直接写领域对象 | 否 | 也不应该直接写 |
| 是否调用模型 | 可以，但必须通过 `ModelCallPoint` | 可以用于意图识别 / 摘要，但不直接调业务模型 SDK |
| 是否懂业务对象 | 懂自己阶段内的对象 | 要懂项目、分集、镜头、产物等索引关系 |
| 输出内容 | 剧本、分镜、Prompt、评分、候选结果 | `HermesDecision`、`StageExecutionRequest`、摘要、追问 |
| 约束来源 | `AgentPolicy`、`PromptTemplate`、`Contract` | `HermesAgentPolicy`、Workflow、Policy、权限、状态机 |
| 类比 | 编剧、导演、画师、质检员 | 制片主任、场务调度、导演助理 |

## 7. 为什么不能只用自己写的 Agent

如果系统里只有一堆自研业务 Agent，会出现一个问题：

```text
用户请求来了，到底谁来判断该调用哪个 Agent？
```

比如用户说：

```text
第 3 集节奏不够，开头要更抓人，顺便把第 8 镜重新出图。
```

这句话里面其实有多个任务：

- 修改第 3 集分镜节奏。
- 可能需要查爆款节奏知识库。
- 可能需要重新生成某个 Shot 的图片。
- 可能涉及已有 Artifact 是否锁定。
- 可能需要重新审批。

如果直接丢给某个业务 Agent，它可能会：

- 不知道用户说的是哪个项目。
- 不知道第 3 集对应哪个 `episode_id`。
- 不知道第 8 镜对应哪个 `shot_id`。
- 不知道图片 Artifact 是否锁定。
- 不知道是否要先改分镜再重跑图片。
- 不知道是否需要审批。

所以需要 HermesAgent 先做“协调层”。

```text
HermesAgent 先把复杂的人话拆成可执行的业务步骤。
然后每个步骤再交给对应业务 Agent。
```

## 8. HermesAgent 应该有多轻

推荐的最小版本只需要 5 个能力。

```text
1. IntentClassifier：听懂用户意图
2. EntityResolver：定位领域对象
3. WorkflowRouter：匹配 Workflow / Stage
4. PolicyGuard：检查能不能执行
5. ResultSummarizer：解释结果
```

最小版本不需要：

- 自己写剧本。
- 自己拆分镜。
- 自己生成图片。
- 自己选择模型供应商。
- 自己直接写数据库。
- 自己实现 RAG 检索算法。

这些都交给已有领域模块。

## 9. HermesAgent 与自研 Agent 的协作关系

```mermaid
flowchart TB
  User[用户自然语言] --> Hermes[HermesAgent\n轻量协调入口]

  Hermes --> Intent[IntentClassifier\n识别意图]
  Hermes --> Entity[EntityResolver\n定位项目 / 分集 / Shot]
  Hermes --> Router[WorkflowRouter\n匹配 Workflow / Stage]
  Hermes --> Guard[PolicyGuard\n检查权限 / 锁定 / 审批]

  Guard --> Executor[StageExecutor\n阶段执行器]

  Executor --> StoryAgent[StoryPlannerAgent\n故事策划 Agent]
  Executor --> ScriptAgent[EpisodeScriptAgent\n剧本 Agent]
  Executor --> BoardAgent[StoryboardDirectorAgent\n分镜 Agent]
  Executor --> ImageAgent[ImageGenerationAgent\n图片 Agent]
  Executor --> ReviewAgent[QualityReviewAgent\n质检 Agent]
  Executor --> TrialAgent[ModelTrialAgent\n模型试用 Agent]

  StoryAgent --> Contract[ContractValidator\n结构校验]
  ScriptAgent --> Contract
  BoardAgent --> Contract
  ImageAgent --> Contract
  ReviewAgent --> Contract
  TrialAgent --> Contract

  Contract --> DomainService[DomainService\n应用领域结果]
  DomainService --> Artifact[Artifact / Storyboard / StageRun]
  Artifact --> Hermes
  Hermes --> UserResult[用户可读结果 + 下一步建议]
```

这张图的关键点：

- HermesAgent 是入口，不是全部。
- StageExecutor 是真正调度阶段执行的地方。
- 自研 Agent 是专业执行者。
- ContractValidator 保证输出结构化。
- DomainService 负责领域写入。
- Hermes 最后只负责解释和继续引导。

## 10. HermesAgent 的工作架构流程图

下面是更完整的工作流程。

```mermaid
flowchart TB
  Start[用户输入] --> Receive[HermesAgent 接收请求]

  Receive --> Intent[1 意图识别\nIntentClassifier]
  Intent --> NeedClarify{信息是否足够?}
  NeedClarify -->|否| Ask[向用户追问缺失信息]
  Ask --> Start

  NeedClarify -->|是| Resolve[2 领域对象定位\nProject / Episode / Shot / Artifact]
  Resolve --> Route[3 工作流路由\nWorkflowTemplate / StageDefinition]
  Route --> Context[4 上下文组装\nAgentContextPackage]

  Context --> Guard[5 策略检查\nAgentPolicy / KnowledgePolicy / LockPolicy]
  Guard --> Allowed{允许执行?}
  Allowed -->|否| Reject[返回原因\n需要审批 / 已锁定 / 权限不足]

  Allowed -->|是| Plan[6 生成执行请求\nStageExecutionRequest]
  Plan --> Executor[7 StageExecutor 执行]

  Executor --> BoundAgent[8 绑定的自研业务 Agent]
  BoundAgent --> ModelCall[9 ModelCallPoint\n模型调用点]
  ModelCall --> ModelBinding[10 ModelBindingSnapshot\n模型绑定快照]
  ModelBinding --> Invocation[11 ModelInvocation\n模型调用记录]

  BoundAgent --> Validate[12 ContractValidator\n输出结构校验]
  Validate --> Valid{输出有效?}
  Valid -->|否| Fail[StageRun Failed\n记录失败原因]

  Valid -->|是| Apply[13 DomainService\n应用结果]
  Apply --> Save[14 保存 Artifact / StageRun / Event]
  Save --> Summary[15 Hermes 总结结果]
  Summary --> End[返回用户\n结果 + 下一步建议]
```

这张图可以分成三段理解：

```text
前段：Hermes 负责理解和派工。
中段：StageExecutor + 自研 Agent 负责执行。
后段：DomainService 保存结果，Hermes 解释结果。
```

## 13. HermesAgent 的轻量分层架构

```mermaid
flowchart LR
  subgraph Interface[接口层]
    Chat[Chat API]
    Command[Command API]
  end

  subgraph HermesLayer[Hermes 轻量协调层]
    Hermes[HermesAgent]
    Intent[IntentClassifier]
    Resolver[EntityResolver]
    Router[WorkflowRouter]
    Guard[PolicyGuard]
    Summary[ResultSummarizer]
  end

  subgraph Application[应用层]
    WorkflowService[WorkflowService]
    StageExecutor[StageExecutor]
    ContextBuilder[DomainContextBuilder]
  end

  subgraph Domain[领域层]
    Project[Project]
    Episode[Episode]
    Storyboard[Storyboard]
    Artifact[Artifact]
    Policy[AgentPolicy / ApprovalPolicy]
  end

  subgraph Infrastructure[基础设施层]
    ModelAdapter[ProviderAdapter]
    VectorDB[VectorDB]
    ObjectStorage[ObjectStorage]
  end

  Chat --> Hermes
  Command --> Hermes
  Hermes --> Intent
  Hermes --> Resolver
  Hermes --> Router
  Hermes --> Guard
  Hermes --> Summary
  Router --> WorkflowService
  Guard --> StageExecutor
  StageExecutor --> ContextBuilder
  StageExecutor --> Domain
  StageExecutor --> ModelAdapter
  ContextBuilder --> VectorDB
  Domain --> ObjectStorage
```

这张图说明：

- HermesLayer 很薄，只负责协调。
- 应用层才负责 Workflow 和 Stage 执行。
- 领域层才保存业务规则和聚合。
- 基础设施层才接模型、向量库、文件存储。

## 12. 自己写的 Agent 应该放在哪里

自研业务 Agent 不建议和 HermesAgent 混在一个大目录里。

推荐：

```text
application/
  agent_orchestration/
    hermes_agent.py
    intent_classifier.py
    entity_resolver.py
    workflow_router.py
    policy_guard.py
    result_summarizer.py

  agents/
    story_planner_agent.py
    episode_script_agent.py
    storyboard_director_agent.py
    shot_prompt_agent.py
    image_generation_agent.py
    quality_review_agent.py
    model_trial_agent.py

  workflow/
    stage_executor.py
    workflow_service.py
    context_builder.py
```

含义：

```text
agent_orchestration = 协调层
agents = 专业业务 Agent
workflow = 确定性流程执行层
```

这样不会让 HermesAgent 越写越重。

## 13. 判断 HermesAgent 是否变重的标准

如果 HermesAgent 出现下面这些行为，就说明它开始变重了。

| 现象 | 是否危险 | 原因 |
| --- | --- | --- |
| Hermes 自己写剧本 | 危险 | 抢了 `EpisodeScriptAgent` 的职责 |
| Hermes 自己拆分镜 | 危险 | 抢了 `StoryboardDirectorAgent` 的职责 |
| Hermes 自己调图片模型 | 危险 | 绕过 `ModelCallPoint` 和模型治理 |
| Hermes 自己写数据库 | 危险 | 绕过 `DomainService` 和聚合规则 |
| Hermes 自己决定跳过审批 | 危险 | 绕过 `ApprovalGate` |
| Hermes 自己拼 RAG 上下文 | 中高风险 | 可能绕过 `KnowledgePolicy` |
| Hermes 只生成执行计划 | 正常 | 这是它的职责 |
| Hermes 只解释执行结果 | 正常 | 这是它的职责 |
| Hermes 只追问缺失信息 | 正常 | 这是它的职责 |

一句话判断：

```text
只要 Hermes 开始“亲自干业务活”，它就不轻量了。
只要 Hermes 只负责“判断、路由、派工、解释”，它就是轻量的。
```

## 14. 最推荐的 HermesAgent MVP

第一版不要做大。

建议 MVP 只做这些：

```text
输入：用户消息 + 当前页面上下文
输出：HermesDecision
能力：意图识别、对象定位、Workflow 路由、缺失信息追问、结果摘要
禁止：直接写库、直接调供应商模型、直接改 Artifact、直接绕过审批
```

MVP 输出示例：

```json
{
  "intent": "rerun_shot_image",
  "target_entities": {
    "project_id": "project_001",
    "episode_id": "episode_003",
    "shot_id": "shot_008"
  },
  "workflow_template_id": "shot_image_workflow_v1",
  "stage_name": "image_generate",
  "required_checks": [
    "artifact_lock_check",
    "approval_policy_check",
    "model_binding_check"
  ],
  "next_action": "request_stage_execution",
  "explanation": "用户要求只重跑第 8 镜图片，已定位到对应 Shot，需要先检查当前图是否锁定。"
}
```

## 15. 最终建议

如果你已经有很多自己写的业务 Agent，不需要推翻。

更好的做法是：

```text
保留自研业务 Agent。
新增一个轻量 HermesAgent 做统一入口。
让 HermesAgent 负责理解用户意图和路由。
让 StageExecutor 负责确定性执行。
让业务 Agent 负责具体创作。
让 DomainService 负责写入领域结果。
```

最终架构可以概括为：

```text
用户
  -> HermesAgent 轻量协调
  -> Workflow / StageExecutor 确定性编排
  -> 自研业务 Agent 专业执行
  -> ContractValidator 结构校验
  -> DomainService 应用结果
  -> Artifact / StageRun / Event 可追踪保存
  -> HermesAgent 返回解释和下一步建议
```

最终结论：

```text
HermesAgent 应该轻量。
自研 Agent 应该专业。
Workflow 应该确定。
领域规则应该留在领域层。
```
