import { apiFetch } from "./client";

// ---- 图片知识库 ----
export interface IngestImageRequest {
  title: string;
  image_type: "png" | "jpeg" | "webp";
  uri: string;
  content_base64: string;
  tags?: string[];
  run_ocr?: boolean;
  width?: number | null;
  height?: number | null;
}

export interface ImageAssetResponse {
  id: string;
  title: string;
  image_type: string;
  uri: string;
  status: string;
  ocr_text: string;
  tags: string[];
  has_embedding: boolean;
}

export interface ImageSearchRequest {
  content_base64: string;
  ocr_text?: string;
  top_k?: number;
  required_tags?: string[];
  approved_only?: boolean;
  exclude_failure_cases?: boolean;
}

export interface ImageCitationResponse {
  asset_id: string;
  uri: string;
  title: string;
  score: number;
}

export const imageKnowledgeApi = {
  ingest: (body: IngestImageRequest) =>
    apiFetch<ImageAssetResponse>("/image-assets", { method: "POST", body }),

  approve: (assetId: string) =>
    apiFetch<ImageAssetResponse>(`/image-assets/${assetId}/approve`, {
      method: "POST",
    }),

  search: (body: ImageSearchRequest) =>
    apiFetch<ImageCitationResponse[]>("/image-search", {
      method: "POST",
      body,
    }),
};

// ---- 视频知识库 ----
export interface IngestVideoRequest {
  title: string;
  video_type: "mp4" | "mov" | "webm";
  uri: string;
  content_base64: string;
  duration_ms: number;
  frame_interval_ms?: number;
  tags?: string[];
}

export interface VideoSegmentResponse {
  id: string;
  index: number;
  start_ms: number;
  end_ms: number;
  subtitle: string;
  frame_count: number;
  has_embedding: boolean;
}

export interface VideoAssetResponse {
  id: string;
  title: string;
  video_type: string;
  uri: string;
  duration_ms: number;
  status: string;
  tags: string[];
  segments: VideoSegmentResponse[];
}

export interface VideoSegmentSearchRequest {
  query: string;
  top_k?: number;
  required_tags?: string[];
  approved_only?: boolean;
}

export interface VideoCitationResponse {
  asset_id: string;
  segment_id: string;
  uri: string;
  start_ms: number;
  end_ms: number;
  subtitle: string;
  score: number;
}

export const videoKnowledgeApi = {
  ingest: (body: IngestVideoRequest) =>
    apiFetch<VideoAssetResponse>("/video-assets", {
      method: "POST",
      body,
      timeoutMs: 120_000,
    }),

  approve: (assetId: string) =>
    apiFetch<VideoAssetResponse>(`/video-assets/${assetId}/approve`, {
      method: "POST",
    }),

  searchSegments: (body: VideoSegmentSearchRequest) =>
    apiFetch<VideoCitationResponse[]>("/video-segment-search", {
      method: "POST",
      body,
    }),
};

// 文件 → base64（去掉 data URL 前缀），供图片/视频入库。
export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      const comma = result.indexOf(",");
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
