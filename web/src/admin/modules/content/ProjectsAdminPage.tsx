import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useNavigate } from "react-router-dom";
import { FolderKanban, RefreshCw, Plus, ExternalLink } from "lucide-react";
import type { ProjectResponse } from "@/api/types";
import { projectsApi } from "@/api/projects";
import { novelsApi } from "@/api/novels";
import { Button, Card, StatusPill } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  ConfirmDialog,
  FormField,
  TextInput,
} from "@/admin/components";

export function ProjectsAdminPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    title: "",
    genre: "",
    platform: "douyin",
    target_duration_sec: 90,
    total_episodes: 12,
    novel_id: "",
  });

  const q = useQuery({
    queryKey: ["admin", "projects"],
    queryFn: () => projectsApi.list(),
  });
  const novelsQ = useQuery({
    queryKey: ["admin", "novels"],
    queryFn: () => novelsApi.list(),
  });

  const createMut = useMutation({
    mutationFn: () => {
      const { novel_id, ...rest } = form;
      return projectsApi.create({
        ...rest,
        aspect_ratio: "9:16",
        synopsis: "",
        novel_id: novel_id || null,
      });
    },
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ["admin", "projects"] });
      setShowCreate(false);
      navigate(`/projects/${p.id}`);
    },
  });

  const columns = useMemo<ColumnDef<ProjectResponse, unknown>[]>(
    () => [
      {
        header: "标题",
        accessorKey: "title",
        cell: ({ row }) => (
          <span className="text-text-hi">{row.original.title}</span>
        ),
      },
      { header: "题材", accessorKey: "genre" },
      {
        header: "状态",
        accessorKey: "status",
        cell: ({ row }) => <StatusPill status={row.original.status} />,
      },
      { header: "集数", accessorKey: "total_episodes" },
      {
        header: "源小说",
        accessorFn: (p) => p.novel_title ?? "—",
        cell: ({ row }) =>
          row.original.novel_title ? (
            <span className="text-gold">{row.original.novel_title}</span>
          ) : (
            <span className="text-text-low">—</span>
          ),
      },
      {
        header: "操作",
        id: "actions",
        cell: ({ row }) => (
          <button
            onClick={() => navigate(`/projects/${row.original.id}`)}
            className="flex items-center gap-1 text-xs text-cyan hover:underline"
          >
            <ExternalLink size={13} /> 详情
          </button>
        ),
      },
    ],
    [navigate],
  );

  return (
    <div>
      <PageHeader
        title="项目管理"
        description="项目 · 集数 · 分集规划入口"
        actions={
          <>
            <Button variant="ghost" onClick={() => q.refetch()}>
              <RefreshCw size={14} /> 刷新
            </Button>
            <Button onClick={() => setShowCreate(true)}>
              <Plus size={14} /> 新建项目
            </Button>
          </>
        }
      />

      {q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <FolderKanban size={16} className="text-gold" />
            项目列表
          </div>
          <DataTable
            columns={columns}
            data={q.data ?? []}
            loading={q.isLoading}
            exportable
            exportFileName="projects.csv"
            searchPlaceholder="搜索项目…"
            emptyLabel="暂无项目"
          />
        </Card>
      )}

      <ConfirmDialog
        open={showCreate}
        title="新建项目"
        confirmLabel="创建并进入详情"
        loading={createMut.isPending}
        onCancel={() => setShowCreate(false)}
        onConfirm={() =>
          form.title.trim() && form.genre.trim() && createMut.mutate()
        }
        description={
          <div className="grid grid-cols-2 gap-3">
            <FormField label="标题" required>
              <TextInput
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="项目标题"
              />
            </FormField>
            <FormField label="题材" required>
              <TextInput
                value={form.genre}
                onChange={(e) => setForm({ ...form, genre: e.target.value })}
                placeholder="如：都市悬疑"
              />
            </FormField>
            <FormField label="平台">
              <TextInput
                value={form.platform}
                onChange={(e) => setForm({ ...form, platform: e.target.value })}
              />
            </FormField>
            <FormField label="单集时长(秒)">
              <TextInput
                type="number"
                value={form.target_duration_sec}
                onChange={(e) =>
                  setForm({ ...form, target_duration_sec: Number(e.target.value) })
                }
              />
            </FormField>
            <FormField label="总集数">
              <TextInput
                type="number"
                value={form.total_episodes}
                onChange={(e) =>
                  setForm({ ...form, total_episodes: Number(e.target.value) })
                }
              />
            </FormField>
            <FormField label="源小说（可选）">
              <select
                value={form.novel_id}
                onChange={(e) => setForm({ ...form, novel_id: e.target.value })}
                className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
              >
                <option value="">不关联</option>
                {(novelsQ.data ?? []).map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.title}
                  </option>
                ))}
              </select>
            </FormField>
            {Boolean(createMut.error) && (
              <div className="col-span-2">
                <ErrorState error={createMut.error} />
              </div>
            )}
          </div>
        }
      />
    </div>
  );
}
