import { apiFetch } from "./client";
import type {
  ApprovalDecisionRequest,
  CreateWorkflowRunRequest,
  ProgressEvent,
  WorkflowRunResponse,
  WorkflowTemplateResponse,
} from "./types";

export const workflowRunsApi = {
  listTemplates: () =>
    apiFetch<WorkflowTemplateResponse[]>("/workflow-templates"),

  // 运行列表，支持按项目/剧集过滤（对应 GET /workflow-runs）。
  list: (params?: { project_id?: string; episode_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.project_id) qs.set("project_id", params.project_id);
    if (params?.episode_id) qs.set("episode_id", params.episode_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<WorkflowRunResponse[]>(`/workflow-runs${suffix}`);
  },

  create: (body: CreateWorkflowRunRequest) =>
    apiFetch<WorkflowRunResponse>("/workflow-runs", { method: "POST", body }),

  get: (id: string) => apiFetch<WorkflowRunResponse>(`/workflow-runs/${id}`),

  // 推进会触发真实大模型逐阶段生成，耗时可达数分钟，单独放宽超时到 5 分钟。
  next: (id: string) =>
    apiFetch<WorkflowRunResponse>(`/workflow-runs/${id}/next`, {
      method: "POST",
      timeoutMs: 300_000,
    }),

  pause: (id: string) =>
    apiFetch<WorkflowRunResponse>(`/workflow-runs/${id}/pause`, { method: "POST" }),

  resume: (id: string) =>
    apiFetch<WorkflowRunResponse>(`/workflow-runs/${id}/resume`, { method: "POST" }),

  rerunStage: (id: string, stage: string) =>
    apiFetch<WorkflowRunResponse>(`/workflow-runs/${id}/stages/${stage}/rerun`, {
      method: "POST",
    }),

  approveStage: (id: string, stage: string, body: ApprovalDecisionRequest) =>
    apiFetch<WorkflowRunResponse>(`/workflow-runs/${id}/stages/${stage}/approve`, {
      method: "POST",
      body,
    }),

  rejectStage: (id: string, stage: string, body: ApprovalDecisionRequest) =>
    apiFetch<WorkflowRunResponse>(`/workflow-runs/${id}/stages/${stage}/reject`, {
      method: "POST",
      body,
    }),

  // 历史事件回放（SSE 断线兜底）
  listEvents: (id: string) =>
    apiFetch<ProgressEvent[]>(`/workflow-runs/${id}/events`),
};
