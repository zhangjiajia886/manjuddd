# Bug3 需求分析

> 迭代批次：bug3 —— 模型测试体验增强、剧本持久化诊断、剧本/道具占位确认、模型测试能力扩展
> 分析日期：2026-07-11
> 分析方法：指差確認（相关文件位置 → 修改点 → 参考逻辑 → 功能分析 → 修改方案）

本批次 4 项：1 项**前端体验增强 + 测试用例扩充**（诉求 1），1 项**持久化诊断 + 修复**（诉求 2，已实测定位根因），1 项**占位确认**（诉求 3），1 项**大型能力扩展**（诉求 4，含图生图 / 生成 prompt / 模型目录）。

---

## 诉求 1：模型生成图片可点击放大 + prompt 提供更多测试案例（带修仙）

### 现状
- `web/src/pages/ModelTestsPage.tsx` 的 `MediaPreview`（约 449-471 行）：图片用 `<a href target="_blank">` 包裹缩略图，点击是**在新标签页打开原图 URL**，并非页内放大（lightbox）。
- prompt：后端 `src/manju/application/configuration/model_test_service.py`
  - `_DEFAULT_IMAGE_PROMPT = "一只蹲坐在书桌上的黑猫，电影感，写实"`（单条写死）
  - `_DEFAULT_VIDEO_PROMPT`、`_DEFAULT_TTS_TEXT` 同为单条。
- 前端 prompt 输入框仅有一个空白输入 + 缺省提示，无「预设案例快捷填充」。

### 结论 / 方案
1. **图片点击放大**：`MediaPreview` 图片改为页内 Lightbox（点击弹出全屏遮罩查看大图，ESC / 点遮罩关闭），保留「新标签打开原图」作为次级入口。纯前端改动，低风险。
2. **prompt 测试案例（含修仙）**：
   - 后端 `ModelTestItem` 增加 `prompt_presets: tuple[str, ...]`（按品类给一组预设，图片类主推**修仙/仙侠**主题）。
   - `ModelTestItemResponse` / 前端类型同步新增 `prompt_presets`。
   - 前端 prompt 输入区渲染「预设案例」快捷标签，点击填充到输入框。
   - 修仙类候选文案示例：
     - 「青衣少年御剑破云，脚踏飞剑穿行于云海仙山之间，仙气缭绕，国风水墨，电影级光影」
     - 「古装女修盘膝于灵泉之上参悟，周身金色符文流转，丹田灵光乍现，唯美仙侠，超写实」
     - 「上古洞府深处，一柄古剑悬于石台，剑身雷纹涌动，紫气东来，暗调氛围，高细节」

---

## 诉求 2：项目详情看不到生成的 120 集剧本 —— 持久化诊断（已实测定位）

### 现象
用户在项目管理点「详情」，看不到之前生成的 120 集剧本，怀疑没有持久化。

### 实测证据（`var/creative_store.sqlite3`）
```
ddd_projects            2 rows
ddd_episodes            0 rows      ← 剧集独立表为空
ddd_workflow_runs       0 rows
ddd_storyboards         0 rows

项目《仙壶》: total_episodes = 120, episodes_json = []   ← 目标 120 集，实际 0 集落库
项目《持久化测试项目》: total_episodes = 12, episodes_json = []
```

### 根因（两层缺口）

**层 1 —— 分集列表（Episode：标题 + 集尾钩子）未落库**
- 数据链路：`GET /projects/{id}/episodes`（`src/manju/interfaces/api/projects.py:99-104`）直接读 `project.episodes`，即 `ddd_projects.episodes_json`。
- 落库路径：`start_episode_plan_job` 的 `_apply_plan`（`projects.py:312-325`）在后台线程内 `replace_episodes_from_suggestions` + `uow.projects.add` + `uow.episodes.add` + `commit`。
- 但 `episodes_json=[]` 且 `ddd_episodes=0`，说明**该后台任务从未成功提交到当前创作域库**。最可能原因（需向用户确认复现）：
  - (a) 120 集是在 bug1「切换创作域持久化」**之前**生成的（当时剧集仓储为进程内内存态），重启后内存态丢失；切库后新库自然为空。
  - (b) 任务执行中途失败（LLM 分批调用报错 → `JobStatus.FAILED`），未落库。
- **双写澄清（复核后修正）**：`Project` 聚合把 episodes 内嵌进 `episodes_json`（供项目详情列表 `GET /episodes` 读取），同时 `ddd_episodes` 表 `uow.episodes.add` 供**按 episode_id 单点查询**（`composition.py:_resolve_novel_id` / `_episode_of` 用 `uow.episodes.get` 解析 episode→project→novel）。二者各有读取用途，**双写为有意设计，不应删除**；`_apply_plan` 中两者在同一 `uow.commit()` 内一致落库，落库路径本身正确。

**层 2 —— 剧本正文（EpisodeScript beats）无持久化聚合、无展示端点**
- `EpisodeScript`（`src/manju/domain/story.py:94-145`）承载单集**剧本正文（beats 节拍）**，由工作流 `episode_script` 阶段 `EpisodeScriptLLMStageExecutor`（`real_stage_executors.py`）生成。
- 但该产出仅写入 workflow run 的 `output_snapshot["result"]`，**没有独立 `EpisodeScript` 仓储持久化**（对比 `storyboard` 有落库器注入），也**没有 REST 端点**可按项目/剧集查询剧本正文。
- 前端 `ProjectDetailPage.tsx` 仅展示剧集**标题 + 状态**，从不拉取/展示剧本正文。
- 所以「看不到 120 集的剧本」= 剧集列表本身为空（层 1） + 即使有剧集也无正文可看（层 2）。

### 方案

**修复 A（层 1）—— 结论：无需改代码**
- **用户已确认**：120 集是 bug1 切库前生成的，当时剧集为进程内内存态，重启+切库后内存丢失、新库为空，属**预期数据丢失**。
- 复核代码：落库路径（`_apply_plan` 双写在同一 commit）正确；详情页失败态**已具备**（`ProjectDetailPage.tsx:215-217` 展示 `生成失败：{error}`，另有进度条与完成提示）。
- **动作**：用户在项目详情页「按目标集数生成剧集」重跑一次即可正确落库并显示。本层无代码改动。

**修复 B（层 2，剧本正文可见，中风险）**
- 短期（推荐先做）：项目详情页/剧集行支持从**关联 workflow run 的 `episode_script` 阶段产出**读取并展示剧本正文（只读展示，不新建聚合）。
- 中期（可选，工作量大）：为 `EpisodeScript` 建独立仓储 + 落库器（参照 storyboard），并加 `GET /projects/{id}/episodes/{episode_id}/script` 端点。**本批次不强推**，先做短期只读展示。

### 影响面
- 修复 A 触及 `projects.py` 落库路径与 repo 双写，需回归分集生成 → 落库 → 列表可见闭环。
- 修复 B 短期方案只读，风险低；中期建聚合属较大改动，单列 todo 低优先。

---

## 诉求 3：剧本管理后端缺口·占位「还是空的」

### 现状
- 与 bug2 一致：无 `EpisodeScript` REST 端点，`web/src/admin/modules/content/ScriptsPage.tsx` 为 `PlaceholderPage`。
- 用户反馈「还是空的」= 确认占位现状，且与诉求 2 层 2 同源（剧本正文无持久化/无端点）。

### 结论
本项与诉求 2 层 2 合并推进：若诉求 2 落地「剧本正文只读展示 / EpisodeScript 端点」，剧本管理页即可从占位升级为真实数据视图。**本批次先做只读展示打通，剧本管理页去占位化列入低优先。**

---

## 诉求 4：模型测试为何没有图生图、生成 prompt，百炼几百个模型做到列表里

### 诉求拆解 → 3 个能力点

**能力 1：图生图（image-to-image）**
- 现状：`ModelTestRunInput` 已有 `reference_image_base64` 字段，前端也已能上传参考图（`ModelTestsPage.tsx:242-246`）。
- 缺口：**后端百炼图片网关未消费参考图**。`BailianImageGateway._submit`（`bailian_adapter.py:208-227`）只走 `text2image/image-synthesis`，`input` 仅含 `prompt`，未接图生图。
- 方案：
  - 百炼图生图需改调 `image2image` 类端点（或对应模型 `input` 携带 `base_image_url` / `ref_img`）。DashScope 图生图入参通常要求**可访问的图片 URL 或 base64**。
  - `_run_bailian_image` 检测 `run_input.reference_image_base64` 存在时，切换到图生图入参构造；无参考图时维持 text2image。
  - 即梦（`JimengImageGateway`）同理按其图生图入参接线（能力缺失则明确标注不支持）。

**能力 2：生成 prompt（AI 扩写/生成提示词）**
- 现状：无。
- 方案：新增「AI 生成 prompt」动作——用已配置的 LLM provider（复用 `container.llm_provider_factory` / `ModelGateway`）把用户的简短意图扩写为高质量绘图/视频 prompt。
  - 后端：新增 `POST /model-tests/generate-prompt`（入参：category、简短意图/关键词；出参：扩写后的 prompt，可返回多条候选）。
  - 前端：prompt 输入区加「AI 生成」按钮，点选候选填入。
  - 依赖 LLM provider 已配置，否则返回明确错误。

**能力 3：百炼几百个模型做到列表里**
- 现状：`list_items` 里百炼图片仅 1 个硬编码 item（`image.bailian`）。
- 事实澄清：百炼 / DashScope **无「一把梭列出全部可用模型」的稳定公开 REST**（模型由官方文档分类列举，且账号权限各异）。因此「做到列表里」的可行实现是——
  - 内置一份**精选模型目录**（按品类：文生图 / 图生图 / 视频 / TTS 等，含 `model_id` + 展示名 + 支持能力），供测试时选择具体 `model_id`。
  - `ModelTestItem` 增加 `model_options: tuple[(model_id, label), ...]`，前端在模型卡片内提供 `model_id` 下拉，`run` 时把选中的 `model_id` 透传到 gateway。
  - 优先覆盖百炼主流：`wanx2.1-t2i-turbo`、`wanx2.1-t2i-plus`、`wanx-v1`、`flux-*` 等文生图，及图生图 / 视频代表模型。清单可迭代扩充，而非号称「全部几百个」。
- 影响面：`run` 需允许覆盖 `model_id`（当前 gateway 用 `request.model_id`，服务层写死 item 的 `model_id`），改为可被入参覆盖。

### 分层落地建议（诉求 4）
- 阶段 A：模型目录 + `model_id` 可选下拉（覆盖百炼主流文生图/视频/TTS）。
- 阶段 B：图生图接线（百炼 + 即梦，检测参考图切换端点）。
- 阶段 C：AI 生成 prompt（新端点 + 前端按钮）。

---

## 落地顺序建议

| 序 | 诉求 | 类型 | 风险 |
|----|------|------|------|
| 1 | 诉求 1 图片放大 + 修仙 prompt 预设 | 前端 + 少量后端 | 低 |
| 2 | 诉求 2 层 1 分集落库诊断修复 + 详情页失败可见 | 后端 + 前端 | 中 |
| 3 | 诉求 4 阶段 A 模型目录 + model_id 下拉 | 前后端 | 中 |
| 4 | 诉求 4 阶段 B 图生图接线 | 后端为主 | 中 |
| 5 | 诉求 4 阶段 C AI 生成 prompt | 前后端 | 中 |
| 6 | 诉求 2 层 2 剧本正文只读展示（并解诉求 3） | 前后端 | 中 |

## 不做 / 边界
- 不号称「动态拉取百炼全部几百个模型」——以内置精选目录 + 可扩充清单落地（无稳定公开列表 API）。
- 诉求 2 层 2 的 `EpisodeScript` 独立聚合 + 落库器为中期项，本批次先做只读展示。
- 不删除任何既有数据；分集双写一致性以「不破坏现有读取路径」为前提整改。
