import { useQuery } from "@tanstack/react-query";
import { Activity, RefreshCw, CheckCircle2, XCircle } from "lucide-react";
import { systemApi } from "@/api/system";
import { Button, Card } from "@/components/ui";
import { PageHeader, LoadingState, ErrorState } from "@/admin/components";

// 系统状态：GET /health（健康卡片）+ GET /runtime-config（公共运行时配置）。
export function HealthPage() {
  const healthQ = useQuery({
    queryKey: ["admin", "health"],
    queryFn: () => systemApi.getHealth(),
    refetchInterval: 15_000,
  });
  const rcQ = useQuery({
    queryKey: ["admin", "runtime-config"],
    queryFn: () => systemApi.getRuntimeConfig(),
  });

  const ok =
    typeof healthQ.data?.status === "string" &&
    healthQ.data.status.toLowerCase() === "ok";

  return (
    <div>
      <PageHeader
        title="系统状态"
        description="服务健康检查 · 公共运行时配置（每 15s 自动刷新）"
        actions={
          <Button
            variant="ghost"
            onClick={() => {
              healthQ.refetch();
              rcQ.refetch();
            }}
          >
            <RefreshCw size={14} /> 刷新
          </Button>
        }
      />

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <Activity size={16} className="text-cyan" />
            健康检查
          </div>
          {healthQ.isLoading ? (
            <LoadingState />
          ) : healthQ.isError ? (
            <ErrorState error={healthQ.error} onRetry={() => healthQ.refetch()} />
          ) : (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                {ok ? (
                  <CheckCircle2 className="text-jade" size={20} />
                ) : (
                  <XCircle className="text-rose" size={20} />
                )}
                <span
                  className={`font-display text-lg ${ok ? "text-jade" : "text-rose"}`}
                >
                  {ok ? "运行正常" : "异常"}
                </span>
              </div>
              <div className="space-y-1.5">
                {Object.entries(healthQ.data ?? {}).map(([k, v]) => (
                  <KvRow key={k} k={k} v={v} />
                ))}
              </div>
            </div>
          )}
        </Card>

        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <Activity size={16} className="text-gold" />
            运行时配置
          </div>
          {rcQ.isLoading ? (
            <LoadingState />
          ) : rcQ.isError ? (
            <ErrorState error={rcQ.error} onRetry={() => rcQ.refetch()} />
          ) : (
            <div className="space-y-1.5">
              {Object.entries(rcQ.data ?? {}).map(([k, v]) => (
                <KvRow key={k} k={k} v={v} />
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

function KvRow({ k, v }: { k: string; v: unknown }) {
  return (
    <div className="flex items-center justify-between border-b border-border/40 pb-1.5 text-sm last:border-0">
      <span className="text-text-mid">{k}</span>
      <span className="font-mono text-xs text-text-hi">
        {typeof v === "boolean" ? String(v) : String(v ?? "—")}
      </span>
    </div>
  );
}
