"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { APPLICATION_STATUS, STAGE_LABEL, languageName } from "@/lib/format";
import { LAST_APPLICATION_KEY, writeStored } from "@/lib/storage";
import type { NextQuestionResult } from "@/lib/types";
import { useApplication, useServices, type Session } from "@/lib/useApplication";
import { useVoiceStatus } from "@/lib/voice/hooks";
import { useCall } from "@/lib/voice/useCall";
import { useHealth } from "../HealthProvider";
import { Badge, Bilingual, ErrorNote } from "../ui";
import { CallPanel } from "./CallPanel";
import { ConflictPanel } from "./ConflictPanel";
import { ConversationPanel } from "./ConversationPanel";
import { DocumentChecklist } from "./DocumentChecklist";
import { FormPanel } from "./FormPanel";
import { ReviewPanel } from "./ReviewPanel";

export function Workspace({ id }: { id: string }) {
  const { application, failure, busy, run, apply, reload, latest, isBusy } = useApplication(id);
  const { services, error: servicesError, reload: reloadServices } = useServices();
  const loadedId = application?.id;
  const { health } = useHealth();
  const voice = useVoiceStatus();
  const [lastTurn, setLastTurn] = useState<NextQuestionResult | null>(null);
  const promptCount = application?.conversation.filter((m) => m.role === "assistant").length ?? 0;
  const call = useCall({ latest, isBusy, run, apply, voice, onTurn: setLastTurn }, promptCount);

  // WhatsApp messages and uploads from elsewhere change the application without this tab knowing.
  // Nothing to watch until the application has loaded; a missing one must not be retried forever.
  const watching = Boolean(application) && (call.active || Boolean(health?.whatsapp?.configured));
  useEffect(() => {
    if (!watching) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible" && !isBusy()) void reload();
    }, 5_000);
    return () => clearInterval(timer);
  }, [watching, reload, isBusy]);

  useEffect(() => {
    if (loadedId) writeStored(LAST_APPLICATION_KEY, loadedId);
  }, [loadedId]);

  const service = services?.find((s) => s.id === application?.service_id);

  if (!application || !service) {
    const problem =
      failure?.message ??
      servicesError ??
      (application && services ? `The API does not offer the service "${application.service_id}".` : null);
    return (
      <div className="mx-auto max-w-xl space-y-3">
        {problem ? (
          <>
            <ErrorNote
              message={problem}
              onRetry={() => {
                void reload();
                void reloadServices();
              }}
            />
            <Link
              className="btn"
              href="/"
              onClick={() => {
                if (failure?.status === 404) writeStored(LAST_APPLICATION_KEY, null);
              }}
            >
              Start a new application
            </Link>
          </>
        ) : (
          <p role="status">Loading your application…</p>
        )}
      </div>
    );
  }

  const session: Session = { application, service, busy, run, apply, latest, isBusy };
  const { progress, conflicts } = application.validation;
  const sections = [
    { id: "call", label: "Call" },
    { id: "chat", label: "Chat" },
    { id: "conflicts", label: conflicts.length ? `Conflicts (${conflicts.length})` : "Conflicts" },
    { id: "form", label: "Form" },
    { id: "documents", label: "Documents" },
    { id: "review", label: "Review" },
  ];

  return (
    <div className="space-y-4">
      <ErrorNote message={failure?.message ?? null} onRetry={() => void reload()} />

      <div className="card space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h1 className="text-xl font-bold">
              <Bilingual text={service.name} language={application.language} />
            </h1>
            <p className="text-xs break-all text-slate-600">
              {application.id} · {languageName(application.language)}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {/* "collecting" also covers conflicts and missing documents, so name the actual stage. */}
            <Badge
              {...APPLICATION_STATUS[application.status]}
              {...(application.status === "collecting" ? { label: STAGE_LABEL[application.stage] } : {})}
            />
            <Link className="btn" href="/">
              New application
            </Link>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Progress label="Required details" done={progress.required_filled} total={progress.required_total} />
          <Progress label="Required documents" done={progress.documents_received} total={progress.documents_required} />
        </div>
      </div>

      <CallPanel application={application} service={service} call={call} />

      <nav aria-label="Sections" className="sticky top-0 z-10 -mx-4 border-b border-slate-200 bg-slate-50 px-4 py-2">
        <ul className="flex flex-wrap gap-1.5">
          {sections.map((section) => (
            <li key={section.id}>
              <a
                href={`#${section.id}`}
                className={`badge py-1.5 ${
                  section.id === "conflicts" && conflicts.length
                    ? "border-amber-500 bg-amber-100 text-amber-950"
                    : "border-slate-300 bg-white text-slate-800"
                }`}
              >
                {section.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:items-start">
        <ConversationPanel
          {...session}
          voice={voice}
          callActive={call.active}
          lastTurn={lastTurn}
          onTurn={(turn) => {
            setLastTurn(turn);
            if (turn.end_call) call.requestEnd();
          }}
        />
        <div className="min-w-0 space-y-4">
          <ConflictPanel {...session} />
          <FormPanel {...session} />
          <DocumentChecklist {...session} />
          <ReviewPanel {...session} />
        </div>
      </div>
    </div>
  );
}

function Progress({ label, done, total }: { label: string; done: number; total: number }) {
  return (
    <label className="block text-sm">
      <span className="flex justify-between gap-2">
        <span>{label}</span>
        <span className="font-semibold">
          {done} of {total}
        </span>
      </span>
      <progress className="h-2 w-full accent-indigo-700" value={done} max={Math.max(total, 1)} />
    </label>
  );
}
