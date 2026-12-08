export type NavPage =
  | "Dashboard"
  | "Notes"
  | "AI Chat"
  | "Quiz"
  | "Summarize"
  | "PYQ Analyzer"
  | "Similar Questions"
  | "Chapter-wise Practice";

export interface IndexedDocument {
  source: string;
  document_hash: string;
  page_count: number;
  chunk_count: number;
}

export interface SourceCitation {
  source: string;
  page: number | string;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources?: SourceCitation[];
}

export interface UploadNotice {
  level: "success" | "info" | "error" | "warning";
  message: string;
}

export interface QuizQuestion {
  question: string;
  options: Record<"A" | "B" | "C" | "D", string>;
  correct_answer: "A" | "B" | "C" | "D";
  explanation: string;
  source: string;
  page: number | string;
}

export interface PyqFile {
  source_file: string;
  year: number | string;
  document_hash: string;
  question_count: number;
}

export interface PyqQuestion {
  question: string;
  year: number | string;
  chapter: string;
  topic: string;
  marks: number | string;
  source_file?: string;
  question_index?: number;
}

export interface PyqUploadResult {
  status: "indexed" | "duplicate";
  filename: string;
  year: number | string;
  page_count: number;
  question_count: number;
}

export interface TopicFrequencyRow {
  Topic: string;
  Frequency: number;
  Years: string;
}

export interface TopicAnalysis {
  top_topics: TopicFrequencyRow[];
  all_topics: TopicFrequencyRow[];
}

export interface SimilarQuestion {
  question: string;
  topic: string;
  marks: number | string;
}

export interface ChapterPracticeQuestion {
  question: string;
  chapter: string;
  topic: string;
  marks: number;
  difficulty: "Easy" | "Medium" | "Hard" | string;
}

export interface DashboardResponse {
  api_key_configured: boolean;
  documents: IndexedDocument[];
  pyq_files: PyqFile[];
  pyq_questions: PyqQuestion[];
}

export interface HealthResponse {
  status: string;
  api_key_configured: boolean;
  max_upload_files: number;
  max_pdf_size_mb: number;
  max_chat_history: number;
}
