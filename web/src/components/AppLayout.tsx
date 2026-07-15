import { Link, Outlet, useLocation } from "react-router-dom";
import { Clapperboard } from "lucide-react";

// 整体外壳：顶部片场标题栏 + 内容区。暗色幕布、鎏金标识。
export function AppLayout() {
  const loc = useLocation();
  return (
    <div className="min-h-full bg-base text-text-hi font-body">
      <header className="sticky top-0 z-40 border-b border-border bg-surface/70 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-6 py-4">
          <Clapperboard className="text-gold" size={22} />
          <Link to="/projects" className="font-display text-lg tracking-wide">
            漫剧片场 <span className="text-text-low">· Manju Studio</span>
          </Link>
          <nav className="ml-auto flex gap-4 text-sm text-text-mid">
            <Link
              to="/novels"
              className={loc.pathname.startsWith("/novels") ? "text-cyan" : ""}
            >
              小说库
            </Link>
            <Link
              to="/model-tests"
              className={loc.pathname.startsWith("/model-tests") ? "text-cyan" : ""}
            >
              模型测试
            </Link>
            <Link
              to="/projects"
              className={loc.pathname.startsWith("/projects") ? "text-cyan" : ""}
            >
              项目
            </Link>
            <Link
              to="/admin"
              className="text-gold hover:text-gold/80"
            >
              后台管理
            </Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
