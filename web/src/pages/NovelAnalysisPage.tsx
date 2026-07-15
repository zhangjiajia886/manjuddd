import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowLeft, Sparkles, RefreshCw } from "lucide-react";
import {
  useAnalyzeNovelJob,
  useLLMModels,
  useLLMProviders,
  useNovel,
  useNovelAnalysis,
} from "@/hooks/queries";
import { Button, Card, ErrorText } from "@/components/ui";
import type { DimensionResultResponse, DimensionStatus } from "@/api/types";

// 9 个维度的固定顺序与展示名（与后端 AnalysisDimension 对齐）。
const DIMENSIONS: { key: string; label: string; desc: string }[] = [
  { key: "genre_positioning", label: "题材定位", desc: "类型/子类型·题材标签·受众画像" },
  { key: "market_selling", label: "市场卖点", desc: "爽点密度·钩子·情绪曲线·对标爆款" },
  { key: "characters", label: "人物谱", desc: "主配角·人设标签·关系·成长弧线" },
  { key: "worldview", label: "世界观设定", desc: "时代/空间·金手指/规则·名词表" },
  { key: "plot_structure", label: "剧情结构", desc: "主线/支线·分幕·高潮点·悬念节奏" },
  { key: "episode_adaptation", label: "改编分集建议", desc: "建议集数·每集取材章节·单集钩子" },
  { key: "visual_style", label: "视觉风格指导", desc: "画风/色调·镜头基调·关键场景" },
  { key: "adaptation_risk", label: "改编风险", desc: "节奏拖沓·敏感/合规·删改建议" },
  { key: "commercial", label: "商业化评估", desc: "平台适配·完播预估·付费点位" },
];

const STATUS_STYLE: Record<DimensionStatus, string> = {
  pending: "text-text-low",
  completed: "text-jade",
  failed: "text-rose",
};

// 小说分析报告页（A3）：资深短剧/漫剧改编策划 + 市场视角，用户手动发起。
export function NovelAnalysisPage() {
  const { novelId } = useParams();
  const navigate = useNavigate();
  const { data: novel } = useNovel(novelId);
  const { data: analysis, isLoading } = useNovelAnalysis(novelId);
  const analyze = useAnalyzeNovelJob(novelId ?? "");

  // 模型选择：供应商 + 模型。缺省回退后端默认供应商与默认模型。
  const { data: providers } = useLLMProviders();
  const [providerId, setProviderId] = useState("");
  const [modelId, setModelId] = useState("");
  const activeProvider = providers?.find((p) => p.provider_id === providerId);
  const { data: modelList } = useLLMModels(
    providerId,
    !!activeProvider?.models_listable,
  );

  // 供应商列表就绪后默认选中首个；切换供应商时重置模型为其默认模型。
  useEffect(() => {
    if (!providerId && providers && providers.length > 0) {
      setProviderId(providers[0].provider_id);
      setModelId(providers[0].default_model ?? "");
    }
  }, [providers, providerId]);

  const onProviderChange = (id: string) => {
    setProviderId(id);
    const p = providers?.find((x) => x.provider_id === id);
    setModelId(p?.default_model ?? "");
  };

  const runAnalyze = (dimensions: string[]) =>
    analyze.start({ dimensions, providerId, modelId });

  const byKey = new Map<string, DimensionResultResponse>(
    (analysis?.dimensions ?? []).map((d) => [d.dimension, d]),
  );
  const hasAny = (analysis?.dimensions.length ?? 0) > 0;
  const canApply = byKey.get("episode_adaptation")?.status === "completed";
  const hasProviders = (providers?.length ?? 0) > 0;

  return (
    <div className="space-y-6">
      <button
        onClick={() => navigate(`/novels/${novelId}`)}
        className="flex items-center gap-1 text-sm text-text-mid hover:text-cyan"
      >
        <ArrowLeft size={14} /> 小说详情
      </button>

      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-display text-2xl">
            {novel?.title ?? "小说"} · 漫剧改编分析报告
          </h1>
          <p className="text-sm text-text-mid">
            从资深短剧/漫剧改编策划与市场视角，产出可直接指导生产与投放的结构化报告。
          </p>
        </div>
        <div className="flex items-center gap-3">
          {canApply && (
            <Button
              variant="ghost"
              onClick={() =>
                navigate(`/projects?novel=${novelId}`)
              }
            >
              用此小说创建项目
            </Button>
          )}
          <Button
            onClick={() => runAnalyze([])}
            disabled={analyze.isRunning || !hasProviders}
          >
            {analyze.isRunning ? (
              <>分析中…</>
            ) : hasAny ? (
              <>
                <RefreshCw size={16} /> 重新分析
              </>
            ) : (
              <>
                <Sparkles size={16} /> 发起全维度分析
              </>
            )}
          </Button>
        </div>
      </div>

      <Card className="flex flex-wrap items-end gap-4">
        <div className="space-y-1">
          <label className="block text-xs text-text-low">分析模型供应商</label>
          <select
            value={providerId}
            onChange={(e) => onProviderChange(e.target.value)}
            disabled={!hasProviders}
            className="min-w-48 rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
          >
            {!hasProviders && <option value="">未配置可用模型</option>}
            {providers?.map((p) => (
              <option key={p.provider_id} value={p.provider_id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <label className="block text-xs text-text-low">模型</label>
          {modelList && modelList.models.length > 0 ? (
            <select
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
              className="min-w-56 rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            >
              {!modelList.models.includes(modelId) && modelId && (
                <option value={modelId}>{modelId}</option>
              )}
              {modelList.models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          ) : (
            <input
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
              placeholder={activeProvider?.default_model || "模型 id"}
              className="min-w-56 rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            />
          )}
        </div>

        {!hasProviders && (
          <p className="text-xs text-rose">
            未检测到已配置的文本大模型供应商，请在 .env.local 配置 bailian/aipro/hajimi 的 api_key 后重启后端。
          </p>
        )}
      </Card>

      <ErrorText error={analyze.error} />

      {analyze.isRunning && analyze.job && (
        <div className="space-y-2">
          <div className="flex items-center justify-between text-sm text-text-mid">
            <span>
              正在分析… {analyze.job.completed}/{analyze.job.total} 个维度完成
            </span>
            <span className="text-text-low">
              已完成的维度会实时显示，请稍候
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-base">
            <div
              className="h-full rounded-full bg-cyan transition-all"
              style={{
                width: `${
                  analyze.job.total > 0
                    ? (analyze.job.completed / analyze.job.total) * 100
                    : 0
                }%`,
              }}
            />
          </div>
        </div>
      )}

      {analyze.job?.status === "failed" && (
        <p className="text-sm text-rose">分析任务失败：{analyze.job.error}</p>
      )}

      {isLoading && <p className="text-sm text-text-low">加载中…</p>}

      <div className="grid gap-4 lg:grid-cols-2">
        {DIMENSIONS.map((dim, i) => {
          const result = byKey.get(dim.key);
          const stStatus: DimensionStatus = result?.status ?? "pending";
          return (
            <motion.div
              key={dim.key}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.03 }}
            >
              <Card className="space-y-3">
                <div className="flex items-start justify-between">
                  <div>
                    <p className="font-display text-base">
                      {String(i + 1).padStart(1, "0")}. {dim.label}
                    </p>
                    <p className="text-xs text-text-low">{dim.desc}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`text-xs ${STATUS_STYLE[stStatus]}`}>
                      {stStatus === "completed"
                        ? "已生成"
                        : stStatus === "failed"
                          ? "失败"
                          : "未生成"}
                    </span>
                    <Button
                      variant="ghost"
                      className="px-2 py-1 text-xs"
                      onClick={() => runAnalyze([dim.key])}
                      disabled={analyze.isRunning || !hasProviders}
                    >
                      生成
                    </Button>
                  </div>
                </div>

                {result?.status === "completed" && (
                  <PayloadView payload={result.payload} />
                )}
                {result?.status === "failed" && (
                  <p className="text-sm text-rose">{result.error}</p>
                )}
              </Card>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}

// 通用结构化渲染：summary 优先展示，其余字段以键值/列表方式平铺。
function PayloadView({ payload }: { payload: Record<string, unknown> }) {
  const { summary, ...rest } = payload as { summary?: string } & Record<
    string,
    unknown
  >;
  return (
    <div className="space-y-2 rounded-lg bg-base/60 p-3 text-sm">
      {summary && <p className="text-text-hi">{String(summary)}</p>}
      {Object.entries(rest).map(([key, value]) => (
        <div key={key} className="flex gap-2 text-text-mid">
          <span className="shrink-0 text-text-low">{key}:</span>
          <span className="break-all">{renderValue(value)}</span>
        </div>
      ))}
    </div>
  );
}

function renderValue(value: unknown): string {
  if (Array.isArray(value)) {
    return value
      .map((v) => (typeof v === "object" ? JSON.stringify(v) : String(v)))
      .join("、");
  }
  if (value && typeof value === "object") return JSON.stringify(value);
  return String(value);
}
