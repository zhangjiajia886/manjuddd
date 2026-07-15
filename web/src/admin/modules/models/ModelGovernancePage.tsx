import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Cell,
} from "recharts";
import { BarChart3, RefreshCw } from "lucide-react";
import { modelGovernanceApi } from "@/api/modelGovernance";
import { Button, Card } from "@/components/ui";
import {
  PageHeader,
  ErrorState,
  EmptyState,
  LoadingState,
} from "@/admin/components";

type Tab = "stats" | "scorecards" | "compare";

const BAR_COLORS = ["#5BD6D0", "#E8B670", "#7BD88F", "#F2A65A", "#E5688A"];

// 治理统计与 AB：按调用点展示成本/耗时/失败率、四维综合分、横向对比。
export function ModelGovernancePage() {
  const [callPointId, setCallPointId] = useState("");
  const [tab, setTab] = useState<Tab>("stats");

  const callPointsQ = useQuery({
    queryKey: ["admin", "model-call-points"],
    queryFn: () => modelGovernanceApi.listCallPoints(),
  });

  const statsQ = useQuery({
    queryKey: ["admin", "gov-stats", callPointId],
    queryFn: () => modelGovernanceApi.stats(callPointId),
    enabled: !!callPointId && tab === "stats",
  });
  const cardsQ = useQuery({
    queryKey: ["admin", "gov-scorecards", callPointId],
    queryFn: () => modelGovernanceApi.scorecards(callPointId),
    enabled: !!callPointId && tab === "scorecards",
  });
  const compareQ = useQuery({
    queryKey: ["admin", "gov-compare", callPointId],
    queryFn: () => modelGovernanceApi.compare(callPointId),
    enabled: !!callPointId && tab === "compare",
  });

  const failRateData = useMemo(
    () =>
      (statsQ.data ?? []).map((s) => ({
        name: s.model_id,
        失败率: Math.round(s.failure_rate * 100),
        平均耗时: Math.round(s.avg_latency_ms),
        平均成本: s.avg_cost,
      })),
    [statsQ.data],
  );

  const scoreData = useMemo(
    () =>
      (cardsQ.data ?? []).map((c) => ({
        name: c.model_id,
        综合分: Number(c.comprehensive_score.toFixed(2)),
        质量分: Number(c.quality_score.toFixed(2)),
      })),
    [cardsQ.data],
  );

  const activeQ =
    tab === "stats" ? statsQ : tab === "scorecards" ? cardsQ : compareQ;

  return (
    <div>
      <PageHeader
        title="治理统计与 AB"
        description="按调用点聚合模型调用留痕 · 成本/耗时/失败率/综合分/横向对比"
        actions={
          <Button
            variant="ghost"
            onClick={() => activeQ.refetch()}
            disabled={!callPointId}
          >
            <RefreshCw size={14} /> 刷新
          </Button>
        }
      />

      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="min-w-64">
            <select
              value={callPointId}
              onChange={(e) => setCallPointId(e.target.value)}
              className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
            >
              <option value="">选择调用点…</option>
              {(callPointsQ.data ?? []).map((cp) => (
                <option key={cp.call_point_id} value={cp.call_point_id}>
                  {cp.name}（{cp.modality}）
                </option>
              ))}
            </select>
          </div>
          <div className="flex gap-1 rounded-lg border border-border p-1">
            {(
              [
                ["stats", "统计"],
                ["scorecards", "评分卡"],
                ["compare", "对比"],
              ] as [Tab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={
                  tab === key
                    ? "rounded-md bg-cyan/10 px-3 py-1 text-sm text-cyan"
                    : "rounded-md px-3 py-1 text-sm text-text-mid hover:text-text-hi"
                }
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </Card>

      {!callPointId ? (
        <EmptyState title="选择一个调用点以查看治理数据" />
      ) : activeQ.isLoading ? (
        <LoadingState />
      ) : activeQ.isError ? (
        <ErrorState error={activeQ.error} onRetry={() => activeQ.refetch()} />
      ) : tab === "stats" ? (
        failRateData.length === 0 ? (
          <EmptyState title="该调用点暂无调用留痕" description="运行评测或生产调用后产生统计" />
        ) : (
          <div className="space-y-4">
            <Card>
              <ChartTitle title="失败率（%）" />
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={failRateData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#232A3B" />
                  <XAxis dataKey="name" stroke="#9AA4BC" fontSize={11} />
                  <YAxis stroke="#9AA4BC" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      background: "#141925",
                      border: "1px solid #232A3B",
                      borderRadius: 8,
                      color: "#ECF0F8",
                    }}
                  />
                  <Bar dataKey="失败率" radius={[4, 4, 0, 0]}>
                    {failRateData.map((_, i) => (
                      <Cell key={i} fill={BAR_COLORS[i % BAR_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Card>
            <div className="grid gap-4 md:grid-cols-2">
              <Card>
                <ChartTitle title="平均耗时（ms）" />
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={failRateData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#232A3B" />
                    <XAxis dataKey="name" stroke="#9AA4BC" fontSize={11} />
                    <YAxis stroke="#9AA4BC" fontSize={11} />
                    <Tooltip
                      contentStyle={{
                        background: "#141925",
                        border: "1px solid #232A3B",
                        borderRadius: 8,
                        color: "#ECF0F8",
                      }}
                    />
                    <Bar dataKey="平均耗时" fill="#5BD6D0" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Card>
              <Card>
                <ChartTitle title="平均成本（¥）" />
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={failRateData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#232A3B" />
                    <XAxis dataKey="name" stroke="#9AA4BC" fontSize={11} />
                    <YAxis stroke="#9AA4BC" fontSize={11} />
                    <Tooltip
                      contentStyle={{
                        background: "#141925",
                        border: "1px solid #232A3B",
                        borderRadius: 8,
                        color: "#ECF0F8",
                      }}
                    />
                    <Bar dataKey="平均成本" fill="#E8B670" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Card>
            </div>
          </div>
        )
      ) : tab === "scorecards" ? (
        scoreData.length === 0 ? (
          <EmptyState title="暂无评分卡数据" />
        ) : (
          <Card>
            <ChartTitle title="综合分 vs 质量分" />
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={scoreData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#232A3B" />
                <XAxis dataKey="name" stroke="#9AA4BC" fontSize={11} />
                <YAxis stroke="#9AA4BC" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    background: "#141925",
                    border: "1px solid #232A3B",
                    borderRadius: 8,
                    color: "#ECF0F8",
                  }}
                />
                <Bar dataKey="综合分" fill="#5BD6D0" radius={[4, 4, 0, 0]} />
                <Bar dataKey="质量分" fill="#E8B670" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Card>
        )
      ) : (compareQ.data?.length ?? 0) === 0 ? (
        <EmptyState title="暂无对比数据" />
      ) : (
        <div className="space-y-3">
          {compareQ.data!.map((row) => (
            <Card key={row.model_id}>
              <div className="mb-2 flex items-center justify-between">
                <div className="text-sm text-text-hi">
                  {row.model_id}
                  <code className="ml-2 text-[10px] text-text-low">
                    {row.provider_id}
                  </code>
                </div>
                <div className="flex gap-4 text-xs text-text-mid">
                  <span>调用 {row.stats.total_calls}</span>
                  <span className="text-jade">
                    成功率 {Math.round(row.stats.success_rate * 100)}%
                  </span>
                  <span>耗时 {Math.round(row.stats.avg_latency_ms)}ms</span>
                  <span>成本 ¥{row.stats.avg_cost.toFixed(4)}</span>
                </div>
              </div>
              <div className="space-y-1">
                {row.sample_outputs.slice(0, 3).map((o, i) => (
                  <pre
                    key={i}
                    className="overflow-x-auto rounded bg-base p-2 text-[11px] text-text-mid"
                  >
                    {JSON.stringify(o)}
                  </pre>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function ChartTitle({ title }: { title: string }) {
  return (
    <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
      <BarChart3 size={16} className="text-cyan" />
      {title}
    </div>
  );
}
