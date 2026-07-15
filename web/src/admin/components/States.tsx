import type { ReactNode } from "react";
import { Loader2, Inbox, AlertCircle } from "lucide-react";
import { ApiError } from "@/api/client";

// 统一加载态
export function LoadingState({ label = "加载中…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-text-mid">
      <Loader2 className="animate-spin" size={18} />
      <span className="text-sm">{label}</span>
    </div>
  );
}

// 统一空态
export function EmptyState({
  title = "暂无数据",
  description,
  action,
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-center">
      <Inbox className="text-text-low" size={32} />
      <div>
        <p className="text-sm text-text-mid">{title}</p>
        {description && (
          <p className="mt-1 text-xs text-text-low">{description}</p>
        )}
      </div>
      {action}
    </div>
  );
}

// 统一错误态：展示后端归一化的 detail 文案。
export function ErrorState({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const msg =
    error instanceof ApiError
      ? error.message
      : error instanceof Error
        ? error.message
        : String(error);
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-center">
      <AlertCircle className="text-rose" size={32} />
      <p className="max-w-md text-sm text-text-mid">{msg}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="rounded-lg border border-border px-3 py-1.5 text-xs text-text-mid hover:text-text-hi"
        >
          重试
        </button>
      )}
    </div>
  );
}
