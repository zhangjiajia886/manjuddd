import type { ReactNode } from "react";

// 表单字段包装：标签 + 控件 + 错误信息。配合 react-hook-form 使用。
export function FormField({
  label,
  error,
  required,
  hint,
  children,
}: {
  label: string;
  error?: string;
  required?: boolean;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block space-y-1">
      <span className="flex items-center gap-1 text-xs text-text-mid">
        {label}
        {required && <span className="text-rose">*</span>}
      </span>
      {children}
      {hint && !error && <p className="text-[11px] text-text-low">{hint}</p>}
      {error && <p className="text-[11px] text-rose">{error}</p>}
    </label>
  );
}

// 统一文本输入（受 RHF register 驱动）。
export function TextInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
      {...props}
    />
  );
}

export function TextArea(
  props: React.TextareaHTMLAttributes<HTMLTextAreaElement>,
) {
  return (
    <textarea
      className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
      {...props}
    />
  );
}
