import type {
  ChapterPracticeQuestion,
  DashboardResponse,
  HealthResponse,
  IndexedDocument,
  PyqFile,
  PyqQuestion,
  PyqUploadResult,
  QuizQuestion,
  SimilarQuestion,
  SourceCitation,
  TopicAnalysis,
  UploadNotice,
} from "@/types/studybuddy";

const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new Error(
      `Cannot reach Study Buddy API at ${API_BASE}. Make sure the FastAPI server is running.`
    );
  }

  let body: unknown = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    body = await response.json();
  }

  if (!response.ok) {
    const detail =
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof (body as { detail: unknown }).detail === "string"
        ? (body as { detail: string }).detail
        : `Request failed with status ${response.status}.`;
    throw new Error(detail);
  }

  return body as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health");
}

export function fetchDashboard(): Promise<DashboardResponse> {
  return requestJson<DashboardResponse>("/api/dashboard");
}

export async function uploadNotes(
  files: File[]
): Promise<{ notices: UploadNotice[]; documents: IndexedDocument[] }> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }
  return requestJson("/api/notes/upload", {
    method: "POST",
    body: formData,
  });
}

export function deleteNote(
  filename: string
): Promise<{ message: string; documents: IndexedDocument[] }> {
  return requestJson(`/api/notes/${encodeURIComponent(filename)}`, {
    method: "DELETE",
  });
}

export function deleteAllNotes(): Promise<{
  message: string;
  documents: IndexedDocument[];
}> {
  return requestJson("/api/notes", { method: "DELETE" });
}

export function sendChatQuestion(
  question: string,
  selectedSource: string | null
): Promise<{ answer: string; sources: SourceCitation[]; found: boolean }> {
  return requestJson("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      selected_source: selectedSource,
    }),
  });
}

export function generateQuiz(
  selectedSource: string | null
): Promise<{ questions: QuizQuestion[] }> {
  return requestJson("/api/quiz", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ selected_source: selectedSource }),
  });
}

export function summarizePdf(
  selectedSource: string
): Promise<{ source: string; bullets: string[] }> {
  return requestJson("/api/summary", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ selected_source: selectedSource }),
  });
}

export async function uploadPyqPdf(file: File): Promise<{
  result: PyqUploadResult;
  files: PyqFile[];
  questions: PyqQuestion[];
}> {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson("/api/pyq/upload", {
    method: "POST",
    body: formData,
  });
}

export function fetchImportantTopics(): Promise<TopicAnalysis> {
  return requestJson("/api/pyq/topics");
}

export function fetchSimilarQuestions(payload: {
  selected_pyq: PyqQuestion | null;
  manual_topic: string;
}): Promise<{ questions: SimilarQuestion[] }> {
  return requestJson("/api/pyq/similar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchQuestionHint(payload: {
  question_text: string;
  topic: string;
}): Promise<{ hint: string }> {
  return requestJson("/api/pyq/hint", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchAvailableChapters(): Promise<{
  api_key_configured: boolean;
  chapters: string[];
}> {
  return requestJson("/api/pyq/chapters");
}

export function generateChapterPractice(
  selectedChapter: string
): Promise<{ chapter: string; questions: ChapterPracticeQuestion[] }> {
  return requestJson("/api/pyq/practice", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ selected_chapter: selectedChapter }),
  });
}
