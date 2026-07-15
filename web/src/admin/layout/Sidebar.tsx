import { NavLink, useLocation } from "react-router-dom";
import { Clapperboard } from "lucide-react";
import { cn } from "@/lib/utils";
import { useCurrentUser } from "@/admin/auth";
import { MENU, type MenuItem } from "./menu";

// 状态角标：占位/只读在菜单项右侧小圆点提示。
function StatusDot({ status }: { status: MenuItem["status"] }) {
  if (status === "ready") return null;
  const color = status === "placeholder" ? "bg-rose" : "bg-amber";
  const title = status === "placeholder" ? "后端缺口·占位" : "只读/部分";
  return (
    <span
      title={title}
      className={cn("ml-auto h-1.5 w-1.5 rounded-full", color)}
    />
  );
}

export function Sidebar() {
  const { hasPermission } = useCurrentUser();
  const loc = useLocation();

  return (
    <aside className="flex h-full w-60 shrink-0 flex-col border-r border-border bg-surface/50">
      <div className="flex items-center gap-2 border-b border-border px-5 py-4">
        <Clapperboard className="text-gold" size={20} />
        <div className="font-display text-sm leading-tight">
          漫剧后台
          <span className="block text-[10px] text-text-low">
            Manju Admin
          </span>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-2 py-3">
        {MENU.map((group) => {
          // 组内按权限过滤后为空则整组隐藏。
          const visible = group.items.filter(
            (it) => !it.perm || hasPermission(it.perm),
          );
          if (visible.length === 0) return null;
          return (
            <div key={group.key} className="mb-4">
              <div className="px-3 pb-1 text-[10px] font-medium uppercase tracking-wider text-text-low">
                {group.label}
              </div>
              {visible.map((item) => {
                const to = `/admin/${item.path}`;
                const active = loc.pathname.startsWith(to);
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.key}
                    to={to}
                    className={cn(
                      "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition",
                      active
                        ? "bg-cyan/10 text-cyan"
                        : "text-text-mid hover:bg-base/60 hover:text-text-hi",
                    )}
                  >
                    <Icon size={16} />
                    <span className="truncate">{item.label}</span>
                    <StatusDot status={item.status} />
                  </NavLink>
                );
              })}
            </div>
          );
        })}
      </nav>
    </aside>
  );
}
