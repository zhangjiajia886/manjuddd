import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronDown, LogOut, UserCircle2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useCurrentUser } from "@/admin/auth";
import { ROLE_LABELS } from "@/admin/auth";

// 顶栏：当前操作者身份展示 + 切换/登出。全局搜索占位（后端无统一搜索端点）。
export function Topbar() {
  const { currentUser, setCurrentUser } = useCurrentUser();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b border-border bg-surface/50 px-6">
      <div className="flex-1">
        <input
          disabled
          placeholder="全局搜索（待后端统一检索端点）"
          className="w-72 rounded-lg border border-border bg-base/60 px-3 py-1.5 text-sm text-text-low outline-none disabled:cursor-not-allowed"
        />
      </div>

      <div className="relative">
        {currentUser ? (
          <button
            onClick={() => setOpen((v) => !v)}
            className="flex items-center gap-2 rounded-lg border border-border px-3 py-1.5 text-sm text-text-hi hover:border-cyan/50"
          >
            <UserCircle2 size={16} className="text-cyan" />
            <span>{currentUser.name}</span>
            <span className="text-xs text-text-low">
              {currentUser.roles.map((r) => ROLE_LABELS[r] ?? r).join("·")}
            </span>
            <ChevronDown size={14} className="text-text-low" />
          </button>
        ) : (
          <button
            onClick={() => navigate("/admin/login")}
            className="rounded-lg border border-cyan/50 px-3 py-1.5 text-sm text-cyan"
          >
            设置当前用户
          </button>
        )}

        {open && currentUser && (
          <div className="absolute right-0 top-11 z-50 w-52 rounded-lg border border-border bg-surface p-1 shadow-glow">
            <button
              onClick={() => {
                setOpen(false);
                navigate("/admin/login");
              }}
              className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm text-text-mid hover:bg-base/60 hover:text-text-hi"
            >
              <UserCircle2 size={15} /> 切换用户
            </button>
            <button
              onClick={() => {
                setOpen(false);
                setCurrentUser(null);
                navigate("/admin/login");
              }}
              className={cn(
                "flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm text-rose hover:bg-rose/10",
              )}
            >
              <LogOut size={15} /> 登出
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
