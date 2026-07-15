# 漫剧后台管理系统 · Admin 实施计划

> 版本：v0.2（待评审）
> 依据：`漫剧后台管理需求分析.md`（信息架构 §4、页面需求 §5、交互规范 §6、技术方案 §8、里程碑 §9）。
> 目标：在现有 `web/` 前端栈上，落地一套企业级后台管理前端，覆盖全部资源域的运营、治理与配置。
> 原则：复用后端既有 API，不新增业务语义；遇后端缺口先按契约占位并明确标注，不造假数据。
> 说明：为便于评审与执行对照，本文档**内嵌需求分析核心内容（§A）**，随后给出**逐菜单节点实施方案（§4）**，二者一一映射，不遗漏任何需求项。配套任务清单见 `todolist.md`。

---

## A. 需求分析内嵌（评审对照基准，摘自 `漫剧后台管理需求分析.md`）

> 本节把实施所依据的需求要点直接内嵌，确保「计划—需求」同处一份文档对照。完整背景/NFR/风险见原需求文档。

### A.1 目标与边界
- **目标**：统一后台框架（侧边导航 + 面包屑 + 权限路由守卫 + 全局搜索）；覆盖全部资源管理页面；满足企业级要求（RBAC、审计留痕、批量操作、分页筛选、导出、操作确认、乐观锁/版本管理）；复用后端 API，不新增业务语义。
- **非目标（本期不做）**：不重写创作流程页面深度编辑（仅提供入口与只读视图）；不做移动端适配（面向 PC 大屏）；不引入新后端聚合（道具等缺口仅占位）。

### A.2 RBAC 角色与可访问域（沿用后端 `Role`/`Permission`）
| 角色 | 权限要点 | 可访问后台域 |
| --- | --- | --- |
| Admin | 全部权限 | 全部（含系统管理、用户管理） |
| Director（导演） | 读私有知识、写知识、运行工作流、锁定制品 | 内容/生产/资源/部分治理 |
| Reviewer（审核） | 读私有知识、审批 | 质量治理、变更审批、只读资源 |
| Operator（运营） | 运行工作流、发布 | 生产运行、发布、只读资源 |
| Creator（创作） | 读写知识、运行工作流 | 内容管理、生产运行 |
- **落地**：每路由声明所需 `Permission`，无权限则菜单隐藏 + 直达重定向 403；写操作按钮按权限禁用；高风险操作（锁定/审批/发布/删除/改绑默认模型）走二次确认 + 审计留痕。

### A.3 信息架构（后台菜单树 · 需求 §4 原文）
```
漫剧后台管理
├── 概览 Dashboard              运营总览、生产健康、待办审批
├── 内容管理
│   ├── 小说管理                小说、章节、分析、知识入库状态
│   ├── 项目管理                项目、集数、进度
│   ├── 剧本管理                EpisodeScript、节拍、台词、锁定
│   ├── 角色管理                Character、视觉圣经、参考图、服装、声纹
│   └── 场景/镜头管理           Storyboard、Scene、Shot、连续性校验
├── 资源库
│   ├── 图片管理                图片制品、图片知识库、候选图
│   ├── 视频管理                视频制品、视频知识库、成片
│   ├── TTS/音频管理            角色声纹、音频制品、TTS 能力
│   └── 道具管理（占位）        服装/道具聚合只读视图（待后端补 Prop）
├── 生产运行
│   ├── 工作流运行              运行列表、阶段进度、审批、重跑
│   ├── 合成中心                音频/字幕/合成/成片版本
│   ├── 成片终审                FinalVideo 版本、FinalReview 终审决策
│   ├── 发布分发                PublishPackage、平台导出规格
│   └── 事件流                  实时进度与事件
├── 模型中心
│   ├── 模型测试                已实现 ModelTestsPage
│   ├── 调用点与绑定            call points、默认模型绑定
│   ├── 批量评测与选优          model trials、评分、选默认
│   └── 治理统计与 AB           成本/耗时/失败率、对比、黄金回放、AB
├── 质量治理
│   ├── 质量审查                quality reviews、11 维评分
│   ├── 质量门禁配置            各维度阈值配置、门禁判定
│   ├── 失败案例库              FailureCaseImage 反面素材沉淀
│   └── 变更审批                Agent change sets 审批/应用
└── 系统管理
    ├── 用户与权限              users、角色分配
    ├── 审计日志                audit logs
    ├── 配置中心                运行时配置（脱敏展示/校验）
    └── 系统状态                health、事件监控
```

### A.4 页面需求要点（需求 §5 摘录）
- **模型中心**：模型测试（已实现）、调用点与绑定（改绑默认需确认+审计）、批量评测选优、治理统计（成本/耗时/失败率、四维评分卡、对比、黄金回放、提示词 AB）。
- **小说管理**：列表（标题/来源/章节数/知识入库状态/创建时间）、详情（章节/分析/索引进度）、操作（CRUD/触发分析/触发入库）。
- **项目管理**：列表（项目名/关联小说/集数/进度/状态）、详情（集数管理 + 各集生产链路入口）。
- **角色管理**：列表（角色名/定位/视觉身份状态/所属项目）、详情（档案/视觉圣经/参考图/服装/声纹）、操作（设定/上传参考图/锁定视觉身份）。
- **剧本管理**：列表（集数/状态/节拍数/题材）、详情（创意意图/戏剧结构/节拍台词/情绪曲线）、操作（编辑节拍台词/锁定）。
- **场景/镜头管理**：场景列表（序号/地点/时间/出场角色/戏剧目标）、镜头列表（镜号/时长/景别/机位/运动/表演/构图/光线/节奏/图片视频制品/锁定）、操作（重排/编辑 prompt/挂接制品/锁定/连续性校验报告）。
- **图片管理**：图片制品（来源/状态/预览/重跑/锁定/下载）、图片知识库（入库/检索/可用性）。
- **视频管理**：视频制品（镜头视频/成片版本/状态/预览/重跑/锁定）、视频知识库、合成成片（版本/字幕音频组成/下载）。
- **TTS/音频管理**：角色声纹（音色/语速/语言）、音频制品（试听/重跑）、TTS 能力入口聚合。
- **道具管理（占位）**：无独立 `Prop`，本期从角色服装 + 镜头 costumes 汇总只读；建议后端补 `Prop` 聚合。
- **成片终审**：`FinalVideo` 按剧集聚合版本对比、`FinalReview` 终审决策（approved/rejected + 审阅人 + 意见，仅审核/管理员）。
- **发布分发**：`PlatformExportSpec` 平台规格配置校验、`PublishPackage` 绑定成片 + 规格（校验时长上限）、导出/发布记录。
- **质量门禁配置**：为 11 维 `QualityMetric` 配阈值、基于 `evaluate_gate` 展示通过/未过及缺失维度、批量复检。
- **失败案例库**：`FailureCaseImage`（关联资产/失败原因/来源镜头阶段/标签）沉淀与检索、镜头溯源。

### A.5 通用交互规范（需求 §6）
- **列表页**：分页、多条件筛选、排序、关键字搜索、列显隐、批量选择、批量操作、导出 CSV。
- **详情页**：标签分区、只读/编辑态切换、字段级校验、乐观锁/版本冲突提示。
- **表单**：`react-hook-form + zod` 校验，关键资源保存前 diff 预览。
- **危险操作**：删除/锁定/发布/改绑默认模型 → 二次确认弹窗 + 影响说明 + 审计留痕。
- **状态可视化**：统一 `StatusPill`（草稿/审核/锁定/成功/失败/进行中）。
- **异步任务**：进度条 + 事件流轮询/SSE。
- **空态/错误态/加载态**：统一组件，错误展示后端 `detail`。
- **审计**：所有治理动作可在「审计日志」按 target 追溯。

### A.6 领域实体依据（字段来源，需求附录 A 摘录）
后台表单/列表字段与操作按钮以真实领域模型为唯一依据。核心聚合：`Novel`/`Project`/`EpisodeScript`/`Character`/`Storyboard`/`ComposeJob`/`Artifact`/`ImageAsset`/`VideoAsset`/`QualityReview`/`WorkflowRun`/`User`（详见需求附录 A 的 12 上下文 40+ 实体字典）。各页面字段在 §4 逐节点标注对应实体。

---

## 0. 实施前的关键事实核对（已核代码，非假设）

写计划前已核对前端现状与后端真实能力，以下事实直接决定实施顺序与占位范围：

### 0.1 前端现状（`web/src/`）
- **技术栈**：React 18 + TS + Vite + React Router v6 + TanStack Query + TailwindCSS；已装 `framer-motion`、`lucide-react`、`clsx`、`tailwind-merge`。
- **尚未安装**：`@tanstack/react-table`、`react-hook-form`、`zod`、图表库（需求 §8.1 的企业级列表/表单/图表增项）。
- **现有外壳**：`components/AppLayout.tsx` 是顶部导航式简单外壳（非侧边栏后台布局），仅 3 个入口（小说库/模型测试/项目）。
- **现有路由**：`app/router.tsx` 扁平 9 条路由，无嵌套布局、无权限守卫。
- **API 层约定**：`api/client.ts` 提供 `apiFetch<T>` + `ApiError` + `sseUrl` + `mediaUrl`；按域拆分 `api/*.ts`；`hooks/queries.ts` 汇集 Query/Mutation hooks；`gen:api` 脚本可从 OpenAPI 生成类型（当前未见 `types.gen.ts`，靠手写 `api/types.ts`）。
- **设计系统**：`components/ui.tsx` 已有 `Button`/`Card`/`StatusPill`/`Field`/`Input`/`ErrorText`；暗色片场主题（`bg-base`/`text-gold`/`text-cyan` 等 Tailwind 语义色）。

### 0.2 后端鉴权现状（决定 M0 权限方案）—— **重要**
- **无登录态/会话/Token/`/me` 端点**。`access.py` 仅有 `POST /users`（建用户）、`GET /audit-logs`、以及若干治理动作端点。
- 权限校验端点（approve/lock/read-knowledge 等）通过**请求 body 里的 `user_id`** 标识操作者，非 Header/Session。
- **结论**：本期后台无法做"真实登录"。M0 采用**前端"当前用户"上下文**：从 `GET /users`（或建用户后）选择一个用户作为当前操作者，存入前端上下文（localStorage 持久化），后续所有带 `user_id` 的治理调用注入该 id。RBAC 菜单可见性/按钮禁用基于该用户 `permissions` 字段（后端 `UserResponse` 已返回 `roles` + `permissions`）。真实 SSO/登录列为后端后续项。

### 0.3 后端 API 覆盖度盘点（决定各页面能否落地）

| 后台域 | 后端端点状态 | 落地判定 |
| --- | --- | --- |
| 小说管理 | `novels.py` + `knowledge.py` 齐全（CRUD/分析/入库） | 可完整落地 |
| 项目管理 | `projects.py`：项目 CRUD、集数、分集规划齐全 | 可完整落地 |
| 工作流运行 | `workflow_runs.py` 齐全（阶段/审批/重跑） | 可完整落地 |
| 合成中心 | `composition.py`：compose/compose-all/过程资产/成片 | 可完整落地 |
| 成片终审 | `GET /episodes/{id}/final-videos`、`POST /final-videos/{id}/review` **已补齐** | 可落地 |
| 发布分发 | `GET/POST /publish-packages` **已补齐** | 可落地 |
| 镜头出图/出视频 | `POST /workflow-runs/{id}/generate-images`(含门禁)、`/generate-videos` **已补齐** | 可落地 |
| 单镜重跑 | `POST /shots/{id}/steps/{image|video}/rerun` | 可落地 |
| 图片管理 | `artifacts.py` + `image_knowledge.py`（含 `failure-case-images`） | 可落地 |
| 视频管理 | `artifacts.py` + `video_knowledge.py` | 可落地 |
| 模型中心 | `models.py`/`model_governance.py`/`governance.py`/`model_trials.py` 齐全 | 可完整落地 |
| 质量审查 | `quality_reviews.py` | 可落地 |
| 变更审批 | `change_sets.py` | 可落地 |
| 用户/审计 | `access.py`：`POST /users`、`GET /audit-logs` | 可落地（受 0.2 限制） |
| 配置中心 | `config.py`（脱敏） | 可落地（只读为主） |
| 事件流 | `events.py` + 前端 `useEventStream.ts` | 可落地 |
| 系统状态 | `health.py` | 可落地 |
| **角色管理** | **无 Character CRUD 端点**（`projects.py` 无角色路由，main.py 未注册角色路由） | **缺口：前端占位，需后端补 API** |
| **剧本管理** | **无 EpisodeScript CRUD 端点**（领域 `story.py` 完备，无 HTTP 路由） | **缺口：前端占位，需后端补 API** |
| **场景/镜头** | `shots.py` 仅有单镜重跑；无场景/镜头列表与编辑端点 | **部分缺口：镜头只读可从分镜预览取，编辑需后端补** |
| **质量门禁配置** | 门禁逻辑在领域层，**无阈值持久化 API** | **缺口：前端先做本地态配置 + 只读判定展示** |
| **道具管理** | 无 `Prop` 聚合 | **占位只读（从角色服装/镜头 costumes 聚合）** |

> 缺口页面在实施中统一以「占位页 + 明确的后端补齐建议卡片」呈现，不伪造数据、不做假 CRUD。

---

## 1. 实施范围与优先级建议

按需求 §12「建议 M0+M1+M2 先行」，结合 0.3 覆盖度，建议分批交付：

- **第一批（骨架 + 高覆盖域）**：M0 骨架 + M1 系统管理 + M2 内容管理中**API 齐全的域**（小说、项目、场景/镜头只读）。
- **第二批（媒资 + 生产）**：M3 资源库（图片/视频/TTS/道具占位）+ M4 生产运行（运行/合成/终审/发布/事件流）。
- **第三批（治理）**：M5 模型中心 + M6 质量治理（质量审查/门禁配置/失败案例库/变更审批）。
- **缺口域（角色/剧本/门禁配置持久化）**：前端占位，待后端补齐后回填，不阻塞主线。

---

## 2. 后台骨架（M0）任务分解
产出：可运行的后台空壳，含侧边导航、权限守卫、当前用户上下文、路由表。

1. **依赖增项**：安装 `@tanstack/react-table`、`react-hook-form`、`zod`、`recharts`（治理图表）。（`web/package.json`）
2. **目录搭建**：按需求 §8.2 建 `web/src/admin/{layout,auth,components,modules,routes.tsx}`。
3. **AdminLayout**：侧边栏（`Sidebar`，按 A.3 菜单树 + 图标）+ 顶栏（`Topbar`：当前用户切换、全局搜索占位）+ 面包屑（`Breadcrumb`）+ 内容 `Outlet`。沿用现有暗色片场主题。
4. **当前用户上下文（auth）**：`useCurrentUser()`（从 `GET /users` 拉列表 + Topbar 切换器 + localStorage）；`usePermissions()` 解析权限；`<RequirePermission perm="...">` 无权限重定向 `/403`；治理类 API 统一注入 `user_id`。
5. **路由表 `admin/routes.tsx`**：嵌套在 `AdminLayout` 下，每条路由声明 `requiredPermission`；菜单据此过滤。
6. **接入入口**：`app/router.tsx` 增 `/admin/*` 挂载后台；保留现有创作流程页面路由（需求 §1.3 非目标）。
7. **通用组件**：`DataTable`（TanStack Table：分页/排序/筛选/列显隐/批量/CSV 导出）、`ConfirmDialog`（二次确认 + 影响说明）、`FormField`（RHF+zod）、扩展 `StatusPill`、空/错/载态统一组件。
8. **OpenAPI 类型**：`pnpm gen:api` 生成 `src/api/types.gen.ts`，后台模块优先用生成类型。
9. **概览 Dashboard**：聚合展示（运行数/待审批/失败率/成片数），复用各 list 端点做汇总卡片。

验收：后台可打开，侧边导航按当前用户权限过滤，空壳页可路由，确认组件可复用。

---

## 4. 逐菜单节点实施方案（与 A.3 菜单树一一对应）

> 每个菜单节点标注：**对应领域实体**、**真实后端 API**（已核 `src/manju/interfaces/api/`）、**已封装前端 hooks**（`web/src/hooks/queries.ts`）、**能力状态**、**实施内容**、**里程碑**。
> 能力状态图例：✅ 可完整落地 · 🟡 部分/只读可落地 · ⛔ 后端缺口需先占位。

### 4.0 概览 Dashboard
| 项 | 内容 |
| --- | --- |
| 实体 | 跨域聚合（`WorkflowRun`/`ComposeJob`/`QualityReview`） |
| API | 复用 `GET /workflow-runs`、`GET /publish-packages`、`GET /audit-logs` 等做汇总 |
| 状态 | ✅ |
| 实施 | 运营总览卡片（运行中/待办审批/失败率/近期成片）、待办审批直达入口 |
| 里程碑 | M0 |

### 4.1 内容管理

#### 4.1.1 小说管理 ✅（M2）
| 项 | 内容 |
| --- | --- |
| 实体 | `Novel` / `NovelChapter` / `NovelSummary` |
| API | `GET/POST /novels`、`GET /novels/{id}`、`DELETE /novels/{id}`、`POST /novels/upload`、`PATCH /novels/{id}/chapters/{rename,merge,reorder}`、`POST /novels/{id}/analyze`(+jobs)、`POST /novels/{id}/knowledge/index`(+jobs)、`POST /novels/{id}/knowledge/{search,ask}` |
| hooks | `useNovels`/`useNovel`/`useCreateNovel`/`useUploadNovel`/`useDeleteNovel`/`useRenameChapter`/`useMergeChapters`/`useAnalyzeNovelJob`/`useIndexNovelKnowledge`/`useSearchNovelKnowledge` |
| 实施 | 迁移现有 `NovelsPage`/`NovelDetailPage`/`NovelAnalysisPage`/`NovelKnowledgePage` 进后台模块，套 `DataTable` 列表（标题/来源/章节数/知识入库状态/创建时间）+ 详情标签页（章节/分析/索引进度） |

#### 4.1.2 项目管理 ✅（M2）
| 项 | 内容 |
| --- | --- |
| 实体 | `Project` / `Episode` / `PlatformProfile` / `EpisodeSuggestion` |
| API | `GET/POST /projects`、`GET /projects/{id}`、`GET /projects/{id}/episodes`、`POST /projects/{id}/novel/import`、`GET /projects/{id}/novel/chapters`、`POST /projects/{id}/episodes/plan`(+plan-from-analysis/plan-job) |
| hooks | `useProjects`/`useProject`/`useCreateProject`/`useProjectEpisodes`/`useImportNovel`/`usePlanEpisodes`/`usePlanFromAnalysis`/`useEpisodePlanJob` |
| 实施 | 迁移 `ProjectsPage`/`ProjectDetailPage`；列表（项目名/关联小说/集数/进度/状态）+ 详情（集数管理 + 各集生产链路入口：剧本→分镜→图片→视频→合成） |

#### 4.1.3 剧本管理 ⛔（占位 · M2）
| 项 | 内容 |
| --- | --- |
| 实体 | `EpisodeScript` / `Beat` / `DialogueLine` / `CreativeIntent` / `DramaticStructure` / `StructureBeat`（`domain/story.py`，字段完备） |
| API | **无 HTTP 端点**（main.py 未注册剧本路由） |
| 状态 | ⛔ 后端缺口 |
| 实施 | 占位页：按实体字段展示计划中的列表（集数/状态/节拍数/题材）与详情（意图/结构/节拍台词/情绪曲线）布局 + 「待后端补 EpisodeScript API」建议卡片；后端补齐后回填 |

#### 4.1.4 角色管理 ⛔（占位 · M2）
| 项 | 内容 |
| --- | --- |
| 实体 | `Character` / `CharacterProfile` / `CharacterVisualBible` / `Costume` / `VoiceProfile` / `CharacterReferenceAsset`（`domain/character.py`，字段完备） |
| API | **无 Character CRUD 端点** |
| 状态 | ⛔ 后端缺口 |
| 实施 | 占位页：列表（角色名/定位/视觉身份状态/所属项目）+ 详情（档案/视觉圣经/参考图/服装/声纹）布局 + 「待后端补 Character API（设定/上传参考图/锁定视觉身份）」建议卡片 |

#### 4.1.5 场景/镜头管理 🟡（只读 · M2）
| 项 | 内容 |
| --- | --- |
| 实体 | `Storyboard` / `Scene` / `Shot` / `CameraPlan` 等五类计划值对象 |
| API | 只读：`GET /workflow-runs/{run_id}/storyboard-preview`；单镜重跑：`POST /shots/{shot_id}/steps/{image\|video}/rerun`。**无场景/镜头列表与编辑端点** |
| hooks | `useStoryboardPreview` |
| 状态 | 🟡 只读 + 单镜重跑可落地；重排/编辑 prompt/挂接/锁定/连续性报告需后端补 |
| 实施 | 镜头只读列表（镜号/时长/景别/图片视频制品/锁定态）+ 单镜出图出视频重跑入口；编辑类操作占位并标注后端缺口 |

### 4.2 资源库

#### 4.2.1 图片管理 ✅（M3）
| 项 | 内容 |
| --- | --- |
| 实体 | `Artifact`(image) / `ImageAsset` / `ImageTag` / `ImageEmbedding` / `ImageCitation` |
| API | `GET /artifacts/{id}`、`POST /artifacts/{id}/{lock,replace,rerun}`、`GET /artifacts/{id}/{detail,content}`；`POST /image-assets`(+approve)、`POST /image-search`、`POST /image-references` |
| 实施 | 图片制品列表（来源镜头/状态/预览/重跑/锁定/下载，`content` 端点预览）+ 图片知识库（入库/检索/审核态 draft→under_review→approved/rejected） |

#### 4.2.2 视频管理 ✅（M3）
| 项 | 内容 |
| --- | --- |
| 实体 | `Artifact`(video) / `VideoAsset` / `VideoSegment` / `FinalVideo` |
| API | `artifacts.py` 制品端点；`POST /video-assets`(+approve)、`POST /video-segment-search`、`POST /video-references`；成片 `GET /episodes/{id}/final-videos` |
| 实施 | 视频制品（镜头视频/成片版本/预览/重跑/锁定）+ 视频知识库入库检索 + 合成成片版本列表（字幕音频组成/下载） |

#### 4.2.3 TTS/音频管理 🟡（M3）
| 项 | 内容 |
| --- | --- |
| 实体 | `VoiceProfile`(挂 `Character`) / `Artifact`(audio) / `AudioTask` |
| API | 音频制品经 `composition.py`（`compose` 产出的过程资产 + `GET /artifacts/{id}/content` 试听）；TTS 能力 `GET /model-tests` + `POST /model-tests/{id}/run` |
| 状态 | 🟡 声纹依赖角色 API（缺）——先从合成音频制品 + TTS 测试入口切入 |
| 实施 | 合成音频制品试听/重跑 + 模型中心 TTS 测试入口聚合；角色声纹待角色 API 补齐 |

#### 4.2.4 道具管理 ⛔（占位 · M3）
| 项 | 内容 |
| --- | --- |
| 实体 | 无独立 `Prop`；`Costume`（挂 `Character`/`Shot.costumes`） |
| API | 无 |
| 状态 | ⛔ 后端缺口 |
| 实施 | 从角色服装 + 镜头 costumes 聚合只读视图（依赖角色/镜头数据可得部分）+ 「待后端补 Prop 聚合与 CRUD」建议卡片 |

### 4.3 生产运行

#### 4.3.1 工作流运行 ✅（M4）
| 项 | 内容 |
| --- | --- |
| 实体 | `WorkflowRun` / `WorkflowTemplate` / `WorkflowStage` / `StageRun` / `ApprovalGate` |
| API | `GET /workflow-templates`、`GET/POST /workflow-runs`、`GET /workflow-runs/{id}`、`POST /workflow-runs/{id}/{next,pause,resume}`、`POST /workflow-runs/{id}/stages/{stage}/{rerun,approve,reject}` |
| hooks | `useWorkflowTemplates`/`useWorkflowRun`/`useCreateWorkflowRun`/`useDriveNext`/`usePauseRun`/`useResumeRun`/`useRerunStage`/`useApproveStage`/`useRejectStage` |
| 实施 | 复用 `RunPage`；运行列表（`GET /workflow-runs?project_id&episode_id`）+ 阶段进度 + 审批门操作（注入 `user_id`）+ 阶段重跑；乐观锁冲突提示（`bump_version`） |

#### 4.3.2 合成中心 ✅（M4）
| 项 | 内容 |
| --- | --- |
| 实体 | `ComposeJob` / `AudioTask` / `SubtitleFile` / `FinalVideo` / `ComposeLogEntry` |
| API | `POST /compose`、`POST /workflow-runs/{id}/compose-all`、`GET /workflow-runs/{id}/storyboard-preview`、`GET /compose-jobs/{id}`(+/artifacts)、`GET /novels/{id}/compose-artifacts`、`GET /projects/{id}/compose-artifacts` |
| hooks | `useCompose`/`useComposeAll`/`useStoryboardPreview`/`useComposeJob`/`useNovelComposeArtifacts` |
| 实施 | 复用 `ComposePage` + `ProcessAssets.tsx`；音频/字幕/合成/成片版本、过程资产时间线、步骤日志 |

#### 4.3.3 成片终审 ✅（M4，后端已补齐）
| 项 | 内容 |
| --- | --- |
| 实体 | `FinalVideo` / `FinalReview`(approved/rejected) |
| API | `GET /episodes/{id}/final-videos`、`POST /final-videos/{id}/review` |
| 实施 | 成片按剧集聚合版本对比 + 终审决策表单（approved/rejected + 意见，注入审阅人 `user_id`，走权限 + 确认 + 审计） |

#### 4.3.4 发布分发 ✅（M4，后端已补齐）
| 项 | 内容 |
| --- | --- |
| 实体 | `PublishPackage` / `PlatformExportSpec` |
| API | `GET/POST /publish-packages` |
| 实施 | 选成片 + 平台规格（平台/分辨率/码率/容器/时长上限）生成发布包，后端校验时长上限 → 前端展示校验反馈 + 发布记录列表 |

#### 4.3.5 事件流 ✅（M4）
| 项 | 内容 |
| --- | --- |
| API | `GET /workflow-runs/{id}/events`、`GET /workflow-runs/{id}/events/stream`(SSE) |
| hooks | `useEventStream` |
| 实施 | 按 run 展示实时进度与事件（SSE，含心跳）；批量出图 `generate-images`(含门禁结果) / 出视频 `generate-videos` 触发入口 + 进度联动 |

### 4.4 模型中心

#### 4.4.1 模型测试 ✅（M5，已实现）
| API | `GET /model-tests`、`POST /model-tests/{id}/run`、`POST /models/probe` |
| 实施 | 复用 `ModelTestsPage` 纳入后台 |

#### 4.4.2 调用点与绑定 ✅（M5）
| 实体 | `ModelCallPoint` / `ModelBinding` |
| API | `GET /model-call-points`、`PUT /model-bindings/{call_point_id}` |
| 实施 | call points 列表（模态/结构化/异步媒体）+ 改绑默认模型（二次确认 + 审计） |

#### 4.4.3 批量评测与选优 ✅（M5）
| 实体 | `ModelTrialSession` / `ModelSelectionDecision` |
| API | `POST /model-trials/run`、`POST /model-trials/{id}/score`、`POST /model-trials/{id}/select` |
| 实施 | 并行试用多模型 → 自动/人工评分 → 选优并可写默认 |

#### 4.4.4 治理统计与 AB ✅（M5）
| 实体 | `ModelStats` / `Scorecard` / `GoldenCase` |
| API | `GET /model-governance/{cp}/{stats,scorecards,compare}`、`POST /model-governance/{cp}/select-default`、`POST /golden-cases`(+/replay)、`POST /prompt-ab-tests` |
| 实施 | 成本/耗时/失败率 + 四维评分卡 + 横向对比 + 黄金回放 + 提示词 AB（`recharts` 出图） |

### 4.5 质量治理

#### 4.5.1 质量审查 ✅（M6）
| 实体 | `QualityReview` / `MetricScore` / `QualityMetric`(11 维) |
| API | `POST /quality-reviews`（创建/评分）；列表读取经容器 `quality_reviews` |
| 实施 | 11 维评分录入与展示、门禁判定（`evaluate_gate`） |

#### 4.5.2 质量门禁配置 ⛔（占位/本地态 · M6）
| 实体 | `QualityMetric` 阈值 / `QualityReview.evaluate_gate` |
| API | **无阈值持久化端点**（门禁逻辑在领域层） |
| 状态 | ⛔ 后端缺口 |
| 实施 | 前端本地态阈值编辑 + 基于 `evaluate_gate` 语义的通过/未过/缺失维度展示 + 批量复检；标注「阈值持久化待后端」 |

#### 4.5.3 失败案例库 ✅（M6）
| 实体 | `FailureCaseImage`（关联资产/失败原因/来源镜头阶段/标签） |
| API | `POST /failure-case-images`、检索经 `POST /image-search` |
| 实施 | 记录失败案例、按标签/原因检索、关联镜头溯源（`generate-images` 未过门禁自动沉淀，已在后端闭环） |

#### 4.5.4 变更审批 ✅（M6）
| 实体 | `ProposedChangeSet` |
| API | `POST /change-sets`、`POST /change-sets/{id}/{approve,reject,apply}`、`GET /change-sets/{id}` |
| 实施 | Agent 变更集审批/驳回/应用（注入审阅人 `user_id` + 二次确认 + 审计） |

### 4.6 系统管理

#### 4.6.1 用户与权限 🟡（M1）
| 实体 | `User` / `Role` / `Permission` |
| API | `GET`（经容器 users）/`POST /users` |
| 状态 | 🟡 建用户 + 展示可落地；改角色/删用户端点缺 → 占位 |
| 实施 | 用户列表（角色/权限）+ 建用户（选角色）；改角色/删除标注后端缺口 |

#### 4.6.2 审计日志 ✅（M1）
| API | `GET /audit-logs?target_type&target_id` |
| 实施 | 审计列表 + 按 target 过滤追溯 |

#### 4.6.3 配置中心 ✅（只读 · M1）
| API | `GET /config`（脱敏）、`GET /runtime-config` |
| 实施 | 分类只读展示，密钥字段永不明文 |

#### 4.6.4 系统状态 ✅（M1）
| API | `GET /health`、`GET /runtime-config`、事件流 |
| 实施 | 健康卡片 + 事件监控入口 |

---

## 3. 通用交互规范落地（对应需求 §6 / A.5）
- 列表：`DataTable` 统一分页/筛选/排序/搜索/列显隐/批量/CSV 导出。**注意**：后端多数 list 端点当前**不支持服务端分页参数**，前端先做客户端分页；大列表分页参数列为后端建议项（需求 §11.5）。
- 详情：标签分区、只读/编辑切换、字段校验、乐观锁冲突提示（工作流 `bump_version` 已支持乐观锁）。
- 表单：`react-hook-form + zod`，关键资源保存前 diff 预览。
- 危险操作：`ConfirmDialog` 二次确认 + 影响说明 + 审计留痕（注入 `user_id`）。
- 状态可视化：统一 `StatusPill`。
- 异步任务：进度条 + 事件流轮询/SSE（复用 `useEventStream`）。
- 空/错/载态：统一组件，错误展示后端 `detail`（`ApiError.message`）。

---

## 4. 技术增项确认清单（需你拍板）
1. 是否同意安装 `@tanstack/react-table`、`react-hook-form`、`zod`、`recharts`？
2. 后台是否挂在 `/admin/*` 路径下，与现有创作流程页面并存（推荐），还是整体替换现有外壳？
3. 当前用户方案是否接受 0.2 的"用户切换器 + localStorage"过渡方案（无真实登录）？
4. 缺口域（角色/剧本/门禁配置持久化）是否接受"前端占位 + 后端补齐建议"，不阻塞主线？

---

## 5. 交付顺序（建议）
1. **M0 骨架**（含依赖增项、AdminLayout、权限上下文、DataTable/ConfirmDialog、路由表）——先交付可评审的空壳。
2. 按你确认的批次推进 M1→M2→…，每个里程碑可独立评审。
3. 缺口域占位页随所属里程碑一并交付，并在对应位置输出后端补齐建议。

---

## 6. 后端补齐建议汇总（前端占位对应项，供后端排期）
1. **Character CRUD API**：角色列表/详情/创建/设定档案·视觉圣经·声纹/上传参考图/锁定视觉身份。
2. **EpisodeScript CRUD API**：剧本列表/详情/节拍·台词编辑/锁定。
3. **场景/镜头编辑 API**：镜头重排、prompt 编辑、挂接制品、锁定、连续性校验报告查询。
4. **质量门禁阈值持久化 API**：各维度阈值配置的存取端点。
5. **Prop 道具聚合与 CRUD API**：升级道具管理为完整道具库。
6. **列表服务端分页参数**：各 list 端点支持 `page/size`，支撑大数据量。
7. **鉴权/会话方案**：登录态、`/me`、Token/Session 注入，替换 body 传 `user_id` 的过渡方案。

---

> 请评审本计划。确认 §4 的四个决策点后，我将从 **M0 后台骨架**开始实现，交付可评审空壳后再逐里程碑推进。
