import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

// 工作流/阶段状态 → 设计令牌色，统一映射
export function statusColor(status: string): string {
  const s = status.toLowerCase();
  if (s.includes("complete") || s.includes("succeed") || s.includes("approved")) {
    return "text-jade";
  }
  if (s.includes("fail") || s.includes("reject") || s.includes("cancel")) {
    return "text-rose";
  }
  if (s.includes("wait") || s.includes("approval") || s.includes("pause")) {
    return "text-gold";
  }
  if (s.includes("run")) return "text-cyan";
  return "text-text-mid";
}
