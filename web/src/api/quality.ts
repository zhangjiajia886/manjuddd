import { apiFetch } from "./client";

// 与后端 domain/quality.py 的 QualityMetric / ReviewSource 同源镜像。
export type QualityMetric =
  | "character_consistency"
  | "style_consistency"
  | "composition_quality"
  | "motion_stability"
  | "face_quality"
  | "hand_quality"
  | "text_artifact"
  | "story_relevance"
  | "emotion_accuracy"
  | "audio_naturalness"
  | "platform_fit";

export type ReviewSource =
  | "auto_score"
  | "reviewer_score"
  | "director_score"
  | "audience_proxy_score";

export interface MetricScoreInput {
  metric: QualityMetric;
  score: number;
}

export interface CreateQualityReviewRequest {
  artifact_id: string;
  source: ReviewSource;
  reviewer_id?: string | null;
  comment?: string;
  metric_scores: MetricScoreInput[];
}

export interface QualityReviewResponse {
  id: string;
  artifact_id: string;
  source: string;
  reviewer_id: string | null;
  comment: string;
  metric_scores: Record<string, number>;
}

export const METRIC_LABELS: Record<QualityMetric, string> = {
  character_consistency: "角色一致性",
  style_consistency: "风格一致性",
  composition_quality: "构图质量",
  motion_stability: "运动稳定性",
  face_quality: "面部质量",
  hand_quality: "手部质量",
  text_artifact: "文字伪影",
  story_relevance: "剧情相关性",
  emotion_accuracy: "情绪准确性",
  audio_naturalness: "音频自然度",
  platform_fit: "平台适配",
};

export const REVIEW_SOURCE_LABELS: Record<ReviewSource, string> = {
  auto_score: "自动评分",
  reviewer_score: "审核评分",
  director_score: "导演评分",
  audience_proxy_score: "受众代理评分",
};

export const ALL_METRICS = Object.keys(METRIC_LABELS) as QualityMetric[];

export const qualityApi = {
  createReview: (body: CreateQualityReviewRequest) =>
    apiFetch<QualityReviewResponse>("/quality-reviews", {
      method: "POST",
      body,
    }),
};
