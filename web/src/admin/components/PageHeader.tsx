import type { ReactNode } from "react";

// 页面头：标题 + 描述 + 右侧操作区。后台各页统一使用。
export function PageHeader({
  title,
  description,
  actions,
  badge,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  badge?: ReactNode;
}) {
  return (
    <div className="mb-6 flex items-start justify-between gap-4">
      <div>
        <div className="flex items-center gap-2">
          <h1 className="font-display text-xl text-text-hi">{title}</h1>
          {badge}
        </div>
        {description && (
          <p className="mt-1 text-sm text-text-mid">{description}</p>
        )}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
