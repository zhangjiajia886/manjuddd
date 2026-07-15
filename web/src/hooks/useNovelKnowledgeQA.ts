import { useCallback, useRef, useState } from "react";
import { sseUrl } from "@/api/client";
import type { AskNovelKnowledgeBody, NovelQASource } from "@/api/types";

// 小说知识库 RAG 流式问答 hook。
// 后端 /novels/{id}/knowledge/ask 以 SSE 返回具名事件帧（sources/delta/done/error）。
// EventSource 仅支持 GET，问答需 POST 携带 body，故用 fetch + ReadableStream 手动解析 SSE。
interface QAState {
  // 是否正在生成回答（请求中 + 流式输出中）
  streaming: boolean;
  // 检索到的原著引用片段（先于回答到达）
  sources: NovelQASource[];
  // 已累积的回答文本（打字机式增量拼接）
  answer: string;
  // 错误信息（网络/供应商/后端 error 事件）
  error: string | null;
}

const INITIAL: QAState = {
  streaming: false,
  sources: [],
  answer: "",
  error: null,
};

// 解析 SSE 文本缓冲：按空行切帧，返回已完整的帧与剩余未完成缓冲。
function parseFrames(buffer: string): {
  frames: { event: string; data: string }[];
  rest: string;
} {
  const frames: { event: string; data: string }[] = [];
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  for (const block of parts) {
    if (!block.trim()) continue;
    let event = "message";
    let data = "";
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data += line.slice(5).trim();
    }
    frames.push({ event, data });
  }
  return { frames, rest };
}

export function useNovelKnowledgeQA(novelId: string) {
  const [state, setState] = useState<QAState>(INITIAL);
  const controllerRef = useRef<AbortController | null>(null);

  const stop = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    setState((s) => ({ ...s, streaming: false }));
  }, []);

  const ask = useCallback(
    async (body: AskNovelKnowledgeBody) => {
      // 取消上一次未完成的流，避免并发写入。
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      setState({ streaming: true, sources: [], answer: "", error: null });

      try {
        const res = await fetch(sseUrl(`/novels/${novelId}/knowledge/ask`), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
          signal: controller.signal,
        });

        if (!res.ok || !res.body) {
          const detail = await res.json().catch(() => undefined);
          const message =
            (detail && typeof detail === "object" && "detail" in detail
              ? String((detail as { detail: unknown }).detail)
              : undefined) ?? `请求失败 (${res.status})`;
          setState((s) => ({ ...s, streaming: false, error: message }));
          return;
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const { frames, rest } = parseFrames(buffer);
          buffer = rest;
          for (const frame of frames) {
            if (frame.event === "sources") {
              const payload = JSON.parse(frame.data) as { hits: NovelQASource[] };
              setState((s) => ({ ...s, sources: payload.hits ?? [] }));
            } else if (frame.event === "delta") {
              const payload = JSON.parse(frame.data) as { text: string };
              setState((s) => ({ ...s, answer: s.answer + (payload.text ?? "") }));
            } else if (frame.event === "error") {
              const payload = JSON.parse(frame.data) as { message: string };
              setState((s) => ({ ...s, error: payload.message, streaming: false }));
            } else if (frame.event === "done") {
              setState((s) => ({ ...s, streaming: false }));
            }
          }
        }
        setState((s) => ({ ...s, streaming: false }));
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setState((s) => ({
          ...s,
          streaming: false,
          error: err instanceof Error ? err.message : "网络错误",
        }));
      } finally {
        controllerRef.current = null;
      }
    },
    [novelId],
  );

  const reset = useCallback(() => setState(INITIAL), []);

  return { ...state, ask, stop, reset };
}
