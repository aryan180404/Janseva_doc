"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { CHANNEL_LABEL, DOCUMENT_STATUS, formatDateTime, formatSize, langOf } from "@/lib/format";
import type { AppDocument, Language } from "@/lib/types";
import { Badge } from "./ui";

function DeleteControl({
  filename,
  disabled,
  onDelete,
}: {
  filename: string;
  disabled: boolean;
  onDelete: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const deleteRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const wasConfirming = useRef(false);

  // Move focus to the safe choice when asking, and back to Delete when cancelled.
  useEffect(() => {
    if (confirming) cancelRef.current?.focus();
    else if (wasConfirming.current) deleteRef.current?.focus();
    wasConfirming.current = confirming;
  }, [confirming]);

  if (!confirming) {
    return (
      <button
        ref={deleteRef}
        type="button"
        className="btn text-red-800"
        disabled={disabled}
        onClick={() => setConfirming(true)}
        aria-label={`Delete ${filename}`}
      >
        Delete
      </button>
    );
  }

  return (
    <div role="group" aria-label={`Confirm deleting ${filename}`} className="alert-error basis-full">
      <p className="mb-2">
        Delete this file permanently? Values read only from it are removed from the form. Values you confirmed stay.
      </p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn btn-danger"
          disabled={disabled}
          onClick={() => {
            setConfirming(false);
            onDelete();
          }}
        >
          Yes, delete
        </button>
        <button ref={cancelRef} type="button" className="btn" onClick={() => setConfirming(false)}>
          Cancel
        </button>
      </div>
    </div>
  );
}

export function DocumentRow({
  applicationId,
  document,
  typeLabel,
  language,
  disabled,
  showDetails = false,
  showExtract,
  onExtract,
  onDelete,
}: {
  applicationId: string;
  document: AppDocument;
  typeLabel?: string;
  language: Language;
  disabled: boolean;
  showDetails?: boolean;
  showExtract: boolean;
  onExtract: () => void;
  onDelete: () => void;
}) {
  return (
    <li className="rounded-lg border border-slate-200 bg-slate-50 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="min-w-0 font-medium break-all" lang={langOf(document.filename, language)}>
          {document.filename}
        </p>
        <Badge {...DOCUMENT_STATUS[document.status]} />
      </div>
      {typeLabel && (
        <p className="text-sm text-slate-700" lang={langOf(typeLabel, language)}>
          {typeLabel}
        </p>
      )}
      <p className="text-xs text-slate-600">
        {CHANNEL_LABEL[document.channel] ?? document.channel}
        {showDetails && (
          <>
            {" · "}
            {formatSize(document.size_bytes)} · {document.mime_type} · uploaded{" "}
            <time dateTime={document.uploaded_at}>{formatDateTime(document.uploaded_at)}</time>
          </>
        )}
      </p>
      {document.document_type === "photograph" && document.mime_type?.startsWith("image/") && (
        // Served by the API, so next/image is not used.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={api.documentFileUrl(applicationId, document.id)}
          alt={`Thumbnail of ${document.filename}`}
          className="mt-2 h-28 w-24 rounded border border-slate-300 bg-white object-cover"
        />
      )}
      {document.note && (
        <p className="mt-1 text-sm break-words text-slate-800" lang={langOf(document.note, language)}>
          {document.note}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <a
          className="btn"
          href={api.documentFileUrl(applicationId, document.id)}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`View / download ${document.filename} (opens in a new tab)`}
        >
          View / download
        </a>
        {showExtract && (
          <button
            type="button"
            className="btn"
            disabled={disabled}
            onClick={onExtract}
            aria-label={`Extract details from ${document.filename}`}
          >
            Extract
          </button>
        )}
        <DeleteControl filename={document.filename} disabled={disabled} onDelete={onDelete} />
      </div>
    </li>
  );
}
