import { PlaceholderPage } from "@/admin/components";

export function PropsPage() {
  return (
    <PlaceholderPage
      title="道具管理"
      description="无独立 Prop 聚合，本期从角色服装 + 镜头 costumes 汇总只读"
      plannedFields={[
        "道具库：名称 / 类别 / 关联角色 / 出场镜头",
        "服装 Costume 聚合（挂在 Character / Shot）",
        "道具视觉一致性参考",
      ]}
      backendTodos={[
        "新增 Prop 聚合（领域建模）",
        "GET /props?project_id — 道具列表",
        "POST /props — 创建道具",
        "关联道具到镜头/角色的端点",
      ]}
    />
  );
}
