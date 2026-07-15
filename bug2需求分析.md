# Bug2 需求分析

> 迭代批次：bug2 —— 占位确认、持久化回归修复、模型测试中心重构
> 分析日期：2026-07-11
> 分析方法：指差確認（相关文件位置 → 修改点 → 参考逻辑 → 功能分析 → 修改方案）

本批次 4 项：2 项占位确认（无需改动），1 项**回归 Bug 修复**（bug1 引入），1 项**大型功能重构**（模型测试中心）。

---

## 需求 1：剧本管理 —— 后端缺口·占位

### 现状
- 无 `scripts.py` / `EpisodeScript` REST 端点。
- 前端 `web/src/admin/modules/content/ScriptsPage.tsx` 为 `PlaceholderPage`，菜单 `menu.ts` 标 `status: "placeholder"`。

### 结论
确认后端缺口，**保持占位**（与 bug1 一致，用户已认可）。本项无需改动。

---

## 需求 2：小说管理之前有一个小说，现在没了 —— 回归 Bug（bug1 引入）

### 现象
bug1 之前小说管理页有 1 部小说，bug1 之后消失。

### 根因（已定位并实测确认）
**这是 bug1「开启创作域持久化」引入的读取源切换回归，数据未丢失。**

关键在 `src/manju/interfaces/api/container.py` 的装配逻辑：

```python
# _apply_creative_persistence 成功时，小说域被一并接管，跳过旧的小说域单独装配
if not _apply_creative_persistence(_container):
    _apply_novel_persistence(_container)
```

- **bug1 前**：`creative_persistence_enabled=False` → `_apply_creative_persistence()` 返回 `False` → 执行 `_apply_novel_persistence()`，小说从 **`var/novel_store.sqlite3`** 读取（用户的小说在此）。
- **bug1 后**：`restart.sh` 注入 `CREATIVE_PERSISTENCE_ENABLED=true` → `_apply_creative_persistence()` 返回 `True` → **跳过** `_apply_novel_persistence()`，小说改从 **`var/creative_store.sqlite3` 的 `ddd_novels` 表** 读取，而该表为空。

### 实测证据
```
var/novel_store.sqlite3     → novels: 1 row          （用户的小说在这里）
var/creative_store.sqlite3  → ddd_novels: 0 rows     （新库，空）
```
数据**没丢**，只是读取源从旧库切到了新空库。

### 方案（三选一，倾向 A）

**方案 A（推荐）：一次性迁移旧小说到创作域库**
- 写一个迁移脚本/一次性逻辑，把 `var/novel_store.sqlite3` 的 `novels` / `novel_analyses` 读出，写入 `var/creative_store.sqlite3` 的 `ddd_novels` / `ddd_novel_analyses`。
- 迁移后旧小说在创作域库可见，且与新建项目/角色同库、同事务边界，架构统一。
- 一次性操作，可逆（旧库保留不动）。

**方案 B：创作域持久化沿用 MySQL 后端**
- 若旧数据实际在 MySQL（需确认 `.env.local` 的 `novel_persistence_backend`），把 `creative_persistence_backend` 也设为 `mysql`，两域同库，小说自然可见。
- 依赖 MySQL 可用；本地无 MySQL 时不适用。

**方案 C：装配顺序调整（不推荐）**
- 让 novel 域仍走独立装配。但会破坏 bug1「整链路同库、跨聚合同事务」的设计初衷，且 projects 与 novels 分处两库，`novel_id` 外键校验割裂。属事后补丁，放弃。

### 影响面
- 方案 A 是数据迁移，只读旧库、写新库，不删旧库，安全可逆。
- 迁移需覆盖 novels 正文 + 分析报告；向量索引旧库为 0 行，无需迁移。

---

## 需求 3：道具管理 —— 后端缺口·占位

### 现状
- 无 `Prop` 领域聚合，`web/src/admin/modules/assets/PropsPage.tsx` 占位（bug1 已拆为独立菜单项）。

### 结论
确认后端缺口，**保持占位**。本项无需改动。

---

## 需求 4：重构模型测试中心（大型功能）

### 诉求拆解
> 每个模型测试要有参考图、prompt、结果管理、历史测试管理。切换不同模型，前端针对模型特色显示各种参数。

拆为 4 个能力点：
1. **自定义 Prompt**：测试时可输入 prompt，而非写死。
2. **参考图**：图片/视频类模型可上传参考图（图生图/图生视频）。
3. **结果管理**：单次测试结果结构化留存、可回看（延续 bug1 的图片直显 + JSON 折叠）。
4. **历史测试管理**：多次测试记录列表，可回看历史产出与参数。
5. **按模型显示差异化参数**：切换模型时，前端按该模型特色渲染参数表单（尺寸/数量/采样步数/时长/音色等）。

### 现状（后端）
`src/manju/application/configuration/model_test_service.py`：
- `run(item_id)` **写死 prompt**（如 `"一只蹲坐在书桌上的黑猫，电影感，写实"`），无入参。
- 无参考图、无参数、无历史留存（每次调用即弃）。
- 支持模型：Fish TTS、SouthGrid TTS、百炼图片、即梦图片、ComfyUI（未支持）、ARK 视频。

### 现状（前端）
`web/src/pages/ModelTestsPage.tsx`（bug1 已改表格化）：
- 点「执行测试」直接调 `POST /model-tests/{item_id}/run`，无参数输入。
- 结果存于组件内存 `results` state，刷新即丢，无历史。

### 方案（前后端）

**后端**
1. **`run` 接受入参**：新增 `ModelTestRunRequest`（`prompt?`、`reference_image_base64?`、`params?: dict`）。各 gateway 的 `payload` 从写死改为读取入参，缺省回退默认值（保持向后兼容）。
2. **参数元数据**：`ModelTestItem` 增加 `param_schema`（字段名/类型/默认值/可选项），前端据此渲染差异化表单。例如：
   - 图片：`size`（可选项 1024x1024 等）、`n`（数量）。
   - 视频：`duration_sec`、`ratio`。
   - TTS：`voice`（音色）、`speed`。
3. **参考图**：图片/视频类 gateway 支持 `reference_image`（base64），映射到各家「图生图/图生视频」入参（能力缺失的模型标注不支持）。
4. **历史留存**：新增 `ModelProbeResult`/复用现有 `ddd_model_probe_results` 表（若结构契合），或容器级内存 store 起步 → 后续落库。记录：item_id、prompt、params、参考图指纹、结果快照、耗时、时间。新增 `GET /model-tests/{item_id}/history`。

**前端**
- `ModelTestsPage` 重构为「测试工作台」：
  - 模型选择/展开后，渲染该模型的**参数表单**（依 `param_schema`）+ prompt 输入 + 参考图上传（支持的模型才显示）。
  - 「执行测试」带参数提交。
  - 结果区延续图片直显 + JSON 折叠。
  - **历史面板**：按模型列出历次测试（时间/prompt/结果缩略），点击回看。

### 分层落地建议
- **阶段 1**：后端 `run` 支持 prompt 入参 + 前端 prompt 输入（打通自定义链路）。
- **阶段 2**：`param_schema` + 前端差异化参数表单。
- **阶段 3**：参考图上传 + gateway 图生图/图生视频接线。
- **阶段 4**：历史留存（先内存后落库）+ 历史面板。

### 影响面
- 后端 `run` 改入参需保持缺省兼容（不传即用默认 prompt），避免破坏现有调用。
- 参考图 base64 走已有上传约定（与图片/视频资产页一致）。
- 历史落库涉及新表/新仓储，风险中等，建议先内存态验证交互再落库。

---

## 落地顺序建议

| 序 | 需求 | 类型 | 风险 |
|----|------|------|------|
| 1 | 需求 2 小说回归修复（迁移旧小说） | 数据迁移 | 低（只读旧库/写新库，可逆） |
| 2 | 需求 4 模型测试中心重构 | 前后端大改 | 中高（分 4 阶段） |
| 3 | 需求 1 剧本 / 需求 3 道具 | 占位确认 | 无（不改动） |

## 不做 / 边界
- 不新建 Prop、EpisodeScript 聚合（保持占位）。
- 需求 2 不删除旧 `novel_store.sqlite3`（保留兜底）。
- 需求 4 参考图仅接线各家已支持的图生图/图生视频能力，不为不支持的模型强造。
