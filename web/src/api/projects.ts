import { apiFetch } from "./client";
import type {
  CreateProjectRequest,
  EpisodePlanJobResponse,
  EpisodeResponse,
  EpisodeSpec,
  GenerateEpisodePlanRequest,
  ImportNovelRequest,
  NovelChapterDetailResponse,
  NovelChapterResponse,
  ProjectResponse,
} from "./types";

export const projectsApi = {
  list: () => apiFetch<ProjectResponse[]>("/projects"),

  get: (id: string) => apiFetch<ProjectResponse>(`/projects/${id}`),

  create: (body: CreateProjectRequest) =>
    apiFetch<ProjectResponse>("/projects", { method: "POST", body }),

  importNovel: (projectId: string, body: ImportNovelRequest) =>
    apiFetch<NovelChapterResponse>(`/projects/${projectId}/novel/import`, {
      method: "POST",
      body,
    }),

  listNovelChapters: (projectId: string) =>
    apiFetch<NovelChapterDetailResponse[]>(
      `/projects/${projectId}/novel/chapters`,
    ),

  planEpisodes: (projectId: string, episodes: EpisodeSpec[]) =>
    apiFetch<EpisodeResponse[]>(`/projects/${projectId}/episodes/plan`, {
      method: "POST",
      body: { episodes },
    }),

  planFromAnalysis: (projectId: string, episodeNumbers: number[] = []) =>
    apiFetch<EpisodeResponse[]>(
      `/projects/${projectId}/episodes/plan-from-analysis`,
      { method: "POST", body: { episode_numbers: episodeNumbers } },
    ),

  listEpisodes: (projectId: string) =>
    apiFetch<EpisodeResponse[]>(`/projects/${projectId}/episodes`),

  // 按目标集数实时调 LLM 生成分集方案（后台任务），立即返回 job 供前端轮询。
  startEpisodePlanJob: (
    projectId: string,
    body: GenerateEpisodePlanRequest = {},
  ) =>
    apiFetch<EpisodePlanJobResponse>(
      `/projects/${projectId}/episodes/plan-job`,
      { method: "POST", body },
    ),

  // 轮询分集生成任务状态。
  getEpisodePlanJob: (projectId: string, jobId: string) =>
    apiFetch<EpisodePlanJobResponse>(
      `/projects/${projectId}/episodes/plan-job/${jobId}`,
    ),
};
