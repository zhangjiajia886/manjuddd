import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Workflow,
  FolderKanban,
  BookText,
  ClipboardCheck,
  ArrowRight,
} from "lucide-react";
import { workflowRunsApi } from "@/api/workflowRuns";
import { projectsApi } from "@/api/projects";
import { novelsApi } from "@/api/novels";
import { Card } from "@/components/ui";
import { PageHeader, LoadingState } from "@/admin/components";
import { useCurrentUser } from "@/admin/auth";

// 概览：聚合运行/项目/小说与待审批，复用各 list 端点做汇总卡片。
export function DashboardPage() {
  const { currentUser } = useCurrentUser();

  const runsQ = useQuery({
    queryKey: ["admin", "runs"],
    queryFn: () => workflowRunsApi.list(),
  });
  const projectsQ = useQuery({
    queryKey: ["admin", "projects"],
    queryFn: () => projectsApi.list(),
  });
  const novelsQ = useQuery({
    queryKey: ["admin", "novels"],
    queryFn: () => novelsApi.list(),
  });

  const runs = runsQ.data ?? [];
  const running = runs.filter((r) => r.status.toLowerCase().includes("run")).length;
  const awaiting = runs.filter((r) =>
    r.status.toLowerCase().includes("approval") ||
    r.status.toLowerCase().includes("wait"),
  ).length;
  const failed = runs.filter((r) => r.status.toLowerCase().includes("fail")).length;
  const failRate = runs.length ? Math.round((failed / runs.length) * 100) : 0;

  const stats = [
    {
      label: "工作流运行",
      value: runs.length,
      sub: `${running} 运行中`,
      icon: Workflow,
      to: "/admin/runs",
      color: "text-cyan",
    },
    {
      label: "待办审批",
      value: awaiting,
      sub: "需处理",
      icon: ClipboardCheck,
      to: "/admin/runs",
      color: "text-gold",
    },
    {
      label: "项目",
      value: projectsQ.data?.length ?? 0,
      sub: "全部项目",
      icon: FolderKanban,
      to: "/admin/projects",
      color: "text-jade",
    },
    {
      label: "小说",
      value: novelsQ.data?.length ?? 0,
      sub: "原料库",
      icon: BookText,
      to: "/admin/novels",
      color: "text-amber",
    },
  ];

  const loading = runsQ.isLoading || projectsQ.isLoading || novelsQ.isLoading;

  return (
    <div>
      <PageHeader
        title={`欢迎，${currentUser?.name ?? "操作者"}`}
        description="运营总览 · 生产健康 · 待办审批"
      />

      {loading ? (
        <LoadingState />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {stats.map((s) => {
              const Icon = s.icon;
              return (
                <Link key={s.label} to={s.to}>
                  <Card className="transition hover:border-cyan/40">
                    <div className="flex items-center justify-between">
                      <Icon className={s.color} size={20} />
                      <ArrowRight size={14} className="text-text-low" />
                    </div>
                    <div className="mt-3 font-display text-2xl text-text-hi">
                      {s.value}
                    </div>
                    <div className="mt-0.5 text-xs text-text-mid">{s.label}</div>
                    <div className="text-[11px] text-text-low">{s.sub}</div>
                  </Card>
                </Link>
              );
            })}
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <div className="mb-3 text-sm text-text-hi">生产健康</div>
              <div className="space-y-2 text-sm">
                <HealthRow label="运行中" value={running} tone="text-cyan" />
                <HealthRow label="待审批" value={awaiting} tone="text-gold" />
                <HealthRow label="失败" value={failed} tone="text-rose" />
                <HealthRow
                  label="失败率"
                  value={`${failRate}%`}
                  tone={failRate > 20 ? "text-rose" : "text-jade"}
                />
              </div>
            </Card>

            <Card>
              <div className="mb-3 text-sm text-text-hi">快速入口</div>
              <div className="grid grid-cols-2 gap-2 text-sm">
                <QuickLink to="/admin/runs" label="工作流运行" />
                <QuickLink to="/admin/compose" label="合成中心" />
                <QuickLink to="/admin/final-review" label="成片终审" />
                <QuickLink to="/admin/publish" label="发布分发" />
                <QuickLink to="/admin/quality-reviews" label="质量审查" />
                <QuickLink to="/admin/change-sets" label="变更审批" />
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

function HealthRow({
  label,
  value,
  tone,
}: {
  label: string;
  value: number | string;
  tone: string;
}) {
  return (
    <div className="flex items-center justify-between border-b border-border/40 pb-1.5 last:border-0">
      <span className="text-text-mid">{label}</span>
      <span className={tone}>{value}</span>
    </div>
  );
}

function QuickLink({ to, label }: { to: string; label: string }) {
  return (
    <Link
      to={to}
      className="rounded-lg border border-border px-3 py-2 text-text-mid transition hover:border-cyan/40 hover:text-text-hi"
    >
      {label}
    </Link>
  );
}
