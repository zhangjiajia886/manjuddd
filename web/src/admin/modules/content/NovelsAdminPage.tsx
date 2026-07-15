import { useMemo, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useNavigate } from "react-router-dom";
import { BookText, RefreshCw, Plus, Trash2, ExternalLink } from "lucide-react";
import type { NovelResponse } from "@/api/types";
import { novelsApi } from "@/api/novels";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  ConfirmDialog,
  FormField,
  TextInput,
} from "@/admin/components";

const ANALYSIS_LABEL: Record<string, string> = {
  not_started: "未分析",
  running: "分析中",
  completed: "已分析",
};
const KNOWLEDGE_LABEL: Record<string, string> = {
  not_indexed: "未入库",
  indexing: "入库中",
  indexed: "已入库",
};

function StatusTag({ text, ok }: { text: string; ok: boolean }) {
  return (
    <span
      className={
        ok
          ? "rounded-full border border-jade/40 bg-jade/10 px-2 py-0.5 text-xs text-jade"
          : "rounded-full border border-border px-2 py-0.5 text-xs text-text-mid"
      }
    >
      {text}
    </span>
  );
}

export function NovelsAdminPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [deleting, setDeleting] = useState<NovelResponse | null>(null);

  const q = useQuery({
    queryKey: ["admin", "novels"],
    queryFn: () => novelsApi.list(),
  });

  const createMut = useMutation({
    mutationFn: () => novelsApi.create({ title: title.trim(), author: author.trim() }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "novels"] });
      setShowCreate(false);
      setTitle("");
      setAuthor("");
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => novelsApi.remove(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "novels"] });
      setDeleting(null);
    },
  });

  const columns = useMemo<ColumnDef<NovelResponse, unknown>[]>(
    () => [
      {
        header: "标题",
        accessorKey: "title",
        cell: ({ row }) => (
          <div>
            <div className="text-text-hi">{row.original.title}</div>
            <div className="text-[11px] text-text-low">
              {row.original.author || "佚名"}
            </div>
          </div>
        ),
      },
      { header: "章节", accessorKey: "chapter_count" },
      {
        header: "字数",
        accessorFn: (n) => n.word_count,
        cell: ({ row }) => (
          <span className="text-text-mid">
            {row.original.word_count.toLocaleString()}
          </span>
        ),
      },
      { header: "题材", accessorFn: (n) => n.genre || "—" },
      {
        header: "分析",
        accessorFn: (n) => ANALYSIS_LABEL[n.analysis_status] ?? n.analysis_status,
        cell: ({ row }) => (
          <StatusTag
            text={ANALYSIS_LABEL[row.original.analysis_status] ?? row.original.analysis_status}
            ok={row.original.analysis_status === "completed"}
          />
        ),
      },
      {
        header: "知识库",
        accessorFn: (n) => KNOWLEDGE_LABEL[n.knowledge_status] ?? n.knowledge_status,
        cell: ({ row }) => (
          <StatusTag
            text={KNOWLEDGE_LABEL[row.original.knowledge_status] ?? row.original.knowledge_status}
            ok={row.original.knowledge_status === "indexed"}
          />
        ),
      },
      {
        header: "操作",
        id: "actions",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate(`/novels/${row.original.id}`)}
              className="flex items-center gap-1 text-xs text-cyan hover:underline"
            >
              <ExternalLink size={13} /> 详情
            </button>
            <button
              onClick={() => setDeleting(row.original)}
              className="flex items-center gap-1 text-xs text-rose hover:underline"
            >
              <Trash2 size={13} /> 删除
            </button>
          </div>
        ),
      },
    ],
    [navigate],
  );

  return (
    <div>
      <PageHeader
        title="小说管理"
        description="原料库 · 章节/分析/知识入库状态一览"
        actions={
          <>
            <Button variant="ghost" onClick={() => q.refetch()}>
              <RefreshCw size={14} /> 刷新
            </Button>
            <Button onClick={() => setShowCreate(true)}>
              <Plus size={14} /> 新建小说
            </Button>
          </>
        }
      />

      {q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <BookText size={16} className="text-gold" />
            小说列表
          </div>
          <DataTable
            columns={columns}
            data={q.data ?? []}
            loading={q.isLoading}
            exportable
            exportFileName="novels.csv"
            searchPlaceholder="搜索小说…"
            emptyLabel="暂无小说"
          />
        </Card>
      )}

      <ConfirmDialog
        open={showCreate}
        title="新建小说"
        confirmLabel="创建"
        loading={createMut.isPending}
        onCancel={() => setShowCreate(false)}
        onConfirm={() => title.trim() && createMut.mutate()}
        description={
          <div className="space-y-3">
            <FormField label="标题" required>
              <TextInput
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="小说标题"
              />
            </FormField>
            <FormField label="作者">
              <TextInput
                value={author}
                onChange={(e) => setAuthor(e.target.value)}
                placeholder="作者（可选）"
              />
            </FormField>
            <p className="text-[11px] text-text-low">
              内容录入/上传请在详情页操作。
            </p>
            {Boolean(createMut.error) && <ErrorState error={createMut.error} />}
          </div>
        }
      />

      <ConfirmDialog
        open={deleting != null}
        danger
        title="删除小说"
        confirmLabel="删除"
        loading={deleteMut.isPending}
        onCancel={() => setDeleting(null)}
        onConfirm={() => deleting && deleteMut.mutate(deleting.id)}
        description={
          <div className="space-y-2">
            <p>
              确认删除《{deleting?.title}》？此操作不可恢复，关联的章节与分析数据将一并移除。
            </p>
            {Boolean(deleteMut.error) && <ErrorState error={deleteMut.error} />}
          </div>
        }
      />
    </div>
  );
}
