# DDD 漫剧前端实施 TODO（全量）

> 完整执行清单，对应 `前端领域实施计划.md`（M0–M5 六大里程碑 + 附录 A 接口覆盖）。
> 工作目录：`web/`。技术栈：React 18 + TypeScript + Vite + TanStack Query + Tailwind + shadcn/Radix + Framer Motion + lucide-react + visx/Recharts + 原生 EventSource。
> 状态图例：`[ ]` 待办 · `[~]` 进行中 · `[x]` 完成
> 进度概览：**M0 ✅ · M1 🔄(代码完成/待联调) · M2–M5 待办**

---

## M0 · 地基（工程脚手架）✅

### M0-1 脚手架与主题
- [x] `package.json`：依赖与脚本（dev/build/typecheck/lint/gen:api）
- [x] `vite.config.ts`：React 插件 + `@` 别名 + `/api` dev proxy（REST/SSE 同代理）
- [x] `tsconfig.json`：strict 模式 + 路径别名
- [x] `tailwind.config.ts`：午夜片场设计令牌（色板/字体/辉光/缓动）
- [x] `postcss.config.js`
- [x] `src/index.css`：CSS 变量令牌 + 微噪点底纹 + reduced-motion 降级
- [x] `index.html` 入口
- [x] `src/env.d.ts`：Vite 环境变量类型
- [ ] ESLint + Prettier 配置 + Husky pre-commit（计划列出，尚未落地）
- [ ] shadcn/ui + Radix 安装并覆盖暗色皮肤（当前 ui.tsx 为手写最小集，待引入）
- [ ] Storybook（可选）或样例页校验令牌与暗色主题

### M0-2 API 客户端底座
- [x] `src/api/client.ts`：fetch 封装（baseURL/错误归一化/超时/204 处理）+ `sseUrl`
- [x] `src/api/types.ts`：手写领域类型（projects/workflow/compose/event）
- [x] `src/api/projects.ts`：项目/小说/分集端点
- [x] `src/api/workflowRuns.ts`：创建/查询/推进/暂停/恢复/重跑/审批
- [x] `src/api/composition.ts`：合成端点
- [x] `src/api/index.ts`：聚合导出
- [ ] `pnpm gen:api`：从中台 `/openapi.json` 生成 `types.gen.ts` 替换手写类型

### M0 验收
- [x] `pnpm install` 成功（esbuild 构建脚本经 onlyBuiltDependencies 放行）
- [x] `pnpm typecheck` 通过（tsc -b --noEmit 零错误）
- [x] `pnpm dev` 启动（http://localhost:5173）

---

## M1 · 闭环（真实数据链路）🔄

### M1-1 实时与数据 hooks
- [x] `src/hooks/useEventStream.ts`：EventSource 封装 + 5 类事件 + 断线指数退避重连 + 卸载清理
- [x] `src/hooks/queries.ts`：TanStack Query hooks（useProject/useWorkflowRun/mutations）
- [x] `src/app/providers.tsx`：QueryClientProvider + MotionConfig + Router
- [x] `src/app/router.tsx`：路由表

### M1-2 最小闭环页面（朴素版）
- [x] `src/lib/utils.ts`：cn 合并 + 状态色映射
- [x] `src/components/`：ui.tsx（Button/Card/StatusPill/Field/Input/ErrorText）+ AppLayout
- [x] `src/pages/ProjectsPage.tsx`：项目列表/新建
- [x] `src/pages/ProjectDetailPage.tsx`：小说导入 + 分集规划 + 建工作流
- [x] `src/pages/RunPage.tsx`「导演台」：阶段列表 + 推进/暂停/恢复 + 审批 + 实时事件流
- [x] `src/pages/ComposePage.tsx`：触发合成 + 展示成片
- [x] `src/main.tsx`：挂载

### M1 验收
- [ ] 建项目 → 规划 → 建工作流 → 推进 → 审批 → 合成，真实中台全链路跑通（待中台启动联调）
- [x] SSE 实时刷新运行状态，断线自动恢复（已实现指数退避重连）
- [x] 无白屏崩溃；接口错误有可读提示（ErrorText 归一化）
- [x] `pnpm build` 通过（1992 模块，gzip 129KB）

---

## M2 · 导演台（核心体验 + 动效注入）⏳

### M2-1 动效工程底座
- [ ] `src/lib/motion.ts`：variants + transition 预设集中管理（即时/进出/转场/庆典四档）
- [ ] 确认 `<MotionConfig reducedMotion="user">` 全局接管降级
- [ ] 约定重动效仅用 `transform`/`opacity`，AnimatePresence 处理增删

### M2-2 领域组件 + 标志动效
- [ ] `StageTimeline`：胶片阶段时间线，状态机配色 + **卷片推进 FilmRoll**
- [ ] `StageStage`：阶段舞台（产出银幕 + 操作坞），主按钮鑠金辉光
- [ ] `ProgressPulse`：进行中**脉冲心跳 Pulse**（1.6s 呼吸）
- [ ] `LiveEventStream`：实时事件河 + **实时流光 LiveStream**（从 RunPage 抽组件）
- [ ] `ApprovalCurtain`：**门帘审批 Curtain** 抽屉（替换 M1 朴素审批块）
- [ ] `ShotCard`：分镜墙镜头卡（景别/时长/连续性徽标）
- [ ] `CandidateGallery`：多候选画廊 + **聚光锁定 Spotlight** 择优（⚠️ 依赖后端候选端点）
- [ ] `ContinuityPanel`：连续性巡检面板 + **温柔脉纹 RippleWarn**（⚠️ 依赖后端连续性端点）

### M2-3 页面
- [ ] `/runs/:id`「导演台」升级：三栏布局（时间线 / 舞台 / 事件+巡检），接入动效组件
- [ ] `/runs/:id/storyboard`「分镜墙」：瀑布网格 + 共享元素转场放大 + 多候选择优
- [ ] `src/api/shots.ts`（`/shots/{id}/steps/{step}/rerun`）+ `src/api/artifacts.ts`（`/artifacts/{id}/lock`）

### M2 验收
- [ ] 推进阶段触发卷片动效；进行中脉冲呼吸；SSE 抵达划过流光
- [ ] 连续性告警以脉纹温柔提示，不弹窗打断
- [ ] 多候选择优触发聚光锁定，落选退色后移
- [ ] `prefers-reduced-motion` 开启后所有位移降级为透明度过渡

---

## M3 · 治理与知识 ⏳

### M3-1 角色圣殿 `/characters`
- [ ] `CharacterBible`：视觉圣经卡（参考图/服装/声纹分区）
- [ ] 锁定视觉身份 → 聚光锁定 + 鑠金封印 + 恒定微辉光
- [ ] ⚠️ 后端补 `/characters` 端点前，先经 `/change-sets`（update_visual_bible / update_character_profile）迂回

### M3-2 知识档案馆 `/knowledge`
- [ ] `src/api/knowledge.ts`：knowledge-sources/ingest/upload/approve + knowledge-search + keyword 检索
- [ ] `src/api/imageKnowledge.ts`：image-assets/approve/image-search/failure-case-images/image-references
- [ ] `src/api/videoKnowledge.ts`：video-assets/approve/video-segment-search/video-references
- [ ] 三模态分区 UI（文本/图片/视频）+ 统一检索调试台
- [ ] `ProvenanceBadge`：版权/敏感性源征徽章；失败图复盘低饱和区

### M3-3 模型驾驶舱 `/governance`
- [ ] `src/api/governance.ts` + `modelGovernance.ts` + `modelTrials.ts` + `models.ts`
- [ ] `ModelCompareChart`：质量×成本气泡图（visx/Recharts）+ 霓青数据流
- [ ] 调用点列表与绑定（list-call-points / put-binding）
- [ ] 统计/评分卡/对比（stats/scorecards/compare）+ 择优切换（select-default）
- [ ] 金样例创建/回放（golden-cases/replay）+ Prompt A/B（prompt-ab-tests）
- [ ] 批量试用（model-trials run/score/select）+ 模型探活（models/probe）

### M3-4 审片室 `/change-sets`
- [ ] `src/api/changeSets.ts`：提案/审批/驳回/应用/详情
- [ ] Agent 提案列表（高风险绋红边）+ 门帘审批 + 决策留痕时间线

### M3-5 质量评测台（嵌入分镜墙/审片室）
- [ ] `src/api/qualityReviews.ts`：提交质量评分（POST /quality-reviews）
- [ ] 评分卡可视化组件

### M3-6 治理后台 `/admin`「权限与审计」
- [ ] `src/api/access.ts`：用户创建 + read-knowledge/admit-production/approve/lock + audit-logs
- [ ] 用户管理 + RBAC 角色分配 UI
- [ ] 受治理动作触发面板
- [ ] 审计日志查询（按 target_type/target_id 过滤）

### M3 验收
- [ ] 角色锁定后普通生成不可覆盖（前端禁用并提示）
- [ ] 知识三模态检索均可用，结果带引用源征，审核态色温区分
- [ ] 模型对比图可交互；切换默认模型走聚光确认；金样例/AB/探活可操作
- [ ] 权限不足操作前端隐藏或禁用；审计日志可查可溯

---

## M4 · 艺术化（沉浸与庆典）⏳
- [ ] 首映厅 `/runs/:id/compose`「CinemaPlayer」升级：全屏影院模式、四周熄灯、版本换片
- [ ] **粒子成片 Confetti·Cinematic**：工作流完成 / 发布打包庆典动效
- [ ] 总览仪表盘 `/`「调度台」：胶片轮播 + 全局事件河
- [ ] 微噪点（Film Grain）底纹、辉光系统统一打磨
- [ ] 逐帧错落入场（Stagger 40ms）全量列表应用
- [ ] 字体音阶、玻璃拟态景深终校

### M4 验收
- [ ] 7 大标志动效全部上线且语义一致
- [ ] 成片完成有情绪奖赏的庆典时刻
- [ ] 整体视觉达到"数字片场"质感，截图可作宣发素材

---

## M5 · 加固与上线 ⏳

### M5-1 质量
- [ ] 单元测试（Vitest）：API 客户端、hooks、纯函数
- [ ] 组件测试（Testing Library）：StageTimeline / ApprovalCurtain 等关键交互
- [ ] E2E（Playwright）：覆盖 M1 最小闭环主干用例
- [ ] 全局错误边界 + Query 错误/加载/空态统一组件

### M5-2 性能预算
- [ ] 首屏 < 2.5s；路由级代码分割（lazy + Suspense）
- [ ] 动效维持 60fps（DevTools Performance 抽测）
- [ ] 成片预览/大图懒加载 + 骨架屏
- [ ] 打包体积监控（rollup-plugin-visualizer）

### M5-3 无障碍
- [ ] 文本对比度 ≥ 4.5:1 全量校验
- [ ] 键盘可达 + 霓青焦点环可见
- [ ] `prefers-reduced-motion` 全局生效复核
- [ ] ARIA 语义（Radix 底座 + 自定义组件补全）

### M5-4 部署
- [ ] 生产构建；FastAPI `StaticFiles` 托管或独立静态部署二选一
- [ ] 环境变量与 CORS 生产配置
- [ ] CI：lint + test + build 流水线

---

## 跨里程碑 · 后端接口缺口（附录 A · 缺口 A）⚠️
> 中台领域层已实现但 REST 层未暴露，阻塞 M2/M3 对应页面，需推动后端补端点：
- [ ] `/characters`：角色 CRUD + 视觉身份锁定（阻塞 M3-1 角色圣殿；迂回：change-sets）
- [ ] `/candidate-sets`：候选集查询 + 择优选择（阻塞 M2-2 CandidateGallery；迂回：change-sets attach + artifacts lock）
- [ ] `/continuity-reports`：连续性报告查询（阻塞 M2-2 ContinuityPanel；暂无直连，只能经阶段产出感知）

## 跨里程碑 · 后端接口缺口（缺口 B · 经核对源码新增）✅
> 已逐一比对 `src/manju/interfaces/api/projects.py` 与前端调用，附录 A 误标「projects 含 `GET /projects/{id}`」，实际原后端仅有 3 个 POST。**本轮已补齐并通过回归测试**：
- [x] `GET /projects/{id}`：`projects.py::get_project`（404 处理复用 `_require_project`）
- [x] `GET /projects`：`projects.py::list_projects`（仓储 `list_all`，按 created_at 倒序）
- [x] `GET /projects/{id}/episodes`：`projects.py::list_project_episodes`（从 Project 聚合读 episodes）
- [x] `GET /workflow-runs`：`workflow_runs.py::list_workflow_runs`（可选 `project_id`/`episode_id` 过滤）
- [x] `GET /artifacts/{id}`：`artifacts.py::get_artifact`

> 落地分层：`ports.py` 协议补 `list_all` → `sqlalchemy_repositories.py` 实现（内存版基类已具备）→ router 补只读端点。新增 8 个回归测试，`pytest` 全套 596 passed/5 skipped。
> 待办（前端）：`ProjectsPage` 改用 `GET /projects` 拉列表；`ProjectDetailPage` 接 `useProject` + `GET /projects/{id}/episodes` 取代内存态。

## 后端协同（接入层配置）
- [ ] 中台 `create_app()` 挂 `CORSMiddleware`（本地靠 Vite proxy 规避，生产必配；已核对 `main.py` 当前**未挂载**）
- [ ] 确认 `/openapi.json` 可访问（供 gen:api）
- [x] 一键重启脚本 `restart.sh`（all/backend/frontend/stop/status；自动建 venv/装依赖/清端口/后台启动 + 日志）

---

## 执行日志
- 2026-06-17：M0-1 全部完成；M0-2 client/types 完成。
- 2026-06-17：M0/M1 全部代码完成。`pnpm install` + `tsc -b --noEmit` 零错误 + `vite build` 成功（1992 模块）+ dev 启动于 5173。修正：esbuild 构建脚本放行、无参 mutation 显式 void 泛型。
- 2026-06-17：按完整 `前端领域实施计划.md` 重建全量 TODO（M0–M5 + 附录 A 接口缺口）。
- 2026-06-17：新增一键重启脚本 `restart.sh`（后端 uvicorn:8000 + 前端 vite:5173，含端口清理/日志/状态）。
- 2026-06-17：逐端点核对中台 17 个 router（58 REST + 1 SSE）。发现**缺口 B**：`projects.py` 无任何 GET 端点，前端 `GET /projects/{id}` 调用悬空；项目/分集/运行列表均缺只读端点。已在缺口 B 记录。
- 2026-06-17：**补齐缺口 B 后端端点**。`ports.py` 三仓储协议补 `list_all`；`sqlalchemy_repositories.py` 实现；新增 `GET /projects`、`GET /projects/{id}`、`GET /projects/{id}/episodes`、`GET /workflow-runs`（可过滤）、`GET /artifacts/{id}`。补 8 个回归测试，`pytest` 全套 **596 passed / 5 skipped**。
- 待办：前端 `ProjectsPage`/`ProjectDetailPage` 接入新增的列表/详情 GET 端点 → 用 `./restart.sh` 起服务做 M1 端到端联调 → 进入 M2 导演台动效。
