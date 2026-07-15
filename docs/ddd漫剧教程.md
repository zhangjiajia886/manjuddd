# DDD 领域漫剧实施计划教程

## 1. 这份教程要解决什么问题

这份教程用于解释 `ddd领域漫剧实施计划.md` 为什么这样设计。

可以把这个系统想象成一个“AI 漫剧生产工厂”。

普通 AI 生成工具像是：

```text
输入一句话 -> 调一次模型 -> 得到一张图或一段视频
```

但真正做漫剧不是这样。漫剧生产更像拍短剧：

```text
小说/IP
  -> 分集
  -> 剧本
  -> 角色设定
  -> 分镜
  -> 图片
  -> 视频
  -> 配音
  -> 字幕
  -> 合成
  -> 成片
```

每一步都可能失败、需要人工看、需要重跑、需要锁定好结果、需要记录成本，还要保证角色和画风不要飘。

所以这份实施计划的核心思想是：

- 不把系统做成一堆零散接口。
- 不让 Agent 自由发挥到不可控。
- 不只保存最终视频，而是保存每一步产物。
- 不只追求“能生成”，而是追求“可控、可恢复、可审批、可复现”。

一句话总结：

```text
用 DDD 管业务对象，用 HermesAgent 接住自然语言入口，用 Workflow 管生产流程，用 Agent 做创作策略，用 Model Governance 管模型治理，用 Artifact 保存每一步结果。
```

### 1.1 先看一张总览图

```mermaid
flowchart LR
  User[用户 / 导演] --> Hermes[HermesAgent\n意图理解 / 派工 / 解释]
  Hermes --> Project[Project 项目]
  Project --> Episode[Episode 分集]
  Hermes --> Workflow[WorkflowRun 生产流程]
  Episode --> Workflow
  Workflow --> Story[剧本 / 分镜]
  Workflow --> Character[角色 / 视觉圣经]
  Workflow --> ModelGov[Model Governance 模型治理]
  ModelGov --> Model[LLM / 图片 / 视频 / 音频模型]
  Model --> Artifact[Artifact 图片 / 视频 / 音频 / 文本产物]
  Artifact --> Review[审批 / 评分 / 锁定]
  Review --> Delivery[成片交付]
  Artifact --> Knowledge[Knowledge 经验知识库]
  Knowledge --> Hermes
  Knowledge --> Workflow
```

这张图表达的是：

- `HermesAgent` 是用户自然语言入口，负责理解、派工、检查边界和解释结果。
- `WorkflowRun` 决定生产顺序。
- `Agent` 在固定阶段内创作。
- `Model Governance` 决定模型怎么被安全、可追踪地调用。
- `Artifact` 保存每一步结果。
- `Knowledge` 把经验反哺下一次生产。

### 1.2 怎么阅读这份教程

如果你刚接触 DDD，建议按这个顺序读：

```text
先理解 DDD 是什么
  -> 再理解四层架构
  -> 再理解限界上下文
  -> 再理解聚合 / 实体 / 值对象
  -> 再理解 HermesAgent 如何接住用户自然语言入口
  -> 再理解 Workflow
  -> 再理解 Agent 为什么要被固定
  -> 再理解 Model Governance
  -> 最后理解 RAG 知识库
```

如果你已经懂 DDD，可以重点看：

- `HermesAgent` 如何把用户自然语言转成受控的 Workflow / Stage 请求。
- `Model Governance Context`。
- `Workflow` 如何固定 Agent。
- `Artifact / StageRun / ModelInvocation` 如何形成追踪链路。
- `Knowledge Context` 如何沉淀生产经验。


## 2. 为什么要用 DDD

### 2.1 DDD 是什么

DDD 全称是 Domain-Driven Design，中文通常叫“领域驱动设计”。

通俗理解：

```text
先把业务世界里的重要东西想清楚，再写代码。
```

比如漫剧业务里真正重要的不是接口名，也不是数据库表，而是这些东西：

- 项目 Project
- 分集 Episode
- 角色 Character
- 视觉圣经 VisualBible
- 分镜 Storyboard
- 镜头 Shot
- 产物 Artifact
- 工作流 WorkflowRun
- 审批 ApprovalGate
- 模型调用 ModelInvocation

DDD 的好处是，系统会围绕这些“业务对象”组织，而不是围绕某个页面、某个接口或某个模型 SDK 组织。

### 2.2 为什么漫剧系统特别适合 DDD

漫剧生产链路很长，而且有大量中间决策。

如果不用 DDD，系统很容易变成这样：

```text
generate_story.py
  -> generate_character.py
  -> generate_image.py
  -> generate_video.py
  -> compose.py
```

短期能跑，长期会出现问题：

- 不知道某个图片属于哪个镜头。
- 不知道某次模型调用用了什么参数。
- 不知道为什么这个角色突然变脸。
- 不知道失败后从哪里继续。
- 不知道人工审批通过的是哪个版本。
- 不知道成本花在哪个阶段。

DDD 的价值就是把这些事情变成清晰对象：

```text
Shot 记录镜头
Artifact 记录图片/视频/音频产物
ModelInvocation 记录模型调用
StageRun 记录阶段执行事实
ApprovalGate 记录人工审批
```

这样系统不仅“能生成”，还能“讲得清楚每一步发生了什么”。

### 2.3 DDD 里几个最重要的专业词

#### Entity：实体

实体是“有身份”的对象。

通俗说：

```text
只要这个东西换了属性以后，还是同一个东西，它就是实体。
```

例子：

- `Character`：女主换了衣服，还是同一个女主。
- `Shot`：第 8 个镜头重写了 Prompt，还是同一个镜头。
- `Artifact`：一张图被评分、锁定，还是同一个产物。

实体通常有 `id`。

#### Value Object：值对象

值对象没有独立身份，只描述一个属性或一组属性。

通俗说：

```text
只关心它的内容，不关心它是谁。
```

例子：

- `CameraPlan`：景别、机位、镜头运动。
- `ColorPalette`：主色、辅色、禁用色。
- `ModelHealthStatus`：healthy / degraded / unavailable。

如果两个 `CameraPlan` 内容完全一样，就可以认为它们等价。

#### Aggregate：聚合

聚合是一组必须一起维护规则的对象。

通俗说：

```text
一组对象不能随便从外面乱改，必须通过一个总入口改。
```

例如 `Storyboard` 聚合里有很多 `Shot`。

错误做法：

```text
外部代码直接修改某个 Shot.index
```

正确做法：

```text
Storyboard.reorder_shots()
  -> 统一检查 index 是否连续
  -> 统一更新 Shot 顺序
```

#### Aggregate Root：聚合根

聚合根就是聚合的入口。

```text
外部只能找聚合根办事，不能绕进去乱改内部对象。
```

例子：

| 聚合根 | 内部对象 |
| --- | --- |
| Project | Episode、NovelChapter |
| Storyboard | Shot、Scene |
| WorkflowRun | StageRun、StepRun、ApprovalGate |
| ModelTrialSession | ModelTrialResult |

#### Rich Domain Model：充血模型

充血模型不是“字段很多”，而是“对象自己有业务规则和行为”。

错误理解：

```text
class ModelBinding:
  call_point_id
  model_id
  parameters
```

这只是数据结构，不是充血模型。

正确理解：

```text
ModelBinding.validate_against(call_point, capability, provider)
ModelBinding.activate()
ModelBinding.deactivate()
ModelBinding.replace_model(selection_decision)
```

也就是说，`ModelBinding` 不只是保存“绑定了哪个模型”，它还要知道：

- 这个供应商是否启用。
- 这个模型是否支持目标模态。
- 这个调用点是否需要参考图。
- 成本是否超过预算。
- 质量分是否达标。
- 是否来自合法的选择决策。

这就是充血。

#### Anemic Domain Model：贫血模型

贫血模型就是对象只有字段，没有规则。

```text
对象只保存数据，所有判断都写在 service 或接口里。
```

贫血模型不一定永远错误。对于大规模模型目录这种“主要用来查询”的东西，偏贫血是合理的。

例如：

- `ModelCatalog`：查询几百个模型。
- `ModelRegistry`：同步模型列表。
- `KnowledgeChunk`：保存切出来的知识片段。

这些对象主要承担检索、展示、同步，不适合做成很重的充血聚合。

#### 半充血、轻充血、混合式充血

实际项目不是非黑即白。

```text
核心规则多 -> 充血
主要查询多 -> 贫血
有少量规则 -> 轻充血 / 半充血
```

在模型治理里就是：

| 对象 | 适合模式 | 原因 |
| --- | --- | --- |
| ModelProvider | 半充血 | 管启用、禁用、健康状态 |
| ModelCapability | 轻充血 | 管能力匹配 |
| ModelCatalog / ModelRegistry | 偏贫血 | 管几百个模型同步和查询 |
| ModelCallPoint | 充血 | 管调用点规则、预算、Schema |
| ModelBinding | 充血 | 管生产绑定校验 |
| ModelTrialSession | 充血 | 管批量评测流程 |
| ModelSelectionDecision | 充血 | 管选择、淘汰、晋级生产绑定 |

这就是文档里说的“混合式充血模型”。

## 3. 分层架构为什么这样设计

实施计划里把系统分为四层：

```mermaid
flowchart TB
  Interfaces[interfaces 接口层\nFastAPI / DTO / SSE]
  Application[application 应用层\nCommand / UseCase / Orchestrator]
  Domain[domain 领域层\n聚合 / 实体 / 值对象 / 领域规则]
  Infrastructure[infrastructure 基础设施层\nDB / Storage / Queue / Provider Adapter]

  Interfaces --> Application
  Application --> Domain
  Application --> Infrastructure
  Infrastructure --> Domain
```

文字版：

```text
interfaces        接口层
application       应用层
domain            领域层
infrastructure    基础设施层
```

### 3.1 接口层 interfaces

接口层负责和外部打交道。

比如：

- FastAPI REST 接口
- WebSocket / SSE 进度推送
- Pydantic DTO
- 前端请求和响应

它只负责“接请求、还结果”，不应该写核心业务规则。

错误做法：

```text
API 接口里直接判断镜头能不能重跑、Artifact 能不能覆盖。
```

正确做法：

```text
API 接收请求 -> 调用 Application Service -> 由 Domain 判断规则。
```

### 3.2 应用层 application

应用层负责组织一次业务用例。

比如：

- 创建项目
- 启动工作流
- 执行下一阶段
- 重跑某个 Shot
- 审批某个 Artifact

应用层像“项目经理”，它知道要调用哪些对象完成一个任务，但不应该承载最核心的业务规则。

### 3.3 领域层 domain

领域层是系统最重要的部分。

这里放：

- Project
- Episode
- Character
- Storyboard
- Shot
- Artifact
- WorkflowRun
- StageRun
- ApprovalGate

领域层负责业务规则。

比如：

- 已锁定 Artifact 不允许被普通重跑覆盖。
- StageRun 依赖未完成不能运行。
- Shot index 在同一个 Storyboard 内必须连续。
- waiting_approval 状态不能自动进入下一阶段。

这些规则不能散落在接口、数据库或模型调用代码里，必须在领域层集中表达。

### 3.4 基础设施层 infrastructure

基础设施层负责具体技术实现。

比如：

- 数据库 Repository
- 对象存储 S3 / OSS / MinIO
- 队列 Celery / RQ / Arq
- 模型 SDK 调用
- Outbox 事件投递

基础设施层可以换。比如今天用 OpenAI，明天用其他模型供应商，领域层不应该被影响。

## 4. 什么是限界上下文

限界上下文是 DDD 里的一个重要概念。

通俗理解：

```text
把一个大系统拆成几个业务边界清楚的小世界。
```

漫剧系统里，不同人关心的东西不一样：

- 编剧关心故事、节奏、冲突。
- 导演关心分镜、景别、表演、情绪。
- 美术关心角色、服装、场景、画风。
- 技术运营关心模型、成本、失败率。
- 剪辑交付关心合成、字幕、发布规格。

所以实施计划拆成多个上下文：

```mermaid
flowchart LR
  Project[Project Context\n项目 / 小说 / 分集]
  Story[Story Planning Context\n创意 / 结构 / 剧本]
  Character[Character Context\n角色 / 视觉圣经 / 参考图]
  Storyboard[Storyboard Context\n场次 / 镜头 / Prompt]
  Media[Media Context\n媒体任务 / Artifact]
  ModelGov[Model Governance Context\n供应商 / 能力 / 调用点 / 绑定]
  Workflow[Workflow Context\n模板 / 运行 / 审批 / 重跑]
  Knowledge[Knowledge Context\n经验 / 案例 / RAG]
  Delivery[Delivery Context\n合成 / 导出 / 发布]

  Project --> Story
  Story --> Character
  Story --> Storyboard
  Character --> Storyboard
  Workflow --> Project
  Workflow --> Story
  Workflow --> Character
  Workflow --> Storyboard
  Workflow --> Media
  Workflow --> Delivery
  Media --> ModelGov
  Knowledge --> Story
  Knowledge --> Storyboard
  Knowledge --> Media
  Media --> Delivery
```

表格版：

| 上下文 | 负责什么 |
| --- | --- |
| Project Context | 项目、小说、章节、分集 |
| Story Planning Context | 创作意图、戏剧结构、剧本 |
| Character Context | 角色、视觉圣经、参考图 |
| Storyboard Context | 场次、镜头、分镜、Prompt |
| Media Context | 媒体任务、图片、视频、音频、Artifact |
| Model Governance Context | 模型供应商、模型能力、调用点、绑定、调用事实、试用评测 |
| Workflow Context | 阶段编排、运行状态、审批、重跑、恢复 |
| Knowledge Context | 生产经验、失败案例、RAG 检索、知识引用 |
| Delivery Context | 合成、导出、成片、发布包 |

这样拆的好处：

- 每个模块职责清楚。
- 后续团队可以分工开发。
- 某个上下文变复杂时，不会污染整个系统。
- 业务语言更稳定。

## 5. 核心对象怎么理解

### 5.1 Project：项目

Project 是一个漫剧项目。

它像一个文件夹，里面有：

- 原始小说
- 分集计划
- 角色设定
- 分镜
- 产物
- 成片

为什么需要 Project？

因为所有东西都必须有归属。否则一张图、一段视频、一段配音不知道属于哪个项目。

### 5.2 Episode：分集

Episode 是某一集。

短剧和漫剧通常不是一次做完整部，而是一集一集生产。

Episode 承载：

- 本集目标
- 本集剧本
- 本集分镜
- 本集成片

### 5.3 Character：角色

Character 不只是名字。

它包括：

- 角色性格
- 人物关系
- 外貌设定
- 服装
- 参考图
- 声线

漫剧中角色一致性很关键。观众不能接受女主上一镜头像 A，下一镜头像 B。

所以角色要有 VisualBible 和 ReferenceAsset。

### 5.4 VisualBible：视觉圣经

VisualBible 可以理解为“角色视觉说明书”。

它会规定：

- 年龄感
- 发型
- 五官特征
- 服装风格
- 颜色搭配
- 体型
- 气质
- 禁止变化的关键特征

为什么叫“圣经”？

因为后面所有图片、视频都要遵守它。

### 5.5 Storyboard：分镜

Storyboard 是把剧本变成镜头计划。

不是简单切句子，而是导演设计：

- 这一镜头拍谁？
- 用什么景别？
- 镜头多长？
- 情绪是什么？
- 前后动作如何衔接？
- 台词在哪里出现？

Storyboard 是从文字到画面的关键桥梁。

### 5.6 Shot：镜头

Shot 是最小创作单元。

为什么 Shot 很重要？

因为重跑不能总是重跑整集。

如果第 8 个镜头的手崩了，只应该重跑第 8 个镜头，而不是重跑整集。

所以设计里强调：

```text
Shot 必须支持局部重跑。
```

### 5.7 Artifact：产物

Artifact 是生成出来的东西。

它可以是：

- 剧本文本
- 分镜表
- 角色参考图
- 镜头图片
- 镜头视频
- 配音音频
- 字幕文件
- 最终成片

为什么不用简单文件路径？

因为 Artifact 还要记录：

- 谁生成的
- 属于哪个对象
- 用哪个模型生成
- 是否被锁定
- 质量评分是多少
- 成本是多少
- 是否可复用

Artifact 是“生产资产”，不是普通文件。

### 5.8 WorkflowRun：工作流运行实例

Workflow 是生产流程模板。

WorkflowRun 是某次实际运行。

类比：

```text
菜谱 = WorkflowTemplate
这次做菜 = WorkflowRun
每一步炒菜/炖汤 = StageRun
最后做出来的菜 = Artifact
```

每次启动一个项目或一集生产，都会产生 WorkflowRun。

## 6. 为什么要有 HermesAgent

### 6.1 HermesAgent 是自然语言入口的派工员

用户通常不会按系统字段说话。

用户更可能说：

```text
第 8 镜脸崩了，帮我只重跑这一张图。
```

但系统真正需要的是：

```text
project_id
episode_id
shot_id
artifact_id
workflow_run_id
target_stage
rerun_policy
lock_status
approval_status
```

`HermesAgent` 的作用就是把人的话翻译成系统能执行的结构化动作。

通俗理解：

```text
HermesAgent = 制片主任 + 场务调度 + 导演助理。
```

它不亲自写剧本、不亲自画图、不亲自剪视频，而是判断：

```text
这件事该交给哪个 Workflow？
该进入哪个 Stage？
该调用哪个专业 Agent？
需要哪些上下文？
有没有权限、锁定、审批限制？
执行完以后怎么给用户解释？
```

### 6.2 HermesAgent 和普通意图识别 Agent 的区别

普通意图识别 Agent 只回答：

```text
用户想干什么？
```

`HermesAgent` 要继续回答：

```text
用户要操作哪个业务对象？
当前业务状态允许不允许？
应该进入哪个 Workflow / Stage？
下游 Agent 需要哪些上下文？
执行结果如何追踪和解释？
```

对比：

| 能力 | 普通 IntentAgent | HermesAgent |
| --- | --- | --- |
| 识别意图 | 有 | 有 |
| 抽取参数 | 有 | 有 |
| 定位领域对象 | 弱 | 强 |
| 路由 Workflow / Stage | 通常没有 | 有 |
| 检查审批、锁定、权限 | 通常没有 | 有 |
| 组装 AgentContextPackage | 通常没有 | 有 |
| 解释 StageRun / Artifact 结果 | 通常没有 | 有 |

所以可以自己写 `IntentClassifier`，但它更适合作为 `HermesAgent` 的内部模块，而不是完整替代 `HermesAgent`。

### 6.3 HermesAgent 的工作流程

```mermaid
flowchart TB
  User[用户自然语言] --> Hermes[HermesAgent]
  Hermes --> Intent[IntentClassifier\n听懂用户要做什么]
  Intent --> Entity[EntityResolver\n找到项目 / 分集 / 镜头 / 产物]
  Entity --> Router[WorkflowRouter\n匹配 Workflow / Stage]
  Router --> Context[DomainContextBuilder\n组装上下文包]
  Context --> Guard[PolicyGuard\n检查权限 / 审批 / 锁定 / 策略]
  Guard --> Allowed{允许执行?}
  Allowed -->|否| Explain[解释原因并给出下一步]
  Allowed -->|是| Executor[StageExecutor]
  Executor --> Agent[Creative / Review / Operator Agent]
  Agent --> Contract[ContractValidator]
  Contract --> Service[DomainService]
  Service --> Result[Artifact / StageRun / Event]
  Result --> Hermes
  Hermes --> UserResult[用户可读结果]
```

### 6.4 HermesAgent 不能做什么

为了保持 DDD 边界，`HermesAgent` 不能变成超级 Agent。

它不能：

- 直接覆盖 `Artifact`。
- 直接推进 `WorkflowRun` 状态机。
- 绕过 `ApprovalGate`。
- 自己选择供应商并直接调用业务模型 SDK。
- 让 RAG 脱离 `KnowledgePolicy` 自由搜索。
- 把自然语言结果直接写入领域对象。

正确原则：

```text
HermesAgent 负责理解和派工。
Workflow 负责流程。
StageExecutor 负责执行入口。
CreativeAgent 负责创作。
ReviewAgent 负责质检。
Model Governance 负责模型。
KnowledgePolicy 负责知识边界。
DomainService 负责写入领域结果。
```

## 7. 为什么要有 Workflow

### 7.1 Workflow 是生产流水线

漫剧不是一步完成，而是一条流水线：

```text
intent
  -> structure
  -> episode_script
  -> character_profile
  -> visual_bible
  -> reference_image
  -> storyboard
  -> shot_prompt
  -> image_generate
  -> video_generate
  -> tts
  -> compose
```

如果用代码硬编码这条链路，后续很难改。

比如：

- 抖音短剧要 60 秒。
- 快手短剧要 30 秒。
- B 站精品剧要加 BGM 和口型。
- 国漫风格要换模型。

所以用 WorkflowTemplate 把流程配置化。

### 7.2 WorkflowTemplate 是流程模板

WorkflowTemplate 定义：

- 有哪些阶段
- 阶段顺序是什么
- 谁依赖谁
- 哪些阶段需要审批
- 哪些阶段可以并发
- 哪些阶段可以缓存复用

它像生产工厂的 SOP。

### 7.3 StageRun 是阶段执行事实

StageRun 记录某个阶段真正执行过。

比如 image_generate 阶段：

- 什么时候开始
- 什么时候结束
- 输入是什么
- 输出是什么
- 成功还是失败
- 错误是什么
- 用了哪个模型

为什么要记录 StageRun？

因为没有 StageRun，就没有断点续跑。

系统失败后就不知道从哪一步恢复。

### 7.4 StepRun 是更细的执行记录

StageRun 是阶段级别。

StepRun 是 Shot 级别。

比如 image_generate 是一个 Stage，但里面可能有 50 个 Shot。

每个 Shot 的图片生成都可以是一个 StepRun。

这样第 23 个 Shot 失败，只重跑第 23 个。

## 8. 分阶段看懂漫剧架构流程图

这一节按真实漫剧生产顺序，把系统拆成几个阶段来看。每个阶段都说明：

- 业务上在做什么。
- DDD 里对应什么领域对象。
- Workflow 里对应什么执行事实。
- 会产生哪些 Artifact。
- 会记录哪些可追踪信息。

### 8.1 总体生产链路图

```mermaid
flowchart TB
  A[Project 创建项目] --> B[NovelImport 导入小说 / 大纲]
  B --> C[Episode 分集计划]
  C --> D[WorkflowRun 启动工作流]

  D --> E[Story Planning\n意图 / 结构 / 剧本]
  E --> F[Character Context\n角色设定 / 视觉圣经]
  F --> G[Storyboard Context\nScene / Shot / 分镜]
  G --> H[Continuity Check\n连续性检查]
  H --> I[Media Context\n图片 / 视频 / 音频]
  I --> J[Review & Lock\n审批 / 选择 / 锁定]
  J --> K[Delivery Context\n字幕 / 合成 / 导出]
  K --> L[Knowledge Context\n复盘 / 经验沉淀]

  M[Model Governance\n模型供应商 / 能力 / 调用点 / 绑定] --> E
  M --> F
  M --> G
  M --> I
  L --> E
  L --> G
  L --> I
```

这张图里的专业词：

| 词 | 解释 |
| --- | --- |
| `WorkflowRun` | 一次完整生产流程的运行实例 |
| `StageRun` | 某个阶段的一次执行事实 |
| `StepRun` | 更细粒度步骤，常用于单个 Shot |
| `Artifact` | 阶段产物，如剧本、分镜、图片、视频、音频 |
| `ModelInvocation` | 每一次模型调用记录 |
| `ApprovalGate` | 人工审批门 |
| `KnowledgeUsage` | 这次生产用了哪些知识库经验 |

### 8.2 阶段一：项目与分集规划

业务目标：把一个 IP、小说或大纲变成可生产的项目和分集计划。

```mermaid
flowchart LR
  Input[小说 / 大纲 / 创意] --> Project[Project 聚合根]
  Project --> Novel[SourceNovel / NovelChapter]
  Project --> Episode[Episode 分集]
  Episode --> Plan[EpisodePlan 分集计划]
  Plan --> Workflow[StartWorkflowRunCommand]
```

DDD 对象：

| 对象 | 类型 | 作用 |
| --- | --- | --- |
| `Project` | 聚合根 | 管理项目、IP、平台目标 |
| `SourceNovel` | 实体 | 原始小说或大纲 |
| `NovelChapter` | 实体 | 小说章节 |
| `Episode` | 聚合根或实体 | 单集生产单位 |
| `PlatformProfile` | 值对象 | 抖音、快手、B站等平台规格 |

这里用到的设计模式：

- `Factory Pattern`：创建 `Project`、`Episode` 初始结构。
- `Repository Pattern`：保存 `Project` 聚合。
- `Command Pattern`：`CreateProjectCommand`、`ImportNovelCommand`、`PlanEpisodeCommand`。

### 8.3 阶段二：文本策划与剧本生成

业务目标：把项目目标转成可拍摄、可分镜的故事结构。

```mermaid
flowchart TB
  Episode[Episode] --> IntentStage[intent StageRun]
  IntentStage --> Intent[CreativeIntent]
  Intent --> StructureStage[structure StageRun]
  StructureStage --> Structure[DramaticStructure]
  Structure --> ScriptStage[episode_script StageRun]
  ScriptStage --> Script[EpisodeScript / Beat]

  ModelGov[ModelCallPoint\nstory.intent.analysis\nstory.structure.build\nstory.episode_script.write] --> IntentStage
  ModelGov --> StructureStage
  ModelGov --> ScriptStage
```

核心专业词：

| 词 | 解释 |
| --- | --- |
| `CreativeIntent` | 创作意图，如题材、卖点、目标情绪 |
| `DramaticStructure` | 戏剧结构，如开场钩子、冲突升级、反转、高潮 |
| `EpisodeScript` | 单集剧本 |
| `Beat` | 剧情节拍，比场景更细的剧情推进单位 |
| `PromptTemplate` | 可版本化提示词模板 |
| `ContractValidator` | 检查 Agent 输出是否符合结构 |

这个阶段必须记录：

- `StageRun.input_snapshot`。
- `StageRun.output_snapshot`。
- `PromptTemplateSnapshot`。
- `ModelBindingSnapshot`。
- `ModelInvocation`。

为什么要这么细？

```text
因为剧本是后续分镜、角色、图片、视频的源头。
如果剧本阶段不可追踪，后面全部问题都很难复盘。
```

### 8.4 阶段三：角色与视觉圣经

业务目标：让角色在多镜头、多集里保持稳定。

```mermaid
flowchart TB
  Script[EpisodeScript] --> ProfileStage[character_profile StageRun]
  ProfileStage --> Character[Character / CharacterProfile]
  Character --> BibleStage[visual_bible StageRun]
  BibleStage --> Bible[CharacterVisualBible]
  Bible --> RefStage[reference_image StepRun]
  RefStage --> CandidateSet[CandidateSet 参考图候选]
  CandidateSet --> Decision[SelectionDecision 导演选择]
  Decision --> Locked[CharacterReferenceAsset 锁定]

  ModelGov[Model Governance\nLLM / Image ModelBinding] --> ProfileStage
  ModelGov --> BibleStage
  ModelGov --> RefStage
```

核心专业词：

| 词 | 解释 |
| --- | --- |
| `CharacterProfile` | 角色文字设定 |
| `CharacterVisualBible` | 角色视觉圣经，规定不可漂移的视觉特征 |
| `CharacterReferenceAsset` | 角色参考图资产 |
| `CandidateSet` | 多候选集合 |
| `SelectionDecision` | 导演选择记录 |
| `ArtifactLock` | 锁定机制，防止好结果被覆盖 |

这个阶段为什么重要？

```text
AI 漫剧最容易翻车的是角色不一致。
所以必须先把角色视觉资产稳定下来，再进入大量镜头生产。
```

### 8.5 阶段四：分镜导演与连续性治理

业务目标：把剧本转成镜头语言，并检查前后是否连贯。

```mermaid
flowchart TB
  Script[EpisodeScript] --> StoryboardStage[storyboard StageRun]
  Bible[CharacterVisualBible] --> StoryboardStage
  Knowledge[KnowledgePolicy\n分镜案例 / 失败案例] --> StoryboardStage

  StoryboardStage --> Storyboard[Storyboard 聚合根]
  Storyboard --> Scene[Scene 场次]
  Scene --> Shot[Shot 镜头]
  Shot --> Camera[CameraPlan]
  Shot --> Performance[PerformancePlan]
  Shot --> Rhythm[RhythmPlan]

  Storyboard --> Continuity[ContinuityReport]
  Continuity --> Fix[ChangeSet 修正建议]
```

核心专业词：

| 词 | 解释 |
| --- | --- |
| `Storyboard` | 分镜聚合根 |
| `Scene` | 场次，通常包含多个 Shot |
| `Shot` | 镜头，最小创作单元 |
| `CameraPlan` | 镜头怎么拍，如景别、机位、运动 |
| `PerformancePlan` | 角色怎么演，如动作、表情、情绪 |
| `RhythmPlan` | 节奏设计，如快切、停顿、慢推 |
| `ContinuityReport` | 连续性检查报告 |
| `ChangeSet` | Agent 提出的结构化变更集 |

这里的关键规则：

- `Shot.index` 必须连续。
- 锁定的 Shot 不能被普通重跑覆盖。
- Agent 不能直接改 `Storyboard`，只能提交 `ChangeSet`。
- `ContractValidator` 和领域规则通过后才能应用变更。

### 8.6 阶段五：单 Shot 图片生成

业务目标：把每个镜头 Prompt 生成多张候选图，然后评分、选择、锁定。

```mermaid
flowchart TB
  Shot[Shot / ShotPrompt] --> StepRun[image_generate StepRun]
  Ref[CharacterReferenceAsset] --> StepRun
  ModelGov[shot.image.generate\nModelBindingSnapshot] --> StepRun
  StepRun --> Invocation[ModelInvocation]
  Invocation --> Candidates[CandidateSet 图片候选]
  Candidates --> AutoScore[AutoQualityScore 自动评分]
  AutoScore --> Review[QualityReview 人工复核]
  Review --> Decision[SelectionDecision 选择最佳图]
  Decision --> Artifact[ImageArtifact 锁定]
```

核心专业词：

| 词 | 解释 |
| --- | --- |
| `ShotPrompt` | 单镜头图片或视频生成 Prompt |
| `ImageArtifact` | 图片产物 |
| `AutoQualityScore` | 自动质量评分 |
| `QualityReview` | 质量审查 |
| `StepRun` | 单镜头级别执行记录 |
| `ModelBindingSnapshot` | 当时使用的模型绑定快照 |

为什么用多候选？

```text
专业创作不是一次生成就采用，而是生成多个候选，再筛选最佳结果。
```

### 8.7 阶段六：视频、音频与合成

业务目标：从锁定图片生成视频，再补配音、字幕、BGM，最后合成成片。

```mermaid
flowchart TB
  Image[Locked ImageArtifact] --> VideoStep[video_generate StepRun]
  VideoStep --> Video[VideoArtifact]

  Script[DialogueLine] --> TTS[tts StepRun]
  TTS --> Audio[AudioArtifact]

  Video --> Compose[compose StageRun]
  Audio --> Compose
  Subtitle[SubtitleArtifact] --> Compose
  BGM[BGMArtifact] --> Compose
  Compose --> Final[FinalVideo]
  Final --> Package[PublishPackage]
```

核心专业词：

| 词 | 解释 |
| --- | --- |
| `VideoArtifact` | 视频产物 |
| `AudioArtifact` | 音频产物 |
| `DialogueLine` | 台词行 |
| `SubtitleArtifact` | 字幕产物 |
| `CompositionPlan` | 合成计划 |
| `RenderJob` | 渲染任务 |
| `FinalVideo` | 最终成片 |
| `PublishPackage` | 发布包，包含平台规格、封面、字幕等 |

这个阶段要注意：

- 视频生成通常是异步任务。
- TTS 可能需要音色、情绪、语速参数。
- 合成阶段要处理比例、码率、字幕、安全区。
- 成片终审通常需要 `ApprovalGate`。

### 8.8 阶段七：复盘与知识沉淀

业务目标：把生产过程中的成功经验、失败案例、导演选择理由沉淀进知识库。

```mermaid
flowchart TB
  Workflow[WorkflowRun] --> Artifacts[Artifacts]
  Workflow --> Invocations[ModelInvocations]
  Workflow --> Reviews[QualityReviews]
  Reviews --> Case[CaseStudy 成功案例]
  Reviews --> Failure[FailureCase 失败案例]
  Invocations --> ModelPerf[模型参数表现]
  Artifacts --> KnowledgeSource[KnowledgeSource]
  Case --> KnowledgeChunk[KnowledgeChunk]
  Failure --> KnowledgeChunk
  ModelPerf --> KnowledgeChunk
  KnowledgeChunk --> NextRun[下一次 Workflow 检索]
```

核心专业词：

| 词 | 解释 |
| --- | --- |
| `KnowledgeSource` | 原始知识来源 |
| `KnowledgeChunk` | 切分后的知识片段 |
| `CaseStudy` | 成功案例复盘 |
| `FailureCase` | 失败案例复盘 |
| `KnowledgeUsage` | 某次 Workflow 使用知识的记录 |
| `KnowledgeCitation` | 知识引用来源 |

这一步让系统从“只会生成”变成“会积累经验”。

### 8.9 阶段对象总表

| 阶段 | 主要上下文 | 核心领域对象 | 主要执行记录 | 主要产物 |
| --- | --- | --- | --- | --- |
| 项目创建 | Project | Project、Episode、PlatformProfile | Command、Repository | Project 记录 |
| 文本策划 | Story Planning | CreativeIntent、DramaticStructure、EpisodeScript | StageRun、ModelInvocation | 剧本、节拍 |
| 角色视觉 | Character | Character、VisualBible、ReferenceAsset | StageRun、StepRun、ApprovalGate | 角色设定、参考图 |
| 分镜导演 | Storyboard | Storyboard、Scene、Shot、CameraPlan | StageRun、ChangeSet | 分镜表、镜头 Prompt |
| 连续性治理 | Storyboard / Workflow | ContinuityContext、ContinuityReport | StageRun | 连续性报告 |
| 图片生成 | Media / Model Governance | CandidateSet、ImageArtifact、ModelBinding | StepRun、ModelInvocation、QualityReview | 候选图、锁定图 |
| 视频音频 | Media | VideoArtifact、AudioArtifact、SubtitleArtifact | StepRun、ModelInvocation | 视频、配音、字幕 |
| 成片交付 | Delivery | CompositionPlan、RenderJob、FinalVideo | StageRun、ApprovalGate | 成片、发布包 |
| 经验沉淀 | Knowledge | CaseStudy、FailureCase、KnowledgeChunk | KnowledgeUsage | 可检索知识 |

### 7.10 一句话理解分阶段架构

```text
每个阶段都不是简单调用模型，而是：
输入快照 -> 领域对象 -> Agent / Model -> 结构化输出 -> 校验 -> Artifact -> 审批 / 锁定 -> 可追踪记录。
```

## 8. 为什么 Agent 要被 Workflow 固定

这是整个设计里非常关键的一点。

### 8.1 Agent 自由发挥的问题

如果系统设计成：

```text
用户输入 -> Agent 自己决定下一步 -> Agent 自己调用模型 -> Agent 自己写结果
```

短期看起来很智能，长期会非常危险。

问题包括：

- 每次执行路径不一样。
- 失败后不知道恢复到哪里。
- 不知道 Agent 为什么这么做。
- Agent 可能越过审批直接改结果。
- Agent 可能用错模型或错参数。
- 同一个阶段今天生成一种结构，明天生成另一种结构。

这对生产系统是不可接受的。

### 8.2 正确做法：Agent 是工人，不是老板

Workflow 才是老板，Agent 是某个工位上的专业工人。

```text
WorkflowTemplate 决定流程
StageDefinition 决定阶段职责
AgentPolicy 决定 Agent 能做什么
PromptTemplate 决定怎么问模型
ModelCallPoint 决定调用哪个模型入口
ContractValidator 决定输出是否合法
Domain Service 决定如何写入领域对象
```

Agent 只能在固定阶段、固定上下文、固定规则内发挥。

### 8.3 AgentPolicy 是什么

AgentPolicy 是 Agent 的行为准则。

它规定：

- 这个 Agent 属于哪个 Stage。
- 允许做什么。
- 禁止做什么。
- 能调用哪些工具。
- 能调用哪些模型点。
- 输出必须是什么结构。
- 最多内部迭代几次。

比如 StoryboardDirectorAgent 可以：

- 生成镜头列表
- 设计景别
- 设计情绪节奏

但不可以：

- 调图片模型
- 修改最终成片
- 绕过审批

这样就把 Agent 的创造力关在安全边界里。

### 8.4 PromptTemplate 是什么

PromptTemplate 是提示词模板。

为什么要模板化？

因为 Prompt 如果散落在代码里，很难治理。

模板化后可以：

- 版本管理
- A/B 测试
- 回放历史结果
- 对比不同 Prompt 的质量
- 知道某次结果是哪个 Prompt 生成的

### 8.5 ContractValidator 是什么

ContractValidator 是结构校验器。

通俗说，它检查 Agent 输出是不是合格格式。

比如分镜输出必须包含：

- shot_index
- duration_sec
- scene_desc
- characters
- camera_movement
- emotion
- dialogue

如果 Agent 只返回一段自然语言：

```text
这一集很精彩，女主在雨夜遇到了男主……
```

那不能直接进入系统。

必须变成结构化数据。

## 9. 为什么要有 Model Governance Context

### 9.1 问题：模型调用不能散落

如果每个地方自己调用模型，会出现：

- 模型参数不统一。
- 成本无法统计。
- 失败率无法比较。
- Prompt 无法追踪。
- 模型替换困难。
- 某个模型坏了，Workflow 仍然可能继续使用。
- 某个模型不支持参考图，却被绑定到参考图调用点。
- 模型试用结果无法沉淀为生产决策。

所以模型相关能力不能只是 infrastructure adapter，也不能只是配置表。它必须成为独立领域上下文：

```text
Model Governance Context
```

### 9.2 Model Governance Context 管什么

它负责回答：

```text
哪个供应商可用？
哪个模型具备什么能力？
哪个业务调用点能用哪些模型？
这次调用用了哪个模型、花了多少钱、质量如何？
哪个模型可以被选为 Workflow 默认模型？
```

核心对象：

| 对象 | 作用 |
| --- | --- |
| ModelProvider | 管供应商，如百炼、AIPRO、南格、即梦、Fish、哈吉米。它是半充血聚合根 |
| ModelCapability | 管模型能力，如是否支持图片、视频、参考图、结构化输出。它是轻充血实体 |
| ModelCatalog / ModelRegistry | 管几百个模型的同步、查询和筛选，不承载生产绑定规则 |
| ModelCallPoint | 管业务调用点，如 `shot.image.generate` |
| ModelBinding | 管调用点绑定哪个模型和参数 |
| WorkflowModelBinding | 管某个 Workflow 覆盖使用哪个模型 |
| ModelInvocation | 记录每一次模型调用事实 |
| ModelProbeResult | 记录单模型单接口探测结果 |
| ModelTrialSession | 记录一次批量模型试用 |
| ModelTrialResult | 记录每个模型的试用输出、成本、耗时和评分 |
| ModelSelectionDecision | 记录为什么选择某个模型 |

### 9.3 为什么采用混合式充血模型

如果你有百炼几百个模型、火山很多模型、哈吉米很多模型，不能把所有模型都塞进一个很重的 `ModelProvider` 聚合。

正确做法是：

```text
模型目录轻量化
模型治理充血化
模型调用基础设施适配器外置
```

三层划分：

| 层 | 对象 | 设计方式 |
| --- | --- | --- |
| Registry 层 | ModelCatalog / ModelRegistry / ModelCapability | 轻量目录，负责同步和查询几百个模型 |
| Governance 层 | ModelCallPoint / ModelBinding / ModelTrialSession / ModelSelectionDecision | 充血模型，负责绑定、评测、选择、预算和质量规则 |
| Runtime 层 | ModelInvocation / ModelBindingSnapshot / ProviderAdapter | 运行事实和基础设施适配 |

判断标准：

| 对象 | 模式 |
| --- | --- |
| ModelProvider | 半充血 |
| ModelCapability | 轻充血 |
| ModelCatalog / ModelRegistry | 偏贫血 |
| ModelCallPoint | 充血 |
| ModelBinding | 充血 |
| WorkflowModelBinding | 充血 |
| ModelTrialSession | 充血 |
| ModelSelectionDecision | 充血 |
| ModelInvocation | 中等 |

### 9.4 ModelCallPoint 的作用

ModelCallPoint 是模型调用点。

它回答：

```text
这个业务动作应该从哪个标准入口调用模型？
```

比如：

| 调用点 | 用途 |
| --- | --- |
| story.intent.analysis | 分析创作意图 |
| storyboard.shot.build | 生成分镜 |
| shot.image.generate | 生成镜头图片 |
| shot.video.generate | 生成镜头视频 |
| audio.tts.generate | 生成配音 |

所有模型调用都必须经过 ModelCallPoint。

### 9.5 ModelCapability 为什么重要

同样是“图片模型”，能力可能完全不同：

- 有的只支持文生图。
- 有的支持图生图。
- 有的支持多参考图。
- 有的支持 seed。
- 有的不能保证结构化输出。
- 有的视频模型必须异步提交任务并轮询。

所以绑定模型前必须先检查 `ModelCapability`。

错误示例：

```text
character.reference.image 需要参考图
  -> 绑定到不支持 reference image 的模型
  -> 后续角色一致性必然不稳定
```

正确方式：

```text
ModelCallPoint
  -> 检查 ModelCapability
  -> 通过 ModelSelectionPolicy
  -> 形成 ModelBinding
```

### 9.6 ModelInvocation 是什么

ModelInvocation 是一次模型调用记录。

它记录：

- 用了哪个调用点。
- 用了哪个供应商。
- 用了哪个模型。
- 输入是什么。
- 输出是什么。
- 耗时多久。
- 花了多少钱。
- 成功还是失败。
- 错误是什么。
- 来自哪个 StageRun / StepRun。

这对生产系统很重要，因为你必须知道钱花在哪里、质量差在哪里、哪个模型更稳定。

### 9.7 ModelTrial 和 ModelSelectionDecision

模型试用不是临时调试页面，而是生产治理流程。

```text
选择调用点
  -> 选择多个候选模型
  -> 用同一批测试样本调用
  -> 记录 ModelTrialSession / ModelTrialResult
  -> 按质量、稳定性、成本、延迟排序
  -> 形成 ModelSelectionDecision
  -> 写入 ModelBinding / WorkflowModelBinding
```

这样才能回答：

```text
为什么这个 Workflow 默认用这个模型？
```

### 9.8 Probe 与健康状态

Probe 用来验证某个模型接口是否真的可用。

```text
ModelProbeResult
  -> ModelProvider.health_status
  -> ModelCapability.available
  -> ModelBinding.usable
  -> WorkflowRun 执行前校验
```

如果供应商不可用，或者模型能力不可用，就不能继续绑定为生产默认模型。

### 9.9 边界原则

- ModelProvider、ModelCapability、ModelCallPoint、ModelBinding、ModelInvocation 是领域对象。
- ModelCatalog / ModelRegistry 用于模型目录同步和查询，不负责生产绑定决策。
- 几百个供应商模型不要作为一个大聚合一次性加载。
- Provider Adapter、HTTP 签名、异步轮询是基础设施。
- API Key、AK、SK、Token 不能进入领域对象。
- Media Context 只消费模型调用结果，不直接选择供应商。
- Workflow Context 只保存模型绑定快照，不直接调用模型 SDK。

## 10. 为什么要有审批和锁定

### 10.1 审批 ApprovalGate

AI 生成结果不可能全部自动通过。

关键节点必须人工看：

- 角色参考图
- 分镜
- 镜头图片
- 镜头视频
- 成片

ApprovalGate 就是审批门。

它让流程停下来，等待导演或审核人员决定：

- 通过
- 驳回
- 修改后重跑

### 10.2 锁定 Artifact

如果某张角色参考图很好，就应该锁定。

锁定后普通重跑不能覆盖它。

为什么？

因为 AI 生成有随机性。如果好不容易生成一个稳定角色，下一次自动重跑把它覆盖了，整个剧都会崩。

锁定机制保护“好结果”。

## 11. 为什么要设计导演语言

### 11.1 漫剧不是图片列表

低级系统会这样理解分镜：

```text
第 1 张图：女主在雨中
第 2 张图：男主出现
第 3 张图：两人对视
```

但专业导演会这样设计：

```text
第 1 镜：远景，雨夜巷口，建立环境，慢推
第 2 镜：女主中近景，回头，恐惧转为警觉
第 3 镜：男主低角度入画，制造压迫感
第 4 镜：过肩镜头，两人对视，停顿 1 秒
```

所以文档里补充了：

- Scene
- Shot
- CameraPlan
- PerformancePlan
- CompositionPlan
- LightingPlan
- RhythmPlan

这些就是导演语言。

### 11.2 CameraPlan

CameraPlan 描述镜头怎么拍。

包括：

- 景别：远景、中景、近景、特写
- 机位：平视、仰拍、俯拍、过肩
- 运动：推进、拉远、摇镜、跟拍

它决定画面叙事感。

### 11.3 PerformancePlan

PerformancePlan 描述角色怎么演。

包括：

- 表情
- 动作
- 情绪变化
- 台词节奏
- 停顿

AI 漫剧不能只画人物，还要“演戏”。

### 11.4 RhythmPlan

RhythmPlan 描述节奏。

短剧很依赖节奏：

- 开头要快，抓人。
- 情绪爆点要停顿。
- 反转前要铺垫。
- 高潮镜头可以拉长。

如果没有节奏设计，成片会像图片轮播。

## 12. 为什么要做连续性治理

连续性是 AI 漫剧最容易翻车的地方。

常见问题：

- 女主脸变了。
- 衣服变了。
- 场景风格变了。
- 光线突然变化。
- 上一镜头拿着伞，下一镜头伞消失。
- 情绪从哭泣突然变成微笑。
- 对话镜头跳轴，观众看不懂空间关系。

所以设计里加入 ContinuityContext 和 ContinuityReport。

### 12.1 ContinuityContext

ContinuityContext 是连续性上下文。

它告诉生成系统：

- 当前场景在哪里
- 当前角色穿什么
- 关键道具有哪些
- 上一镜头动作是什么
- 下一镜头需要承接什么
- 光线和色调是什么

### 12.2 ContinuityReport

ContinuityReport 是连续性检查报告。

它指出：

- 哪个 Shot 有问题
- 问题严重程度
- 是角色问题、服装问题、动作问题还是轴线问题
- 是否阻塞下游生成
- 建议怎么修

这相当于给 AI 漫剧加一个“场记”。

## 12. 为什么要多候选生成

专业创作不会一次生成就采用。

更合理的是：

```text
生成多个候选
  -> 自动评分
  -> 过滤明显失败
  -> 导演选择
  -> 锁定采用
```

### 12.1 CandidateSet

CandidateSet 是候选集合。

比如一个 Shot 生成 4 张图，这 4 张图属于同一个 CandidateSet。

### 12.2 SelectionDecision

SelectionDecision 是选择决策。

它记录：

- 选中了哪个
- 淘汰了哪些
- 谁选的
- 为什么选
- 后续重跑要保留哪些约束

这能让导演选择变成系统里的正式记录，而不是口头决定。

## 13. 为什么 Agent 输出要用 ChangeSet

Agent 不应该直接修改领域对象。

正确方式是：

```text
Agent 提出 ProposedChangeSet
  -> ContractValidator 校验
  -> DomainService 应用变更
  -> Aggregate 产生事件
```

### 13.1 ChangeSet 是什么

ChangeSet 是变更集。

比如 Agent 想修改分镜，它不直接改 Storyboard，而是提出：

```text
add_shot
update_shot_prompt
reorder_shots
```

系统再判断这些变更是否合法。

### 13.2 为什么这样更安全

因为这样可以：

- 审计 Agent 提了什么建议。
- 人工审批高风险变更。
- 回滚某次变更。
- 对比多个 Agent 的方案。
- 避免 Agent 直接破坏领域规则。

## 14. 为什么要有 Outbox 和事件

系统里很多事情发生后，其他模块需要知道。

比如：

- WorkflowRunStarted
- StageRunCompleted
- ApprovalRequested
- ArtifactLocked
- FinalVideoRendered

这些叫领域事件。

### 14.1 Outbox 是什么

Outbox 是一种可靠事件投递模式。

通俗理解：

```text
业务数据和要发送的事件先一起写进数据库。
再由后台任务慢慢把事件发出去。
```

这样可以避免：

- 数据库保存成功了，但消息发送失败。
- 消息发出去了，但数据没保存成功。

对工作流进度推送非常重要。

## 15. 为什么要做状态机

状态机就是规定一个对象能有哪些状态，以及状态之间怎么流转。

比如 StageRun：

```text
pending -> running -> waiting_approval -> completed
pending -> running -> failed
pending -> skipped
failed -> running
```

为什么要状态机？

因为没有状态机，系统会出现奇怪状态：

- 已完成的 Stage 又开始执行。
- 等待审批的 Stage 自动往下跑。
- 已锁定的 Artifact 被覆盖。
- 已取消的 Workflow 又继续生成。

状态机是系统秩序。

## 16. 为什么要设计并发和幂等

AI 生产是异步的、耗时的。

一个视频生成可能几分钟。期间用户可能点重跑，后台任务可能晚返回，队列可能重复投递。

常见风险：

- 同一个 Stage 被执行两次。
- 同一个 Shot 被两个人同时重跑。
- 旧任务晚返回覆盖新选择。
- 已锁定产物被后台任务覆盖。

所以需要：

- 乐观锁
- 分布式锁
- 幂等键
- 当前版本检查
- locked 检查

### 16.1 幂等是什么

幂等的意思是：

```text
同一个请求执行一次和执行多次，最终结果应该一致。
```

比如重复点击“启动工作流”，系统不应该创建两个相同 WorkflowRun。

## 17. 为什么要做质量评分

如果只靠人工看，效率低。

如果只靠模型生成，没有质量闭环。

所以设计 QualityMetric。

质量维度包括：

- 角色一致性
- 画风一致性
- 构图质量
- 视频稳定性
- 脸部质量
- 手部质量
- 剧情相关性
- 情绪准确性
- 平台适配度

评分来源包括：

- 自动评分
- 审核员评分
- 导演评分
- 模拟用户吸引力评分

最终系统才能知道：

- 哪个模型好
- 哪个 Prompt 好
- 哪类镜头容易失败
- 成本和质量是否匹配

## 18. 为什么要拆 MVP-0 和 MVP-1

原始链路很长，如果一开始就做：

```text
小说 -> 分镜 -> 图片 -> 视频 -> 配音 -> 合成
```

风险太高。

所以拆成两个 MVP。

### 18.1 MVP-0：纯文本 DDD + Workflow

目标是验证架构。

做：

- Project
- NovelImport
- Episode
- intent
- structure
- episode_script
- storyboard
- ContinuityReport
- ApprovalGate

不做：

- 视频
- 音频
- 合成

先证明 Workflow、AgentPolicy、PromptTemplate、ContractValidator 能跑通。

### 18.2 MVP-1：角色 + 单 Shot 图片

目标是验证视觉链路。

做：

- CharacterVisualBible
- reference_image
- shot_prompt
- image_candidate_set
- quality_review
- selection_decision
- artifact_lock

先把角色一致性、多候选、导演选择、锁定保护做好。

这样比一口气做完整成片更稳。

## 19. 一条完整链路怎么串起来

可以用一个例子理解。

用户输入：

```text
一部都市复仇短剧，女主被背叛后逆袭。
```

系统执行：

```text
1. Project 创建项目
2. NovelImport 导入小说或大纲
3. Episode 生成第 1 集计划
4. WorkflowRun 启动生产流程
5. intent 分析卖点和平台节奏
6. structure 生成戏剧结构
7. episode_script 生成剧本
8. character_profile 生成角色设定
9. visual_bible 生成角色视觉圣经
10. reference_image 生成角色参考图候选
11. 导演选择并锁定角色参考图
12. storyboard 生成 Scene 和 Shot
13. ContinuityReport 检查连续性
14. shot_prompt 生成镜头 Prompt
15. image_generate 生成多个图片候选
16. 自动评分过滤坏图
17. 导演选择最佳图片并锁定
18. 后续再进入视频、音频、合成
```

每一步都会留下记录：

- StageRun
- StepRun
- Artifact
- ModelInvocation
- ApprovalGate
- QualityReview

这就是可控生产。

## 20. 关键专业词汇速查

| 词汇 | 通俗解释 |
| --- | --- |
| DDD | 先围绕业务对象设计系统，而不是围绕接口或数据库 |
| Domain | 业务领域，比如漫剧生产这件事 |
| Entity | 有身份 ID 的对象，比如 Character、Shot |
| Value Object | 没有独立身份、描述属性的对象，比如 CameraPlan |
| Aggregate | 一组必须一起维护规则的对象集合 |
| Aggregate Root | 聚合的入口，外部只能通过它修改内部对象 |
| Bounded Context | 一个业务边界清晰的小世界，比如角色上下文、分镜上下文 |
| Repository | 负责保存和读取聚合的接口 |
| UnitOfWork | 管理一次事务提交 |
| Application Service | 编排一次业务用例的服务 |
| Domain Service | 表达跨对象业务规则的服务 |
| WorkflowTemplate | 工作流模板，定义生产路线 |
| WorkflowRun | 一次实际工作流运行 |
| StageRun | 某个阶段的一次运行记录 |
| StepRun | 更细粒度的步骤运行，常用于 Shot 级任务 |
| ApprovalGate | 人工审批门 |
| Artifact | 生成产物，比如图片、视频、音频、剧本 |
| ModelCallPoint | 标准模型调用点 |
| ModelBinding | 调用点绑定的具体模型和参数 |
| ModelInvocation | 一次模型调用记录 |
| AgentPolicy | Agent 行为规则 |
| PromptTemplate | 可版本化的提示词模板 |
| ContractValidator | 输入输出结构校验器 |
| ChangeSet | Agent 提出的变更集 |
| Outbox | 保证事件可靠发送的模式 |
| Idempotency | 幂等，重复执行不会造成重复结果 |
| Continuity | 连续性，角色、服装、动作、光线等前后不跳变 |
| CandidateSet | 候选集合 |
| SelectionDecision | 导演选择记录 |
| QualityMetric | 质量评分指标 |

## 21. 这套设计最核心的原则

### 21.1 先稳定，再智能

Agent 很强，但不能让 Agent 接管系统秩序。

先用 Workflow、Policy、Contract 固定边界，再让 Agent 在边界内创作。

### 21.2 先记录，再优化

不要只看最终结果。

每次模型调用、每个中间产物、每次审批都要记录。

没有记录，就没有复盘、评测和优化。

### 21.3 先局部可控，再全链路自动

不要一开始追求全自动成片。

先做到：

- 文本链路可控
- 分镜可审
- 角色可锁
- 单 Shot 可重跑
- 图片候选可选择

再逐步扩展视频、音频和合成。

### 21.4 创作要自由，生产要确定

漫剧需要创造力，但生产系统需要确定性。

所以设计目标不是消灭随机性，而是把随机性放进可管理的容器：

```text
多候选生成 -> 质量评分 -> 导演选择 -> 锁定采用 -> 可追溯记录
```

## 22. 我的漫剧经验如何变成知识库

如果你有很多真实生产经验，比如图片、PDF、Word、分镜稿、Prompt 笔记、失败截图、成片复盘，这些资料不应该只存在文件夹里。

它们可以变成系统里的 `Knowledge Context`，也就是“漫剧经验知识库”。

通俗理解：

```text
你的经验资料 = 老导演的经验本
RAG 知识库 = 可以被 AI 导演检索的经验库
Workflow = 决定什么时候查经验
AgentPolicy = 决定 Agent 能查什么、怎么用
KnowledgeUsage = 记录这次用了哪些经验
```

### 22.1 为什么要做 RAG

普通 Agent 只靠 Prompt 和模型自己的知识，容易出现：

- 不懂你的个人创作风格。
- 不知道你过去踩过哪些坑。
- 不知道哪些构图在某个模型里容易失败。
- 不知道你总结过的爆款节奏和镜头套路。
- 不知道哪些 Prompt 参数曾经效果好。

RAG 的作用就是让 Agent 在创作前先查你的经验库。

比如 storyboard 阶段可以查：

- 同题材开场钩子案例。
- 类似情绪的分镜节奏。
- 对话镜头构图经验。

image_generate 阶段可以查：

- 相似角色参考图。
- 手部失败案例。
- 某个模型稳定参数。
- 过去好图的 Prompt。

### 22.2 RAG 在 DDD 里是什么位置

RAG 不应该直接控制业务，也不应该让 Agent 自由搜索全库。

正确位置是：

```text
Knowledge Context 提供知识
WorkflowStage 决定这个阶段是否检索
KnowledgePolicy 固定检索规则
AgentContextPackage 接收检索结果
Agent 参考知识输出结构化结果
KnowledgeUsage 记录引用
```

也就是说，知识库是“资料室”，不是“导演本人”。

### 22.3 什么资料可以入库

| 资料 | 可以变成什么知识 |
| --- | --- |
| PDF 教程 | 分镜、构图、镜头语言规则 |
| Word 策划 | 剧情结构、角色设定、平台节奏 |
| 图片 | 角色参考、构图参考、失败案例 |
| 视频 | 镜头节奏、转场、表演、成片案例 |
| Prompt 笔记 | 模型参数、好 Prompt、坏 Prompt |
| 失败截图 | 失败类型、根因、修复方案 |
| 导演复盘 | 选择理由、修改建议、质量标准 |

### 22.4 核心对象怎么理解

| 对象 | 通俗解释 |
| --- | --- |
| KnowledgeSource | 原始资料，比如一个 PDF、一个 Word、一组图片 |
| KnowledgeChunk | 从资料里切出来的一小段有用知识 |
| KnowledgeAsset | 可复用的图片、视频、Prompt、截图 |
| KnowledgeTag | 标签，比如复仇、近景、手崩、女主哭戏 |
| KnowledgeCitation | 引用来源，比如第几页、哪个时间码、哪张图 |
| KnowledgeUsage | 某个 Stage 或 Agent 用了哪些知识的记录 |
| KnowledgePolicy | 固定每个阶段怎么检索知识的规则 |
| FailureCase | 失败案例，记录失败原因和修复方法 |

### 22.5 为什么知识库也要被 Workflow 固定

如果让 Agent 自由查知识库，会有风险：

- 查到未审核资料。
- 查到版权不清晰资料。
- 查到和当前阶段无关的资料。
- 把参考资料直接复制进成片。
- 每次检索结果不稳定，难以复现。

所以要用 `KnowledgePolicy` 固定。

例如：

```text
storyboard 阶段只能查已审核的分镜案例、镜头语言、同题材节奏经验。
image_generate 阶段只能查角色参考、构图参考、失败图复盘、模型参数经验。
compose 阶段只能查剪辑节奏、字幕、BGM 和平台规格经验。
```

### 22.6 生产经验如何反哺知识库

知识库不是一次性导入完就结束。真正有价值的是持续循环：

```text
生产新作品
  -> 生成 Artifact
  -> 导演评分和选择
  -> 记录好案例 / 坏案例
  -> 形成 CaseStudy / FailureCase
  -> 入库成为下一次可检索经验
```

这样系统会越来越懂你的创作经验。

### 22.7 一句话理解 RAG 设计

RAG 的本质是：

```text
把你的漫剧生产经验，从“人脑记忆和文件夹资料”，升级为“AI 工作流可以按规则检索、引用、复盘、持续沉淀的知识资产”。
```

## 23. 这里用到了哪些设计模式

这套设计不是只用了 DDD，还组合了很多经典架构模式和设计模式。理解这些模式，可以更容易看懂为什么文档要这样拆层、拆上下文、拆对象。

### 23.1 Repository Pattern：仓储模式

Repository 负责保存和读取领域对象。

通俗理解：

```text
Repository = 领域对象的仓库管理员
```

错误做法：

```text
API 里直接写 SQL 查询 Project、Shot、Artifact。
```

正确做法：

```text
Application Service
  -> ProjectRepository.get(project_id)
  -> Project 聚合执行业务行为
  -> ProjectRepository.save(project)
```

它的好处是：

- Domain 不知道数据库是什么。
- 以后 MySQL 换 PostgreSQL，不影响领域模型。
- 测试时可以用 FakeRepository。

在本系统里：

| Repository | 负责 |
| --- | --- |
| ProjectRepository | 保存 Project / Episode |
| WorkflowRunRepository | 保存 WorkflowRun / StageRun |
| ArtifactRepository | 保存 Artifact |
| ModelInvocationRepository | 保存模型调用事实 |
| KnowledgeSourceRepository | 保存知识来源 |

### 23.2 Unit of Work Pattern：工作单元模式

UnitOfWork 负责一次业务操作中的事务提交。

通俗理解：

```text
UnitOfWork = 一次工作一起成功，或者一起失败
```

比如执行一个 `image_generate` 阶段时，可能要同时写入：

- StageRun 状态。
- StepRun 状态。
- ModelInvocation。
- Artifact。
- QualityReview。

如果写到一半失败，就会出现脏数据。

所以需要：

```text
with UnitOfWork:
  保存 ModelInvocation
  保存 Artifact
  更新 StageRun
  提交事务
```

它保证生产事实一致。

### 23.3 Strategy Pattern：策略模式

策略模式用于把“可替换的规则”独立出来。

通俗理解：

```text
Strategy = 同一个目标，不同做法可以切换
```

在漫剧系统里，很多地方都适合策略模式：

| 策略 | 例子 |
| --- | --- |
| ModelSelectionPolicy | 按质量、成本、延迟选择模型 |
| RetryPolicy | 失败后重试几次 |
| CachePolicy | 哪些阶段可以复用缓存 |
| ApprovalPolicy | 哪些阶段自动通过，哪些需要人工审批 |
| KnowledgePolicy | 每个阶段怎么检索知识库 |
| QualityScoringPolicy | 怎么给图片、视频、文本评分 |

例如模型选择：

```text
便宜优先策略
质量优先策略
速度优先策略
稳定性优先策略
```

它们都可以是不同的 `ModelSelectionPolicy`。

### 23.4 Template Method / Workflow Template：模板方法思想

`WorkflowTemplate` 本质上使用了模板方法思想。

通俗理解：

```text
先固定流程骨架，再允许每个步骤有不同实现。
```

比如标准漫剧生产模板：

```text
intent
  -> structure
  -> episode_script
  -> storyboard
  -> image_generate
  -> video_generate
  -> audio
  -> compose
```

不同平台可以替换细节：

- 抖音：60 秒节奏更快。
- 快手：30 秒更短链路。
- B 站：增加 BGM、口型、字幕质量。
- 国漫风：替换图片模型和风格参数。

但主流程仍由 `WorkflowTemplate` 固定。

### 23.5 State Machine Pattern：状态机模式

状态机用来管理对象状态变化。

通俗理解：

```text
状态机 = 规定对象现在是什么状态，下一步允许去哪
```

比如 `WorkflowRun`：

```text
pending -> running -> waiting_approval -> running -> completed
                      -> failed
                      -> paused
```

错误做法：

```text
任何代码都可以把 WorkflowRun.status 改成 completed。
```

正确做法：

```text
WorkflowRun.complete_stage()
WorkflowRun.pause()
WorkflowRun.resume()
WorkflowRun.fail_stage(error)
```

状态机能防止非法流转。

### 23.6 Policy Pattern：规则策略模式

Policy 是“规则对象”。

它和 Strategy 很像，但 Policy 更强调约束和边界。

本系统里大量使用 Policy：

| Policy | 负责 |
| --- | --- |
| AgentPolicy | 规定 Agent 能做什么、不能做什么 |
| KnowledgePolicy | 规定每个 Stage 能查什么知识 |
| ApprovalPolicy | 规定是否需要人工审批 |
| RetryPolicy | 规定失败如何重试 |
| ModelSelectionPolicy | 规定模型能否被选为默认模型 |

例如 `AgentPolicy`：

```text
StoryboardDirectorAgent 可以生成分镜
但不能直接调用图片模型
也不能直接修改最终成片
```

Policy 的价值是把“规则”从代码 if-else 中抽出来。

### 23.7 Adapter Pattern：适配器模式

Adapter 用来隔离外部系统差异。

通俗理解：

```text
Adapter = 翻译官
```

百炼、火山、哈吉米、Fish、ComfyUI 的接口都不一样：

- 认证方式不同。
- 请求字段不同。
- 返回结构不同。
- 有的同步返回。
- 有的异步提交后轮询。

但领域层不应该关心这些。

所以要有：

```text
ModelGateway Port
  -> BailianModelAdapter
  -> VolcanoModelAdapter
  -> HajimiModelAdapter
  -> FishAudioAdapter
  -> ComfyUIAdapter
```

领域层只面对统一接口：

```text
gateway.invoke(binding_snapshot, input_payload)
```

### 23.8 Ports and Adapters：端口与适配器架构

这也是常说的六边形架构。

通俗理解：

```text
Domain 定义自己需要什么能力
Infrastructure 去实现这些能力
```

图示：

```mermaid
flowchart LR
  Domain[Domain 领域层]
  Port[Port 接口\nModelGateway / Repository / Storage]
  Adapter[Adapter 实现\nMySQL / OSS / 百炼 / 火山]
  External[外部系统\n数据库 / 对象存储 / 模型平台]

  Domain --> Port
  Adapter --> Port
  Adapter --> External
```

关键原则：

```text
领域层依赖 Port，不依赖具体 Adapter。
```

这样以后换模型平台、换数据库、换存储都不会污染领域对象。

### 23.9 Factory Pattern：工厂模式

Factory 用来创建复杂对象。

通俗理解：

```text
Factory = 专门负责按规则创建对象的工厂
```

比如启动 Workflow 时，不应该到处手写：

```text
new WorkflowRun
new StageRun
new ApprovalGate
```

更好的方式：

```text
WorkflowRunFactory.create_from_template(template, project, episode)
```

它统一负责：

- 根据模板创建 StageRun。
- 保存 template_snapshot。
- 保存 model_binding_snapshot。
- 设置初始状态。
- 建立阶段依赖。

这能避免创建流程散落在多个接口里。

### 23.10 Snapshot Pattern：快照模式

Snapshot 用来保存“当时的配置”。

通俗理解：

```text
Snapshot = 当时拍一张照片，后面配置变了也不影响历史
```

为什么重要？

因为模型绑定、Prompt、WorkflowTemplate 都可能更新。

如果历史 WorkflowRun 每次都读取最新配置，就无法复现历史结果。

所以运行时要保存：

- template_snapshot。
- model_binding_snapshot。
- prompt_template_snapshot。
- input_snapshot。
- output_snapshot。

这样可以回答：

```text
这次失败到底是哪个版本的 Prompt、哪个模型、哪些参数导致的？
```

### 23.11 Outbox Pattern：可靠事件投递模式

Outbox 用于保证事件不会丢。

通俗理解：

```text
先把事件写进数据库的 outbox 表，再由后台任务慢慢发出去。
```

比如：

```text
ArtifactGenerated
ApprovalRequested
WorkflowCompleted
ModelInvocationFailed
```

如果直接发消息，服务中途崩了，事件可能丢。

Outbox 的做法是：

```text
业务数据保存成功
  -> 同事务写 outbox_events
  -> 后台任务读取并发送
  -> 发送成功后标记 sent
```

这对进度推送、异步任务和审计日志都很重要。

### 23.12 Command Pattern：命令模式

Command 用来表达一次明确的用户意图。

通俗理解：

```text
Command = 用户要系统做的一件事
```

例子：

| Command | 意图 |
| --- | --- |
| CreateProjectCommand | 创建项目 |
| StartWorkflowRunCommand | 启动工作流 |
| ExecuteStageCommand | 执行阶段 |
| RerunShotCommand | 重跑某个 Shot |
| ApproveGateCommand | 审批通过 |
| LockArtifactCommand | 锁定产物 |

Command 的好处是：

- 请求含义明确。
- 易于记录审计。
- 易于测试。
- 易于做权限校验和幂等控制。

### 23.13 Chain of Responsibility：责任链模式

责任链适合处理一组连续校验。

比如 Agent 输出不能直接入库，要经过：

```text
Agent 输出
  -> JSON Schema 校验
  -> ContractValidator 校验
  -> Policy 校验
  -> Domain Rule 校验
  -> 人工审批校验
  -> 写入领域对象
```

每一步都只负责自己的检查。

任何一步失败，都不能继续。

### 23.14 Specification Pattern：规格模式

Specification 用来表达可组合的业务条件。

通俗理解：

```text
Specification = 可以复用、可以组合的判断规则
```

例如模型绑定校验：

```text
ProviderEnabledSpec
ModelCapabilityMatchedSpec
CostWithinBudgetSpec
LatencyWithinBudgetSpec
QualityScoreEnoughSpec
```

它们可以组合成：

```text
CanBindModelSpec = ProviderEnabledSpec
  AND ModelCapabilityMatchedSpec
  AND CostWithinBudgetSpec
  AND QualityScoreEnoughSpec
```

这样比把所有判断写在一个巨大 if 里更清晰。

### 23.15 Observer / Domain Event：观察者与领域事件

领域事件表达“某件业务事实已经发生”。

通俗理解：

```text
Domain Event = 系统里的广播通知
```

比如：

- `WorkflowStarted`
- `StageCompleted`
- `ArtifactGenerated`
- `ArtifactLocked`
- `ModelInvocationFailed`
- `KnowledgePromoted`

事件发生后，其他模块可以响应：

- 推送前端进度。
- 触发后续任务。
- 写审计日志。
- 生成知识库候选。

### 23.16 本系统设计模式总表

| 模式 | 在本系统里的位置 | 解决什么问题 |
| --- | --- | --- |
| Repository | 各聚合持久化 | 领域层不直接依赖数据库 |
| Unit of Work | Application Service | 一次业务操作事务一致 |
| Strategy | 模型选择、评分、重试 | 策略可替换 |
| Template Method | WorkflowTemplate | 固定流程骨架 |
| State Machine | WorkflowRun / StageRun | 防止非法状态流转 |
| Policy | AgentPolicy / KnowledgePolicy / ModelSelectionPolicy | 固定规则边界 |
| Adapter | ModelProvider Adapter / Storage Adapter | 隔离外部系统差异 |
| Ports and Adapters | Domain 与 Infrastructure 边界 | 保持领域纯净 |
| Factory | WorkflowRunFactory / ArtifactFactory | 统一创建复杂对象 |
| Snapshot | WorkflowRun / StageRun / ModelInvocation | 保证历史可复现 |
| Outbox | outbox_events | 保证事件可靠发送 |
| Command | Application UseCase 输入 | 表达用户意图 |
| Chain of Responsibility | Agent 输出校验链 | 分步阻断非法输出 |
| Specification | 绑定、预算、质量校验 | 复用组合规则 |
| Domain Event | 工作流、产物、模型调用事件 | 解耦模块协作 |

### 23.17 一句话理解这些设计模式

这些设计模式不是为了炫技，而是为了解决 AI 漫剧生产里的几个核心问题：

```text
流程要固定
规则要可测
模型要可换
结果要可追踪
失败要可恢复
历史要可复现
经验要能沉淀
```

## 24. 最后用一句话理解整个方案

这套 DDD 漫剧实施计划，本质上是在做一件事：

```text
把 AI 漫剧从“靠 Prompt 碰运气”升级为“有流程、有资产、有审批、有回放、有知识库、有质量闭环的专业生产系统”。
```

如果只做 Demo，可以直接调模型。

如果要做真正可持续生产的漫剧平台，就需要这套设计。
