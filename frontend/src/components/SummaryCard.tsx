"use client";

import { useState } from "react";
import { Badge, NoticeBanner, PageHeader } from "@/components/UiPrimitives";
import { summarizePdf } from "@/lib/api";
import type { IndexedDocument } from "@/types/studybuddy";

interface SummaryCardProps {
  indexedDocs: IndexedDocument[];
  summaryBullets: string[];
  summarySource: string;
  onSummaryChange: (source: string, bullets: string[]) => void;
  compact?: boolean;
}

export function SummaryCard({
  indexedDocs,
  summaryBullets,
  summarySource,
  onSummaryChange,
  compact = false,
}: SummaryCardProps) {
  const [chosenPdf, setChosenPdf] = useState(
    indexedDocs[0]?.source || summarySource || ""
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const activePdf = indexedDocs.some((doc) => doc.source === chosenPdf)
    ? chosenPdf
    : indexedDocs[0]?.source || "";

  const handleSummarize = async () => {
    if (!activePdf || loading) return;
    setLoading(true);
    setError(null);
    try {
      const result = await summarizePdf(activePdf);
      onSummaryChange(result.source, result.bullets);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to summarize this PDF."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      {compact ? (
        <h2 className="mb-3 text-lg font-bold text-slate-900">Summarize</h2>
      ) : (
        <PageHeader
          title="Summarize"
          subtitle="Your Notes — Quick Summary of key concepts from any indexed PDF."
        />
      )}

      {indexedDocs.length === 0 ? (
        <NoticeBanner
          level="info"
          message="Upload and process a PDF in Notes first to generate a summary."
        />
      ) : (
        <>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <label
                htmlFor={compact ? "summary-pdf-split" : "summary-pdf-page"}
                className="mb-1.5 block text-xs font-semibold text-slate-600"
              >
                Select a PDF to summarize
              </label>
              <select
                id={compact ? "summary-pdf-split" : "summary-pdf-page"}
                value={activePdf}
                onChange={(e) => setChosenPdf(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-violet-500 focus:bg-white"
              >
                {indexedDocs.map((doc) => (
                  <option key={doc.source} value={doc.source}>
                    {doc.source}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={handleSummarize}
              disabled={loading || !activePdf}
              className="rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-5 py-2.5 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
            >
              {loading ? "Summarizing..." : "Summarize"}
            </button>
          </div>

          {error ? (
            <div className="mt-3">
              <NoticeBanner level="error" message={error} />
            </div>
          ) : null}

          <div className="mt-4 border-t border-slate-100 pt-4">
            {summaryBullets.length > 0 ? (
              <div>
                <div className="mb-2 text-base font-bold text-slate-900">
                  Your Notes — Quick Summary
                </div>
                <div className="mb-3">
                  <Badge variant="indigo">Source: {summarySource}</Badge>
                </div>
                <div className="mb-2 text-sm font-semibold text-slate-800">
                  Key Concepts
                </div>
                <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-700">
                  {summaryBullets.map((bullet, idx) => (
                    <li key={idx}>{bullet}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-sm text-slate-500">
                Select a PDF and click Summarize to view Key Concepts.
              </p>
            )}
          </div>
        </>
      )}
    </div>
  );
}
