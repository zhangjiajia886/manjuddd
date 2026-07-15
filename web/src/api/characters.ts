import { apiFetch } from "./client";
import type { CharacterResponse } from "./types";

export const charactersApi = {
  // 跨项目角色列表；传 projectId 则按项目过滤。
  list: (projectId?: string) =>
    apiFetch<CharacterResponse[]>(
      projectId
        ? `/characters?project_id=${encodeURIComponent(projectId)}`
        : "/characters",
    ),

  get: (id: string) => apiFetch<CharacterResponse>(`/characters/${id}`),
};
