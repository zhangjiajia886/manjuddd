import { useMemo, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Clapperboard, Image, Film, Lock } from "lucide-react";
import type { ProjectResponse, ShotResponse } from "@/api/types";
import { shotsApi } from "@/api/shots";
import type { ShotRerunResponse } from "@/api/shots";
import { projectsApi } from "@/api/projects";
import { Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  LoadingState,
  ConfirmDialog,
} from "@/admin/components";

const SHOT_SIZE_LABEL: Record<string, string> = {
  extreme_wide: "大远景",
  wide: "远景",
  medium: "中景",
  close_up: "特写",
  extreme_close_up: "大特写",
};

// 镜头管理：跨项目展示分镜聚合展开的镜头，用所属项目区分，支持单镜出图/出视频重跑。
export function ShotsPage() {
  const [projectId, setProjectId] = useState("");
  const [rerun, setRerun] = useState<{
    shot: ShotResponse;
    step: "image" | "video";
  } | null>(null);
  const [lastResult, setLastResult] = useState<ShotRerunResponse | null>(null);

  const projectsQ = useQuery({
    queryKey: ["admin", "projects"],
    queryFn: () => projectsApi.list(),
  });
  const shotsQ = useQuery({
    queryKey: ["admin", "shots", projectId],
    queryFn: () => shotsApi.list(projectId || undefined),
  });

  const rerunMut = useMutation({
    mutationFn: () => shotsApi.rerunStep(rerun!.shot.id, rerun!.step),
    onSuccess: (res) => {
      setLastResult(res);
      setRerun(null);
      shotsQ.refetch();
    },
  });

  const projectTitle = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of projectsQ.data ?? []) map.set(p.id, p.title);
    return map;
  }, [projectsQ.data]);

  const columns = useMemo<ColumnDef<ShotResponse, unknown>[]>(
    () => [
      { header: "#", accessorKey: "shot_index" },
      {
        header: "景别",
        accessorFn: (s) => SHOT_SIZE_LABEL[s.shot_size] ?? s.shot_size,
      },
      { header: "时长", accessorFn: (s) => `${s.duration_sec}s` },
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
        header: "目的",
        accessorKey: "dramatic_purpose",
        cell: ({ row }) => (
          <span className="line-clamp-1 max-w-xs text-text-mid">
            {row.original.dramatic_purpose || "—"}
          </span>
        ),
      },
      {
        header: "产物",
        cell: ({ row }) => (
          <div className="flex items-center gap-2 text-xs">
            <span
              className={
                row.original.has_image ? "text-jade" : "text-text-low"
              }
            >
              图{row.original.has_image ? "✓" : "—"}
            </span>
            <span
              className={
                row.original.has_video ? "text-jade" : "text-text-low"
              }
            >
              视频{row.original.has_video ? "✓" : "—"}
            </span>
          </div>
        ),
      },
      {
        header: "重跑",
        id: "actions",
        cell: ({ row }) =>
          row.original.locked ? (
            <span className="flex items-center gap-1 text-xs text-amber">
              <Lock size={12} /> 已锁定
            </span>
          ) : (
            <div className="flex items-center gap-2">
              <button
                onClick={() => setRerun({ shot: row.original, step: "image" })}
                className="flex items-center gap-1 text-xs text-cyan hover:underline"
              >
                <Image size={13} /> 出图
              </button>
              <button
                onClick={() => setRerun({ shot: row.original, step: "video" })}
                className="flex items-center gap-1 text-xs text-gold hover:underline"
              >
                <Film size={13} /> 出视频
              </button>
            </div>
          ),
      },
    ],
    [projectTitle],
  );

  return (
    <div>
      <PageHeader
        title="镜头管理"
        description="跨项目展示分镜镜头 · 用所属项目区分 · 单镜出图/出视频局部重跑（已锁定镜头跳过）"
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

      {lastResult && (
        <Card className="mb-4">
          <div className="text-sm">
            {lastResult.skipped ? (
              <span className="text-amber">
                镜头 {lastResult.shot_id.slice(0, 8)} 已锁定，重跑跳过
              </span>
            ) : lastResult.succeeded ? (
              <span className="text-jade">
                镜头 {lastResult.shot_id.slice(0, 8)} 重跑成功 · 新制品{" "}
                {(
                  lastResult.image_artifact_id ||
                  lastResult.video_artifact_id ||
                  ""
                ).slice(0, 8)}
              </span>
            ) : (
              <span className="text-rose">
                重跑失败：{lastResult.error_message}
              </span>
            )}
          </div>
        </Card>
      )}

      {shotsQ.isLoading ? (
        <LoadingState />
      ) : shotsQ.isError ? (
        <ErrorState error={shotsQ.error} onRetry={() => shotsQ.refetch()} />
      ) : (
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <Clapperboard size={16} className="text-gold" />
            镜头列表 · {shotsQ.data?.length ?? 0} 个
          </div>
          <DataTable
            columns={columns}
            data={shotsQ.data ?? []}
            searchPlaceholder="搜索目的…"
            exportable
            exportFileName="shots.csv"
            emptyLabel="暂无镜头（需先完成分镜阶段，且后端开启创作域持久化）"
          />
        </Card>
      )}

      <ConfirmDialog
        open={rerun != null}
        title={`单镜重跑 · ${rerun?.step === "image" ? "出图" : "出视频"}`}
        confirmLabel="开始重跑"
        loading={rerunMut.isPending}
        onCancel={() => setRerun(null)}
        onConfirm={() => rerunMut.mutate()}
        description={
          <div className="space-y-2">
            <p>
              将对镜头 #{rerun?.shot.shot_index}（
              {rerun?.shot.id.slice(0, 8)}）执行{" "}
              {rerun?.step === "image" ? "单镜出图" : "单镜出视频"}。
              真实生成较慢；已锁定镜头会被跳过。
            </p>
            {Boolean(rerunMut.error) && <ErrorState error={rerunMut.error} />}
          </div>
        }
      />
    </div>
  );
}
