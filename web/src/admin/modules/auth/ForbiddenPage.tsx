import { Link } from "react-router-dom";
import { ShieldAlert } from "lucide-react";

export function ForbiddenPage() {
  return (
    <div className="flex flex-col items-center justify-center gap-4 py-24 text-center">
      <ShieldAlert className="text-rose" size={40} />
      <div>
        <h1 className="font-display text-xl text-text-hi">403 · 无访问权限</h1>
        <p className="mt-1 text-sm text-text-mid">
          当前操作者角色不具备访问该页面所需的权限
        </p>
      </div>
      <Link
        to="/admin/dashboard"
        className="rounded-lg border border-border px-4 py-2 text-sm text-text-mid hover:text-text-hi"
      >
        返回概览
      </Link>
    </div>
  );
}
