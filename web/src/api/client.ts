// API 客户端底座：统一 baseURL、错误归一化、超时与 JSON 处理。
// 默认走 Vite dev proxy 的 /api 前缀，生产可用 VITE_API_BASE 覆盖。

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, signal, timeoutMs = 30_000 } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  // 外部 signal 与超时 signal 联动
  if (signal) signal.addEventListener("abort", () => controller.abort());

  try {
    // FormData（文件上传）不做 JSON 序列化，交由浏览器自动设置 multipart 边界。
    const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
    const res = await fetch(`${BASE}${path}`, {
      method,
      headers: isFormData
        ? undefined
        : body
          ? { "Content-Type": "application/json" }
          : undefined,
      body: isFormData ? (body as FormData) : body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (!res.ok) {
      const detail = await res.json().catch(() => undefined);
      const message =
        (detail && typeof detail === "object" && "detail" in detail
          ? String((detail as { detail: unknown }).detail)
          : undefined) ?? `请求失败 (${res.status})`;
      throw new ApiError(res.status, message, detail);
    }

    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(0, "请求超时或被取消");
    }
    throw new ApiError(0, err instanceof Error ? err.message : "网络错误");
  } finally {
    clearTimeout(timer);
  }
}

// SSE 端点的绝对路径（EventSource 不走 fetch 封装）
export function sseUrl(path: string): string {
  return `${BASE}${path}`;
}

// 媒体内容端点的绝对路径（<audio>/<video>/<track> 的 src 不走 fetch 封装）。
export function mediaUrl(path: string): string {
  return `${BASE}${path}`;
}
