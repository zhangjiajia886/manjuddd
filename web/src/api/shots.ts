import { apiFetch } from "./client";
import type {
  SceneResponse,
  ShotResponse,
  StoryboardComposePreviewResponse,
} from "./types";

export interface ShotRerunResponse {
  shot_id: string;
  skipped: boolean;
  succeeded: boolean;
  image_artifact_id?: string | null;
  video_artifact_id?: string | null;
  error_message?: string | null;
}

export const shotsApi = {
  // 复用合成预览端点作为镜头只读列表数据源（含镜头台词/景别/时长）。
  previewByRun: (runId: string) =>
    apiFetch<StoryboardComposePreviewResponse>(
      `/workflow-runs/${runId}/storyboard-preview`,
    ),

  // 跨项目镜头只读列表；传 projectId 则按项目过滤。
  list: (projectId?: string) =>
    apiFetch<ShotResponse[]>(
      projectId
        ? `/shots?project_id=${encodeURIComponent(projectId)}`
        : "/shots",
    ),

  // 单镜局部重跑（image / video）。已锁定镜头返回 skipped。
  rerunStep: (shotId: string, step: "image" | "video") =>
    apiFetch<ShotRerunResponse>(`/shots/${shotId}/steps/${step}/rerun`, {
      method: "POST",
      timeoutMs: 300_000,
    }),
};

export const scenesApi = {
  // 跨项目场景只读列表；传 projectId 则按项目过滤。
  list: (projectId?: string) =>
    apiFetch<SceneResponse[]>(
      projectId
        ? `/scenes?project_id=${encodeURIComponent(projectId)}`
        : "/scenes",
    ),
};
