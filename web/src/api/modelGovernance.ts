import { apiFetch } from "./client";

// ---- 调用点与绑定 ----
export interface ModelBindingResponse {
  binding_id: string;
  call_point_id: string;
  provider_id: string;
  model_id: string;
  is_default: boolean;
}

export interface ModelCallPointResponse {
  call_point_id: string;
  name: string;
  modality: string;
  requires_structured_output: boolean;
  requires_reference_image: boolean;
  is_async_media: boolean;
  default_binding: ModelBindingResponse | null;
}

export interface PutModelBindingRequest {
  provider_id: string;
  model_id: string;
  is_default?: boolean;
}

// ---- 批量评测 ----
export interface ScoreWeightsInput {
  quality?: number;
  latency?: number;
  cost?: number;
}

export interface RunModelTrialRequest {
  call_point_id: string;
  input_text: string;
  model_ids: string[];
  score_weights?: ScoreWeightsInput | null;
}

export interface ModelTrialResultResponse {
  model_id: string;
  platform: string;
  output: string | null;
  output_type: string | null;
  latency_ms: number;
  cost_cny: number;
  prompt_tokens: number;
  completion_tokens: number;
  quality_score: number | null;
  comprehensive_score: number | null;
  error: string | null;
  succeeded: boolean;
}

export interface ModelTrialSessionResponse {
  session_id: string;
  call_point_id: string;
  modality: string;
  model_ids: string[];
  results: ModelTrialResultResponse[];
  ranked_model_ids: string[];
}

export interface ManualScoreRequest {
  model_id: string;
  score: number;
  score_weights?: ScoreWeightsInput | null;
}

export interface SelectBestRequest {
  reason?: string;
  decided_by?: string | null;
  write_binding?: boolean;
}

export interface ModelSelectionDecisionResponse {
  decision_id: string;
  call_point_id: string;
  provider_id: string;
  model_id: string;
  comprehensive_score: number | null;
  reason: string;
  binding_written: boolean;
}

// ---- 治理统计 ----
export interface ModelStatsResponse {
  model_id: string;
  provider_id: string;
  total_calls: number;
  success_calls: number;
  failed_calls: number;
  success_rate: number;
  failure_rate: number;
  avg_latency_ms: number;
  total_cost: number;
  avg_cost: number;
}

export interface ModelScorecardResponse {
  model_id: string;
  provider_id: string;
  quality_score: number;
  comprehensive_score: number;
  stats: ModelStatsResponse;
}

export interface ModelComparisonRowResponse {
  model_id: string;
  provider_id: string;
  sample_outputs: Record<string, unknown>[];
  stats: ModelStatsResponse;
}

export interface ScorecardWeightsInput {
  quality?: number;
  stability?: number;
  cost?: number;
  latency?: number;
}

export interface SelectDefaultModelRequest {
  cost_budget?: number | null;
  latency_budget_ms?: number | null;
  min_success_rate?: number;
  min_quality_score?: number;
  quality_scores?: Record<string, number>;
  weights?: ScorecardWeightsInput | null;
}

// ---- A/B 测试 ----
export interface PromptVariantInput {
  template_id: string;
  version: number;
  body: string;
}

export interface ABTestRequest {
  call_point_id: string;
  model_id: string;
  variant_a: PromptVariantInput;
  variant_b: PromptVariantInput;
  inputs: Record<string, unknown>[];
}

export interface VariantOutcomeResponse {
  template_id: string;
  version: number;
  total: number;
  success: number;
  success_rate: number;
  avg_latency_ms: number;
  avg_cost: number;
}

export interface ABTestReportResponse {
  variant_a: VariantOutcomeResponse;
  variant_b: VariantOutcomeResponse;
  winner_template_id: string | null;
  winner_version: number | null;
}

export const modelGovernanceApi = {
  // 调用点与绑定
  listCallPoints: () =>
    apiFetch<ModelCallPointResponse[]>("/model-call-points"),

  putBinding: (callPointId: string, body: PutModelBindingRequest) =>
    apiFetch<ModelBindingResponse>(`/model-bindings/${callPointId}`, {
      method: "PUT",
      body,
    }),

  // 批量评测
  runTrial: (body: RunModelTrialRequest) =>
    apiFetch<ModelTrialSessionResponse>("/model-trials/run", {
      method: "POST",
      body,
      timeoutMs: 120_000,
    }),

  scoreTrial: (sessionId: string, body: ManualScoreRequest) =>
    apiFetch<ModelTrialSessionResponse>(`/model-trials/${sessionId}/score`, {
      method: "POST",
      body,
    }),

  selectBest: (sessionId: string, body: SelectBestRequest) =>
    apiFetch<ModelSelectionDecisionResponse>(
      `/model-trials/${sessionId}/select`,
      { method: "POST", body },
    ),

  // 治理统计
  stats: (callPointId: string) =>
    apiFetch<ModelStatsResponse[]>(
      `/model-governance/${callPointId}/stats`,
    ),

  scorecards: (callPointId: string) =>
    apiFetch<ModelScorecardResponse[]>(
      `/model-governance/${callPointId}/scorecards`,
    ),

  compare: (callPointId: string, sampleLimit = 3) =>
    apiFetch<ModelComparisonRowResponse[]>(
      `/model-governance/${callPointId}/compare?sample_limit=${sampleLimit}`,
    ),

  selectDefault: (callPointId: string, body: SelectDefaultModelRequest) =>
    apiFetch<ModelScorecardResponse>(
      `/model-governance/${callPointId}/select-default`,
      { method: "POST", body },
    ),

  // A/B 测试
  runAbTest: (body: ABTestRequest) =>
    apiFetch<ABTestReportResponse>("/prompt-ab-tests", {
      method: "POST",
      body,
      timeoutMs: 120_000,
    }),
};
