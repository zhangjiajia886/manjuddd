import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Users } from "lucide-react";
import type { CharacterResponse, ProjectResponse } from "@/api/types";
import { charactersApi } from "@/api/characters";
import { projectsApi } from "@/api/projects";
import { Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  LoadingState,
} from "@/admin/components";

const ROLE_LABEL: Record<string, string> = {
  protagonist: "主角",
  supporting: "配角",
  extra: "群演",
};

const VISUAL_STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  locked: "已锁定",
};

function Dot({ ok }: { ok: boolean }) {
  return (
    <span
      className={`inline-block h-2 w-2 rounded-full ${
        ok ? "bg-jade" : "bg-border"
      }`}
    />
  );
}

// 角色管理：跨项目展示所有角色，用「所属项目」列区分，支持按项目筛选。
export function CharactersPage() {
  const [projectId, setProjectId] = useState("");

  const projectsQ = useQuery({
    queryKey: ["admin", "projects"],
    queryFn: () => projectsApi.list(),
  });
  const charactersQ = useQuery({
    queryKey: ["admin", "characters", projectId],
    queryFn: () => charactersApi.list(projectId || undefined),
  });

  const projectTitle = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of projectsQ.data ?? []) map.set(p.id, p.title);
    return map;
  }, [projectsQ.data]);

  const columns = useMemo<ColumnDef<CharacterResponse, unknown>[]>(
    () => [
      { header: "角色名", accessorKey: "name" },
      {
        header: "定位",
        accessorFn: (c) => ROLE_LABEL[c.role] ?? c.role,
      },
      {
        header: "所属项目",
        accessorFn: (c) => projectTitle.get(c.project_id) ?? c.project_id,
        cell: ({ row }) => (
          <span className="text-text-mid">
            {projectTitle.get(row.original.project_id) ??
              row.original.project_id.slice(0, 8)}
          </span>
        ),
      },
      {
        header: "视觉身份",
        accessorFn: (c) =>
          VISUAL_STATUS_LABEL[c.visual_identity_status] ??
          c.visual_identity_status,
        cell: ({ row }) => {
          const locked = row.original.visual_identity_status === "locked";
          return (
            <span
              className={`rounded-full border px-2 py-0.5 text-xs ${
                locked
                  ? "border-jade/40 bg-jade/10 text-jade"
                  : "border-border text-text-mid"
              }`}
            >
              {VISUAL_STATUS_LABEL[row.original.visual_identity_status] ??
                row.original.visual_identity_status}
            </span>
          );
        },
      },
      {
        header: "档案",
        cell: ({ row }) => <Dot ok={row.original.has_profile} />,
      },
      {
        header: "视觉圣经",
        cell: ({ row }) => <Dot ok={row.original.has_visual_bible} />,
      },
      {
        header: "声纹",
        cell: ({ row }) => <Dot ok={row.original.has_voice_profile} />,
      },
      {
        header: "参考图",
        accessorKey: "reference_asset_count",
      },
      {
        header: "服装",
        accessorKey: "costume_count",
      },
    ],
    [projectTitle],
  );

  return (
    <div>
      <PageHeader
        title="角色管理"
        description="跨项目展示所有角色，用所属项目区分 · 视觉圣经/参考图/声纹完备度只读概览"
      />

      <Card className="mb-4">
        <div className="flex items-end gap-3">
          <div className="w-72">
            <div className="mb-1.5 text-xs text-text-mid">按项目筛选</div>
            <select
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            >
              <option value="">全部项目</option>
              {(projectsQ.data ?? []).map((p: ProjectResponse) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Card>

      {charactersQ.isLoading ? (
        <LoadingState />
      ) : charactersQ.isError ? (
        <ErrorState
          error={charactersQ.error}
          onRetry={() => charactersQ.refetch()}
        />
      ) : (
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <Users size={16} className="text-cyan" />
            角色列表 · {charactersQ.data?.length ?? 0} 个
          </div>
          <DataTable
            columns={columns}
            data={charactersQ.data ?? []}
            searchPlaceholder="搜索角色名…"
            exportable
            exportFileName="characters.csv"
            emptyLabel="暂无角色（需先在创作流程中建立角色，且后端开启创作域持久化）"
          />
        </Card>
      )}
    </div>
  );
}
