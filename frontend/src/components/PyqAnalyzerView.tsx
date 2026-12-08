"use client";

import { ChevronDown, Upload } from "lucide-react";
import { useRef, useState } from "react";
import {
  Card,
  DocRow,
  NoticeBanner,
  PageHeader,
} from "@/components/UiPrimitives";
import { fetchImportantTopics, uploadPyqPdf } from "@/lib/api";
import type {
  PyqFile,
  PyqQuestion,
  PyqUploadResult,
  TopicAnalysis,
  TopicFrequencyRow,
  UploadNotice,
} from "@/types/studybuddy";

interface PyqAnalyzerViewProps {
  apiKeyConfigured: boolean;
  pyqFiles: PyqFile[];
  pyqQuestions: PyqQuestion[];
  topicAnalysis: TopicAnalysis | null;
  onPyqDataChange: (files: PyqFile[], questions: PyqQuestion[]) => void;
  onTopicAnalysisChange: (analysis: TopicAnalysis | null) => void;
}

function TopicTable({ rows }: { rows: TopicFrequencyRow[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
          <tr>
            <th className="px-4 py-2.5">Topic</th>
            <th className="px-4 py-2.5">Frequency</th>
            <th className="px-4 py-2.5">Years</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white">
          {rows.map((row, idx) => (
            <tr key={`${row.Topic}-${idx}`} className="hover:bg-slate-50/70">
              <td className="px-4 py-2.5 font-medium text-slate-900">
                {row.Topic}
              </td>
              <td className="px-4 py-2.5 text-slate-700">{row.Frequency}</td>
              <td className="px-4 py-2.5 text-slate-600">{row.Years}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PyqAnalyzerView({
  apiKeyConfigured,
  pyqFiles,
  pyqQuestions,
  topicAnalysis,
  onPyqDataChange,
  onTopicAnalysisChange,
}: PyqAnalyzerViewProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [notice, setNotice] = useState<UploadNotice | null>(null);
  const [lastUpload, setLastUpload] = useState<PyqUploadResult | null>(null);
  const [topicsError, setTopicsError] = useState<string | null>(null);

  if (!apiKeyConfigured) {
    return (
      <div>
        <PageHeader
          title="PYQ Analyzer"
          subtitle="Discover important topics from previous year papers."
        />
        <Card>
          <NoticeBanner
            level="info"
            message="Add your GOOGLE_API_KEY to .env to upload and analyze PYQ papers."
          />
        </Card>
      </div>
    );
  }

  const handleUpload = async () => {
    if (uploading) return;
    if (!selectedFile) {
      setNotice({
        level: "warning",
        message: "Please upload a PYQ PDF file first.",
      });
      setLastUpload(null);
      return;
    }

    setUploading(true);
    setNotice(null);
    try {
      const response = await uploadPyqPdf(selectedFile);
      const info = response.result;
      setLastUpload(info);
      onPyqDataChange(response.files, response.questions);

      if (info.status === "duplicate") {
        setNotice({
          level: "info",
          message: `${info.filename} (Year ${info.year}) is already stored in pyq_questions — reusing existing records.`,
        });
      } else {
        setNotice({
          level: "success",
          message: `Extracted and saved ${info.question_count} questions from ${info.filename} (Year ${info.year}).`,
        });
      }
      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    } catch (err) {
      setLastUpload(null);
      setNotice({
        level: "error",
        message:
          err instanceof Error ? err.message : "Failed to process PYQ PDF.",
      });
    } finally {
      setUploading(false);
    }
  };

  const handleAnalyzeTopics = async () => {
    if (analyzing) return;
    setAnalyzing(true);
    setTopicsError(null);
    try {
      const result = await fetchImportantTopics();
      onTopicAnalysisChange(result);
    } catch (err) {
      onTopicAnalysisChange(null);
      setTopicsError(
        err instanceof Error ? err.message : "Could not analyze topics."
      );
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="PYQ Analyzer"
        subtitle="Discover important topics from previous year papers."
        action={
          <button
            type="button"
            onClick={handleAnalyzeTopics}
            disabled={analyzing}
            className="rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
          >
            {analyzing ? "Analyzing..." : "Show Important Topics"}
          </button>
        }
      />

      {topicsError ? <NoticeBanner level="info" message={topicsError} /> : null}

      <Card className="space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">File Upload</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Upload a Previous Year Question paper PDF with a 4-digit year in
            the filename (for example: ML_2023.pdf).
          </p>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <label className="flex flex-1 cursor-pointer items-center gap-3 rounded-xl border border-dashed border-indigo-200 bg-slate-50/80 px-4 py-3 text-sm text-slate-700 transition hover:border-violet-400 hover:bg-indigo-50/40">
            <Upload className="h-4 w-4 shrink-0 text-[#6C47FF]" />
            <span className="truncate">
              {selectedFile ? selectedFile.name : "Choose a PYQ PDF"}
            </span>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="hidden"
            />
          </label>
          <button
            type="button"
            onClick={handleUpload}
            disabled={uploading}
            className="shrink-0 rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-5 py-3 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
          >
            {uploading ? "Extracting PYQs..." : "Process PYQ PDF"}
          </button>
        </div>

        {notice ? (
          <NoticeBanner level={notice.level} message={notice.message} />
        ) : null}

        {lastUpload ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 px-4 py-3">
              <div className="text-xs text-slate-500">Uploaded File</div>
              <div className="mt-1 truncate text-sm font-bold text-slate-900">
                {lastUpload.filename}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 px-4 py-3">
              <div className="text-xs text-slate-500">Examination Year</div>
              <div className="mt-1 text-sm font-bold text-slate-900">
                {lastUpload.year}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 px-4 py-3">
              <div className="text-xs text-slate-500">Questions Found</div>
              <div className="mt-1 text-sm font-bold text-slate-900">
                {lastUpload.question_count}
              </div>
            </div>
          </div>
        ) : null}

        {pyqFiles.length > 0 ? (
          <div className="space-y-2 pt-1">
            {pyqFiles.map((item) => (
              <DocRow
                key={item.document_hash || item.source_file}
                title={item.source_file}
                meta={`Year ${item.year} · ${item.question_count} questions extracted`}
              />
            ))}
          </div>
        ) : null}
      </Card>

      {topicAnalysis ? (
        <Card className="space-y-3">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Top 5 Important Topics
            </h2>
            <p className="text-xs text-slate-500">
              Focus on these 5 topics first.
            </p>
          </div>
          <TopicTable rows={topicAnalysis.top_topics} />
          <p className="text-xs text-slate-500">
            Note: Topic frequency is a revision indicator from your uploaded
            PYQs, not a guarantee of future examination questions.
          </p>
          <details className="rounded-xl border border-slate-200 bg-slate-50/60 p-3">
            <summary className="flex cursor-pointer items-center justify-between text-sm font-semibold text-slate-800">
              <span>All Extracted Topics</span>
              <ChevronDown className="h-4 w-4 text-slate-500" />
            </summary>
            <div className="mt-3">
              <TopicTable rows={topicAnalysis.all_topics} />
            </div>
          </details>
        </Card>
      ) : null}

      <Card className="space-y-3">
        <h2 className="text-base font-bold text-slate-900">Analytics</h2>
        {pyqQuestions.length === 0 ? (
          <p className="text-sm text-slate-500">
            No PYQ questions extracted yet.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-4 py-2.5">Question</th>
                  <th className="px-4 py-2.5">Year</th>
                  <th className="px-4 py-2.5">Chapter</th>
                  <th className="px-4 py-2.5">Topic</th>
                  <th className="px-4 py-2.5">Marks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {pyqQuestions.map((q, idx) => (
                  <tr key={idx} className="hover:bg-slate-50/70">
                    <td className="max-w-md px-4 py-2.5 text-slate-900">
                      {q.question}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">{q.year}</td>
                    <td className="px-4 py-2.5 text-slate-700">{q.chapter}</td>
                    <td className="px-4 py-2.5 text-slate-700">{q.topic}</td>
                    <td className="px-4 py-2.5 text-slate-700">{q.marks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
