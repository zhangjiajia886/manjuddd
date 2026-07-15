import type { RouteObject } from "react-router-dom";
import { Navigate } from "react-router-dom";
import { AdminLayout } from "@/admin/layout";
import { RequirePermission } from "@/admin/auth";
import { LoginPage } from "@/admin/modules/auth/LoginPage";
import { ForbiddenPage } from "@/admin/modules/auth/ForbiddenPage";
import { DashboardPage } from "@/admin/modules/DashboardPage";
import { ScriptsPage } from "@/admin/modules/content/ScriptsPage";
import { CharactersPage } from "@/admin/modules/content/CharactersPage";
import { PropsPage } from "@/admin/modules/assets/PropsPage";
import { QualityGatePage } from "@/admin/modules/quality/QualityGatePage";
import { UsersPage } from "@/admin/modules/system/UsersPage";
import { AuditPage } from "@/admin/modules/system/AuditPage";
import { ConfigPage } from "@/admin/modules/system/ConfigPage";
import { HealthPage } from "@/admin/modules/system/HealthPage";
import { RunsPage } from "@/admin/modules/production/RunsPage";
import { ComposePage } from "@/admin/modules/production/ComposePage";
import { FinalReviewPage } from "@/admin/modules/production/FinalReviewPage";
import { PublishPage } from "@/admin/modules/production/PublishPage";
import { EventsPage } from "@/admin/modules/production/EventsPage";
import { ModelTestsPage } from "@/pages/ModelTestsPage";
import { ModelBindingsPage } from "@/admin/modules/models/ModelBindingsPage";
import { ModelTrialsPage } from "@/admin/modules/models/ModelTrialsPage";
import { ModelGovernancePage } from "@/admin/modules/models/ModelGovernancePage";
import { QualityReviewsPage } from "@/admin/modules/quality/QualityReviewsPage";
import { FailureCasesPage } from "@/admin/modules/quality/FailureCasesPage";
import { ChangeSetsPage } from "@/admin/modules/quality/ChangeSetsPage";
import { NovelsAdminPage } from "@/admin/modules/content/NovelsAdminPage";
import { ProjectsAdminPage } from "@/admin/modules/content/ProjectsAdminPage";
import { ScenesPage } from "@/admin/modules/content/ScenesPage";
import { ShotsPage } from "@/admin/modules/content/ShotsPage";
import { ImagesPage } from "@/admin/modules/assets/ImagesPage";
import { VideosPage } from "@/admin/modules/assets/VideosPage";
import { AudioPage } from "@/admin/modules/assets/AudioPage";
import type { Permission } from "@/api/access";
import type { ReactNode } from "react";

// 权限包装：为需要特定权限的路由套 RequirePermission。
function guard(perm: Permission | undefined, el: ReactNode): ReactNode {
  return perm ? <RequirePermission perm={perm}>{el}</RequirePermission> : el;
}

// 后台路由：挂载于 AdminLayout 下。M0 先接入 Dashboard + 占位/桩页，
// 后续里程碑逐节点替换 ModuleStub 为真实页面。
export const adminRoutes: RouteObject = {
  path: "/admin",
  children: [
    { index: true, element: <Navigate to="/admin/dashboard" replace /> },
    { path: "login", element: <LoginPage /> },
    { path: "403", element: <ForbiddenPage /> },
    {
      element: <AdminLayout />,
      children: [
        { path: "dashboard", element: <DashboardPage /> },

        // 内容管理
        {
          path: "novels",
          element: guard("read_knowledge", <NovelsAdminPage />),
        },
        { path: "projects", element: <ProjectsAdminPage /> },
        { path: "scripts", element: <ScriptsPage /> },
        { path: "characters", element: <CharactersPage /> },
        { path: "scenes", element: <ScenesPage /> },
        { path: "shots", element: <ShotsPage /> },

        // 资源库
        { path: "images", element: <ImagesPage /> },
        { path: "videos", element: <VideosPage /> },
        { path: "audio", element: <AudioPage /> },
        { path: "props", element: <PropsPage /> },

        // 生产运行
        { path: "runs", element: guard("run_workflow", <RunsPage />) },
        { path: "compose", element: <ComposePage /> },
        { path: "final-review", element: guard("approve", <FinalReviewPage />) },
        { path: "publish", element: guard("publish", <PublishPage />) },
        { path: "events", element: <EventsPage /> },

        // 模型中心
        { path: "model-tests", element: <ModelTestsPage /> },
        { path: "model-bindings", element: <ModelBindingsPage /> },
        { path: "model-trials", element: <ModelTrialsPage /> },
        { path: "model-governance", element: <ModelGovernancePage /> },

        // 质量治理
        { path: "quality-reviews", element: <QualityReviewsPage /> },
        { path: "quality-gate", element: <QualityGatePage /> },
        { path: "failure-cases", element: <FailureCasesPage /> },
        { path: "change-sets", element: guard("approve", <ChangeSetsPage />) },

        // 系统管理
        {
          path: "users",
          element: guard("manage_users", <UsersPage />),
        },
        { path: "audit", element: <AuditPage /> },
        { path: "config", element: <ConfigPage /> },
        { path: "health", element: <HealthPage /> },

        { path: "*", element: <Navigate to="/admin/dashboard" replace /> },
      ],
    },
  ],
};
