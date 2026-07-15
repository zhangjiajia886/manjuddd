import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { BookText, Plus, Settings2, Sparkles, Trash2, Upload, X } from "lucide-react";
import { useDeleteNovel, useNovels, useUploadNovel } from "@/hooks/queries";
import { Button, Card, ErrorText, Field, Input } from "@/components/ui";
import type {
  AnalysisStatus,
  KnowledgeStatus,
  NovelResponse,
} from "@/api/types";

const ANALYSIS_LABEL: Record<AnalysisStatus, string> = {
  not_started: "未分析",
  running: "分析中…",
  completed: "已完成",
};

const KNOWLEDGE_LABEL: Record<KnowledgeStatus, string> = {
  not_indexed: "未入库",
  indexing: "入库中…",
  indexed: "已入库",
};

// 小说库列表（A1）+ 上传弹窗（A0）。上传只做录入与切章，不触发分析。
export function NovelsPage() {
  const navigate = useNavigate();
  const { data: novels, isLoading } = useNovels();
  const del = useDeleteNovel();
  const [showUpload, setShowUpload] = useState(false);
  const [query, setQuery] = useState("");
  const [pendingDelete, setPendingDelete] = useState<NovelResponse | null>(null);

  // 列表过滤：按标题/作者/标签/分类做大小写无关匹配（元数据由分析自动填充）。
  const keyword = query.trim().toLowerCase();
  const filtered = (novels ?? []).filter((n) => {
    if (!keyword) return true;
    const haystack = [
      n.title,
      n.author,
      n.genre ?? "",
      ...(n.tags ?? []),
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(keyword);
  });

  return (
    <div className="space-y-8">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-display text-2xl">小说库</h1>
          <p className="text-sm text-text-mid">
            上传整本小说作为创作原料。上传只做录入与切章，分析与入库由你手动发起。
          </p>
        </div>
        <Button onClick={() => setShowUpload(true)}>
          <Plus size={16} /> 上传小说
        </Button>
      </div>

      {novels && novels.length > 0 && (
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="搜索标题 / 作者 / 标签 / 分类（标签与分类由分析自动生成）"
        />
      )}

      {isLoading && <p className="text-sm text-text-low">加载中…</p>}

      {novels && novels.length === 0 && (
        <Card className="flex flex-col items-center gap-3 py-12 text-center">
          <BookText className="text-text-low" size={32} />
          <p className="text-text-mid">还没有小说，上传第一本作为创作起点。</p>
          <Button variant="ghost" onClick={() => setShowUpload(true)}>
            <Plus size={16} /> 上传小说
          </Button>
        </Card>
      )}

      {novels && novels.length > 0 && filtered.length === 0 && (
        <p className="text-sm text-text-low">没有匹配「{query}」的小说。</p>
      )}

      {filtered.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((n, i) => (
            <motion.div
              key={n.id}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.04 }}
            >
              <NovelCard
                novel={n}
                onOpenAnalysis={() => navigate(`/novels/${n.id}/analysis`)}
                onManage={() => navigate(`/novels/${n.id}`)}
                onDelete={() => setPendingDelete(n)}
                deleting={del.isPending && del.variables === n.id}
              />
            </motion.div>
          ))}
        </div>
      )}

      {showUpload && <UploadModal onClose={() => setShowUpload(false)} />}
      {pendingDelete && (
        <ConfirmDeleteModal
          novel={pendingDelete}
          pending={del.isPending}
          error={del.error}
          onCancel={() => setPendingDelete(null)}
          onConfirm={() =>
            del.mutate(pendingDelete.id, {
              onSuccess: () => setPendingDelete(null),
            })
          }
        />
      )}
    </div>
  );
}

function ConfirmDeleteModal({
  novel,
  pending,
  error,
  onCancel,
  onConfirm,
}: {
  novel: NovelResponse;
  pending: boolean;
  error: unknown;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <Card className="w-full max-w-md space-y-4">
        <h2 className="font-display text-lg">删除小说</h2>
        <p className="text-sm text-text-mid">
          确定删除《{novel.title}》？将同时清除它的分析报告与知识库向量，且不可恢复。
        </p>
        <ErrorText error={error} />
        <div className="flex justify-end gap-3">
          <Button variant="ghost" onClick={onCancel} disabled={pending}>
            取消
          </Button>
          <Button
            onClick={onConfirm}
            disabled={pending}
            className="bg-rose-500 hover:bg-rose-400"
          >
            {pending ? "删除中…" : "确认删除"}
          </Button>
        </div>
      </Card>
    </div>
  );
}

function NovelCard({
  novel,
  onOpenAnalysis,
  onManage,
  onDelete,
  deleting,
}: {
  novel: NovelResponse;
  onOpenAnalysis: () => void;
  onManage: () => void;
  onDelete: () => void;
  deleting: boolean;
}) {
  return (
    <Card className="space-y-3 hover:border-cyan/50">
      <button onClick={onOpenAnalysis} className="w-full text-left" title="查看专业分析">
        <p className="font-display text-lg">{novel.title}</p>
        <p className="text-xs text-text-low">
          {novel.author || "佚名"} · {novel.word_count.toLocaleString()} 字 ·{" "}
          {novel.chapter_count} 章
        </p>
        {novel.genre && (
          <p className="mt-1 text-xs text-cyan">{novel.genre}</p>
        )}
      </button>
      {novel.tags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {novel.tags.slice(0, 4).map((t) => (
            <span
              key={t}
              className="rounded-full bg-base px-2 py-0.5 text-[11px] text-text-mid"
            >
              {t}
            </span>
          ))}
        </div>
      )}
      <div className="flex gap-2 text-xs">
        <span className="rounded-full border border-border px-2 py-0.5 text-text-mid">
          分析：{ANALYSIS_LABEL[novel.analysis_status]}
        </span>
        <span className="rounded-full border border-border px-2 py-0.5 text-text-mid">
          知识库：{KNOWLEDGE_LABEL[novel.knowledge_status]}
        </span>
      </div>
      <div className="flex gap-2">
        <Button variant="ghost" className="flex-1" onClick={onOpenAnalysis}>
          <Sparkles size={15} /> 分析
        </Button>
        <Button variant="ghost" onClick={onManage} title="章节管理 / 入库">
          <Settings2 size={15} /> 管理
        </Button>
        <Button
          variant="ghost"
          onClick={onDelete}
          disabled={deleting}
          title="删除小说"
          className="text-rose-400 hover:text-rose-300"
        >
          <Trash2 size={15} />
        </Button>
      </div>
    </Card>
  );
}

const UPLOAD_STAGE_LABEL: Record<string, string> = {
  queued: "排队中…",
  decoding: "解码文件…",
  splitting: "切分章节…",
  saving: "写入数据库…",
  done: "完成",
};

function UploadModal({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [form, setForm] = useState({
    title: "",
    author: "",
    split_strategy: "auto" as "auto" | "single",
  });
  const upload = useUploadNovel((novelId) => {
    onClose();
    navigate(`/novels/${novelId}`);
  });

  const submit = () => {
    if (!file) return;
    upload.start({
      file,
      title: form.title.trim() || undefined,
      author: form.author.trim() || undefined,
      splitStrategy: form.split_strategy,
    });
  };

  const job = upload.job;
  const failed = job?.status === "failed";
  const canSubmit = !!file && !upload.isPending;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <Card className="w-full max-w-2xl space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-display text-lg">上传小说</h2>
          <button onClick={onClose} className="text-text-low hover:text-text-hi">
            <X size={18} />
          </button>
        </div>

        <Field label="小说文件（.txt，自动按「第N章」切分）">
          <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-dashed border-border bg-base px-3 py-4 text-sm text-text-mid transition hover:border-cyan/60">
            <Upload size={18} className="shrink-0 text-text-low" />
            <span className="truncate">
              {file ? file.name : "点击选择文件（支持 UTF-8 / GBK 编码的 .txt）"}
            </span>
            <input
              type="file"
              accept=".txt,text/plain"
              className="hidden"
              disabled={upload.isPending}
              onChange={(e) => {
                const f = e.target.files?.[0] ?? null;
                setFile(f);
                // 标题留空时，由后端按文件名兜底；此处不强制填充。
              }}
            />
          </label>
        </Field>

        <div className="grid grid-cols-2 gap-4">
          <Field label="标题（可选，留空取文件名）">
            <Input
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="小说标题"
            />
          </Field>
          <Field label="作者（可选）">
            <Input
              value={form.author}
              onChange={(e) => setForm({ ...form, author: e.target.value })}
              placeholder="佚名"
            />
          </Field>
        </div>

        <Field label="章节切分">
          <select
            className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            value={form.split_strategy}
            onChange={(e) =>
              setForm({
                ...form,
                split_strategy: e.target.value as "auto" | "single",
              })
            }
          >
            <option value="auto">自动按「第N章 / Chapter N」识别</option>
            <option value="single">整篇作为单章</option>
          </select>
        </Field>

        {(upload.isPending || job) && !failed && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs text-text-mid">
              <span>{UPLOAD_STAGE_LABEL[job?.stage ?? "queued"] ?? "处理中…"}</span>
              <span>{job?.progress ?? 0}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-base">
              <div
                className="h-full rounded-full bg-cyan transition-all duration-300"
                style={{ width: `${job?.progress ?? 5}%` }}
              />
            </div>
            {job?.chapter_count ? (
              <p className="text-xs text-text-low">已切分 {job.chapter_count} 章</p>
            ) : null}
          </div>
        )}

        <p className="text-xs text-text-low">
          ※ 上传只做录入与切章，不会触发分析。分析与知识库入库在详情页手动发起。
        </p>

        <div className="flex items-center justify-end gap-3">
          {failed ? (
            <span className="mr-auto text-sm text-rose-400">
              上传失败：{job?.error || "未知错误"}
            </span>
          ) : (
            <ErrorText error={upload.error} />
          )}
          <Button variant="ghost" onClick={onClose} disabled={upload.isPending}>
            取消
          </Button>
          {failed ? (
            <Button onClick={upload.reset}>重试</Button>
          ) : (
            <Button onClick={submit} disabled={!canSubmit}>
              {upload.isPending ? "上传中…" : "上传"}
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}
