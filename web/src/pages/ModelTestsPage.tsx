import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError } from "@/api/client";
import { modelTestsApi } from "@/api/modelTests";
import type {
  ModelTestHistoryEntryResponse,
  ModelTestItemResponse,
  ModelTestParamField,
  ModelTestRunResponse,
} from "@/api/types";
import { Button, Card, ErrorText, StatusPill } from "@/components/ui";

// 从测试产出快照中识别可视化媒体：图片(URL/base64)、音频、视频。
// 后端各图片供应商产出字段不同（image_urls / binary_data_base64 / audio_base64 / video_url）,
// 这里统一归一为可直接渲染的媒体列表，JSON 原文另行折叠保留。
type Media =
  | { kind: "image"; src: string }
  | { kind: "audio"; src: string }
  | { kind: "video"; src: string };

// base64 可能已带 data: 前缀；未带则补默认 MIME。
function toDataUrl(data: string, mime: string): string {
  return data.startsWith("data:") ? data : `data:${mime};base64,${data}`;
}

function extractMedia(snapshot: Record<string, unknown>): Media[] {
  const media: Media[] = [];

  const imageUrls = snapshot.image_urls;
  if (Array.isArray(imageUrls)) {
    for (const u of imageUrls) {
      if (typeof u === "string" && u) media.push({ kind: "image", src: u });
    }
  }

  const b64 = snapshot.binary_data_base64;
  if (Array.isArray(b64)) {
    for (const d of b64) {
      if (typeof d === "string" && d)
        media.push({ kind: "image", src: toDataUrl(d, "image/png") });
    }
  } else if (typeof b64 === "string" && b64) {
    media.push({ kind: "image", src: toDataUrl(b64, "image/png") });
  }

  const audio = snapshot.audio_base64;
  if (typeof audio === "string" && audio) {
    media.push({ kind: "audio", src: toDataUrl(audio, "audio/mp3") });
  }

  const videoUrl = snapshot.video_url;
  if (typeof videoUrl === "string" && videoUrl) {
    media.push({ kind: "video", src: videoUrl });
  }

  return media;
}

export function ModelTestsPage() {
  const catalog = useQuery({
    queryKey: ["model-tests"],
    queryFn: () => modelTestsApi.list(),
  });
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const items = useMemo(
    () => catalog.data?.categories.flatMap((c) => c.items) ?? [],
    [catalog.data],
  );
  const selected = items.find((i) => i.id === selectedId) ?? null;

  return (
    <section className="space-y-6">
      <div className="space-y-2">
        <h1 className="text-2xl font-display">模型测试中心</h1>
        <p className="text-sm text-text-mid">
          选择模型，填写 prompt 与该模型特有的参数（图生视频可上传参考图），执行真实测试。
          产出图片/音视频直接展示，原始 JSON 可点击展开，历史测试可回看。
        </p>
      </div>

      <ErrorText error={catalog.error} />
      {catalog.isLoading && (
        <p className="text-sm text-text-mid">正在加载模型配置...</p>
      )}

      <div className="grid gap-4 lg:grid-cols-[300px_1fr]">
        {/* 模型清单 */}
        <div className="space-y-4">
          {catalog.data?.categories.map((category) => (
            <Card key={category.category} className="space-y-2">
              <p className="text-sm font-semibold">{category.label}</p>
              <div className="space-y-1">
                {category.items.map((item) => (
                  <button
                    key={item.id}
                    onClick={() => setSelectedId(item.id)}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-sm transition ${
                      selectedId === item.id
                        ? "border-cyan/60 bg-cyan/10 text-text-hi"
                        : "border-border text-text-mid hover:border-cyan/40"
                    }`}
                  >
                    <span className="truncate">{item.model_label}</span>
                    <StatusPill status={catalogStatus(item)} />
                  </button>
                ))}
              </div>
            </Card>
          ))}
        </div>

        {/* 工作台 */}
        <div>
          {selected ? (
            <ModelTestWorkbench item={selected} />
          ) : (
            <Card>
              <p className="text-sm text-text-mid">从左侧选择一个模型开始测试。</p>
            </Card>
          )}
        </div>
      </div>
    </section>
  );
}

function catalogStatus(item: ModelTestItemResponse) {
  return item.supported
    ? item.ready
      ? "ready"
      : item.configured
        ? "partial"
        : "missing"
    : "unsupported";
}

function ModelTestWorkbench({ item }: { item: ModelTestItemResponse }) {
  const [prompt, setPrompt] = useState(item.default_prompt);
  const [params, setParams] = useState<Record<string, unknown>>({});
  const [referenceImage, setReferenceImage] = useState<string | null>(null);
  const [modelId, setModelId] = useState<string>(
    item.model_options[0]?.value ?? item.model_id ?? "",
  );
  const [result, setResult] = useState<ModelTestRunResponse | null>(null);
  const [showJson, setShowJson] = useState(false);

  // 切换模型时重置表单为该模型默认。
  useEffect(() => {
    setPrompt(item.default_prompt);
    const defaults: Record<string, unknown> = {};
    for (const f of item.param_schema) {
      if (f.default !== undefined && f.default !== null) defaults[f.key] = f.default;
    }
    setParams(defaults);
    setReferenceImage(null);
    setModelId(item.model_options[0]?.value ?? item.model_id ?? "");
    setResult(null);
    setShowJson(false);
  }, [item]);

  const historyQ = useQuery({
    queryKey: ["model-test-history", item.id],
    queryFn: () => modelTestsApi.history(item.id),
  });

  const genPrompt = useMutation({
    mutationFn: () =>
      modelTestsApi.generatePrompt({
        intent: prompt,
        category: item.category,
        count: 3,
      }),
  });

  const run = useMutation({
    mutationFn: () =>
      modelTestsApi.run(item.id, {
        prompt: item.supports_prompt ? prompt : undefined,
        reference_image_base64: item.supports_reference_image
          ? referenceImage
          : undefined,
        params,
        model_id: item.model_options.length > 0 ? modelId : undefined,
      }),
    onSuccess: (res) => {
      setResult(res);
      historyQ.refetch();
    },
  });

  const media = useMemo(
    () => (result ? extractMedia(result.response_snapshot) : []),
    [result],
  );
  const hasJson = result && Object.keys(result.response_snapshot).length > 0;

  async function onPickImage(file: File | undefined) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setReferenceImage(String(reader.result));
    reader.readAsDataURL(file);
  }

  return (
    <Card className="space-y-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold">{item.model_label}</h2>
            <StatusPill status={catalogStatus(item)} />
          </div>
          <p className="text-sm text-text-mid">
            {item.provider_label}
            {item.model_id ? ` · ${item.model_id}` : ""}
          </p>
          <p className="mt-1 text-sm text-text-mid">{item.notes}</p>
          {!!item.missing_requirements.length && (
            <p className="mt-1 text-sm text-rose">
              缺少：{item.missing_requirements.join("、")}
            </p>
          )}
        </div>
      </div>

      {/* 模型目录：同供应商下可切换的具体 model_id */}
      {item.model_options.length > 0 && (
        <div className="space-y-1.5">
          <label className="text-sm text-text-mid">模型</label>
          <select
            value={modelId}
            onChange={(e) => setModelId(e.target.value)}
            className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
          >
            {item.model_options.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}（{opt.value}）
              </option>
            ))}
          </select>
        </div>
      )}

      {/* Prompt */}
      {item.supports_prompt && (
        <div className="space-y-1.5">
          <label className="text-sm text-text-mid">Prompt</label>
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            rows={3}
            className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            placeholder="输入测试提示词…"
          />
          {item.prompt_presets.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-1">
              <span className="self-center text-xs text-text-low">测试案例：</span>
              {item.prompt_presets.map((preset, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => setPrompt(preset)}
                  title={preset}
                  className="max-w-[220px] truncate rounded-full border border-border px-3 py-1 text-xs text-text-mid transition hover:border-cyan/60 hover:text-text-hi"
                >
                  {preset}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 差异化参数 */}
      {item.param_schema.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2">
          {item.param_schema.map((field) => (
            <ParamInput
              key={field.key}
              field={field}
              value={params[field.key]}
              onChange={(v) =>
                setParams((prev) => ({ ...prev, [field.key]: v }))
              }
            />
          ))}
        </div>
      )}

      {/* 参考图（图生视频/图生图） */}
      {item.supports_reference_image && (
        <div className="space-y-1.5">
          <label className="text-sm text-text-mid">
            参考图（可选：图片模型走图生图，视频模型作首帧）
          </label>
          <div className="flex items-center gap-3">
            <input
              type="file"
              accept="image/*"
              onChange={(e) => onPickImage(e.target.files?.[0])}
              className="text-sm text-text-mid"
            />
            {referenceImage && (
              <img
                src={referenceImage}
                alt="参考图"
                className="h-16 w-16 rounded-lg border border-border object-cover"
              />
            )}
          </div>
        </div>
      )}

      <div className="flex items-center gap-3">
        <Button
          disabled={!item.supported || !item.ready || run.isPending}
          onClick={() => run.mutate()}
        >
          {run.isPending ? "测试中..." : "执行测试"}
        </Button>
        <ErrorText error={run.error} />
      </div>

      {run.error instanceof ApiError && run.error.detail !== undefined && (
        <pre className="rounded-lg bg-base p-3 text-xs text-text-mid">
          {JSON.stringify(run.error.detail, null, 2)}
        </pre>
      )}

      {/* 结果 */}
      {result && (
        <div className="space-y-3 rounded-lg border border-border/60 bg-base/40 p-4">
          <div className="flex items-center gap-2 text-sm">
            <StatusPill status={result.succeeded ? "success" : "failed"} />
            <span className="text-text-hi">{result.summary}</span>
            {typeof result.latency_ms === "number" && (
              <span className="text-text-mid">
                {result.latency_ms.toFixed(0)} ms
              </span>
            )}
          </div>
          {result.error && <p className="text-sm text-rose">{result.error}</p>}
          {media.length > 0 && (
            <div className="flex flex-wrap gap-3">
              {media.map((m, i) => (
                <MediaPreview key={i} media={m} />
              ))}
            </div>
          )}
          {hasJson && (
            <div>
              <button
                onClick={() => setShowJson((v) => !v)}
                className="text-xs text-cyan hover:underline"
              >
                {showJson ? "收起 JSON" : "查看 JSON"}
              </button>
              {showJson && (
                <pre className="mt-2 overflow-x-auto rounded-lg bg-base p-3 text-xs text-text-mid">
                  {JSON.stringify(result.response_snapshot, null, 2)}
                </pre>
              )}
            </div>
          )}
        </div>
      )}

      {/* 历史测试 */}
      <HistoryPanel entries={historyQ.data ?? []} />
    </Card>
  );
}

function ParamInput({
  field,
  value,
  onChange,
}: {
  field: ModelTestParamField;
  value: unknown;
  onChange: (v: unknown) => void;
}) {
  const common =
    "w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60";
  return (
    <div className="space-y-1.5">
      <label className="text-sm text-text-mid">
        {field.label}
        {field.help && (
          <span className="ml-1 text-xs text-text-low">（{field.help}）</span>
        )}
      </label>
      {field.type === "select" ? (
        <select
          value={String(value ?? "")}
          onChange={(e) => onChange(e.target.value)}
          className={common}
        >
          {field.options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      ) : field.type === "number" ? (
        <input
          type="number"
          value={value === undefined || value === null ? "" : String(value)}
          min={field.min ?? undefined}
          max={field.max ?? undefined}
          onChange={(e) =>
            onChange(e.target.value === "" ? undefined : Number(e.target.value))
          }
          className={common}
        />
      ) : (
        <input
          type="text"
          value={String(value ?? "")}
          onChange={(e) => onChange(e.target.value)}
          className={common}
        />
      )}
    </div>
  );
}

function HistoryPanel({
  entries,
}: {
  entries: ModelTestHistoryEntryResponse[];
}) {
  const [openId, setOpenId] = useState<string | null>(null);
  if (entries.length === 0) {
    return (
      <div className="border-t border-border/60 pt-4">
        <p className="text-sm text-text-mid">历史测试</p>
        <p className="mt-1 text-xs text-text-low">暂无历史记录。</p>
      </div>
    );
  }
  return (
    <div className="border-t border-border/60 pt-4">
      <p className="mb-2 text-sm text-text-mid">历史测试 · {entries.length} 条</p>
      <div className="space-y-2">
        {entries.map((e) => {
          const open = openId === e.id;
          const media = extractMedia(e.response_snapshot);
          return (
            <div
              key={e.id}
              className="rounded-lg border border-border/60 bg-base/30 p-3"
            >
              <button
                onClick={() => setOpenId(open ? null : e.id)}
                className="flex w-full items-center gap-2 text-left text-sm"
              >
                <StatusPill status={e.succeeded ? "success" : "failed"} />
                <span className="flex-1 truncate text-text-mid">
                  {e.prompt || "（无 prompt）"}
                </span>
                {e.has_reference_image && (
                  <span className="text-xs text-gold">含参考图</span>
                )}
                <span className="text-xs text-text-low">
                  {new Date(e.created_at).toLocaleString()}
                </span>
              </button>
              {open && (
                <div className="mt-3 space-y-2">
                  {Object.keys(e.params).length > 0 && (
                    <p className="text-xs text-text-mid">
                      参数：{JSON.stringify(e.params)}
                    </p>
                  )}
                  {media.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {media.map((m, i) => (
                        <MediaPreview key={i} media={m} />
                      ))}
                    </div>
                  )}
                  {e.error && <p className="text-xs text-rose">{e.error}</p>}
                  {Object.keys(e.response_snapshot).length > 0 && (
                    <pre className="overflow-x-auto rounded bg-base p-2 text-xs text-text-mid">
                      {JSON.stringify(e.response_snapshot, null, 2)}
                    </pre>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function MediaPreview({ media }: { media: Media }) {
  const [zoomed, setZoomed] = useState(false);

  if (media.kind === "image") {
    return (
      <>
        <img
          src={media.src}
          alt="产出图片"
          onClick={() => setZoomed(true)}
          className="h-20 w-20 cursor-zoom-in rounded-lg border border-border object-cover transition hover:border-cyan/60"
        />
        {zoomed && (
          <ImageLightbox src={media.src} onClose={() => setZoomed(false)} />
        )}
      </>
    );
  }
  if (media.kind === "audio") {
    return <audio controls src={media.src} className="h-9" />;
  }
  return (
    <video
      controls
      src={media.src}
      className="h-20 rounded-lg border border-border"
    />
  );
}

// 图片放大遮罩：点击缩略图弹出全屏查看大图，点遮罩 / ESC 关闭；
// 底部保留「新标签打开原图」作为次级入口。
function ImageLightbox({
  src,
  onClose,
}: {
  src: string;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-4 bg-black/80 p-6"
    >
      <img
        src={src}
        alt="产出图片放大"
        onClick={(e) => e.stopPropagation()}
        className="max-h-[80vh] max-w-[90vw] rounded-lg object-contain shadow-2xl"
      />
      <div
        className="flex items-center gap-4 text-sm text-white/80"
        onClick={(e) => e.stopPropagation()}
      >
        <a
          href={src}
          target="_blank"
          rel="noreferrer"
          className="underline hover:text-white"
        >
          新标签打开原图
        </a>
        <button
          type="button"
          onClick={onClose}
          className="rounded-full border border-white/40 px-4 py-1 transition hover:bg-white/10"
        >
          关闭（ESC）
        </button>
      </div>
    </div>
  );
}
