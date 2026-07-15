# 漫剧二期 · 实施 TODO

> 依据：`docs/生成漫剧前端简图设计.md`（已审核定稿）。
> 范围核心：**A 小说库（独立原料库）** 为主线，打通到 **B 漫剧项目** 的 `novel_id` 连接。C 治理后台本期搁置。
> 进度图例：⬜ 待办 · 🔧 进行中 · ✅ 完成 · ⏸ 暂缓。
> 架构约定：DDD 分层 `domain / application / infrastructure / interfaces`；仓储经 `InMemoryUnitOfWork`；组合根 `interfaces/api/container.py`；本地用 `Fake*` 适配器（参考 `FakeTextEmbedder`/`FakeStageExecutor`）。

---

## 总原则（来自 USER 审核）

1. **小说是全局独立聚合**，不再挂在 `Project` 下。项目仅通过 `novel_id` 引用。
2. **上传 / 分析 / 入库三者解耦**，各自独立手动触发，无前置依赖。
3. **小说知识库（A 域·原著语义库）** 与 **漫剧知识库（C 域·制作素材）** 严格区分，数据与入口独立。
4. **小说分析 = 资深短剧/漫剧改编策划 + 市场视角**，输出可直接指导生产与投放的结构化报告（9 维度）。
5. 分析与向量化本期可先用 `Fake` 实现跑通闭环，后续替换真实 LLM/向量模型。

---

## M-A1 · 后端：Novel 全局独立聚合 + 上传切章 ✅

**领域层** `domain/novel.py`（新建）
- ✅ `NovelChapter{ id, chapter_number, title, content, word_count }`
- ✅ `Novel{ id, title, author, chapters[], analysis_status, knowledge_status, created_at }`
- ✅ `Novel.create(title, author, raw_content, split_strategy)` → 按「第N章/Chapter N」正则切章；无标记则整篇为单章
- ✅ 章节维护方法：`rename_chapter / merge_chapters / reorder_chapters`（对应 A2 章节管理）

**应用层 ports + 仓储**
- ✅ `application/ports.py` 增 `NovelRepository`（add/get/list_all）+ 加入 `UnitOfWork`
- ✅ `infrastructure/in_memory.py` 增 `InMemoryNovelRepository`，挂入 `InMemoryUnitOfWork.novels`

**接口层** `interfaces/api/novels.py`（新建）
- ✅ `POST /novels`（整本上传：title/author/content/split_strategy → 切章，仅录入不分析）
- ✅ `GET /novels`（列表，含分析/入库两个独立状态）
- ✅ `GET /novels/{id}`（详情 + 章节）
- ✅ `PATCH /novels/{id}/chapters/{rename,merge,reorder}`（重排/合并/改名）
- ✅ schemas：`CreateNovelRequest / NovelResponse / NovelDetailResponse / NovelChapterFullResponse` 等
- ✅ `main.py` 注册 router；`container.py` 默认 InMemory UoW 自动装配仓储
- ✅ 测试：`tests/test_novel_aggregate.py`（10）+ `tests/test_novel_api.py`（9）；**全量 615 passed / 5 skipped 零回归**

> 注：现有 `Project.novel_chapters` 与 `POST /projects/{id}/novel/import` 暂保留不删，待 B 连接完成后评估下线。

## M-A2 · 后端：小说分析服务（手动触发·9 维度）✅

**领域层** `domain/novel_analysis.py`（新建）
- ✅ `AnalysisDimension`（9 维：题材定位/市场卖点/人物谱/世界观/剧情结构/改编分集/视觉风格/改编风险/商业化）+ `DIMENSION_LABELS`
- ✅ `DimensionResult{ dimension, status, payload, error, generated_at }`、`NovelAnalysis`（upsert/is_complete/episode_suggestions）

**应用层** `application/novel/`
- ✅ `analysis_ports.py`：`NovelAnalyzer` Port + `FakeNovelAnalyzer`（逐维度贴合漫剧改编+市场话术的结构化产出）
- ✅ `analysis_service.py`：`NovelAnalysisService`（逐维生成、单维失败不中断、增量合并、联动小说状态）+ `InMemoryNovelAnalysisRepository`
- ✅ ⑥改编分集维度产出 `episodes[]{ episode_number, title, source_chapter_range, hook }` 供 B 消费

**接口层**
- ✅ `POST /novels/{id}/analyze`（dimensions 可选，缺省全量）、`GET /novels/{id}/analysis`
- ✅ schemas：`AnalyzeNovelRequest / NovelAnalysisResponse / DimensionResultResponse`
- ✅ `container.py` 装配 `novel_analysis_service`（FakeNovelAnalyzer + 分析仓储）
- ✅ 测试：`test_novel_analysis_domain.py`（6）+ `test_novel_analysis_service.py`（5）+ API（6）；**632 passed 零回归**

## M-A3 · 后端：小说知识库（手动入库·独立于漫剧知识库）✅

- ✅ `domain/novel.py` 已有 `knowledge_status`（not_indexed/indexing/indexed）
- ✅ `application/novel/novel_knowledge_service.py`：`index(novel, chunk_strategy)` 切块+向量化（复用 `FakeTextEmbedder`），`search(novel_id, query, top_k)`；支持 by_chapter/by_paragraph
- ✅ **独立命名空间** `novel-knowledge:{novel_id}` + **独立向量索引实例** `novel_vector_index`，**与 C 域 `/knowledge` 彻底隔离**
- ✅ `POST /novels/{id}/knowledge/index`、`POST /novels/{id}/knowledge/search`
- ✅ schemas + `container.py` 装配 `novel_knowledge_service`
- ✅ 测试：`test_novel_knowledge_service.py`（5，含跨小说隔离验证）+ API（4）；**641 passed 零回归**

## M-B1 · 后端：项目引用小说（连接点）✅

- ✅ `domain/project.py`：`Project` 增 `novel_id: str | None`；`create()` 支持 `novel_id`
- ✅ 新增 `EpisodeSuggestion` 值对象 + `plan_episodes_from_suggestions()`（携带取材章节范围）
- ✅ `CreateProjectRequest` 增 `novel_id`（带不存在校验 404）；`ProjectResponse` 回带 `novel_id / novel_title`
- ✅ `POST /projects/{id}/episodes/plan-from-analysis`：消费分析⑥分集建议批量生成剧集（可按 episode_numbers 子集）
- ✅ `EpisodeResponse` 回带 `source_chapter_range`；`/projects/{id}/episodes` 列表端点
- ✅ 测试：`test_project_novel_link_api.py`（7）；**648 passed 零回归**

## M-F1 · 前端：A 小说库（列表/上传/详情管理）✅

- ✅ `web/src/api/types.ts`：Novel 相关类型
- ✅ `web/src/api/novels.ts`：create/list/get/rename/merge/reorder + 挂入 `api/index.ts`
- ✅ `web/src/hooks/queries.ts`：`useNovels / useNovel / useCreateNovel / useRenameChapter / useMergeChapters`
- ✅ `web/src/pages/NovelsPage.tsx`（A1 列表，双状态标记 + 上传弹窗 A0）
- ✅ `web/src/pages/NovelDetailPage.tsx`（A2 概览 + 章节管理 + 分析/知识库两个手动入口）
- ✅ 路由 `/novels`、`/novels/:novelId`；`AppLayout` 顶栏加「小说库」入口
- ✅ `tsc -b --noEmit` 通过

## M-F2 · 前端：A3 分析报告页 ✅

- ✅ `api/novels.ts` 增 analyze/getAnalysis；hook `useNovelAnalysis / useAnalyzeNovel`
- ✅ `web/src/pages/NovelAnalysisPage.tsx`（9 维度卡片、全量/单维生成、状态机、重新分析、通用 payload 渲染）
- ✅ 路由 `/novels/:novelId/analysis`；从详情页「发起专业分析」进入
- ✅ `tsc -b --noEmit` 通过
- ✅ 「用此小说创建项目」按钮（⑥生成后显示）跳转项目台并预选源小说

## M-F3 · 前端：A4 小说知识库页 ✅

- ✅ `api/novels.ts` 增 indexKnowledge/searchKnowledge；hook `useIndexNovelKnowledge / useSearchNovelKnowledge`
- ✅ `web/src/pages/NovelKnowledgePage.tsx`（入库状态、切块策略、语义检索试验台，并明示与漫剧知识库区分）
- ✅ 路由 `/novels/:novelId/knowledge`；`tsc` 通过

## M-F4 · 前端：B 连接改造 ✅

- ✅ `ProjectsPage` 新建项目表单加「源小说」下拉（选 novel_id）；支持 `?novel=` 预选；卡片显示源小说
- ✅ `ProjectDetailPage` 区分「源小说改编」与「手动导入」两种形态；关联小说时显示源小说 + 「按改编建议生成剧集」（调 plan-from-analysis）+ 查看分析入口
- ✅ 剧集列表展示 `source_chapter_range` 取材章节
- ✅ api `planFromAnalysis / listEpisodes`；hook `usePlanFromAnalysis / useProjectEpisodes`；`tsc` 通过

## M-V · 验证与收尾

- ✅ 后端 `pytest` 全绿：**648 passed, 5 skipped**（新增 M-A2/A3/B1 测试无回归）
- ✅ 前端 `tsc -b --noEmit` 通过
- ⬜ 端到端实路：上传小说 → 手动分析 → 手动入库 → 建项目选小说 → 按建议生成剧集 → 开拍导演台（待手动走一遍）

---

## 执行顺序建议

`M-A1`（聚合+上传）→ `M-F1`（小说库可见可用）→ `M-A2`+`M-F2`（分析）→ `M-A3`+`M-F3`（知识库）→ `M-B1`+`M-F4`（连接 B）→ `M-V`（验证）。

> 每个里程碑后端先行（含测试），再做对应前端，避免前端对空接口。
