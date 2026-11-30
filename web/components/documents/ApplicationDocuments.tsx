"use client";

import { useRef, useState, type DragEvent, type FormEvent } from "react";
import { api, errorMessage } from "@/lib/api";
import { allowedExtensions, uploadRejection } from "@/lib/documents";
import { describeExtraction, documentLabel, formatSize, langOf } from "@/lib/format";
import type { AppDocument } from "@/lib/types";
import type { Session } from "@/lib/useApplication";
import { DocumentRow } from "../DocumentRow";
import { PhotoCapture } from "../PhotoCapture";
import { ErrorNote } from "../ui";

interface QueuedFile {
  key: number;
  file: File;
  state: "queued" | "uploading" | "done" | "failed";
  message: string;
}

export function ApplicationDocuments({
  application,
  service,
  busy,
  run,
  apply,
  initialType,
}: Session & { initialType: string | null }) {
  const language = application.language;
  const [documentType, setDocumentType] = useState(
    () => service.documents.find((d) => d.id === initialType)?.id ?? service.documents[0]?.id ?? "",
  );
  const [queue, setQueue] = useState<QueuedFile[]>([]);
  const [dragging, setDragging] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const nextKey = useRef(0);
  const storedHeadingRef = useRef<HTMLHeadingElement>(null);
  // Checked against the type chosen now, which may differ from when the file was picked.
  const waiting = queue.filter((item) => item.state === "queued" && !uploadRejection(item.file, documentType));

  function addFiles(files: File[]) {
    if (!files.length) return;
    const added: QueuedFile[] = files.map((file) => ({
      key: nextKey.current++,
      file,
      state: "queued",
      message: "Ready to upload",
    }));
    // Finished uploads are cleared when a new batch is chosen.
    setQueue((current) => [...current.filter((item) => item.state === "queued"), ...added]);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    if (busy === null) addFiles(Array.from(event.dataTransfer.files));
  }

  function update(key: number, change: Partial<QueuedFile>) {
    setQueue((current) => current.map((item) => (item.key === key ? { ...item, ...change } : item)));
  }

  async function upload(event: FormEvent) {
    event.preventDefault();
    if (!waiting.length) return;
    setError(null);
    setMessage(null);
    const failure = await run("upload", async () => {
      const known = new Set(application.documents.map((d) => d.id));
      for (const item of waiting) {
        update(item.key, { state: "uploading", message: "Uploading…" });
        try {
          const result = await api.uploadDocument(application.id, documentType, item.file);
          apply(result.application);
          // The server returns the existing record when identical bytes are sent again.
          const duplicate = known.has(result.document_id);
          known.add(result.document_id);
          update(item.key, {
            state: "done",
            message: duplicate ? "Already stored; kept the existing copy." : "Uploaded.",
          });
        } catch (reason) {
          update(item.key, { state: "failed", message: errorMessage(reason) });
        }
      }
    });
    if (failure) setError(failure);
  }

  async function change(key: string, task: () => Promise<string>) {
    setError(null);
    setMessage(null);
    const failure = await run(key, async () => setMessage(await task()));
    if (failure) setError(failure);
    return !failure;
  }

  function extract(document: AppDocument) {
    void change(`extract:${document.id}`, async () => {
      const result = await api.extractDocument(application.id, document.id);
      apply(result.application);
      return `${document.filename}: ${describeExtraction(result.application, service, result.extracted)}`;
    });
  }

  async function remove(document: AppDocument) {
    const ok = await change(`delete:${document.id}`, async () => {
      apply(await api.deleteDocument(application.id, document.id));
      return `Deleted ${document.filename}.`;
    });
    if (ok) storedHeadingRef.current?.focus();
  }

  const documents = [...application.documents].sort((a, b) => b.uploaded_at.localeCompare(a.uploaded_at));

  return (
    <>
      <form onSubmit={upload} className="card space-y-3" aria-labelledby="upload-heading">
        <h2 id="upload-heading" className="text-lg font-semibold">
          Add files
        </h2>
        <div>
          <label htmlFor="document-type" className="block text-sm font-medium">
            Document type
          </label>
          <select
            id="document-type"
            className="input"
            value={documentType}
            disabled={busy !== null}
            onChange={(e) => setDocumentType(e.target.value)}
          >
            {service.documents.map((requirement) => (
              <option key={requirement.id} value={requirement.id}>
                {requirement.label.en}
              </option>
            ))}
          </select>
          {language !== "en" && (
            <p className="mt-1 text-sm text-slate-600" lang={language}>
              {documentLabel(service, documentType, language)}
            </p>
          )}
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
          }}
          onDrop={drop}
          className={`rounded-lg border-2 border-dashed p-4 ${
            dragging ? "border-indigo-700 bg-indigo-50" : "border-slate-400"
          }`}
        >
          <label htmlFor="files" className="mb-2 block font-medium">
            Drop files here, or choose them
          </label>
          <input
            id="files"
            type="file"
            multiple
            accept={allowedExtensions(documentType).join(",")}
            disabled={busy !== null}
            aria-describedby="files-hint"
            className="block w-full text-sm file:mr-3 file:cursor-pointer file:rounded-lg file:border file:border-slate-300 file:bg-white file:px-3 file:py-2 file:font-medium"
            onChange={(e) => {
              addFiles(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
          <p id="files-hint" className="mt-2 text-xs text-slate-600">
            {documentType === "photograph"
              ? "JPG or PNG only, up to 10 MB."
              : "PDF, JPG, PNG or TXT, up to 10 MB. Press Extract after uploading to read the details."}
          </p>
        </div>

        {documentType === "photograph" && (
          <div className="flex flex-wrap gap-2">
            <PhotoCapture disabled={busy !== null} onPhoto={(file) => addFiles([file])} />
          </div>
        )}

        {queue.length > 0 && (
          <ul className="space-y-1" aria-live="polite">
            {queue.map((item) => {
              const rejected = item.state === "queued" ? uploadRejection(item.file, documentType) : null;
              return (
              <li key={item.key} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="min-w-0 break-all">
                  <span className="font-medium" lang={langOf(item.file.name, language)}>
                    {item.file.name}
                  </span>{" "}
                  ({formatSize(item.file.size)})
                </span>
                <span className="flex items-center gap-2">
                  <span className={rejected || item.state === "failed" ? "text-red-800" : "text-slate-700"}>
                    {rejected ?? item.message}
                  </span>
                  {item.state !== "uploading" && (
                    <button
                      type="button"
                      className="link"
                      aria-label={`Remove ${item.file.name} from the list`}
                      onClick={() => setQueue((current) => current.filter((q) => q.key !== item.key))}
                    >
                      Remove
                    </button>
                  )}
                </span>
              </li>
              );
            })}
          </ul>
        )}

        <button type="submit" className="btn btn-primary" disabled={!waiting.length || !documentType || busy !== null}>
          {busy === "upload"
            ? "Uploading…"
            : waiting.length > 1
              ? `Upload ${waiting.length} files`
              : "Upload file"}
        </button>
      </form>

      <section className="card space-y-3" aria-labelledby="stored-heading">
        <h2 id="stored-heading" ref={storedHeadingRef} tabIndex={-1} className="text-lg font-semibold">
          Stored for this application ({documents.length})
        </h2>
        <p role="status" className="alert-info empty:sr-only">
          {message}
        </p>
        <ErrorNote message={error} />
        {documents.length === 0 ? (
          <p className="text-sm text-slate-600">No files yet.</p>
        ) : (
          <ul className="space-y-2">
            {documents.map((document) => (
              <DocumentRow
                key={document.id}
                applicationId={application.id}
                document={document}
                typeLabel={documentLabel(service, document.document_type, language)}
                language={language}
                disabled={busy !== null}
                showDetails
                showExtract={document.document_type !== "photograph"}
                onExtract={() => extract(document)}
                onDelete={() => void remove(document)}
              />
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
