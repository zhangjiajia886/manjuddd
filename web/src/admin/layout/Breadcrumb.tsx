import { Link, useLocation } from "react-router-dom";
import { ChevronRight, Home } from "lucide-react";
import { MENU } from "./menu";

// 面包屑：依据当前 /admin 子路径，在菜单树中定位「组 › 项」。
export function Breadcrumb() {
  const loc = useLocation();
  const sub = loc.pathname.replace(/^\/admin\/?/, "").split("/")[0] ?? "";

  let groupLabel: string | null = null;
  let itemLabel: string | null = null;
  for (const group of MENU) {
    const item = group.items.find((it) => it.path === sub);
    if (item) {
      groupLabel = group.label;
      itemLabel = item.label;
      break;
    }
  }

  return (
    <nav className="flex items-center gap-1.5 text-xs text-text-low">
      <Link to="/admin/dashboard" className="flex items-center gap-1 hover:text-text-mid">
        <Home size={13} /> 后台
      </Link>
      {groupLabel && (
        <>
          <ChevronRight size={13} />
          <span>{groupLabel}</span>
        </>
      )}
      {itemLabel && (
        <>
          <ChevronRight size={13} />
          <span className="text-text-mid">{itemLabel}</span>
        </>
      )}
    </nav>
  );
}
