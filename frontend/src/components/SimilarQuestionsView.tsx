"use client";

import { Lightbulb } from "lucide-react";
import { useState } from "react";
import {
  Badge,
  Card,
  NoticeBanner,
  PageHeader,
} from "@/components/UiPrimitives";
import { fetchQuestionHint, fetchSimilarQuestions } from "@/lib/api";
import type { PyqQuestion, SimilarQuestion } from "@/types/studybuddy";

interface SimilarQuestionsViewProps {
  apiKeyConfigured: boolean;
  pyqQuestions: PyqQuestion[];
  similarQuestions: SimilarQuestion[];
  hints: Record<number, { level: "info" | "warning"; message: string }>;
  onQuestionsGenerated: (questions: SimilarQuestion[]) => void;
  onHintLoaded: (
    index: number,
    hint: { level: "info" | "warning"; message: string }
  ) => void;
}

export function SimilarQuestionsView({
  apiKeyConfigured,
  pyqQuestions,
  similarQuestions,
  hints,
  onQuestionsGenerated,
  onHintLoaded,
}: SimilarQuestionsViewProps) {
  const [selectedIdx, setSelectedIdx] = useState<string>("");
  const [manualTopic, setManualTopic] = useState("");
  const [loading, setLoading] = useState(false);
  const [hintLoadingIdx, setHintLoadingIdx] = useState<number | null>(null);
  const [warning, setWarning] = useState<string | null>(null);

  if (!apiKeyConfigured) {
    return (
      <div>
        <PageHeader
          title="Similar Questions"
          subtitle="Generate grounded practice variations from a PYQ or manual topic."
        />
        <Card>
          <NoticeBanner
            level="info"
            message="Add your GOOGLE_API_KEY to .env to use Similar Questions."
          />
        </Card>
      </div>
    );
  }

  const handleGenerate = async () => {
    if (loading) return;
    setLoading(true);
    setWarning(null);
    const selectedPyq =
      selectedIdx !== "" ? pyqQuestions[Number(selectedIdx)] || null : null;

    try {
      const res = await fetchSimilarQuestions({
        selected_pyq: selectedPyq,
        manual_topic: manualTopic,
      });
      onQuestionsGenerated(res.questions);
    } catch (err) {
      onQuestionsGenerated([]);
      setWarning(
        err instanceof Error
          ? err.message
          : "Unable to generate similar questions."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleShowHint = async (idx: number, q: SimilarQuestion) => {
    if (hintLoadingIdx !== null) return;
    setHintLoadingIdx(idx);
    try {
      const res = await fetchQuestionHint({
        question_text: q.question,
        topic: q.topic,
      });
      onHintLoaded(idx, { level: "info", message: res.hint });
    } catch (err) {
      onHintLoaded(idx, {
        level: "warning",
        message:
          err instanceof Error
            ? err.message
            : "No hint available from your uploaded notes.",
      });
    } finally {
      setHintLoadingIdx(null);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Similar Questions"
        subtitle="Generate grounded practice variations from a PYQ or manual topic."
      />

      <Card className="space-y-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="similar-pyq-select"
              className="mb-1.5 block text-xs font-semibold text-slate-600"
            >
              Selected PYQ
            </label>
            <select
              id="similar-pyq-select"
              value={selectedIdx}
              onChange={(e) => setSelectedIdx(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-violet-500 focus:bg-white"
            >
              <option value="">-- Enter topic manually --</option>
              {pyqQuestions.map((q, idx) => (
                <option key={idx} value={String(idx)}>
                  {idx + 1}. [{q.year}] {q.question.slice(0, 80)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="similar-manual-topic"
              className="mb-1.5 block text-xs font-semibold text-slate-600"
            >
              Or enter a topic manually
            </label>
            <input
              id="similar-manual-topic"
              type="text"
              value={manualTopic}
              onChange={(e) => setManualTopic(e.target.value)}
              placeholder="e.g., XGBoost"
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none focus:border-violet-500 focus:bg-white"
            />
          </div>
        </div>

        <button
          type="button"
          onClick={handleGenerate}
          disabled={loading}
          className="rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-5 py-2.5 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
        >
          {loading ? "Generating..." : "Give Similar Questions"}
        </button>

        {warning ? <NoticeBanner level="warning" message={warning} /> : null}
      </Card>

      {similarQuestions.map((simQ, idx) => (
        <Card key={idx} className="space-y-3">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div className="space-y-2">
              <div className="text-sm font-bold text-slate-900">
                {idx + 1}. {simQ.question}
              </div>
              <div className="flex flex-wrap gap-2">
                <Badge variant="violet">Topic: {simQ.topic}</Badge>
                <Badge variant="mint">{simQ.marks} Marks</Badge>
              </div>
            </div>
            <button
              type="button"
              onClick={() => handleShowHint(idx, simQ)}
              disabled={hintLoadingIdx !== null}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
            >
              <Lightbulb className="h-3.5 w-3.5 text-amber-500" />
              {hintLoadingIdx === idx ? "Finding hint..." : "Show Hint"}
            </button>
          </div>

          {hints[idx] ? (
            <NoticeBanner
              level={hints[idx].level}
              message={`Hint: ${hints[idx].message}`}
            />
          ) : null}
        </Card>
      ))}
    </div>
  );
}
