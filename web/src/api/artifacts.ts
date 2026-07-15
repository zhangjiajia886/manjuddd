import { apiFetch } from "./client";

export interface ArtifactResponse {
  id: string;
  artifact_type: string;
  status: string;
  uri: string;
}

export const artifactsApi = {
  get: (id: string) => apiFetch<ArtifactResponse>(`/artifacts/${id}`),

  lock: (id: string) =>
    apiFetch<ArtifactResponse>(`/artifacts/${id}/lock`, { method: "POST" }),
};
