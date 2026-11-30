"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { addSampleDocument, storeDocument } from "@/lib/documents";
import { describeExtraction } from "@/lib/format";
import type { AppDocument, Sample } from "@/lib/types";
import type { Session } from "@/lib/useApplication";
import { DocumentRow } from "../DocumentRow";
import { PhotoCapture } from "../PhotoCapture";
import { UploadButton } from "../UploadButton";
import { Badge, Bilingual, ErrorNote } from "../ui";

export function DocumentChecklist({ application, service, busy, run, apply }: Session) {
  const language = application.language;
  const [samples, setSamples] = useState<Sample[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    api.samples().then(setSamples, (reason) => setError(errorMessage(reason)));
  }, []);

  async function change(key: string, task: () => Promise<string>) {
    setError(null);
    setMessage(null);
    const failure = await run(key, async () => setMessage(await task()));
    if (failure) setError(failure);
    return !failure;
  }

  function addSample(sample: Sample) {
    void change(`sample:${sample.id}`, () => addSampleDocument(application, service, sample, apply));
  }

  // Uploading here keeps a call running.
  function upload(documentType: string, file: File) {
    void change(`upload:${documentType}`, () => storeDocument(application, service, documentType, file, apply));
  }

  function extract(document: AppDocument) {
    void change(`extract:${document.id}`, async () => {
      const result = await api.extractDocument(application.id, document.id);
      apply(result.application);
      return describeExtraction(result.application, service, result.extracted);
    });
  }

  async function remove(document: AppDocument) {
    const ok = await change(`delete:${document.id}`, async () => {
      apply(await api.deleteDocument(application.id, document.id));
      return `Deleted ${document.filename}.`;
    });
    if (ok) headingRef.current?.focus();
  }

  return (
    <section id="documents" tabIndex={-1} aria-labelledby="documents-heading" className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="documents-heading" ref={headingRef} tabIndex={-1} className="text-lg font-semibold">
          Documents
        </h2>
        <Link className="link text-sm" href={`/documents?app=${encodeURIComponent(application.id)}`}>
          Open Documents page
        </Link>
      </div>

      <ul className="space-y-4">
        {service.documents.map((requirement) => {
          const uploaded = application.documents.filter((d) => d.document_type === requirement.id);
          const received = uploaded.some((d) => d.status !== "failed");
          return (
            <li key={requirement.id} className="space-y-2 border-t border-slate-200 pt-3">
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-medium">
                  <Bilingual text={requirement.label} language={language} />
                  {!requirement.required && <span className="block text-xs font-normal text-slate-600">Optional</span>}
                </h3>
                <Badge
                  label={received ? "Received" : "Missing"}
                  className={
                    received
                      ? "border-green-400 bg-green-50 text-green-900"
                      : "border-slate-300 bg-slate-100 text-slate-700"
                  }
                />
              </div>
              {uploaded.length > 0 && (
                <ul className="space-y-2">
                  {uploaded.map((document) => (
                    <DocumentRow
                      key={document.id}
                      applicationId={application.id}
                      document={document}
                      language={language}
                      disabled={busy !== null}
                      showExtract={document.status === "received" && document.document_type !== "photograph"}
                      onExtract={() => extract(document)}
                      onDelete={() => void remove(document)}
                    />
                  ))}
                </ul>
              )}
              <div className="flex flex-wrap items-start gap-2">
                <UploadButton
                  requirement={requirement}
                  disabled={busy !== null}
                  onFile={(file) => upload(requirement.id, file)}
                />
                {requirement.id === "photograph" && (
                  <PhotoCapture disabled={busy !== null} onPhoto={(file) => upload(requirement.id, file)} />
                )}
                {samples
                  .filter((s) => s.document_type === requirement.id)
                  .map((sample) => (
                    <button
                      key={sample.id}
                      type="button"
                      className="btn text-left"
                      disabled={busy !== null}
                      onClick={() => addSample(sample)}
                    >
                      Add sample: {sample.label}
                    </button>
                  ))}
              </div>
            </li>
          );
        })}
      </ul>

      <p role="status" className="alert-info empty:sr-only">
        {message}
      </p>
      <ErrorNote message={error} />
    </section>
  );
}
