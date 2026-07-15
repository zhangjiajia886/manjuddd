import { PlaceholderPage } from "@/admin/components";

export function QualityGatePage() {
  return (
    <PlaceholderPage
      title="质量门禁配置"
      description="11 维质量阈值配置与门禁判定 —— 门禁逻辑在领域层，暂无阈值持久化端点"
      plannedFields={[
        "为 11 维 QualityMetric 配置阈值",
        "基于 evaluate_gate 展示通过 / 未过 / 缺失维度",
        "批量复检已有制品",
        "门禁未过自动进失败案例库（后端已闭环）",
      ]}
      backendTodos={[
        "GET /quality-gate/thresholds — 读取阈值配置",
        "PUT /quality-gate/thresholds — 保存阈值配置",
        "POST /quality-gate/batch-evaluate — 批量复检",
      ]}
    />
  );
}
