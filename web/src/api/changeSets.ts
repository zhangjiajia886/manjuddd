import { apiFetch } from "./client";

export type ChangeOperationType =
  | "add_scene"
  | "add_shot"
  | "update_shot_prompt"
  | "attach_artifact"
  | "update_character_profile"
  | "update_visual_bible"
  | "lock_artifact"
  | "mark_for_rerun";

export interface ChangeOperationInput {
  op_type: ChangeOperationType;
  payload: Record<string, unknown>;
}

export interface ProposeChangeSetRequest {
  target_aggregate_type: string;
  target_aggregate_id: string;
  operations: ChangeOperationInput[];
  reason?: string;
  generated_by_agent_policy?: string;
  source_stage_run_id?: string | null;
}

export interface ReviewChangeSetRequest {
  reviewer_id: string;
  comment?: string;
}

export interface ChangeSetResponse {
  id: string;
  target_aggregate_type: string;
  target_aggregate_id: string;
  operations: ChangeOperationInput[];
  reason: string;
  requires_approval: boolean;
  status: string;
  reviewer_id: string | null;
  review_comment: string;
}

export const changeSetsApi = {
  // 后端无列表端点，仅创建 / 获取 / 审批 / 应用。
  propose: (body: ProposeChangeSetRequest) =>
    apiFetch<ChangeSetResponse>("/change-sets", { method: "POST", body }),

  get: (id: string) => apiFetch<ChangeSetResponse>(`/change-sets/${id}`),

  approve: (id: string, body: ReviewChangeSetRequest) =>
    apiFetch<ChangeSetResponse>(`/change-sets/${id}/approve`, {
      method: "POST",
      body,
    }),

  reject: (id: string, body: ReviewChangeSetRequest) =>
    apiFetch<ChangeSetResponse>(`/change-sets/${id}/reject`, {
      method: "POST",
      body,
    }),

  apply: (id: string) =>
    apiFetch<ChangeSetResponse>(`/change-sets/${id}/apply`, { method: "POST" }),
};

// ---- 失败案例图片 ----
export interface RecordFailureImageRequest {
  asset_id: string;
  reason: string;
  stage_run_id?: string | null;
  shot_id?: string | null;
  tags?: string[];
}

export interface FailureCaseImageResponse {
  id: string;
  asset_id: string;
  reason: string;
  stage_run_id: string | null;
  shot_id: string | null;
  tags: string[];
}

export const failureCaseApi = {
  record: (body: RecordFailureImageRequest) =>
    apiFetch<FailureCaseImageResponse>("/failure-case-images", {
      method: "POST",
      body,
    }),
};
