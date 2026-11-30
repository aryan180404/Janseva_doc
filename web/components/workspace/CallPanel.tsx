"use client";

import type { ReactNode } from "react";
import { STAGE_LABEL, langOf } from "@/lib/format";
import type { Application, Service } from "@/lib/types";
import type { Call, CallPhase } from "@/lib/voice/useCall";
import { ErrorNote } from "../ui";
import { FilledDetails } from "./FilledDetails";

const PHASE_LABEL: Record<CallPhase, string> = {
  idle: "Not on a call.",
  starting: "Getting the microphone ready…",
  speaking: "The assistant is speaking.",
  listening: "Listening. Speak now.",
  transcribing: "Writing down what you said…",
  thinking: "Understanding your answer…",
};

export function CallPanel({ application, service, call }: { application: Application; service: Service; call: Call }) {
  const language = application.language;
  const prompt = application.conversation.findLast((m) => m.role === "assistant");

  return (
    <section id="call" tabIndex={-1} aria-labelledby="call-heading" className="card space-y-3 border-2 border-indigo-600">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 id="call-heading" className="text-xl font-bold">
            Call mode
          </h2>
          <p className="text-sm text-slate-700">
            Do the whole application by talking, as on a phone call.
          </p>
        </div>
        {/* One button that changes label, so keyboard focus stays put. */}
        <button
          type="button"
          className={`btn ${call.active ? "btn-danger" : "btn-primary"}`}
          onClick={call.active ? call.end : call.start}
        >
          {call.active ? "End call" : "Start call"}
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <p role="status" className="flex items-center gap-2 font-semibold">
          <span
            aria-hidden="true"
            className={`size-3 shrink-0 rounded-full ${
              call.phase === "listening"
                ? "bg-red-600 motion-safe:animate-pulse"
                : call.active
                  ? "bg-indigo-600"
                  : "bg-slate-300"
            }`}
          />
          {PHASE_LABEL[call.phase]}
        </p>
        {call.phase === "speaking" && (
          <button type="button" className="btn" onClick={call.skip}>
            Skip speech
          </button>
        )}
        {call.phase === "listening" && (
          <button type="button" className="btn" onClick={call.skip}>
            Done speaking
          </button>
        )}
      </div>

      <ErrorNote message={call.notice} />

      <FilledDetails application={application} service={service} active={call.active} />

      <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-2">
        <Item term="Stage">{STAGE_LABEL[application.stage] ?? application.stage}</Item>
        <Item term="Last heard">
          {call.transcript ? <span lang={langOf(call.transcript, language)}>{call.transcript}</span> : "Nothing yet"}
        </Item>
        <div className="sm:col-span-2">
          <Item term="Assistant">
            {prompt ? <span lang={langOf(prompt.text, language)}>{prompt.text}</span> : "Nothing yet"}
          </Item>
        </div>
      </dl>
    </section>
  );
}

function Item({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-semibold text-slate-600">{term}</dt>
      <dd className="break-words whitespace-pre-wrap">{children}</dd>
    </div>
  );
}
