# DDD 漫剧前后端（中台版本）设计

> 本文基于已完成的 `14-ddd-manju` 中台（FastAPI + DDD），设计配套的前后端方案。
> 中台已对外暴露完整 REST API + SSE 实时事件，本质上**已经是一个功能完备的后端**。
> 因此核心结论先行：**不需要再造后端，只做前端即可跑通全链路；BFF 仅在特定场景下可选。**

---

## 一、先回答："只做前端行不行？"

**行，而且推荐。**

中台 `manju.interfaces.api` 已经提供了一个生产级后端应有的全部能力：

| 能力 | 中台现状 | 结论 |
| --- | --- | --- |
| 资源 CRUD | `/projects`、`/workflow-runs`、`/knowledge-sources` 等完整 REST | 前端直接调 |
| 工作流编排 | `/workflow-runs/{id}/next`、`/pause`、`/resume`、`/stages/*/rerun` | 前端直接调 |
| 人工审批 | `/stages/{name}/approve`、`/reject`、`/change-sets/*` | 前端直接调 |
| 实时进度 | `GET /workflow-runs/{id}/events/stream`（SSE） | 前端 `EventSource` 订阅 |
| 知识检索 | `/knowledge-search`、`/image-search`、`/video-segment-search` | 前端直接调 |
| 模型治理 | `/model-governance/*`、`/model-trials/*`、`/models/probe` | 前端直接调 |
| 权限审计 | `/users`、`/access/*`、`/audit-logs` | 前端直接调 |
| 运行配置 | `/runtime-config`、`/health` | 前端启动时拉取 |

所以**最小可用方案 = 纯前端 SPA + 直连中台 API**。

### 什么时候才需要 BFF（轻后端）？

只有出现以下需求时，才值得加一层薄薄的 BFF（Node/FastAPI 均可），且它**不承载任何业务逻辑**：

- **鉴权令牌托管**：把第三方 OAuth / 会话 Cookie 与中台 API Key 隔离，避免密钥进浏览器。
- **跨域与聚合**：合并多个中台请求为一次（如仪表盘首屏），或规避 CORS。
- **文件直传代理**：大文件上传 `/knowledge-sources/upload` 走 BFF 做分片/鉴权。
- **SSE 重连与多路复用**：浏览器对单域 SSE 连接数有限制时由 BFF 汇聚。

**判断准则**：BFF 只做"转发、鉴权、聚合、协议适配"，绝不复制中台的领域规则。
这与中台 §7.1 对 Infrastructure 的约束一脉相承——边界层只做适配，不碰业务。

---

## 二、推荐架构

```
┌─────────────────────────────────────────────┐
│  前端 SPA (React + TypeScript + Vite)         │
│  ─ 路由/页面  ─ 状态(TanStack Query)  ─ SSE   │
└───────────────┬─────────────────────────────┘
                │  HTTPS / REST + SSE
       (可选)   │
        ┌───────▼────────┐   不需要时直连
        │  BFF (薄转发层)  │   ← 仅鉴权/聚合/代理
        └───────┬────────┘
                │
┌───────────────▼─────────────────────────────┐
│  中台后端 manju.interfaces.api (FastAPI/DDD)  │
│  已完成：REST + SSE + 8 Provider Adapter      │
└─────────────────────────────────────────────┘
```

### 技术选型（前端）

| 维度 | 选择 | 理由 |
| --- | --- | --- |
| 框架 | React 18 + TypeScript | 生态成熟，类型安全贴合中台强类型契约 |
| 构建 | Vite | 启动快、HMR 顺滑 |
| 数据层 | TanStack Query | 服务端状态缓存/失效/重试，天然契合 REST |
| 路由 | React Router | 多工作台页面 |
| UI | Tailwind CSS + shadcn/ui | 现代质感、可组合 |
| 图标 | lucide-react | 轻量一致 |
| 实时 | 原生 `EventSource` | 直连中台 SSE，无需额外库 |
| 表单 | react-hook-form + zod | 前端校验与中台 Pydantic 校验对齐 |

---

## 三、前端信息架构（页面设计）

围绕中台的核心业务流——**项目 → 剧集规划 → 工作流编排 → 阶段审批 → 合成产出**——设计工作台。

### 1. 项目工作台 `/projects`
- 列表 + 新建项目（`POST /projects`）
- 进入项目 → 小说导入（`POST /projects/{id}/novel/import`）
- 剧集规划（`POST /projects/{id}/episodes/plan`）

### 2. 工作流运行台 `/runs/:runId`（核心页面）
- 顶部：运行状态条（pending/running/paused/completed）
- 左侧：阶段流水线可视化（intent → structure → episode_script → storyboard → shot_prompt → image → tts → subtitle → bgm → lipsync）
- 主区：当前阶段输出快照 + 操作（`/next` 推进、`/pause`、`/resume`、`/stages/{name}/rerun`）
- 右侧：**实时事件流**（订阅 `GET /workflow-runs/{runId}/events/stream`）
- 审批抽屉：阶段需要审批时弹出（`/stages/{name}/approve` / `reject`）

### 3. 分镜与镜头台 `/runs/:runId/storyboard`
- 镜头网格：每个 Shot 卡片显示景别/时长/连续性状态
- 单镜重跑出图（`POST /shots/{shotId}/steps/image/rerun`）
- 锁定产物（`POST /artifacts/{id}/lock`）

### 4. 变更评审台 `/change-sets`
- Agent 提案列表 + 审批（`/change-sets/{id}/approve` / `reject` / `apply`）

### 5. 知识库 `/knowledge`
- 来源管理：上传文档（`POST /knowledge-sources/upload`）、入库、审核（`/approve`）
- 检索调试台：向量检索 `/knowledge-search` + 关键词检索 `/knowledge-search/keyword`
- 图片/视频参考检索（`/image-search`、`/video-segment-search`）

### 6. 模型治理台 `/governance`
- 调用点绑定（`GET /model-call-points`、`PUT /model-bindings/{id}`）
- 模型对比与默认选择（`/model-governance/{cp}/compare`、`/select-default`）
- 模型试用与打分（`/model-trials/*`）、探活（`/models/probe`）

### 7. 合成台 `/runs/:runId/compose`
- 触发合成（`POST /compose`）→ 展示最终视频产物

### 8. 审计与权限 `/admin`
- 用户管理（`POST /users`）、审计日志（`GET /audit-logs`）

---

## 四、关键交互契约（前端视角）

### 启动一次创作（最小闭环）

```
1. POST /projects                       → projectId
2. POST /projects/{projectId}/novel/import
3. POST /projects/{projectId}/episodes/plan   → episodeId
4. POST /workflow-runs {template_id, project_id, episode_id}  → runId
5. 循环：POST /workflow-runs/{runId}/next
        ├─ 若返回阶段 requires_approval → 等待人工
        │   └─ POST /workflow-runs/{runId}/stages/{stage}/approve
        └─ 直到 status == "completed"
6. POST /compose {run_id}               → 最终视频
```

### 实时事件订阅（SSE）

```ts
const es = new EventSource(`/workflow-runs/${runId}/events/stream`);
es.onmessage = (e) => {
  const evt = JSON.parse(e.data);
  // event_type: stage.progress | approval.requested
  //           | workflow.completed | artifact.generated | artifact.locked
  queryClient.invalidateQueries(['run', runId]); // 触发 UI 刷新
};
```

中台事件类型（来自 `ProgressEventType`）：
- `stage.progress` — 阶段推进/审批决策
- `approval.requested` — 需要人工审批（前端弹审批抽屉）
- `workflow.completed` — 工作流完成
- `artifact.generated` — 产物生成（如单镜出图）
- `artifact.locked` — 产物锁定

---

## 五、前端工程结构（建议）

```
web/
├── src/
│   ├── api/                 # 中台 API 客户端（按 router 分模块）
│   │   ├── client.ts        # fetch 封装 + 错误处理 + baseURL
│   │   ├── projects.ts
│   │   ├── workflowRuns.ts
│   │   ├── knowledge.ts
│   │   ├── governance.ts
│   │   └── types.ts         # 与中台 Pydantic 模型对齐的 TS 类型
│   ├── hooks/               # TanStack Query 封装 + useEventStream
│   ├── pages/               # 上述 8 个工作台
│   ├── components/          # StageTimeline / ApprovalDrawer / EventФfeed ...
│   ├── lib/
│   └── main.tsx
├── index.html
├── vite.config.ts           # dev proxy → 中台
└── package.json
```

### 类型契约同步策略
中台是 FastAPI，自带 OpenAPI（`/openapi.json`）。前端类型有两条路：
- **推荐**：用 `openapi-typescript` 从中台 `/openapi.json` 自动生成 `types.ts`，与后端强一致。
- 手写：仅在快速原型时，手动镜像 `api_models.py` 的字段。

---

## 六、后端需要补充的少量适配（非业务）

中台已完备，前端接入只需后端补两处**接入层配置**（不涉及领域逻辑）：

1. **CORS**：在 `create_app()` 挂 `CORSMiddleware`，放行前端开发/生产域名。
2. **静态托管（可选）**：生产可让 FastAPI 直接托管前端构建产物（`StaticFiles`），实现单进程部署；或前后端分离部署。

> 这两项属于 interfaces 层的接入配置，符合中台既有分层；不新增任何聚合或服务。

---

## 七、分阶段落地建议

| 阶段 | 目标 | 范围 |
| --- | --- | --- |
| M1 | 跑通最小闭环 | 项目→规划→运行→SSE→合成；纯前端直连 |
| M2 | 创作工作台完善 | 分镜台、镜头重跑、产物锁定、审批抽屉 |
| M3 | 知识与治理 | 知识库管理/检索台、模型治理台 |
| M4 | 运维与权限 | 审计、用户、（按需）引入 BFF 做鉴权托管 |

---

## 八、结论

- **只做前端完全可行**：中台已是完备后端，前端直连 REST + SSE 即可跑通全链路。
- **BFF 是可选项**：仅当需要鉴权托管、请求聚合、文件代理时引入，且只做适配不碰业务。
- **推荐栈**：React + TS + Vite + TanStack Query + Tailwind/shadcn，类型用 `openapi-typescript` 从中台 OpenAPI 自动生成，保证前后端契约强一致。
- **后端唯一改动**：加 CORS（及可选静态托管），属接入层配置，不破坏 DDD 分层。
