import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Camera } from "lucide-react";
import type { ProjectResponse, SceneResponse } from "@/api/types";
import { scenesApi } from "@/api/shots";
import { projectsApi } from "@/api/projects";
import { Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  LoadingState,
} from "@/admin/components";

// 场景管理：跨项目展示分镜聚合展开的场次，用所属项目区分，支持按项目筛选。
export function ScenesPage() {
  const [projectId, setProjectId] = useState("");

  const projectsQ = useQuery({
    queryKey: ["admin", "projects"],
    queryFn: () => projectsApi.list(),
  });
  const scenesQ = useQuery({
    queryKey: ["admin", "scenes", projectId],
    queryFn: () => scenesApi.list(projectId || undefined),
  });

  const projectTitle = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of projectsQ.data ?? []) map.set(p.id, p.title);
    return map;
  }, [projectsQ.data]);

  const columns = useMemo<ColumnDef<SceneResponse, unknown>[]>(
    () => [
      { header: "#", accessorKey: "index" },
      { header: "地点", accessorKey: "location" },
      { header: "时间", accessorKey: "time_of_day" },
      {
        header: "所属项目",
        accessorFn: (s) => projectTitle.get(s.project_id) ?? s.project_id,
        cell: ({ row }) => (
          <span className="text-text-mid">
            {projectTitle.get(row.original.project_id) ??
              (row.original.project_id
                ? row.original.project_id.slice(0, 8)
                : "—")}
          </span>
        ),
      },
      {
        header: "出场角色",
        accessorFn: (s) => s.characters.length,
        cell: ({ row }) => (
          <span className="text-text-mid">
            {row.original.characters.length} 个
          </span>
        ),
      },
      {
        header: "戏剧目标",
        accessorKey: "dramatic_goal",
        cell: ({ row }) => (
          <span className="line-clamp-1 max-w-xs text-text-mid">
            {row.original.dramatic_goal || "—"}
          </span>
        ),
      },
    ],
    [projectTitle],
  );

  return (
    <div>
      <PageHeader
        title="场景管理"
        description="跨项目展示分镜场次（地点/时间/出场角色）· 只读，用所属项目区分"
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

      {scenesQ.isLoading ? (
        <LoadingState />
      ) : scenesQ.isError ? (
        <ErrorState error={scenesQ.error} onRetry={() => scenesQ.refetch()} />
      ) : (
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <Camera size={16} className="text-cyan" />
            场景列表 · {scenesQ.data?.length ?? 0} 个
          </div>
          <DataTable
            columns={columns}
            data={scenesQ.data ?? []}
            searchPlaceholder="搜索地点…"
            exportable
            exportFileName="scenes.csv"
            emptyLabel="暂无场景（需先完成分镜阶段，且后端开启创作域持久化）"
          />
        </Card>
      )}
    </div>
  );
}
