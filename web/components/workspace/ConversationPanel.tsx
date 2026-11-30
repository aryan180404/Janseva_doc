"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { fieldLabel, langOf } from "@/lib/format";
import { SPEAK_REPLIES_KEY, useStored, writeStored } from "@/lib/storage";
import type { NextQuestionResult, Stage } from "@/lib/types";
import type { Session } from "@/lib/useApplication";
import { useDictation, type Voice } from "@/lib/voice/hooks";
import { speakAloud, stopSpeaking } from "@/lib/voice/speak";
import { ErrorNote } from "../ui";

const STAGE_HINT: Partial<Record<Stage, string>> = {
  resolving: "Say which value is right: the current one, the new one, or the correct one.",
  documents: "Add the document asked for, or say “later”.",
  review: "Say yes to confirm, or say what to change.",
  confirmed: "The application is confirmed.",
};

export function ConversationPanel({
  application,
  service,
  busy,
  run,
  apply,
  voice,
  callActive,
  lastTurn,
  onTurn,
}: Session & {
  voice: Voice;
  callActive: boolean;
  lastTurn: NextQuestionResult | null;
  onTurn: (turn: NextQuestionResult) => void;
}) {
  const language = application.language;
  const [text, setText] = useState("");
  const [fromVoice, setFromVoice] = useState(false);
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const baseTextRef = useRef("");
  const logRef = useRef<HTMLDivElement>(null);
  const speakReplies = useStored(SPEAK_REPLIES_KEY) === "1";

  const onTranscript = useCallback((transcript: string) => {
    const base = baseTextRef.current;
    setText(base ? `${base} ${transcript}` : transcript);
    setFromVoice(true);
  }, []);
  const dictation = useDictation(language, voice, onTranscript);
  const dictating = dictation.phase !== "idle";

  const { cancel } = dictation;
  useEffect(() => {
    if (callActive) cancel();
  }, [callActive, cancel]);

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [application.conversation.length, sending]);

  useEffect(() => stopSpeaking, []);

  const prompts = application.conversation.filter((m) => m.role === "assistant");
  const lastReply = prompts.at(-1);
  const pendingField = service.fields.find((f) => f.id === application.pending_field_id);
  const useServerVoice = voice.tts !== null;
  // The call speaks for itself, and nothing may play while the microphone is open.
  const quiet = !callActive && !dictating;

  const spokenCount = useRef(prompts.length);
  useEffect(() => {
    const isNew = prompts.length > spokenCount.current;
    spokenCount.current = prompts.length;
    if (isNew && speakReplies && quiet && lastReply) void speakAloud(lastReply.text, language, useServerVoice);
  }, [prompts.length, speakReplies, quiet, lastReply, language, useServerVoice]);

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    const message = text.trim();
    if (!message || busy || dictating) return;
    setSending(message);
    setText("");
    setError(null);
    stopSpeaking();
    const failure = await run("chat", async () => {
      const turn = await api.nextQuestion(application.id, message, fromVoice ? "voice" : "text");
      apply(turn.application);
      onTurn(turn);
    });
    setSending(null);
    if (failure) {
      setError(failure);
      setText((current) => current || message);
    } else {
      setFromVoice(false);
    }
  }

  function toggleMicrophone() {
    if (dictating) {
      dictation.stop();
      return;
    }
    baseTextRef.current = text.trim();
    void dictation.start();
  }

  return (
    <section
      id="chat"
      tabIndex={-1}
      aria-labelledby="chat-heading"
      className="card flex flex-col gap-3 lg:sticky lg:top-14 lg:h-[calc(100vh-4.5rem)] lg:min-h-[36rem]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="chat-heading" className="text-lg font-semibold">
          Conversation
        </h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              className="size-4"
              checked={speakReplies}
              onChange={(e) => {
                writeStored(SPEAK_REPLIES_KEY, e.target.checked ? "1" : null);
                if (!e.target.checked) stopSpeaking();
              }}
            />
            Read replies aloud
          </label>
          <button
            type="button"
            className="btn"
            disabled={!lastReply || !quiet}
            onClick={() => lastReply && void speakAloud(lastReply.text, language, useServerVoice)}
          >
            Play last reply
          </button>
        </div>
      </div>

      <div
        ref={logRef}
        role="log"
        aria-label="Conversation messages"
        tabIndex={0}
        className="h-72 space-y-2 overflow-y-auto rounded-lg border border-slate-200 p-2 lg:h-auto lg:min-h-0 lg:flex-1"
      >
        {application.conversation.map((message, index) => (
          <Bubble key={index} mine={message.role === "citizen"} text={message.text} lang={langOf(message.text, language)} />
        ))}
        {sending && (
          <>
            <Bubble mine text={sending} lang={langOf(sending, language)} />
            <p className="text-sm text-slate-600">Reading your answer…</p>
          </>
        )}
      </div>

      {lastTurn && (
        <div role="status" className="text-xs text-slate-700">
          <p>
            {lastTurn.extracted.length ? "Updated: " : "No form fields changed."}
            {lastTurn.extracted.map((id, index) => (
              <span key={id}>
                {index > 0 && ", "}
                <a className="link" href={`#field-${id}`}>
                  {fieldLabel(service, id, "en")}
                </a>
              </span>
            ))}
          </p>
        </div>
      )}

      {application.validation.conflicts.length > 0 && (
        <p className="alert-warn">
          Two values disagree.{" "}
          <a className="link" href="#conflicts">
            Choose which is right
          </a>
          , or answer here.
        </p>
      )}

      <ErrorNote message={error} />

      <form onSubmit={submit} className="space-y-2">
        <label htmlFor="chat-input" className="block text-sm font-medium">
          Your message
          <span className="block font-normal text-slate-600">
            {STAGE_HINT[application.stage] ??
              (pendingField && (
                <>
                  Now asking: <span lang={language}>{pendingField.question[language]}</span>
                </>
              ))}
          </span>
        </label>
        <textarea
          id="chat-input"
          className="input"
          rows={2}
          value={text}
          lang={text ? langOf(text, language) : language}
          aria-describedby="chat-hint"
          onChange={(e) => {
            setText(e.target.value);
            if (!e.target.value) setFromVoice(false);
          }}
          onKeyDown={(e) => {
            // Enter sends, Shift+Enter adds a line. Ignore Enter while an input method is composing.
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void submit();
            }
          }}
        />
        <div className="flex gap-2">
          <button
            type="button"
            className={`btn ${dictating ? "btn-danger" : ""}`}
            aria-pressed={dictating}
            disabled={!dictation.available || callActive || sending !== null}
            onClick={toggleMicrophone}
          >
            <MicrophoneIcon />
            {dictating ? "Stop" : "Push to talk"}
          </button>
          <button type="submit" className="btn btn-primary ml-auto" disabled={!text.trim() || busy !== null || dictating}>
            {sending ? "Sending…" : "Send"}
          </button>
        </div>
        <p role="status" className="text-sm text-amber-900 empty:sr-only">
          {dictation.phase === "listening"
              ? "Listening… check the words in the box, then send."
              : dictation.phase === "transcribing"
                ? "Writing down what you said…"
                : dictation.message}
        </p>
        <p id="chat-hint" className="text-xs text-slate-600">
          Enter sends, Shift+Enter adds a line.
        </p>
      </form>
    </section>
  );
}

function Bubble({ mine, text, lang }: { mine: boolean; text: string; lang: string }) {
  return (
    <div
      className={`w-fit max-w-[85%] rounded-lg px-3 py-2 text-sm break-words whitespace-pre-wrap ${
        mine ? "ml-auto bg-indigo-700 text-white" : "bg-slate-100 text-slate-900"
      }`}
    >
      <span className="sr-only">{mine ? "You: " : "Assistant: "}</span>
      <span lang={lang}>{text}</span>
    </div>
  );
}

function MicrophoneIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  );
}
