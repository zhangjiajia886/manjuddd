import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Database, Send, Square } from "lucide-react";
import { useIndexNovelKnowledge, useNovel } from "@/hooks/queries";
import { useNovelKnowledgeQA } from "@/hooks/useNovelKnowledgeQA";
import { Button, Card, ErrorText, Input } from "@/components/ui";
import type { KnowledgeStatus } from "@/api/types";

const STATUS_LABEL: Record<KnowledgeStatus, string> = {
  not_indexed: "未入库",
  indexing: "入库中…",
  indexed: "已入库",
};

// 小说知识库页（A4）：原著语义库，手动入库，独立于 C 域漫剧知识库。
export function NovelKnowledgePage() {
  const { novelId } = useParams();
  const navigate = useNavigate();
  const { data: novel } = useNovel(novelId);
  const index = useIndexNovelKnowledge(novelId ?? "");
  const qa = useNovelKnowledgeQA(novelId ?? "");
  const [strategy, setStrategy] = useState("by_chapter");
  const [question, setQuestion] = useState("");
  const [showSources, setShowSources] = useState(true);

  const status = novel?.knowledge_status ?? "not_indexed";
  const indexed = status === "indexed";

  const submit = () => {
    const q = question.trim();
    if (!q || qa.streaming) return;
    qa.ask({ question: q, top_k: 5 });
  };

  return (
    <div className="space-y-6">
      <button
        onClick={() => navigate(`/novels/${novelId}`)}
        className="flex items-center gap-1 text-sm text-text-mid hover:text-cyan"
      >
        <ArrowLeft size={14} /> 小说详情
      </button>

      <div>
        <h1 className="font-display text-2xl">
          {novel?.title ?? "小说"} · 小说知识库
        </h1>
        <p className="text-sm text-text-mid">
          原著语义库，供分析引用原著、生成阶段回原著查证情节/设定。
        </p>
        <p className="mt-1 text-xs text-gold">
          ※ 这是「小说原著」的检索库，与治理后台的「漫剧知识库」完全独立。
        </p>
      </div>

      <Card className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-xs text-text-low">入库状态</p>
            <p className="font-display text-lg">{STATUS_LABEL[status]}</p>
          </div>
          <div className="flex items-end gap-3">
            <div>
              <p className="mb-1 text-xs text-text-low">切块策略</p>
              <select
                className="rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value)}
              >
                <option value="by_chapter">按章切块</option>
                <option value="by_paragraph">按段落切块</option>
              </select>
            </div>
            <Button
              onClick={() => index.start(strategy)}
              disabled={index.isPending}
            >
              <Database size={16} />
              {index.isPending
                ? "入库中…"
                : indexed
                  ? "重新入库"
                  : "加入知识库"}
            </Button>
          </div>
        </div>
        {index.isPending && index.job && index.job.status !== "failed" && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs text-text-mid">
              <span>向量化入库中…</span>
              <span>
                {index.job.completed}/{index.job.total} 章
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-base">
              <div
                className="h-full rounded-full bg-cyan transition-all duration-300"
                style={{
                  width: `${Math.round((index.job.completed / Math.max(index.job.total, 1)) * 100)}%`,
                }}
              />
            </div>
          </div>
        )}
        {index.job?.status === "completed" && (
          <p className="text-sm text-jade">
            已写入 {index.job.chunk_count} 个语义块。
          </p>
        )}
        {index.job?.status === "failed" && (
          <p className="text-sm text-rose-400">
            入库失败：{index.job.error || "未知错误"}
          </p>
        )}
        <ErrorText error={index.error} />
      </Card>

      <Card className="space-y-4">
        <div className="flex items-center justify-between">
          <p className="font-display text-base">原著问答</p>
          <p className="text-xs text-text-low">
            基于检索到的原著片段生成回答，结果以引用为准。
          </p>
        </div>
        <div className="flex gap-3">
          <Input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="向原著提问，如：主角第一次反击发生在哪一章？"
            onKeyDown={(e) => {
              if (e.key === "Enter") submit();
            }}
          />
          {qa.streaming ? (
            <Button onClick={qa.stop}>
              <Square size={16} /> 停止
            </Button>
          ) : (
            <Button onClick={submit} disabled={!question.trim()}>
              <Send size={16} /> 提问
            </Button>
          )}
        </div>
        {qa.error && <ErrorText error={qa.error} />}

        {(qa.answer || qa.streaming) && (
          <div className="rounded-lg bg-base/60 p-4 text-sm leading-relaxed text-text-hi">
            <p className="whitespace-pre-wrap">
              {qa.answer}
              {qa.streaming && (
                <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-cyan align-text-bottom" />
              )}
            </p>
          </div>
        )}

        {qa.sources.length > 0 && (
          <div className="space-y-2">
            <button
              onClick={() => setShowSources((v) => !v)}
              className="text-xs text-cyan hover:underline"
            >
              {showSources ? "收起" : "展开"}引用来源（{qa.sources.length}）
            </button>
            {showSources && (
              <div className="space-y-2">
                {qa.sources.map((hit) => (
                  <div
                    key={hit.chunk_id}
                    className="rounded-lg bg-base/40 p-3 text-sm"
                  >
                    <div className="mb-1 flex items-center justify-between text-xs text-text-low">
                      <span>
                        第{hit.chapter_number}章 · {hit.chapter_title}
                      </span>
                      <span className="text-cyan">
                        相似度 {hit.score.toFixed(3)}
                      </span>
                    </div>
                    <p className="line-clamp-3 text-text-mid">{hit.snippet}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
