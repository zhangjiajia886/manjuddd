import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Radio, RefreshCw, Play, Square } from "lucide-react";
import type { ProgressEvent, WorkflowRunResponse } from "@/api/types";
import { workflowRunsApi } from "@/api/workflowRuns";
import { sseUrl } from "@/api/client";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  EmptyState,
  LoadingState,
  ErrorState,
} from "@/admin/components";
import { describeEvent, eventTypeZh, statusZh } from "@/lib/workflowI18n";
import { cn } from "@/lib/utils";

// 事件流：选运行 → 加载历史事件 + 可选实时 SSE 订阅。
export function EventsPage() {
  const [runId, setRunId] = useState("");
  const [live, setLive] = useState(false);
  const [liveEvents, setLiveEvents] = useState<ProgressEvent[]>([]);
  const esRef = useRef<EventSource | null>(null);

  const runsQ = useQuery({
    queryKey: ["admin", "runs"],
    queryFn: () => workflowRunsApi.list(),
  });
  const historyQ = useQuery({
    queryKey: ["admin", "run-events", runId],
    queryFn: () => workflowRunsApi.listEvents(runId),
    enabled: !!runId,
  });

  // 实时订阅：仅在 live 开启且选中运行时建立 SSE，卸载时清理。
  useEffect(() => {
    if (!live || !runId) return;
    setLiveEvents([]);
    const es = new EventSource(sseUrl(`/workflow-runs/${runId}/events/stream`));
    esRef.current = es;
    es.onmessage = (e) => {
      try {
        const evt = JSON.parse(e.data) as ProgressEvent;
        setLiveEvents((prev) => [...prev, evt]);
      } catch {
        // 忽略心跳/非 JSON 帧
      }
    };
    es.onerror = () => {
      es.close();
      setLive(false);
    };
    return () => {
      es.close();
      esRef.current = null;
    };
  }, [live, runId]);

  const events = live ? liveEvents : (historyQ.data ?? []);

  return (
    <div>
      <PageHeader
        title="事件流"
        description="工作流运行的进度事件 · 历史回放与实时订阅（SSE）"
        actions={
          !live ? (
            <Button
              variant="ghost"
              onClick={() => historyQ.refetch()}
              disabled={!runId}
            >
              <RefreshCw size={14} /> 刷新
            </Button>
          ) : null
        }
      />

      <Card className="mb-4">
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <div className="mb-1.5 text-xs text-text-mid">选择工作流运行</div>
            <select
              value={runId}
              onChange={(e) => {
                setRunId(e.target.value);
                setLive(false);
              }}
              className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            >
              <option value="">选择运行…</option>
              {(runsQ.data ?? []).map((r: WorkflowRunResponse) => (
                <option key={r.id} value={r.id}>
                  {r.id.slice(0, 8)} · {statusZh(r.status)}
                </option>
              ))}
            </select>
          </div>
          {runId &&
            (live ? (
              <Button variant="danger" onClick={() => setLive(false)}>
                <Square size={14} /> 停止订阅
              </Button>
            ) : (
              <Button onClick={() => setLive(true)}>
                <Play size={14} /> 实时订阅
              </Button>
            ))}
        </div>
      </Card>

      {!runId ? (
        <EmptyState title="选择一个运行以查看事件" />
      ) : !live && historyQ.isLoading ? (
        <LoadingState />
      ) : !live && historyQ.isError ? (
        <ErrorState error={historyQ.error} onRetry={() => historyQ.refetch()} />
      ) : events.length === 0 ? (
        <EmptyState
          title={live ? "等待实时事件…" : "暂无历史事件"}
          description={live ? "驱动运行后事件将实时出现" : undefined}
        />
      ) : (
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <Radio
              size={16}
              className={cn(live ? "animate-pulse text-jade" : "text-text-low")}
            />
            {live ? "实时事件" : "历史事件"} · {events.length} 条
          </div>
          <div className="space-y-1.5">
            {events.map((evt, i) => (
              <div
                key={i}
                className="flex items-start gap-3 border-b border-border/40 py-1.5 text-sm last:border-0"
              >
                <span className="w-24 shrink-0 text-[11px] text-cyan">
                  {eventTypeZh(evt.event_type)}
                </span>
                <span className="flex-1 text-text-hi">{describeEvent(evt)}</span>
                {evt.occurred_at && (
                  <span className="shrink-0 text-[11px] text-text-low">
                    {new Date(evt.occurred_at).toLocaleTimeString()}
                  </span>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
