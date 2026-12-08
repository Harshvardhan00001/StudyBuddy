"use client";

import { useCallback, useEffect, useState } from "react";
import { ChapterPracticeView } from "@/components/ChapterPracticeView";
import { ChatPanel } from "@/components/ChatPanel";
import { DashboardView } from "@/components/DashboardView";
import { NotesView } from "@/components/NotesView";
import { PyqAnalyzerView } from "@/components/PyqAnalyzerView";
import { QuizView } from "@/components/QuizView";
import { Sidebar } from "@/components/Sidebar";
import { SimilarQuestionsView } from "@/components/SimilarQuestionsView";
import { SummaryCard } from "@/components/SummaryCard";
import { Card, NoticeBanner } from "@/components/UiPrimitives";
import { fetchDashboard, fetchHealth } from "@/lib/api";
import type {
  ChapterPracticeQuestion,
  ChatMessage,
  IndexedDocument,
  NavPage,
  PyqFile,
  PyqQuestion,
  QuizQuestion,
  SimilarQuestion,
  TopicAnalysis,
} from "@/types/studybuddy";

export function StudyBuddyShell() {
  const [activePage, setActivePage] = useState<NavPage>("Dashboard");
  const [mobileOpen, setMobileOpen] = useState(false);

  const [apiKeyConfigured, setApiKeyConfigured] = useState(true);
  const [maxUploadFiles, setMaxUploadFiles] = useState(3);
  const [maxChatHistory, setMaxChatHistory] = useState(10);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [loadingInitial, setLoadingInitial] = useState(true);

  const [indexedDocs, setIndexedDocs] = useState<IndexedDocument[]>([]);
  const [pyqFiles, setPyqFiles] = useState<PyqFile[]>([]);
  const [pyqQuestions, setPyqQuestions] = useState<PyqQuestion[]>([]);
  const [selectedScope, setSelectedScope] = useState("All uploaded PDFs");

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [quizQuestions, setQuizQuestions] = useState<QuizQuestion[]>([]);
  const [quizAnswers, setQuizAnswers] = useState<
    Record<number, "A" | "B" | "C" | "D">
  >({});
  const [quizSubmitted, setQuizSubmitted] = useState(false);

  const [summaryBullets, setSummaryBullets] = useState<string[]>([]);
  const [summarySource, setSummarySource] = useState("");

  const [topicAnalysis, setTopicAnalysis] = useState<TopicAnalysis | null>(
    null
  );
  const [similarQuestions, setSimilarQuestions] = useState<SimilarQuestion[]>(
    []
  );
  const [pyqHints, setPyqHints] = useState<
    Record<number, { level: "info" | "warning"; message: string }>
  >({});
  const [practiceQuestions, setPracticeQuestions] = useState<
    ChapterPracticeQuestion[]
  >([]);
  const [practiceChapter, setPracticeChapter] = useState("");

  const applyWorkspaceSnapshot = useCallback(
    async (showLoader: boolean) => {
      if (showLoader) {
        setLoadingInitial(true);
        setBackendError(null);
      }
      try {
        const [health, dashboard] = await Promise.all([
          fetchHealth(),
          fetchDashboard(),
        ]);
        setApiKeyConfigured(health.api_key_configured);
        setMaxUploadFiles(health.max_upload_files);
        setMaxChatHistory(health.max_chat_history);
        setIndexedDocs(dashboard.documents);
        setPyqFiles(dashboard.pyq_files);
        setPyqQuestions(dashboard.pyq_questions);
        setBackendError(null);
      } catch (err) {
        setBackendError(
          err instanceof Error
            ? err.message
            : "Unable to connect to the Study Buddy backend."
        );
      } finally {
        setLoadingInitial(false);
      }
    },
    []
  );

  useEffect(() => {
    let active = true;
    Promise.all([fetchHealth(), fetchDashboard()])
      .then(([health, dashboard]) => {
        if (!active) return;
        setApiKeyConfigured(health.api_key_configured);
        setMaxUploadFiles(health.max_upload_files);
        setMaxChatHistory(health.max_chat_history);
        setIndexedDocs(dashboard.documents);
        setPyqFiles(dashboard.pyq_files);
        setPyqQuestions(dashboard.pyq_questions);
        setBackendError(null);
      })
      .catch((err) => {
        if (!active) return;
        setBackendError(
          err instanceof Error
            ? err.message
            : "Unable to connect to the Study Buddy backend."
        );
      })
      .finally(() => {
        if (active) setLoadingInitial(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const selectedSource =
    selectedScope === "All uploaded PDFs" ? null : selectedScope;

  const handleAppendMessage = (msg: ChatMessage) => {
    setMessages((prev) => [...prev, msg].slice(-maxChatHistory));
  };

  const handleAfterDelete = (deletedFilename: string | null) => {
    if (deletedFilename === null) {
      setSelectedScope("All uploaded PDFs");
      setSummaryBullets([]);
      setSummarySource("");
      return;
    }
    if (selectedScope === deletedFilename) {
      setSelectedScope("All uploaded PDFs");
    }
    if (summarySource === deletedFilename) {
      setSummaryBullets([]);
      setSummarySource("");
    }
  };

  return (
    <div className="min-h-screen lg:flex">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        indexedDocs={indexedDocs}
        selectedScope={selectedScope}
        onScopeChange={setSelectedScope}
        apiKeyConfigured={apiKeyConfigured}
        mobileOpen={mobileOpen}
        onMobileToggle={setMobileOpen}
      />

      <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-[1240px] space-y-4">
          {!apiKeyConfigured ? (
            <NoticeBanner
              level="info"
              message="GOOGLE_API_KEY is not configured yet. Add your key to the .env file and refresh this page to process PDFs and ask questions."
            />
          ) : null}

          {backendError ? (
            <div className="space-y-2">
              <NoticeBanner level="error" message={backendError} />
              <button
                type="button"
                onClick={() => void applyWorkspaceSnapshot(true)}
                className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Retry Connection
              </button>
            </div>
          ) : null}

          {loadingInitial ? (
            <Card>
              <p className="text-sm text-slate-500">
                Loading Study Buddy workspace...
              </p>
            </Card>
          ) : null}

          {!loadingInitial && activePage === "Dashboard" ? (
            <DashboardView
              indexedDocs={indexedDocs}
              pyqFiles={pyqFiles}
              pyqQuestions={pyqQuestions}
              onNavigate={setActivePage}
            />
          ) : null}

          {!loadingInitial && activePage === "Notes" ? (
            <NotesView
              indexedDocs={indexedDocs}
              maxUploadFiles={maxUploadFiles}
              selectedSource={selectedSource}
              messages={messages}
              onDocumentsChange={setIndexedDocs}
              onAfterDelete={handleAfterDelete}
              onAppendMessage={handleAppendMessage}
              onClearMessages={() => setMessages([])}
            />
          ) : null}

          {!loadingInitial && activePage === "AI Chat" ? (
            <Card>
              <ChatPanel
                indexedDocs={indexedDocs}
                selectedSource={selectedSource}
                messages={messages}
                onAppendMessage={handleAppendMessage}
                onClearMessages={() => setMessages([])}
              />
            </Card>
          ) : null}

          {!loadingInitial && activePage === "Quiz" ? (
            <QuizView
              indexedDocs={indexedDocs}
              selectedSource={selectedSource}
              questions={quizQuestions}
              answers={quizAnswers}
              submitted={quizSubmitted}
              summaryBullets={summaryBullets}
              summarySource={summarySource}
              onQuizLoaded={(questions) => {
                setQuizQuestions(questions);
                setQuizAnswers({});
                setQuizSubmitted(false);
              }}
              onSelectAnswer={(idx, choice) =>
                setQuizAnswers((prev) => ({ ...prev, [idx]: choice }))
              }
              onSubmitQuiz={() => setQuizSubmitted(true)}
              onSummaryChange={(src, bullets) => {
                setSummarySource(src);
                setSummaryBullets(bullets);
              }}
            />
          ) : null}

          {!loadingInitial && activePage === "Summarize" ? (
            <Card>
              <SummaryCard
                indexedDocs={indexedDocs}
                summaryBullets={summaryBullets}
                summarySource={summarySource}
                onSummaryChange={(src, bullets) => {
                  setSummarySource(src);
                  setSummaryBullets(bullets);
                }}
              />
            </Card>
          ) : null}

          {!loadingInitial && activePage === "PYQ Analyzer" ? (
            <PyqAnalyzerView
              apiKeyConfigured={apiKeyConfigured}
              pyqFiles={pyqFiles}
              pyqQuestions={pyqQuestions}
              topicAnalysis={topicAnalysis}
              onPyqDataChange={(files, questions) => {
                setPyqFiles(files);
                setPyqQuestions(questions);
              }}
              onTopicAnalysisChange={setTopicAnalysis}
            />
          ) : null}

          {!loadingInitial && activePage === "Similar Questions" ? (
            <SimilarQuestionsView
              apiKeyConfigured={apiKeyConfigured}
              pyqQuestions={pyqQuestions}
              similarQuestions={similarQuestions}
              hints={pyqHints}
              onQuestionsGenerated={(questions) => {
                setSimilarQuestions(questions);
                setPyqHints({});
              }}
              onHintLoaded={(idx, hint) =>
                setPyqHints((prev) => ({ ...prev, [idx]: hint }))
              }
            />
          ) : null}

          {!loadingInitial && activePage === "Chapter-wise Practice" ? (
            <ChapterPracticeView
              apiKeyConfigured={apiKeyConfigured}
              practiceQuestions={practiceQuestions}
              practiceChapter={practiceChapter}
              onPracticeGenerated={(chapter, questions) => {
                setPracticeChapter(chapter);
                setPracticeQuestions(questions);
              }}
            />
          ) : null}
        </div>
      </main>
    </div>
  );
}
