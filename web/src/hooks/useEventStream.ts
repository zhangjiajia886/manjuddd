import { useEffect, useRef, useState } from "react";
import { sseUrl } from "@/api/client";
import type { ProgressEvent, ProgressEventType } from "@/api/types";

interface EventStreamState {
  events: ProgressEvent[];
  connected: boolean;
  reconnecting: boolean;
}

// 后端 progress_events.py 发送的是「具名事件帧」：event: stage.progress\ndata: {...}，
// 且 data JSON 不含 event_type。按 SSE 规范，带 event: 行的帧只派发到同名监听器，
// 匿名 onmessage 收不到。故此处对 5 类事件逐一 addEventListener，
// 并把监听到的事件名回填为 event_type，重建完整 ProgressEvent。
const EVENT_TYPES: ProgressEventType[] = [
  "stage.progress",
  "stage.node",
  "approval.requested",
  "workflow.completed",
  "artifact.generated",
  "artifact.locked",
];

// 订阅某次工作流运行的实时进度事件。
// - 监听 5 类具名事件，事件名即 event_type
// - 断线指数退避重连（上限 30s）
// - 卸载时清理连接与定时器
export function useEventStream(
  runId: string | undefined,
  onEvent?: (evt: ProgressEvent) => void,
): EventStreamState {
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!runId) return;

    let source: EventSource | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let attempt = 0;
    let closed = false;
    // 跨重连去重：同一事件（类型+时间+载荷）只计一次，避免历史回放叠加。
    const seen = new Set<string>();

    const keyOf = (evt: ProgressEvent) =>
      `${evt.event_type}|${evt.occurred_at ?? ""}|${JSON.stringify(evt.payload)}`;

    // 解析具名事件帧的 data（不含 event_type），用监听到的事件名补全。
    const ingest = (eventType: ProgressEventType, raw: string) => {
      try {
        const parsed = JSON.parse(raw) as Omit<ProgressEvent, "event_type">;
        const evt: ProgressEvent = { ...parsed, event_type: eventType };
        const key = keyOf(evt);
        if (seen.has(key)) return;
        seen.add(key);
        setEvents((prev) => [...prev, evt]);
        onEventRef.current?.(evt);
      } catch {
        // 忽略无法解析的心跳/空帧
      }
    };

    const connect = () => {
      if (closed) return;
      source = new EventSource(sseUrl(`/workflow-runs/${runId}/events/stream`));

      source.onopen = () => {
        attempt = 0;
        setConnected(true);
        setReconnecting(false);
      };

      // 逐类注册具名事件监听器
      for (const type of EVENT_TYPES) {
        source.addEventListener(type, (e) =>
          ingest(type, (e as MessageEvent<string>).data),
        );
      }

      // 兜底：若后端改发匿名帧（data 内自带 event_type），仍可解析
      source.onmessage = (e: MessageEvent<string>) => {
        try {
          const evt = JSON.parse(e.data) as ProgressEvent;
          if (!evt.event_type) return;
          const key = keyOf(evt);
          if (seen.has(key)) return;
          seen.add(key);
          setEvents((prev) => [...prev, evt]);
          onEventRef.current?.(evt);
        } catch {
          // 忽略无法解析的心跳/空帧
        }
      };

      source.onerror = () => {
        setConnected(false);
        source?.close();
        if (closed) return;
        // 真断线才重连：指数退避 1s, 2s, 4s ... 上限 30s
        setReconnecting(true);
        const delay = Math.min(1000 * 2 ** attempt, 30_000);
        attempt += 1;
        retryTimer = setTimeout(connect, delay);
      };
    };

    connect();

    return () => {
      closed = true;
      source?.close();
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [runId]);

  return { events, connected, reconnecting };
}
