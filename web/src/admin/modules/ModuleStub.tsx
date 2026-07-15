import { Card } from "@/components/ui";
import { PageHeader } from "@/admin/components";
import { Hammer } from "lucide-react";

// 已确认可落地、但将在后续里程碑填充详细实现的模块占位。
// 与「后端缺口占位」区分：这里后端 API 齐全，仅前端页面待实现。
export function ModuleStub({
  title,
  description,
  milestone,
  apis,
}: {
  title: string;
  description?: string;
  milestone: string;
  apis: string[];
}) {
  return (
    <div>
      <PageHeader
        title={title}
        description={description}
        badge={
          <span className="rounded-full border border-jade/40 bg-jade/10 px-2 py-0.5 text-[11px] text-jade">
            {milestone} · 待实现
          </span>
        }
      />
      <Card>
        <div className="mb-3 flex items-center gap-2 text-sm text-text-hi">
          <Hammer size={16} className="text-gold" />
          该模块后端 API 已齐全，前端页面将在 {milestone} 实现
        </div>
        <div className="text-xs text-text-mid">将对接的后端端点：</div>
        <ul className="mt-2 space-y-1.5 text-sm text-text-mid">
          {apis.map((a) => (
            <li key={a} className="flex items-start gap-2">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-cyan" />
              <code className="text-text-hi">{a}</code>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
