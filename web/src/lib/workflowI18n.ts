// 工作流中文映射：阶段名 / 阶段状态 / 工作流状态 / 事件类型，统一在此翻译。
// 与后端 workflow_i18n.py 保持一致，供导演台中文化展示。未知值原样返回。
import type { ProgressEventType } from "@/api/types";

const STAGE_ZH: Record<string, string> = {
  intent: "意图解析",
  structure: "结构规划",
  episode_script: "分集脚本",
  storyboard: "分镜脚本",
};

const STATUS_ZH: Record<string, string> = {
  pending: "待执行",
  running: "执行中",
  waiting_approval: "等待审批",
  succeeded: "已完成",
  failed: "失败",
  skipped: "已跳过",
  created: "已创建",
  paused: "已暂停",
  completed: "已完成",
  cancelled: "已取消",
};

const EVENT_ZH: Record<string, string> = {
  "stage.progress": "阶段进度",
  "stage.node": "执行节点",
  "approval.requested": "请求审批",
  "artifact.generated": "产物已生成",
  "artifact.locked": "产物已锁定",
  "workflow.completed": "工作流完成",
};

// 阶段状态视为「已落定」（用于进度计算）的集合。
const SETTLED_STATUSES = new Set(["succeeded", "failed", "skipped"]);

export function stageZh(stageName: string): string {
  return STAGE_ZH[stageName] ?? stageName;
}

export function statusZh(status: string): string {
  return STATUS_ZH[status.toLowerCase()] ?? status;
}

export function eventTypeZh(type: ProgressEventType | string): string {
  return EVENT_ZH[type] ?? type;
}

export function isSettled(status: string): boolean {
  return SETTLED_STATUSES.has(status.toLowerCase());
}

// 把一条进度事件渲染成一句中文描述。
export function describeEvent(evt: {
  event_type: ProgressEventType | string;
  payload: Record<string, unknown>;
}): string {
  const { event_type, payload } = evt;
  const stage = typeof payload.stage_name === "string" ? stageZh(payload.stage_name) : "";
  switch (event_type) {
    case "stage.node": {
      // 执行器上报的细粒度节点，后端已组好中文 message，直接展示。
      if (typeof payload.message === "string" && payload.message) return payload.message;
      const node = typeof payload.node === "string" ? payload.node : "";
      return stage ? `${stage} · ${node}` : node;
    }
    case "stage.progress": {
      if (payload.decision === "approved") return `${stage} · 审批通过`;
      const status = typeof payload.status === "string" ? statusZh(payload.status) : "";
      return status ? `${stage} · ${status}` : stage;
    }
    case "approval.requested":
      return `${stage} · 请求人工审批`;
    case "workflow.completed":
      return "工作流已全部完成";
    case "artifact.generated":
      return `${stage} · 产物已生成`;
    case "artifact.locked":
      return `${stage} · 产物已锁定`;
    default:
      return JSON.stringify(payload);
  }
}
