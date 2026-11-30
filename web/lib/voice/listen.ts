"use client";

import { ApiError, api, errorMessage } from "../api";
import { BCP47, languageName } from "../format";
import type { Language } from "../types";
import { MAX_RECORDING_MS, SilenceDetector, rms, toWav } from "./audio";
import { openMic, type Mic } from "./mic";

export type ListenResult =
  | { kind: "text"; text: string; engine: string }
  /** Nothing was heard. Nothing was uploaded. */
  | { kind: "silence" }
  /** The caller cancelled. */
  | { kind: "stopped" }
  /** The server answered 503: use the browser instead. */
  | { kind: "server-unavailable" }
  | { kind: "unavailable"; message: string }
  | { kind: "error"; message: string };

export interface Listening {
  result: Promise<ListenResult>;
  /** The speaker is done: use what was heard. */
  finish(): void;
  /** Discard everything. */
  cancel(): void;
  heardSpeech(): boolean;
}

export interface ListenOptions {
  /** "auto" lets the server detect the language. */
  language: Language | "auto";
  /** Name of the server speech-to-text engine, or null to use the browser. */
  server: string | null;
  noSpeechMs: number;
  endSilenceMs?: number;
  /** An already open microphone (server engine only). It is left open afterwards. */
  mic?: Mic | null;
  /** Audio captured while the speaker was cutting in. */
  seed?: Float32Array[] | null;
  onPhase?: (phase: "listening" | "transcribing") => void;
  onPartial?: (text: string) => void;
}

// The Web Speech recognition API is not in TypeScript's DOM library, so declare the part used here.
interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

type RecognitionConstructor = new () => Recognition;

function recognitionConstructor(): RecognitionConstructor | undefined {
  if (typeof window === "undefined") return undefined;
  const w = window as unknown as {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

export function browserCanRecognise(): boolean {
  return Boolean(recognitionConstructor());
}

/** Whether this browser can capture the microphone for a server engine. */
export function canRecord(): boolean {
  return (
    typeof window !== "undefined" &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof AudioContext !== "undefined" &&
    typeof AudioWorkletNode !== "undefined"
  );
}

export function listen(options: ListenOptions): Listening {
  return options.server && canRecord() ? serverListen(options) : browserListen(options);
}

function microphoneError(error: unknown): string {
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") {
    return "Microphone access is blocked. Allow it in the browser, or type your answer.";
  }
  if (name === "NotFoundError") return "No microphone was found. Type your answer instead.";
  return "The microphone could not be started. Type your answer instead.";
}

/** Records one utterance. Resolves to a WAV, or null if no speech was detected. */
function record(
  noSpeechMs: number,
  onStarted: () => void,
  shared?: Mic | null,
  seed?: Float32Array[] | null,
  endSilenceMs?: number,
) {
  const detector = new SilenceDetector(noSpeechMs, Boolean(seed?.length), endSilenceMs);
  const blocks: Float32Array[] = [...(seed ?? [])];
  let mic: Mic | undefined;
  let unsubscribe: (() => void) | undefined;
  let hardStop: ReturnType<typeof setTimeout> | undefined;
  let done = false;
  let settle: (wav: Blob | null) => void;
  let fail: (error: unknown) => void;
  const wav = new Promise<Blob | null>((resolve, reject) => {
    settle = resolve;
    fail = reject;
  });

  function release() {
    clearTimeout(hardStop);
    unsubscribe?.();
    // A shared microphone belongs to the call, which closes it when it ends.
    if (!shared) mic?.close();
  }

  function end(keep: boolean) {
    if (done) return;
    done = true;
    release();
    settle(
      keep && detector.heardSpeech && mic
        ? new Blob([toWav(blocks, mic.rate, detector.speechStartMs)], { type: "audio/wav" })
        : null,
    );
  }

  function attach(opened: Mic) {
    mic = opened;
    unsubscribe = opened.subscribe((data) => {
      if (done) return;
      blocks.push(data);
      const event = detector.push(rms(data), (data.length / opened.rate) * 1000);
      if (event === "end" || event === "limit") end(true);
      else if (event === "timeout") end(false);
    });
    // Hard stop even if audio blocks stop arriving.
    hardStop = setTimeout(() => end(true), MAX_RECORDING_MS);
    onStarted();
  }

  // An open microphone is joined at once, so no words are lost between speaking over and recording.
  if (shared) {
    attach(shared);
  } else {
    openMic()
      .then((opened) => {
        mic = opened;
        if (done) return opened.close();
        attach(opened);
      })
      .catch((error) => {
        if (done) return;
        done = true;
        release();
        fail(error);
      });
  }

  return { wav, finish: () => end(true), cancel: () => end(false), heardSpeech: () => detector.heardSpeech };
}
function serverListen({ language, noSpeechMs, endSilenceMs, onPhase, mic, seed }: ListenOptions): Listening {
  const upload = new AbortController();
  let cancelled = false;
  const recording = record(noSpeechMs, () => onPhase?.("listening"), mic, seed, endSilenceMs);

  async function transcribe(): Promise<ListenResult> {
    let wav: Blob | null;
    try {
      wav = await recording.wav;
    } catch (error) {
      return { kind: "unavailable", message: microphoneError(error) };
    }
    if (cancelled) return { kind: "stopped" };
    if (!wav) return { kind: "silence" };
    onPhase?.("transcribing");
    try {
      const { text, engine } = await api.transcribe(wav, language, upload.signal);
      if (cancelled) return { kind: "stopped" };
      return text.trim() ? { kind: "text", text: text.trim(), engine } : { kind: "silence" };
    } catch (error) {
      if (cancelled) return { kind: "stopped" };
      if (error instanceof ApiError && error.status === 503) return { kind: "server-unavailable" };
      return { kind: "error", message: errorMessage(error) };
    }
  }

  return {
    result: transcribe(),
    finish: recording.finish,
    cancel() {
      cancelled = true;
      recording.cancel();
      upload.abort();
    },
    heardSpeech: recording.heardSpeech,
  };
}

function recognitionFailure(code: string, language: Language): ListenResult | null {
  switch (code) {
    case "aborted":
    case "no-speech":
      return null;
    case "not-allowed":
    case "service-not-allowed":
      return { kind: "unavailable", message: "Microphone or speech access is blocked. Allow it, or type your answer." };
    case "audio-capture":
      return { kind: "unavailable", message: "No microphone was found. Type your answer instead." };
    case "language-not-supported":
      return {
        kind: "unavailable",
        message: `This browser cannot recognise ${languageName(language)} speech. Type your answer instead.`,
      };
    case "network":
      return {
        kind: "error",
        message: "The browser's speech service could not be reached (common in embedded browsers).",
      };
    default:
      return { kind: "error", message: "Voice input failed." };
  }
}

function browserListen({ language: asked, onPhase, onPartial }: ListenOptions): Listening {
  // The browser cannot detect a language. Hindi recognition also catches the names of all three.
  const language: Language = asked === "auto" ? "hi" : asked;
  let recognition: Recognition | undefined;
  let hardStop: ReturnType<typeof setTimeout> | undefined;
  let text = "";
  let failure: ListenResult | null = null;
  let cancelled = false;
  let settle: (result: ListenResult) => void;
  const result = new Promise<ListenResult>((resolve) => {
    settle = (value) => {
      clearTimeout(hardStop);
      resolve(value);
    };
  });

  const Constructor = recognitionConstructor();
  if (!Constructor) {
    settle!({ kind: "unavailable", message: "Voice input is not supported in this browser. Type your answer instead." });
  } else {
    try {
      recognition = new Constructor();
      recognition.lang = BCP47[language];
      recognition.interimResults = true;
      recognition.continuous = false;
      recognition.onresult = (event) => {
        text = Array.from(event.results, (item) => item[0]?.transcript ?? "")
          .join("")
          .trim();
        if (text) onPartial?.(text);
      };
      recognition.onerror = (event) => {
        failure = recognitionFailure(event.error, language);
      };
      recognition.onend = () => {
        if (cancelled) settle({ kind: "stopped" });
        else if (text) settle({ kind: "text", text, engine: "browser" });
        else settle(failure ?? { kind: "silence" });
      };
      recognition.start();
      onPhase?.("listening");
      hardStop = setTimeout(() => recognition?.stop(), MAX_RECORDING_MS);
    } catch {
      settle!({ kind: "unavailable", message: "Voice input could not start. Type your answer instead." });
    }
  }

  return {
    result,
    finish: () => recognition?.stop(),
    cancel() {
      cancelled = true;
      recognition?.abort();
      settle({ kind: "stopped" });
    },
    heardSpeech: () => text !== "",
  };
}
