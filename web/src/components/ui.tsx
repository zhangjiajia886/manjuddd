import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn, statusColor } from "@/lib/utils";

export function Button({
  className,
  variant = "primary",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "danger";
}) {
  const base =
    "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition disabled:opacity-40 disabled:cursor-not-allowed";
  const variants = {
    primary: "bg-gold/90 text-base hover:bg-gold shadow-glow-gold",
    ghost: "border border-border text-text-mid hover:text-text-hi hover:border-cyan/50",
    danger: "border border-rose/40 text-rose hover:bg-rose/10",
  };
  return <button className={cn(base, variants[variant], className)} {...props} />;
}

export function Card({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-surface/60 p-5 backdrop-blur",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function StatusPill({ status }: { status: string }) {
  return (
    <span
      className={cn(
        "rounded-full border border-border px-2.5 py-0.5 text-xs font-medium",
        statusColor(status),
      )}
    >
      {status}
    </span>
  );
}

export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-xs text-text-mid">{label}</span>
      {children}
    </label>
  );
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
      {...props}
    />
  );
}

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof Error ? error.message : String(error);
  return <p className="text-sm text-rose">{msg}</p>;
}
