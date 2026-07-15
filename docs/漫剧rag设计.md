# 漫剧 RAG 知识库设计

## 1. 设计目标

你已经有大量真实漫剧生产经验，包括图片、PDF、Word、成片案例、分镜稿、Prompt、导演修改意见、失败案例和复盘记录。这些经验不应该只停留在个人文件夹里，而应该沉淀成系统可检索、可引用、可复用的生产知识库。

RAG 的目标不是替代 DDD，而是给 DDD 中的 Agent、Workflow、PromptTemplate、QualityReview 提供专业经验依据。

一句话目标：

```text
把个人漫剧生产经验，转化为可检索、可追溯、可注入 Workflow 的领域知识资产。
```

## 2. RAG 在 DDD 里的定位

RAG 不直接生成最终产物，也不直接修改领域对象。它是一个新的“知识上下文”，为其他上下文提供参考。

建议新增限界上下文：

```text
Knowledge Context
```

它服务于：

- Story Planning Context：参考爆款结构、节奏、题材经验。
- Character Context：参考角色设定、服装、画风、表情经验。
- Storyboard Context：参考镜头语言、分镜案例、构图经验。
- Media Context：参考出图参数、失败案例、质量评分规则。
- Workflow Context：在固定阶段中检索知识，而不是让 Agent 自由搜索。
- Model Governance：沉淀模型、Prompt、参数、质量表现。

## 3. 为什么不能只做普通文件搜索

普通文件搜索只能找到“文件”，但漫剧生产需要找到“可用经验”。

比如你真正想问的是：

- 都市复仇短剧开头 5 秒怎么设计钩子？
- 女主哭戏怎么写 Prompt 更稳定？
- 双人对话镜头怎么避免跳轴？
- 哪些构图容易让图生视频崩？
- 哪些手部动作最容易失败？
- 某个模型适合国漫女主还是现代写实？

这些问题不是简单文件名匹配能解决的，需要把文档、图片、分镜、案例拆成结构化知识单元。

## 4. 知识库核心领域对象

| 对象 | 类型 | 说明 |
| --- | --- | --- |
| KnowledgeSource | 聚合根 | 原始知识来源，如 PDF、Word、图片、视频、网页、手写笔记 |
| KnowledgeChunk | 实体 | 从来源中切分出的知识片段 |
| KnowledgeAsset | 实体 | 可复用的图片、分镜图、参考视频、Prompt 片段等资产 |
| KnowledgeTag | 值对象 | 题材、场景、镜头、情绪、质量问题等标签 |
| KnowledgeEmbedding | 值对象 | 向量表示，用于语义检索 |
| KnowledgeCitation | 值对象 | 引用来源、页码、时间码、截图坐标等 |
| KnowledgeUsage | 实体 | 某次 Workflow/Agent 使用知识的记录 |
| KnowledgeReview | 实体 | 人工确认知识是否有效、是否可用于生产 |
| CaseStudy | 聚合根 | 一个完整作品或生产案例的结构化复盘 |

## 5. 原始资料类型

| 类型 | 例子 | 处理方式 |
| --- | --- | --- |
| PDF | 教程、复盘、合同、分镜说明 | 提取文本、页码、图片 |
| Word | 策划案、Prompt 笔记、导演说明 | 提取段落、标题、表格 |
| 图片 | 角色图、构图参考、失败截图 | OCR、视觉标签、图像 embedding |
| 视频 | 成片、参考片段、失败片段 | 抽帧、转写字幕、时间码索引 |
| 音频 | 配音样例、情绪参考 | 转写、情绪标签 |
| Markdown/TXT | 笔记、Prompt、复盘 | 按标题和语义切块 |
| 表格 | 质量评分表、模型参数表 | 结构化解析 |

## 6. 知识入库流程

```mermaid
flowchart TB
  Upload[上传资料]
  Source[创建 KnowledgeSource]
  Parse[解析文本 / 图片 / 表格 / 时间码]
  Normalize[统一清洗与格式化]
  Chunk[语义切块 KnowledgeChunk]
  Tag[自动标签与人工标签]
  Embed[生成文本 / 图像 Embedding]
  Review[人工审核 KnowledgeReview]
  Index[写入向量索引与关键词索引]
  Ready[可被 Workflow 检索]

  Upload --> Source --> Parse --> Normalize --> Chunk --> Tag --> Embed --> Review --> Index --> Ready
```

## 7. 切块策略

知识切块不能只按固定字数切。漫剧知识要按“生产语义”切。

| 内容 | 切块方式 |
| --- | --- |
| 剧本经验 | 按段落、节拍、冲突、反转点切 |
| 分镜经验 | 按 Scene、Shot、镜头目的切 |
| Prompt 笔记 | 按用途、模型、参数、效果切 |
| 图片案例 | 按角色、构图、风格、质量问题切 |
| PDF 教程 | 按章节、表格、图注、案例切 |
| 视频案例 | 按镜头、时间码、情绪段落切 |
| 失败复盘 | 按问题类型、原因、修复方式切 |

## 8. 标签体系

### 8.1 创作标签

- 题材：都市、玄幻、复仇、甜宠、悬疑、校园、古风。
- 情绪：爽感、压迫、暧昧、反转、悲伤、愤怒、恐惧。
- 剧情功能：开场钩子、冲突升级、反转、高潮、收尾。
- 角色功能：女主、男主、反派、闺蜜、师尊、霸总。

### 8.2 导演标签

- 景别：远景、中景、近景、特写。
- 机位：平视、仰拍、俯拍、过肩、主观视角。
- 镜头运动：推进、拉远、摇镜、跟拍、静止。
- 构图：中心构图、三分法、前景遮挡、对称构图。
- 节奏：快切、停顿、慢推、情绪保持。

### 8.3 生产标签

- 阶段：intent、structure、storyboard、shot_prompt、image_generate、video_generate、compose。
- 模型：LLM、图片模型、视频模型、TTS、合成工具。
- 质量问题：变脸、手崩、文字乱码、跳轴、动作断裂、风格漂移。
- 修复方式：换 Prompt、换 seed、加参考图、改景别、减少动作、锁定角色。

## 9. 检索模式

RAG 应支持多种检索，而不是只有向量检索。

| 检索方式 | 用途 |
| --- | --- |
| 关键词检索 | 精确找模型名、Prompt、项目名 |
| 向量检索 | 找语义相近经验 |
| 标签过滤 | 限定题材、阶段、质量问题 |
| 多模态检索 | 用图片找相似构图、角色、风格 |
| 案例检索 | 找完整作品复盘 |
| 时间码检索 | 找视频中的具体片段 |
| 混合检索 | 关键词 + 向量 + 标签综合排序 |

## 10. RAG 如何注入 Workflow 与 HermesAgent

RAG 不能让 Agent 随便搜。必须由 StageDefinition 固定检索策略。

`HermesAgent` 可以在自然语言入口处判断“这次请求是否需要知识支持”，但它不能绕过 `KnowledgePolicy` 自由搜索。它只能根据用户意图、目标 Workflow / Stage 和当前领域对象，生成受控的知识检索需求，再把检索结果放入 `AgentContextPackage.knowledge_context`。

推荐链路：

```mermaid
flowchart TB
  User[用户自然语言] --> Hermes[HermesAgent]
  Hermes --> Intent[识别意图]
  Intent --> Stage[匹配 Workflow / Stage]
  Stage --> Need{是否需要知识?}
  Need -->|否| Skip[不检索]
  Need -->|是| Policy[读取 KnowledgePolicy]
  Policy --> Query[生成受控查询]
  Query --> Retriever[KnowledgeRetriever]
  Retriever --> Citation[KnowledgeCitation]
  Citation --> Package[AgentContextPackage.knowledge_context]
  Package --> Agent[绑定的领域 Agent]
  Agent --> Usage[KnowledgeUsage]
```

示例：

```yaml
stage_name: storyboard
knowledge_policy:
  enabled: true
  query_templates:
    - "{genre} {emotion} 开场钩子 分镜 节奏"
    - "{scene_type} {characters} 对话镜头 构图"
  filters:
    stage: storyboard
    asset_type: case_study
    approved_only: true
  top_k: 5
  citation_required: true
```

含义：

- 只有 storyboard 阶段能按这个策略检索。
- 只能检索已审核知识。
- 最多取 5 条。
- Agent 输出必须带引用。

## 11. KnowledgePolicy

KnowledgePolicy 用来固定每个 Stage 如何使用知识库。

| 字段 | 说明 |
| --- | --- |
| policy_id | 策略 ID |
| stage_name | 绑定阶段 |
| enabled | 是否启用 |
| query_templates | 查询模板 |
| filters | 标签、类型、项目、权限过滤 |
| top_k | 返回数量 |
| rerank_strategy | 重排策略 |
| citation_required | 是否必须引用来源 |
| allowed_source_types | 允许来源类型 |
| approved_only | 是否只用审核通过知识 |
| max_context_tokens | 最大注入上下文长度 |
| hermes_allowed_intents | 允许 HermesAgent 因哪些意图触发该策略 |
| hermes_clarification_required | 缺少项目、分集、镜头等对象时是否必须先追问 |

## 12. AgentContextPackage 中的知识注入

RAG 检索结果不直接塞给 Agent，而是进入 `AgentContextPackage` 的 `knowledge_context`。

如果请求来自 `HermesAgent`，`AgentContextPackage` 还应包含本次自然语言入口的协调信息：

- `intent_decision`：Hermes 识别出的意图。
- `target_entity_snapshot`：Hermes 定位到的项目、分集、镜头、产物。
- `workflow_stage_plan`：Hermes 推荐的 Workflow / Stage。
- `knowledge_request_reason`：为什么这次需要检索知识。

```text
AgentContextPackage
  -> project_context
  -> episode_context
  -> story_context
  -> character_context
  -> continuity_context
  -> knowledge_context
  -> stage_input
  -> constraints
```

`knowledge_context` 应包含：

- retrieved_chunks
- retrieved_assets
- citations
- relevance_scores
- usage_rules

这样可以保证 Agent 的参考知识可追溯。

## 13. 知识引用与可追溯

Agent 使用知识时必须记录 `KnowledgeUsage`。

| 字段 | 说明 |
| --- | --- |
| id | 使用记录 ID |
| workflow_run_id | 工作流运行 ID |
| stage_run_id | 阶段运行 ID |
| hermes_trace_id | 触发本次知识检索的 Hermes 协调记录 ID |
| intent_decision | Hermes 识别出的用户意图 |
| agent_policy_id | Agent 策略 |
| knowledge_source_ids | 引用来源 |
| knowledge_chunk_ids | 引用片段 |
| prompt_template_id | 使用的 Prompt 模板 |
| influence_type | 参考 / 约束 / 示例 / 禁止项 |
| created_at | 使用时间 |

这样后续可以回答：

```text
这个镜头为什么这样设计？参考了哪些经验？
这个 Prompt 为什么这么写？来自哪份复盘？
这个角色风格参考了哪批图片？
```

## 14. 多模态知识库设计

漫剧经验大量存在于图片和视频里，所以知识库必须多模态。

### 14.1 图片知识

图片入库应提取：

- 画面主体
- 角色数量
- 景别
- 构图
- 色彩
- 风格
- 情绪
- 质量问题
- OCR 文字
- 图片 embedding

### 14.2 视频知识

视频入库应提取：

- 镜头时间码
- 抽帧图片
- 字幕 / 台词
- 镜头运动
- 情绪变化
- 节奏段落
- 失败点

### 14.3 图文联合检索

典型用法：

```text
给定一个 ShotPrompt，检索相似构图图片。
给定一张失败图，检索类似失败案例和修复方案。
给定一个角色设定，检索相似角色参考图。
```

## 15. 知识库与核心领域对象关系

| DDD 对象 | 如何使用知识库 |
| --- | --- |
| Project | 绑定项目级知识集，如题材经验、目标平台经验 |
| Episode | 检索同题材分集结构与节奏案例 |
| Character | 检索角色设定、服装、视觉风格参考 |
| Storyboard | 检索镜头语言、构图、节奏案例 |
| Shot | 检索相似镜头、失败案例、Prompt 样例 |
| Artifact | 可作为知识来源再次入库，形成经验沉淀 |
| WorkflowRun | 记录知识检索和使用轨迹 |
| QualityReview | 把评分和问题沉淀为质量知识 |
| ModelInvocation | 把模型效果、参数、失败原因沉淀为模型知识 |

## 16. 失败案例知识库

失败案例比成功案例更有价值。

建议专门建立失败案例结构：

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

## 17. 知识库反馈闭环

RAG 不只是读取旧知识，还要不断沉淀新知识。

```mermaid
flowchart TB
  Produce[生产 Workflow]
  Invoke[ModelInvocation]
  Artifact[Artifact]
  Review[QualityReview / DirectorReview]
  Case[CaseStudy / FailureCase]
  Knowledge[KnowledgeSource / KnowledgeChunk]
  Index[RAG Index]
  Next[下一次 Workflow 检索]

  Produce --> Invoke --> Artifact --> Review --> Case --> Knowledge --> Index --> Next
```

每次生产后都可以沉淀：

- 好 Prompt。
- 坏 Prompt。
- 好构图。
- 失败图。
- 成功修复方式。
- 模型参数表现。
- 导演选择理由。

## 18. Knowledge 与 Model Governance 的关系

Knowledge Context 与 Model Governance Context 互相协作，但职责不同。

| 上下文 | 负责什么 | 不负责什么 |
| --- | --- | --- |
| Knowledge Context | 沉淀 Prompt、失败案例、质量复盘、模型参数表现等知识 | 不决定生产默认模型 |
| Model Governance Context | 管模型供应商、能力、绑定、调用事实、试用评测和选择决策 | 不做通用知识检索 |

关系：

```text
ModelInvocation / ModelTrialResult / QualityReview
  -> FailureCase / CaseStudy / KnowledgeChunk
  -> 下一次 Workflow 检索参考

KnowledgeChunk / FailureCase
  -> ModelTrialDataset / ModelEvaluationRubric
  -> ModelTrialSession
  -> ModelSelectionDecision
```

约束：

- Knowledge 可以为模型评测提供样本和评分依据。
- Knowledge 不能直接改写 `ModelBinding`。
- `ModelBinding` 只能由 Model Governance 通过 `ModelSelectionDecision` 修改。
- 模型试用产生的好 Prompt、坏 Prompt、失败原因和修复策略可以沉淀为 Knowledge。

## 19. 权限与版权

你的资料可能包含商业作品、客户资料、未发布项目和版权素材。知识库必须有权限和版权字段。

| 字段 | 说明 |
| --- | --- |
| visibility | private / team / project / public |
| license_type | 自有 / 授权 / 参考 / 禁止商用 |
| copyright_owner | 权利归属 |
| allowed_usage | 可用于检索 / 可用于训练 / 可用于参考 / 禁止外发 |
| redaction_status | 是否已脱敏 |
| sensitive_level | 敏感级别 |

Agent 检索时必须受权限控制。

## 20. 数据表建议

| 表 | 说明 |
| --- | --- |
| knowledge_sources | 原始资料 |
| knowledge_chunks | 文本 / 图文 / 视频片段 |
| knowledge_assets | 图片、视频、音频等知识资产 |
| knowledge_embeddings | 向量数据或向量索引引用 |
| knowledge_tags | 标签字典 |
| knowledge_chunk_tags | 片段标签关联 |
| knowledge_reviews | 知识审核 |
| knowledge_usages | Workflow 使用知识记录 |
| knowledge_policies | Stage 检索策略 |
| case_studies | 作品案例复盘 |
| failure_cases | 失败案例复盘 |

## 21. API 建议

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

## 22. MVP 设计

### 22.1 MVP-0：文档知识库

范围：

- 上传 PDF、Word、Markdown、TXT。
- 文本抽取。
- 语义切块。
- 标签。
- 向量检索。
- 知识审核。
- 在 storyboard、shot_prompt 阶段注入知识。

### 22.2 MVP-1：图片案例知识库

范围：

- 上传图片。
- 图片标签。
- OCR。
- 图像 embedding。
- 以图搜图。
- 失败图复盘。
- 给 image_generate 阶段提供参考图和负面案例。

### 21.3 MVP-2：视频案例知识库

范围：

- 上传视频。
- 抽帧。
- 时间码索引。
- 字幕识别。
- 镜头片段检索。
- 给 storyboard、video_generate、compose 阶段提供参考。

## 22. 与 AgentPolicy 的关系

AgentPolicy 决定 Agent 能否使用知识库，以及怎么用。

示例：

```yaml
agent_policy_id: storyboard_director_v1
knowledge_policy_id: storyboard_rag_v1
allowed_knowledge_actions:
  - retrieve_case_study
  - retrieve_shot_example
  - retrieve_failure_case
forbidden_knowledge_actions:
  - use_unreviewed_private_source
  - copy_copyrighted_text_directly
citation_required: true
```

这保证 RAG 仍然被 Workflow 和 Policy 固定，不会破坏确定性。

## 23. 最终落地检查清单

- 是否有 Knowledge Context。
- 是否能上传 PDF、Word、图片、视频等资料。
- 是否能把资料解析成 KnowledgeChunk。
- 是否有标签体系。
- 是否支持关键词、向量、标签、多模态混合检索。
- 是否每个 Stage 通过 KnowledgePolicy 固定检索方式。
- 是否 RAG 结果进入 AgentContextPackage。
- 是否 Agent 输出引用 KnowledgeCitation。
- 是否记录 KnowledgeUsage。
- 是否生产结果能反哺知识库。
- 是否失败案例被结构化沉淀。
- 是否有权限、版权、脱敏控制。
- 是否 RAG 不直接修改领域对象，只提供参考和约束。
