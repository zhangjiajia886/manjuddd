# 14dddmanju · DDD 全领域架构图 & 小说→视频全流程

> 本文基于 `src/manju` 实际代码绘制（Mermaid 图，GitHub/支持 Mermaid 的查看器可直接渲染）。
> 涵盖：DDD 分层与限界上下文、领域聚合关系、从「小说上传」到「视频成片」的全流程，
> 以及**每个环节使用的模型、提示词（系统提示词 / 输出契约）与调用点**。

---

## 一、DDD 分层架构

项目严格遵循四层 DDD（依赖方向自外向内，`domain` 不依赖任何外层）：

```mermaid
flowchart TB
    subgraph IF["interfaces 接口层"]
        API["api/ · FastAPI 路由<br/>novels / projects / runs / compose / knowledge"]
        SCH["schemas/ · Pydantic 出入参契约"]
    end

    subgraph APP["application 应用层（用例编排）"]
        WF["workflow_engine / workflow_run_factory<br/>workflow_start_service"]
        TXT["text_planning · 文本策划链路<br/>intent/structure/episode_script/storyboard"]
        CHAR["character_planning · 角色一致性链路"]
        SHOT["shot_prompt_planning / shot_image_service<br/>candidate_image_service"]
        COMP["composition/ · 音频与合成链路"]
        NOVEL["novel/ · 上传/分析/分集/知识库"]
        GOV["model_governance/ · 模型治理与调用服务"]
        AGENT["agent_orchestration / knowledge/ · 智能体(Agent) 与检索增强(RAG)"]
    end

    subgraph DOM["domain 领域层（聚合 + 不变量）"]
        D1["novel / novel_analysis"]
        D2["project / story / storyboard"]
        D3["character / shot_prompt / candidate"]
        D4["composition / artifact / workflow"]
        D5["model_governance/ · callpoint/binding/invocation"]
        D6["knowledge / image_knowledge / video_knowledge"]
    end

    subgraph INFRA["infrastructure 基础设施层（适配器/持久化）"]
        LLM["LLM 网关<br/>bailian / aipro"]
        IMG["图像网关<br/>jimeng / comfyui"]
        VID["视频网关<br/>ark(Seedance)"]
        AUD["语音网关<br/>fish / southgrid"]
        VEC["向量库<br/>vector_index_adapter(Milvus)"]
        DB["持久化<br/>SQLAlchemy / ORM / SQLite/MySQL"]
    end

    IF --> APP --> DOM
    APP -.端口注入.-> INFRA
    INFRA -.实现端口.-> APP
```

依赖规则要点：

- **领域层零外部依赖**：`domain/` 只定义聚合、值对象与不变量（如 `Storyboard.ensure_within_duration`、`Character.lock_visual_identity`）。
- **应用层只依赖端口(Port)**：所有模型调用经 `application/model_governance/gateways.py` 的 `ModelGateway` 抽象，不感知具体供应商。
- **基础设施层实现端口**：`infrastructure/` 的各适配器把百炼/即梦/ARK/Fish 等接入统一网关接口，由 `bootstrap` 装配注入。

---

## 二、限界上下文

按业务能力划分为五个限界上下文，每个上下文内聚一组聚合，彼此通过明确的协作关系交互（连线上的中文标注即上下文间传递的内容）：

```mermaid
flowchart LR
    subgraph NC["小说上下文 Novel（选材与素材）"]
        N1["Novel 小说聚合<br/>章节切分/合并"]
        N2["NovelAnalysis 小说分析<br/>9 维度专业分析"]
        N3["NovelKnowledge 原著知识库<br/>语义索引/检索"]
    end

    subgraph PC["项目/剧作上下文（剧本与分镜）"]
        P1["Project 项目 + EpisodeSuggestion 分集建议"]
        P2["CreativeIntent 创作意图 → DramaticStructure 戏剧结构<br/>→ EpisodeScript 单集剧本"]
        P3["Storyboard 分镜 + Shot 镜头"]
    end

    subgraph VC["视觉上下文（角色与出图）"]
        V1["Character 角色<br/>Profile 档案/VisualBible 视觉圣经/参考图"]
        V2["ShotPrompt 镜头提示词<br/>角色一致性装配"]
        V3["CandidateSet 候选图集<br/>多候选+评分+选择"]
    end

    subgraph MC["合成上下文（成片产出）"]
        M1["AudioPlan 音频规划(配音/配乐/字幕)"]
        M2["ComposeJob 合成任务 → FinalVideo 成片"]
    end

    subgraph GC["治理上下文（贯穿全局）"]
        G1["ModelCallPoint 调用点 / ModelBinding 绑定"]
        G2["ModelInvocation 调用留痕"]
        G3["WorkflowRun 工作流状态机 + 审批门(ApprovalGate)"]
    end

    NC -->|分析建议/取材范围| PC
    NC -->|原著语义校验| VC
    PC -->|镜头(Shot)| VC
    VC -->|锁定图像| MC
    GC -.治理/留痕.-> NC
    GC -.治理/留痕.-> PC
    GC -.治理/留痕.-> VC
    GC -.治理/留痕.-> MC
```

上下文协作要点：

- **小说上下文**：负责小说素材的录入、专业分析与原著知识库，是整条流水线的源头。分析结论与取材章节范围向下游「项目/剧作上下文」输出，原著语义则供「视觉上下文」做忠实度校验。
- **项目/剧作上下文**：把分析建议落成具体项目，沿「创作意图 → 戏剧结构 → 单集剧本 → 分镜」逐级细化，最终向「视觉上下文」交付镜头（Shot）。
- **视觉上下文**：先固化角色视觉身份，再为每个镜头装配一致性提示词、多候选出图选优，把锁定图像交给「合成上下文」。
- **合成上下文**：规划并产出配音/配乐/字幕，串联合成为最终成片。
- **治理上下文**：横切其余四个上下文，统一管控每次模型调用的绑定与留痕，并以工作流状态机驱动审批门。

---

## 三、领域聚合关系

下图各「聚合根」均为领域层核心实体，字段保留代码名以便对照源码，括号内为中文释义：

```mermaid
classDiagram
    class Novel {
        +title 书名, author 作者
        +chapters[] 章节列表
        +chapter_count 章节数, word_count 字数
        +merge_chapter() 合并章节
    }
    class NovelAnalysis {
        +dimensions[9] 九维度分析结果
        +status 分析状态
    }
    class Project {
        +novel_id? 关联源小说(可选)
        +episodes[] 剧集列表
    }
    class EpisodeScript {
        +beats[] 剧情节拍
        +create(intent, structure) 由创作意图+戏剧结构生成
    }
    class Storyboard {
        +scenes[] 场景, shots[] 镜头
        +ensure_within_duration() 校验单集时长上限
    }
    class Shot {
        +image_prompt 出图提示词
        +image_artifact_id 关联图像产物
        +locked 是否锁定
        +attach_image() 绑定选定图像
    }
    class Character {
        +profile 角色档案, visual_bible 视觉圣经
        +reference_assets[] 参考图资产
        +lock_visual_identity() 锁定视觉身份
    }
    class ShotPrompt {
        +render_keywords() 渲染角色一致性关键词
        +has_reference 是否带参考图
    }
    class CandidateSet {
        +candidates[] 候选图集合
        +select() 导演选定+淘汰其余
    }
    class ComposeJob {
        +intermediate_artifact_ids[] 中间产物(失败可重试)
        +final_video 成片
    }
    class Artifact {
        +type 产物类型(图像/音频/视频/字幕)
        +lock() 锁定, score() 评分
    }
    class WorkflowRun {
        +stages[] 阶段列表
        +advance/approve/reject 推进/审批/驳回
    }

    Novel --> NovelAnalysis : 产出分析报告
    Novel --> Project : 关联改编
    Project --> EpisodeScript : 拆分剧集
    EpisodeScript --> Storyboard : 生成分镜
    Storyboard --> Shot : 包含镜头
    Character --> ShotPrompt : 注入角色一致性
    Shot --> ShotPrompt : 装配提示词
    ShotPrompt --> CandidateSet : 多候选出图
    CandidateSet --> Artifact : 候选图产物
    Shot --> Artifact : 绑定选定图像
    Storyboard --> ComposeJob : 提交合成任务
    ComposeJob --> Artifact : 产出成片
    WorkflowRun ..> EpisodeScript : 驱动各阶段(Stage)
```

聚合关系要点（自上而下的创作主线）：

- **小说 → 分析 → 项目**：`Novel` 上传切章后产出 `NovelAnalysis`（九维度），制片方据此创建 `Project` 并关联源小说。
- **项目 → 剧本 → 分镜**：`Project` 拆出每集 `EpisodeScript`（由创作意图 + 戏剧结构生成），再生成 `Storyboard`，分镜内含若干 `Shot`（镜头）。
- **角色一致性贯穿出图**：`Character` 锁定视觉身份后，把角色锚点注入 `ShotPrompt`，每个 `Shot` 据此装配提示词，经 `CandidateSet` 多候选出图、评分、导演选定，绑定为 `Artifact`（图像产物）。
- **分镜 → 合成 → 成片**：`Storyboard` 提交 `ComposeJob`，串联配音/字幕/配乐/口型后产出最终 `Artifact`（成片视频），失败可基于中间产物重试。
- **工作流驱动全程**：`WorkflowRun` 以状态机方式驱动各阶段（Stage），并在分镜、角色参考图、合成等关键节点设置人工审批门。

---

## 四、从小说上传到视频生成的全流程

```mermaid
flowchart TD
    A["① 上传小说<br/>POST /novels<br/>自动按「第N章」切分"] --> B["② 专业分析<br/>9 维度 LLM 分析"]
    A --> C["③ 知识库索引<br/>文本向量化入 Milvus"]
    B --> D["④ 创建项目<br/>可关联源小说"]
    C -.原著语义校验.-> H
    D --> E["⑤ 分集生成<br/>确定性切章 + LLM 写标题/钩子"]
    E --> F["⑥ 工作流: 文本策划<br/>intent→structure→episode_script"]
    F --> G["⑦ storyboard 分镜<br/>(人工审批门)"]
    G --> V["⑧ 角色一致性<br/>profile→visual_bible→reference_image(审批)"]
    V --> H["⑨ shot_prompt<br/>装配角色一致性提示词"]
    H --> I["⑩ 单镜头出图<br/>多候选+自动评分+导演选择(锁定)"]
    I --> J["⑪ 视频生成<br/>ARK Seedance(图生视频)"]
    J --> K["⑫ 合成链路<br/>tts→bgm→subtitle→lipsync→compose(终审)"]
    K --> L["⑬ FinalVideo 成片<br/>可版本化"]
```

全程每一次模型调用都经 `ModelInvocationService` 通过 `ModelCallPoint`/`ModelBinding` 落 `ModelInvocation` 留痕（即便是测试用的 Fake 网关），保证可追溯与可治理。

全流程各步骤说明：

- **①上传小说**：纯文本入库，自动按「第N章」正则切分章节。
- **②专业分析 / ③知识库索引**：两条可并行的预处理支路。分析产出九维度报告；索引把全文向量化入 Milvus，供后续出图阶段做原著语义校验。
- **④创建项目 → ⑤分集生成**：据分析建议创建项目，确定性切章后由大模型为每集写标题与钩子。
- **⑥文本策划 → ⑦分镜**：工作流依次跑创作意图、戏剧结构、单集剧本，再生成分镜；分镜设人工审批门。
- **⑧角色一致性 → ⑨镜头提示词**：先固化角色档案/视觉圣经/参考图（参考图需审批），再为每镜装配一致性提示词。
- **⑩出图 → ⑪视频 → ⑫合成 → ⑬成片**：多候选出图选优后，经图生视频、音视频合成（终审），产出可版本化的最终成片。

### 4.1 从前端页面看「小说 → 漫剧视频」全过程

下图按前端实际页面（路由）串起用户操作旅程，标注每一步落在哪个页面、点哪个按钮、调用哪类后端能力（页面源码见 `web/src/pages/`，路由见 `web/src/app/router.tsx`）：

```mermaid
flowchart TD
    subgraph S1["小说工坊（小说上下文）"]
        A["小说库 NovelsPage<br/>/novels<br/>「上传小说」填标题/作者/正文+切章策略"]
        B["小说详情 NovelDetailPage<br/>/novels/:novelId<br/>章节查看/重命名/合并 · 发起分析/入库"]
        C["分析报告 NovelAnalysisPage<br/>/novels/:novelId/analysis<br/>9 维度分析 · 选供应商/模型 · 「据此创建项目」"]
        D["知识库 NovelKnowledgePage<br/>/novels/:novelId/knowledge<br/>分块索引 · 语义检索测试台"]
    end

    subgraph S2["项目工坊（项目/剧作上下文）"]
        E["项目台 ProjectsPage<br/>/projects<br/>「新建项目」可关联源小说"]
        F["项目详情 ProjectDetailPage<br/>/projects/:projectId<br/>导入章节 · 分集生成 · 选工作流模板 · 「启动运行」"]
    end

    subgraph S3["导演台与首映厅（视觉+合成上下文）"]
        G["导演台 RunPage<br/>/runs/:runId<br/>推进/暂停/审批各 Stage · SSE 实时事件流"]
        H["合成工作室 ComposePage<br/>/runs/:runId/compose<br/>填集/分镜/镜头/台词 · 「触发合成」· 成片链接"]
    end

    A -->|上传成功| B
    B -->|发起专业分析| C
    B -->|加入知识库| D
    C -->|据分析创建项目| E
    E -->|进入项目| F
    D -.原著语义校验.-> G
    F -->|分集+选模板后启动| G
    G -->|文本/角色/出图/视频各 Stage 审批通过| H
    H -->|合成终审通过| FV["最终成片 FinalVideo<br/>可下载/版本化"]
```

页面操作旅程要点：

- **小说库 `/novels`**：入口页。点「上传小说」录入标题、作者、正文，选择切章策略；上传后进入小说详情。
- **小说详情 `/novels/:novelId`**：管理章节（查看/重命名/合并），并从这里发起两条预处理支路——「专业分析」与「加入知识库」。
- **分析报告 `/novels/:novelId/analysis`**：查看九维度分析，可选供应商/模型重跑指定维度，并直接「据此创建项目」跳到项目工坊。
- **知识库 `/novels/:novelId/knowledge`**：把原著分块向量化入库，并提供语义检索测试台；其语义能力在出图阶段供原著忠实度校验。
- **项目台 `/projects`**：点「新建项目」，可关联源小说；创建后进入项目详情。
- **项目详情 `/projects/:projectId`**：导入章节、手动或据分析建议生成分集、选择工作流模板，点「启动运行」为某集开启工作流，跳到导演台。
- **导演台 `/runs/:runId`**：核心控制台，按 Stage 推进文本策划→分镜→角色一致性→出图→视频，支持暂停/恢复/审批/驳回，并用 SSE 实时显示进度事件。
- **合成工作室 `/runs/:runId/compose`**：填入集/分镜/镜头/角色/台词触发最终合成，通过终审后展示成片链接，得到可版本化的 `FinalVideo`。

---

## 五、各环节模型 × 提示词 × 调用点 明细

下表为**代码中确证**的映射（模型名取自 `bootstrap/settings.py` 默认值与各适配器）：

| 阶段 | 调用点 call_point | 模态 | 供应商 / 默认模型 | 适配器 |
| --- | --- | --- | --- | --- |
| 小说分析 | `novel_analysis` | 文本 | 百炼 `qwen-plus` / aipro | `BailianLLMGateway` / `AiproLLMGateway` |
| 分集生成 | `episode_plan` | 文本 | 百炼 `qwen-plus` / aipro | 同上 |
| 知识库向量化 | （向量化） | 文本向量 | 百炼 `text-embedding-v3` | `BailianTextEmbedder` |
| intent/structure/episode_script | `intent`/`structure`/`episode_script` | 文本 | 治理绑定模型 | LLM 网关 |
| storyboard | `storyboard` | 文本 | 治理绑定模型 | LLM 网关（**人工审批**）|
| 角色参考图 | `reference_image` | 图像 | 即梦 `jimeng_high_aes_general_v21_L` / ComfyUI | `JimengImageGateway` / `ComfyUIImageGateway`（**审批后锁定**）|
| 镜头出图 | `shot`/`shot_candidate` | 图像 | 即梦 / 百炼 `wanx2.1-t2i-turbo` / ComfyUI | 图像网关 |
| 视频生成 | （视频） | 视频 | ARK 豆包 `Seedance` | `ArkVideoGateway`（异步轮询）|
| 配音 TTS | `tts` | 音频 | Fish Audio / 南网 TTS | `FishAudioGateway`（当前合成链路用 `FakeMediaGateway` 打通）|
| 合成 | `compose` | 视频 | ffmpeg 类合成 | `FakeMediaGateway`（**终审**）|

### 5.1 小说分析（`llm_analyzer.py`）

**系统提示词：**

> 你是资深短剧/漫剧改编策划兼市场分析专家，服务于竖屏漫剧（漫画分镜短剧）的选材、改编与商业化。你的判断需贴合真实市场：爽点密度、钩子节奏、付费卡点、平台适配与合规风险。请严格依据提供的小说内容作答，不要编造原文没有的设定。

**9 个维度的输出契约（每维度强制 JSON 骨架）：**

| 维度 | 任务描述 | 关键输出字段 |
| --- | --- | --- |
| 题材定位 | 主类型/子类型、标签、受众 | `primary_genre/sub_genres/tags/audience` |
| 市场卖点 | 爽点密度、情绪曲线、对标爆款 | `hook_density/emotion_curve/selling_points/benchmark_hits` |
| 人物谱 | 主配角、人设、关系、弧线 | `characters[]/relationship_notes` |
| 世界观 | 时代/空间/金手指/名词表 | `era/space/golden_finger/glossary` |
| 剧情结构 | 主线/支线/分幕/高潮/悬念 | `main_line/sub_lines/acts/climax_points` |
| 改编分集建议 | 集数、取材章节范围、钩子 | `suggested_episode_count/episodes[]` |
| 视觉风格 | 画风/色调/镜头基调/关键场景 | `art_style/color_tone/camera_mood/key_scenes` |
| 改编风险 | 节奏/合规/删改 | `pacing_risks/compliance_risks/cut_suggestions` |
| 商业化 | 平台适配/完播/付费点 | `platform_fit/completion_estimate/paywall_suggestions` |

User 提示词模板（`_build_prompt`）：

```
{该维度任务描述}

【小说信息与节选】
{书名/作者/总章节数/总字数 + 等距抽样章节节选(≤8000 字)}

【输出要求】只输出一个 JSON 对象，不要包含任何解释或 Markdown 代码块标记，
字段需与以下骨架一致（值替换为你的分析）：
{该维度 JSON 骨架}
```

参数：`temperature=0.4`，网关超时放宽至 `180s`（长 JSON 维度耗时高）。

### 5.2 分集生成（`episode_plan_generator.py`）

与分析⑥维度的区别：**集数是项目级商业硬约束**。代码先确定性把全书章节切成 N 段（`_split_chapter_ranges`，覆盖全书、不重叠），LLM 只负责为每段写标题与钩子。

**系统提示词：**

> 你是资深短剧/漫剧改编策划，服务于竖屏漫剧（漫画分镜短剧）的剧本改编。你需要把一部长篇小说按制片方指定的集数改编成连续剧集，为每一集创作吸引人的标题与「集尾钩子」（结尾留悬念、制造强期待）。请严格依据提供的章节内容创作，不要编造原文没有的人物或情节。

输出契约：JSON 数组 `[{"episode_number":1,"title":"...","hook":"..."}]`；`batch_size=15` 分批避免截断，`temperature=0.7`。

### 5.3 文本策划链路（`text_planning.py`）

四个执行器经 `PlanningContext.call()` 调 LLM，产出领域对象：

```mermaid
sequenceDiagram
    participant WF as WorkflowEngine 工作流引擎
    participant EX as PlanningExecutor 策划执行器
    participant INV as ModelInvocationService 模型调用服务
    participant GW as ModelGateway 模型网关(LLM)
    WF->>EX: execute(stage_run, input) 驱动阶段执行
    EX->>INV: call(call_point, binding, payload) 经治理调用
    INV->>GW: invoke(GatewayRequest) 实际请求模型
    GW-->>INV: 返回输出结果 + 耗时
    INV-->>EX: ModelInvocation（成功并留痕）
    EX-->>WF: StageResult（领域对象快照）
```

- `IntentPlanningExecutor` → `CreativeIntent`（payload `task=intent`）
- `StructurePlanningExecutor` → `DramaticStructure`（三幕节拍：开场钩子/冲突升级/反转收尾）
- `EpisodeScriptPlanningExecutor` → `EpisodeScript`（依赖上游 intent + structure）
- `StoryboardPlanningExecutor` → `Storyboard`，**`requires_approval=True`**，并校验 `ensure_within_duration(75s)`

### 5.4 角色一致性链路（`character_planning.py`）

- `character_profile`：写 `CharacterProfile`（性格/外貌/年龄/背景）
- `visual_bible`：写 `CharacterVisualBible`（face_anchor/hair/body_type/visual_keywords 视觉锚点）
- `reference_image`：经图像网关产参考图 Artifact，**`requires_approval=True`**，审批后 `lock_visual_identity()` 固化为不可覆盖

### 5.5 镜头提示词与出图（`shot_prompt_planning.py` / `shot_image_service.py` / `candidate_image_service.py`）

```mermaid
flowchart LR
    SP["ShotPromptBuilder 提示词构建器<br/>校验主角视觉圣经+参考图归属"] --> KW["render_keywords() 渲染<br/>角色一致性关键词"]
    KW --> GEN["CandidateImageService 候选出图服务<br/>generate_candidates(count=3) 生成多候选"]
    GEN --> SCORE["AutoQualityScorer 自动质量评分<br/>逐候选打分"]
    SCORE --> SEL["导演 select() 选定<br/>绑定 + 锁定 Artifact + 淘汰其余"]
    SEL --> LOCK["Shot.attach_image() 绑定图像<br/>Artifact.lock() 锁定产物"]
```

- 强制角色一致性准入：主角必须已有视觉圣经，参考图须归属该角色，否则返回失败 `StageResult`，绝不绕过不变量。
- 已锁定 Shot 跳过普通生成/重跑，保护既有成果；支持单 Shot 局部重跑。

### 5.6 视频生成（`ark_adapter.py`）

ARK 豆包 `Seedance` 异步任务：`POST /contents/generations/tasks` 提交 → 轮询 `GET .../tasks/{id}` 直至 `succeeded`。payload 支持 `prompt` 或 `content`（多模态数组），可带 `first_frame_image` 首帧图（图生视频）。

### 5.7 合成链路（`composition/`）

```mermaid
flowchart LR
    PLAN["AudioPlanningService 音频规划服务<br/>配音/配乐/字幕任务规划"] --> T["tts 配音<br/>台词转语音"]
    T --> B["bgm 配乐<br/>背景音乐"]
    B --> S["subtitle 字幕<br/>按台词时间轴"]
    S --> LS["lipsync 口型<br/>配音与画面对齐"]
    LS --> CMP["compose 合成<br/>requires_approval=True 终审"]
    CMP --> FV["FinalVideo 成片<br/>失败保留中间 Artifact 可重试"]
```

合成失败时 `ComposeJob` 转 `failed` 并保留 `intermediate_artifact_ids`，可基于既有中间资产重试。当前媒体阶段用 `FakeMediaGateway` 打通确定性 URI，真实 TTS/字幕/BGM/口型/ffmpeg 由 infrastructure 按网关注入。

---

## 六、模型治理（贯穿全局）

```mermaid
flowchart TB
    CP["ModelCallPoint<br/>声明调用点要求<br/>modality/结构化输出/参考图/异步"]
    CAP["ModelCapability<br/>模型能力快照"]
    PV["ModelProvider<br/>启用/健康状态"]
    BD["ModelBinding<br/>validate_capability() 校验后绑定"]
    WB["WorkflowModelBinding<br/>WorkflowRun 创建时固化绑定快照"]
    INV["ModelInvocation<br/>每次调用留痕"]

    CP --> BD
    CAP --> BD
    PV --> BD
    BD --> WB
    BD --> INV
```

核心不变量（`callpoint.py`）：

- 供应商必须 `is_enabled` 且 `health.is_usable`，否则绑定报错。
- `requires_reference_image` / `requires_structured_output` / `is_async_media` 与模型 `ModelCapability` 必须匹配。
- 默认绑定要求供应商 `is_available`。
- 工作流启动时把绑定固化为 `WorkflowModelBinding` 快照，保证一次运行内模型不漂移。

---

## 七、供应商凭证与配置（`bootstrap/settings.py`）

| 供应商 | 关键配置项 | 默认模型 | 用途 |
| --- | --- | --- | --- |
| 阿里云百炼 | `bailian_api_key` | `qwen-plus` / `wanx2.1-t2i-turbo` / `text-embedding-v3` | 文本分析、文生图、向量化 |
| Aipro 聚合 | `aipro_api_key` / `aipro_default_model` | （配置项指定，含 Claude/GPT/Gemini）| 文本分析备选 |
| 即梦 Jimeng | `jimeng_ak` / `jimeng_sk` | `jimeng_high_aes_general_v21_L` | 角色/镜头图像（V4 签名异步）|
| ComfyUI | `comfyui_url` | 本地 workflow 工作流图 | 本地图像生成 |
| ARK 豆包 | `ark_api_key` / `ark_video_model` | Seedance | 视频生成 |
| Fish Audio | `fish_api_key` / `fish_default_voice` | — | TTS 配音 |
| 南网 TTS | `southgrid_tts_*` | — | 备选 TTS |
| Milvus | `milvus_address` / `milvus_token` | — | 知识库向量检索 |

> 安全约束（全适配器一致）：**API Key 仅从 Settings 读取，绝不硬编码，不写入返回快照，错误信息脱敏。** 未配置凭证的供应商不出现在 `LLMProviderFactory.list_providers()` 候选中。
