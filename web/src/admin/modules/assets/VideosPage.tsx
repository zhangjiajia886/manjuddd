import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Film, Upload, Check, Search } from "lucide-react";
import type {
  VideoAssetResponse,
  VideoCitationResponse,
} from "@/api/mediaKnowledge";
import { videoKnowledgeApi, fileToBase64 } from "@/api/mediaKnowledge";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  DataTable,
  ErrorState,
  ConfirmDialog,
  FormField,
  TextInput,
  EmptyState,
} from "@/admin/components";

const TYPE_FROM_MIME: Record<string, "mp4" | "mov" | "webm"> = {
  "video/mp4": "mp4",
  "video/quicktime": "mov",
  "video/webm": "webm",
};

export function VideosPage() {
  const [assets, setAssets] = useState<VideoAssetResponse[]>([]);
  const [showUpload, setShowUpload] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [durationMs, setDurationMs] = useState("5000");
  const [tagsText, setTagsText] = useState("");

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<VideoCitationResponse[] | null>(null);

  const ingestMut = useMutation({
    mutationFn: async () => {
      const type = TYPE_FROM_MIME[file!.type];
      if (!type) throw new Error("仅支持 mp4 / mov / webm");
      const content_base64 = await fileToBase64(file!);
      return videoKnowledgeApi.ingest({
        title: title.trim() || file!.name,
        video_type: type,
        uri: `upload://${file!.name}`,
        content_base64,
        duration_ms: Number(durationMs) || 5000,
        tags: tagsText.split(/[,\n]/).map((s) => s.trim()).filter(Boolean),
      });
    },
    onSuccess: (asset) => {
      setAssets((prev) => [asset, ...prev]);
      setShowUpload(false);
      setFile(null);
      setTitle("");
      setTagsText("");
    },
  });

  const approveMut = useMutation({
    mutationFn: (id: string) => videoKnowledgeApi.approve(id),
    onSuccess: (asset) =>
      setAssets((prev) => prev.map((a) => (a.id === asset.id ? asset : a))),
  });

  const searchMut = useMutation({
    mutationFn: () => videoKnowledgeApi.searchSegments({ query: query.trim(), top_k: 8 }),
    onSuccess: (r) => setResults(r),
  });

  const columns = useMemo<ColumnDef<VideoAssetResponse, unknown>[]>(
    () => [
      {
        header: "标题",
        accessorKey: "title",
        cell: ({ row }) => (
          <span className="text-text-hi">{row.original.title}</span>
        ),
      },
      { header: "类型", accessorKey: "video_type" },
      { header: "时长", accessorFn: (a) => `${(a.duration_ms / 1000).toFixed(1)}s` },
      {
        header: "片段",
        accessorFn: (a) => a.segments.length,
        cell: ({ row }) => (
          <span className="text-text-mid">{row.original.segments.length} 段</span>
        ),
      },
      {
        header: "状态",
        accessorKey: "status",
        cell: ({ row }) => {
          const ok = row.original.status.toLowerCase().includes("approv");
          return (
            <span
              className={
                ok
                  ? "rounded-full border border-jade/40 bg-jade/10 px-2 py-0.5 text-xs text-jade"
                  : "rounded-full border border-border px-2 py-0.5 text-xs text-text-mid"
              }
            >
              {row.original.status}
            </span>
          );
        },
      },
      {
        header: "操作",
        id: "actions",
        cell: ({ row }) => {
          const approved = row.original.status.toLowerCase().includes("approv");
          return approved ? (
            <span className="text-xs text-text-low">已审定</span>
          ) : (
            <button
              onClick={() => approveMut.mutate(row.original.id)}
              disabled={approveMut.isPending}
              className="flex items-center gap-1 text-xs text-cyan hover:underline"
            >
              <Check size={13} /> 审定
            </button>
          );
        },
      },
    ],
    [approveMut],
  );

  return (
    <div>
      <PageHeader
        title="视频管理"
        description="视频知识库 · 上传入库（抽帧/切片段）→ 审定 → 片段检索"
        actions={
          <Button onClick={() => setShowUpload(true)}>
            <Upload size={14} /> 上传视频
          </Button>
        }
      />

      <Card className="mb-4">
        <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
          <Film size={16} className="text-gold" />
          视频资产（本次会话）
        </div>
        <DataTable
          columns={columns}
          data={assets}
          searchPlaceholder="搜索视频…"
          emptyLabel="暂无视频，点击右上上传"
        />
      </Card>

      <Card>
        <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
          <Search size={16} className="text-cyan" />
          镜头片段检索
        </div>
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <FormField label="检索词" hint="按字幕/语义检索已审定视频片段">
              <TextInput
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="如：主角回眸"
                onKeyDown={(e) =>
                  e.key === "Enter" && query.trim() && searchMut.mutate()
                }
              />
            </FormField>
          </div>
          <Button
            onClick={() => searchMut.mutate()}
            disabled={!query.trim() || searchMut.isPending}
          >
            <Search size={14} /> 搜索
          </Button>
        </div>
        {Boolean(searchMut.error) && (
          <div className="mt-3">
            <ErrorState error={searchMut.error} />
          </div>
        )}
        {results != null &&
          (results.length === 0 ? (
            <div className="mt-3">
              <EmptyState title="无匹配片段" />
            </div>
          ) : (
            <div className="mt-3 space-y-1.5">
              {results.map((c) => (
                <div
                  key={c.segment_id}
                  className="flex items-center justify-between border-b border-border/40 py-1.5 text-sm last:border-0"
                >
                  <div>
                    <span className="text-text-hi">{c.subtitle || "（无字幕）"}</span>
                    <span className="ml-2 text-[11px] text-text-low">
                      {(c.start_ms / 1000).toFixed(1)}s–
                      {(c.end_ms / 1000).toFixed(1)}s
                    </span>
                  </div>
                  <span className="text-cyan">
                    相似度 {(c.score * 100).toFixed(1)}%
                  </span>
                </div>
              ))}
            </div>
          ))}
      </Card>

      <ConfirmDialog
        open={showUpload}
        title="上传视频入库"
        confirmLabel="入库"
        loading={ingestMut.isPending}
        onCancel={() => setShowUpload(false)}
        onConfirm={() => file && ingestMut.mutate()}
        description={
          <div className="space-y-3">
            <FormField label="视频文件" required hint="mp4 / mov / webm">
              <input
                type="file"
                accept="video/mp4,video/quicktime,video/webm"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="block w-full text-sm text-text-mid file:mr-3 file:rounded-lg file:border-0 file:bg-base file:px-3 file:py-1.5 file:text-text-hi"
              />
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="标题">
                <TextInput
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="留空则用文件名"
                />
              </FormField>
              <FormField label="时长(ms)" required>
                <TextInput
                  type="number"
                  value={durationMs}
                  onChange={(e) => setDurationMs(e.target.value)}
                />
              </FormField>
            </div>
            <FormField label="标签" hint="逗号分隔">
              <TextInput
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="action, closeup"
              />
            </FormField>
            {Boolean(ingestMut.error) && <ErrorState error={ingestMut.error} />}
          </div>
        }
      />
    </div>
  );
}
