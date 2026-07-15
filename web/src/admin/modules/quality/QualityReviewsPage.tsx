import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ShieldCheck, Plus, Check, X } from "lucide-react";
import type {
  QualityMetric,
  QualityReviewResponse,
  ReviewSource,
} from "@/api/quality";
import {
  qualityApi,
  ALL_METRICS,
  METRIC_LABELS,
  REVIEW_SOURCE_LABELS,
} from "@/api/quality";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  FormField,
  TextInput,
  TextArea,
  ErrorState,
  EmptyState,
} from "@/admin/components";
import { useCurrentUser } from "@/admin/auth";

const SOURCES = Object.keys(REVIEW_SOURCE_LABELS) as ReviewSource[];
// 默认门禁阈值（前端参考判定，后端阈值持久化待补）。
const DEFAULT_THRESHOLD = 0.6;

export function QualityReviewsPage() {
  const { currentUser } = useCurrentUser();
  const [artifactId, setArtifactId] = useState("");
  const [source, setSource] = useState<ReviewSource>("reviewer_score");
  const [comment, setComment] = useState("");
  const [scores, setScores] = useState<Record<QualityMetric, number>>(
    () =>
      Object.fromEntries(ALL_METRICS.map((m) => [m, 0.8])) as Record<
        QualityMetric,
        number
      >,
  );
  const [history, setHistory] = useState<QualityReviewResponse[]>([]);

  const createMut = useMutation({
    mutationFn: () =>
      qualityApi.createReview({
        artifact_id: artifactId.trim(),
        source,
        reviewer_id: currentUser?.id,
        comment,
        metric_scores: ALL_METRICS.map((m) => ({ metric: m, score: scores[m] })),
      }),
    onSuccess: (review) => {
      setHistory((prev) => [review, ...prev]);
      setArtifactId("");
      setComment("");
    },
  });

  // 前端参考门禁：任一维度低于阈值即视为未过。
  const gatePass = (metricScores: Record<string, number>) =>
    Object.values(metricScores).every((s) => s >= DEFAULT_THRESHOLD);

  return (
    <div>
      <PageHeader
        title="质量审查"
        description="对制品录入 11 维质量评分 · 参考门禁阈值判定通过与否"
      />

      <div className="grid gap-4 lg:grid-cols-[420px_1fr]">
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <Plus size={16} className="text-gold" />
            新建评分
          </div>
          <div className="space-y-3">
            <FormField label="制品 ID" required>
              <TextInput
                value={artifactId}
                onChange={(e) => setArtifactId(e.target.value)}
                placeholder="artifact_id"
              />
            </FormField>
            <FormField label="评分来源" required>
              <select
                value={source}
                onChange={(e) => setSource(e.target.value as ReviewSource)}
                className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
              >
                {SOURCES.map((s) => (
                  <option key={s} value={s}>
                    {REVIEW_SOURCE_LABELS[s]}
                  </option>
                ))}
              </select>
            </FormField>

            <div className="space-y-2">
              <div className="text-xs text-text-mid">11 维评分（0–1）</div>
              {ALL_METRICS.map((m) => (
                <div key={m} className="flex items-center gap-2">
                  <span className="w-24 shrink-0 text-xs text-text-mid">
                    {METRIC_LABELS[m]}
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={scores[m]}
                    onChange={(e) =>
                      setScores((prev) => ({
                        ...prev,
                        [m]: Number(e.target.value),
                      }))
                    }
                    className="flex-1 accent-cyan"
                  />
                  <span
                    className={
                      scores[m] >= DEFAULT_THRESHOLD
                        ? "w-9 text-right text-xs text-jade"
                        : "w-9 text-right text-xs text-rose"
                    }
                  >
                    {scores[m].toFixed(2)}
                  </span>
                </div>
              ))}
            </div>

            <FormField label="意见">
              <TextArea
                rows={2}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="审核意见"
              />
            </FormField>

            {Boolean(createMut.error) && <ErrorState error={createMut.error} />}

            <Button
              className="w-full"
              onClick={() => createMut.mutate()}
              disabled={createMut.isPending || !artifactId.trim()}
            >
              {createMut.isPending ? "提交中…" : "提交评分"}
            </Button>
          </div>
        </Card>

        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <ShieldCheck size={16} className="text-cyan" />
            本次会话评分记录（后端无列表端点）
          </div>
          {history.length === 0 ? (
            <EmptyState title="暂无记录" description="左侧提交评分后在此展示" />
          ) : (
            <div className="space-y-3">
              {history.map((r) => {
                const pass = gatePass(r.metric_scores);
                return (
                  <div
                    key={r.id}
                    className="rounded-lg border border-border p-3"
                  >
                    <div className="mb-2 flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <code className="text-xs text-text-hi">
                          {r.artifact_id.slice(0, 12)}
                        </code>
                        <span className="text-[11px] text-text-low">
                          {r.source}
                        </span>
                      </div>
                      {pass ? (
                        <span className="flex items-center gap-1 rounded-full border border-jade/40 bg-jade/10 px-2 py-0.5 text-xs text-jade">
                          <Check size={12} /> 门禁通过
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 rounded-full border border-rose/40 bg-rose/10 px-2 py-0.5 text-xs text-rose">
                          <X size={12} /> 未过门禁
                        </span>
                      )}
                    </div>
                    <div className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
                      {Object.entries(r.metric_scores).map(([k, v]) => (
                        <div
                          key={k}
                          className="flex items-center justify-between text-[11px]"
                        >
                          <span className="text-text-low">
                            {METRIC_LABELS[k as QualityMetric] ?? k}
                          </span>
                          <span
                            className={
                              v >= DEFAULT_THRESHOLD
                                ? "text-jade"
                                : "text-rose"
                            }
                          >
                            {v.toFixed(2)}
                          </span>
                        </div>
                      ))}
                    </div>
                    {r.comment && (
                      <p className="mt-2 text-[11px] text-text-mid">
                        {r.comment}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
