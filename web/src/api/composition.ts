import { apiFetch } from "./client";
import type {
  ComposeArtifactDetailResponse,
  ComposeArtifactResponse,
  ComposeJobDetailResponse,
  ComposeRequest,
  ComposeResponse,
  EpisodeFinalVideosResponse,
  FinalReviewRequest,
  FinalReviewResponse,
  NovelComposeArtifactsResponse,
  ProjectComposeArtifactsResponse,
  PublishPackageRequest,
  PublishPackageResponse,
  StoryboardComposePreviewResponse,
} from "./types";

export const compositionApi = {
  compose: (body: ComposeRequest) =>
    apiFetch<ComposeResponse>("/compose", { method: "POST", body }),

  // 预览某运行可批量合成的分镜镜头（含自动台词）。
  storyboardPreview: (runId: string) =>
    apiFetch<StoryboardComposePreviewResponse>(
      `/workflow-runs/${runId}/storyboard-preview`,
    ),

  // 一键批量合成该运行剧集的全部已审批镜头。真实链路较慢，放宽超时到 5 分钟。
  composeAll: (runId: string) =>
    apiFetch<ComposeResponse>(`/workflow-runs/${runId}/compose-all`, {
      method: "POST",
      timeoutMs: 300_000,
    }),

  // 合成任务详情：刷新后回放步骤日志与过程资产。
  getJob: (jobId: string) =>
    apiFetch<ComposeJobDetailResponse>(`/compose-jobs/${jobId}`),

  // 列出某合成任务名下的全部过程资产。
  jobArtifacts: (jobId: string) =>
    apiFetch<ComposeArtifactResponse[]>(`/compose-jobs/${jobId}/artifacts`),

  // 单条过程资产详情（含可编辑载荷）。
  artifactDetail: (artifactId: string) =>
    apiFetch<ComposeArtifactDetailResponse>(`/artifacts/${artifactId}/detail`),

  // 按小说聚合其全部合成任务与过程资产。
  novelArtifacts: (novelId: string) =>
    apiFetch<NovelComposeArtifactsResponse>(
      `/novels/${novelId}/compose-artifacts`,
    ),

  // 按项目聚合其全部剧集的合成任务与过程资产（按剧集→任务分组）。
  projectArtifacts: (projectId: string) =>
    apiFetch<ProjectComposeArtifactsResponse>(
      `/projects/${projectId}/compose-artifacts`,
    ),

  // 按剧集列出成片及其终审记录（成片终审页）。
  listEpisodeFinalVideos: (episodeId: string) =>
    apiFetch<EpisodeFinalVideosResponse>(
      `/episodes/${episodeId}/final-videos`,
    ),

  // 对成片发起终审：approved / rejected + 意见。
  reviewFinalVideo: (finalVideoId: string, body: FinalReviewRequest) =>
    apiFetch<FinalReviewResponse>(`/final-videos/${finalVideoId}/review`, {
      method: "POST",
      body,
    }),

  // 发布包：列出与按平台规格创建。
  listPublishPackages: () =>
    apiFetch<PublishPackageResponse[]>("/publish-packages"),

  createPublishPackage: (body: PublishPackageRequest) =>
    apiFetch<PublishPackageResponse>("/publish-packages", {
      method: "POST",
      body,
    }),
};
