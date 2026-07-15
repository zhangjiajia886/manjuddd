import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Sparkles,
  Database,
  Check,
  X,
  Film,
} from "lucide-react";
import {
  useMergeChapters,
  useNovel,
  useNovelComposeArtifacts,
  useRenameChapter,
} from "@/hooks/queries";
import { Button, Card, ErrorText, Input, StatusPill } from "@/components/ui";
import { ProcessAssetGroups } from "@/components/ProcessAssets";
import type { NovelChapterFull } from "@/api/types";

type Tab = "overview" | "chapters" | "assets";

// 小说详情·上传管理（A2）：概览 + 章节管理 + 两个独立手动动作入口（分析 A3 / 知识库 A4）。
export function NovelDetailPage() {
  const { novelId } = useParams();
  const navigate = useNavigate();
  const { data: novel, isLoading } = useNovel(novelId);
  const [tab, setTab] = useState<Tab>("overview");

  if (isLoading) return <p className="text-sm text-text-low">加载中…</p>;
  if (!novel) return <p className="text-sm text-rose">小说不存在</p>;

  return (
    <div className="space-y-6">
      <button
        onClick={() => navigate("/novels")}
        className="flex items-center gap-1 text-sm text-text-mid hover:text-cyan"
      >
        <ArrowLeft size={14} /> 小说库
      </button>

      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-display text-2xl">{novel.title}</h1>
          <p className="text-xs text-text-low">
            {novel.author || "佚名"} · {novel.word_count.toLocaleString()} 字 ·{" "}
            {novel.chapter_count} 章
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="ghost"
            onClick={() => navigate(`/novels/${novel.id}/analysis`)}
          >
            <Sparkles size={16} /> 发起专业分析
          </Button>
          <Button
            variant="ghost"
            onClick={() => navigate(`/novels/${novel.id}/knowledge`)}
          >
            <Database size={16} /> 加入小说知识库
          </Button>
        </div>
      </div>

      <div className="flex gap-4 border-b border-border text-sm">
        <TabButton active={tab === "overview"} onClick={() => setTab("overview")}>
          概览
        </TabButton>
        <TabButton active={tab === "chapters"} onClick={() => setTab("chapters")}>
          章节管理
        </TabButton>
        <TabButton active={tab === "assets"} onClick={() => setTab("assets")}>
          成片与过程资产
        </TabButton>
      </div>

      {tab === "overview" && (
        <OverviewTab novel={novel} onNavigate={navigate} />
      )}
      {tab === "chapters" && (
        <ChaptersTab novelId={novel.id} chapters={novel.chapters} />
      )}
      {tab === "assets" && <AssetsTab novelId={novel.id} />}
    </div>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className={`-mb-px border-b-2 pb-2 ${
        active
          ? "border-cyan text-cyan"
          : "border-transparent text-text-mid hover:text-text-hi"
      }`}
    >
      {children}
    </button>
  );
}

const ANALYSIS_STATUS_LABEL: Record<string, string> = {
  not_started: "未分析",
  running: "分析中…",
  completed: "已完成",
};
const KNOWLEDGE_STATUS_LABEL: Record<string, string> = {
  not_indexed: "未入库",
  indexing: "入库中…",
  indexed: "已入库",
};

function OverviewTab({
  novel,
  onNavigate,
}: {
  novel: {
    id: string;
    word_count: number;
    chapter_count: number;
    analysis_status: string;
    knowledge_status: string;
  };
  onNavigate: (path: string) => void;
}) {
  const stats = [
    { label: "总字数", value: novel.word_count.toLocaleString() },
    { label: "章节数", value: novel.chapter_count },
    {
      label: "分析状态",
      value: ANALYSIS_STATUS_LABEL[novel.analysis_status] ?? novel.analysis_status,
    },
    {
      label: "入库状态",
      value: KNOWLEDGE_STATUS_LABEL[novel.knowledge_status] ?? novel.knowledge_status,
    },
  ];

  const analysisDone = novel.analysis_status === "completed";
  const knowledgeDone = novel.knowledge_status === "indexed";

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map((s) => (
          <Card key={s.label} className="space-y-1">
            <p className="text-xs text-text-low">{s.label}</p>
            <p className="font-display text-xl">{s.value}</p>
          </Card>
        ))}
      </div>

      <div>
        <p className="mb-3 text-sm text-text-mid">原料加工</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <EntryCard
            icon={<Sparkles size={20} className="text-cyan" />}
            title="专业分析"
            desc="对小说做多维度专业分析，产出结构、人物、世界观等报告。"
            statusLabel={
              ANALYSIS_STATUS_LABEL[novel.analysis_status] ?? novel.analysis_status
            }
            statusDone={analysisDone}
            actionLabel={analysisDone ? "查看分析" : "发起分析"}
            onClick={() => onNavigate(`/novels/${novel.id}/analysis`)}
          />
          <EntryCard
            icon={<Database size={20} className="text-gold" />}
            title="小说知识库"
            desc="将小说切块向量化入库，供创作检索与参考注入。"
            statusLabel={
              KNOWLEDGE_STATUS_LABEL[novel.knowledge_status] ?? novel.knowledge_status
            }
            statusDone={knowledgeDone}
            actionLabel={knowledgeDone ? "查看知识库" : "加入知识库"}
            onClick={() => onNavigate(`/novels/${novel.id}/knowledge`)}
          />
        </div>
      </div>
    </div>
  );
}

function EntryCard({
  icon,
  title,
  desc,
  statusLabel,
  statusDone,
  actionLabel,
  onClick,
}: {
  icon: React.ReactNode;
  title: string;
  desc: string;
  statusLabel: string;
  statusDone: boolean;
  actionLabel: string;
  onClick: () => void;
}) {
  return (
    <Card className="flex flex-col gap-3 transition-colors hover:border-cyan/50">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-2">
          {icon}
          <p className="font-display text-lg">{title}</p>
        </div>
        <span
          className={`rounded-full border px-2 py-0.5 text-xs ${
            statusDone
              ? "border-jade/40 bg-jade/10 text-jade"
              : "border-border text-text-mid"
          }`}
        >
          {statusLabel}
        </span>
      </div>
      <p className="text-sm text-text-mid">{desc}</p>
      <div>
        <Button variant="ghost" onClick={onClick}>
          {actionLabel} <ArrowRight size={14} />
        </Button>
      </div>
    </Card>
  );
}

function ChaptersTab({
  novelId,
  chapters,
}: {
  novelId: string;
  chapters: NovelChapterFull[];
}) {
  const rename = useRenameChapter(novelId);
  const merge = useMergeChapters(novelId);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);

  const startEdit = (c: NovelChapterFull) => {
    setEditing(c.id);
    setDraft(c.title);
  };

  const saveEdit = (chapterId: string) => {
    rename.mutate(
      { chapterId, title: draft },
      { onSuccess: () => setEditing(null) },
    );
  };

  return (
    <div className="space-y-3">
      <ErrorText error={rename.error || merge.error} />
      {chapters.map((c, idx) => (
        <Card key={c.id} className="space-y-2">
          <div className="flex items-center gap-3">
            <span className="text-xs text-text-low">#{c.chapter_number}</span>
            {editing === c.id ? (
              <div className="flex flex-1 items-center gap-2">
                <Input
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                />
                <button
                  onClick={() => saveEdit(c.id)}
                  className="text-jade hover:opacity-80"
                >
                  <Check size={16} />
                </button>
                <button
                  onClick={() => setEditing(null)}
                  className="text-text-low hover:text-text-hi"
                >
                  <X size={16} />
                </button>
              </div>
            ) : (
              <button
                onClick={() => startEdit(c)}
                className="flex-1 text-left font-medium hover:text-cyan"
                title="点击重命名"
              >
                {c.title}
              </button>
            )}
            <span className="text-xs text-text-low">{c.word_count} 字</span>
            <button
              onClick={() => setExpanded(expanded === c.id ? null : c.id)}
              className="text-xs text-text-mid hover:text-cyan"
            >
              {expanded === c.id ? "收起" : "阅读"}
            </button>
            {idx > 0 && (
              <button
                onClick={() =>
                  merge.mutate({
                    firstId: chapters[idx - 1].id,
                    secondId: c.id,
                  })
                }
                className="text-xs text-text-mid hover:text-gold"
                title="并入上一章"
              >
                上并
              </button>
            )}
          </div>
          {expanded === c.id && (
            <p className="whitespace-pre-wrap rounded-lg bg-base/60 p-3 text-sm text-text-mid">
              {c.content || "（空）"}
            </p>
          )}
        </Card>
      ))}
    </div>
  );
}

// 成片与过程资产：按小说聚合全部合成任务，展示成片与各步骤过程资产，刷新可见。
function AssetsTab({ novelId }: { novelId: string }) {
  const { data, isLoading, isError } = useNovelComposeArtifacts(novelId);

  if (isLoading) return <p className="text-sm text-text-low">加载中…</p>;
  if (isError)
    return <p className="text-sm text-rose">加载过程资产失败，请稍后重试。</p>;
  if (!data || data.jobs.length === 0)
    return (
      <Card>
        <p className="text-sm text-text-mid">
          该小说暂无合成任务。完成分镜并在合成台一键合成后，成片与过程资产会显示在这里。
        </p>
      </Card>
    );

  return (
    <div className="space-y-4">
      {data.jobs.map((job) => (
        <Card key={job.job_id} className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Film size={16} className="text-cyan" />
              <span className="font-display text-sm text-text-hi">
                合成任务 {job.job_id.slice(0, 8)}
              </span>
            </div>
            <StatusPill status={job.status} />
          </div>

          {job.final_video && (
            <div className="rounded-lg border border-cyan/30 bg-cyan/5 px-3 py-2 text-sm">
              <span className="text-cyan">成片</span>
              <span className="ml-2 text-text-hi">
                v{job.final_video.version} · {job.final_video.duration_sec}s
              </span>
            </div>
          )}

          {job.error_message && (
            <p className="text-sm text-rose">错误：{job.error_message}</p>
          )}

          <ProcessAssetGroups artifacts={job.artifacts} />
        </Card>
      ))}
    </div>
  );
}
