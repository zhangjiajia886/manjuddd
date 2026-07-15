// 手写领域类型（M1 闭环用）。M0 完成后可用 `pnpm gen:api` 从中台
// /openapi.json 生成 types.gen.ts 替换之，保证与后端契约强一致。

export interface ProjectResponse {
  id: string;
  title: string;
  genre: string;
  status: string;
  total_episodes: number;
  novel_id?: string | null;
  novel_title?: string | null;
}

export interface CreateProjectRequest {
  title: string;
  genre: string;
  synopsis?: string;
  platform: string;
  target_duration_sec: number;
  aspect_ratio?: string;
  total_episodes: number;
  novel_id?: string | null;
}

export interface ImportNovelRequest {
  chapter_number: number;
  title: string;
  content: string;
  summary?: string;
}

export interface NovelChapterResponse {
  id: string;
  chapter_number: number;
  title: string;
}

export interface NovelChapterDetailResponse {
  id: string;
  chapter_number: number;
  title: string;
  content: string;
  summary: string;
}

// ---- Novel 全局原料库（二期）----
export type AnalysisStatus = "not_started" | "running" | "completed";
export type KnowledgeStatus = "not_indexed" | "indexing" | "indexed";

export interface CreateNovelRequest {
  title: string;
  author?: string;
  content?: string;
  split_strategy?: "auto" | "single";
}

export interface NovelChapterFull {
  id: string;
  chapter_number: number;
  title: string;
  content: string;
  word_count: number;
}

export interface NovelResponse {
  id: string;
  title: string;
  author: string;
  chapter_count: number;
  word_count: number;
  analysis_status: AnalysisStatus;
  knowledge_status: KnowledgeStatus;
  // 检索元数据：分析完成后自动从报告提取，供列表搜索/筛选；未分析时为空。
  genre: string;
  tags: string[];
  description: string;
}

export interface NovelDetailResponse extends NovelResponse {
  chapters: NovelChapterFull[];
}

// ---- 小说分析（9 维度 · 二期）----
export type DimensionStatus = "pending" | "completed" | "failed";

export interface DimensionResultResponse {
  dimension: string;
  label: string;
  status: DimensionStatus;
  payload: Record<string, unknown>;
  error: string;
}

export interface NovelAnalysisResponse {
  novel_id: string;
  is_complete: boolean;
  dimensions: DimensionResultResponse[];
}

// 异步分析任务状态（前端轮询）
export type AnalysisJobStatus = "queued" | "running" | "completed" | "failed";

export interface AnalysisJobResponse {
  job_id: string;
  novel_id: string;
  status: AnalysisJobStatus;
  total: number;
  completed: number;
  error: string;
}

// 异步上传任务状态（前端轮询进度条）
export type UploadJobStage =
  | "queued"
  | "decoding"
  | "splitting"
  | "saving"
  | "done";

export interface UploadJobResponse {
  job_id: string;
  status: AnalysisJobStatus;
  stage: UploadJobStage;
  progress: number;
  novel_id: string;
  title: string;
  chapter_count: number;
  error: string;
}

// ---- LLM 供应商与模型选择（小说分析真实化 · 二期）----
export interface LLMProviderResponse {
  provider_id: string;
  name: string;
  default_model: string;
  models_listable: boolean;
}

export interface LLMModelsResponse {
  provider_id: string;
  models: string[];
}

export interface ModelTestParamOption {
  value: string;
  label: string;
}

export interface ModelTestParamField {
  key: string;
  label: string;
  type: "text" | "number" | "select";
  default?: unknown;
  options: ModelTestParamOption[];
  min?: number | null;
  max?: number | null;
  help: string;
}

export interface ModelTestItemResponse {
  id: string;
  category: string;
  provider_id: string;
  provider_label: string;
  model_label: string;
  model_id?: string | null;
  supported: boolean;
  configured: boolean;
  ready: boolean;
  missing_requirements: string[];
  notes: string;
  supports_prompt: boolean;
  supports_reference_image: boolean;
  default_prompt: string;
  param_schema: ModelTestParamField[];
  prompt_presets: string[];
  model_options: ModelTestParamOption[];
}

export interface ModelTestCategoryResponse {
  category: string;
  label: string;
  items: ModelTestItemResponse[];
}

export interface ModelTestCatalogResponse {
  categories: ModelTestCategoryResponse[];
}

export interface ModelTestRunRequest {
  prompt?: string | null;
  reference_image_base64?: string | null;
  params?: Record<string, unknown>;
  model_id?: string | null;
}

export interface GeneratePromptRequest {
  intent?: string;
  category?: string;
  count?: number;
  provider_id?: string | null;
  model_id?: string | null;
}

export interface GeneratePromptResponse {
  suggestions: string[];
}

export interface ModelTestRunResponse {
  item_id: string;
  category: string;
  provider_id: string;
  succeeded: boolean;
  latency_ms?: number | null;
  summary: string;
  response_snapshot: Record<string, unknown>;
  error?: string | null;
}

export interface ModelTestHistoryEntryResponse {
  id: string;
  item_id: string;
  category: string;
  provider_id: string;
  prompt: string;
  params: Record<string, unknown>;
  has_reference_image: boolean;
  succeeded: boolean;
  latency_ms?: number | null;
  summary: string;
  response_snapshot: Record<string, unknown>;
  error?: string | null;
  created_at: string;
}

// ---- 小说知识库（原著语义库 · 二期）----
export interface IndexNovelKnowledgeResponse {
  novel_id: string;
  chunk_count: number;
  knowledge_status: KnowledgeStatus;
}

// 异步知识库入库任务状态（前端轮询进度条）
export interface IndexJobResponse {
  job_id: string;
  novel_id: string;
  status: AnalysisJobStatus;
  total: number;
  completed: number;
  chunk_count: number;
  error: string;
}

export interface NovelKnowledgeHitResponse {
  chunk_id: string;
  chapter_number: number;
  chapter_title: string;
  snippet: string;
  score: number;
}

// 小说知识库 RAG 流式问答（SSE）：先收 sources，再逐块收 delta，最后 done。
export interface NovelQASource {
  chunk_id: string;
  chapter_number: number;
  chapter_title: string;
  snippet: string;
  score: number;
}

export interface AskNovelKnowledgeBody {
  question: string;
  top_k?: number;
  provider_id?: string;
  model_id?: string;
}

export interface EpisodeSpec {
  episode_number: number;
  title: string;
  synopsis?: string;
}

export interface EpisodeResponse {
  id: string;
  episode_number: number;
  title: string;
  status: string;
  source_chapter_range?: [number, number] | null;
}

// 按目标集数实时生成分集方案的后台任务（前端轮询进度）
export interface GenerateEpisodePlanRequest {
  target_episode_count?: number;
  provider_id?: string;
  model_id?: string;
}

export interface EpisodePlanJobResponse {
  job_id: string;
  project_id: string;
  status: AnalysisJobStatus;
  total: number;
  completed: number;
  error: string;
}

export interface StageRunResponse {
  stage_name: string;
  status: string;
  label?: string | null;
  result?: string | null;
  error_message?: string | null;
}

export interface WorkflowRunResponse {
  id: string;
  template_id: string;
  project_id: string;
  episode_id: string | null;
  status: string;
  version: number;
  stages: StageRunResponse[];
}

export interface CreateWorkflowRunRequest {
  template_id: string;
  project_id: string;
  episode_id?: string | null;
}

export interface WorkflowTemplateStageResponse {
  stage_name: string;
  stage_type: string;
  approval_policy: string;
  depends_on: string[];
}

export interface WorkflowTemplateResponse {
  template_id: string;
  version: number;
  name: string;
  platform: string;
  enabled: boolean;
  stages: WorkflowTemplateStageResponse[];
}

export interface ApprovalDecisionRequest {
  reviewer_id: string;
  comment?: string;
}

export interface DialogueLineInput {
  shot_id: string;
  character: string;
  text: string;
  emotion?: string;
}

export interface ComposeRequest {
  episode_id: string;
  storyboard_id: string;
  dialogue: DialogueLineInput[];
  simulate_failure?: boolean;
  job_id?: string | null;
}

export interface FinalVideoResponse {
  id: string;
  episode_id: string;
  version: number;
  artifact_id: string;
  duration_sec: number;
}

export interface FinalReviewRequest {
  reviewer_id: string;
  decision: "approved" | "rejected";
  comment?: string;
}

export interface FinalReviewResponse {
  id: string;
  final_video_id: string;
  reviewer_id: string;
  decision: string;
  comment: string;
}

export interface EpisodeFinalVideosResponse {
  episode_id: string;
  final_videos: FinalVideoResponse[];
  reviews: FinalReviewResponse[];
}

export interface PublishPackageRequest {
  final_video_id: string;
  platform: string;
  width: number;
  height: number;
  bitrate_kbps: number;
  container: string;
  max_duration_sec?: number | null;
}

export interface PublishPackageResponse {
  id: string;
  final_video_id: string;
  platform: string;
  width: number;
  height: number;
  bitrate_kbps: number;
  container: string;
  max_duration_sec?: number | null;
}

export interface ComposeLogEntryResponse {
  step: string;
  title: string;
  detail: string;
  status: string;
  artifact_ids: string[];
}

export interface ComposeArtifactResponse {
  id: string;
  artifact_type: string;
  status: string;
  uri: string;
  novel_id: string | null;
  compose_job_id: string | null;
  compose_step: string | null;
  shot_id: string | null;
  revision: number;
  created_at: string | null;
  content_type: string | null;
  duration_sec: number | null;
  byte_size: number | null;
  playable: boolean;
  content_url: string | null;
}

export interface ComposeArtifactDetailResponse extends ComposeArtifactResponse {
  editable_payload: Record<string, unknown> | null;
}

export interface ComposeJobDetailResponse {
  job_id: string;
  episode_id: string;
  novel_id: string | null;
  status: string;
  attempts: number;
  error_message: string | null;
  final_video: FinalVideoResponse | null;
  intermediate_artifact_ids: string[];
  logs: ComposeLogEntryResponse[];
  artifacts: ComposeArtifactResponse[];
}

export interface NovelComposeArtifactsResponse {
  novel_id: string;
  jobs: ComposeJobDetailResponse[];
  final_videos: FinalVideoResponse[];
}

export interface ProjectEpisodeComposeArtifacts {
  episode_id: string;
  episode_number: number | null;
  title: string | null;
  jobs: ComposeJobDetailResponse[];
}

export interface ProjectComposeArtifactsResponse {
  project_id: string;
  novel_id: string | null;
  episodes: ProjectEpisodeComposeArtifacts[];
}

export interface ComposeResponse {
  job_id: string;
  status: string;
  attempts: number;
  intermediate_artifact_ids: string[];
  error_message: string | null;
  final_video: FinalVideoResponse | null;
  subtitle_artifact_id: string | null;
  logs: ComposeLogEntryResponse[];
}

export interface ShotPreviewResponse {
  shot_id: string;
  shot_index: number;
  shot_size: string;
  duration_sec: number;
  description: string;
  character: string;
  dialogue: string;
  emotion: string;
}

export interface StoryboardComposePreviewResponse {
  episode_id: string;
  storyboard_id: string;
  shot_count: number;
  total_duration_sec: number;
  shots: ShotPreviewResponse[];
}

export interface CharacterResponse {
  id: string;
  project_id: string;
  name: string;
  role: string;
  visual_identity_status: string;
  has_profile: boolean;
  has_visual_bible: boolean;
  has_voice_profile: boolean;
  reference_asset_count: number;
  costume_count: number;
}

export interface SceneResponse {
  id: string;
  project_id: string;
  episode_id: string;
  storyboard_id: string;
  index: number;
  location: string;
  time_of_day: string;
  characters: string[];
  dramatic_goal: string;
}

export interface ShotResponse {
  id: string;
  project_id: string;
  episode_id: string;
  storyboard_id: string;
  scene_id: string;
  shot_index: number;
  duration_sec: number;
  shot_size: string;
  dramatic_purpose: string;
  location: string;
  character_ids: string[];
  has_image: boolean;
  has_video: boolean;
  locked: boolean;
}

export type ProgressEventType =
  | "stage.progress"
  | "stage.node"
  | "approval.requested"
  | "workflow.completed"
  | "artifact.generated"
  | "artifact.locked";

export interface ProgressEvent {
  event_type: ProgressEventType | string;
  workflow_run_id: string;
  payload: Record<string, unknown>;
  occurred_at?: string;
}
