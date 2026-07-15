# Bug2 TODO List

> 来源：`bug2需求分析.md`。按风险从低到高执行；每项完成后回勾。

## 需求 2 · 小说回归修复（迁移旧小说到创作域库）
- [x] 编写一次性迁移脚本 `scripts/migrate_novels_to_creative.py`：读旧库 `novels`/`novel_analyses`
- [x] 写入创作域库 `ddd_novels`/`ddd_novel_analyses`（幂等，缺 summary 列自动兼容）
- [x] 保留旧库不动（可逆兜底）
- [x] 验证：重启后 `/novels` 返回原小说《仙葫》+ 分析报告

## 需求 4 · 模型测试中心重构

### 阶段 1：自定义 Prompt 打通
- [x] 后端 `ModelTestRunRequest`（prompt 可选），`run(item_id, run_input)` 读取 prompt
- [x] 各 gateway payload 从写死改为读入参，缺省回退默认（向后兼容）
- [x] `POST /model-tests/{item_id}/run` 接收 body
- [x] 前端 prompt 输入框 + 带参提交

### 阶段 2：差异化参数表单
- [x] `ModelTestItem` 增加 `param_schema`（字段/类型/默认/可选项）
- [x] 图片：size/n（百炼）、width/height（即梦）；视频：ratio（ARK）；TTS：speed
- [x] 前端按 `param_schema` 动态渲染参数表单（select/number/text）
- [x] 参数并入 run 请求

### 阶段 3：参考图
- [x] `ModelTestRunRequest` 增加 `reference_image_base64`
- [x] ARK 视频接线首帧图（图生视频）；仅 `supports_reference_image` 模型开放
- [x] 前端参考图上传（支持的模型才显示）

### 阶段 4：历史测试管理
- [x] 结果留存 store（进程内，每模型上限 50，最新在前）
- [x] 记录：item_id / prompt / params / 参考图标记 / 结果快照 / 耗时 / 时间
- [x] `GET /model-tests/{item_id}/history`
- [x] 前端历史面板（列表 + 回看，含媒体与 JSON）
- [x] 修复容器 model_test_service 未缓存导致历史丢失的问题

## 需求 1 · 剧本管理
- [x] 后端缺口确认，保持占位（不改动）

## 需求 3 · 道具管理
- [x] 后端缺口确认，保持占位（不改动）

## 收尾
- [x] 前端 `bun run typecheck` 通过
- [x] 后端接口验证通过（run 带参 + history 留存）
- [x] 后端测试通过（model_test 2 项、novel/character/scene/shot/container/models 209 项）
