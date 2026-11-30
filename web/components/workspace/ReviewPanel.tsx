"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { downloadPdf } from "@/lib/documents";
import { FIELD_STATUS, documentLabel, fieldLabel, formatDateTime, langOf, languageName } from "@/lib/format";
import type { Session } from "@/lib/useApplication";
import { Badge, Bilingual, ErrorNote } from "../ui";
import { SendWhatsApp } from "./SendWhatsApp";

export function ReviewPanel(session: Session) {
  const { application, service, busy, run, apply } = session;
  const language = application.language;
  const { validation } = application;
  const confirmed = application.status === "confirmed";
  const [error, setError] = useState<string | null>(null);
  const [submission, setSubmission] = useState<string | null>(null);

  async function act(key: string, task: () => Promise<void>) {
    setError(null);
    const failure = await run(key, task);
    if (failure) setError(failure);
  }

  const fieldLink = (fieldId: string, href = `#field-${fieldId}`) => (
    <a className="link" href={href}>
      {fieldLabel(service, fieldId, "en")}
    </a>
  );

  return (
    <section id="review" tabIndex={-1} aria-labelledby="review-heading" className="card space-y-4">
      <h2 id="review-heading" className="text-lg font-semibold">
        Review and finish
      </h2>

      {!confirmed && !validation.ready && (
        <div className="alert-info space-y-1">
          <p className="font-semibold">Still to do before you can confirm:</p>
          <ul className="list-inside list-disc">
            {validation.missing_fields.map((id) => (
              <li key={`missing-${id}`}>Fill in {fieldLink(id)}</li>
            ))}
            {validation.missing_documents.map((type) => (
              <li key={`document-${type}`}>
                Add{" "}
                <a className="link" href="#documents">
                  {documentLabel(service, type, "en")}
                </a>
              </li>
            ))}
            {validation.conflicts.map((id) => (
              <li key={`conflict-${id}`}>Resolve the conflict in {fieldLink(id, "#conflicts")}</li>
            ))}
            {validation.errors.map((item, index) => (
              <li key={`error-${index}`}>
                {fieldLink(item.field_id)}: <span lang={langOf(item.message, language)}>{item.message}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {validation.warnings.length > 0 && (
        <div className="alert-warn">
          <p className="font-semibold">Please double-check:</p>
          <ul className="list-inside list-disc">
            {validation.warnings.map((warning, index) => (
              <li key={index}>
                {service.fields.some((f) => f.id === warning.field_id)
                  ? `${fieldLabel(service, warning.field_id, "en")}: `
                  : ""}
                <span lang={langOf(warning.message, language)}>{warning.message}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Opens itself once there is something complete to review. */}
      <details open={validation.ready || confirmed} className="rounded-lg border border-slate-200 p-3">
        <summary className="font-semibold">Check all details</summary>
        <dl className="mt-3 divide-y divide-slate-200">
          {service.fields.map((definition) => {
            const field = application.fields[definition.id];
            return (
              <div key={definition.id} className="grid gap-1 py-2 sm:grid-cols-[2fr_3fr] sm:gap-3">
                <dt className="text-sm text-slate-700">
                  <Bilingual text={definition.label} language={language} />
                </dt>
                <dd className="flex flex-wrap items-start justify-between gap-2">
                  {field?.value ? (
                    <span className="min-w-0 break-words whitespace-pre-wrap" lang={langOf(field.value, language)}>
                      {field.value}
                    </span>
                  ) : (
                    <span className="text-slate-500">Not filled</span>
                  )}
                  <Badge {...FIELD_STATUS[field?.status ?? "missing"]} />
                </dd>
              </div>
            );
          })}
        </dl>
        <h3 className="mt-3 text-sm font-semibold">Documents</h3>
        {application.documents.length === 0 ? (
          <p className="text-sm text-slate-500">None added.</p>
        ) : (
          <ul className="list-inside list-disc text-sm">
            {application.documents.map((item) => (
              <li key={item.id} className="break-all">
                {documentLabel(service, item.document_type, "en")}:{" "}
                <span lang={langOf(item.filename, language)}>{item.filename}</span>
              </li>
            ))}
          </ul>
        )}
        {application.consent && (
          <p className="mt-3 text-xs text-slate-600">
            Consent recorded {formatDateTime(application.consent.at)} ({application.consent.version},{" "}
            {languageName(application.consent.language)}).
          </p>
        )}
      </details>

      {!confirmed && validation.ready && (
        // Keyed on the last change so that any edit unticks the box.
        <ConfirmStep
          key={application.updated_at}
          disabled={busy !== null}
          onConfirm={() =>
            void act("confirm", async () => apply(await api.confirmApplication(application.id)))
          }
        />
      )}

      {confirmed && (
        <div className="space-y-3">
          <p className="rounded-lg border border-green-400 bg-green-50 px-3 py-2 text-sm text-green-950">
            You confirmed these details.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className={`btn ${application.pdf_ready ? "" : "btn-primary"}`}
              disabled={busy !== null}
              onClick={() => void act("pdf", async () => apply(await api.generatePdf(application.id)))}
            >
              {busy === "pdf" ? "Generating…" : application.pdf_ready ? "Generate PDF again" : "Generate PDF"}
            </button>
            {application.pdf_ready && (
              <>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={busy !== null}
                  onClick={() => void act("download", () => downloadPdf(application.id))}
                >
                  Download PDF
                </button>
                <a className="btn" href={api.pdfUrl(application.id)} target="_blank" rel="noopener noreferrer">
                  Open PDF in new tab
                </a>
              </>
            )}
            <button
              type="button"
              className="btn"
              disabled={busy !== null}
              onClick={() =>
                void act("submit", async () => setSubmission((await api.submit(application.id)).message))
              }
            >
              How do I submit it?
            </button>
          </div>
          {application.pdf_ready && <SendWhatsApp {...session} />}
          <p role="status" className="alert-info empty:sr-only">
            {submission}
          </p>
        </div>
      )}

      <ErrorNote message={error} />

    </section>
  );
}

function ConfirmStep({ disabled, onConfirm }: { disabled: boolean; onConfirm: () => void }) {
  const [checked, setChecked] = useState(false);
  return (
    <div className="space-y-2 rounded-lg border border-indigo-300 bg-indigo-50 p-3">
      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="mt-0.5 size-5 shrink-0"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
        />
        I have checked every value above and it is correct.
      </label>
      <button type="button" className="btn btn-primary" disabled={disabled || !checked} onClick={onConfirm}>
        Confirm application
      </button>
    </div>
  );
}
