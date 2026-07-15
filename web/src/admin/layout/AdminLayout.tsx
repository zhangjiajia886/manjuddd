import { Outlet, Navigate } from "react-router-dom";
import { useCurrentUser } from "@/admin/auth";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { Breadcrumb } from "./Breadcrumb";

// 后台外壳：侧边栏 + 顶栏 + 面包屑 + 内容区。未设置当前用户则引导至登录（切换）页。
export function AdminLayout() {
  const { currentUser } = useCurrentUser();

  if (!currentUser) {
    return <Navigate to="/admin/login" replace />;
  }

  return (
    <div className="flex h-screen bg-base text-text-hi font-body">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar />
        <div className="border-b border-border px-6 py-2.5">
          <Breadcrumb />
        </div>
        <main className="flex-1 overflow-y-auto px-6 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
