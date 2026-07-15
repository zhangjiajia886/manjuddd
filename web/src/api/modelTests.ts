import { apiFetch } from "./client";
import type {
  GeneratePromptRequest,
  GeneratePromptResponse,
  ModelTestCatalogResponse,
  ModelTestHistoryEntryResponse,
  ModelTestRunRequest,
  ModelTestRunResponse,
} from "./types";

export const modelTestsApi = {
  list: () => apiFetch<ModelTestCatalogResponse>("/model-tests"),
  run: (itemId: string, body: ModelTestRunRequest = {}) =>
    apiFetch<ModelTestRunResponse>(`/model-tests/${itemId}/run`, {
      method: "POST",
      body,
      timeoutMs: 600_000,
    }),
  history: (itemId: string) =>
    apiFetch<ModelTestHistoryEntryResponse[]>(
      `/model-tests/${itemId}/history`,
    ),
  generatePrompt: (body: GeneratePromptRequest) =>
    apiFetch<GeneratePromptResponse>("/model-tests/generate-prompt", {
      method: "POST",
      body,
      timeoutMs: 120_000,
    }),
};
