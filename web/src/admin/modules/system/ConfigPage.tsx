import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Lock, KeyRound, RotateCcw } from "lucide-react";
import type { ConfigFieldResponse } from "@/api/system";
import { systemApi } from "@/api/system";
import { Button, Card } from "@/components/ui";
import { PageHeader, LoadingState, ErrorState } from "@/admin/components";

// 配置中心：GET /config 按分类分组只读展示；secret 仅显示是否已设置 + 掩码尾段。
export function ConfigPage() {
  const q = useQuery({
    queryKey: ["admin", "config"],
    queryFn: () => systemApi.getConfig(),
  });

  return (
    <div>
      <PageHeader
        title="配置中心"
        description="运行时配置只读视图 · 密钥字段已脱敏，写回端点待后端补齐"
        badge={
          <span className="rounded-full border border-amber/40 bg-amber/10 px-2 py-0.5 text-[11px] text-amber">
            只读脱敏
          </span>
        }
        actions={
          <Button variant="ghost" onClick={() => q.refetch()}>
            <RefreshCw size={14} /> 刷新
          </Button>
        }
      />

      {q.isLoading ? (
        <LoadingState />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {(q.data?.categories ?? []).map((cat) => (
            <Card key={cat.category}>
              <div className="mb-3 font-display text-sm text-text-hi">
                {cat.category}
              </div>
              <div className="space-y-2.5">
                {cat.fields.map((f) => (
                  <ConfigRow key={f.key} field={f} />
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function ConfigRow({ field }: { field: ConfigFieldResponse }) {
  const isSecret = field.secret != null;
  return (
    <div className="flex items-start justify-between gap-3 border-b border-border/40 pb-2 last:border-0">
      <div className="min-w-0">
        <div className="flex items-center gap-1.5 text-sm text-text-hi">
          {field.label}
          {isSecret && <KeyRound size={12} className="text-gold" />}
          {!field.editable && <Lock size={12} className="text-text-low" />}
          {field.requires_restart && (
            <RotateCcw size={12} className="text-amber" />
          )}
        </div>
        {field.description && (
          <p className="mt-0.5 text-[11px] text-text-low">{field.description}</p>
        )}
        <code className="text-[10px] text-text-low">{field.key}</code>
      </div>
      <div className="shrink-0 text-right">
        {isSecret ? (
          field.secret?.is_set ? (
            <span className="rounded border border-border px-2 py-0.5 font-mono text-xs text-text-mid">
              {field.secret.masked || "••••"}
            </span>
          ) : (
            <span className="text-xs text-text-low">未设置</span>
          )
        ) : (
          <span className="font-mono text-xs text-text-mid">
            {formatValue(field.value)}
          </span>
        )}
      </div>
    </div>
  );
}

function formatValue(v: unknown): string {
  if (v == null) return "—";
  if (typeof v === "boolean") return v ? "true" : "false";
  return String(v);
}
