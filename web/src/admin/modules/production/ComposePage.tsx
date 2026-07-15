import { useMemo, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useNavigate } from "react-router-dom";
import { Combine, Film, Layers } from "lucide-react";
import type {
  ShotPreviewResponse,
  WorkflowRunResponse,
} from "@/api/types";
import { workflowRunsApi } from "@/api/workflowRuns";
import { compositionApi } from "@/api/composition";
import { Button, Card, StatusPill } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  EmptyState,
  LoadingState,
  ConfirmDialog,
} from "@/admin/components";
import { statusZh } from "@/lib/workflowI18n";

// 合成中心：选运行 → 预览可合成分镜 → 一键批量合成成片。
export function ComposePage() {
  const navigate = useNavigate();
  const [runId, setRunId] = useState("");
  const [confirmCompose, setConfirmCompose] = useState(false);

  const runsQ = useQuery({
    queryKey: ["admin", "runs"],
    queryFn: () => workflowRunsApi.list(),
  });
  const previewQ = useQuery({
    queryKey: ["admin", "storyboard-preview", runId],
    queryFn: () => compositionApi.storyboardPreview(runId),
    enabled: !!runId,
  });
  const composeMut = useMutation({
    mutationFn: () => compositionApi.composeAll(runId),
    onSuccess: () => {
      setConfirmCompose(false);
      previewQ.refetch();
    },
  });

  const shotColumns = useMemo<ColumnDef<ShotPreviewResponse, unknown>[]>(
    () => [
      { header: "#", accessorKey: "shot_index" },
      { header: "景别", accessorKey: "shot_size" },
      { header: "时长", accessorFn: (s) => `${s.duration_sec}s` },
      { header: "角色", accessorKey: "character" },
      {
        header: "台词",
        accessorKey: "dialogue",
        cell: ({ row }) => (
          <span className="text-text-mid">{row.original.dialogue || "—"}</span>
        ),
      },
      { header: "情绪", accessorKey: "emotion" },
    ],
    [],
  );

  return (
    <div>
      <PageHeader
        title="合成中心"
        description="选择运行 · 预览分镜 · 一键批量合成成片"
      />

      <Card className="mb-4">
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <div className="mb-1.5 text-xs text-text-mid">选择工作流运行</div>
            <select
              value={runId}
              onChange={(e) => setRunId(e.target.value)}
              className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            >
              <option value="">选择运行…</option>
              {(runsQ.data ?? []).map((r: WorkflowRunResponse) => (
                <option key={r.id} value={r.id}>
                  {r.id.slice(0, 8)} · {statusZh(r.status)}
                </option>
              ))}
            </select>
          </div>
          {runId && (
            <Button
              variant="ghost"
              onClick={() => navigate(`/runs/${runId}/compose`)}
            >
              <Combine size={14} /> 打开合成台
            </Button>
          )}
        </div>
      </Card>

      {!runId ? (
        <EmptyState title="选择一个运行以预览可合成分镜" />
      ) : previewQ.isLoading ? (
        <LoadingState />
      ) : previewQ.isError ? (
        <ErrorState error={previewQ.error} onRetry={() => previewQ.refetch()} />
      ) : (
        <>
          <div className="mb-4 grid gap-4 sm:grid-cols-3">
            <StatCard
              icon={Layers}
              label="镜头数"
              value={previewQ.data?.shot_count ?? 0}
            />
            <StatCard
              icon={Film}
              label="总时长"
              value={`${previewQ.data?.total_duration_sec ?? 0}s`}
            />
            <Card className="flex items-center justify-center">
              <Button
                onClick={() => setConfirmCompose(true)}
                disabled={(previewQ.data?.shot_count ?? 0) === 0}
              >
                <Combine size={14} /> 一键批量合成
              </Button>
            </Card>
          </div>

          <Card>
            <div className="mb-3 text-sm text-text-hi">可合成分镜</div>
            <DataTable
              columns={shotColumns}
              data={previewQ.data?.shots ?? []}
              searchPlaceholder="搜索镜头…"
              emptyLabel="无可合成镜头（需先完成并审批分镜阶段）"
            />
          </Card>

          {composeMut.data && (
            <Card className="mt-4">
              <div className="mb-2 flex items-center gap-2 text-sm text-text-hi">
                合成结果
                <StatusPill status={statusZh(composeMut.data.status)} />
              </div>
              {composeMut.data.final_video ? (
                <p className="text-sm text-jade">
                  成片 v{composeMut.data.final_video.version} 已生成 · 时长{" "}
                  {composeMut.data.final_video.duration_sec}s
                </p>
              ) : (
                <p className="text-sm text-text-mid">
                  {composeMut.data.error_message ?? "合成进行中或未产出成片"}
                </p>
              )}
            </Card>
          )}
        </>
      )}

      <ConfirmDialog
        open={confirmCompose}
        title="确认批量合成"
        confirmLabel="开始合成"
        loading={composeMut.isPending}
        onCancel={() => setConfirmCompose(false)}
        onConfirm={() => composeMut.mutate()}
        description={
          <div className="space-y-2">
            <p>
              将对该运行剧集的全部已审批镜头执行批量合成，生成成片版本。真实链路较慢（可能数分钟）。
            </p>
            <p className="text-text-low">
              镜头数 {previewQ.data?.shot_count ?? 0} · 预计总时长{" "}
              {previewQ.data?.total_duration_sec ?? 0}s
            </p>
            {Boolean(composeMut.error) && (
              <ErrorState error={composeMut.error} />
            )}
          </div>
        }
      />
    </div>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Layers;
  label: string;
  value: number | string;
}) {
  return (
    <Card>
      <Icon className="text-cyan" size={18} />
      <div className="mt-2 font-display text-xl text-text-hi">{value}</div>
      <div className="text-xs text-text-mid">{label}</div>
    </Card>
  );
}
