# Bug1 需求分析

> 迭代批次：admin/创作台若干问题修复与增强
> 分析日期：2026-07-11
> 分析方法：指差確認（相关文件位置 → 修改点 → 参考逻辑 → 功能分析 → 修改方案）

本批次共 5 项需求，涉及**持久化配置**、**后端接口缺口补齐**、**菜单重构**、**前端展示增强**四类。以下逐项分析根因、影响面与落地方案。

---

## 需求 1：新建项目没有持久化

### 现象
在「项目台 / 项目管理」新建项目后，重启后端进程，项目消失。

### 根因（已定位）
项目创建链路本身**正确**，问题在持久化开关默认关闭：

- 前端 `web/src/pages/ProjectsPage.tsx` → `useCreateProject()` → `POST /projects`，成功后刷新列表。链路无误。
- 后端 `src/manju/interfaces/api/projects.py` `create_project()` 正确执行 `container.uow.projects.add(project)` + `container.uow.commit()`。
- 持久化实现完备：`SQLAlchemyProjectRepository`（`sqlalchemy_repositories.py`）+ `ProjectORM` + `_apply_creative_persistence()`（`container.py`）已支持整条创作域落库（SQLite 兜底 / MySQL）。

**关键**：`src/manju/bootstrap/settings.py`

```python
creative_persistence_enabled: bool = False          # ← 默认关闭
creative_persistence_backend: str = "sqlite"
creative_persistence_sqlite_path: str = "var/creative_store.sqlite3"
```

开关关闭时，`container` 使用进程内 `InMemory*Repository`，重启即丢失。

### 方案
开启创作域持久化开关，使 `_apply_creative_persistence()` 接管 UoW：

- **首选**：通过环境变量 / `.env` 设置 `CREATIVE_PERSISTENCE_ENABLED=true`（或对应 Settings 前缀），本地默认走 SQLite 文件 `var/creative_store.sqlite3`，零额外依赖，重启可恢复。
- 在 `restart.sh` 启动后端时注入该环境变量，保证开发环境默认持久化。
- 验证：新建项目 → `./restart.sh backend` → 列表仍在。

### 影响面
- 一旦开启，projects/episodes/workflow_runs/artifacts/storyboards/characters/novels/compose 等**全链路**同时落库，行为一致性提升。
- 内存态与持久化态在角色仓储等处存在接口差异（`container._lookup_character` 已处理回退），开启后角色一致性注入等能力自然可用。

---

## 需求 2：剧本管理 —— 后端缺口·占位

### 现状
- 无 `scripts.py` 路由，无 `EpisodeScript` REST 端点。
- 前端 `web/src/admin/modules/content/ScriptsPage.tsx` 为 `PlaceholderPage` 占位。
- 菜单 `menu.ts` 中 `scripts` 标记 `status: "placeholder"`。

### 结论
确认为后端缺口，**本批次保持占位**（用户已认可）。仅需确保占位页信息准确、菜单状态标记正确，不做后端建模。

---

## 需求 3：角色管理 —— 展示所有项目的角色，用项目做区分

### 现状
- 无 `characters.py` 路由（后端缺口）。
- **但领域与持久化已就绪**：`domain/character.py`（Character 聚合 + 视觉圣经/参考图/服装/声纹）、`CharacterORM`（`orm_models.py`，含 `project_id` 索引）、`SQLAlchemyCharacterRepository`（`normalized_repositories.py`，已有 `add/get/list_for_project`）。
- 缺 `list_all()`（跨项目全量）与内存态仓储；角色仓储仅在持久化 UoW 挂载。
- 前端 `CharactersPage.tsx` 为占位页。

### 方案
补齐一个**只读为主**的角色接口 + 前端页面：

**后端**
- 新增 `src/manju/interfaces/api/characters.py`：
  - `GET /characters`：全量列表，支持 `?project_id=` 过滤。
  - `GET /characters/{id}`：角色详情。
- 仓储补 `list_all()`（跨项目）；`characters.py` 依赖持久化 UoW（需求 1 开启后可用）。
- 定义 `CharacterResponse`（id / project_id / name / role / 视觉身份状态 / 是否有视觉圣经 / 参考图数 / 服装数 / 声纹）。

**前端**
- 新增 `web/src/api/characters.ts` 客户端 + `CharactersPage` 真实页面。
- **按项目分组展示**（用户明确要求）：顶部项目筛选下拉（全部 / 具体项目），列表以「所属项目」列区分；或分组卡片。
- 依赖项目列表 `GET /projects` 做项目名映射。

### 依赖
需求 1 的持久化开启是前提（角色仓储仅持久化态提供）。

---

## 需求 4：场景 / 道具 / 镜头 —— 各自独立菜单

### 现状
- **场景 Scene**：非独立聚合，是 `domain/storyboard.py` 中 Storyboard 下的值对象（location / time_of_day / characters）。无独立 API。
- **道具 Prop**：**完全无聚合**，`PropsPage` 占位。
- **镜头 Shot**：属于 Storyboard，仅有 `POST /shots/{id}/steps/{step}/rerun`（单镜重跑），无列表端点。前端 `shots` 页只读 + 重跑，且当前菜单名为「场景/镜头管理」合并项。

### 用户诉求
「场景和道具和镜头 同角色一样，单独做一个菜单」——三者拆成三个独立菜单项，像角色一样以项目区分展示。

### 方案（分层落地）
**镜头（可实现，只读）**
- 后端补 `GET /storyboards?project_id=` 或 `GET /projects/{id}/shots`，从 Storyboard 聚合展开镜头列表（跨项目/按项目）。
- 前端「镜头管理」独立菜单，按项目分组只读展示 + 保留单镜重跑。

**场景（可从 Storyboard 派生，只读）**
- 后端从 Storyboard 的 scenes 聚合派生 `GET /scenes?project_id=`。
- 前端「场景管理」独立菜单，只读展示 location / time_of_day / 出场角色。

**道具（后端缺口，保持占位）**
- 无 Prop 聚合，独立菜单但页面为占位（标注需领域建模）。

**菜单重构**（`menu.ts`）
- 内容管理组：小说 / 项目 / 剧本(占位) / 角色 / **场景** / **镜头**。
- 道具从「资源库」组独立为菜单项（占位）。
- `shots` 原「场景/镜头管理」拆分为「场景管理」与「镜头管理」两项。

### 优先级
镜头/场景依赖 Storyboard 数据与需求 1 持久化；道具纯占位。建议镜头 > 场景 > 道具占位。

---

## 需求 5：模型测试增加图片产出 —— 表格化 + 图片直显 + JSON 折叠

### 现状
`web/src/pages/ModelTestsPage.tsx` 执行测试后，结果仅以 `<pre>{JSON.stringify(response_snapshot)}</pre>` 平铺展示，图片 URL/base64 混在 JSON 里，不直观。

### 后端产出结构（已确认，无需改后端）
`ModelTestRunResponse.response_snapshot`（`model_test_service.py`）按供应商含：
- 百炼图片：`image_urls`（URL 数组）
- 即梦图片：`image_urls` 或 `binary_data_base64`（base64）
- Fish TTS：`audio_base64`
- ARK 视频：`video_url`

### 方案（纯前端）
改造 `ModelTestsPage` 结果区：
- **表格形式**展示测试结果（模型 / 状态 / 耗时 / 产出预览 / 操作）。
- **图片直接渲染**：从 `image_urls` 渲染 `<img>`；`binary_data_base64` 转 `data:` URL 渲染；音频渲染 `<audio>`；视频渲染 `<video>` 或链接。
- **JSON 折叠**：`response_snapshot` 原文保留，默认隐藏，点击「查看 JSON」展开（`<details>` 或弹层）。
- 提取产出识别工具函数（image / audio / video / other），保证类型安全。

### 影响面
纯前端改动，零后端依赖，风险最低，可优先落地。

---

## 落地顺序建议

| 序 | 需求 | 类型 | 依赖 | 风险 |
|----|------|------|------|------|
| 1 | 需求 5 模型测试图片展示 | 纯前端 | 无 | 低 |
| 2 | 需求 1 项目持久化 | 配置 + 脚本 | 无 | 低 |
| 3 | 需求 3 角色管理 | 前后端 | 需求 1 | 中 |
| 4 | 需求 4 镜头/场景菜单 | 前后端 | 需求 1 | 中 |
| 5 | 需求 2 剧本 / 需求 4 道具 | 占位确认 | 无 | 低 |

## 不做 / 边界
- 不新建 Prop、EpisodeScript 领域聚合（后端缺口，保持占位）。
- 不改动模型测试后端产出结构。
- 角色/场景/镜头本批次以**只读展示 + 项目区分**为目标，不做完整 CRUD。
