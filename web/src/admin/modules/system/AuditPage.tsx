import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { RefreshCw } from "lucide-react";
import type { AuditLogResponse } from "@/api/access";
import { accessApi } from "@/api/access";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  FormField,
  TextInput,
} from "@/admin/components";

// 审计日志：GET /audit-logs，可按 target_type + target_id 精确过滤。
export function AuditPage() {
  const [targetType, setTargetType] = useState("");
  const [targetId, setTargetId] = useState("");
  const [applied, setApplied] = useState<{
    target_type?: string;
    target_id?: string;
  }>({});

  const q = useQuery({
    queryKey: ["admin", "audit-logs", applied],
    queryFn: () => accessApi.listAuditLogs(applied),
  });

  const columns = useMemo<ColumnDef<AuditLogResponse, unknown>[]>(
    () => [
      {
        header: "动作",
        accessorKey: "action",
        cell: ({ row }) => (
          <span className="text-text-hi">{row.original.action}</span>
        ),
      },
      { header: "操作者", accessorKey: "actor_id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.actor_id.slice(0, 8)}
          </code>
        ),
      },
      { header: "目标类型", accessorKey: "target_type" },
      {
        header: "目标 ID",
        accessorKey: "target_id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.target_id.slice(0, 8)}
          </code>
        ),
      },
      {
        header: "结果",
        accessorFn: (l) => (l.succeeded ? "成功" : "失败"),
        cell: ({ row }) => (
          <span
            className={
              row.original.succeeded
                ? "rounded-full border border-jade/40 bg-jade/10 px-2 py-0.5 text-xs text-jade"
                : "rounded-full border border-rose/40 bg-rose/10 px-2 py-0.5 text-xs text-rose"
            }
          >
            {row.original.succeeded ? "成功" : "失败"}
          </span>
        ),
      },
      {
        header: "详情",
        accessorKey: "detail",
        cell: ({ row }) => (
          <span className="text-xs text-text-mid">
            {row.original.detail ?? "—"}
          </span>
        ),
      },
    ],
    [],
  );

  return (
    <div>
      <PageHeader
        title="审计日志"
        description="治理动作留痕 · 审批/锁定/准入等操作的成功与失败记录"
        actions={
          <Button variant="ghost" onClick={() => q.refetch()}>
            <RefreshCw size={14} /> 刷新
          </Button>
        }
      />

      <Card className="mb-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-48">
            <FormField label="目标类型" hint="如 artifact / knowledge_source">
              <TextInput
                value={targetType}
                onChange={(e) => setTargetType(e.target.value)}
                placeholder="target_type"
              />
            </FormField>
          </div>
          <div className="w-64">
            <FormField label="目标 ID">
              <TextInput
                value={targetId}
                onChange={(e) => setTargetId(e.target.value)}
                placeholder="target_id"
              />
            </FormField>
          </div>
          <Button
            onClick={() =>
              setApplied(
                targetType && targetId
                  ? { target_type: targetType, target_id: targetId }
                  : {},
              )
            }
          >
            过滤
          </Button>
          {(applied.target_type || applied.target_id) && (
            <Button
              variant="ghost"
              onClick={() => {
                setTargetType("");
                setTargetId("");
                setApplied({});
              }}
            >
              清除
            </Button>
          )}
          <p className="ml-auto self-center text-[11px] text-text-low">
            注：target_type 与 target_id 需同时提供才会精确过滤
          </p>
        </div>
      </Card>

      {q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <Card>
          <DataTable
            columns={columns}
            data={q.data ?? []}
            loading={q.isLoading}
            exportable
            exportFileName="audit-logs.csv"
            searchPlaceholder="搜索日志…"
            emptyLabel="暂无审计记录"
          />
        </Card>
      )}
    </div>
  );
}
