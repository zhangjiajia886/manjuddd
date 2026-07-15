import { apiFetch } from "./client";

export interface SecretViewResponse {
  is_set: boolean;
  masked: string;
}

export interface ConfigFieldResponse {
  key: string;
  category: string;
  value_type: string;
  label: string;
  description?: string | null;
  value?: unknown;
  secret?: SecretViewResponse | null;
  editable: boolean;
  requires_restart: boolean;
}

export interface ConfigCategoryResponse {
  category: string;
  fields: ConfigFieldResponse[];
}

export interface RuntimeConfigResponse {
  categories: ConfigCategoryResponse[];
}

export interface HealthResponse {
  status?: string;
  [k: string]: unknown;
}

export const systemApi = {
  getConfig: () => apiFetch<RuntimeConfigResponse>("/config"),
  getHealth: () => apiFetch<HealthResponse>("/health"),
  getRuntimeConfig: () => apiFetch<Record<string, unknown>>("/runtime-config"),
};
