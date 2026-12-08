"use client";

import {
  ArrowRight,
  BookOpen,
  FileText,
  HelpCircle,
  Layers,
  Zap,
} from "lucide-react";
import { Card, DocRow } from "@/components/UiPrimitives";
import type {
  IndexedDocument,
  NavPage,
  PyqFile,
  PyqQuestion,
} from "@/types/studybuddy";

interface DashboardViewProps {
  indexedDocs: IndexedDocument[];
  pyqFiles: PyqFile[];
  pyqQuestions: PyqQuestion[];
  onNavigate: (page: NavPage) => void;
}

const STAT_THEMES = {
  blue: "border-blue-100 bg-gradient-to-br from-white via-[#F0F7FF] to-[#DBEAFE] text-blue-600",
  mint: "border-emerald-100 bg-gradient-to-br from-white via-[#ECFDF5] to-[#D1FAE5] text-emerald-600",
  peach:
    "border-amber-100 bg-gradient-to-br from-white via-[#FFF7ED] to-[#FFEDD5] text-amber-600",
  lavender:
    "border-violet-100 bg-gradient-to-br from-white via-[#F5F3FF] to-[#EDE9FE] text-violet-600",
};

const QUICK_LINKS: Array<{ label: string; page: NavPage }> = [
  { label: "AI Chat", page: "AI Chat" },
  { label: "Quiz", page: "Quiz" },
  { label: "Summarize", page: "Summarize" },
  { label: "PYQ Analyzer", page: "PYQ Analyzer" },
  { label: "Similar Qs", page: "Similar Questions" },
  { label: "Practice", page: "Chapter-wise Practice" },
];

export function DashboardView({
  indexedDocs,
  pyqFiles,
  pyqQuestions,
  onNavigate,
}: DashboardViewProps) {
  const totalPages = indexedDocs.reduce(
    (sum, doc) => sum + Number(doc.page_count || 0),
    0
  );
  const totalChunks = indexedDocs.reduce(
    (sum, doc) => sum + Number(doc.chunk_count || 0),
    0
  );

  const stats = [
    {
      label: "Notes Uploaded",
      value: indexedDocs.length,
      subtitle: `${totalPages} indexed page(s)`,
      theme: STAT_THEMES.blue,
      iconBg: "bg-blue-100 text-blue-600",
      icon: FileText,
    },
    {
      label: "Indexed Chunks",
      value: totalChunks,
      subtitle: "Searchable note chunks",
      theme: STAT_THEMES.mint,
      iconBg: "bg-emerald-100 text-emerald-600",
      icon: Layers,
    },
    {
      label: "PYQ Papers",
      value: pyqFiles.length,
      subtitle: "Stored exam papers",
      theme: STAT_THEMES.peach,
      iconBg: "bg-amber-100 text-amber-600",
      icon: BookOpen,
    },
    {
      label: "Extracted PYQs",
      value: pyqQuestions.length,
      subtitle: "Indexed exam questions",
      theme: STAT_THEMES.lavender,
      iconBg: "bg-violet-100 text-violet-600",
      icon: HelpCircle,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Hero section */}
      <div className="flex flex-col justify-between gap-6 rounded-2xl border border-[#EAEFF8] bg-white/85 px-6 py-6 shadow-[0_10px_28px_rgba(79,70,229,0.05)] md:flex-row md:items-center">
        <div>
          <div className="text-sm font-semibold text-indigo-600">
            Welcome to
          </div>
          <h1 className="mt-0.5 text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl">
            Study <span className="text-[#6C47FF]">Buddy</span>
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            Your Notes. Your Questions. Your AI Study Partner.
          </p>
        </div>

        <div className="flex items-center gap-6">
          <svg
            width="130"
            height="98"
            viewBox="0 0 180 130"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden="true"
            className="hidden sm:block"
          >
            <ellipse
              cx="92"
              cy="108"
              rx="64"
              ry="14"
              fill="#DBEAFE"
              opacity="0.75"
            />
            <path d="M26 86L92 108L152 84L86 64L26 86Z" fill="#93C5FD" />
            <path d="M26 86V98L92 120V108L26 86Z" fill="#3B82F6" />
            <path d="M92 108V120L152 96V84L92 108Z" fill="#E0F2FE" />
            <path d="M36 65L94 84L146 63L88 45L36 65Z" fill="#818CF8" />
            <path d="M36 65V76L94 95V84L36 65Z" fill="#4F46E5" />
            <path d="M94 84V95L146 74V63L94 84Z" fill="#EEF2FF" />
            <path d="M92 10L148 29L92 48L36 29L92 10Z" fill="#1E293B" />
            <path
              d="M62 38V50C62 55 75.5 60 92 60C108.5 60 122 55 122 50V38L92 48L62 38Z"
              fill="#334155"
            />
            <path
              d="M138 32V52"
              stroke="#6C47FF"
              strokeWidth="3"
              strokeLinecap="round"
            />
            <circle cx="138" cy="54" r="3.5" fill="#6C47FF" />
          </svg>

          <button
            type="button"
            onClick={() => onNavigate("Notes")}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-5 py-3 text-sm font-semibold text-white shadow-[0_8px_20px_rgba(99,71,245,0.28)] transition hover:opacity-95"
          >
            <span>+ Add Note</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map(({ label, value, subtitle, theme, iconBg, icon: Icon }) => (
          <div
            key={label}
            className={`rounded-2xl border p-5 shadow-xs ${theme}`}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {label}
                </div>
                <div className="mt-2 text-3xl font-extrabold text-slate-900">
                  {value}
                </div>
                <div className="mt-1 text-xs text-slate-600">{subtitle}</div>
              </div>
              <div
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconBg}`}
              >
                <Icon className="h-5 w-5" />
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Bottom 2-column grid */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-violet-100 text-[#6C47FF]">
                <FileText className="h-4 w-4" />
              </div>
              <h2 className="text-base font-bold text-slate-900">
                Indexed Notes
              </h2>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("Notes")}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
            >
              View All
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {indexedDocs.length === 0 ? (
            <div className="space-y-3 py-2">
              <p className="text-sm text-slate-500">
                No study PDFs indexed yet.
              </p>
              <button
                type="button"
                onClick={() => onNavigate("Notes")}
                className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-800 transition hover:bg-slate-100"
              >
                Upload First Note
              </button>
            </div>
          ) : (
            <div className="space-y-2.5">
              {indexedDocs.map((doc) => (
                <DocRow
                  key={doc.document_hash || doc.source}
                  title={doc.source}
                  meta={`${doc.page_count} page(s) · ${doc.chunk_count} chunks`}
                />
              ))}
            </div>
          )}
        </Card>

        <Card className="lg:col-span-7">
          <div className="mb-2 flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-100 text-amber-500">
              <Zap className="h-4 w-4" />
            </div>
            <h2 className="text-base font-bold text-slate-900">
              Quick Access
            </h2>
          </div>
          <p className="mb-4 text-xs text-slate-500">
            Open any study tool · {pyqQuestions.length} PYQ(s) across{" "}
            {pyqFiles.length} paper(s)
          </p>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            {QUICK_LINKS.map((item) => (
              <button
                key={item.page}
                type="button"
                onClick={() => onNavigate(item.page)}
                className="flex items-center justify-between rounded-xl border border-slate-200/90 bg-slate-50/70 px-4 py-3 text-left text-sm font-semibold text-slate-800 transition hover:border-indigo-200 hover:bg-indigo-50/60 hover:text-indigo-700"
              >
                <span>{item.label}</span>
                <span className="text-slate-400">&rsaquo;</span>
              </button>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
