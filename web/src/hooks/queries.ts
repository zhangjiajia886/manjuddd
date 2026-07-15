import { useEffect, useState } from "react";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { projectsApi } from "@/api/projects";
import { novelsApi } from "@/api/novels";
import { workflowRunsApi } from "@/api/workflowRuns";
import { compositionApi } from "@/api/composition";
import type {
  ApprovalDecisionRequest,
  ComposeRequest,
  CreateNovelRequest,
  CreateProjectRequest,
  CreateWorkflowRunRequest,
  EpisodeSpec,
  ImportNovelRequest,
} from "@/api/types";

// ---- Novels（全局原料库 · 二期）----
export function useNovels() {
  return useQuery({ queryKey: ["novels"], queryFn: () => novelsApi.list() });
}

export function useNovel(id: string | undefined) {
  return useQuery({
    queryKey: ["novel", id],
    queryFn: () => novelsApi.get(id!),
    enabled: !!id,
  });
}

export function useCreateNovel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateNovelRequest) => novelsApi.create(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["novels"] }),
  });
}

// 异步上传：发起后台任务 + 轮询进度。文件在后台解码/切章/落库，
// 前端展示阶段进度条；任务结束（完成/失败）后停止轮询并回调。
export function useUploadNovel(
  onCompleted?: (novelId: string) => void,
) {
  const qc = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);

  const start = useMutation({
    mutationFn: (vars: {
      file: File;
      title?: string;
      author?: string;
      splitStrategy?: "auto" | "single";
    }) =>
      novelsApi.startUploadJob(vars.file, {
        title: vars.title,
        author: vars.author,
        splitStrategy: vars.splitStrategy,
      }),
    onSuccess: (job) => setJobId(job.job_id),
  });

  const job = useQuery({
    queryKey: ["upload-job", jobId],
    queryFn: () => novelsApi.getUploadJob(jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === "completed" || s === "failed" ? false : 800;
    },
  });

  const status = job.data?.status;
  const novelId = job.data?.novel_id;
  useEffect(() => {
    if (status === "completed") {
      qc.invalidateQueries({ queryKey: ["novels"] });
      if (novelId) onCompleted?.(novelId);
    }
  }, [qc, status, novelId, onCompleted]);

  const reset = () => {
    setJobId(null);
    start.reset();
  };

  const isPending =
    start.isPending ||
    (!!jobId && (status === "queued" || status === "running"));

  return {
    start: start.mutate,
    reset,
    job: job.data,
    isPending,
    error: start.error,
  };
}

export function useRenameChapter(novelId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ chapterId, title }: { chapterId: string; title: string }) =>
      novelsApi.renameChapter(novelId, chapterId, title),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["novel", novelId] }),
  });
}

// 删除小说（级联后端清理向量/分析报告/本体）。成功后刷新列表。
export function useDeleteNovel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (novelId: string) => novelsApi.remove(novelId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["novels"] }),
  });
}

export function useMergeChapters(novelId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ firstId, secondId }: { firstId: string; secondId: string }) =>
      novelsApi.mergeChapters(novelId, firstId, secondId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["novel", novelId] }),
  });
}

export function useNovelAnalysis(novelId: string | undefined) {
  return useQuery({
    queryKey: ["novel-analysis", novelId],
    queryFn: () => novelsApi.getAnalysis(novelId!),
    enabled: !!novelId,
  });
}

// 异步分析：发起后台任务 + 轮询进度。任务每完成一个维度即推进进度，
// 期间持续刷新分析结果以增量展示；任务结束（完成/失败）后停止轮询。
export function useAnalyzeNovelJob(novelId: string) {
  const qc = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);

  const start = useMutation({
    mutationFn: (args?: {
      dimensions?: string[];
      providerId?: string;
      modelId?: string;
    }) =>
      novelsApi.startAnalysisJob(
        novelId,
        args?.dimensions ?? [],
        args?.providerId ?? "",
        args?.modelId ?? "",
      ),
    onSuccess: (job) => setJobId(job.job_id),
  });

  const job = useQuery({
    queryKey: ["analysis-job", novelId, jobId],
    queryFn: () => novelsApi.getAnalysisJob(novelId, jobId!),
    enabled: !!jobId,
    // 轮询：未结束时每 1.5s 拉一次；结束后停止。
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === "completed" || s === "failed" ? false : 1500;
    },
  });

  // 进度推进或任务结束时，刷新分析结果与小说状态（增量展示已完成维度）。
  const completed = job.data?.completed;
  const status = job.data?.status;
  useEffect(() => {
    if (!jobId) return;
    qc.invalidateQueries({ queryKey: ["novel-analysis", novelId] });
    if (status === "completed" || status === "failed") {
      qc.invalidateQueries({ queryKey: ["novel", novelId] });
    }
  }, [qc, novelId, jobId, completed, status]);

  const isRunning =
    start.isPending ||
    (!!jobId && (status === "queued" || status === "running"));

  return {
    start: start.mutate,
    error: start.error,
    job: job.data,
    isRunning,
  };
}

export function useLLMProviders() {
  return useQuery({
    queryKey: ["llm-providers"],
    queryFn: () => novelsApi.listLLMProviders(),
    staleTime: 5 * 60 * 1000,
  });
}

export function useLLMModels(providerId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ["llm-models", providerId],
    queryFn: () => novelsApi.listLLMModels(providerId!),
    enabled: !!providerId && enabled,
    staleTime: 5 * 60 * 1000,
  });
}

// 异步入库：发起后台任务 + 按章节轮询进度。长篇小说逐块向量化耗时分钟级，
// 后台执行避免请求超时；任务结束（完成/失败）后停止轮询并刷新小说状态。
export function useIndexNovelKnowledge(novelId: string) {
  const qc = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);

  const start = useMutation({
    mutationFn: (chunkStrategy: string = "by_chapter") =>
      novelsApi.startIndexJob(novelId, chunkStrategy),
    onSuccess: (job) => setJobId(job.job_id),
  });

  const job = useQuery({
    queryKey: ["index-job", novelId, jobId],
    queryFn: () => novelsApi.getIndexJob(novelId, jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === "completed" || s === "failed" ? false : 1000;
    },
  });

  const status = job.data?.status;
  useEffect(() => {
    if (status === "completed" || status === "failed") {
      qc.invalidateQueries({ queryKey: ["novel", novelId] });
    }
  }, [qc, novelId, status]);

  const isPending =
    start.isPending ||
    (!!jobId && (status === "queued" || status === "running"));

  return {
    start: start.mutate,
    job: job.data,
    isPending,
    error: start.error,
  };
}

export function useSearchNovelKnowledge(novelId: string) {
  return useMutation({
    mutationFn: ({ query, topK }: { query: string; topK?: number }) =>
      novelsApi.searchKnowledge(novelId, query, topK ?? 5),
  });
}

// ---- Projects ----
export function useProjects() {
  return useQuery({
    queryKey: ["projects"],
    queryFn: () => projectsApi.list(),
  });
}

export function useProject(id: string | undefined) {
  return useQuery({
    queryKey: ["project", id],
    queryFn: () => projectsApi.get(id!),
    enabled: !!id,
  });
}

export function useCreateProject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateProjectRequest) => projectsApi.create(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });
}

export function useNovelChapters(projectId: string | undefined) {
  return useQuery({
    queryKey: ["novel-chapters", projectId],
    queryFn: () => projectsApi.listNovelChapters(projectId!),
    enabled: !!projectId,
  });
}

export function useImportNovel(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ImportNovelRequest) =>
      projectsApi.importNovel(projectId, body),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["novel-chapters", projectId] }),
  });
}

export function usePlanEpisodes(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (episodes: EpisodeSpec[]) =>
      projectsApi.planEpisodes(projectId, episodes),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["project-episodes", projectId] }),
  });
}

export function useProjectEpisodes(projectId: string | undefined) {
  return useQuery({
    queryKey: ["project-episodes", projectId],
    queryFn: () => projectsApi.listEpisodes(projectId!),
    enabled: !!projectId,
  });
}

export function usePlanFromAnalysis(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (episodeNumbers: number[] = []) =>
      projectsApi.planFromAnalysis(projectId, episodeNumbers),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["project-episodes", projectId] }),
  });
}

// 按目标集数实时调 LLM 生成分集方案：发起后台任务 + 轮询进度。
// 任务结束（完成/失败）后停止轮询，并刷新该项目的真实剧集列表。
export function useEpisodePlanJob(projectId: string) {
  const qc = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);

  const start = useMutation({
    mutationFn: (args?: {
      targetEpisodeCount?: number;
      providerId?: string;
      modelId?: string;
    }) =>
      projectsApi.startEpisodePlanJob(projectId, {
        target_episode_count: args?.targetEpisodeCount ?? 0,
        provider_id: args?.providerId ?? "",
        model_id: args?.modelId ?? "",
      }),
    onSuccess: (job) => setJobId(job.job_id),
  });

  const job = useQuery({
    queryKey: ["episode-plan-job", projectId, jobId],
    queryFn: () => projectsApi.getEpisodePlanJob(projectId, jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === "completed" || s === "failed" ? false : 1500;
    },
  });

  const status = job.data?.status;
  useEffect(() => {
    if (status === "completed") {
      qc.invalidateQueries({ queryKey: ["project-episodes", projectId] });
    }
  }, [qc, projectId, status]);

  const isRunning =
    start.isPending ||
    (!!jobId && (status === "queued" || status === "running"));

  return {
    start: start.mutate,
    error: start.error,
    job: job.data,
    isRunning,
  };
}

// ---- WorkflowRun ----
export function useWorkflowTemplates() {
  return useQuery({
    queryKey: ["workflow-templates"],
    queryFn: () => workflowRunsApi.listTemplates(),
  });
}

export function useWorkflowRun(id: string | undefined) {
  return useQuery({
    queryKey: ["run", id],
    queryFn: () => workflowRunsApi.get(id!),
    enabled: !!id,
  });
}

export function useCreateWorkflowRun() {
  return useMutation({
    mutationFn: (body: CreateWorkflowRunRequest) =>
      workflowRunsApi.create(body),
  });
}

// 通用：对某次运行执行变更动作后，刷新该运行的查询缓存
function useRunMutation<TArgs>(
  runId: string,
  fn: (args: TArgs) => Promise<unknown>,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["run", runId] }),
  });
}

export function useDriveNext(runId: string) {
  return useRunMutation<void>(runId, () => workflowRunsApi.next(runId));
}

export function usePauseRun(runId: string) {
  return useRunMutation<void>(runId, () => workflowRunsApi.pause(runId));
}

export function useResumeRun(runId: string) {
  return useRunMutation<void>(runId, () => workflowRunsApi.resume(runId));
}

export function useRerunStage(runId: string) {
  return useRunMutation(runId, (stage: string) =>
    workflowRunsApi.rerunStage(runId, stage),
  );
}

export function useApproveStage(runId: string) {
  return useRunMutation(
    runId,
    (args: { stage: string; body: ApprovalDecisionRequest }) =>
      workflowRunsApi.approveStage(runId, args.stage, args.body),
  );
}

export function useRejectStage(runId: string) {
  return useRunMutation(
    runId,
    (args: { stage: string; body: ApprovalDecisionRequest }) =>
      workflowRunsApi.rejectStage(runId, args.stage, args.body),
  );
}

// ---- Composition ----
export function useCompose() {
  return useMutation({
    mutationFn: (body: ComposeRequest) => compositionApi.compose(body),
  });
}

// 预览某运行可批量合成的分镜镜头（含自动台词）。
export function useStoryboardPreview(runId: string) {
  return useQuery({
    queryKey: ["storyboard-preview", runId],
    queryFn: () => compositionApi.storyboardPreview(runId),
    enabled: !!runId,
    retry: false,
  });
}

// 一键批量合成该运行剧集的全部已审批镜头。
export function useComposeAll(runId: string) {
  return useMutation({
    mutationFn: () => compositionApi.composeAll(runId),
  });
}

// 合成任务详情：刷新后回放步骤日志与过程资产（不依赖前端缓存）。
export function useComposeJob(jobId: string | undefined) {
  return useQuery({
    queryKey: ["compose-job", jobId],
    queryFn: () => compositionApi.getJob(jobId!),
    enabled: !!jobId,
  });
}

// 按小说聚合其全部合成任务与过程资产，供小说详情页「成片与过程资产」Tab。
export function useNovelComposeArtifacts(novelId: string | undefined) {
  return useQuery({
    queryKey: ["novel-compose-artifacts", novelId],
    queryFn: () => compositionApi.novelArtifacts(novelId!),
    enabled: !!novelId,
  });
}

// 按项目聚合其全部剧集的合成任务与过程资产，供项目详情页「成片与过程资产」Tab。
export function useProjectComposeArtifacts(projectId: string | undefined) {
  return useQuery({
    queryKey: ["project-compose-artifacts", projectId],
    queryFn: () => compositionApi.projectArtifacts(projectId!),
    enabled: !!projectId,
  });
}
