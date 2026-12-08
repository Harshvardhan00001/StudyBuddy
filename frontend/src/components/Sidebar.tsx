"use client";

import Image from "next/image";
import {
  BarChart3,
  BookOpen,
  FileSearch,
  FileSpreadsheet,
  FileText,
  HelpCircle,
  LayoutDashboard,
  Menu,
  MessageSquare,
  X,
} from "lucide-react";
import type { ComponentType } from "react";
import { Badge } from "@/components/UiPrimitives";
import type { IndexedDocument, NavPage } from "@/types/studybuddy";

const NAV_ITEMS: Array<{
  label: NavPage;
  icon: ComponentType<{ className?: string }>;
}> = [
  { label: "Dashboard", icon: LayoutDashboard },
  { label: "Notes", icon: FileText },
  { label: "AI Chat", icon: MessageSquare },
  { label: "Quiz", icon: HelpCircle },
  { label: "Summarize", icon: FileSpreadsheet },
  { label: "PYQ Analyzer", icon: BarChart3 },
  { label: "Similar Questions", icon: FileSearch },
  { label: "Chapter-wise Practice", icon: BookOpen },
];

interface SidebarProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  indexedDocs: IndexedDocument[];
  selectedScope: string;
  onScopeChange: (scope: string) => void;
  apiKeyConfigured: boolean;
  mobileOpen: boolean;
  onMobileToggle: (open: boolean) => void;
}

export function Sidebar({
  activePage,
  onNavigate,
  indexedDocs,
  selectedScope,
  onScopeChange,
  apiKeyConfigured,
  mobileOpen,
  onMobileToggle,
}: SidebarProps) {
  const scopeOptions = [
    "All uploaded PDFs",
    ...indexedDocs.map((doc) => doc.source),
  ];

  const handleSelectPage = (page: NavPage) => {
    onNavigate(page);
    onMobileToggle(false);
  };

  return (
    <>
      {/* Mobile top bar */}
      <div className="sticky top-0 z-30 flex items-center justify-between border-b border-[#EAEFF8] bg-white/95 px-4 py-3 backdrop-blur lg:hidden">
        <div className="flex items-center gap-2.5">
          <Image
            src="/logo.jpg"
            alt="Study Buddy"
            width={140}
            height={40}
            priority
            className="h-8 w-auto rounded-lg object-contain"
          />
        </div>
        <button
          type="button"
          onClick={() => onMobileToggle(!mobileOpen)}
          aria-label="Toggle navigation"
          className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
        >
          {mobileOpen ? (
            <X className="h-5 w-5" />
          ) : (
            <Menu className="h-5 w-5" />
          )}
        </button>
      </div>

      {/* Mobile backdrop */}
      {mobileOpen ? (
        <div
          className="fixed inset-0 z-30 bg-slate-900/30 backdrop-blur-xs lg:hidden"
          onClick={() => onMobileToggle(false)}
        />
      ) : null}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-68 flex-col border-r border-[#EAEFF8] bg-white px-4 py-4 shadow-[4px_0_24px_rgba(99,102,241,0.04)] transition-transform duration-200 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="mb-3 border-b border-slate-100 pb-3">
          <button
            type="button"
            onClick={() => handleSelectPage("Dashboard")}
            className="flex w-full items-center justify-start text-left"
          >
            <Image
              src="/logo.jpg"
              alt="Study Buddy"
              width={180}
              height={56}
              priority
              className="max-h-14 w-auto rounded-lg object-contain"
            />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto pr-0.5">
          {NAV_ITEMS.map(({ label, icon: Icon }) => {
            const isActive = activePage === label;
            return (
              <button
                key={label}
                type="button"
                onClick={() => handleSelectPage(label)}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3.5 py-2.5 text-left text-sm transition-all ${
                  isActive
                    ? "bg-gradient-to-br from-[#8B73FF] to-[#6347F5] font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.28)]"
                    : "font-medium text-slate-600 hover:bg-[#F4F3FF] hover:text-[#5B43F6]"
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive ? "text-white" : "text-slate-500"
                  }`}
                />
                <span className="truncate">{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="mt-3 space-y-3 border-t border-slate-100 pt-3">
          {indexedDocs.length > 0 ? (
            <div>
              <label
                htmlFor="scope-select"
                className="mb-1.5 block text-xs font-semibold text-slate-600"
              >
                Search &amp; Quiz Scope
              </label>
              <select
                id="scope-select"
                value={
                  scopeOptions.includes(selectedScope)
                    ? selectedScope
                    : "All uploaded PDFs"
                }
                onChange={(e) => onScopeChange(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 outline-none transition focus:border-violet-500 focus:bg-white"
              >
                {scopeOptions.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3 py-2.5 text-xs text-slate-600">
            <div className="mb-1.5">
              {apiKeyConfigured ? (
                <Badge variant="mint">API Connected</Badge>
              ) : (
                <Badge variant="amber">API Key Missing</Badge>
              )}
            </div>
            <div>{indexedDocs.length} PDF note(s) indexed</div>
          </div>
        </div>
      </aside>
    </>
  );
}
