import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppLayout } from "@/components/AppLayout";
import { ProjectsPage } from "@/pages/ProjectsPage";
import { ProjectDetailPage } from "@/pages/ProjectDetailPage";
import { NovelsPage } from "@/pages/NovelsPage";
import { NovelDetailPage } from "@/pages/NovelDetailPage";
import { NovelAnalysisPage } from "@/pages/NovelAnalysisPage";
import { NovelKnowledgePage } from "@/pages/NovelKnowledgePage";
import { ModelTestsPage } from "@/pages/ModelTestsPage";
import { RunPage } from "@/pages/RunPage";
import { ComposePage } from "@/pages/ComposePage";
import { adminRoutes } from "@/admin/routes";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/projects" replace /> },
      { path: "novels", element: <NovelsPage /> },
      { path: "novels/:novelId", element: <NovelDetailPage /> },
      { path: "novels/:novelId/analysis", element: <NovelAnalysisPage /> },
      { path: "novels/:novelId/knowledge", element: <NovelKnowledgePage /> },
      { path: "model-tests", element: <ModelTestsPage /> },
      { path: "projects", element: <ProjectsPage /> },
      { path: "projects/:projectId", element: <ProjectDetailPage /> },
      { path: "runs/:runId", element: <RunPage /> },
      { path: "runs/:runId/compose", element: <ComposePage /> },
    ],
  },
  // 企业级后台：独立挂载 /admin/*，与现有创作流程页面并存。
  adminRoutes,
]);
