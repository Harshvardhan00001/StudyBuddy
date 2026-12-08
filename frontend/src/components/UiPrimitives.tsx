"use client";

import { AlertCircle, CheckCircle2, FileText, Info } from "lucide-react";
import type { ReactNode } from "react";

export type BadgeVariant =
  | "violet"
  | "indigo"
  | "mint"
  | "amber"
  | "rose"
  | "slate";

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  violet: "bg-violet-100 text-violet-800",
  indigo: "bg-indigo-50 text-indigo-700",
  mint: "bg-emerald-100 text-emerald-800",
  amber: "bg-amber-100 text-amber-800",
  rose: "bg-rose-100 text-rose-800",
  slate: "bg-slate-100 text-slate-600",
};

export function Badge({
  children,
  variant = "violet",
}: {
  children: ReactNode;
  variant?: BadgeVariant;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${BADGE_CLASSES[variant]}`}
    >
      {children}
    </span>
  );
}

export function difficultyVariant(difficulty: string): BadgeVariant {
  const key = difficulty.trim().toLowerCase();
  if (key === "easy") return "mint";
  if (key === "medium") return "amber";
  if (key === "hard") return "rose";
  return "slate";
}

export function NoticeBanner({
  level,
  message,
}: {
  level: "success" | "info" | "error" | "warning";
  message: string;
}) {
  const styles = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    info: "border-indigo-200 bg-indigo-50/90 text-indigo-900",
    warning: "border-amber-200 bg-amber-50 text-amber-900",
    error: "border-rose-200 bg-rose-50 text-rose-900",
  }[level];

  const Icon =
    level === "success"
      ? CheckCircle2
      : level === "info"
        ? Info
        : AlertCircle;

  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-sm ${styles}`}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 sm:text-[1.75rem]">
          {title}
        </h1>
        <p className="mt-0.5 text-sm text-slate-600">{subtitle}</p>
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

export function DocRow({ title, meta }: { title: string; meta: string }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-slate-200/80 bg-slate-50/80 px-3.5 py-2.5 transition-colors hover:border-indigo-200 hover:bg-indigo-50/40">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-violet-100 text-violet-600">
        <FileText className="h-4 w-4" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-semibold text-slate-900">
          {title}
        </div>
        <div className="text-xs text-slate-500">{meta}</div>
      </div>
    </div>
  );
}

export function Card({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-2xl border border-[#EAEFF8] bg-white p-5 shadow-[0_10px_28px_rgba(79,70,229,0.05)] ${className}`}
    >
      {children}
    </div>
  );
}
