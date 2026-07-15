import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useNavigate } from "react-router-dom";
import { Plus, RefreshCw, Eye } from "lucide-react";
import type {
  WorkflowRunResponse,
  WorkflowTemplateResponse,
} from "@/api/types";
import { workflowRunsApi } from "@/api/workflowRuns";
import { projectsApi } from "@/api/projects";
import { Button, Card, StatusPill } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  ConfirmDialog,
  FormField,
} from "@/admin/components";
import { statusZh, stageZh } from "@/lib/workflowI18n";

// 工作流运行列表：创建运行、查看进度、跳转导演台。
export function RunsPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [showCreate, setShowCreate] = useState(false);
  const [templateId, setTemplateId] = useState("");
  const [projectId, setProjectId] = useState("");

  const runsQ = useQuery({
    queryKey: ["admin", "runs"],
    queryFn: () => workflowRunsApi.list(),
  });
  const templatesQ = useQuery({
    queryKey: ["admin", "workflow-templates"],
    queryFn: () => workflowRunsApi.listTemplates(),
  });
  const projectsQ = useQuery({
    queryKey: ["admin", "projects"],
    queryFn: () => projectsApi.list(),
  });

  const createMut = useMutation({
    mutationFn: () =>
      workflowRunsApi.create({
        template_id: templateId,
        project_id: projectId,
      }),
    onSuccess: (run) => {
      qc.invalidateQueries({ queryKey: ["admin", "runs"] });
      setShowCreate(false);
      setTemplateId("");
      setProjectId("");
      navigate(`/runs/${run.id}`);
    },
  });

  const columns = useMemo<ColumnDef<WorkflowRunResponse, unknown>[]>(
    () => [
      {
        header: "运行 ID",
        accessorKey: "id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.id.slice(0, 8)}
          </code>
        ),
      },
      {
        header: "状态",
        accessorFn: (r) => statusZh(r.status),
        cell: ({ row }) => <StatusPill status={statusZh(row.original.status)} />,
      },
      {
        header: "进度",
        accessorFn: (r) =>
          r.stages.filter((s) => s.status.toLowerCase().includes("succeed"))
            .length,
        cell: ({ row }) => {
          const total = row.original.stages.length;
          const done = row.original.stages.filter((s) =>
            s.status.toLowerCase().includes("succeed"),
          ).length;
          return (
            <span className="text-xs text-text-mid">
              {done}/{total} 阶段
            </span>
          );
        },
      },
      {
        header: "当前阶段",
        accessorFn: (r) => {
          const active = r.stages.find(
            (s) =>
              s.status.toLowerCase().includes("run") ||
              s.status.toLowerCase().includes("wait"),
          );
          return active ? stageZh(active.stage_name) : "—";
        },
        cell: ({ getValue }) => (
          <span className="text-text-mid">{getValue() as string}</span>
        ),
      },
      {
        header: "项目",
        accessorKey: "project_id",
        cell: ({ row }) => (
          <code className="text-[11px] text-text-low">
            {row.original.project_id.slice(0, 8)}
          </code>
        ),
      },
      {
        header: "操作",
        id: "actions",
        cell: ({ row }) => (
          <button
            onClick={() => navigate(`/runs/${row.original.id}`)}
            className="flex items-center gap-1 text-xs text-cyan hover:underline"
          >
            <Eye size={13} /> 导演台
          </button>
        ),
      },
    ],
    [navigate],
  );

  return (
    <div>
      <PageHeader
        title="工作流运行"
        description="运行列表 · 阶段进度 · 审批门 · 跳转导演台驱动"
        actions={
          <>
            <Button variant="ghost" onClick={() => runsQ.refetch()}>
              <RefreshCw size={14} /> 刷新
            </Button>
            <Button onClick={() => setShowCreate(true)}>
              <Plus size={14} /> 新建运行
            </Button>
          </>
        }
      />

      {runsQ.isError ? (
        <ErrorState error={runsQ.error} onRetry={() => runsQ.refetch()} />
      ) : (
        <Card>
          <DataTable
            columns={columns}
            data={runsQ.data ?? []}
            loading={runsQ.isLoading}
            exportable
            exportFileName="workflow-runs.csv"
            searchPlaceholder="搜索运行…"
            emptyLabel="暂无运行，点击新建"
          />
        </Card>
      )}

      <ConfirmDialog
        open={showCreate}
        title="新建工作流运行"
        confirmLabel="创建并进入导演台"
        loading={createMut.isPending}
        onCancel={() => setShowCreate(false)}
        onConfirm={() => {
          if (templateId && projectId) createMut.mutate();
        }}
        description={
          <div className="space-y-3">
            <FormField label="工作流模板" required>
              <select
                value={templateId}
                onChange={(e) => setTemplateId(e.target.value)}
                className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
              >
                <option value="">选择模板…</option>
                {(templatesQ.data ?? []).map((t: WorkflowTemplateResponse) => (
                  <option key={t.template_id} value={t.template_id}>
                    {t.name}（{t.platform}）
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label="项目" required>
              <select
                value={projectId}
                onChange={(e) => setProjectId(e.target.value)}
                className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
              >
                <option value="">选择项目…</option>
                {(projectsQ.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            </FormField>
            {Boolean(createMut.error) && <ErrorState error={createMut.error} />}
          </div>
        }
      />
    </div>
  );
}
