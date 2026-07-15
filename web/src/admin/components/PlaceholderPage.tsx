import type { ReactNode } from "react";
import { Construction, ServerCog } from "lucide-react";
import { Card } from "@/components/ui";
import { PageHeader } from "./PageHeader";

// 后端缺口占位页：统一展示「计划中的能力 + 待后端补齐的 API 建议」。
// 不伪造数据、不做假 CRUD——如实告知当前后端未提供对应端点。
export function PlaceholderPage({
  title,
  description,
  plannedFields,
  backendTodos,
  readonlyPreview,
}: {
  title: string;
  description?: string;
  plannedFields?: string[];
  backendTodos: string[];
  readonlyPreview?: ReactNode;
}) {
  return (
    <div>
      <PageHeader
        title={title}
        description={description}
        badge={
          <span className="rounded-full border border-rose/40 bg-rose/10 px-2 py-0.5 text-[11px] text-rose">
            后端缺口·占位
          </span>
        }
      />

      {readonlyPreview}

      <div className="grid gap-4 md:grid-cols-2">
        {plannedFields && plannedFields.length > 0 && (
          <Card>
            <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
              <Construction size={16} className="text-amber" />
              计划中的字段与能力
            </div>
            <ul className="space-y-1.5 text-sm text-text-mid">
              {plannedFields.map((f) => (
                <li key={f} className="flex items-start gap-2">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-text-low" />
                  {f}
                </li>
              ))}
            </ul>
          </Card>
        )}

        <Card>
          <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
            <ServerCog size={16} className="text-cyan" />
            待后端补齐的 API
          </div>
          <ul className="space-y-1.5 text-sm text-text-mid">
            {backendTodos.map((t) => (
              <li key={t} className="flex items-start gap-2">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-cyan" />
                {t}
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
