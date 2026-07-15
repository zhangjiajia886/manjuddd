# 漫剧后台管理 · 任务清单（todolist）

> 依据：`admin实施计划.md`（§A 需求内嵌、§2 M0 骨架、§4 逐菜单节点实施方案）。
> 图例：`[ ]` 待办 · `[~]` 进行中 · `[x]` 完成 · ✅ 可完整落地 · 🟡 部分/只读 · ⛔ 后端缺口先占位。
> 交付顺序：M0 骨架 → M1 系统管理 → M2 内容管理 → M3 资源库 → M4 生产运行 → M5 模型中心 → M6 质量治理。

---

## M0 · 后台骨架（第一优先，先交付可评审空壳）
- [ ] 依赖增项：`@tanstack/react-table`、`react-hook-form`、`zod`、`recharts`（`web/package.json`）
- [ ] 目录搭建：`web/src/admin/{layout,auth,components,modules,routes.tsx}`
- [ ] `AdminLayout`：Sidebar（A.3 菜单树 + 图标）+ Topbar（当前用户切换 + 全局搜索占位）+ Breadcrumb + Outlet
- [ ] auth 上下文：`useCurrentUser()`（`GET /users` + localStorage）、`usePermissions()`、`<RequirePermission>`、治理 API 注入 `user_id`
- [ ] 路由表 `admin/routes.tsx`：嵌套 AdminLayout，声明 `requiredPermission`，菜单据权限过滤
- [ ] 接入入口：`app/router.tsx` 挂 `/admin/*`，保留现有创作流程路由
- [ ] 通用组件：`DataTable`（分页/排序/筛选/列显隐/批量/CSV）、`ConfirmDialog`、`FormField`(RHF+zod)、`StatusPill` 扩展、空/错/载态
- [ ] OpenAPI 类型：`pnpm gen:api` 生成 `src/api/types.gen.ts`
- [ ] 概览 Dashboard：运营总览卡片（运行中/待审批/失败率/近期成片）+ 待办审批直达
- [ ] 验收：后台可打开、菜单按权限过滤、空壳可路由、确认组件可复用

## M1 · 系统管理
- [ ] 4.6.1 用户与权限 🟡：用户列表（角色/权限）+ 建用户（`GET`/`POST /users`）；改角色/删除标注缺口
- [ ] 4.6.2 审计日志 ✅：列表 + 按 target 过滤（`GET /audit-logs`）
- [ ] 4.6.3 配置中心 ✅：脱敏只读展示（`GET /config`、`GET /runtime-config`），密钥不明文
- [ ] 4.6.4 系统状态 ✅：健康卡片 + 事件监控入口（`GET /health`）

## M2 · 内容管理
- [ ] 4.1.1 小说管理 ✅：迁移 `NovelsPage`/`NovelDetailPage`/`NovelAnalysisPage`/`NovelKnowledgePage` + DataTable 列表 + 详情标签页
- [ ] 4.1.2 项目管理 ✅：迁移 `ProjectsPage`/`ProjectDetailPage` + 集数管理 + 各集生产链路入口
- [ ] 4.1.5 场景/镜头管理 🟡：镜头只读列表（`storyboard-preview`）+ 单镜出图/出视频重跑（`/shots/{id}/steps/{image|video}/rerun`）；编辑类占位
- [ ] 4.1.3 剧本管理 ⛔：占位页（列表/详情布局）+「待后端补 EpisodeScript API」建议卡
- [ ] 4.1.4 角色管理 ⛔：占位页（列表/详情布局）+「待后端补 Character API」建议卡

## M3 · 资源库
- [ ] 4.2.1 图片管理 ✅：图片制品（预览/重跑/锁定/下载）+ 图片知识库（入库/检索/审核态）
- [ ] 4.2.2 视频管理 ✅：视频制品 + 视频知识库 + 合成成片版本
- [ ] 4.2.3 TTS/音频管理 🟡：合成音频制品试听/重跑 + TTS 测试入口聚合；角色声纹待角色 API
- [ ] 4.2.4 道具管理 ⛔：角色服装 + 镜头 costumes 聚合只读 +「待后端补 Prop」建议卡

## M4 · 生产运行
- [ ] 4.3.1 工作流运行 ✅：复用 `RunPage`，运行列表 + 阶段进度 + 审批门 + 阶段重跑 + 乐观锁提示
- [ ] 4.3.2 合成中心 ✅：复用 `ComposePage` + `ProcessAssets`，音频/字幕/合成/成片版本 + 过程资产时间线
- [ ] 4.3.3 成片终审 ✅：成片版本对比 + 终审决策表单（`/final-videos/{id}/review`，注入审阅人）
- [ ] 4.3.4 发布分发 ✅：选成片 + 平台规格生成发布包（`/publish-packages`）+ 时长上限校验反馈
- [ ] 4.3.5 事件流 ✅：SSE 实时进度（`useEventStream`）+ 批量出图/出视频触发入口

## M5 · 模型中心
- [ ] 4.4.1 模型测试 ✅：复用 `ModelTestsPage`
- [ ] 4.4.2 调用点与绑定 ✅：call points 列表 + 改绑默认（确认 + 审计）
- [ ] 4.4.3 批量评测与选优 ✅：试用/评分/选默认（`/model-trials/*`）
- [ ] 4.4.4 治理统计与 AB ✅：成本/耗时/失败率 + 评分卡 + 对比 + 黄金回放 + AB（recharts）

## M6 · 质量治理
- [ ] 4.5.1 质量审查 ✅：11 维评分录入/展示 + 门禁判定（`/quality-reviews`）
- [ ] 4.5.3 失败案例库 ✅：记录/检索/镜头溯源（`/failure-case-images`、`/image-search`）
- [ ] 4.5.4 变更审批 ✅：审批/驳回/应用（`/change-sets/*`，注入审阅人 + 确认 + 审计）
- [ ] 4.5.2 质量门禁配置 ⛔：本地态阈值编辑 + `evaluate_gate` 判定展示；阈值持久化待后端

---

## 通用规范落地（贯穿各里程碑）
- [ ] 列表统一：DataTable 分页/筛选/排序/搜索/列显隐/批量/CSV（后端无服务端分页 → 先客户端分页）
- [ ] 详情统一：标签分区 + 只读/编辑切换 + 字段校验 + 乐观锁冲突提示
- [ ] 危险操作统一：ConfirmDialog 二次确认 + 影响说明 + 审计留痕
- [ ] 状态统一：StatusPill；空/错/载态统一组件；错误展示后端 `detail`

## 待你确认的决策点（阻塞 M0 启动）
- [ ] 同意依赖增项（react-table / rhf+zod / recharts）
- [ ] 后台挂 `/admin/*` 与现有页面并存
- [ ] 接受「用户切换器 + localStorage」过渡鉴权方案（无真实登录）
- [ ] 缺口域（剧本/角色/门禁阈值/道具）先占位，不阻塞主线

## 后端补齐建议（前端占位对应，供后端排期）
- [ ] Character CRUD API（角色设定/参考图/锁定视觉身份）
- [ ] EpisodeScript CRUD API（剧本节拍/台词/锁定）
- [ ] 场景/镜头编辑 API（重排/prompt/挂接/锁定/连续性报告）
- [ ] 质量门禁阈值持久化 API
- [ ] Prop 道具聚合与 CRUD API
- [ ] 各 list 端点服务端分页参数（`page/size`）
- [ ] 鉴权/会话方案（登录态、`/me`、Token/Session），替换 body 传 `user_id`
