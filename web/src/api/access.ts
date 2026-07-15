import { apiFetch } from "./client";

// 与后端 domain/access.py 的 Role / Permission 同源镜像。
export type Role =
  | "creator"
  | "director"
  | "reviewer"
  | "operator"
  | "admin";

export type Permission =
  | "read_knowledge"
  | "write_knowledge"
  | "read_private_knowledge"
  | "approve"
  | "lock_artifact"
  | "run_workflow"
  | "publish"
  | "manage_users";

export interface UserResponse {
  id: string;
  name: string;
  roles: Role[];
  permissions: Permission[];
}

export interface CreateUserRequest {
  name: string;
  roles: Role[];
}

export interface AuditLogResponse {
  id: string;
  actor_id: string;
  action: string;
  target_type: string;
  target_id: string;
  succeeded: boolean;
  detail?: string | null;
}

export const accessApi = {
  // 注意：后端仅提供 POST /users，无用户列表端点。
  createUser: (body: CreateUserRequest) =>
    apiFetch<UserResponse>("/users", { method: "POST", body }),

  listAuditLogs: (params?: { target_type?: string; target_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.target_type) qs.set("target_type", params.target_type);
    if (params?.target_id) qs.set("target_id", params.target_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<AuditLogResponse[]>(`/audit-logs${suffix}`);
  },
};
