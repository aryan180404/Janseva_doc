"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { addSampleDocument, allowedExtensions, storeDocument } from "@/lib/documents";
import { COPY, display, fieldLabel, type FlowCopy } from "@/lib/flow/copy";
import { canonicalValue, langOf } from "@/lib/format";
import type { Application, Language, Sample, Service, ServiceDocument, ServiceField } from "@/lib/types";
import type { Run } from "@/lib/useApplication";
import { TrafficLights } from "./Desktop";
import { Icon } from "./Icon";

interface Props {
  application: Application;
  service: Service;
  busy: string | null;
  run: Run;
  isBusy: () => boolean;
  english: Record<string, { of: string; text: string }>;
  apply: (next: Application) => void;
  callActive: boolean;
  onSubmit: () => void;
  submitError: string | null;
}

/** The form the caller watches being filled in while they talk. */
export function Dashboard(props: Props) {
  const { application, service, busy } = props;
  const language = application.language;
  const copy = COPY[language];
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => headingRef.current?.focus({ preventScroll: true }), []);

  const { progress, conflicts, missing_documents, missing_fields, errors, ready } = application.validation;
  const detailsDone = missing_fields.length === 0 && errors.length === 0;
  const steps = [
    {
      key: "details",
      label: copy.details,
      value: `${progress.required_filled}/${progress.required_total}`,
      state: detailsDone ? "done" : "now",
    },
    {
      key: "documents",
      label: copy.documents,
      value: `${progress.documents_received}/${progress.documents_required}`,
      state: !missing_documents.length ? "done" : detailsDone ? "now" : "next",
    },
    {
      key: "check",
      label: copy.check,
      value: conflicts.length ? String(conflicts.length) : "",
      state: conflicts.length ? "now" : ready ? "done" : "next",
    },
    { key: "submit", label: copy.submit, value: "", state: ready && !conflicts.length ? "now" : "next" },
  ];

  return (
    <div className="os-window jv-dash">
      <header className="jv-dash-head">
        <TrafficLights />
        <h1 ref={headingRef} tabIndex={-1} lang={language}>
          {service.name[language]}
        </h1>
      </header>
      <ol className="jv-steps" lang={language}>
        {steps.map((step) => (
          <li key={step.key} data-state={step.state} aria-current={step.state === "now" ? "step" : undefined}>
            <span className="jv-step-label">
              {step.label}
              {language !== "en" && (
                <span className="jv-en" lang="en">
                  {COPY.en[step.key as "details" | "documents" | "check" | "submit"]}
                </span>
              )}
            </span>
            <span className="jv-step-pill">
              {step.state === "done" ? <Icon name="check" size={18} /> : null}
              {step.value}
            </span>
          </li>
        ))}
      </ol>

        <section className="jv-sheet" aria-label={copy.details} lang={language}>
          {conflicts.length > 0 && (
            <p className="jv-mismatch" role="alert">
              <Icon name="alert" size={24} />
              {conflicts.length === 1
                ? copy.mismatchOne
                : copy.mismatchMany.replace("{count}", String(conflicts.length))}
            </p>
          )}
          <dl className="jv-fields">
            {service.fields.map((spec) => (
              <FieldItem key={spec.id} spec={spec} copy={copy} {...props} />
            ))}
          </dl>

          <div id="documents" className="jv-documents">
            {service.documents.map((document) => (
              <DocumentSlot key={document.id} document={document} copy={copy} {...props} />
            ))}
          </div>

          <div className="jv-submit">
            <p>{ready && !conflicts.length ? copy.readyToSubmit : copy.stillMissing}</p>
            <button
              type="button"
              className="jv-primary"
              disabled={!ready || conflicts.length > 0 || busy === "submit"}
              onClick={props.onSubmit}
            >
              {busy === "submit" ? copy.submitting : copy.submitAction}
            </button>
            {props.submitError && (
              <p className="jv-error" role="alert">
                {props.submitError}
              </p>
            )}
          </div>
        </section>
    </div>
  );
}

function FieldItem({ spec, copy, application, busy, run, isBusy, english, apply, callActive }: Props & { spec: ServiceField; copy: FlowCopy }) {
  const language = application.language;
  const field = application.fields[spec.id];
  const asking = application.pending_field_id === spec.id && field.status !== "needs_confirmation";
  const conflict = field.status === "needs_confirmation" && field.proposed ? field.proposed : null;
  const firstConflict = conflict !== null && application.validation.conflicts[0] === spec.id;
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const itemRef = useRef<HTMLDivElement>(null);
  // A family of n has n-1 members besides the head.
  const members = Number(application.fields.family_members_count?.value ?? 0) - 1;
  const names = (field.value ?? "").split(/[,;\n]|\s(?:and|और|आणि|व|तथा)\s/i).map((n) => n.trim()).filter(Boolean);
  const alone = spec.id === "family_member_names" && members === 0;
  const wide = spec.type === "textarea" || Boolean(conflict) || editing;

  // Follow the conversation down the form.
  useEffect(() => {
    if ((asking && callActive) || firstConflict) itemRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [asking, callActive, firstConflict]);

  async function act(task: () => Promise<Application>) {
    setError(null);
    while (isBusy()) await new Promise((resolve) => setTimeout(resolve, 100));
    const failure = await run(`field:${spec.id}`, async () => apply(await task()));
    setError(failure);
    return failure === null;
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const raw = String(new FormData(event.currentTarget).get("value") ?? "");
    const checked = canonicalValue(spec.type, raw);
    if ("error" in checked) return setError(checked.error);
    if (await act(() => api.patchFields(application.id, { [spec.id]: checked.value }))) setEditing(false);
  }

  const spelled = field.english ?? (english[spec.id]?.of === field.value ? english[spec.id].text : "");
  const otherLabel = language === "en" ? null : fieldLabel(spec, "en");
  if (alone) return null;
  const state = conflict ? "conflict" : asking ? "asking" : field.value ? "filled" : "empty";
  return (
    <div ref={itemRef} className="jv-field" data-state={state} data-wide={wide || undefined}>
      <dt>
        <span>
          {fieldLabel(spec, language)}
          {otherLabel && (
            <span className="jv-en" lang="en">
              {otherLabel}
            </span>
          )}
        </span>
        {asking && <span className="jv-asking">{copy.asking}</span>}
      </dt>
      <dd>
        {editing ? (
          <form className="jv-edit" onSubmit={(event) => void save(event)}>
            <input
              name="value"
              aria-label={fieldLabel(spec, language)}
              // One line only: without this, the lines of an address would run together.
              defaultValue={(field.value ?? "").replace(/\s*\n\s*/g, ", ")}
              type={spec.type === "date" ? "date" : "text"}
              inputMode={["number", "phone", "pincode"].includes(spec.type) ? "numeric" : undefined}
              autoFocus
            />
            <button type="submit" className="jv-chip jv-chip-dark" disabled={busy === `field:${spec.id}`}>
              {copy.save}
            </button>
            <button
              type="button"
              className="jv-chip"
              onClick={() => {
                setEditing(false);
                setError(null);
              }}
            >
              {copy.cancel}
            </button>
          </form>
        ) : conflict ? (
          <div className="jv-choices">
            <button
              type="button"
              disabled={busy === `field:${spec.id}`}
              onClick={() => void act(() => api.resolveField(application.id, spec.id, { choice: "current" }))}
            >
              <span>{copy.youSaid}</span>
              {display(field.value ?? "", spec, language)}
            </button>
            <button
              type="button"
              disabled={busy === `field:${spec.id}`}
              onClick={() => void act(() => api.resolveField(application.id, spec.id, { choice: "proposed" }))}
            >
              <span>{copy.documentSays}</span>
              {display(conflict.value, spec, language)}
            </button>
            <button type="button" className="jv-quiet" onClick={() => setEditing(true)}>
              {copy.typeIt}
            </button>
          </div>
        ) : spec.id === "family_member_names" && members > 0 ? (
          <>
          <ol className="jv-members">
            {Array.from({ length: Math.max(members, names.length) }, (_, i) => (
              <li key={i} data-now={(asking && i === names.length) || undefined}>
                <span>
                  {copy.member} {i + 1}
                </span>
                {names[i] ? <b className="jv-value">{names[i]}</b> : <span className="jv-blank" />}
              </li>
            ))}
          </ol>
          {spelled && (
            <span className="jv-en jv-en-names" lang="en">
              {spelled}
            </span>
          )}
          <button type="button" className="jv-quiet" onClick={() => setEditing(true)} aria-label={`${names.length ? copy.edit : copy.typeField}: ${fieldLabel(spec, language)}`}>
            {names.length ? copy.edit : copy.typeField}
          </button>
          </>
        ) : field.value ? (
          <>
            <span key={field.value} className="jv-value">
              {display(field.value, spec, language)}
              {spelled ? (
                <span className="jv-en" lang="en">
                  {spelled}
                </span>
              ) : language !== "en" && spec.type === "date" ? (
                <span className="jv-en" lang="en">
                  {display(field.value, spec, "en")}
                </span>
              ) : null}
            </span>
            <button type="button" className="jv-quiet jv-change" onClick={() => setEditing(true)} aria-label={`${copy.edit}: ${fieldLabel(spec, language)}`}>
              {copy.edit}
            </button>
          </>
        ) : (
          <>
            <span className="jv-blank" />
            <button type="button" className="jv-quiet" onClick={() => setEditing(true)} aria-label={`${copy.typeField}: ${fieldLabel(spec, language)}`}>
              {copy.typeField}
            </button>
          </>
        )}
        {error && (
          <p className="jv-error" role="alert">
            {error}
          </p>
        )}
      </dd>
    </div>
  );
}

function DocumentSlot({
  document,
  copy,
  application,
  service,
  busy,
  run,
  isBusy,
  apply,
}: Props & { document: ServiceDocument; copy: FlowCopy }) {
  const language: Language = application.language;
  const inputRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [samples, setSamples] = useState<Sample[]>([]);
  const stored = application.documents.findLast((d) => d.document_type === document.id && d.status !== "failed");
  const key = `document:${document.id}`;
  const [waiting, setWaiting] = useState(false);
  const working = waiting || busy === key;
  const photo = document.id === "photograph";
  const imageId = stored?.mime_type.startsWith("image/") ? stored.id : null;
  const [picture, setPicture] = useState<string | null>(null);

  useEffect(() => {
    if (!imageId) return;
    let url: string | null = null;
    let gone = false;
    api.documentFile(application.id, imageId).then(
      (blob) => {
        if (gone) return;
        url = URL.createObjectURL(blob);
        setPicture(url);
      },
      () => {},
    );
    return () => {
      gone = true;
      setPicture(null);
      if (url) URL.revokeObjectURL(url);
    };
  }, [application.id, imageId]);

  useEffect(() => {
    // Samples are a convenience: without them, uploading still works.
    api.samples().then(setSamples, () => {});
  }, []);

  async function add(task: (keep: (next: Application) => void) => Promise<string>) {
    setError(null);
    setWaiting(true);
    // The conversation may be in the middle of an answer: go straight after it.
    while (isBusy()) await new Promise((resolve) => setTimeout(resolve, 100));
    setWaiting(false);
    setError(
      await run(key, async () => {
        const previous = stored;
        let newest = application;
        await task((next) => {
          newest = next;
          apply(next);
        });
        // A replacement takes the place of the earlier file; choosing the same file again changes nothing.
        const replaced = newest.documents.some((d) => !application.documents.some((old) => old.id === d.id));
        if (previous && replaced) apply(await api.deleteDocument(application.id, previous.id));
      }),
    );
  }

  return (
    <div className="jv-slot" data-added={stored ? true : undefined}>
      <span className="jv-slot-picture">
        {stored && stored.mime_type.startsWith("image/") ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={picture ?? undefined} alt="" hidden={!picture} />
        ) : (
          <Icon name={stored ? "check" : photo ? "person" : "file"} size={30} />
        )}
      </span>
      <div className="jv-slot-text">
        <h2>
          {document.label[language]}
          {language !== "en" && (
            <span className="jv-en" lang="en">
              {document.label.en}
            </span>
          )}
        </h2>
        {working ? (
          <p role="status">{copy.reading}</p>
        ) : stored ? (
          <p>
            {copy.added}: {stored.filename}
          </p>
        ) : null}
        <div className="jv-slot-actions">
          <button type="button" className="jv-chip jv-chip-dark" disabled={working} onClick={() => inputRef.current?.click()}>
            {stored ? copy.replace : copy.addFile}
          </button>
          {!stored &&
            samples
              .filter((s) => s.document_type === document.id)
              .map((sample, index, all) => (
                <button
                  key={sample.id}
                  type="button"
                  className="jv-chip"
                  title={sample.label}
                  disabled={working}
                  onClick={() => void add((keep) => addSampleDocument(application, service, sample, keep))}
                >
                  {copy.useSample}
                  {all.length > 1 ? ` ${index + 1}` : ""}
                </button>
              ))}
        </div>
        {error && (
          <p className="jv-error" role="alert">
            {error}
          </p>
        )}
      </div>
      <input
        ref={inputRef}
        type="file"
        hidden
        accept={allowedExtensions(document.id).join(",")}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void add((keep) => storeDocument(application, service, document.id, file, keep));
        }}
      />
    </div>
  );
}
