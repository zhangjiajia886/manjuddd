# DDD Manju 领域设计教程（图文版）

> 本教程结合 `ddd漫剧生成todo.md` 与 `14dddmanju` 实际代码，
> 用图文并茂、通俗易懂的方式讲清楚两件事：
> 1. DDD（领域驱动设计）和传统开发模式到底差在哪里；
> 2. dddmanju 这个 AI 漫剧系统是怎么用 DDD 设计出来的。
>
> 阅读对象：会写代码、但对 DDD 还停留在“听过名词”阶段的工程师。

---

## 目录

1. 先用一个比喻理解 DDD
2. 传统开发模式 vs DDD：到底差在哪
3. DDD 核心名词图解（实体、值对象、聚合根、不变量）
4. DDD 专业名词详解（上下文、领域服务、事件、仓储、UoW、Port-Adapter）
5. 重点拆解：模型治理上下文
6. 重点拆解：Workflow 与 Agent 的确定性固化
7. dddmanju 完整领域地图
8. 核心不变量速查表
9. 怎么对照 todo.md 读这套设计
10. DDD 进阶：战略设计与高级战术模式
11. 手把手：从零设计你自己的 DDD 领域（实战七步法）
12. 老项目怎么渐进式迁移到 DDD（不推倒重来）
13. 常见疑问 FAQ
14. 附录：术语中英文对照速查

---

## 1. 先用一个比喻理解 DDD

想象你要开一家**漫剧制作公司**。

如果你是个“只会接需求的外包”，你可能会这样干：

```text
老板说要出图 -> 写个 /generate 接口 -> 调模型 -> 返回图片 URL
老板说要配音 -> 写个 /tts 接口 -> 调模型 -> 返回音频 URL
老板说要审核 -> 在数据库加个 status 字段 -> 前端加个按钮
```

每个需求都是“头痛医头”。半年后，代码变成一团乱麻：
谁也说不清“一个镜头”到底由哪些数据组成，
“锁定”这个操作散落在 5 个接口里，
改一个字段要动 10 个文件。

**DDD（Domain-Driven Design，领域驱动设计）换了个思路**：

> 先把“漫剧制作”这门业务本身想清楚，
> 把业务里真实存在的东西（项目、分集、剧本、镜头、产物、审批……）
> 变成代码里的“一等公民”，
> 让代码结构长得**和业务本身一模一样**。

一句话：

```text
传统开发：围着"数据库表"和"接口"打转。
DDD：围着"业务概念"和"业务规则"打转。
```

```mermaid
flowchart LR
  subgraph T[传统开发思维]
    direction TB
    T1[需求] --> T2[加接口]
    T2 --> T3[加字段]
    T3 --> T4[写 SQL]
    T4 --> T5[业务规则散落各处]
  end
  subgraph D[DDD 思维]
    direction TB
    D1[理解业务] --> D2[识别领域概念]
    D2 --> D3[建立领域模型]
    D3 --> D4[规则内聚到模型里]
    D4 --> D5[接口/数据库只是外壳]
  end
  T -.演进成屎山.-> X[难维护]
  D -.结构稳定.-> Y[好维护/可演进]
```

---

## 2. 传统开发模式 vs DDD：到底差在哪

### 2.1 最直观的区别：业务规则放在哪

假设有一条业务规则：

> **已锁定的产物（Artifact）不允许被普通重跑覆盖。**

**传统写法**（规则散落在 Service / 接口里）：

```python
# 在 image_service.py
def save_image(artifact_id, new_uri):
    row = db.query("SELECT locked FROM artifacts WHERE id=?", artifact_id)
    if row.locked:                       # 规则散落点 1
        raise Exception("锁定了不能改")
    db.update(...)

# 在 rerun_service.py 里又写了一遍
def rerun_shot(shot_id):
    art = db.query(...)
    if art["locked"] == 1:               # 规则散落点 2（还写法不一致）
        return
    ...
```

问题：同一条规则在多处重复，写法还不一致，漏一处就出 bug。

**DDD 写法**（规则内聚在领域对象里）——看 dddmanju 的真实代码
`src/manju/domain/artifact.py`：

```python
@dataclass
class Artifact:
    id: str
    status: ArtifactStatus = ArtifactStatus.CREATED
    # ...

    def lock(self) -> None:
        self.status = ArtifactStatus.LOCKED

    def ensure_can_replace(self) -> None:
        if self.status == ArtifactStatus.LOCKED:
            raise ValueError("Locked artifact cannot be replaced")
```

任何想替换产物的地方，都必须先调用 `ensure_can_replace()`。
规则**只有一处**，写在它本该在的地方——产物自己身上。

### 2.2 对比表

| 维度 | 传统开发 | DDD |
| --- | --- | --- |
| 思考起点 | 数据库表、接口 | 业务概念、业务规则 |
| 业务规则位置 | 散落在 Service / Controller | 内聚在领域对象内部 |
| 数据对象 | 贫血（只有 getter/setter） | 充血（带行为和规则） |
| 改需求 | 牵一发动全身 | 改动集中在对应领域 |
| 沟通语言 | 程序员说"表"，产品说"业务"，对不上 | 统一语言，代码=业务 |
| 外部依赖 | 业务逻辑里直接 import 数据库/SDK | 领域层不依赖任何框架 |

### 2.3 “贫血模型”和“充血模型”

这是 DDD 最常被提到的一对名词：

```mermaid
flowchart TB
  subgraph A[贫血模型 Anemic]
    A1[Artifact 只有字段\nid/status/uri] --> A2[ArtifactService\n所有逻辑写这里]
  end
  subgraph B[充血模型 Rich]
    B1[Artifact\n字段 + lock + ensure_can_replace\n规则长在自己身上]
  end
```

- **贫血模型**：对象只是个“数据袋子”，所有逻辑都在外面的 Service 里。
- **充血模型**：对象自带行为和规则，自己保护自己的数据正确。

dddmanju 大量采用充血模型（如 `Project`、`Storyboard`、`Artifact`），
但也不是越充血越好——下文“模型治理上下文”会讲到**混合式充血**的取舍。

---

## 3. DDD 核心名词图解

DDD 的名词不多，但很多人被劝退就是因为没人把它们讲人话。这里用漫剧场景一次讲透。

### 3.1 实体（Entity）—— 有身份、会变化的东西

> **判断标准：它有没有一个“唯一 ID”，并且会随时间改变状态？**

- 一个“分集 Episode”有 ID，状态会从 `planned` 变成 `active` 再变成 `ready_for_render`，
  所以它是实体。
- 两个标题都叫“第一集”的分集，只要 ID 不同，就是两个不同的东西。

### 3.2 值对象（Value Object）—— 只看内容、不看身份

> **判断标准：只要内容一样就可以认为是同一个，不需要 ID。**

- “平台规格 = 抖音 / 60 秒 / 9:16”就是个值对象。
  两个内容相同的平台规格完全可以互换，没必要给它发身份证。
- 值对象通常**不可变**（创建后不改），dddmanju 里用 `@dataclass(frozen=True)` 表示。

看真实代码 `src/manju/domain/project.py`：

```python
@dataclass(frozen=True)        # frozen=True → 值对象，不可变
class PlatformProfile:
    platform: str              # douyin
    target_duration_sec: int   # 60
    aspect_ratio: str          # 9:16
```

```mermaid
flowchart LR
  E[实体 Entity\n有 ID·会变状态\n如 Episode/Project/Artifact]
  V[值对象 Value Object\n无 ID·不可变·看内容\n如 PlatformProfile/CameraPlan]
  E -->|包含| V
```

### 3.3 聚合 与 聚合根（Aggregate / Aggregate Root）

这是 DDD 最重要、也最容易混的概念。

> **聚合**：一组关系紧密、必须一起保证一致性的对象，打包成一个整体。
> **聚合根**：这个整体的“唯一入口”，外界只能通过它来操作内部对象。

用漫剧打比方：一个 `Storyboard`（分镜表）里有很多 `Shot`（镜头）。

- 你**不能**直接抓住某个 Shot 乱改它的序号，
  否则镜头顺序可能就乱了（出现两个“第 3 镜”）。
- 你必须通过分镜表这个“根”来操作：`storyboard.add_shot(...)`、
  `storyboard.reorder_shots(...)`，由根来保证“序号连续唯一”这个不变量。

```mermaid
flowchart TB
  subgraph AG[Storyboard 聚合]
    Root[Storyboard 聚合根\n外界唯一入口]
    Root --> S1[Shot 1]
    Root --> S2[Shot 2]
    Root --> S3[Shot 3]
    Root --> Sc[Scene 场次]
  end
  Outside[应用层/Agent] -->|只能调根的方法| Root
  Outside -. 禁止直接改内部 .-x S2
```

看真实代码 `src/manju/domain/storyboard.py`（聚合根保护不变量）：

```python
@dataclass
class Storyboard:                       # 聚合根
    id: str
    shots: list[Shot] = field(default_factory=list)

    def add_shot(self, scene_id, duration_sec, ...) -> Shot:
        shot = Shot(..., shot_index=len(self.shots) + 1)  # 序号由根统一分配
        self.shots.append(shot)
        return shot

    def reorder_shots(self, ordered_shot_ids: list[str]) -> None:
        # 根负责保证：重排后序号仍然连续唯一
        if sorted(ordered_shot_ids) != sorted(s.id for s in self.shots):
            raise ValueError("reorder_shots must include every shot exactly once")
        ...
```

### 3.4 不变量（Invariant）—— 永远必须成立的规则

> 不变量就是“无论怎么操作，这条规则都不能被破坏”。

dddmanju 里的真实不变量举例：

- 同一 `Project` 下 `Episode` 编号不能重复（`plan_episodes` 里强制校验）。
- 同一 `Storyboard` 内 `Shot` 序号连续且唯一。
- 已锁定的 `Artifact` 不能被覆盖。
- 已归档的 `Project` 不能再启动新的工作流。

```python
# src/manju/domain/project.py —— 不变量写在聚合根里
def plan_episodes(self, episode_specs):
    new_numbers = [n for n, _, _ in episode_specs]
    if len(new_numbers) != len(set(new_numbers)):
        raise ValueError("Episode number must be unique within a project")
    # ...

def ensure_can_start_workflow(self):
    if self.status == ProjectStatus.ARCHIVED:
        raise ValueError("Archived project cannot start a new workflow run")
```

---

## 4. DDD 专业名词详解（结合 dddmanju 代码）

下面每个名词用「一句话定义 + 生活类比 + dddmanju 代码位置」三段式讲解。

### 4.1 限界上下文 Bounded Context

一句话：把大系统切成若干各自独立、术语自洽的小世界，每个小世界内部用同一套语言。

类比：影视公司里「编剧部」说的"结构"是剧本结构，「技术部」说的"结构"是数据结构。硬塞进一个模型，"结构"这个词就打架。DDD 给两个部门划清边界，各说各话。

dddmanju 的上下文划分（对应 `src/manju/domain/` 下的模块分组）：

```text
domain/
  project.py          -> 项目与分集上下文（Project / Episode）
  story.py            -> 编剧策划上下文（CreativeIntent / EpisodeScript）
  storyboard.py       -> 分镜导演上下文（Storyboard / Scene / Shot）
  character.py        -> 角色一致性上下文
  continuity.py       -> 连续性治理上下文
  artifact.py         -> 产物上下文（Artifact）
  workflow.py         -> 工作流编排上下文（WorkflowRun / StageRun）
  model_governance/   -> 模型治理上下文（独立子包，自成一个世界）
  knowledge.py        -> 知识库上下文（RAG）
```

关键点：`model_governance/` 单独成一个子包，因为"用哪个模型、调用是否健康、成本多少"是一套独立语言，不该和"剧本怎么写"混在一起。

### 4.2 领域服务 Domain Service —— 不属于任何单个对象的业务逻辑

一句话：有些业务规则**跨多个对象**，不适合塞进任何一个实体，就抽成领域服务。

类比：检查"镜头之间的连续性"需要同时看前一镜和后一镜，它不属于任何单个 Shot，于是单独做成一个服务。

dddmanju 代码（`domain/continuity.py` 的 `ContinuityChecker`）：

```python
class ContinuityChecker:
    """连续性检查领域服务：逐镜头校验承接关系，产出报告。"""
    def check(self, storyboard, rule_set=None) -> ContinuityReport:
        report = ContinuityReport.create(storyboard.id)
        for previous, current in zip(storyboard.shots, storyboard.shots[1:]):
            # 跨两个 Shot 的规则 -> 适合放领域服务，不适合放单个 Shot
            self._check_action(previous, current, rules, report)
            self._check_emotion(previous, current, report)
        return report
```

### 4.3 领域事件 Domain Event —— "发生了什么"的事实记录

一句话：业务上发生的重要事实（产物锁定了、阶段完成了），用事件对象记录下来，供其他部分异步响应。

类比：剧组每完成一个里程碑就发一份"通告"，谁关心谁去看，发通告的人不用管谁来响应。

dddmanju 里事件配合 **Outbox 模式**（`domain/events.py`）保证可靠投递：业务数据和事件在**同一个事务**里落库，避免"改了数据却没发出事件"的不一致。

```mermaid
flowchart LR
  Biz[业务操作: 锁定Artifact] --> Tx[(同一事务)]
  Tx --> Data[业务表]
  Tx --> Out[outbox_events 表]
  Out --> Pub[OutboxPublisher 轮询发布]
  Pub --> Sub[前端进度/通知/下游]
```

### 4.4 仓储 Repository —— 聚合的"存取仓库"

一句话：负责把聚合**存进去 / 取出来**的接口，让领域层不用关心用 MySQL 还是内存。

dddmanju 用 **Port（接口）+ Adapter（实现）** 分离：

```python
# application/ports.py —— 领域/应用层只依赖这个抽象
class ProjectRepository(Protocol):
    def add(self, project: Project) -> None: ...
    def get(self, project_id: str) -> Project | None: ...

# infrastructure/sqlalchemy_repositories.py —— 具体实现
class SQLAlchemyProjectRepository(ProjectRepository):
    def add(self, project): ...   # 真正写 MySQL
```

好处：写单元测试时用内存版仓储，根本不需要数据库。

### 4.5 工作单元 Unit of Work（UoW）—— 一次事务，要么全成要么全败

一句话：把"多个仓储的写入 + 事件落库"合并到一个事务里统一提交或回滚。

```python
# infrastructure/sqlalchemy_uow.py
class SQLAlchemyUnitOfWork:
    def commit(self):
        # 业务数据和领域事件在同一事务里一起提交
        for event in self._pending_events:
            self.outbox.add(OutboxEvent.from_domain_event(event))
        self._session.commit()
```

### 4.6 Port-Adapter —— 把外部世界挡在领域之外

一句话：领域层**绝不**直接 import 数据库、HTTP、模型 SDK；这些都藏在 infrastructure 的 Adapter 里。

dddmanju 的依赖铁律（todo.md 明确写死）：

```text
interfaces 只依赖 application
application 依赖 domain
domain 不依赖任何外部框架（不 import SQLAlchemy / Pydantic DTO / 模型 SDK）
infrastructure 实现 application/domain 定义的 Port
```

```mermaid
flowchart TB
  I[interfaces: FastAPI/DTO] --> A[application: 用例编排]
  A --> D[domain: 纯业务·零外部依赖]
  Inf[infrastructure: SQLAlchemy/HTTP/模型SDK] -.实现 Port.-> A
  Inf -.实现 Port.-> D
  style D fill:#2d6a4f,color:#fff
```

绿色的领域层是系统心脏，干净到可以脱离数据库和网络单独跑测试（304 个测试大多如此）。

---

## 5. 重点拆解：模型治理上下文（dddmanju 最有特色的设计）

普通项目调模型就是 `openai.chat(...)` 一行。dddmanju 把它升级成一个完整的治理上下文，原因是：百炼、火山、哈吉米加起来可能有几百个模型，要管"用哪个、健不健康、贵不贵、能不能上生产"。

### 5.1 三层混合充血模型

如果把几百个模型全塞进一个 `ModelProvider` 聚合，聚合会大到无法加载和事务控制。dddmanju 用三层切分：

| 层 | 对象 | 充血程度 | 职责 |
| --- | --- | --- | --- |
| 目录层 | ModelCatalog / ModelRegistry / ModelCapability | 偏贫血 | 批量同步、分页查询几百个模型 |
| 治理层 | ModelCallPoint / ModelBinding | 充血 | 绑定校验、预算、质量规则 |
| 运行层 | ModelInvocation / ProviderAdapter | 事实+适配 | 记录每次调用、对接真实供应商 |

```mermaid
flowchart TB
  subgraph 目录层[目录层·轻量]
    Cat[ModelCatalog\n分页查询]
    Cap[ModelCapability\n能力声明]
  end
  subgraph 治理层[治理层·充血]
    CP[ModelCallPoint\n调用点+规则]
    Bind[ModelBinding\n绑定校验]
  end
  subgraph 运行层[运行层·事实]
    Inv[ModelInvocation\n每次调用记录]
    Adp[ProviderAdapter\n百炼/火山/哈吉米]
  end
  Cap --> Bind
  CP --> Bind
  Bind --> Inv
  Adp --> Inv
```

### 5.2 ModelCallPoint —— 业务"插座"，不关心插什么模型

一句话：业务代码只说"我要在 `shot.image.generate` 这个插座出图"，至于背后插的是即梦还是豆包，由绑定决定。

```python
# domain/model_governance/callpoint.py
class ModelCallPoint:
    call_point_id: str          # 如 "shot.image.generate"
    modality: Modality          # IMAGE
    requires_reference_image: bool = False
    requires_structured_output: bool = False

    def validate_capability(self, provider, capability) -> list[str]:
        errors = []
        if not provider.is_enabled:
            errors.append("provider disabled")            # 禁用供应商不能绑
        if not capability.supports_modality(self.modality):
            errors.append("modality not supported")        # 模态对不上不能绑
        if self.requires_reference_image and not capability.supports_reference_image:
            errors.append("no reference image")            # 需要参考图却不支持
        return errors
```

这就是**业务规则进了领域对象**：调用点自己知道"什么样的模型才配绑我"。

### 5.3 ModelInvocation —— 每次调用都留痕（哪怕是 Fake）

dddmanju 强制：**所有**模型调用都走 `ModelInvocationService`，每次都生成一条 `ModelInvocation`，连测试用的 Fake 网关也不例外。失败也记录成 `failed`。

```python
# application/model_governance/invocation_service.py
def call(self, gateway, call_point, binding, payload, ...):
    invocation = ModelInvocation.start(...)        # 先记一笔 pending
    try:
        response = gateway.invoke(request)
    except Exception as exc:
        invocation.fail(str(exc))                  # 失败也留痕
    else:
        invocation.succeed(response.output, response.latency_ms, response.cost)
    self._invocations.append(invocation)
    return invocation
```

好处：成本、耗时、成功率都有据可查，后续 `BindingEvaluator` 才能算出"这个模型在这个调用点平均多贵、多快、多稳"。

### 5.4 真实适配器都做了什么

dddmanju 已经接入并真实联调了三家（都藏在 infrastructure 层，密钥只从配置读）：

| 适配器 | 协议特点 | 代码位置 |
| --- | --- | --- |
| 百炼 Bailian | LLM 走 OpenAI 兼容；图片走异步「提交+轮询」 | `infrastructure/bailian_adapter.py` |
| 火山即梦 Jimeng | AWS V4 风格 HMAC 签名 + 异步轮询 | `infrastructure/jimeng_adapter.py` + `volc_sign.py` |
| 哈吉米 lmuai | OpenAI 兼容聚合 | `infrastructure/hajimi_adapter.py` |

它们对上层统一输出 `GatewayResponse`，上层完全感知不到签名、轮询这些脏活。这正是 Port-Adapter 的威力。

---

## 6. 重点拆解：Workflow 与 Agent 的"确定性固化"

### 6.1 为什么不能让 Agent 自由发挥

如果让一个大 Agent "自己理解需求、自己调模型、自己决定下一步、自己写结果"，会出现：路径不稳定、中间结果不可审计、失败难恢复、Prompt 和模型参数没法治理。

dddmanju 的对策：**把 Agent 关进笼子**。每个业务阶段被一串技术结构固定死。

```mermaid
flowchart LR
  WT[WorkflowTemplate\n固定阶段顺序] --> SD[StageDefinition\n固定阶段职责]
  SD --> AP[AgentPolicy\n固定能做/不能做]
  AP --> PT[PromptTemplate\n固定提示词]
  PT --> MCP[ModelCallPoint\n固定模型入口]
  MCP --> CV[ContractValidator\n固定输入输出结构]
  CV --> Snap[Snapshot\n固定可回放证据]
```

### 6.2 AgentPolicy —— 给 Agent 立的规矩

一句话：每个阶段绑定的不是"一个 Agent 名字"，而是一份"行为契约"，写清允许/禁止的动作、能用的工具、能调的模型调用点。

```python
# domain/agent_policy.py
class AgentPolicy:
    allowed_actions: frozenset[str]      # 只能做这些
    forbidden_actions: frozenset[str]    # 绝不能做这些
    tool_allowlist: frozenset[str]       # 只能用这些工具
    model_call_points: frozenset[str]    # 只能调这些模型入口

    def ensure_action_allowed(self, action: str) -> None:
        if action in self.forbidden_actions:
            raise ValueError(f"Action {action} is forbidden")
        if self.allowed_actions and action not in self.allowed_actions:
            raise ValueError(f"Action {action} is not allowed")
```

比如分镜阶段的策略会写 `forbidden_actions: [call_image_model, bypass_approval]`——分镜 Agent 想偷偷调图片模型或跳过审批？门都没有。

### 6.3 HermesAgent —— 自然语言入口，但只能"派工"不能"动手"

一句话：用户说"第 8 镜脸崩了重跑"，HermesAgent 负责听懂、定位对象、决定路由，但它**不直接改数据、不直接调模型**，只产出一个受控的执行请求。

```mermaid
flowchart LR
  U[用户: 第8镜脸崩了重跑] --> H[HermesAgent]
  H --> IC[意图识别: rerun_shot_image]
  IC --> ER[实体定位: project/episode/shot-8]
  ER --> PG[策略守卫: 检查锁定/审批]
  PG --> Req[StageExecutionRequest]
  Req --> WF[交给 Workflow 执行]
```

这样自然语言的灵活性和生产流程的确定性就**两全**了。

---

## 7. dddmanju 完整领域地图

把前面所有上下文拼在一起，就是 dddmanju 的全貌。下面这张图按"限界上下文"分组，
每个上下文标注了核心聚合，与 `src/manju/domain/` 下的文件一一对应。

```mermaid
flowchart TB
  subgraph 项目上下文[项目上下文 project.py]
    Project[Project 聚合根]
    Episode[Episode 聚合根]
    Novel[NovelChapter 实体]
    Platform[PlatformProfile 值对象]
  end

  subgraph 编剧上下文[编剧策划上下文 story.py]
    Intent[CreativeIntent]
    Structure[DramaticStructure]
    Script[EpisodeScript]
    Beat[Beat / DialogueLine]
  end

  subgraph 分镜上下文[分镜导演上下文 storyboard.py]
    Storyboard[Storyboard 聚合根]
    Scene[Scene 实体]
    Shot[Shot 实体]
    Plans[CameraPlan / PerformancePlan\n/ CompositionPlan / LightingPlan 值对象]
  end

  subgraph 连续性上下文[连续性治理 continuity.py]
    ContinuityCtx[ContinuityContext]
    Report[ContinuityReport]
  end

  subgraph 产物上下文[产物上下文 artifact.py]
    Artifact[Artifact 聚合根]
    Quality[QualityReview quality.py]
    Candidate[CandidateSet candidate.py]
  end

  subgraph 工作流上下文[工作流编排 workflow.py]
    Template[WorkflowTemplate]
    Run[WorkflowRun 聚合根]
    StageRun[StageRun / StepRun]
    Gate[ApprovalGate]
  end

  subgraph 模型治理上下文[模型治理 model_governance/]
    Provider[ModelProvider]
    Capability[ModelCapability]
    CallPoint[ModelCallPoint]
    Binding[ModelBinding]
    Invocation[ModelInvocation]
  end

  subgraph 知识上下文[知识库 knowledge.py]
    Source[KnowledgeSource]
    Policy[KnowledgePolicy]
  end

  Project --> Episode
  Episode --> Intent --> Structure --> Script
  Script --> Storyboard --> Scene --> Shot
  Storyboard --> ContinuityCtx --> Report
  Shot --> Artifact --> Quality
  Run --> StageRun --> Gate
  StageRun --> CallPoint --> Binding --> Invocation
  StageRun --> Artifact
  StageRun --> Source
```

### 8.1 每个文件对应的领域职责

| 文件 | 限界上下文 | 核心对象 | 一句话职责 |
| --- | --- | --- | --- |
| `domain/project.py` | 项目 | Project / Episode / NovelChapter | 管 IP、章节、分集 |
| `domain/story.py` | 编剧 | CreativeIntent / EpisodeScript / Beat | 从小说到剧本节拍 |
| `domain/storyboard.py` | 分镜 | Storyboard / Scene / Shot | 把剧本拆成可拍的镜头 |
| `domain/continuity.py` | 连续性 | ContinuityContext / ContinuityReport | 检查镜头之间是否连贯 |
| `domain/artifact.py` | 产物 | Artifact | 保存并锁定每一步结果 |
| `domain/quality.py` | 产物 | QualityReview | 给产物打分 |
| `domain/candidate.py` | 产物 | CandidateSet / SelectionDecision | 多候选与导演选择 |
| `domain/workflow.py` | 工作流 | WorkflowRun / StageRun / ApprovalGate | 编排生产流程 |
| `domain/agent_policy.py` | 工作流 | AgentPolicy | 固化 Agent 行为边界 |
| `domain/prompt_template.py` | 工作流 | PromptTemplate | 固化提示词版本 |
| `domain/model_governance/` | 模型治理 | Provider/Capability/CallPoint/Binding/Invocation | 管模型选型与调用记录 |
| `domain/knowledge.py` | 知识库 | KnowledgeSource / KnowledgePolicy | RAG 知识入库与检索策略 |
| `domain/idempotency.py` | 通用 | IdempotencyKey | 防重复执行 |
| `domain/events.py` | 通用 | DomainEvent / OutboxEvent | 领域事件与可靠发布 |

---

## 8. 核心不变量速查表

"不变量"（Invariant）是 DDD 里最该背下来的词：**聚合任何时候都必须满足的规则**。
下面这张表把 dddmanju 里最重要的不变量列出来，每条都能在测试里找到对应验证。

| 聚合 | 不变量 | 代码位置 | 对应测试 |
| --- | --- | --- | --- |
| Project | 同项目内 Episode 编号唯一 | `plan_episodes()` | `test_project_domain.py` |
| Project | 已归档项目不能启动工作流 | `ensure_can_start_workflow()` | 同上 |
| Artifact | 必须有来源 StageRun/StepRun | `__post_init__` | `test_artifact_domain.py` |
| Artifact | 已锁定不可被覆盖 | `ensure_can_replace()` | 同上 |
| Storyboard | Shot 序号连续且唯一 | `add_shot()` / `reorder_shots()` | `test_storyboard_domain.py` |
| Storyboard | 已锁定 Shot 不能改 | `lock_shot()` | 同上 |
| WorkflowRun | 依赖未完成不能执行 | `dependencies_satisfied()` | `test_workflow_domain.py` |
| WorkflowRun | 等待审批不能自动进入下一阶段 | `next_runnable_stage()` | 同上 |
| ModelProvider | 不能存密钥 | `create()` | `test_model_governance.py` |
| ModelBinding | 禁用供应商不能绑定生产 | `ModelBinding.create()` | 同上 |
| ModelCallPoint | 参考图调用点必须绑支持参考图的模型 | `validate_capability()` | 同上 |

> 记忆口诀：**锁定的不能改，归档的不能跑，依赖没完不能走，密钥永远不进领域层。**

---

## 9. 怎么对照 todo.md 读这套设计

`ddd漫剧生成todo.md` 是开发清单，本教程是它的"导读"。建议这样配合使用：

1. **先按上下文分组看 todo**：todo 的章节（项目骨架、领域基础、Workflow、模型治理、
   RAG…）正好对应第 8 节的限界上下文。先搞清楚"这一章属于哪个上下文"。
2. **每个聚合先看不变量**：写代码前先把第 9 节的不变量列出来，它们就是你的测试用例。
   DDD 的开发顺序是"先写不变量测试，再写聚合行为"。
3. **P0 必须先闭环**：todo 里 P0 标记的是"地基"——Project、WorkflowRun、StageRun、
   Artifact、ModelInvocation。没有它们，后面的角色一致性、多候选、RAG 都无处落脚。
4. **模型相关一律走 ModelCallPoint**：看到任何"调模型"的需求，先问"调用点是谁？绑定是谁？
   ModelInvocation 记了吗？"——这是 dddmanju 最硬的一条规矩。
5. **Agent 永远是受控执行者**：看到 Agent，就想到它背后有 AgentPolicy + PromptTemplate +
   Contract 三道约束，它不能自己决定下一步。

### 9.1 一张图收尾：DDD 让"复杂"变"可控"

```mermaid
flowchart LR
  Complex[漫剧生产的复杂性\n多步骤/会失败/要人工/要复现] --> DDD{DDD 怎么拆}
  DDD --> A[聚合\n守住每个对象的规则]
  DDD --> B[Workflow\n固定生产顺序]
  DDD --> C[ModelCallPoint\n统一模型入口]
  DDD --> D[Artifact + 快照\n每步可追溯可回放]
  A --> Result[可控 / 可恢复 / 可审批 / 可复现]
  B --> Result
  C --> Result
  D --> Result
```

DDD 不是为了写更多代码，而是为了让**业务规则有家可归**：
规则写在聚合里，流程写在 Workflow 里，模型治理写在 Model Governance 里。
当需求变化时，你能准确知道"该改哪里"，这就是 dddmanju 选择 DDD 的根本原因。

---

## 10. DDD 进阶：战略设计与高级战术模式

> 前面 1-9 节讲的是"怎么用 DDD"。这一节站在**架构师**视角，讲 DDD 里更深、
> 也更容易被忽略的进阶知识。读懂这一节，你才算从"会写聚合"升级到"会设计系统"。
>
> DDD 分两层：**战略设计**（Strategic Design，宏观切分系统）和
> **战术设计**（Tactical Design，微观建模对象）。
> 前 9 节偏战术，这一节先补战略，再补几个高级战术模式。

### 10.1 战略 vs 战术：先有城市规划，再砌每一块砖

用**盖城市**来理解 DDD 的两层设计：

```text
战略设计 = 城市规划：这里是住宅区、那里是商业区、工厂放郊区，区之间修什么路。
战术设计 = 盖房子：每栋楼的承重墙、水电、户型怎么设计。
```

如果跳过城市规划直接盖楼，结果就是：工厂和学校挨在一起、马路修得乱七八糟。
软件也一样——**很多团队一上来就写聚合（盖房子），却没先划分上下文（城市规划），
最后边界一团糊，这是 DDD 落地失败的头号原因。**

```mermaid
flowchart TB
  subgraph S[战略设计 Strategic·城市规划·宏观]
    S1[识别子域 Subdomain\n哪些是核心/支撑/通用] --> S2[划分限界上下文\n切出几个独立的"区"]
    S2 --> S3[设计上下文映射\n区与区之间怎么修路]
  end
  subgraph T[战术设计 Tactical·盖房子·微观]
    T1[聚合 / 实体 / 值对象] --> T2[领域服务 / 领域事件]
    T2 --> T3[仓储 / 工厂]
  end
  S3 --> T1
```

| | 战略设计 | 战术设计 |
| --- | --- | --- |
| 类比 | 城市规划 | 盖每一栋楼 |
| 关注 | 系统有几个"世界"、怎么协作 | 每个世界内部怎么建模 |
| 产物 | 子域、限界上下文、上下文映射 | 聚合、实体、值对象、事件、仓储 |
| 本教程 | 10.2 - 10.4 | 前 9 节 + 10.5 - 10.8 |

一句话：**战略决定"系统有几个世界、世界之间怎么说话"；
战术决定"每个世界内部怎么搭积木"。** 先有地图，再有积木。


### 10.2 子域：把钱和人投在刀刃上

先讲个生活场景。你开一家**网红奶茶店**，要做的事一大堆：

```text
调配独家茶饮配方   <- 这是你能火的根本
门店收银           <- 必须有，但哪家店都一样
记账报税           <- 必须有，但完全可以外包
```

聪明的老板会把**最强的人和最多的钱**砸在"独家配方"上，
收银用现成的 POS 机，记账请代理公司。绝不会反过来——
花三个月自研一套记账系统，却让配方随便糊弄。

DDD 把这个朴素道理叫做**子域划分**，把业务分成三类：

| 子域类型 | 一句话 | 奶茶店类比 | 投入策略 | dddmanju 里是谁 |
| --- | --- | --- | --- | --- |
| 核心域 Core | 你赖以生存的看家本领 | 独家配方 | 自研 + 最强团队 + 最严 DDD | 分镜导演、连续性治理、模型治理 |
| 支撑域 Supporting | 必须有但不决定输赢 | 点单排队系统 | 自研但可简化 | 项目管理、审批流 |
| 通用域 Generic | 谁家都一样，能买就买 | 收银机、记账 | 买现成 / 用开源 | 鉴权、对象存储、消息队列 |

```mermaid
flowchart TB
  subgraph 核心域[核心域 Core·重兵投入]
    C1[分镜导演]
    C2[连续性治理]
    C3[模型治理]
  end
  subgraph 支撑域[支撑域 Supporting·适度投入]
    S1[项目/分集管理]
    S2[审批流]
  end
  subgraph 通用域[通用域 Generic·买现成]
    G1[鉴权]
    G2[对象存储]
    G3[消息队列]
  end
  核心域 -.规则复杂·变化快·最该上充血DDD.-> 结论[把精力花在这]
  通用域 -.别自研·别过度设计.-> 结论2[一个CRUD就够]
```

**为什么这对架构师极其重要？** 因为精力是有限的。如果你给"鉴权"这种通用域
也套上一整套聚合根、领域事件、不变量，那是杀鸡用牛刀，纯属浪费；
反过来，如果你给"模型治理"这种核心域只写个简单 CRUD，系统很快就会失控
（几百个模型、6 家供应商、成本质量全混在一起）。

> dddmanju 的实际选择：`model_governance` 被单独做成一个**子包**，里面规则最重、
> 测试最多。因为"用哪个模型、健不健康、贵不贵、能不能上生产"正是这个 AI 漫剧
> 系统的核心竞争力——它直接决定成片质量和成本。这就是"把刀用在刀刃上"。

### 10.3 上下文映射 Context Map：上下文之间怎么"说话"

限界上下文不是孤岛，它们要互相协作。问题是：**两个团队、两套模型，
该用什么姿势对接？** DDD 把现实中常见的协作姿势总结成几种，
这就是"上下文映射"——它是战略设计里最实用的沟通工具。

先用一个**公司部门**的比喻理解这几种关系：

```mermaid
flowchart LR
  A[上游上下文\n供应方] -->|关系类型决定姿势| B[下游上下文\n使用方]
```

| 关系 | 通俗比喻 | 什么时候用 |
| --- | --- | --- |
| Partnership 合作 | 两个部门绑一条船，KPI 共担 | 双方必须同时成功 |
| Shared Kernel 共享内核 | 两部门共用一份《员工手册》，改动须双方同意 | 共享一小块稳定模型 |
| Customer-Supplier 客户-供应商 | 下游是甲方，上游排期优先满足它 | 上游愿意配合下游 |
| Conformist 遵奉者 | 小公司对接大平台，平台说啥就是啥 | 上游强势、无力改变 |
| **防腐层 ACL** | 进口商品先过**海关翻译报关** | 上游模型乱，要隔离保护自己 |
| Open Host Service 开放主机 | 上游开一个标准 API 给所有人用 | 上游要服务很多下游 |
| Published Language 发布语言 | 大家统一说"普通话"（如 JSON Schema） | 跨系统标准化交换 |
| Separate Ways 各行其道 | 两件事没关系，干脆不对接 | 集成成本大于收益 |
| Big Ball of Mud 大泥球 | 没有边界的一锅粥 | ⚠️ 反面教材，要避免 |

**dddmanju 真实的上下文映射长这样**——注意箭头上标的关系类型：

```mermaid
flowchart TB
  Story[编剧上下文] -->|Customer-Supplier\n上游产出剧本供下游用| Storyboard[分镜上下文]
  Char[角色上下文] -->|Customer-Supplier\n提供角色一致性资产| Storyboard
  Storyboard -->|Customer-Supplier\n产出 Shot/Prompt| Media[媒体生成]
  Media -->|防腐层 ACL\n经 Gateway 翻译各家模型| ModelGov[模型治理上下文]
  Workflow[工作流上下文] -->|Published Language\n用 Snapshot/契约交换| ModelGov
  Knowledge[知识库上下文] -->|Open Host Service\n按 KnowledgePolicy 开放检索| Storyboard
  ModelGov -->|防腐层 ACL| Ext[(6家外部模型供应商)]
  style ModelGov fill:#2d6a4f,color:#fff
  style Ext fill:#9b2226,color:#fff
```

读这张图的方法：

- **编剧 → 分镜 → 媒体** 是一条"客户-供应商"链：上游每一步的产出，
  都是下游的原料。上游要照顾下游的需求（比如剧本必须给出角色标记，分镜才能用）。
- **媒体/工作流 → 模型治理 → 外部供应商** 这一段用了**防腐层**：
  外部 6 家供应商的协议再乱，也先在模型治理上下文的 Gateway 这道"海关"被翻译成
  统一语言，绝不让混乱渗进核心业务。
- **知识库 → 分镜** 用"开放主机"：知识库不针对某个上下文定制，
  而是开放一套按 `KnowledgePolicy` 受控的检索服务，谁需要谁来调。

> 一句话：上下文映射就是**给每条"上下文之间的箭头"贴一个标签**，
> 标签告诉你"这条边该用什么姿势对接、谁迁就谁、要不要建海关"。
> dddmanju 里最关键的标签就是模型治理边界上的那个**防腐层**——下一节细讲。

### 10.4 防腐层 ACL：dddmanju 如何隔离 6 家模型供应商

这是 dddmanju 最值得讲的战略设计。问题背景：

> 系统要接百炼、火山即梦、哈吉米、Aipro、ARK、Fish 六家模型供应商。
> 每家的 API 协议、鉴权方式、返回格式**全都不一样**：
> 百炼是 OpenAI 兼容、即梦要 HMAC 签名+轮询、Fish 返回二进制音频……

如果让领域层直接面对这 6 套协议，领域代码就会被"上游的混乱"腐蚀。

**先看没有防腐层会有多惨**（反面教材）：

```python
# ❌ 没有防腐层：业务代码里直接 if 供应商，混乱开始蔓延
def generate_image(provider, prompt):
    if provider == "bailian":
        # 百炼：提交任务拿 task_id，再轮询
        task = http.post(".../text2image", headers={"Authorization": f"Bearer {KEY}"})
        while True: ...轮询...
    elif provider == "jimeng":
        # 即梦：先算 HMAC V4 签名，再提交，再轮询，结果还是 base64
        sign = hmac_v4(ak, sk, ...)
        ...
    elif provider == "fish":
        # Fish：返回的是二进制音频，不是 JSON
        ...
    # 每加一家供应商，这个函数就长一截，业务逻辑被淹没
```

这个函数会变成噩梦：业务逻辑（"我要为第 8 镜出图"）和供应商细节
（签名、轮询、二进制解析）**搅在一起**，改一家影响全家，测试也没法写。

**防腐层（Anticorruption Layer，简称 ACL）**的思路是：在领域和外部之间
建一道"海关"。所有外来数据先翻译成领域**统一语言**，再进入领域。
就像进口商品必须先过海关报关、贴中文标签，才能上货架。

```mermaid
flowchart TB
  subgraph Domain[领域层 / 应用层 —— 只认一种语言]
    Svc[ModelInvocationService]
    Port[ModelGateway Port\n统一: invoke→GatewayResponse]
  end
  subgraph ACL[防腐层 Adapters —— 翻译各家方言]
    A1[BailianAdapter\nOpenAI兼容]
    A2[JimengAdapter\nHMAC签名+轮询]
    A3[FishAdapter\n二进制音频]
    A4[HajimiAdapter]
  end
  Svc --> Port
  Port --> A1 --> P1[(百炼 API)]
  Port --> A2 --> P2[(即梦 API)]
  Port --> A3 --> P3[(Fish API)]
  Port --> A4 --> P4[(lmuai API)]
```

关键设计（对应 `application/model_governance/gateways.py` 与 `infrastructure/*_adapter.py`）：

```python
# 领域/应用层只依赖这个 Port，永远只看到统一的 GatewayResponse
class ModelGateway(Protocol):
    def invoke(self, request: GatewayRequest) -> GatewayResponse: ...

# 每个供应商一个 Adapter，把"方言"翻译成"普通话"
# 即梦的 HMAC 签名、轮询、base64 解码……全被关在 Adapter 内部
class JimengImageGateway:
    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        # 签名、提交、轮询、解析 —— 外部的复杂性到此为止
        ...
        return GatewayResponse(output=..., latency_ms=..., cost=...)
```

> 防腐层的价值：**换供应商、加供应商，领域层一行都不用改。**
> 即梦签名算法再怪、Fish 返回格式再特殊，都被挡在防腐层这道海关之外。
> 这就是"把外部世界的混乱挡在领域之外"的真正落地。

### 10.5 聚合设计的四条经验法则

新手最容易犯的错就是把聚合做得**太大**。

先打个比方：聚合就像**一个文件夹**。你会把整个公司所有文件都塞进一个文件夹吗？
不会——那样每次找东西都要翻半天，还容易误删。你会按"必须放一起"的原则分文件夹。
聚合也一样：**只把"必须同时保证正确"的东西放进同一个聚合**。

Vaughn Vernon 在《实现领域驱动设计》里总结了四条法则，结合 dddmanju 解释如下。

**法则一：聚合内强一致，聚合间最终一致。**

聚合是"事务边界"——一次数据库事务只动一个聚合。
聚合内部的规则立刻满足（强一致）；跨聚合的事情，靠事件慢慢对齐（最终一致）。

```text
✅ 一次事务：锁定一个 Artifact（聚合内，立即一致）
❌ 一次事务：锁定 Artifact + 改 WorkflowRun + 更新 Episode（跨 3 个聚合）
   -> 正确拆法：先锁 Artifact，提交；
      再发 ArtifactLocked 事件 -> 异步推进 WorkflowRun 和 Episode
```

为什么不能一个事务改三个聚合？因为那样数据库要同时锁住三大块数据，
并发一高就互相等待、死锁，系统直接卡死。**单聚合事务 = 锁的范围小 = 系统能扛并发。**

**法则二：通过 ID 引用其它聚合，不要持有对象引用。**

看 dddmanju 的 `Episode`：它不抱着 `Storyboard` 对象，只存一个 `storyboard_id` 字符串。

```python
@dataclass
class Episode:
    id: str
    storyboard_id: str | None = None   # 只存 ID，不存 Storyboard 对象
    final_video_id: str | None = None
```

对比一下两种写法的后果：

```mermaid
flowchart LR
  subgraph 错误[❌ 持有对象引用]
    E1[Episode] --> SB1[Storyboard] --> SH1[几十个 Shot] --> AR1[上百个 Artifact]
  end
  subgraph 正确[✅ 只存 ID]
    E2[Episode\nstoryboard_id=abc] -.需要时再查.-> SB2[Storyboard]
  end
```

左边：加载一个 Episode，像拽着一根线把整条鱼、整张网全拖上岸，内存瞬间爆炸。
右边：只记一个 ID，真正需要分镜时再按 ID 去查。**这就是"按需加载"。**

**法则三：聚合要小。** 能用"引用 ID"就不要"包含对象"。dddmanju 里
`CandidateSet`（候选集）只管自己那一组候选图，不把整个 `Shot` 吃进来，只引用 `shot_id`。

**法则四：用业务不变量决定边界，而不是用"长得像"决定边界。**

`Shot`（镜头）和 `Artifact`（产物图）看起来关系很近，新手很容易把它们塞进一个聚合。
但 dddmanju 故意把它们拆成**两个聚合**：

```mermaid
flowchart LR
  subgraph SB[Storyboard 聚合]
    Shot1[Shot\n只存 image_artifact_id]
  end
  subgraph AF[Artifact 聚合]
    Art1[Artifact\n自己管锁定/评分]
  end
  Shot1 -.通过 ID 引用.-> Art1
```

因为"产物能否被覆盖"是 Artifact 自己的不变量，"镜头顺序是否连续"是 Storyboard 的
不变量，两者的事务边界不同，强行合并会让任何一个小改动都锁住一大片数据。

### 10.6 CQRS：读写分离

先讲个餐厅的比喻：

```text
后厨（写）：严格按配方做菜，多一克盐都不行 —— 慢一点没关系，出品必须对。
菜单（读）：图文并茂、方便顾客快速点单 —— 它只是"展示"，不参与做菜。
```

你不会让顾客拿着"配方工艺单"去点菜，也不会让后厨照着"精美菜单"去炒菜。
**做菜的模型（写）和展示的模型（读）天生就该是两个东西。**

CQRS（Command Query Responsibility Segregation，命令查询职责分离）就是这个意思：
**改数据用一套模型，读数据用另一套模型。**

```mermaid
flowchart TB
  subgraph Write[写模型 Command·像后厨]
    direction TB
    Cmd[启动工作流 StartWorkflowRun] --> Agg[WorkflowRun 聚合\n充血·守不变量·慢但对]
    Agg --> Repo[Repository 存完整聚合]
  end
  subgraph Read[读模型 Query·像菜单]
    direction TB
    Q[前端要"运行进度看板"] --> View[只读视图/投影\n直接查表·快·随便拼字段]
  end
  Repo -.同一份数据,两种读法.-> DB[(数据库)]
  View -.-> DB
```

为什么要分？因为**写和读的诉求是相反的**：

| | 写（命令） | 读（查询） |
| --- | --- | --- |
| 目标 | 保证业务规则不被破坏 | 快速、灵活地展示 |
| 做法 | 加载完整聚合，跑充血逻辑 | 直接查需要的几列 |
| 慢一点 | 可以，正确第一 | 不行，用户在等 |

dddmanju 的体现：

- **写侧**：`WorkflowRunRepository.get()` 返回**完整充血聚合**，
  因为要调 `next_runnable_stage()`、守"依赖未完成不能跑"这类不变量。
- **读侧**：一个"运行看板"要展示几百个 StageRun 的进度，
  如果也加载完整聚合会非常重。更合适的是建**只读投影**，
  直接从 `stage_runs` 表 `SELECT stage_name, status` 几列，快得多。

> 入门提示：CQRS **不等于**"必须上两套数据库、上消息队列"。
> 最轻量的 CQRS 就是：**写走聚合+仓储，读走专门的查询方法**。
> 先做到"读写职责分离"，将来量大了再考虑独立读库。别一上来就过度设计。

### 10.7 最终一致性与 Outbox（一致性怎么落地）

第 4 节讲过领域事件，这里讲清楚它背后的**最终一致性**思想。

先理解两个词：

- **强一致**：改完立刻处处正确。像"同一个账户转账"，钱一扣，余额马上对。
- **最终一致**：先各自记账，过一会儿对齐。像"微信发红包"——
  你点了发，对方不一定**那一瞬间**收到，但**最终**一定会到账，绝不会凭空消失。

跨多个聚合的协作，强行追求强一致会让系统卡死（见 10.5 法则一），
所以 DDD 选择**最终一致**：先把自己那块改好，再发个事件，让别人慢慢跟上。

**但这里有个经典陷阱。** 看这段危险的代码：

```python
# ❌ 危险写法：两件事不在一个事务里
artifact.lock()
db.commit()                 # 第一步：数据库锁成功了
mq.publish("ArtifactLocked")  # 第二步：如果这里崩了/网络断了……
# 结果：数据库说"锁了"，但通知没发出去 -> 下游永远不知道 -> 状态永久不一致
```

数据库改成功了，但发消息失败了——**数据和事件对不上，这是分布式系统头号噩梦。**

dddmanju 的解法是 **Outbox 模式**（出箱模式）。核心一招：
**把"要发的事件"也当成业务数据，和业务一起写进同一个事务。**

```python
# ✅ dddmanju 的 SQLAlchemyUnitOfWork.commit
def commit(self) -> None:
    # 业务数据 + 事件，写进同一个事务，要么一起成功，要么一起回滚
    for event in self._pending_events:
        self.outbox.add(OutboxEvent.from_domain_event(event))
    self._pending_events.clear()
    self._session.commit()        # 一次提交，原子落库
```

```mermaid
flowchart LR
  Act[锁定 Artifact] --> UoW[(同一个事务\n要么全成要么全败)]
  UoW --> T1[artifacts 表\nlocked=true]
  UoW --> T2[outbox_events 表\nstatus=pending]
  Worker[OutboxPublisher\n后台轮询] -->|读出 pending| T2
  Worker -->|投递成功后标记 published| Bus[消息总线 / SSE]
  Bus --> Sub[推进 Workflow / 通知前端]
```

像寄信一样理解：你把信（事件）和账本（业务数据）锁进同一个保险箱（事务）。
邮差（OutboxPublisher）稍后来取信寄出。**邮差就算今天没来，信还在保险箱里，
明天照样寄。** 这样：

- 业务表和 `outbox_events` 在**同一事务**里落库 → 强一致，绝不会"改了数据没事件"。
- 事件的实际投递由后台 Worker 轮询完成 → 最终一致。
- Worker 挂了也不丢事件，恢复后接着发。

> 这就是 dddmanju "可恢复、不丢事件" 的底层保障，也是所有靠谱事件驱动系统的标配。

### 10.8 规约模式 Specification

打个比方：相亲网站怎么判断"这个对象合不合适"？它有一串条件：
身高达标、收入达标、城市匹配、没有不良记录……**每一条都是一个独立的"规约"，
全部满足才算匹配。** 规约模式就是把这种"一组可组合的判断条件"做成对象。

当"判断一个东西满不满足某组复杂条件"的逻辑越来越多、还散落在各处时，
就该把它们收拢成规约。

dddmanju 的 `ModelSelectionPolicy` / `BindingEvaluator` 正是这个思想：
"一个模型能不能当某个调用点的生产绑定"，由一串规则共同裁决。

```python
# 概念示意：把"能否绑定"的规则集中成一组可复用、可命名的判断
violations = []
if not policy.cost_within_budget(avg_cost):        violations.append("成本超预算")
if not policy.latency_within_budget(avg_latency):  violations.append("耗时超预算")
if not policy.success_rate_acceptable(rate):       violations.append("成功率不达标")
eligible = not violations    # 全部满足才合格
```

```mermaid
flowchart LR
  M[候选模型] --> R1{成本达标?}
  R1 -->|是| R2{耗时达标?}
  R2 -->|是| R3{成功率达标?}
  R3 -->|是| OK[✅ 可绑定生产]
  R1 -->|否| NO[❌ 记录违规原因]
  R2 -->|否| NO
  R3 -->|否| NO
```

好处：每条规则**可命名、可组合、可单独测试**。哪天要加一条"质量分必须达标"，
只需再追加一个判断，不用去翻散落各处的 `if`。规则集中了，业务意图也就清晰了。

### 10.9 事件风暴 Event Storming：模型是怎么被"找出来"的

前面都在讲"模型长什么样"，但你可能一直有个疑问：
**这些聚合、事件，最初到底是谁、怎么定出来的？** 答案常常是"事件风暴"。

事件风暴是一种**开会用便利贴梳理业务**的方法。一屋子人（产品、开发、业务专家）
围着一面墙，按下面的颜色约定贴纸条：

```text
🟧 橙色 = 领域事件（已经发生的事实，过去式）
🟦 蓝色 = 命令（某人触发的动作）
🟨 黄色 = 聚合（命令作用、事件产生的那个"东西"）
```

把漫剧生产"按时间顺序发生的事"全贴上墙，就会得到这样一条时间线：

```mermaid
flowchart LR
  C1[🟦 启动工作流] --> A1[🟨 WorkflowRun] --> E1[🟧 WorkflowRunStarted]
  E1 --> C2[🟦 执行阶段] --> A2[🟨 StageRun] --> E2[🟧 StageRunCompleted]
  E2 --> C3[🟦 请求审批] --> A3[🟨 ApprovalGate] --> E3[🟧 ApprovalRequested]
  E3 --> C4[🟦 锁定产物] --> A4[🟨 Artifact] --> E4[🟧 ArtifactLocked]
```

贴完一面墙，规律自然浮现：

- 反复出现的**黄色名词**（WorkflowRun、StageRun、Artifact）→ 很可能就是**聚合**。
- 每个**橙色事实** → 就是要落库的**领域事件**。
- 触发动作的**蓝色** → 就是**命令 / 应用层用例**。

> dddmanju 的 `domain/events.py` 里那一串事件，本质就是一次事件风暴的成果
> **固化成了代码**。所以事件风暴不是花架子，它是"从业务到模型"最自然的桥。

### 10.10 新手最常踩的 5 个坑

| 坑 | 症状 | 正确做法 |
| --- | --- | --- |
| 聚合做太大 | 加载一个对象拖出半个数据库 | 用 ID 引用，拆小聚合 |
| 贫血复辟 | 聚合只有字段，规则又跑回 Service | 行为和不变量写回聚合 |
| 领域层依赖框架 | domain 里 import SQLAlchemy / requests | 依赖倒置，用 Port |
| 一个事务改多个聚合 | 跨聚合强一致，锁竞争严重 | 单聚合事务 + 事件最终一致 |
| 上下文不分 | "结构""模型"等词到处打架 | 划清限界上下文，各说各话 |

> 一句话收尾进阶篇：**战术（聚合/实体/值对象）决定单点代码质量，
> 战略（限界上下文/上下文映射）决定系统能不能长期演进。两者都要会。**

---

## 11. 手把手：从零设计你自己的 DDD 领域（实战七步法）

> 前面都在"读" dddmanju 的设计。这一节换个角色：**你来当架构师**，
> 我给你一套可以照着走的"七步法"。我们用一个**全新的、人人都懂的例子**——
> "在线点餐系统"——从一张白纸走到一套清晰的领域模型。
> 学会这七步，你就能把它套用到任何自己的业务上。

### 11.0 七步法总览

```mermaid
flowchart TB
  S1[第1步 讲故事\n用大白话写业务] --> S2[第2步 事件风暴\n找出事件/命令/名词]
  S2 --> S3[第3步 划分子域\n分清核心/支撑/通用]
  S3 --> S4[第4步 切限界上下文\n圈出几个独立世界]
  S4 --> S5[第5步 找聚合\n谁守谁的不变量]
  S5 --> S6[第6步 分实体/值对象\n有没有ID看变不变]
  S6 --> S7[第7步 定事件与接口\n上下文之间怎么对话]
  S7 --> Done[可落地的领域模型]
```

记住一句口诀：**先讲故事，再找名词，分世界，定边界，最后才写代码。**
顺序千万别反——新手最容易一上来就建表、写类，那是本末倒置。

### 11.1 第 1 步：用大白话把业务讲一遍

不要碰任何技术。先像给朋友讲一样，把业务讲清楚。我们的例子：

> "顾客在 App 上浏览菜单，把菜加进购物车，下单并支付。
> 餐厅接单后开始备餐，备好通知骑手取餐，骑手送达后订单完成。
> 顾客可以在送达前取消订单；已经备餐的订单取消要收费。"

就这么一段话，已经藏着所有设计线索。**好的领域设计，从一段说人话的业务描述开始。**

> 小技巧：把这段话读给真正懂业务的人（这里是餐厅老板）听，让他纠正你。
> 这就是 DDD 强调的**统一语言**——你、产品、业务专家，必须用同一套词。

### 11.2 第 2 步：事件风暴，把"发生的事"全找出来

拿出便利贴（或在白板上），把上面故事里**按时间发生的事实**全列出来，
用过去式（这是识别"领域事件"的诀窍）：

```text
🟧 事件（过去式）        🟦 命令（谁触发）      🟨 名词（那个"东西"）
菜品被浏览              浏览菜单              菜单 Menu
商品被加入购物车        加入购物车            购物车 Cart
订单被提交              下单                  订单 Order
订单被支付              支付                  订单 Order / 支付 Payment
订单被接单              接单                  订单 Order
备餐已开始              开始备餐              订单 Order
骑手已取餐              取餐                  配送 Delivery
订单已送达              确认送达              配送 Delivery
订单被取消              取消订单              订单 Order
```

```mermaid
flowchart LR
  C1[🟦下单] --> A1[🟨Order] --> E1[🟧订单被提交]
  E1 --> C2[🟦支付] --> E2[🟧订单被支付]
  E2 --> C3[🟦接单] --> E3[🟧订单被接单]
  E3 --> C4[🟦开始备餐] --> E4[🟧备餐已开始]
  E4 --> C5[🟦取餐] --> A2[🟨Delivery] --> E5[🟧骑手已取餐]
  E5 --> E6[🟧订单已送达]
```

**看出门道了吗？** 反复出现的黄色名词——`Order`、`Cart`、`Menu`、`Delivery`——
就是我们后面要做成**聚合**的候选。这一步的产出就是下一步的原料。

### 11.3 第 3 步：划分子域，想清楚"哪里该使劲"

回顾 10.2：不是所有部分都一样重要。给点餐系统分个类：

| 子域 | 类型 | 为什么 |
| --- | --- | --- |
| 下单交易（Order） | 核心域 | 这是平台赚钱的命脉，规则最复杂（取消、退款、状态流转） |
| 配送调度（Delivery） | 核心域 | 送得快不快是竞争力 |
| 菜单管理（Menu） | 支撑域 | 必须有，但就是增删改查 |
| 支付（Payment） | 通用域 | 接微信/支付宝即可，别自研 |
| 账号登录 | 通用域 | 用现成的鉴权 |

> 架构师的决策：**把最强的人和最严的 DDD 投到 Order 和 Delivery 上**；
> Menu 做简单点；Payment、登录直接接第三方。别在通用域上浪费充血模型。

### 11.4 第 4 步：切限界上下文，圈出几个"独立世界"

子域是"业务视角"的划分，限界上下文是"模型视角"的划分，两者常常接近但不等同。
判断"该不该切成两个上下文"的黄金问题是：

> **同一个词，在两个地方含义一样吗？如果不一样，就该切开。**

经典例子：`Order` 这个词——

- 在**交易上下文**里，Order 关心的是"金额、优惠、支付状态、能不能取消"。
- 在**配送上下文**里，Order 关心的是"取餐地址、送餐地址、骑手、距离"。

同一个"订单"，两个上下文关心的完全是两回事！硬塞进一个模型，
这个类就会有 50 个字段、谁都不敢动。所以切开：

```mermaid
flowchart TB
  subgraph 交易上下文[交易上下文 Ordering]
    O1[Order\n金额/优惠/支付状态/取消规则]
    Cart[Cart 购物车]
  end
  subgraph 配送上下文[配送上下文 Delivery]
    D1[DeliveryJob\n取餐点/送达点/骑手/距离]
  end
  subgraph 菜单上下文[菜单上下文 Catalog]
    M1[Menu / Dish]
  end
  subgraph 支付上下文[支付上下文 Payment·通用域]
    P1[Payment 对接第三方]
  end
  交易上下文 -->|订单已支付事件| 配送上下文
  菜单上下文 -->|提供菜品快照| 交易上下文
  交易上下文 -->|发起支付| 支付上下文
```

注意：配送上下文里那个东西我们**故意改名叫 `DeliveryJob`**，不叫 Order。
这样两个世界各用各的词，互不打架——这正是"限界上下文"的精髓。
它们之间用**领域事件**（订单已支付 → 触发配送）来对话。

### 11.5 第 5 步：找聚合，问"谁必须守谁的规矩"

在交易上下文里继续往细做。怎么知道 `Order` 该是聚合根、`OrderItem` 该在它内部？
用这条决策树：

```mermaid
flowchart TB
  Q1{这组对象之间\n有"必须一起对"的规则吗?} -->|有| Q2{这条规则\n谁来守?}
  Q1 -->|没有| Sep[拆成不同聚合\n用ID互相引用]
  Q2 --> Root[守规则的那个\n就是聚合根]
  Root --> Inside[被它管的\n放进聚合内部]
```

套到订单上推演：

- "订单总金额 = 各菜品小计之和" —— 这条规则必须**时刻成立**（不变量）。
- 谁来守？只能是 `Order`：每次加菜、改数量，都由 Order 重算总价。
- 所以 `Order` 是聚合根，`OrderItem` 放它内部，外部不能直接改 OrderItem。

```python
# 聚合根守护不变量（仿 dddmanju 的 Storyboard.add_shot 写法）
class Order:                          # 聚合根
    def add_item(self, dish_id, price, qty):
        if self.status != OrderStatus.DRAFT:
            raise ValueError("已提交的订单不能再加菜")   # 不变量1
        self._items.append(OrderItem(dish_id, price, qty))
        self._recalc_total()          # 不变量2：总价始终等于明细之和

    def cancel(self):
        if self.status == OrderStatus.DELIVERED:
            raise ValueError("已送达的订单不能取消")     # 不变量3
        if self.status == OrderStatus.COOKING:
            self._apply_cancel_fee()   # 已备餐取消要收费（业务规则）
        self.status = OrderStatus.CANCELLED
```

而 `Menu`（菜单）和 `Order` 之间**没有"必须一起对"的强规则**，
所以它们是不同聚合：Order 里只存 `dish_id` 和**下单那一刻的价格快照**，
不持有 Menu 对象（菜单后来涨价，不该改变历史订单——这正是用快照的原因）。

### 11.6 第 6 步：分实体与值对象，问"有没有身份"

聚合内部的每个东西，挨个问一个问题：**它需要一个唯一 ID 吗？**

```mermaid
flowchart TB
  Q{这个东西\n需要被单独追踪/会变状态吗?} -->|需要,有身份| E[实体 Entity\n给它 id]
  Q -->|不需要,只看内容| V[值对象 Value Object\nfrozen 不可变]
```

套到点餐系统：

| 东西 | 判断 | 结论 |
| --- | --- | --- |
| Order | 要追踪状态变化、要查询 | 实体（聚合根） |
| OrderItem | 订单内要标识"哪一行" | 实体 |
| Money（金额+币种） | 只看数值，¥10 就是 ¥10 | 值对象（frozen） |
| Address（收货地址） | 只看内容，不需要 ID | 值对象 |
| DeliveryJob | 要追踪骑手位置、状态 | 实体（聚合根） |

```python
# 值对象：不可变，只看内容（仿 dddmanju 的 PlatformProfile）
@dataclass(frozen=True)
class Money:
    amount: int          # 用"分"做单位，避免浮点误差
    currency: str = "CNY"

@dataclass(frozen=True)
class Address:
    province: str
    city: str
    detail: str
```

> 经验：**拿不准就先做成值对象**。值对象不可变、好测试、没副作用，
> 是最安全的选择。只有当你发现"必须单独追踪它、它会独立变化"时，才升级成实体。

### 11.7 第 7 步：定义事件与接口，让上下文之间"对话"

最后一步，把"世界之间怎么说话"定下来。两个原则：

1. **跨上下文不直接调用对方的聚合，而是发事件。**
2. **跨上下文不共享数据库表，各管各的存储。**

点餐系统的关键一跳——支付成功后要触发配送：

```mermaid
flowchart LR
  subgraph TX[交易上下文]
    O[Order.pay 支付成功] --> EV[发出事件 OrderPaid]
  end
  EV --> Box[(Outbox 出箱)]
  Box --> W[后台投递]
  subgraph DL[配送上下文]
    H[监听 OrderPaid] --> NJ[创建 DeliveryJob]
  end
  W --> H
```

```python
# 交易上下文：只管发事件，不关心谁来配送（解耦）
class Order:
    def pay(self):
        self.status = OrderStatus.PAID
        self._raise_event(OrderPaid(order_id=self.id, address=self.address))

# 配送上下文：监听事件，自己创建配送任务（不反向依赖交易）
def on_order_paid(event: OrderPaid):
    job = DeliveryJob.create(order_id=event.order_id, to=event.address)
    delivery_repo.add(job)
```

这样交易和配送**彻底解耦**：哪天换配送商、加"无人机配送"，交易上下文一行不用改。
这正是 dddmanju 里"锁定 Artifact → 发 ArtifactLocked 事件 → 异步推进 Workflow"的同款套路。

### 11.8 自检清单：你的设计合格吗？

设计完，拿这张清单逐条打勾。这也是 code review 时该问的问题：

```text
战略层
  □ 我能用一段大白话讲清业务吗？（讲不清就别动手）
  □ 我分清核心域/支撑域/通用域了吗？精力投在核心域了吗？
  □ 同一个词在不同地方含义不同时，我切成不同上下文了吗？
  □ 通用域（支付/登录）我是不是没有过度设计？

战术层
  □ 每个聚合都有明确的"不变量"吗？说不出不变量的聚合是可疑的。
  □ 一次事务是不是只改一个聚合？
  □ 聚合之间是用 ID 引用，而不是持有对象吗？
  □ 拿不准的对象，我是不是先做成了值对象（frozen）？
  □ 领域层有没有 import 数据库/HTTP/SDK？（绝对不能有）

协作层
  □ 跨上下文是用事件，而不是直接调对方聚合吗？
  □ 外部系统（第三方API）是不是被防腐层 Adapter 挡在外面？
```

### 11.9 把七步法对回 dddmanju

你刚走完的七步，正是 dddmanju 当初的设计路径：

| 七步法 | dddmanju 的对应产物 |
| --- | --- |
| 讲故事 | "小说→分集→剧本→分镜→出图→视频→合成"那段业务描述 |
| 事件风暴 | `domain/events.py` 里的 WorkflowRunStarted / ArtifactLocked… |
| 划分子域 | 模型治理=核心域，项目管理=支撑域，存储/队列=通用域 |
| 切上下文 | project / story / storyboard / model_governance… 各子包 |
| 找聚合 | Project、Storyboard、WorkflowRun、Artifact… |
| 分实体/值对象 | Shot 是实体，PlatformProfile/CameraPlan 是值对象 |
| 定事件与接口 | 领域事件 + Outbox + ModelGateway Port |

> 最后一句话送给要设计自己领域的你：**DDD 的难点从来不是写代码，
> 而是"想清楚业务"。** 七步法里前四步（故事、风暴、子域、上下文）都不写一行代码，
> 但它们决定了系统的生死。把它们做扎实，剩下的聚合和实体自然水到渠成。

---

## 12. 老项目怎么渐进式迁移到 DDD（不推倒重来）

现实里，你接手的多半是一个已经跑了好几年的"大泥球"——几百个接口、上千张表、
业务规则散落各处。**这种情况绝不能推倒重写**（重写九死一生），而要"渐进式"改造。
下面是一条务实的路线。

### 12.1 心态：先止血，再做手术

```mermaid
flowchart LR
  A[大泥球老系统] --> B[第1阶段\n圈一块新功能用DDD]
  B --> C[第2阶段\n防腐层隔离老系统]
  C --> D[第3阶段\n核心域逐块迁移]
  D --> E[新老共存\n持续演进]
```

原则：**不追求一次性全改，只要求"新的不再烂、老的慢慢搬"。**

### 12.2 第一招：新功能用 DDD，老代码先别动

最安全的起点——**下一个新需求，单独开一个限界上下文用 DDD 写**，
老代码原样跑着。新旧之间用接口对接。

```text
老系统（照旧 CRUD）  <--- HTTP/数据库 --->  新模块（干净的 DDD 上下文）
```

好处：风险可控、立刻有产出、团队能在小范围练手 DDD，不影响线上。

### 12.3 第二招：用防腐层把老系统"挡在外面"

新写的 DDD 模块免不了要读老系统的数据。**千万别让老系统那套乱糟糟的字段
直接渗进你干净的领域层**——在中间建一个防腐层（回顾 10.4），
把老系统的数据翻译成你的领域语言。

```mermaid
flowchart LR
  subgraph New[新 DDD 上下文·干净]
    Dom[领域模型\n只认领域语言]
    Port[OldSystemPort\n我定义的接口]
  end
  subgraph ACL[防腐层 Adapter]
    Trans[翻译: 老表字段 → 领域对象]
  end
  Dom --> Port --> Trans --> Legacy[(老系统数据库/接口)]
```

这正是 dddmanju 用 `ModelGateway` + 各家 Adapter 隔离 6 家外部模型的同一招——
**老系统，本质上也是一个"外部的、你改不动的、协议很乱的供应商"。**

### 12.4 第三招：识别核心域，一块一块"绞杀"

迁移顺序不是随机的：**先迁最核心、最该用 DDD 守规则的子域**
（回顾 10.2），价值最高。这种"新功能在新系统、老功能逐步搬过来、
最终老系统被掏空下线"的模式，业界叫**绞杀者模式（Strangler Fig）**。

```mermaid
flowchart TB
  T0[老系统 100%流量] --> T1[订单模块迁到新DDD\n老系统其余照旧]
  T1 --> T2[配送模块再迁\n老系统继续缩小]
  T2 --> T3[老系统只剩边角\n最终下线]
```

像藤蔓一点点缠绕大树、最后取而代之——既不停业务，又稳步现代化。

### 12.5 迁移避坑清单

```text
□ 别一次性全量重写（成功率极低，业务停摆风险高）
□ 别让老系统字段直接进领域层（必须过防腐层翻译）
□ 别从最简单的 CRUD 模块开始迁（价值低，不如先啃核心域）
□ 每迁一块都要补领域测试（迁移最容易引入回归 bug）
□ 新老共存期要有明确的"数据谁是权威源"约定
```

---

## 13. 常见疑问 FAQ

这一节集中回答工程师初学 DDD 时最常冒出的问题。

**Q1：小项目也要上 DDD 吗？会不会太重？**

不一定。DDD 的成本主要在"想清楚业务"和"分层"。如果你的系统就是个
后台管理、纯增删改查、几乎没有业务规则，那么**贫血 + 简单分层就够了**，
硬套聚合反而啰嗦。DDD 真正发光的地方是**业务规则复杂、会长期演进**的系统
（像 dddmanju 这种多阶段、要审批、要复现、要治理模型的）。一句话：
**用规则复杂度决定，而不是用"潮不潮"决定。**

**Q2：DDD 必须配微服务吗？**

不必。这是最大的误解。**DDD 是建模方法，微服务是部署方式，两者正交。**
你完全可以在一个单体应用里用 DDD——每个限界上下文是一个 Python 包/模块即可
（dddmanju 就是单体里分包）。等某个上下文真的需要独立伸缩，再把它拆成服务也不迟。
**先用包边界划清上下文，是比一上来拆微服务更稳的选择。**

**Q3：聚合到底该多大？有没有量化标准？**

没有绝对标准，但有几个信号提示你"聚合太大了"：

```text
⚠️ 加载一个聚合要 JOIN 五六张表
⚠️ 一个聚合类超过几百行、字段几十个
⚠️ 多个用户经常同时改同一个聚合，频繁锁冲突
→ 这些都说明该拆了：用 ID 引用把它拆成几个小聚合
```

经验法则：**聚合尽量小，一次事务只改一个，能用 ID 引用就别包含对象。**

**Q4：值对象和实体老是分不清怎么办？**

记住一个问题就够：**"我需要单独追踪它、它会独立变化吗？"**

- 需要 → 实体（给 ID）。例：订单、镜头、用户。
- 不需要、只看内容 → 值对象（frozen）。例：金额、地址、坐标、规格。

拿不准时**默认做值对象**，因为它不可变、最安全。将来发现要追踪了再升级。

**Q5：领域层真的一点都不能 import 数据库吗？**

是的，这是底线。领域层（domain）只允许依赖 Python 标准库和自己。
数据库、HTTP、模型 SDK 一律通过**接口（Port）**调用，实现放 infrastructure。
好处在 dddmanju 里体现得淋漓尽致：**300 多个领域测试不需要数据库就能跑**，
快到一秒钟跑完。这就是"领域层零外部依赖"的回报。

**Q6：贫血模型一定是错的吗？**

不是"错"，是"在复杂业务里会失控"。通用域（如配置管理）用贫血 + Service 完全 OK。
但**核心域**一旦贫血，业务规则就会散落到各个 Service，越长越乱。
判断标准还是回到子域：**核心域用充血，通用域可贫血。**

**Q7：我怎么知道上下文边界划对了？**

一个实用信号：**如果你发现自己在两个上下文之间反复传一个超大对象、
或者改 A 上下文老是要动 B 上下文，那边界多半划错了。** 划得好的边界，
应该是"改一个上下文，其它上下文基本无感"。边界处只通过事件或少量接口往来。

> FAQ 收尾：DDD 不是教条，是一套帮你**对抗复杂度**的工具箱。
> 简单的地方就简单做，复杂的地方才上重武器。判断力，比记住名词更重要。

---

## 附录：术语中英文对照速查

| 中文 | 英文 | dddmanju 里的例子 |
| --- | --- | --- |
| 限界上下文 | Bounded Context | 模型治理上下文、分镜上下文 |
| 聚合 / 聚合根 | Aggregate / Aggregate Root | Project、WorkflowRun、Storyboard |
| 实体 | Entity | Episode、Shot、StageRun |
| 值对象 | Value Object | PlatformProfile、CameraPlan、QualityGate |
| 领域服务 | Domain Service | ContinuityChecker |
| 仓储 | Repository | ProjectRepository |
| 工作单元 | Unit of Work | SQLAlchemyUnitOfWork |
| 领域事件 | Domain Event | StageRunCompleted |
| 不变量 | Invariant | 已锁定 Artifact 不可覆盖 |
| 防腐层 / 端口适配器 | Port & Adapter | ModelGateway + BailianAdapter |
| 充血模型 | Rich Domain Model | ModelCallPoint |
| 贫血模型 | Anemic Domain Model | 传统的纯 getter/setter |
| 战略设计 | Strategic Design | 子域划分、上下文映射 |
| 战术设计 | Tactical Design | 聚合、实体、值对象建模 |
| 子域 | Subdomain | 核心域(模型治理)/支撑域/通用域 |
| 上下文映射 | Context Map | 上下文之间的协作关系 |
| 最终一致性 | Eventual Consistency | Outbox 异步推进跨聚合 |
| CQRS | Command Query Responsibility Segregation | 写走聚合、读走投影 |
| 规约模式 | Specification | ModelSelectionPolicy 绑定规则 |
| 事件风暴 | Event Storming | 用便利贴推导聚合与事件 |


