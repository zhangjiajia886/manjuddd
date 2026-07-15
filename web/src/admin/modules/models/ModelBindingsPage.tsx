import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { RefreshCw, Link2, Pencil } from "lucide-react";
import type { ModelCallPointResponse } from "@/api/modelGovernance";
import { modelGovernanceApi } from "@/api/modelGovernance";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  ConfirmDialog,
  FormField,
  TextInput,
} from "@/admin/components";

// 调用点与绑定：列出模型调用点及默认绑定，改绑默认模型。
export function ModelBindingsPage() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<ModelCallPointResponse | null>(null);
  const [providerId, setProviderId] = useState("");
  const [modelId, setModelId] = useState("");

  const q = useQuery({
    queryKey: ["admin", "model-call-points"],
    queryFn: () => modelGovernanceApi.listCallPoints(),
  });

  const bindMut = useMutation({
    mutationFn: () =>
      modelGovernanceApi.putBinding(editing!.call_point_id, {
        provider_id: providerId.trim(),
        model_id: modelId.trim(),
        is_default: true,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "model-call-points"] });
      setEditing(null);
      setProviderId("");
      setModelId("");
    },
  });

  function openEdit(cp: ModelCallPointResponse) {
    setEditing(cp);
    setProviderId(cp.default_binding?.provider_id ?? "");
    setModelId(cp.default_binding?.model_id ?? "");
  }

  const columns = useMemo<ColumnDef<ModelCallPointResponse, unknown>[]>(
    () => [
      {
        header: "调用点",
        accessorKey: "name",
        cell: ({ row }) => (
          <div>
            <div className="text-text-hi">{row.original.name}</div>
            <code className="text-[10px] text-text-low">
              {row.original.call_point_id}
            </code>
          </div>
        ),
      },
      {
        header: "模态",
        accessorKey: "modality",
        cell: ({ row }) => (
          <span className="rounded border border-border px-1.5 py-0.5 text-xs text-cyan">
            {row.original.modality}
          </span>
        ),
      },
      {
        header: "要求",
        id: "requirements",
        cell: ({ row }) => (
          <div className="flex flex-wrap gap-1 text-[10px]">
            {row.original.requires_structured_output && (
              <span className="rounded bg-base px-1.5 py-0.5 text-text-mid">
                结构化
              </span>
            )}
            {row.original.requires_reference_image && (
              <span className="rounded bg-base px-1.5 py-0.5 text-text-mid">
                参考图
              </span>
            )}
            {row.original.is_async_media && (
              <span className="rounded bg-base px-1.5 py-0.5 text-text-mid">
                异步
              </span>
            )}
          </div>
        ),
      },
      {
        header: "默认绑定",
        id: "binding",
        cell: ({ row }) => {
          const b = row.original.default_binding;
          return b ? (
            <span className="text-text-hi">
              {b.provider_id} / {b.model_id}
            </span>
          ) : (
            <span className="text-text-low">未绑定</span>
          );
        },
      },
      {
        header: "操作",
        id: "actions",
        cell: ({ row }) => (
          <button
            onClick={() => openEdit(row.original)}
            className="flex items-center gap-1 text-xs text-cyan hover:underline"
          >
            <Pencil size={13} /> 改绑
          </button>
        ),
      },
    ],
    [],
  );

  return (
    <div>
      <PageHeader
        title="调用点与绑定"
        description="模型调用点清单 · 为调用点设置默认供应商与模型"
        actions={
          <Button variant="ghost" onClick={() => q.refetch()}>
            <RefreshCw size={14} /> 刷新
          </Button>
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
            searchPlaceholder="搜索调用点…"
            emptyLabel="暂无调用点"
          />
        </Card>
      )}

      <ConfirmDialog
        open={editing != null}
        title={`改绑默认模型 · ${editing?.name ?? ""}`}
        confirmLabel="保存绑定"
        loading={bindMut.isPending}
        onCancel={() => setEditing(null)}
        onConfirm={() =>
          providerId.trim() && modelId.trim() && bindMut.mutate()
        }
        description={
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-xs text-text-mid">
              <Link2 size={14} className="text-gold" />
              模态 {editing?.modality} · 绑定合法性由后端领域层校验
            </div>
            <FormField label="供应商 ID" required>
              <TextInput
                value={providerId}
                onChange={(e) => setProviderId(e.target.value)}
                placeholder="provider_id"
              />
            </FormField>
            <FormField label="模型 ID" required>
              <TextInput
                value={modelId}
                onChange={(e) => setModelId(e.target.value)}
                placeholder="model_id"
              />
            </FormField>
            {Boolean(bindMut.error) && <ErrorState error={bindMut.error} />}
          </div>
        }
      />
    </div>
  );
}
