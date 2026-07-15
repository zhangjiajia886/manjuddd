import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Send, RefreshCw, Package } from "lucide-react";
import type { PublishPackageResponse } from "@/api/types";
import { compositionApi } from "@/api/composition";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  ConfirmDialog,
  FormField,
  TextInput,
} from "@/admin/components";

// 平台导出预设：常见竖屏短剧规格。
const PLATFORM_PRESETS: Record<
  string,
  { width: number; height: number; bitrate_kbps: number; container: string; max_duration_sec?: number }
> = {
  douyin: { width: 1080, height: 1920, bitrate_kbps: 6000, container: "mp4", max_duration_sec: 300 },
  kuaishou: { width: 1080, height: 1920, bitrate_kbps: 5000, container: "mp4", max_duration_sec: 300 },
  bilibili: { width: 1080, height: 1920, bitrate_kbps: 8000, container: "mp4" },
  wechat_channels: { width: 1080, height: 1920, bitrate_kbps: 4000, container: "mp4", max_duration_sec: 300 },
};

export function PublishPage() {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [finalVideoId, setFinalVideoId] = useState("");
  const [platform, setPlatform] = useState("douyin");

  const q = useQuery({
    queryKey: ["admin", "publish-packages"],
    queryFn: () => compositionApi.listPublishPackages(),
  });

  const createMut = useMutation({
    mutationFn: () => {
      const preset = PLATFORM_PRESETS[platform];
      return compositionApi.createPublishPackage({
        final_video_id: finalVideoId.trim(),
        platform,
        ...preset,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "publish-packages"] });
      setShowCreate(false);
      setFinalVideoId("");
    },
  });

  const columns = useMemo<ColumnDef<PublishPackageResponse, unknown>[]>(
    () => [
      {
        header: "包 ID",
        accessorKey: "id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.id.slice(0, 8)}
          </code>
        ),
      },
      {
        header: "平台",
        accessorKey: "platform",
        cell: ({ row }) => (
          <span className="rounded border border-border px-1.5 py-0.5 text-xs text-cyan">
            {row.original.platform}
          </span>
        ),
      },
      {
        header: "分辨率",
        accessorFn: (p) => `${p.width}x${p.height}`,
      },
      { header: "码率", accessorFn: (p) => `${p.bitrate_kbps} kbps` },
      { header: "容器", accessorKey: "container" },
      {
        header: "时长上限",
        accessorFn: (p) => (p.max_duration_sec ? `${p.max_duration_sec}s` : "—"),
      },
      {
        header: "成片",
        accessorKey: "final_video_id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.final_video_id.slice(0, 8)}
          </code>
        ),
      },
    ],
    [],
  );

  return (
    <div>
      <PageHeader
        title="发布分发"
        description="按平台导出规格生成发布包 · 时长超限将被拒绝"
        actions={
          <>
            <Button variant="ghost" onClick={() => q.refetch()}>
              <RefreshCw size={14} /> 刷新
            </Button>
            <Button onClick={() => setShowCreate(true)}>
              <Send size={14} /> 新建发布包
            </Button>
          </>
        }
      />

      {q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <Card>
          <DataTable
            columns={columns}
            data={q.data ?? []}
            loading={q.isLoading}
            exportable
            exportFileName="publish-packages.csv"
            searchPlaceholder="搜索发布包…"
            emptyLabel="暂无发布包"
          />
        </Card>
      )}

      <ConfirmDialog
        open={showCreate}
        title="新建发布包"
        confirmLabel="生成"
        loading={createMut.isPending}
        onCancel={() => setShowCreate(false)}
        onConfirm={() => finalVideoId.trim() && createMut.mutate()}
        description={
          <div className="space-y-3">
            <FormField label="成片 ID" required hint="final_video_id">
              <TextInput
                value={finalVideoId}
                onChange={(e) => setFinalVideoId(e.target.value)}
                placeholder="final_video_id"
              />
            </FormField>
            <FormField label="目标平台" required>
              <select
                value={platform}
                onChange={(e) => setPlatform(e.target.value)}
                className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
              >
                {Object.keys(PLATFORM_PRESETS).map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </FormField>
            <div className="flex items-center gap-2 rounded-lg border border-border bg-base/60 px-3 py-2 text-xs text-text-mid">
              <Package size={14} className="text-gold" />
              规格：{PLATFORM_PRESETS[platform].width}x
              {PLATFORM_PRESETS[platform].height} ·{" "}
              {PLATFORM_PRESETS[platform].bitrate_kbps}kbps ·{" "}
              {PLATFORM_PRESETS[platform].container}
              {PLATFORM_PRESETS[platform].max_duration_sec &&
                ` · ≤${PLATFORM_PRESETS[platform].max_duration_sec}s`}
            </div>
            {Boolean(createMut.error) && <ErrorState error={createMut.error} />}
          </div>
        }
      />
    </div>
  );
}
