# Hermes Agent 讲解：它是什么，能否作为领域 Agent 设计

## 1. Hermes 是什么

`Hermes` 这个名字在不同技术语境里含义不完全一样。

在 AI Agent 和工程架构里，通常可以把 Hermes 理解为：

```text
一个负责“消息传递、任务路由、上下文整理、工具协调、结果回传”的智能协调者。
```

它的名字来自希腊神话里的 Hermes：众神的信使。

放到漫剧生产系统里，Hermes 更像一个“领域信使 / 领域协调 Agent”：

```text
用户意图
  -> Hermes 理解请求属于哪个业务阶段
  -> 找到对应 WorkflowTemplate / StageDefinition
  -> 准备上下文
  -> 调用被允许的领域 Agent
  -> 收集结构化结果
  -> 交给领域服务落库
  -> 返回可追踪结果
```

它不是单纯聊天机器人，也不应该是自由发挥的超级 Agent。

## 2. Hermes 可以作为领域 Agent 吗

结论：可以，但要分清楚它是哪一种 Agent。

在 `ddd领域漫剧实施计划.md` 的 Agent 设计里，已经区分了几类 Agent：

| Agent 类型 | 职责 | 是否创作 | 是否控制流程 |
| --- | --- | --- | --- |
| WorkflowAgent | 调度 Stage、检查依赖、处理恢复 | 否 | 是，但只能按模板 |
| CreativeAgent | 写剧本、做分镜、写 Prompt | 是 | 否 |
| ReviewAgent | 评分、检查质量、发现问题 | 有限 | 否 |
| OperatorAgent | 模型试用、成本分析、推荐模型 | 否 | 否 |

Hermes 更适合定位为：

```text
WorkflowAgent + Domain Coordinator Agent
```

也就是说，它可以理解用户意图，可以帮助选择工作流和阶段，但不能越过 Workflow、Policy、Contract 和领域规则。

## 3. 不推荐的 Hermes 设计

错误做法是把 Hermes 做成系统里的“万能大脑”：

```mermaid
flowchart TB
  User[用户输入] --> Hermes[Hermes 自由判断]
  Hermes --> Model[随意调用模型]
  Hermes --> DB[直接写数据库]
  Hermes --> File[直接覆盖产物]
  Hermes --> Next[自己决定下一步]
```

这种设计短期看起来很智能，长期会失控。

问题包括：

- **执行不可复现**：同样输入每次路径不同。
- **责任不清晰**：不知道是 Workflow、Agent 还是模型做出的决策。
- **审批被绕过**：Hermes 可能直接推进到下一阶段。
- **领域规则被绕过**：比如锁定 Artifact 被覆盖。
- **模型治理失效**：Hermes 可能自己选择供应商和模型。
- **知识引用不可审计**：不知道它用了哪些 RAG 资料。

## 4. 推荐的 Hermes 领域 Agent 设计

正确做法是：Hermes 只做“协调”，不做“最终领域决策”。

```mermaid
flowchart TB
  User[用户 / 导演] --> Hermes[HermesAgent\n领域协调 Agent]

  Hermes --> Intent[IntentClassifier\n意图识别]
  Hermes --> WorkflowQuery[WorkflowTemplate 查询]
  Hermes --> StageQuery[StageDefinition 查询]
  Hermes --> ContextBuilder[DomainContextBuilder\n上下文构建]

  ContextBuilder --> Policy[AgentPolicy Snapshot]
  ContextBuilder --> Prompt[PromptTemplate Snapshot]
  ContextBuilder --> MCP[ModelCallPoint]
  ContextBuilder --> Knowledge[KnowledgePolicy / RAG]

  Hermes --> Executor[StageExecutor]
  Executor --> BoundAgent[被绑定的 Creative / Review / Operator Agent]
  BoundAgent --> Contract[ContractValidator]
  Contract --> DomainService[Domain Service]
  DomainService --> Artifact[Artifact / StageRun / Event]
```

这张图表达的是：

- Hermes 可以理解用户想做什么。
- Hermes 可以选择“应该进入哪个 Workflow / Stage”。
- Hermes 可以准备上下文。
- Hermes 可以调用 StageExecutor。
- 真正创作由被绑定的 `CreativeAgent` 完成。
- 真正写领域对象由 `DomainService` 完成。
- 模型调用必须经过 `ModelCallPoint` 和 `ModelBinding`。
- 输出必须经过 `ContractValidator`。

## 5. Hermes 在 DDD 里的定位

Hermes 不应该是一个聚合根。

它更像应用层和领域策略之间的协调组件。

推荐定位：

```text
application/agent_orchestration/HermesAgent
```

它依赖领域接口，但不拥有领域状态。

### 5.1 Hermes 不是领域实体

它没有稳定业务身份，也不代表业务事实。

不建议：

```text
HermesAggregate
HermesEntity
HermesRepository
```

### 5.2 Hermes 是应用层协调者

它负责组织一次“用户意图到领域动作”的过程。

更合适的命名：

```text
HermesAgent
HermesCoordinator
HermesOrchestrator
DomainAgentRouter
```

### 5.3 Hermes 可以使用领域对象

它可以读取：

- `WorkflowTemplate`
- `StageDefinition`
- `AgentPolicy`
- `PromptTemplate`
- `ModelCallPoint`
- `ModelBinding`
- `KnowledgePolicy`
- `Project`
- `Episode`
- `Storyboard`
- `Artifact`

但它不能绕过这些对象。

## 6. Hermes 的职责边界

| 职责 | Hermes 是否负责 | 说明 |
| --- | --- | --- |
| 理解用户意图 | 是 | 判断是创建项目、写剧本、生成分镜还是重跑 Shot |
| 推荐 Workflow | 是 | 根据意图匹配 `WorkflowTemplate` |
| 调度 Stage | 是 | 只能按 `StageDefinition` 调度 |
| 直接写 Storyboard | 否 | 必须通过 `DomainService` |
| 直接覆盖 Artifact | 否 | 必须遵守锁定和审批规则 |
| 自己选择模型供应商 | 否 | 必须经过 `Model Governance Context` |
| 使用 RAG 知识 | 是 | 但必须经过 `KnowledgePolicy` |
| 生成自然语言建议 | 是 | 可作为辅助说明 |
| 生成结构化 ChangeSet | 可以 | 但必须由 `ContractValidator` 校验 |
| 控制跨阶段流转 | 有限 | 只能按 Workflow 模板和状态机 |

一句话：

```text
Hermes 可以“导航”，不能“越权驾驶”。
```

## 7. Hermes 与 Workflow 的关系

Hermes 不替代 Workflow。

Workflow 是生产系统的秩序，Hermes 是用户与 Workflow 之间的智能入口。

```mermaid
sequenceDiagram
  participant U as 用户
  participant H as HermesAgent
  participant W as WorkflowService
  participant S as StageExecutor
  participant A as BoundAgent
  participant D as DomainService

  U->>H: 我要把这一集生成分镜
  H->>W: 查询可用 WorkflowTemplate
  W-->>H: 返回 storyboard_workflow_v1
  H->>S: 请求执行 storyboard Stage
  S->>A: 按 AgentPolicy 调用 StoryboardDirectorAgent
  A-->>S: 返回结构化 StoryboardChangeSet
  S->>D: 校验并应用 ChangeSet
  D-->>S: 产生 Storyboard / Artifact / Event
  S-->>H: 返回 StageRun 结果
  H-->>U: 展示分镜结果和可追踪记录
```

关键点：

- Hermes 接用户请求。
- WorkflowService 决定可执行流程。
- StageExecutor 执行阶段。
- BoundAgent 负责阶段内创作。
- DomainService 负责领域写入。

## 8. Hermes 与 Model Governance 的关系

Hermes 不能直接调用模型 SDK。

错误方式：

```text
Hermes -> OpenAI / 百炼 / 火山 / 哈吉米 SDK
```

正确方式：

```text
Hermes
  -> StageExecutor
  -> ModelCallPoint
  -> ModelBindingSnapshot
  -> ProviderAdapter
  -> ModelInvocation
```

这样才能保证：

- 这次用了哪个模型可追踪。
- 模型参数可回放。
- 成本可统计。
- 失败可归因。
- 不支持能力的模型不会被误用。
- 供应商禁用时不会被调用。

## 9. Hermes 与 RAG 知识库的关系

Hermes 可以帮助决定什么时候查知识库，但不能随便把知识塞进 Prompt。

正确链路：

```mermaid
flowchart LR
  Hermes[HermesAgent] --> Policy[KnowledgePolicy]
  Policy --> Retriever[KnowledgeRetriever]
  Retriever --> Chunk[KnowledgeChunk]
  Chunk --> Citation[KnowledgeCitation]
  Citation --> Prompt[PromptContext]
  Prompt --> Agent[BoundAgent]
  Agent --> Usage[KnowledgeUsage]
```

必须记录：

- 查了哪些知识。
- 使用了哪些知识片段。
- 哪个 Agent 使用的。
- 用在了哪个 StageRun。
- 是否影响了最终产物。

这样经验知识库才是可审计的，不是“黑箱外挂”。

## 10. Hermes 可以支持哪些漫剧场景

### 10.1 项目创建

用户说：

```text
我有一本小说，想做成 60 集竖屏漫剧。
```

Hermes 应该做：

```text
识别意图：创建项目 + 导入小说 + 规划分集
匹配 Workflow：project_bootstrap_workflow
准备上下文：平台、题材、目标集数、素材文件
调用 StageExecutor：create_project / import_novel / plan_episode
```

### 10.2 剧本生成

用户说：

```text
帮我把第 3 集写成 70 秒短剧剧本。
```

Hermes 应该做：

```text
识别 Episode
查询 Story Planning Workflow
准备 CreativeIntent、上一集摘要、角色设定
触发 episode_script Stage
返回结构化 EpisodeScript
```

### 10.3 分镜生成

用户说：

```text
把这一集拆成 12 个镜头，节奏要强一点。
```

Hermes 应该做：

```text
调用 storyboard Stage
绑定 StoryboardDirectorAgent
要求输出 StoryboardChangeSet
通过 ContractValidator 后写入 Storyboard
```

### 10.4 单 Shot 重跑

用户说：

```text
第 8 个镜头人物脸崩了，只重跑这一张图。
```

Hermes 应该做：

```text
定位 Shot 8
检查 Artifact 是否锁定
检查是否允许局部重跑
调用 image_generate StepRun
保留原 SelectionDecision 和失败原因
```

### 10.5 模型试用

用户说：

```text
百炼和火山这几个图像模型，帮我测一下哪个更适合角色参考图。
```

Hermes 应该做：

```text
识别调用点：character.reference.image
创建 ModelTrialSession
加载 ModelTrialDataset
批量调用候选模型
生成 ModelTrialResult
形成 ModelSelectionDecision
等待人工确认是否写入 ModelBinding
```

## 11. HermesAgentPolicy 设计

Hermes 自己也必须被策略约束。

示例：

```yaml
policy_id: hermes_domain_coordinator_v1
policy_version: 1
agent_type: HermesAgent
role: domain_coordinator
allowed_actions:
  - classify_user_intent
  - query_workflow_template
  - query_stage_definition
  - build_domain_context
  - request_stage_execution
  - summarize_stage_result
  - create_clarification_question
forbidden_actions:
  - call_provider_sdk_directly
  - update_domain_aggregate_directly
  - bypass_approval_gate
  - overwrite_locked_artifact
  - modify_model_binding_without_selection_decision
  - inject_knowledge_without_policy
model_call_points:
  - agent.intent.classify
  - agent.task.plan
  - agent.result.summarize
tool_allowlist:
  - workflow.query_templates
  - workflow.get_stage_definition
  - stage.request_execution
  - knowledge.retrieve_by_policy
  - artifact.query_status
  - model_governance.query_call_point
output_schema:
  type: object
  required:
    - intent
    - target_workflow
    - target_stage
    - required_context
    - next_action
max_iterations: 3
```

## 12. Hermes 的输入输出 Contract

### 12.1 输入

```json
{
  "user_message": "把第 3 集拆成 12 个镜头",
  "project_id": "project_001",
  "episode_id": "episode_003",
  "attachments": [],
  "current_context": {
    "active_stage": "episode_script",
    "selected_artifact_id": "script_003_v2"
  }
}
```

### 12.2 输出

```json
{
  "intent": "generate_storyboard",
  "target_workflow": "episode_storyboard_workflow_v1",
  "target_stage": "storyboard",
  "required_context": [
    "EpisodeScript",
    "CharacterVisualBible",
    "KnowledgePolicy"
  ],
  "next_action": "request_stage_execution",
  "clarification_question": null,
  "trace_reason": "用户要求将第 3 集拆成 12 个镜头，属于分镜阶段任务"
}
```

Hermes 的输出不是最终分镜，而是“下一步应该怎么走”的结构化决策。

## 13. Hermes 的领域事件

Hermes 自己不应该产生最终业务事件，但可以产生协调类事件。

可选事件：

| 事件 | 说明 |
| --- | --- |
| `HermesIntentClassified` | 已识别用户意图 |
| `HermesWorkflowSuggested` | 已推荐 Workflow |
| `HermesClarificationRequested` | 需要用户补充信息 |
| `HermesStageExecutionRequested` | 已请求执行某个 Stage |
| `HermesResultSummarized` | 已生成阶段结果摘要 |

这些事件用于审计和交互回放，不替代领域事件。

真正的领域事件仍然来自领域对象，例如：

- `ProjectCreated`
- `EpisodePlanned`
- `StoryboardGenerated`
- `ArtifactLocked`
- `ModelBindingChanged`
- `KnowledgeUsed`

## 14. Hermes 的推荐目录结构

```text
application/
  agent_orchestration/
    hermes_agent.py
    hermes_policy.py
    intent_classifier.py
    domain_context_builder.py
    stage_request_planner.py
    result_summarizer.py

domain/
  workflow/
  model_governance/
  knowledge/
  storyboard/
  media/

infrastructure/
  llm/
    provider_adapters/
```

依赖方向：

```text
HermesAgent -> Application Service -> Domain Port -> Infrastructure Adapter
```

不能反过来让领域对象依赖 Hermes。

## 15. Hermes 的测试重点

| 测试 | 目标 |
| --- | --- |
| 意图识别测试 | 用户请求能正确分类到 Workflow / Stage |
| 权限边界测试 | Hermes 不能直接写聚合或绕过审批 |
| Contract 测试 | Hermes 输出必须符合结构 |
| 模型治理测试 | Hermes 不能直接调用 ProviderAdapter |
| RAG 边界测试 | Hermes 只能通过 KnowledgePolicy 检索 |
| 快照测试 | Hermes 的策略、输入、输出要可回放 |
| 幂等测试 | 重复请求不能创建重复 StageRun |

## 16. 是否应该在漫剧系统里引入 Hermes

建议引入，但不要一开始做得太大。

推荐 MVP：

```text
MVP-0：Hermes 只做意图识别 + Workflow / Stage 推荐
MVP-1：Hermes 支持构建上下文 + 请求 StageExecutor
MVP-2：Hermes 支持跨阶段对话、缺失信息追问、结果摘要
MVP-3：Hermes 支持模型试用建议、知识库引用解释、生产复盘助手
```

不建议 MVP-0 就让 Hermes 自动全链路成片。

## 17. 一句话总结

```text
Hermes 可以作为漫剧系统的领域协调 Agent，负责理解用户意图、路由 Workflow、准备上下文和汇总结果；但它不能替代 Workflow、不能绕过领域规则、不能直接调用模型 SDK、不能直接写领域对象。
```

最合适的定位是：

```text
HermesAgent = 用户与 DDD 漫剧生产系统之间的智能领域协调入口。
```

## 18. Hermes 到底是不是一个 Agent

先给结论：

```text
Hermes 可以做成 Agent，但它不是“负责生成内容的创作 Agent”，而是“负责理解、路由、协调、解释和回传的协调 Agent”。
```

更通俗一点：

```text
CreativeAgent 像编剧、导演、画师。
ReviewAgent 像审片老师、质检员。
OperatorAgent 像模型运维、成本分析师。
HermesAgent 像制片主任 + 场务调度 + 导演助理。
```

它自己不应该随便创作最终业务产物，而是负责把用户的话翻译成系统能执行的生产动作。

比如用户说：

```text
第 3 集节奏太慢，帮我重做分镜，开头要更抓人。
```

Hermes 不应该直接改 `Storyboard`。

它应该拆解成：

```text
用户意图：修改第 3 集分镜
目标对象：episode_003 的 Storyboard
目标阶段：storyboard revision
需要上下文：原剧本、原分镜、角色视觉圣经、节奏知识库
允许动作：生成 StoryboardChangeSet
禁止动作：直接覆盖锁定镜头、直接生成图片、跳过审批
下一步：请求 StageExecutor 执行 storyboard_revision Stage
```

所以，Hermes 是 Agent，但它是“协调型 Agent”。

## 19. Hermes 和普通聊天机器人的区别

普通聊天机器人通常是：

```text
用户输入 -> 大模型回答 -> 用户看答案
```

Hermes 是：

```text
用户输入 -> 意图识别 -> 领域对象定位 -> Workflow / Stage 路由 -> 上下文组装 -> 权限和策略校验 -> 请求执行 -> 结构化回传
```

对比表：

| 对比项 | 普通聊天机器人 | HermesAgent |
| --- | --- | --- |
| 核心目标 | 回答问题 | 协调领域工作流 |
| 是否理解领域对象 | 通常较弱 | 必须理解 Project、Episode、Shot、Artifact |
| 是否受 Workflow 约束 | 通常没有 | 必须受 WorkflowTemplate 约束 |
| 是否能直接写结果 | 通常只是文本输出 | 不能直接写领域对象 |
| 是否需要审计 | 较弱 | 必须保存意图、策略、快照、结果 |
| 是否能调模型 | 可以直接调 | 必须通过 ModelCallPoint |
| 是否能用知识库 | 可以自由拼上下文 | 必须通过 KnowledgePolicy |
| 输出形态 | 自然语言为主 | 结构化决策 + 可解释摘要 |

一句话：

```text
普通聊天机器人负责“聊明白”。
Hermes 负责“把事情送到正确的业务流程里办明白”。
```

## 20. Hermes 内部由哪些知识点组成

Hermes 不是一个单函数，也不是一个 Prompt。

它内部至少包含 10 个关键知识点。

```mermaid
flowchart TB
  Hermes[HermesAgent]

  Hermes --> Intent[1 Intent Understanding\n意图理解]
  Hermes --> Entity[2 Domain Entity Resolution\n领域对象定位]
  Hermes --> Route[3 Workflow Routing\n工作流路由]
  Hermes --> Context[4 Context Building\n上下文组装]
  Hermes --> Policy[5 Policy Guard\n策略约束]
  Hermes --> Knowledge[6 Knowledge Retrieval\n知识检索]
  Hermes --> Model[7 Model Governance Bridge\n模型治理桥接]
  Hermes --> Plan[8 Action Planning\n动作计划]
  Hermes --> Explain[9 Result Explanation\n结果解释]
  Hermes --> Trace[10 Trace & Audit\n追踪审计]
```

### 20.1 Intent Understanding：意图理解

Hermes 首先要判断用户到底想干什么。

常见意图包括：

| 用户说法 | Hermes 识别出的意图 |
| --- | --- |
| 帮我新建一个漫剧项目 | `create_project` |
| 把这本小说拆成 60 集 | `plan_episodes` |
| 第 3 集写剧本 | `generate_episode_script` |
| 把剧本拆分镜 | `generate_storyboard` |
| 第 8 镜脸崩了重跑 | `rerun_shot_image` |
| 比较百炼和火山哪个图像模型好 | `run_model_trial` |
| 把失败经验沉淀一下 | `create_failure_case` |

意图理解不是简单分类，还要判断：

- 用户是否已经指定项目。
- 用户是否已经指定分集。
- 用户是否在修改已有产物。
- 用户是否想重跑局部。
- 用户是否涉及审批、锁定或模型切换。

### 20.2 Domain Entity Resolution：领域对象定位

Hermes 必须知道用户说的“这个”“那一集”“第 8 镜”对应系统里的哪个对象。

```text
“这个项目” -> project_id
“第 3 集” -> episode_id
“第 8 镜” -> shot_id
“这张图” -> artifact_id
“刚才那个模型” -> model_trial_result_id 或 model_binding_id
```

这一步很关键。

如果定位错对象，后面的 Workflow 再正确也会执行错地方。

### 20.3 Workflow Routing：工作流路由

Hermes 要把用户意图路由到正确的 Workflow 和 Stage。

```mermaid
flowchart LR
  Intent[用户意图] --> Router[WorkflowRouter]
  Router --> ProjectWF[project_bootstrap_workflow]
  Router --> StoryWF[story_planning_workflow]
  Router --> BoardWF[storyboard_workflow]
  Router --> ImageWF[shot_image_workflow]
  Router --> TrialWF[model_trial_workflow]
```

比如：

| 意图 | Workflow | Stage |
| --- | --- | --- |
| `create_project` | `project_bootstrap_workflow` | `create_project` |
| `generate_episode_script` | `story_planning_workflow` | `episode_script` |
| `generate_storyboard` | `storyboard_workflow` | `storyboard` |
| `rerun_shot_image` | `shot_image_workflow` | `image_generate` |
| `run_model_trial` | `model_trial_workflow` | `trial_run` |

Hermes 只能推荐和请求执行，不能绕过 Workflow 自己执行。

### 20.4 Context Building：上下文组装

Hermes 要为下游 Agent 准备“工作包”。

这个工作包可以叫：

```text
AgentContextPackage
```

它像一个任务文件夹，把本次执行需要的信息都放进去。

```mermaid
flowchart TB
  Context[AgentContextPackage]
  Context --> Project[project_context]
  Context --> Episode[episode_context]
  Context --> Story[story_context]
  Context --> Character[character_context]
  Context --> Continuity[continuity_context]
  Context --> Knowledge[knowledge_context]
  Context --> Policy[policy_context]
  Context --> Model[model_binding_context]
  Context --> Input[stage_input]
  Context --> Constraints[constraints]
```

各部分含义：

| 上下文 | 说明 |
| --- | --- |
| `project_context` | 项目题材、平台、目标风格 |
| `episode_context` | 当前分集、前后集摘要 |
| `story_context` | 剧本、节拍、冲突、反转 |
| `character_context` | 角色设定、视觉圣经、参考图 |
| `continuity_context` | 连续性要求、上一镜头状态 |
| `knowledge_context` | RAG 检索出的经验和引用 |
| `policy_context` | AgentPolicy、KnowledgePolicy、审批策略 |
| `model_binding_context` | 当前调用点允许使用的模型绑定快照 |
| `stage_input` | 当前 Stage 的输入数据 |
| `constraints` | 时长、镜头数量、平台比例、禁止事项 |

### 20.5 Policy Guard：策略约束

Hermes 必须先检查“能不能做”。

```text
能不能重跑？
Artifact 是否锁定？
这个用户有没有权限？
这个 Stage 是否允许直接执行？
是否需要审批？
是否允许使用某类知识？
是否允许切换模型？
```

策略约束来自：

- `AgentPolicy`
- `WorkflowPolicy`
- `ApprovalPolicy`
- `KnowledgePolicy`
- `ModelSelectionPolicy`
- `ArtifactLockPolicy`

这一步的本质是：

```text
先判断边界，再执行智能。
```

### 20.6 Knowledge Retrieval：知识检索

Hermes 可以决定是否需要查知识库。

但它不能自由搜索所有资料。

```mermaid
flowchart LR
  Hermes[HermesAgent] --> Need{需要知识?}
  Need -->|否| Skip[跳过 RAG]
  Need -->|是| Policy[KnowledgePolicy]
  Policy --> Query[生成受控查询]
  Query --> Retriever[KnowledgeRetriever]
  Retriever --> Chunk[KnowledgeChunk]
  Chunk --> Citation[KnowledgeCitation]
  Citation --> Package[AgentContextPackage]
```

示例：

```text
用户要求：开头更抓人
Hermes 判断：需要查“爆款开头钩子”和“分镜节奏案例”
KnowledgePolicy 限制：只能查 approved 的 storyboard 案例
检索结果：3 条成功案例 + 2 条失败案例
注入方式：进入 knowledge_context，并带 citation
```

### 20.7 Model Governance Bridge：模型治理桥接

Hermes 不直接调用模型，但它要知道本次任务涉及哪些模型调用点。

比如分镜阶段：

```text
storyboard.shot.build
```

图片阶段：

```text
shot.image.generate
```

模型试用阶段：

```text
model.trial.run
```

Hermes 只负责把调用点交给 StageExecutor。

真正的模型绑定和调用链路是：

```text
ModelCallPoint -> ModelBindingSnapshot -> ProviderAdapter -> ModelInvocation
```

### 20.8 Action Planning：动作计划

Hermes 的核心输出不是“最终内容”，而是“下一步动作计划”。

例如：

```json
{
  "intent": "rerun_shot_image",
  "target_workflow": "shot_image_workflow_v1",
  "target_stage": "image_generate",
  "target_entities": {
    "project_id": "project_001",
    "episode_id": "episode_003",
    "shot_id": "shot_008"
  },
  "required_checks": [
    "artifact_lock_check",
    "shot_status_check",
    "model_binding_check"
  ],
  "next_action": "request_step_execution"
}
```

### 20.9 Result Explanation：结果解释

执行完成后，Hermes 要把系统结果翻译成人能理解的话。

系统返回可能是：

```text
StageRun completed, artifact_id=image_008_v3, selected=false, quality_score=0.82
```

Hermes 应该解释成：

```text
第 8 镜已经重新生成 4 张候选图，当前自动评分最高的是第 3 张，角色脸部一致性较好，但光线比上一镜偏冷，建议导演复核后再锁定。
```

### 20.10 Trace & Audit：追踪审计

Hermes 每次协调都要留下记录。

至少记录：

- 用户原始输入。
- 识别出的意图。
- 定位到的领域对象。
- 推荐的 Workflow / Stage。
- 使用的 AgentPolicy。
- 使用的 KnowledgePolicy。
- 触发的 StageRun / StepRun。
- 最终返回摘要。

这保证以后能回答：

```text
为什么 Hermes 当时让系统执行了这个阶段？
它用了哪些上下文？
它有没有绕过审批？
它有没有使用未审核知识？
```

## 21. Hermes 的整体架构流程图

从用户请求到系统执行，可以分成 8 层。

```mermaid
flowchart TB
  U[用户 / 导演 / 运营] --> API[接口层\nChat API / Command API]
  API --> H[HermesAgent\n领域协调入口]

  H --> I[IntentClassifier\n意图识别]
  H --> E[EntityResolver\n领域对象定位]
  H --> R[WorkflowRouter\n工作流路由]
  H --> C[DomainContextBuilder\n上下文组装]

  I --> D1[IntentDecision\n意图决策]
  E --> D2[TargetEntitySnapshot\n目标对象快照]
  R --> D3[WorkflowStagePlan\n工作流阶段计划]
  C --> D4[AgentContextPackage\nAgent 上下文包]

  D1 --> G[Guard Layer\n策略与权限守卫]
  D2 --> G
  D3 --> G
  D4 --> G

  G --> AP[AgentPolicy]
  G --> KP[KnowledgePolicy]
  G --> MP[ModelSelectionPolicy]
  G --> LP[ArtifactLockPolicy]

  G --> EX[StageExecutor]
  EX --> BA[BoundAgent\nCreative / Review / Operator]
  BA --> CV[ContractValidator]
  CV --> DS[DomainService]
  DS --> AGG[Aggregate\nProject / Storyboard / Artifact]
  DS --> EVT[DomainEvent / Outbox]

  EX --> SR[StageRun / StepRun]
  EX --> MI[ModelInvocation]
  EX --> KU[KnowledgeUsage]

  SR --> H
  MI --> H
  KU --> H
  H --> RESP[用户可读摘要 + 下一步建议]
```

这张图可以这样理解：

```text
Hermes 站在入口处，不直接生产内容。
它先识别、定位、路由、组装上下文。
然后通过 Guard Layer 检查策略。
最后把任务交给 StageExecutor。
StageExecutor 再调用真正的领域 Agent。
```

## 22. Hermes 的内部模块架构

推荐把 Hermes 拆成多个小模块，而不是写成一个大类。

```mermaid
classDiagram
  class HermesAgent {
    +handle(user_request)
    +coordinate(plan)
    +summarize(result)
  }

  class IntentClassifier {
    +classify(message, context)
  }

  class EntityResolver {
    +resolve(intent, context)
  }

  class WorkflowRouter {
    +route(intent, entities)
  }

  class DomainContextBuilder {
    +build(stage_plan, entities)
  }

  class PolicyGuard {
    +check(plan, context)
  }

  class StageRequestPlanner {
    +create_request(plan, context)
  }

  class ResultSummarizer {
    +summarize(stage_result)
  }

  HermesAgent --> IntentClassifier
  HermesAgent --> EntityResolver
  HermesAgent --> WorkflowRouter
  HermesAgent --> DomainContextBuilder
  HermesAgent --> PolicyGuard
  HermesAgent --> StageRequestPlanner
  HermesAgent --> ResultSummarizer
```

每个模块职责：

| 模块 | 职责 | 通俗理解 |
| --- | --- | --- |
| `HermesAgent` | 总协调入口 | 制片主任 |
| `IntentClassifier` | 判断用户想干什么 | 听懂人话 |
| `EntityResolver` | 找到项目、分集、镜头、产物 | 找到具体工作对象 |
| `WorkflowRouter` | 匹配 Workflow / Stage | 找到正确流程 |
| `DomainContextBuilder` | 组装上下文包 | 准备资料袋 |
| `PolicyGuard` | 检查权限、锁定、审批、策略 | 门禁保安 |
| `StageRequestPlanner` | 生成执行请求 | 填派工单 |
| `ResultSummarizer` | 汇总执行结果 | 给导演汇报 |

## 23. Hermes 的一次完整执行流程

以“第 8 镜脸崩了，只重跑这一张图”为例。

```mermaid
sequenceDiagram
  participant U as 用户
  participant H as HermesAgent
  participant IC as IntentClassifier
  participant ER as EntityResolver
  participant WR as WorkflowRouter
  participant CB as ContextBuilder
  participant PG as PolicyGuard
  participant SE as StageExecutor
  participant IA as ImageAgent
  participant DS as DomainService

  U->>H: 第 8 镜脸崩了，只重跑这一张图
  H->>IC: 识别意图
  IC-->>H: rerun_shot_image
  H->>ER: 定位第 8 镜
  ER-->>H: project_id / episode_id / shot_id / artifact_id
  H->>WR: 匹配工作流
  WR-->>H: shot_image_workflow_v1 / image_generate Step
  H->>CB: 构建上下文
  CB-->>H: AgentContextPackage
  H->>PG: 检查策略
  PG-->>H: 允许局部重跑，未锁定
  H->>SE: 请求执行 image_generate StepRun
  SE->>IA: 按 AgentPolicy 调用图片 Agent
  IA-->>SE: 返回候选图结果
  SE->>DS: 写入 CandidateSet / Artifact
  DS-->>SE: 产生事件和 StepRun 结果
  SE-->>H: 返回执行结果
  H-->>U: 生成 4 张候选图，建议复核第 3 张
```

这条链路说明：

- Hermes 负责“听懂 + 派工 + 解释”。
- ImageAgent 负责“生成图片”。
- DomainService 负责“写入领域结果”。
- Workflow 和 Policy 负责“保证秩序”。

## 24. Hermes 为什么不能做成超级 Agent

如果 Hermes 变成超级 Agent，就会出现这个结构：

```text
Hermes = 意图识别 + Workflow + 创作 + 模型选择 + 模型调用 + 数据写入 + 审批 + 文件覆盖
```

这看起来简单，但架构上非常危险。

| 风险 | 后果 |
| --- | --- |
| 职责过大 | 所有业务规则堆在一个 Agent 里 |
| 不可测试 | 很难单独测试 Workflow、Policy、Contract |
| 不可复现 | 不知道每次为什么选择不同路径 |
| 不可治理 | 模型、Prompt、知识库都可能被绕过 |
| 不可扩展 | 后续加入新阶段会让 Hermes 越来越臃肿 |
| 不符合 DDD | 领域规则没有回到领域对象和领域服务 |

正确原则：

```text
Hermes 做协调。
Workflow 管流程。
AgentPolicy 管边界。
CreativeAgent 做创作。
Model Governance 管模型。
KnowledgePolicy 管知识。
DomainService 管写入。
Aggregate 管不变量。
```

## 25. Hermes 和领域 Agent 的关系

可以把 Hermes 看成“Agent 的 Agent”，但不能理解成“所有 Agent 的老板”。

更准确是：

```text
Hermes 是领域 Agent 路由器。
```

```mermaid
flowchart TB
  Hermes[HermesAgent\n领域协调入口]

  Hermes --> StoryAgent[StoryPlannerAgent\n剧本策划]
  Hermes --> BoardAgent[StoryboardDirectorAgent\n分镜导演]
  Hermes --> PromptAgent[ShotPromptAgent\n镜头 Prompt]
  Hermes --> ReviewAgent[QualityReviewAgent\n质量检查]
  Hermes --> TrialAgent[ModelTrialAgent\n模型试用]

  StoryAgent --> StoryStage[story_planning Stage]
  BoardAgent --> BoardStage[storyboard Stage]
  PromptAgent --> PromptStage[shot_prompt Stage]
  ReviewAgent --> ReviewStage[quality_review Stage]
  TrialAgent --> TrialStage[model_trial Stage]
```

注意：

```text
Hermes 不是直接命令这些 Agent 随便干活。
Hermes 是通过 StageExecutor 和 AgentPolicy 调用它们。
```

## 26. Hermes 的知识来源

Hermes 的判断不能只靠大模型“猜”。

它需要从系统里读取受控知识。

| 知识来源 | 用途 |
| --- | --- |
| `WorkflowTemplate` | 知道系统有哪些生产流程 |
| `StageDefinition` | 知道每个阶段能做什么 |
| `AgentPolicy` | 知道每类 Agent 的边界 |
| `PromptTemplate` | 知道提示词模板和输出要求 |
| `ModelCallPoint` | 知道模型调用入口 |
| `ModelBinding` | 知道当前绑定的模型和参数 |
| `KnowledgePolicy` | 知道能查哪些经验知识 |
| `Project / Episode` | 知道当前项目和分集背景 |
| `Storyboard / Shot` | 知道当前镜头结构 |
| `Artifact` | 知道已有产物和锁定状态 |
| `StageRun / StepRun` | 知道历史执行结果 |
| `ApprovalGate` | 知道哪些节点需要审批 |

如果没有这些知识，Hermes 就只是聊天 Agent。

有了这些知识，它才是领域协调 Agent。

## 27. Hermes 的输入、决策、输出三段式

Hermes 的核心可以拆成三段：

```mermaid
flowchart LR
  Input[输入\n用户消息 + 当前上下文] --> Decision[决策\n意图 + 对象 + Workflow + Policy]
  Decision --> Output[输出\n执行请求 + 解释 + 追踪信息]
```

### 27.1 输入层

输入包括：

- 用户自然语言。
- 当前项目。
- 当前分集。
- 当前选中的 Artifact。
- 上传附件。
- 用户身份和权限。
- 当前 Workflow 状态。

### 27.2 决策层

决策包括：

- 意图是什么。
- 目标对象是谁。
- 应该走哪个 Workflow。
- 应该执行哪个 Stage。
- 缺少哪些上下文。
- 是否需要追问用户。
- 是否允许执行。

### 27.3 输出层

输出包括：

- `HermesDecision`
- `StageExecutionRequest`
- `ClarificationQuestion`
- `ResultSummary`
- `TraceRecord`

## 28. HermesDecision 建议结构

Hermes 的决策应该结构化保存。

```json
{
  "decision_id": "hermes_decision_001",
  "intent": "generate_storyboard",
  "confidence": 0.92,
  "target_entities": {
    "project_id": "project_001",
    "episode_id": "episode_003",
    "source_artifact_id": "script_003_v2"
  },
  "workflow_plan": {
    "workflow_template_id": "storyboard_workflow_v1",
    "stage_name": "storyboard",
    "execution_mode": "manual_confirm_then_run"
  },
  "context_requirements": [
    "EpisodeScript",
    "CharacterVisualBible",
    "KnowledgePolicy"
  ],
  "policy_checks": [
    {
      "policy": "approval_policy",
      "result": "required"
    },
    {
      "policy": "knowledge_policy",
      "result": "allowed"
    }
  ],
  "next_action": "ask_user_confirmation",
  "explanation": "用户要求从第 3 集剧本生成分镜，需要进入 storyboard Stage，并在执行前确认是否使用知识库案例。"
}
```

这样做的好处：

- 可以审计。
- 可以回放。
- 可以调试。
- 可以做测试。
- 可以作为前端展示依据。

## 29. Hermes 的状态机

Hermes 自己也可以有状态，但这个状态是“协调状态”，不是业务产物状态。

```mermaid
stateDiagram-v2
  [*] --> Received
  Received --> IntentClassified
  IntentClassified --> EntityResolved
  EntityResolved --> Routed
  Routed --> ContextBuilt
  ContextBuilt --> PolicyChecked
  PolicyChecked --> NeedClarification
  PolicyChecked --> ReadyToExecute
  NeedClarification --> Received
  ReadyToExecute --> ExecutionRequested
  ExecutionRequested --> ResultReceived
  ResultReceived --> Summarized
  Summarized --> [*]
```

状态说明：

| 状态 | 含义 |
| --- | --- |
| `Received` | 收到用户请求 |
| `IntentClassified` | 已识别意图 |
| `EntityResolved` | 已定位领域对象 |
| `Routed` | 已匹配 Workflow / Stage |
| `ContextBuilt` | 已组装上下文 |
| `PolicyChecked` | 已完成策略检查 |
| `NeedClarification` | 信息不足，需要追问 |
| `ReadyToExecute` | 可以请求执行 |
| `ExecutionRequested` | 已请求 StageExecutor |
| `ResultReceived` | 收到执行结果 |
| `Summarized` | 已生成用户可读摘要 |

## 30. Hermes 的开发落地建议

不要一开始就做成复杂自主 Agent。

推荐逐步落地：

| 阶段 | 能力 | 目标 |
| --- | --- | --- |
| MVP-0 | 意图识别 + Workflow 推荐 | 先听懂用户要做什么 |
| MVP-1 | 领域对象定位 + 上下文组装 | 能找到具体项目、分集、镜头 |
| MVP-2 | 策略检查 + StageExecutionRequest | 能安全派工 |
| MVP-3 | 结果解释 + Trace 审计 | 能复盘每次协调 |
| MVP-4 | 多轮追问 + RAG 引用解释 | 能像导演助理一样沟通 |
| MVP-5 | 模型试用建议 + 生产复盘 | 能辅助优化生产系统 |

每一阶段都要坚持：

```text
先结构化，再智能化。
先可追踪，再自动化。
先边界清楚，再能力增强。
```

## 31. 最后再回答一次：Hermes 到底是什么

Hermes 不是一个普通聊天机器人。

Hermes 也不应该是一个自由发挥的超级 Agent。

在这套 DDD 漫剧系统里，Hermes 最准确的定义是：

```text
Hermes 是一个受 Workflow、Policy、Contract、Model Governance 和 KnowledgePolicy 约束的领域协调 Agent。
```

它的核心价值不是“自己生成一切”，而是：

```text
听懂用户意图
找到领域对象
匹配生产流程
组装执行上下文
检查策略边界
请求正确 Agent 执行
解释执行结果
留下可审计轨迹
```

所以最终定位是：

```text
HermesAgent = DDD 漫剧生产系统的智能调度入口。
```
