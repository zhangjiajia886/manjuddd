import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import type { Permission } from "@/api/access";
import { useCurrentUser } from "./CurrentUserContext";

// 路由/区块级权限守卫：
// - 未设置当前用户 → 引导至登录（用户切换）页。
// - 已设置但缺权限 → 重定向 403。
export function RequirePermission({
  perm,
  children,
}: {
  perm?: Permission;
  children: ReactNode;
}) {
  const { currentUser, hasPermission } = useCurrentUser();

  if (!currentUser) {
    return <Navigate to="/admin/login" replace />;
  }
  if (perm && !hasPermission(perm)) {
    return <Navigate to="/admin/403" replace />;
  }
  // 路由表中 403 页路径为 /admin/403
  return <>{children}</>;
}
