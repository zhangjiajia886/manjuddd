# Bug3 TODO List

> 依据 `bug3需求分析.md` 拆解，按落地顺序执行。每完成一项勾选并附验证结论。
> 原则：先搜索再改、改前先读、检查跨文件依赖、根因优先、不加防御性兜底、逐步用 IDE 工具落地。

---

## 诉求 1：图片放大 + 修仙 prompt 预设（低风险）

- [x] **1.1 图片点击页内放大（Lightbox）**
  - 文件：`web/src/pages/ModelTestsPage.tsx`（`MediaPreview` 449-471）
  - 改：图片改为点击弹出全屏遮罩查看大图，ESC / 点遮罩关闭；保留「新标签打开原图」次级入口。
- [x] **1.2 后端 prompt 预设（含修仙）**
  - 文件：`src/manju/application/configuration/model_test_service.py`
  - 改：`ModelTestItem` 新增 `prompt_presets: tuple[str, ...]`；图片类填充修仙/仙侠预设文案，视频/TTS 各补少量。
- [x] **1.3 schema + 前端类型同步**
  - 文件：`src/manju/interfaces/schemas/api_models.py`（`ModelTestItemResponse`）、`src/manju/interfaces/api/models.py`（`_present_model_tests`）、`web/src/api/types.ts`
  - 改：透传 `prompt_presets`。
- [x] **1.4 前端预设快捷标签**
  - 文件：`web/src/pages/ModelTestsPage.tsx`
  - 改：prompt 输入区渲染预设标签，点击填充。
- [x] **1.5 验证**：前端 typecheck 通过；后端 service 输出预设（图片6/视频3/TTS3）；model_test 测试 2 passed。

---

## 诉求 2 层 1：分集落库诊断与修复（中风险）

- [x] **2.1 复现确认**：用户确认 120 集为 bug1 切库前生成，内存态丢失，属预期数据丢失。
- [x] **2.2 双写复核**：`ddd_episodes` 有独立读取路径（`composition.py` 按 episode_id 解析），双写为有意设计、不应删除；落库路径正确，无需改动。
- [x] **2.3 详情页失败态复核**：`ProjectDetailPage.tsx:215-217` 已展示 `生成失败：{error}` + 进度条 + 完成提示，无需改动。
- [x] **2.4 结论**：层 1 无代码改动，用户重跑「按目标集数生成剧集」即可落库显示；「看不到剧本」实质在层 2（剧本正文，见第 6 节）。

---

## 诉求 4 阶段 A：模型目录 + model_id 下拉（中风险）

- [x] **4A.1 内置精选模型目录**
  - 文件：`src/manju/application/configuration/model_test_service.py`
  - 改：`ModelTestItem` 新增 `model_options: tuple[(model_id, label), ...]`；覆盖百炼主流文生图（wanx2.1-t2i-turbo/plus、wanx-v1、flux 等）、视频、TTS。
- [x] **4A.2 run 支持 model_id 覆盖**
  - 文件：同上 `_run_bailian_image` 等 runner + `ModelTestRunInput`
  - 改：入参可携带 `model_id`，透传到 gateway `request.model_id`（缺省回退 item 默认）。
- [x] **4A.3 schema + 前端类型 + 下拉 UI**
  - 文件：`api_models.py`、`api/models.py`、`web/src/api/types.ts`、`web/src/api/modelTests.ts`、`ModelTestsPage.tsx`
  - 改：透传 `model_options`，前端模型卡片内加 `model_id` 下拉，run 提交选中值。
- [x] **4A.4 验证**：typecheck 通过；百炼 8 款/ARK 3 款 model_options 输出正常；model_test 测试 2 passed。

---

## 诉求 4 阶段 B：图生图接线（中风险）

- [x] **4B.1 百炼图生图**：`_submit` 检测 `reference_image` 切 image2image 端点，注入 `base_image_url`；service 层有参考图时固定用图像编辑模型 `wanx2.1-imageedit`。
- [x] **4B.2 即梦图生图**：按「不为不支持模型强造」边界原则，即梦 req_key 图生图形态不明确且未标 supports_reference_image，暂不接线。
- [x] **4B.3 service 层接线**：`_run_bailian_image` 根据 `reference_image_base64` 切图生图；前端参考图文案改为通用（图生图/首帧）。
- [x] **4B.4 验证**：单测确认无参考图走 text2image、有参考图走 image2image 且注入 base_image_url；typecheck 通过；bailian/model_test 测试 7 passed 2 skipped。

---

## 诉求 4 阶段 C：AI 生成 prompt（中风险）

- [ ] **4C.1 后端生成端点**
  - 文件：`src/manju/interfaces/api/models.py`（或新增）、`model_test_service.py`
  - 改：`POST /model-tests/generate-prompt`，用已配置 LLM 把简短意图扩写为绘图/视频 prompt（可多候选）；未配置 LLM 返回明确错误。
- [ ] **4C.2 前端「AI 生成」按钮**
  - 文件：`web/src/api/modelTests.ts`、`web/src/api/types.ts`、`ModelTestsPage.tsx`
  - 改：prompt 输入区加生成按钮，展示候选并填入。
- [ ] **4C.3 验证**：输入关键词生成 prompt 候选并填充。

---

## 诉求 2 层 2 + 诉求 3：剧本正文只读展示（中风险，低优先）

- [ ] **6.1 剧本正文来源确认**
  - 文件：`src/manju/application/workflow/real_stage_executors.py`（`EpisodeScriptLLMStageExecutor`）、workflow run 产出读取
  - 查：`episode_script` 阶段产出如何按项目/剧集关联读取。
- [ ] **6.2 只读展示端点/复用**
  - 改：项目详情页/剧集行从关联 workflow run 的 `episode_script` 阶段产出读取剧本正文并展示（只读，不新建聚合）。
- [ ] **6.3 剧本管理页去占位化（可选）**
  - 文件：`web/src/admin/modules/content/ScriptsPage.tsx`、`menu.ts`
  - 改：若 6.2 打通，剧本管理页展示真实剧本正文，移除 placeholder 标记。
- [ ] **6.4 验证**：有剧本正文的剧集在详情/剧本管理页可见内容。

---

## 全局收尾

- [ ] **typecheck**：前端 `tsc` / 后端 mypy（若配置）。
- [ ] **后端测试**：运行相关测试确保未回归。
- [ ] **验收**：`http://localhost:5173/admin` 逐项手测；`http://localhost:8000` API 抽验。

---

## 边界（不做）
- 不号称动态拉取百炼全部模型（无稳定公开列表 API），以内置可扩充目录落地。
- `EpisodeScript` 独立聚合 + 落库器为中期项，本批次先只读展示。
- 不删除既有数据；双写整改以不破坏现有读取路径为前提。
