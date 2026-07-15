import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Image as ImageIcon, Upload, Check, Search } from "lucide-react";
import type {
  ImageAssetResponse,
  ImageCitationResponse,
} from "@/api/mediaKnowledge";
import { imageKnowledgeApi, fileToBase64 } from "@/api/mediaKnowledge";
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

const TYPE_FROM_MIME: Record<string, "png" | "jpeg" | "webp"> = {
  "image/png": "png",
  "image/jpeg": "jpeg",
  "image/webp": "webp",
};

export function ImagesPage() {
  const [assets, setAssets] = useState<ImageAssetResponse[]>([]);
  const [showUpload, setShowUpload] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [tagsText, setTagsText] = useState("");

  // 搜索态
  const [searchFile, setSearchFile] = useState<File | null>(null);
  const [results, setResults] = useState<ImageCitationResponse[] | null>(null);

  const ingestMut = useMutation({
    mutationFn: async () => {
      const type = TYPE_FROM_MIME[file!.type];
      if (!type) throw new Error("仅支持 png / jpeg / webp");
      const content_base64 = await fileToBase64(file!);
      return imageKnowledgeApi.ingest({
        title: title.trim() || file!.name,
        image_type: type,
        uri: `upload://${file!.name}`,
        content_base64,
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
    mutationFn: (id: string) => imageKnowledgeApi.approve(id),
    onSuccess: (asset) =>
      setAssets((prev) => prev.map((a) => (a.id === asset.id ? asset : a))),
  });

  const searchMut = useMutation({
    mutationFn: async () => {
      const content_base64 = await fileToBase64(searchFile!);
      return imageKnowledgeApi.search({ content_base64, top_k: 8 });
    },
    onSuccess: (r) => setResults(r),
  });

  const columns = useMemo<ColumnDef<ImageAssetResponse, unknown>[]>(
    () => [
      {
        header: "标题",
        accessorKey: "title",
        cell: ({ row }) => (
          <span className="text-text-hi">{row.original.title}</span>
        ),
      },
      { header: "类型", accessorKey: "image_type" },
      {
        header: "状态",
        accessorKey: "status",
        cell: ({ row }) => {
          const s = row.original.status.toLowerCase();
          const ok = s.includes("approv");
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
      {
        header: "嵌入",
        accessorFn: (a) => (a.has_embedding ? "有" : "无"),
        cell: ({ row }) => (
          <span className="text-xs text-text-low">
            {row.original.has_embedding ? "已嵌入" : "无"}
          </span>
        ),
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
        title="图片管理"
        description="图片知识库 · 上传入库 → 审定 → 以图搜图（后端无列表端点，展示会话资产）"
        actions={
          <Button onClick={() => setShowUpload(true)}>
            <Upload size={14} /> 上传图片
          </Button>
        }
      />

      <Card className="mb-4">
        <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
          <ImageIcon size={16} className="text-gold" />
          图片资产（本次会话）
        </div>
        <DataTable
          columns={columns}
          data={assets}
          searchPlaceholder="搜索图片…"
          emptyLabel="暂无图片，点击右上上传"
        />
      </Card>

      <Card>
        <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
          <Search size={16} className="text-cyan" />
          以图搜图
        </div>
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <FormField label="查询图片" hint="上传一张图检索相似已审定资产">
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => setSearchFile(e.target.files?.[0] ?? null)}
                className="block w-full text-sm text-text-mid file:mr-3 file:rounded-lg file:border-0 file:bg-surface file:px-3 file:py-1.5 file:text-text-hi"
              />
            </FormField>
          </div>
          <Button
            onClick={() => searchMut.mutate()}
            disabled={!searchFile || searchMut.isPending}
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
              <EmptyState title="无匹配结果" />
            </div>
          ) : (
            <div className="mt-3 space-y-1.5">
              {results.map((c) => (
                <div
                  key={c.asset_id}
                  className="flex items-center justify-between border-b border-border/40 py-1.5 text-sm last:border-0"
                >
                  <span className="text-text-hi">{c.title}</span>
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
        title="上传图片入库"
        confirmLabel="入库"
        loading={ingestMut.isPending}
        onCancel={() => setShowUpload(false)}
        onConfirm={() => file && ingestMut.mutate()}
        description={
          <div className="space-y-3">
            <FormField label="图片文件" required hint="png / jpeg / webp">
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="block w-full text-sm text-text-mid file:mr-3 file:rounded-lg file:border-0 file:bg-base file:px-3 file:py-1.5 file:text-text-hi"
              />
            </FormField>
            <FormField label="标题">
              <TextInput
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="留空则用文件名"
              />
            </FormField>
            <FormField label="标签" hint="逗号分隔">
              <TextInput
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="character, scene"
              />
            </FormField>
            {Boolean(ingestMut.error) && <ErrorState error={ingestMut.error} />}
          </div>
        }
      />
    </div>
  );
}
