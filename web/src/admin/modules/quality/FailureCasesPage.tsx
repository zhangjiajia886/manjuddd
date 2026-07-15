import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { AlertTriangle, Plus } from "lucide-react";
import type { FailureCaseImageResponse } from "@/api/changeSets";
import { failureCaseApi } from "@/api/changeSets";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  FormField,
  TextInput,
  TextArea,
  ErrorState,
  ConfirmDialog,
} from "@/admin/components";

// 失败案例库：记录失败图片（asset_id + 原因 + 镜头溯源 + 标签）。
// 后端无列表端点，本会话记录在前端缓存展示。
export function FailureCasesPage() {
  const [showCreate, setShowCreate] = useState(false);
  const [assetId, setAssetId] = useState("");
  const [reason, setReason] = useState("");
  const [shotId, setShotId] = useState("");
  const [stageRunId, setStageRunId] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [records, setRecords] = useState<FailureCaseImageResponse[]>([]);

  const createMut = useMutation({
    mutationFn: () =>
      failureCaseApi.record({
        asset_id: assetId.trim(),
        reason: reason.trim(),
        shot_id: shotId.trim() || null,
        stage_run_id: stageRunId.trim() || null,
        tags: tagsText
          .split(/[,\n]/)
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    onSuccess: (fc) => {
      setRecords((prev) => [fc, ...prev]);
      setShowCreate(false);
      setAssetId("");
      setReason("");
      setShotId("");
      setStageRunId("");
      setTagsText("");
    },
  });

  const columns = useMemo<ColumnDef<FailureCaseImageResponse, unknown>[]>(
    () => [
      {
        header: "案例 ID",
        accessorKey: "id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.id.slice(0, 8)}
          </code>
        ),
      },
      {
        header: "资产 ID",
        accessorKey: "asset_id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.asset_id.slice(0, 8)}
          </code>
        ),
      },
      {
        header: "原因",
        accessorKey: "reason",
        cell: ({ row }) => (
          <span className="text-text-hi">{row.original.reason}</span>
        ),
      },
      {
        header: "镜头",
        accessorFn: (r) => r.shot_id ?? "—",
        cell: ({ row }) => (
          <span className="text-text-mid">{row.original.shot_id ?? "—"}</span>
        ),
      },
      {
        header: "标签",
        id: "tags",
        cell: ({ row }) => (
          <div className="flex flex-wrap gap-1">
            {row.original.tags.map((t) => (
              <span
                key={t}
                className="rounded border border-border px-1.5 py-0.5 text-[10px] text-text-mid"
              >
                {t}
              </span>
            ))}
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div>
      <PageHeader
        title="失败案例库"
        description="记录生成失败图片 · 原因与镜头溯源 · 供负样本排除"
        actions={
          <Button onClick={() => setShowCreate(true)}>
            <Plus size={14} /> 记录失败案例
          </Button>
        }
      />

      <Card>
        <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
          <AlertTriangle size={16} className="text-amber" />
          本次会话记录（后端无列表端点，检索走 image-search）
        </div>
        <DataTable
          columns={columns}
          data={records}
          searchPlaceholder="搜索案例…"
          emptyLabel="暂无失败案例，点击右上记录"
        />
      </Card>

      <ConfirmDialog
        open={showCreate}
        title="记录失败案例"
        confirmLabel="记录"
        loading={createMut.isPending}
        onCancel={() => setShowCreate(false)}
        onConfirm={() =>
          assetId.trim() && reason.trim() && createMut.mutate()
        }
        description={
          <div className="space-y-3">
            <FormField label="图片资产 ID" required>
              <TextInput
                value={assetId}
                onChange={(e) => setAssetId(e.target.value)}
                placeholder="asset_id"
              />
            </FormField>
            <FormField label="失败原因" required>
              <TextArea
                rows={2}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="如：手部畸变 / 角色不一致"
              />
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="镜头 ID">
                <TextInput
                  value={shotId}
                  onChange={(e) => setShotId(e.target.value)}
                  placeholder="shot_id"
                />
              </FormField>
              <FormField label="阶段运行 ID">
                <TextInput
                  value={stageRunId}
                  onChange={(e) => setStageRunId(e.target.value)}
                  placeholder="stage_run_id"
                />
              </FormField>
            </div>
            <FormField label="标签" hint="逗号分隔">
              <TextInput
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="hand, face"
              />
            </FormField>
            {Boolean(createMut.error) && <ErrorState error={createMut.error} />}
          </div>
        }
      />
    </div>
  );
}
