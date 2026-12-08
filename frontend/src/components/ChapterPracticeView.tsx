"use client";

import { useEffect, useState } from "react";
import {
  Badge,
  Card,
  difficultyVariant,
  NoticeBanner,
  PageHeader,
} from "@/components/UiPrimitives";
import { fetchAvailableChapters, generateChapterPractice } from "@/lib/api";
import type { ChapterPracticeQuestion } from "@/types/studybuddy";

interface ChapterPracticeViewProps {
  apiKeyConfigured: boolean;
  practiceQuestions: ChapterPracticeQuestion[];
  practiceChapter: string;
  onPracticeGenerated: (
    chapter: string,
    questions: ChapterPracticeQuestion[]
  ) => void;
}

export function ChapterPracticeView({
  apiKeyConfigured,
  practiceQuestions,
  practiceChapter,
  onPracticeGenerated,
}: ChapterPracticeViewProps) {
  const [chapters, setChapters] = useState<string[]>([]);
  const [selectedChapter, setSelectedChapter] = useState("");
  const [loadingChapters, setLoadingChapters] = useState(apiKeyConfigured);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!apiKeyConfigured) return;
    let active = true;
    fetchAvailableChapters()
      .then((res) => {
        if (!active) return;
        setChapters(res.chapters);
        if (res.chapters.length > 0) {
          setSelectedChapter((prev) =>
            prev && res.chapters.includes(prev) ? prev : res.chapters[0]
          );
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Failed to load chapters."
        );
      })
      .finally(() => {
        if (active) setLoadingChapters(false);
      });
    return () => {
      active = false;
    };
  }, [apiKeyConfigured]);

  if (!apiKeyConfigured) {
    return (
      <div>
        <PageHeader
          title="Chapter-wise Practice"
          subtitle="Generate targeted 5-question practice sets by chapter."
        />
        <Card>
          <NoticeBanner
            level="info"
            message="Add your GOOGLE_API_KEY to .env to use Chapter-wise Practice."
          />
        </Card>
      </div>
    );
  }

  const handleGenerate = async () => {
    if (!selectedChapter || generating) return;
    setGenerating(true);
    setError(null);
    try {
      const res = await generateChapterPractice(selectedChapter);
      onPracticeGenerated(res.chapter, res.questions);
    } catch (err) {
      onPracticeGenerated("", []);
      setError(
        err instanceof Error
          ? err.message
          : "Unable to generate practice questions."
      );
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Chapter-wise Practice"
        subtitle="Generate targeted 5-question practice sets by chapter."
      />

      <Card className="space-y-3">
        {loadingChapters ? (
          <p className="text-sm text-slate-500">Loading chapters...</p>
        ) : chapters.length === 0 ? (
          <p className="text-sm text-slate-500">
            No chapters identified yet. Upload PYQ papers with chapter tags
            first.
          </p>
        ) : (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <label
                htmlFor="chapter-select"
                className="mb-1.5 block text-xs font-semibold text-slate-600"
              >
                Select a Chapter
              </label>
              <select
                id="chapter-select"
                value={selectedChapter}
                onChange={(e) => setSelectedChapter(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-violet-500 focus:bg-white"
              >
                {chapters.map((chapter) => (
                  <option key={chapter} value={chapter}>
                    {chapter}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating || !selectedChapter}
              className="shrink-0 rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-5 py-2.5 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
            >
              {generating ? "Generating..." : "Generate Practice Set"}
            </button>
          </div>
        )}

        {error ? <NoticeBanner level="warning" message={error} /> : null}
      </Card>

      {practiceQuestions.length > 0 ? (
        <div className="space-y-3">
          <h2 className="text-base font-bold text-slate-900">
            Chapter {practiceChapter} — Practice Set
          </h2>
          {practiceQuestions.map((pq, idx) => (
            <Card key={idx}>
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <div className="space-y-2">
                  <div className="text-sm font-bold text-slate-900">
                    {idx + 1}. {pq.question}
                  </div>
                  <Badge variant="violet">Topic: {pq.topic}</Badge>
                </div>
                <div className="flex shrink-0 flex-wrap gap-2">
                  <Badge variant="mint">{pq.marks} Marks</Badge>
                  <Badge variant={difficultyVariant(pq.difficulty)}>
                    {pq.difficulty}
                  </Badge>
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : null}
    </div>
  );
}
