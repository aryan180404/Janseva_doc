"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api } from "../api";
import type { Language } from "../types";
import { browserCanRecognise, canRecord, listen, type Listening } from "./listen";
import { waitForQuiet } from "./speak";

export interface ServerEngines {
  stt: string | null;
  tts: string | null;
}

const NONE: ServerEngines = { stt: null, tts: null };

/** Which server speech engines /voice/status reports. Null means: use the browser. */
export function useVoiceStatus() {
  const [engines, setEngines] = useState<ServerEngines>(NONE);

  const refresh = useCallback(async (): Promise<ServerEngines> => {
    let next = NONE;
    try {
      const status = await api.voiceStatus();
      next = { stt: status.stt.engine, tts: status.tts.engine };
    } catch {
      // No voice endpoints: the browser does both.
    }
    setEngines(next);
    return next;
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const drop = useCallback((kind: keyof ServerEngines) => setEngines((now) => ({ ...now, [kind]: null })), []);

  return { ...engines, refresh, drop };
}

export type Voice = ReturnType<typeof useVoiceStatus>;

const noSubscription = () => () => {};

/** What this browser can do. The server snapshot assumes support to avoid a flash of warnings. */
export function useBrowserVoiceSupport() {
  const recognition = useSyncExternalStore(noSubscription, browserCanRecognise, () => true);
  const recording = useSyncExternalStore(noSubscription, canRecord, () => true);
  return { recognition, recording };
}

/** Push-to-talk: one utterance, handed back as text for the citizen to check before sending. */
export function useDictation(language: Language, voice: Voice, onText: (text: string) => void) {
  const [phase, setPhase] = useState<"idle" | "listening" | "transcribing">("idle");
  const [message, setMessage] = useState<string | null>(null);
  const session = useRef<{ controller: AbortController; listening: Listening | null } | null>(null);
  const support = useBrowserVoiceSupport();
  const server = support.recording ? voice.stt : null;

  const cancel = useCallback(() => {
    session.current?.controller.abort();
    session.current?.listening?.cancel();
    session.current = null;
    setPhase("idle");
  }, []);

  useEffect(() => cancel, [cancel]);

  async function start() {
    cancel();
    setMessage(null);
    const mine: NonNullable<typeof session.current> = { controller: new AbortController(), listening: null };
    session.current = mine;
    setPhase("listening");
    await waitForQuiet(mine.controller.signal);
    if (session.current !== mine) return;

    mine.listening = listen({
      language,
      server,
      noSpeechMs: 8_000,
      onPartial: onText,
      onPhase: (next) => session.current === mine && setPhase(next),
    });
    const result = await mine.listening.result;
    if (session.current !== mine) return;
    session.current = null;
    setPhase("idle");

    if (result.kind === "text") onText(result.text);
    else if (result.kind === "silence") setMessage("No speech was heard. Try again, or type your answer.");
    else if (result.kind === "server-unavailable") {
      voice.drop("stt");
      setMessage("The speech service is unavailable. Press Speak again to use the browser, or type.");
    } else if (result.kind === "unavailable" || result.kind === "error") setMessage(result.message);
  }

  return {
    phase,
    message,
    available: Boolean(server) || support.recognition,
    engine: server ?? (support.recognition ? "browser" : null),
    start,
    stop: () => (session.current?.listening ? session.current.listening.finish() : cancel()),
    cancel,
  };
}
