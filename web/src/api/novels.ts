import { apiFetch } from "./client";
import type {
  AnalysisJobResponse,
  CreateNovelRequest,
  IndexJobResponse,
  IndexNovelKnowledgeResponse,
  LLMModelsResponse,
  LLMProviderResponse,
  NovelAnalysisResponse,
  NovelDetailResponse,
  NovelKnowledgeHitResponse,
  NovelResponse,
  UploadJobResponse,
} from "./types";

// 小说库 API（二期 M-A1/M-A2）：上传录入 / 列表 / 详情 / 章节维护 / 分析。
export const novelsApi = {
  list: () => apiFetch<NovelResponse[]>("/novels"),

  get: (id: string) => apiFetch<NovelDetailResponse>(`/novels/${id}`),

  remove: (id: string) =>
    apiFetch<void>(`/novels/${id}`, { method: "DELETE" }),

  create: (body: CreateNovelRequest) =>
    apiFetch<NovelDetailResponse>("/novels", { method: "POST", body }),

  // 文件上传录入：multipart 二进制流，避免长篇大文本走 JSON 超时。
  // 超时放宽到 5 分钟，覆盖大文件传输 + 后端切章耗时。
  uploadFile: (
    file: File,
    opts: { title?: string; author?: string; splitStrategy?: "auto" | "single" } = {},
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", opts.title ?? "");
    fd.append("author", opts.author ?? "");
    fd.append("split_strategy", opts.splitStrategy ?? "auto");
    return apiFetch<NovelDetailResponse>("/novels/upload", {
      method: "POST",
      body: fd,
      timeoutMs: 300_000,
    });
  },

  // 异步上传：发起任务立即返回 job（202）。长篇大文件走此路径，前端轮询进度条。
  startUploadJob: (
    file: File,
    opts: { title?: string; author?: string; splitStrategy?: "auto" | "single" } = {},
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", opts.title ?? "");
    fd.append("author", opts.author ?? "");
    fd.append("split_strategy", opts.splitStrategy ?? "auto");
    return apiFetch<UploadJobResponse>("/novels/upload/jobs", {
      method: "POST",
      body: fd,
      timeoutMs: 120_000,
    });
  },

  // 轮询上传任务状态。
  getUploadJob: (jobId: string) =>
    apiFetch<UploadJobResponse>(`/novels/upload/jobs/${jobId}`),

  renameChapter: (novelId: string, chapterId: string, title: string) =>
    apiFetch<NovelDetailResponse>(`/novels/${novelId}/chapters/rename`, {
      method: "PATCH",
      body: { chapter_id: chapterId, title },
    }),

  mergeChapters: (novelId: string, firstId: string, secondId: string) =>
    apiFetch<NovelDetailResponse>(`/novels/${novelId}/chapters/merge`, {
      method: "PATCH",
      body: { first_chapter_id: firstId, second_chapter_id: secondId },
    }),

  reorderChapters: (novelId: string, orderedIds: string[]) =>
    apiFetch<NovelDetailResponse>(`/novels/${novelId}/chapters/reorder`, {
      method: "PATCH",
      body: { ordered_chapter_ids: orderedIds },
    }),

  // 异步分析：发起任务，立即返回 job（202）。长篇全维度分析走此路径避免超时。
  startAnalysisJob: (
    novelId: string,
    dimensions: string[] = [],
    providerId = "",
    modelId = "",
  ) =>
    apiFetch<AnalysisJobResponse>(`/novels/${novelId}/analysis/jobs`, {
      method: "POST",
      body: { dimensions, provider_id: providerId, model_id: modelId },
    }),

  // 轮询分析任务状态。
  getAnalysisJob: (novelId: string, jobId: string) =>
    apiFetch<AnalysisJobResponse>(
      `/novels/${novelId}/analysis/jobs/${jobId}`,
    ),

  listLLMProviders: () => apiFetch<LLMProviderResponse[]>("/llm/providers"),

  listLLMModels: (providerId: string) =>
    apiFetch<LLMModelsResponse>(`/llm/providers/${providerId}/models`),

  getAnalysis: (novelId: string) =>
    apiFetch<NovelAnalysisResponse>(`/novels/${novelId}/analysis`),

  indexKnowledge: (novelId: string, chunkStrategy = "by_chapter") =>
    apiFetch<IndexNovelKnowledgeResponse>(`/novels/${novelId}/knowledge/index`, {
      method: "POST",
      body: { chunk_strategy: chunkStrategy },
    }),

  // 异步入库：发起任务立即返回 job（202）。长篇小说走此路径，前端轮询进度条。
  startIndexJob: (novelId: string, chunkStrategy = "by_chapter") =>
    apiFetch<IndexJobResponse>(`/novels/${novelId}/knowledge/index/jobs`, {
      method: "POST",
      body: { chunk_strategy: chunkStrategy },
    }),

  // 轮询入库任务状态。
  getIndexJob: (novelId: string, jobId: string) =>
    apiFetch<IndexJobResponse>(`/novels/${novelId}/knowledge/index/jobs/${jobId}`),

  searchKnowledge: (novelId: string, query: string, topK = 5) =>
    apiFetch<NovelKnowledgeHitResponse[]>(`/novels/${novelId}/knowledge/search`, {
      method: "POST",
      body: { query, top_k: topK },
    }),
};
