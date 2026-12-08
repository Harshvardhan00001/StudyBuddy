"use client";

import { Check, X } from "lucide-react";
import { useState } from "react";
import { SummaryCard } from "@/components/SummaryCard";
import { Badge, Card, NoticeBanner } from "@/components/UiPrimitives";
import { generateQuiz } from "@/lib/api";
import type { IndexedDocument, QuizQuestion } from "@/types/studybuddy";

interface QuizViewProps {
  indexedDocs: IndexedDocument[];
  selectedSource: string | null;
  questions: QuizQuestion[];
  answers: Record<number, "A" | "B" | "C" | "D">;
  submitted: boolean;
  summaryBullets: string[];
  summarySource: string;
  onQuizLoaded: (questions: QuizQuestion[]) => void;
  onSelectAnswer: (
    index: number,
    choice: "A" | "B" | "C" | "D"
  ) => void;
  onSubmitQuiz: () => void;
  onSummaryChange: (source: string, bullets: string[]) => void;
}

const OPTION_KEYS: Array<"A" | "B" | "C" | "D"> = ["A", "B", "C", "D"];

export function QuizView({
  indexedDocs,
  selectedSource,
  questions,
  answers,
  submitted,
  summaryBullets,
  summarySource,
  onQuizLoaded,
  onSelectAnswer,
  onSubmitQuiz,
  onSummaryChange,
}: QuizViewProps) {
  const [loading, setLoading] = useState(false);
  const [warning, setWarning] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const scopeLabel = selectedSource || "All uploaded PDFs";

  const handleGenerate = async () => {
    if (loading) return;
    if (indexedDocs.length === 0) {
      setWarning(
        "Please upload and process PDF notes before generating a quiz."
      );
      return;
    }

    setWarning(null);
    setError(null);
    setLoading(true);
    try {
      const res = await generateQuiz(selectedSource);
      onQuizLoaded(res.questions);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to generate quiz."
      );
    } finally {
      setLoading(false);
    }
  };

  const score = questions.reduce(
    (total, item, idx) =>
      answers[idx] === item.correct_answer ? total + 1 : total,
    0
  );

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
      <div className="space-y-4 xl:col-span-7">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              Quiz — Test Your Knowledge
            </h2>
            <p className="text-xs text-slate-500">
              5 multiple-choice questions grounded strictly in your notes.
            </p>
          </div>
          <button
            type="button"
            onClick={handleGenerate}
            disabled={loading}
            className="shrink-0 rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
          >
            {loading ? "Creating Quiz..." : "Generate Quiz"}
          </button>
        </div>

        <div>
          <Badge variant="indigo">Scope: {scopeLabel}</Badge>
        </div>

        {warning ? <NoticeBanner level="warning" message={warning} /> : null}
        {error ? <NoticeBanner level="error" message={error} /> : null}

        {questions.length === 0 ? (
          <Card>
            <p className="text-sm text-slate-500">
              Click Generate Quiz to start a 5-question check.
            </p>
          </Card>
        ) : (
          <div className="space-y-4">
            {questions.map((item, idx) => {
              const selectedKey = answers[idx];
              const correctKey = item.correct_answer;

              return (
                <Card key={idx}>
                  <div className="mb-3 text-sm font-bold text-slate-900">
                    Q{idx + 1}. {item.question}
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    {OPTION_KEYS.map((key) => {
                      const label = `${key}. ${item.options[key]}`;

                      if (!submitted) {
                        const isSelected = selectedKey === key;
                        return (
                          <button
                            key={key}
                            type="button"
                            onClick={() => onSelectAnswer(idx, key)}
                            className={`rounded-xl border px-3.5 py-2.5 text-left text-sm transition ${
                              isSelected
                                ? "border-[#6347F5] bg-gradient-to-br from-[#8B73FF] to-[#6347F5] font-semibold text-white shadow-xs"
                                : "border-slate-200 bg-slate-50/70 text-slate-800 hover:border-indigo-200 hover:bg-indigo-50/40"
                            }`}
                          >
                            {label}
                          </button>
                        );
                      }

                      const isCorrect = key === correctKey;
                      const isWrongSelected =
                        key === selectedKey && selectedKey !== correctKey;

                      return (
                        <div
                          key={key}
                          className={`flex items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-sm ${
                            isCorrect
                              ? "border-emerald-300 bg-emerald-50 font-semibold text-emerald-900"
                              : isWrongSelected
                                ? "border-rose-300 bg-rose-50 font-semibold text-rose-900"
                                : "border-slate-200 bg-slate-50/50 text-slate-700"
                          }`}
                        >
                          <span>{label}</span>
                          {isCorrect ? (
                            <Check className="h-4 w-4 shrink-0 text-emerald-600" />
                          ) : isWrongSelected ? (
                            <X className="h-4 w-4 shrink-0 text-rose-600" />
                          ) : null}
                        </div>
                      );
                    })}
                  </div>

                  {submitted ? (
                    <div className="mt-3 space-y-1.5 border-t border-slate-100 pt-3">
                      <Badge variant="indigo">
                        Source: {item.source} · Page {item.page}
                      </Badge>
                      <p className="text-xs text-slate-600">
                        Explanation: {item.explanation}
                      </p>
                    </div>
                  ) : null}
                </Card>
              );
            })}

            {!submitted ? (
              <button
                type="button"
                onClick={onSubmitQuiz}
                className="w-full rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-4 py-3 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95"
              >
                Submit Quiz
              </button>
            ) : (
              <NoticeBanner
                level="success"
                message={`Score: ${score} / ${questions.length}`}
              />
            )}
          </div>
        )}
      </div>

      <Card className="xl:col-span-5">
        <SummaryCard
          indexedDocs={indexedDocs}
          summaryBullets={summaryBullets}
          summarySource={summarySource}
          onSummaryChange={onSummaryChange}
          compact
        />
      </Card>
    </div>
  );
}
