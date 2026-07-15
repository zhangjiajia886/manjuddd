import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { BookOpen, Film, Plus, Sparkles, Trash2 } from "lucide-react";
import {
  useCreateWorkflowRun,
  useEpisodePlanJob,
  useImportNovel,
  useNovelChapters,
  usePlanEpisodes,
  useProject,
  useProjectComposeArtifacts,
  useProjectEpisodes,
  useWorkflowTemplates,
} from "@/hooks/queries";
import { Button, Card, ErrorText, Field, Input, StatusPill } from "@/components/ui";
import { ProcessAssetGroups } from "@/components/ProcessAssets";
import type { EpisodeSpec } from "@/api/types";

// 项目详情：源小说改编（按建议生成）或手动导入 → 规划剧集 → 进入工作流。
export function ProjectDetailPage() {
  const { projectId = "" } = useParams();
  const navigate = useNavigate();

  const { data: project } = useProject(projectId);
  const chapters = useNovelChapters(projectId);
  const episodesQuery = useProjectEpisodes(projectId);
  const importNovel = useImportNovel(projectId);
  const planEpisodes = usePlanEpisodes(projectId);
  const episodePlan = useEpisodePlanJob(projectId);
  const createRun = useCreateWorkflowRun();
  const templates = useWorkflowTemplates();

  // 已规划剧集直接来自后端，进入工作台即加载真实数据。
  const episodes = episodesQuery.data ?? [];

  // 导入章节表单：默认空白，章节号按已导入的真实章节顺延。
  const nextChapterNumber = useMemo(() => {
    const nums = (chapters.data ?? []).map((c) => c.chapter_number);
    return nums.length > 0 ? Math.max(...nums) + 1 : 1;
  }, [chapters.data]);

  const [novel, setNovel] = useState({ title: "", content: "" });
  const [specs, setSpecs] = useState<EpisodeSpec[]>([
    { episode_number: 1, title: "", synopsis: "" },
  ]);
  const [templateId, setTemplateId] = useState("");
  // 目标集数：默认取项目设定，可现场调整，LLM 严格按此数量生成。
  const [targetCount, setTargetCount] = useState<number | "">("");
  // 顶部 Tab：工作台（改编/规划）/ 成片与过程资产。
  const [tab, setTab] = useState<"workbench" | "assets">("workbench");

  const linkedNovel = !!project?.novel_id;

  // 项目加载后用其设定的总集数预填目标集数输入框。
  useEffect(() => {
    if (targetCount === "" && project?.total_episodes) {
      setTargetCount(project.total_episodes);
    }
  }, [project?.total_episodes, targetCount]);

  // 模板列表加载后，默认选中第一个，避免写死不存在的 template_id
  useEffect(() => {
    if (!templateId && templates.data && templates.data.length > 0) {
      setTemplateId(templates.data[0].template_id);
    }
  }, [templates.data, templateId]);

  const doImport = () => {
    importNovel.mutate(
      {
        chapter_number: nextChapterNumber,
        title: novel.title.trim(),
        content: novel.content,
      },
      { onSuccess: () => setNovel({ title: "", content: "" }) },
    );
  };

  const doPlan = () => {
    const cleaned = specs
      .filter((s) => s.title.trim())
      .map((s, idx) => ({
        episode_number: idx + 1,
        title: s.title.trim(),
        synopsis: s.synopsis?.trim() ?? "",
      }));
    if (cleaned.length === 0) return;
    planEpisodes.mutate(cleaned);
  };

  const doGeneratePlan = () => {
    const target =
      typeof targetCount === "number" && targetCount > 0
        ? targetCount
        : undefined;
    episodePlan.start({ targetEpisodeCount: target });
  };

  const planJob = episodePlan.job;
  const planProgress =
    planJob && planJob.total > 0
      ? Math.round((planJob.completed / planJob.total) * 100)
      : 0;

  const startRun = (episodeId: string) => {
    createRun.mutate(
      { template_id: templateId, project_id: projectId, episode_id: episodeId },
      { onSuccess: (run) => navigate(`/runs/${run.id}`) },
    );
  };

  const addSpec = () =>
    setSpecs((prev) => [
      ...prev,
      { episode_number: prev.length + 1, title: "", synopsis: "" },
    ]);

  const removeSpec = (idx: number) =>
    setSpecs((prev) => prev.filter((_, i) => i !== idx));

  const updateSpec = (idx: number, patch: Partial<EpisodeSpec>) =>
    setSpecs((prev) =>
      prev.map((s, i) => (i === idx ? { ...s, ...patch } : s)),
    );

  const canPlan = specs.some((s) => s.title.trim());

  return (
    <div className="space-y-8">
      <button
        onClick={() => navigate("/projects")}
        className="text-sm text-text-mid hover:text-cyan"
      >
        ← 返回项目台
      </button>
      <div>
        <h1 className="font-display text-2xl">
          {project?.title ?? "项目工作台"}
        </h1>
        <p className="text-xs text-text-low">project: {projectId}</p>
      </div>

      <div className="flex gap-2 border-b border-border/60">
        <TabButton
          active={tab === "workbench"}
          onClick={() => setTab("workbench")}
        >
          工作台
        </TabButton>
        <TabButton active={tab === "assets"} onClick={() => setTab("assets")}>
          <Film size={14} className="mr-1 inline" />
          成片与过程资产
        </TabButton>
      </div>

      {tab === "assets" ? (
        <ProjectAssetsTab projectId={projectId} />
      ) : (
      <div className="grid gap-6 lg:grid-cols-2">
        {linkedNovel ? (
          <Card className="space-y-4">
            <h2 className="font-display text-lg">① 源小说改编</h2>
            <div className="flex items-center gap-2 rounded-lg bg-base/60 px-3 py-2 text-sm">
              <BookOpen size={16} className="text-gold" />
              <span>{project?.novel_title ?? project?.novel_id}</span>
            </div>
            <p className="text-sm text-text-mid">
              按目标集数实时调用大模型，将整本小说改编为对应数量的连续剧集，
              自动均分取材章节并为每集创作标题与集尾钩子。
            </p>
            <Field label="目标集数">
              <Input
                type="number"
                min={1}
                value={targetCount}
                placeholder="例如 120"
                onChange={(e) =>
                  setTargetCount(
                    e.target.value === "" ? "" : Number(e.target.value),
                  )
                }
              />
            </Field>
            <div className="flex flex-wrap items-center gap-3">
              <Button onClick={doGeneratePlan} disabled={episodePlan.isRunning}>
                <Sparkles size={16} />
                {episodePlan.isRunning ? "生成中…" : "按目标集数生成剧集"}
              </Button>
              <Button
                variant="ghost"
                onClick={() => navigate(`/novels/${project?.novel_id}/analysis`)}
              >
                查看专业分析
              </Button>
            </div>
            {episodePlan.isRunning && planJob && (
              <div className="space-y-1">
                <div className="h-2 w-full overflow-hidden rounded-full bg-base">
                  <div
                    className="h-full bg-cyan transition-all"
                    style={{ width: `${planProgress}%` }}
                  />
                </div>
                <p className="text-xs text-text-low">
                  已生成 {planJob.completed}/{planJob.total} 集（{planProgress}%）
                </p>
              </div>
            )}
            {planJob?.status === "completed" && (
              <p className="text-sm text-jade">
                已按 {planJob.total} 集生成完成，下方剧集列表已刷新。
              </p>
            )}
            {planJob?.status === "failed" && (
              <p className="text-sm text-rose">生成失败：{planJob.error}</p>
            )}
            <ErrorText error={episodePlan.error} />
          </Card>
        ) : (
          <Card className="space-y-4">
            <h2 className="font-display text-lg">① 导入小说章节</h2>
            <p className="text-xs text-text-low">
              未关联小说的项目可手动导入章节；推荐在小说库统一管理后关联。
              当前将导入为第 {nextChapterNumber} 章。
            </p>
            <Field label="章节标题">
              <Input
                value={novel.title}
                placeholder="输入章节标题"
                onChange={(e) => setNovel({ ...novel, title: e.target.value })}
              />
            </Field>
            <Field label="正文">
              <textarea
                className="h-24 w-full rounded-lg border border-border bg-base px-3 py-2 text-sm outline-none focus:border-cyan/60"
                value={novel.content}
                placeholder="粘贴该章节正文"
                onChange={(e) => setNovel({ ...novel, content: e.target.value })}
              />
            </Field>
            <div className="flex items-center gap-3">
              <Button
                variant="ghost"
                onClick={doImport}
                disabled={
                  importNovel.isPending ||
                  !novel.title.trim() ||
                  !novel.content.trim()
                }
              >
                {importNovel.isPending ? "导入中…" : "导入章节"}
              </Button>
              {importNovel.isSuccess && (
                <span className="text-sm text-jade">已导入</span>
              )}
              <ErrorText error={importNovel.error} />
            </div>
          </Card>
        )}

        <Card className="space-y-4">
          <h2 className="font-display text-lg">② 规划剧集</h2>
          <p className="text-sm text-text-mid">
            录入剧集后生成，再选择一集进入导演台开始工作流。
          </p>

          <div className="space-y-2">
            {specs.map((s, idx) => (
              <div key={idx} className="flex items-center gap-2">
                <span className="w-12 shrink-0 text-xs text-text-low">
                  第{idx + 1}集
                </span>
                <Input
                  value={s.title}
                  placeholder="剧集标题"
                  onChange={(e) => updateSpec(idx, { title: e.target.value })}
                />
                {specs.length > 1 && (
                  <button
                    onClick={() => removeSpec(idx)}
                    className="shrink-0 text-text-low hover:text-rose"
                    title="删除该行"
                  >
                    <Trash2 size={15} />
                  </button>
                )}
              </div>
            ))}
            <button
              onClick={addSpec}
              className="flex items-center gap-1 text-xs text-text-mid hover:text-cyan"
            >
              <Plus size={14} /> 添加一集
            </button>
          </div>

          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              onClick={doPlan}
              disabled={planEpisodes.isPending || !canPlan}
            >
              {planEpisodes.isPending ? "规划中…" : "规划剧集"}
            </Button>
            <ErrorText error={planEpisodes.error} />
          </div>

          {episodes.length > 0 && (
            <div className="space-y-2">
              <Field label="工作流模板">
                <select
                  className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
                  value={templateId}
                  onChange={(e) => setTemplateId(e.target.value)}
                >
                  {templates.isPending && <option value="">加载模板中…</option>}
                  {templates.data?.length === 0 && (
                    <option value="">无可用模板</option>
                  )}
                  {templates.data?.map((t) => (
                    <option key={t.template_id} value={t.template_id}>
                      {t.name}（{t.stages.length} 阶段）
                    </option>
                  ))}
                </select>
              </Field>
              <ErrorText error={templates.error} />
              {episodes.map((ep) => (
                <div
                  key={ep.id}
                  className="flex items-center justify-between rounded-lg border border-border px-3 py-2"
                >
                  <span className="text-sm">
                    第 {ep.episode_number} 集 · {ep.title}
                    {ep.source_chapter_range && (
                      <span className="ml-2 text-xs text-text-low">
                        取材 第{ep.source_chapter_range[0]}–
                        {ep.source_chapter_range[1]}章
                      </span>
                    )}
                  </span>
                  <div className="flex items-center gap-2">
                    <StatusPill status={ep.status} />
                    <Button
                      onClick={() => startRun(ep.id)}
                      disabled={!templateId || createRun.isPending}
                    >
                      开拍
                    </Button>
                  </div>
                </div>
              ))}
              <ErrorText error={createRun.error} />
            </div>
          )}
        </Card>
      </div>
      )}
    </div>
  );
}

// 顶部 Tab 按钮：选中态高亮下划线。
function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className={`-mb-px border-b-2 px-3 py-2 text-sm transition-colors ${
        active
          ? "border-cyan text-cyan"
          : "border-transparent text-text-mid hover:text-text-hi"
      }`}
    >
      {children}
    </button>
  );
}

// 项目级「成片与过程资产」Tab：按剧集→合成任务展示，复用过程资产分组与播放器。
function ProjectAssetsTab({ projectId }: { projectId: string }) {
  const { data, isLoading, isError } = useProjectComposeArtifacts(projectId);

  if (isLoading) return <p className="text-sm text-text-low">加载中…</p>;
  if (isError)
    return <p className="text-sm text-rose">加载过程资产失败，请稍后重试。</p>;
  if (!data || data.episodes.length === 0)
    return (
      <Card>
        <p className="text-sm text-text-mid">
          该项目暂无合成任务。完成分镜并在合成台一键合成后，成片与过程资产会显示在这里。
        </p>
      </Card>
    );

  return (
    <div className="space-y-6">
      {data.episodes.map((ep) => (
        <div key={ep.episode_id} className="space-y-3">
          <h3 className="font-display text-sm text-text-hi">
            第 {ep.episode_number ?? "?"} 集
            {ep.title && <span className="ml-2 text-text-mid">{ep.title}</span>}
          </h3>
          {ep.jobs.map((job) => (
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
      ))}
    </div>
  );
}
