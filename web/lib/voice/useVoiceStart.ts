"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "../api";
import type { Language } from "../types";
import { isEcho } from "./audio";
import { CLOSING_LINE, LANGUAGE_QUESTION, SERVICE_ORDER, SERVICE_QUESTION, matchLanguage, matchService, type ServiceId } from "./choose";
import { useVoiceStatus } from "./hooks";
import { browserCanRecognise, canRecord, listen, type Listening } from "./listen";
import { openMic, type Mic } from "./mic";
import { MAX_VOICE_FAILURES, prepare, speakAloud, stopSpeaking, waitForQuiet } from "./speak";
import { watchForInterruption } from "./useCall";

export type StartPhase = "idle" | "starting" | "speaking" | "listening" | "transcribing" | "creating";

type Sentence = { language: Language; text: string };

export interface VoiceStartState {
  phase: StartPhase;
  /** The question being asked. */
  asked: Sentence[];
  /** What was last heard in reply. */
  heard: string | null;
  notice: string | null;
}

interface ActiveStart {
  controller: AbortController;
  listening: Listening | null;
  mic: Mic | null;
  /** A key pressed on the keypad answers the question being asked. */
  press: ((digit: number) => void) | null;
}

const MAX_ASKS = 3;
const IDLE: VoiceStartState = { phase: "idle", asked: [], heard: null, notice: null };

/** Asks aloud for the language and then the form, hands the answers to `onChosen`, says the closing line, then `onDone`. */
export function useVoiceStart(
  onChosen: (service: ServiceId, language: Language, signal: AbortSignal) => Promise<void>,
  onDone: () => void,
) {
  const voice = useVoiceStatus();
  const [state, setState] = useState<VoiceStartState>(IDLE);
  const sessionRef = useRef<ActiveStart | null>(null);

  const finish = useCallback((notice: string | null) => {
    const session = sessionRef.current;
    if (!session) return;
    sessionRef.current = null;
    session.controller.abort();
    session.listening?.cancel();
    session.mic?.close();
    session.mic = null;
    stopSpeaking();
    setState((now) => ({ ...now, phase: "idle", notice }));
  }, []);

  useEffect(() => () => finish(null), [finish]);

  async function converse(session: ActiveStart) {
    const { signal } = session.controller;
    const current = () => sessionRef.current === session;
    const update = (patch: Partial<VoiceStartState>) => {
      if (current()) setState((now) => ({ ...now, ...patch }));
    };

    const engines = await voice.refresh();
    if (!current()) return;
    let serverStt = canRecord() ? engines.stt : null;
    let serverTts = engines.tts !== null;
    let voiceFailures = 0;
    if (!serverStt && !browserCanRecognise()) {
      finish("There is no speech service and this browser cannot recognise speech.");
      return;
    }
    if (serverStt) {
      try {
        const mic = await openMic();
        if (!current()) return mic.close();
        session.mic = mic;
      } catch {
        // The first turn reports why the microphone cannot be used.
      }
    }

    /** Asks until `match` understands the reply. Resolves to null once the voice start is over. */
    async function ask<T>(
      sentences: Sentence[],
      language: Language | "auto",
      match: (text: string, interrupted: boolean) => T | null,
      keys: T[],
    ) {
      let asks = 0;
      let pressed: T | null = null;
      session.press = (digit) => {
        pressed = keys[digit - 1] ?? null;
        if (pressed === null) return;
        session.listening?.cancel();
        stopSpeaking();
      };
      update({ asked: sentences, heard: null, notice: null });
      while (current() && asks < MAX_ASKS) {
        asks += 1;
        update({ phase: "speaking" });
        const watching = session.mic && serverStt ? watchForInterruption(session.mic, stopSpeaking) : null;
        let started = false;
        for (const sentence of sentences) {
          const result = await speakAloud(sentence.text, sentence.language, serverTts, () => {
            // The echo level is measured from the first sound only.
            if (!started) watching?.playbackStarted();
            started = true;
          });
          if (result.engine === "server" && !result.serverUnavailable) voiceFailures = 0;
          if (result.serverUnavailable && (voiceFailures += 1) >= MAX_VOICE_FAILURES) {
            serverTts = false;
            voice.drop("tts");
          }
          // Interrupted or skipped: leave out the remaining sentences.
          if (result.stopped || !current()) break;
        }
        const seed = watching?.stop() ?? null;
        if (!current()) return null;
        if (pressed !== null) return pressed as T;
        // After an interruption, record at once: waiting would cut off the citizen's words.
        if (!seed) await waitForQuiet(signal);
        if (!current()) return null;

        update({ phase: "starting" });
        session.listening = listen({
          language,
          server: serverStt,
          mic: session.mic,
          seed,
          noSpeechMs: 8_000,
          onPhase: (phase) => update({ phase }),
          onPartial: (heard) => update({ heard }),
        });
        const result = await session.listening.result;
        session.listening = null;
        if (!current()) return null;
        if (pressed !== null) return pressed as T;

        if (result.kind === "text") {
          update({ heard: result.text });
          const echo = seed !== null && isEcho(result.text, sentences.map((s) => s.text).join(" "));
          const choice = echo ? null : match(result.text, seed !== null);
          if (choice !== null) return choice;
          update({ notice: "That was not clear. Please say it again." });
        } else if (result.kind === "silence") {
          update({ notice: "Nothing was heard. Please say it again." });
        } else if (result.kind === "error") {
          update({ notice: `${result.message} Please say it again.` });
        } else if (result.kind === "unavailable") {
          finish(result.message);
          return null;
        } else if (result.kind === "server-unavailable") {
          serverStt = null;
          session.mic?.close();
          session.mic = null;
          voice.drop("stt");
          if (!browserCanRecognise()) {
            finish("The speech service is unavailable and this browser has no fallback.");
            return null;
          }
          asks -= 1;
        }
        // "stopped" (Done speaking before any words) simply asks again.
      }
      if (current()) finish("Sorry, that could not be understood. Please call again.");
      return null;
    }

    const language = await ask(LANGUAGE_QUESTION, "auto", matchLanguage, ["en", "hi", "mr"] as Language[]);
    if (language && serverTts) prepare(CLOSING_LINE[language], language).catch(() => {});
    if (!language) return;
    const service = await ask([{ language, text: SERVICE_QUESTION[language] }], language, matchService, SERVICE_ORDER);
    session.press = null;
    if (!service) return;

    // The workspace opens its own microphone.
    session.mic?.close();
    session.mic = null;
    update({ phase: "creating", notice: null });
    await onChosen(service, language, signal);
    if (!current()) return;
    const closing = { language, text: CLOSING_LINE[language] };
    update({ phase: "speaking", asked: [closing], heard: null });
    await speakAloud(closing.text, language, serverTts);
    if (!current()) return;
    // The conversation takes over from here.
    finish(null);
    onDone();
  }

  function start() {
    if (sessionRef.current) return;
    const session: ActiveStart = { controller: new AbortController(), listening: null, mic: null, press: null };
    sessionRef.current = session;
    setState({ ...IDLE, phase: "starting" });
    converse(session).catch((error) => {
      if (sessionRef.current === session) finish(errorMessage(error));
    });
  }

  return {
    ...state,
    active: state.phase !== "idle",
    start,
    end: () => finish(null),
    press: (digit: number) => sessionRef.current?.press?.(digit),
    /** While speaking: stop talking and listen. While listening: the citizen has finished. */
    skip: () => {
      if (sessionRef.current?.listening) sessionRef.current.listening.finish();
      else stopSpeaking();
    },
  };
}

export type VoiceStart = ReturnType<typeof useVoiceStart>;
