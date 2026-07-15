import { PlaceholderPage } from "@/admin/components";

export function ScriptsPage() {
  return (
    <PlaceholderPage
      title="剧本管理"
      description="EpisodeScript 节拍、台词、锁定 —— 领域模型已完备，暂无 HTTP 端点"
      plannedFields={[
        "列表：集数 / 状态 / 节拍数 / 题材",
        "详情：创意意图 CreativeIntent / 戏剧结构 DramaticStructure",
        "节拍 Beat 与台词 DialogueLine 编辑",
        "情绪曲线可视化",
        "锁定剧本（进入下游分镜）",
      ]}
      backendTodos={[
        "GET /episode-scripts?project_id — 剧本列表",
        "GET /episode-scripts/{id} — 剧本详情",
        "POST /episode-scripts — 创建剧本",
        "PATCH /episode-scripts/{id}/beats — 编辑节拍/台词",
        "POST /episode-scripts/{id}/lock — 锁定",
      ]}
    />
  );
}
