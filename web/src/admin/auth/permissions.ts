import type { Permission, Role } from "@/api/access";

// 与后端 domain/access.py 的 ROLE_PERMISSIONS 同源镜像。
// 前端据此从角色推导权限，用于菜单可见性与按钮禁用（后端仍是唯一权威校验方）。
export const ROLE_PERMISSIONS: Record<Role, Permission[]> = {
  creator: ["read_knowledge", "write_knowledge", "run_workflow"],
  director: [
    "read_knowledge",
    "read_private_knowledge",
    "write_knowledge",
    "run_workflow",
    "lock_artifact",
  ],
  reviewer: ["read_knowledge", "read_private_knowledge", "approve"],
  operator: ["read_knowledge", "run_workflow", "publish"],
  admin: [
    "read_knowledge",
    "write_knowledge",
    "read_private_knowledge",
    "approve",
    "lock_artifact",
    "run_workflow",
    "publish",
    "manage_users",
  ],
};

export const ROLE_LABELS: Record<Role, string> = {
  creator: "创作",
  director: "导演",
  reviewer: "审核",
  operator: "运营",
  admin: "管理员",
};

export const PERMISSION_LABELS: Record<Permission, string> = {
  read_knowledge: "读知识",
  write_knowledge: "写知识",
  read_private_knowledge: "读私有知识",
  approve: "审批",
  lock_artifact: "锁定制品",
  run_workflow: "运行工作流",
  publish: "发布",
  manage_users: "管理用户",
};

// 从角色集合推导权限并集（admin 短路为全权）。
export function derivePermissions(roles: Role[]): Permission[] {
  if (roles.includes("admin")) return ROLE_PERMISSIONS.admin;
  const acc = new Set<Permission>();
  for (const role of roles) {
    for (const perm of ROLE_PERMISSIONS[role] ?? []) acc.add(perm);
  }
  return [...acc];
}
