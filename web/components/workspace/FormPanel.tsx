"use client";

import { useRef, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { FIELD_STATUS, SOURCE_LABEL, canonicalValue, formatConfidence, formatDateTime, langOf } from "@/lib/format";
import type { Field, L10n, ServiceField } from "@/lib/types";
import type { Session } from "@/lib/useApplication";
import { Badge, Bilingual, ErrorNote } from "../ui";
import { ValueInput } from "../ValueInput";

const EMPTY_FIELD: Field = {
  value: null,
  status: "missing",
  source: null,
  confidence: null,
  previous_value: null,
  proposed: null,
  evidence: [],
  updated_at: null,
};

const OTHER: L10n = { en: "Other details", hi: "अन्य विवरण", mr: "इतर तपशील" };

export function FormPanel(session: Session) {
  const { application, service } = session;
  const known = new Set(service.sections.map((s) => s.id));
  const sections = [
    ...service.sections.map((s) => ({ ...s, fields: service.fields.filter((f) => f.section === s.id) })),
    { id: "_other", label: OTHER, fields: service.fields.filter((f) => !known.has(f.section)) },
  ].filter((section) => section.fields.length > 0);

  return (
    <section id="form" tabIndex={-1} aria-labelledby="form-heading" className="card space-y-5">
      <div>
        <h2 id="form-heading" className="text-lg font-semibold">
          Application form
        </h2>
        <p className="text-sm text-slate-600">Edit any value and save. Saving an empty box clears it.</p>
      </div>
      {sections.map((section) => (
        <fieldset key={section.id} className="min-w-0 space-y-4">
          <legend className="mb-1 w-full border-b border-slate-300 pb-1 font-semibold">
            <Bilingual text={section.label} language={application.language} />
          </legend>
          {section.fields.map((definition) => (
            <FieldRow
              key={definition.id}
              definition={definition}
              field={application.fields[definition.id] ?? EMPTY_FIELD}
              {...session}
            />
          ))}
        </fieldset>
      ))}
    </section>
  );
}

function FieldRow({
  definition,
  field,
  application,
  busy,
  run,
  apply,
}: Session & { definition: ServiceField; field: Field }) {
  const language = application.language;
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const stored = field.value ?? "";
  const value = draft ?? stored;
  const dirty = draft !== null && draft !== stored;
  const id = `field-${definition.id}`;
  const inputId = `${id}-input`;
  const messages = [
    ...application.validation.errors.filter((e) => e.field_id === definition.id).map((e) => ({ ...e, kind: "error" })),
    ...application.validation.warnings.filter((w) => w.field_id === definition.id).map((w) => ({ ...w, kind: "warn" })),
  ];
  // The API rejects confirming an empty field or one with an open conflict.
  const canConfirm =
    !dirty &&
    stored !== "" &&
    !field.proposed &&
    !["missing", "needs_confirmation", "confirmed", "verified"].includes(field.status);

  async function change(task: () => Promise<void>) {
    setError(null);
    const failure = await run(id, task);
    if (failure) setError(failure);
    else setDraft(null);
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (!dirty || busy) return;
    if (inputRef.current?.validity.badInput) {
      setError("Finish the date, or clear it completely.");
      return;
    }
    const result = canonicalValue(definition.type, value);
    if ("error" in result) {
      setError(result.error);
      return;
    }
    void change(async () => apply(await api.patchFields(application.id, { [definition.id]: result.value })));
  }

  return (
    <form id={id} tabIndex={-1} onSubmit={save} noValidate className="space-y-1.5">
      <div className="flex items-start justify-between gap-2">
        <label htmlFor={inputId} className="min-w-0 text-sm font-medium">
          <Bilingual text={definition.label} language={language} />
          {!definition.required && <span className="block text-xs font-normal text-slate-600">Optional</span>}
        </label>
        <Badge {...FIELD_STATUS[field.status]} />
      </div>

      <ValueInput
        id={inputId}
        type={definition.type}
        value={value}
        storedValue={stored}
        language={language}
        inputRef={inputRef}
        describedBy={messages.length ? `${id}-messages` : undefined}
        invalid={Boolean(error) || messages.some((m) => m.kind === "error")}
        onChange={(next) => {
          // A reverted edit drops the draft, so later updates from chat or documents still show.
          setDraft(next === stored ? null : next);
          setError(null);
        }}
      />

      {(dirty || canConfirm) && (
        <div className="flex flex-wrap gap-2">
          {dirty && (
            <>
              <button type="submit" className="btn btn-primary" disabled={busy !== null}>
                {value === "" ? "Save (clears field)" : "Save"}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setDraft(null);
                  setError(null);
                }}
              >
                Cancel
              </button>
            </>
          )}
          {canConfirm && (
            <button
              type="button"
              className="btn border-green-700 text-green-900"
              disabled={busy !== null}
              aria-label={`Confirm this is correct: ${definition.label.en}`}
              onClick={() => void change(async () => apply(await api.confirmField(application.id, definition.id)))}
            >
              Confirm this is correct
            </button>
          )}
        </div>
      )}

      {field.status === "needs_confirmation" && (
        <p className="text-sm text-amber-900">
          <a className="link" href="#conflicts">
            Resolve the conflict
          </a>
          , or type the right value and save.
        </p>
      )}

      <ErrorNote message={error} />

      {messages.length > 0 && (
        <ul id={`${id}-messages`} className="space-y-1 text-sm">
          {messages.map((m, index) => (
            <li key={index} className={m.kind === "error" ? "text-red-800" : "text-amber-900"}>
              <strong>{m.kind === "error" ? "Error" : "Warning"}:</strong>{" "}
              <span lang={langOf(m.message, language)}>{m.message}</span>
            </li>
          ))}
        </ul>
      )}

      {field.evidence.length > 0 && (
        <details className="text-xs text-slate-600">
          <summary>
            {field.source ? `From ${SOURCE_LABEL[field.source]}` : "History"}
            {formatConfidence(field.confidence) && ` · ${formatConfidence(field.confidence)}`}
          </summary>
          <ul className="mt-1 space-y-0.5 pl-3">
            {field.previous_value && (
              <li className="break-words">
                Previous value: <span lang={langOf(field.previous_value, language)}>{field.previous_value}</span>
              </li>
            )}
            {field.evidence.map((item, index) => (
              <li key={index} className="break-words">
                <span lang={langOf(item.value, language)}>{item.value}</span> ·{" "}
                {application.documents.find((d) => d.id === item.document_id)?.filename ?? SOURCE_LABEL[item.source]} ·{" "}
                <time dateTime={item.at}>{formatDateTime(item.at)}</time>
              </li>
            ))}
          </ul>
        </details>
      )}
    </form>
  );
}
