import type { LucideIcon } from "lucide-react";
import {
  LayoutDashboard,
  BookText,
  FolderKanban,
  ScrollText,
  Users,
  Camera,
  Clapperboard,
  Image,
  Film,
  AudioLines,
  Shirt,
  Workflow,
  Combine,
  BadgeCheck,
  Send,
  Radio,
  FlaskConical,
  Link2,
  ScatterChart,
  BarChart3,
  ShieldCheck,
  SlidersHorizontal,
  AlertTriangle,
  GitPullRequestArrow,
  UserCog,
  ScrollText as AuditIcon,
  Settings2,
  Activity,
} from "lucide-react";
import type { Permission } from "@/api/access";

// 能力状态：ready 可完整落地 · readonly 只读/部分 · placeholder 后端缺口占位
export type MenuStatus = "ready" | "readonly" | "placeholder";

export interface MenuItem {
  key: string;
  label: string;
  path: string; // 相对 /admin 的子路径
  icon: LucideIcon;
  perm?: Permission; // 访问所需权限（缺省=登录即可见）
  status: MenuStatus;
  hint?: string; // 状态说明（占位/只读原因）
}

export interface MenuGroup {
  key: string;
  label: string;
  icon: LucideIcon;
  items: MenuItem[];
}

// 单一数据源：侧边栏与路由表共用。对应 admin实施计划.md §A.3 菜单树 / §4 逐节点。
export const MENU: MenuGroup[] = [
  {
    key: "overview",
    label: "概览",
    icon: LayoutDashboard,
    items: [
      {
        key: "dashboard",
        label: "概览 Dashboard",
        path: "dashboard",
        icon: LayoutDashboard,
        status: "ready",
      },
    ],
  },
  {
    key: "content",
    label: "内容管理",
    icon: FolderKanban,
    items: [
      { key: "novels", label: "小说管理", path: "novels", icon: BookText, perm: "read_knowledge", status: "ready" },
      { key: "projects", label: "项目管理", path: "projects", icon: FolderKanban, status: "ready" },
      { key: "scripts", label: "剧本管理", path: "scripts", icon: ScrollText, status: "placeholder", hint: "无 EpisodeScript API，占位" },
      { key: "characters", label: "角色管理", path: "characters", icon: Users, status: "readonly", hint: "跨项目只读列表" },
      { key: "scenes", label: "场景管理", path: "scenes", icon: Camera, status: "readonly", hint: "分镜派生只读" },
      { key: "shots", label: "镜头管理", path: "shots", icon: Clapperboard, status: "readonly", hint: "只读 + 单镜重跑" },
      { key: "props", label: "道具管理", path: "props", icon: Shirt, status: "placeholder", hint: "无 Prop 聚合，占位" },
    ],
  },
  {
    key: "assets",
    label: "资源库",
    icon: Image,
    items: [
      { key: "images", label: "图片管理", path: "images", icon: Image, status: "ready" },
      { key: "videos", label: "视频管理", path: "videos", icon: Film, status: "ready" },
      { key: "audio", label: "TTS/音频管理", path: "audio", icon: AudioLines, status: "readonly", hint: "声纹依赖角色 API" },
    ],
  },
  {
    key: "production",
    label: "生产运行",
    icon: Workflow,
    items: [
      { key: "runs", label: "工作流运行", path: "runs", icon: Workflow, perm: "run_workflow", status: "ready" },
      { key: "compose", label: "合成中心", path: "compose", icon: Combine, status: "ready" },
      { key: "final-review", label: "成片终审", path: "final-review", icon: BadgeCheck, perm: "approve", status: "ready" },
      { key: "publish", label: "发布分发", path: "publish", icon: Send, perm: "publish", status: "ready" },
      { key: "events", label: "事件流", path: "events", icon: Radio, status: "ready" },
    ],
  },
  {
    key: "models",
    label: "模型中心",
    icon: FlaskConical,
    items: [
      { key: "model-tests", label: "模型测试", path: "model-tests", icon: FlaskConical, status: "ready" },
      { key: "model-bindings", label: "调用点与绑定", path: "model-bindings", icon: Link2, status: "ready" },
      { key: "model-trials", label: "批量评测与选优", path: "model-trials", icon: ScatterChart, status: "ready" },
      { key: "model-governance", label: "治理统计与 AB", path: "model-governance", icon: BarChart3, status: "ready" },
    ],
  },
  {
    key: "quality",
    label: "质量治理",
    icon: ShieldCheck,
    items: [
      { key: "quality-reviews", label: "质量审查", path: "quality-reviews", icon: ShieldCheck, status: "ready" },
      { key: "quality-gate", label: "质量门禁配置", path: "quality-gate", icon: SlidersHorizontal, status: "placeholder", hint: "阈值持久化待后端" },
      { key: "failure-cases", label: "失败案例库", path: "failure-cases", icon: AlertTriangle, status: "ready" },
      { key: "change-sets", label: "变更审批", path: "change-sets", icon: GitPullRequestArrow, perm: "approve", status: "ready" },
    ],
  },
  {
    key: "system",
    label: "系统管理",
    icon: Settings2,
    items: [
      { key: "users", label: "用户与权限", path: "users", icon: UserCog, perm: "manage_users", status: "readonly", hint: "建用户+展示；改角色待后端" },
      { key: "audit", label: "审计日志", path: "audit", icon: AuditIcon, status: "ready" },
      { key: "config", label: "配置中心", path: "config", icon: Settings2, status: "readonly", hint: "只读脱敏" },
      { key: "health", label: "系统状态", path: "health", icon: Activity, status: "ready" },
    ],
  },
];

// 扁平化所有菜单项，供路由表生成使用。
export const MENU_ITEMS: MenuItem[] = MENU.flatMap((g) => g.items);
