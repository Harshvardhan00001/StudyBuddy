"use client";

import { Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { ChatPanel } from "@/components/ChatPanel";
import { Card, DocRow, NoticeBanner } from "@/components/UiPrimitives";
import { deleteAllNotes, deleteNote, uploadNotes } from "@/lib/api";
import type {
  ChatMessage,
  IndexedDocument,
  UploadNotice,
} from "@/types/studybuddy";

interface NotesViewProps {
  indexedDocs: IndexedDocument[];
  maxUploadFiles: number;
  selectedSource: string | null;
  messages: ChatMessage[];
  onDocumentsChange: (docs: IndexedDocument[]) => void;
  onAfterDelete: (deletedFilename: string | null) => void;
  onAppendMessage: (msg: ChatMessage) => void;
  onClearMessages: () => void;
}

export function NotesView({
  indexedDocs,
  maxUploadFiles,
  selectedSource,
  messages,
  onDocumentsChange,
  onAfterDelete,
  onAppendMessage,
  onClearMessages,
}: NotesViewProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [notices, setNotices] = useState<UploadNotice[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const handleUpload = async () => {
    if (uploading) return;
    if (selectedFiles.length === 0) {
      setNotices([
        { level: "error", message: "Please upload at least one PDF file." },
      ]);
      return;
    }

    setUploading(true);
    setNotices([]);
    try {
      const response = await uploadNotes(selectedFiles);
      setNotices(response.notices);
      onDocumentsChange(response.documents);
      setSelectedFiles([]);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    } catch (err) {
      setNotices([
        {
          level: "error",
          message:
            err instanceof Error ? err.message : "Failed to upload PDFs.",
        },
      ]);
    } finally {
      setUploading(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    try {
      if (deleteTarget === "__ALL__") {
        const res = await deleteAllNotes();
        onDocumentsChange(res.documents);
        onAfterDelete(null);
        setNotices([{ level: "success", message: res.message }]);
      } else {
        const res = await deleteNote(deleteTarget);
        onDocumentsChange(res.documents);
        onAfterDelete(deleteTarget);
        setNotices([{ level: "success", message: res.message }]);
      }
      setDeleteTarget(null);
    } catch (err) {
      setNotices([
        {
          level: "error",
          message:
            err instanceof Error
              ? err.message
              : "Could not delete the PDF. Please try again.",
        },
      ]);
      setDeleteTarget(null);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <>
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="xl:col-span-5">
          <h2 className="text-lg font-bold text-slate-900">Notes</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Upload PDF files (up to {maxUploadFiles} files per upload batch).
          </p>

          <div className="mt-3 space-y-3">
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-indigo-200 bg-slate-50/80 px-4 py-5 text-center transition hover:border-violet-400 hover:bg-indigo-50/40">
              <Upload className="mb-1.5 h-5 w-5 text-[#6C47FF]" />
              <span className="text-sm font-medium text-slate-700">
                {selectedFiles.length > 0
                  ? `${selectedFiles.length} PDF file(s) selected`
                  : "Choose PDF notes"}
              </span>
              {selectedFiles.length > 0 ? (
                <span className="mt-1 text-xs text-slate-500">
                  {selectedFiles.map((f) => f.name).join(", ")}
                </span>
              ) : null}
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                multiple
                onChange={(e) =>
                  setSelectedFiles(Array.from(e.target.files || []))
                }
                className="hidden"
              />
            </label>

            <button
              type="button"
              onClick={handleUpload}
              disabled={uploading}
              className="w-full rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
            >
              {uploading
                ? "Reading, chunking, and indexing..."
                : "Upload & Process"}
            </button>

            {notices.map((notice, idx) => (
              <NoticeBanner
                key={`${notice.level}-${idx}`}
                level={notice.level}
                message={notice.message}
              />
            ))}
          </div>

          <div className="mt-5 border-t border-slate-100 pt-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-slate-900">
                Uploaded PDFs
              </h3>
              <button
                type="button"
                disabled={indexedDocs.length === 0 || deleting}
                onClick={() => setDeleteTarget("__ALL__")}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete All PDFs
              </button>
            </div>

            {indexedDocs.length === 0 ? (
              <p className="text-xs text-slate-500">No PDFs uploaded yet.</p>
            ) : (
              <div className="space-y-2.5">
                {indexedDocs.map((doc) => (
                  <div
                    key={doc.document_hash || doc.source}
                    className="flex items-center gap-2"
                  >
                    <div className="min-w-0 flex-1">
                      <DocRow
                        title={doc.source}
                        meta={`${doc.page_count} page(s) · ${doc.chunk_count} chunks`}
                      />
                    </div>
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={() => setDeleteTarget(doc.source)}
                      className="shrink-0 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-50"
                    >
                      Delete
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card className="xl:col-span-7">
          <ChatPanel
            indexedDocs={indexedDocs}
            selectedSource={selectedSource}
            messages={messages}
            onAppendMessage={onAppendMessage}
            onClearMessages={onClearMessages}
            compact
          />
        </Card>
      </div>

      {/* Confirmation dialog */}
      {deleteTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold text-slate-900">
              {deleteTarget === "__ALL__"
                ? "Delete All PDFs?"
                : "Delete PDF?"}
            </h3>
            <p className="mt-2 text-sm text-slate-600">
              {deleteTarget === "__ALL__"
                ? "Are you sure you want to delete all uploaded PDFs? This action cannot be undone."
                : `Are you sure you want to delete ${deleteTarget}?`}
            </p>
            <div className="mt-5 grid grid-cols-2 gap-3">
              <button
                type="button"
                disabled={deleting}
                onClick={() => setDeleteTarget(null)}
                className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={confirmDelete}
                className="rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
              >
                {deleting
                  ? "Deleting..."
                  : deleteTarget === "__ALL__"
                    ? "Yes, Delete All"
                    : "Yes, Delete"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
