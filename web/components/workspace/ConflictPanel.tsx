"use client";

import { useRef, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { SOURCE_LABEL, canonicalValue, formatConfidence, langOf } from "@/lib/format";
import type { Application, Field, ServiceField, Source } from "@/lib/types";
import type { Session } from "@/lib/useApplication";
import { Bilingual, ErrorNote } from "../ui";
import { ValueInput } from "../ValueInput";

export function ConflictPanel(session: Session) {
  const { application, service } = session;
  const conflicts = service.fields.filter((f) => application.fields[f.id]?.status === "needs_confirmation");

  return (
    <section
      id="conflicts"
      tabIndex={-1}
      aria-labelledby="conflicts-heading"
      className={`card space-y-3 ${conflicts.length ? "border-amber-400 bg-amber-50" : ""}`}
    >
      <h2 id="conflicts-heading" className="text-lg font-semibold">
        Conflicts{conflicts.length > 0 && ` (${conflicts.length})`}
      </h2>
      {conflicts.length === 0 ? (
        <p className="text-sm text-slate-600">No conflicting values.</p>
      ) : (
        <>
          <p className="text-sm">Two sources disagree. Nothing changes until you choose.</p>
          {conflicts.map((definition) => (
            <ConflictCard
              key={definition.id}
              definition={definition}
              field={application.fields[definition.id]}
              {...session}
            />
          ))}
        </>
      )}
    </section>
  );
}

function origin(application: Application, source: Source | null, documentId: string | null): string {
  const filename = application.documents.find((d) => d.id === documentId)?.filename;
  if (filename) return `from document ${filename}`;
  return source ? `from ${SOURCE_LABEL[source]}` : "";
}

function ConflictCard({
  definition,
  field,
  application,
  busy,
  run,
  apply,
}: Session & { definition: ServiceField; field: Field }) {
  const language = application.language;
  const [note, setNote] = useState("");
  const [typing, setTyping] = useState(false);
  const [custom, setCustom] = useState("");
  const [error, setError] = useState<string | null>(null);
  const customRef = useRef<HTMLInputElement>(null);
  const id = `conflict-${definition.id}`;
  const currentDocument = field.evidence.findLast((e) => e.document_id && e.value === field.value)?.document_id ?? null;

  async function resolve(choice: "current" | "proposed" | "custom", value?: string) {
    setError(null);
    const failure = await run(id, async () => {
      apply(
        await api.resolveField(application.id, definition.id, {
          choice,
          ...(value !== undefined && { value }),
          ...(note.trim() && { note: note.trim() }),
        }),
      );
    });
    if (failure) setError(failure);
    // The card disappears on success, so keep keyboard focus in the section.
    else document.getElementById("conflicts")?.focus();
  }

  function saveCustom(event: FormEvent) {
    event.preventDefault();
    if (customRef.current?.validity.badInput) {
      setError("Finish the date first.");
      return;
    }
    const result = canonicalValue(definition.type, custom);
    if ("error" in result) setError(result.error);
    else if (!result.value) setError("Type a value first.");
    else void resolve("custom", result.value);
  }

  return (
    <article id={id} aria-labelledby={`${id}-title`} className="space-y-2 rounded-lg border border-amber-300 bg-white p-3">
      <h3 id={`${id}-title`} className="font-semibold">
        <Bilingual text={definition.label} language={language} />
      </h3>
      <dl className="grid gap-2 sm:grid-cols-2">
        <Choice
          term="Current value"
          value={field.value ?? ""}
          detail={origin(application, field.source, currentDocument)}
          language={language}
        />
        {field.proposed && (
          <Choice
            term="New value"
            value={field.proposed.value}
            detail={[
              origin(application, field.proposed.source, field.proposed.document_id),
              formatConfidence(field.proposed.confidence),
            ]
              .filter(Boolean)
              .join(" · ")}
            language={language}
          />
        )}
      </dl>
      <div>
        <label htmlFor={`${id}-note`} className="text-sm text-slate-700">
          Why do they differ? (optional, recorded with your choice)
        </label>
        <input id={`${id}-note`} className="input" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn" disabled={busy !== null} onClick={() => void resolve("current")}>
          Keep current
        </button>
        {field.proposed && (
          <button type="button" className="btn" disabled={busy !== null} onClick={() => void resolve("proposed")}>
            Use new
          </button>
        )}
        <button type="button" className="btn" aria-expanded={typing} onClick={() => setTyping((open) => !open)}>
          Type another
        </button>
      </div>
      {typing && (
        <form onSubmit={saveCustom} noValidate className="space-y-2">
          <label htmlFor={`${id}-custom`} className="text-sm font-medium">
            Correct value
          </label>
          <ValueInput
            id={`${id}-custom`}
            type={definition.type}
            value={custom}
            storedValue=""
            language={language}
            onChange={setCustom}
            inputRef={customRef}
            autoFocus
          />
          <button type="submit" className="btn btn-primary" disabled={busy !== null}>
            Save this value
          </button>
        </form>
      )}
      <ErrorNote message={error} />
    </article>
  );
}

function Choice({
  term,
  value,
  detail,
  language,
}: {
  term: string;
  value: string;
  detail: string;
  language: Application["language"];
}) {
  return (
    <div className="rounded-lg bg-slate-50 p-2">
      <dt className="text-xs font-semibold text-slate-600">{term}</dt>
      <dd>
        <span className="block font-medium break-words whitespace-pre-wrap" lang={langOf(value, language)}>
          {value}
        </span>
        <span className="block text-xs break-all text-slate-600">{detail}</span>
      </dd>
    </div>
  );
}
