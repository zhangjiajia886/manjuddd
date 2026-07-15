import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Search, Check, X, Clapperboard } from "lucide-react";
import type { FinalVideoResponse, FinalReviewResponse } from "@/api/types";
import { compositionApi } from "@/api/composition";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  FormField,
  TextInput,
  ErrorState,
  EmptyState,
  LoadingState,
  ConfirmDialog,
} from "@/admin/components";
import { useCurrentUser } from "@/admin/auth";

// 成片终审：按剧集加载成片 + 终审记录，逐版本 approved/rejected。
export function FinalReviewPage() {
  const qc = useQueryClient();
  const { currentUser } = useCurrentUser();
  const [episodeInput, setEpisodeInput] = useState("");
  const [episodeId, setEpisodeId] = useState("");
  const [decision, setDecision] = useState<{
    fv: FinalVideoResponse;
    kind: "approved" | "rejected";
  } | null>(null);
  const [comment, setComment] = useState("");

  const q = useQuery({
    queryKey: ["admin", "final-videos", episodeId],
    queryFn: () => compositionApi.listEpisodeFinalVideos(episodeId),
    enabled: !!episodeId,
  });

  const reviewMut = useMutation({
    mutationFn: () =>
      compositionApi.reviewFinalVideo(decision!.fv.id, {
        reviewer_id: currentUser?.id ?? "",
        decision: decision!.kind,
        comment,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "final-videos", episodeId] });
      setDecision(null);
      setComment("");
    },
  });

  const reviewsByVideo = (fvId: string): FinalReviewResponse[] =>
    (q.data?.reviews ?? []).filter((r) => r.final_video_id === fvId);

  return (
    <div>
      <PageHeader
        title="成片终审"
        description="按剧集加载成片版本 · 记录终审决策与意见"
      />

      <Card className="mb-4">
        <div className="flex items-end gap-3">
          <div className="w-96">
            <FormField label="剧集 ID" required hint="输入 episode_id 加载其成片">
              <TextInput
                value={episodeInput}
                onChange={(e) => setEpisodeInput(e.target.value)}
                placeholder="episode_id"
                onKeyDown={(e) =>
                  e.key === "Enter" && setEpisodeId(episodeInput.trim())
                }
              />
            </FormField>
          </div>
          <Button onClick={() => setEpisodeId(episodeInput.trim())}>
            <Search size={14} /> 加载
          </Button>
        </div>
      </Card>

      {!episodeId ? (
        <EmptyState title="输入剧集 ID 开始终审" />
      ) : q.isLoading ? (
        <LoadingState />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : (q.data?.final_videos.length ?? 0) === 0 ? (
        <EmptyState title="该剧集暂无成片" description="需先完成合成流程" />
      ) : (
        <div className="space-y-3">
          {q.data!.final_videos.map((fv) => {
            const reviews = reviewsByVideo(fv.id);
            const latest = reviews[reviews.length - 1];
            return (
              <Card key={fv.id}>
                <div className="flex items-start justify-between gap-4">
                  <div className="flex items-start gap-3">
                    <Clapperboard className="mt-0.5 text-gold" size={20} />
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-display text-text-hi">
                          成片 v{fv.version}
                        </span>
                        {latest && (
                          <span
                            className={
                              latest.decision === "approved"
                                ? "rounded-full border border-jade/40 bg-jade/10 px-2 py-0.5 text-xs text-jade"
                                : "rounded-full border border-rose/40 bg-rose/10 px-2 py-0.5 text-xs text-rose"
                            }
                          >
                            {latest.decision === "approved" ? "已通过" : "已驳回"}
                          </span>
                        )}
                      </div>
                      <div className="mt-1 text-xs text-text-low">
                        时长 {fv.duration_sec}s · 制品{" "}
                        <code>{fv.artifact_id.slice(0, 8)}</code>
                      </div>
                      {reviews.length > 0 && (
                        <div className="mt-2 space-y-1">
                          {reviews.map((r) => (
                            <div key={r.id} className="text-[11px] text-text-mid">
                              {r.decision === "approved" ? "通过" : "驳回"} ·{" "}
                              {r.reviewer_id.slice(0, 8)}
                              {r.comment && ` · ${r.comment}`}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <Button
                      variant="ghost"
                      onClick={() => setDecision({ fv, kind: "approved" })}
                    >
                      <Check size={14} /> 通过
                    </Button>
                    <Button
                      variant="danger"
                      onClick={() => setDecision({ fv, kind: "rejected" })}
                    >
                      <X size={14} /> 驳回
                    </Button>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={decision != null}
        title={
          decision?.kind === "approved" ? "确认通过成片" : "确认驳回成片"
        }
        danger={decision?.kind === "rejected"}
        confirmLabel={decision?.kind === "approved" ? "通过" : "驳回"}
        loading={reviewMut.isPending}
        onCancel={() => {
          setDecision(null);
          setComment("");
        }}
        onConfirm={() => currentUser && reviewMut.mutate()}
        description={
          <div className="space-y-3">
            <p>
              成片 v{decision?.fv.version} · 审批人{" "}
              {currentUser?.name ?? "（未设置）"}
            </p>
            <FormField label="意见（可选）">
              <TextInput
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="终审意见"
              />
            </FormField>
            {Boolean(reviewMut.error) && <ErrorState error={reviewMut.error} />}
          </div>
        }
      />
    </div>
  );
}
