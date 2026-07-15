import type { ComposeArtifactResponse } from "@/api/types";
import { mediaUrl } from "@/api/client";
import { StatusPill } from "@/components/ui";

// 合成步骤的中文名与展示色，供过程资产分组标签复用。
const STEP_META: Record<string, { label: string; tone: string }> = {
  tts: { label: "配音 (TTS)", tone: "text-cyan" },
  bgm: { label: "配乐 (BGM)", tone: "text-jade" },
  lipsync: { label: "口型对齐", tone: "text-gold" },
  subtitle: { label: "字幕", tone: "text-text-hi" },
  compose: { label: "成片", tone: "text-cyan" },
};

function stepMeta(step: string | null) {
  return (
    STEP_META[step ?? ""] ?? { label: step || "其他", tone: "text-text-mid" }
  );
}

// 过程资产分组卡片：按合成步骤聚合展示中间产物与成片，供合成页与小说详情页复用。
export function ProcessAssetGroups({
  artifacts,
}: {
  artifacts: ComposeArtifactResponse[];
}) {
  if (artifacts.length === 0) {
    return <p className="text-sm text-text-mid">暂无过程资产。</p>;
  }

  // 按 compose_step 分组，保持步骤的常规先后顺序。
  const order = ["tts", "bgm", "lipsync", "subtitle", "compose"];
  const groups = new Map<string, ComposeArtifactResponse[]>();
  for (const a of artifacts) {
    const key = a.compose_step ?? "其他";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(a);
  }
  const sortedKeys = [...groups.keys()].sort((x, y) => {
    const ix = order.indexOf(x);
    const iy = order.indexOf(y);
    return (ix === -1 ? 99 : ix) - (iy === -1 ? 99 : iy);
  });

  return (
    <div className="space-y-4">
      {sortedKeys.map((key) => {
        const meta = stepMeta(key);
        const items = groups.get(key)!;
        return (
          <div key={key}>
            <h4 className={`mb-2 text-sm font-medium ${meta.tone}`}>
              {meta.label}
              <span className="ml-2 text-xs text-text-low">
                {items.length} 项
              </span>
            </h4>
            <div className="space-y-2">
              {items.map((a) => (
                <AssetRow key={a.id} asset={a} />
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function fmtDuration(sec: number | null): string | null {
  if (sec == null) return null;
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function fmtBytes(size: number | null): string | null {
  if (size == null) return null;
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

// 据资产类型挂载对应播放器；不可播（无真实字节）时显式标注「未产出」，绝不渲染占位媒体。
function AssetPlayer({ asset }: { asset: ComposeArtifactResponse }) {
  if (!asset.playable || !asset.content_url) {
    return (
      <p className="mt-1 text-xs text-text-low">
        未产出：该步暂无真实媒体（留空，待接入后重跑生成）。
      </p>
    );
  }
  const src = mediaUrl(asset.content_url);
  const ct = asset.content_type ?? "";

  if (asset.artifact_type === "audio" || ct.startsWith("audio/")) {
    return <audio className="mt-2 w-full" controls preload="none" src={src} />;
  }
  if (asset.artifact_type === "video" || ct.startsWith("video/")) {
    return (
      <video
        className="mt-2 w-full rounded-lg bg-black"
        controls
        preload="metadata"
        src={src}
      />
    );
  }
  if (asset.artifact_type === "subtitle" || ct === "text/vtt") {
    return (
      <a
        className="mt-2 inline-block text-xs text-cyan underline"
        href={src}
        target="_blank"
        rel="noreferrer"
      >
        查看字幕文件 (WebVTT)
      </a>
    );
  }
  return (
    <a
      className="mt-2 inline-block text-xs text-cyan underline"
      href={src}
      target="_blank"
      rel="noreferrer"
    >
      下载
    </a>
  );
}

function AssetRow({ asset }: { asset: ComposeArtifactResponse }) {
  const duration = fmtDuration(asset.duration_sec);
  const bytes = fmtBytes(asset.byte_size);
  return (
    <div className="rounded-lg border border-border/60 bg-base/40 px-3 py-2 text-sm">
      <div className="flex items-center gap-3">
        <span className="shrink-0 rounded bg-surface px-2 py-0.5 text-xs uppercase text-text-mid">
          {asset.artifact_type}
        </span>
        <span className="flex-1 truncate text-text-hi" title={asset.uri}>
          {asset.uri}
        </span>
        {duration && (
          <span className="shrink-0 text-xs text-text-low">{duration}</span>
        )}
        {bytes && <span className="shrink-0 text-xs text-text-low">{bytes}</span>}
        {asset.revision > 1 && (
          <span className="shrink-0 text-xs text-gold">v{asset.revision}</span>
        )}
        <StatusPill status={asset.status} />
      </div>
      <AssetPlayer asset={asset} />
    </div>
  );
}
