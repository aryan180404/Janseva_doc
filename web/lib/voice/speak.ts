"use client";

import { ApiError, api } from "../api";
import { BCP47 } from "../format";
import type { Language } from "../types";

/** Pause between the end of playback and opening the microphone, so the echo is not recorded. */
const MIC_DELAY_MS = 180;
/** A little quicker than the recorded voice; the pitch is kept. */
const RATE = 1.16;
let volume = 1;
let playing: HTMLAudioElement | null = null;

/** Speaker off is a quiet earpiece level, not silence. */
export function setSpeaker(on: boolean): void {
  volume = on ? 1 : 0.35;
  if (playing) playing.volume = volume;
}

const ready = new Map<string, Promise<Blob>>();

/** Fetches audio that is about to be spoken, so it starts without a wait. */
export function prepare(text: string, language: Language): Promise<Blob> {
  const key = `${language}:${text}`;
  let audio = ready.get(key);
  if (!audio) {
    audio = api.synthesize(text, language);
    ready.set(key, audio);
    audio.catch(() => ready.delete(key));
    if (ready.size > 40) ready.delete(ready.keys().next().value!);
  }
  return audio;
}

/** One failure may be momentary. After this many in a row the browser's voice takes over for the call. */
export const MAX_VOICE_FAILURES = 2;

export type SpeakResult = { engine: string | null; stopped: boolean; serverUnavailable: boolean };

let current: AbortController | null = null;
let quietSince = 0;

function synthesis(): SpeechSynthesis | null {
  return typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;
}

export function stopSpeaking(): void {
  if (current) quietSince = Date.now();
  current?.abort();
  current = null;
  synthesis()?.cancel();
}

export function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", done);
      resolve();
    };
    const timer = setTimeout(done, ms);
    signal?.addEventListener("abort", done);
  });
}

/** Call before opening the microphone: stops playback and waits out the short delay. */
export async function waitForQuiet(signal?: AbortSignal): Promise<void> {
  stopSpeaking();
  const wait = quietSince + MIC_DELAY_MS - Date.now();
  if (wait > 0) await delay(wait, signal);
}

/** Reads text aloud with the server voice, falling back to the browser. Resolves when playback ends. */
export async function speakAloud(
  text: string,
  language: Language,
  useServer: boolean,
  onStart?: () => void,
): Promise<SpeakResult> {
  stopSpeaking();
  const controller = new AbortController();
  current = controller;
  const { signal } = controller;
  let serverUnavailable = false;
  let engine: string | null = null;
  // What the server voice has not said yet: the browser says it if the server fails part way.
  let rest = text;
  try {
    if (useServer) {
      try {
        // The first sentence is short and often already known, so speech starts sooner; the rest loads meanwhile.
        const parts = spokenParts(text);
        let begin = onStart;
        for (const [i, part] of parts.entries()) {
          const audio = prepare(part, language);
          if (i + 1 < parts.length) prepare(parts[i + 1], language).catch(() => {});
          const blob = await raceAbort(audio, signal);
          if (!blob || signal.aborted) break;
          await play(blob, signal, begin);
          begin = undefined;
          engine = "server";
          rest = parts.slice(i + 1).join(" ");
        }
      } catch (error) {
        serverUnavailable = !signal.aborted && error instanceof ApiError && error.status === 503;
      }
    }
    if (rest && !signal.aborted && (await browserSpeak(rest, language, signal, engine ? undefined : onStart))) {
      engine ??= "browser";
    }
  } finally {
    quietSince = Date.now();
    if (current === controller) current = null;
  }
  return { engine, stopped: signal.aborted, serverUnavailable };
}

/** Resolves to null as soon as the caller interrupts. */
function raceAbort<T>(task: Promise<T>, signal: AbortSignal): Promise<T | null> {
  if (signal.aborted) return Promise.resolve(null);
  return new Promise((resolve, reject) => {
    signal.addEventListener("abort", () => resolve(null), { once: true });
    task.then(resolve, reject);
  });
}

function play(blob: Blob, signal: AbortSignal, onStart?: () => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.playbackRate = RATE;
    audio.volume = volume;
    playing = audio;
    const done = (error?: unknown) => {
      audio.onended = null;
      audio.onerror = null;
      signal.removeEventListener("abort", abort);
      audio.pause();
      if (playing === audio) playing = null;
      URL.revokeObjectURL(url);
      if (error) reject(error);
      else resolve();
    };
    const abort = () => done();
    signal.addEventListener("abort", abort);
    if (onStart) audio.addEventListener("playing", onStart, { once: true });
    audio.onended = () => done();
    audio.onerror = () => done(new Error("The audio could not be played."));
    audio.play().catch(done);
  });
}

function findVoice(language: Language): SpeechSynthesisVoice | undefined {
  const voices = synthesis()?.getVoices() ?? [];
  // Neural voices ("... Online (Natural)" in Edge, "Google ..." in Chrome) sound far less robotic
  // than the basic system voice that is usually listed first.
  const quality = (v: SpeechSynthesisVoice) => (/natural|neural/i.test(v.name) ? 3 : /online|google/i.test(v.name) ? 2 : 1);
  const match = (prefix: string) =>
    voices
      .filter((v) => v.lang.toLowerCase().replace("_", "-").startsWith(prefix))
      .sort((a, b) => quality(b) - quality(a))[0];
  // A Hindi voice can read Marathi's Devanagari when no Marathi voice is installed.
  return match(BCP47[language].toLowerCase()) ?? match(language) ?? (language === "mr" ? match("hi") : undefined);
}

/** Some browsers cut off long utterances, so speak a sentence or two at a time. */
/** A short opening ("Got it.") on its own, then the rest in larger pieces. */
export function spokenParts(text: string): string[] {
  const all = text.split(/(?<=[.!?।])\s+/).filter((part) => part.trim());
  if (all.length < 2 || all[0].length > 45) return group(all);
  return [all[0], ...group(all.slice(1))];
}

function group(all: string[]): string[] {
  const parts: string[] = [];
  for (const sentence of all) {
    const last = parts.length - 1;
    if (last >= 0 && parts[last].length + sentence.length < 220) parts[last] += ` ${sentence}`;
    else parts.push(sentence);
  }
  return parts;
}

function sentences(text: string): string[] {
  const parts: string[] = [];
  for (const sentence of text.split(/(?<=[.!?।,;\n])\s+/)) {
    const last = parts.length - 1;
    if (last >= 0 && parts[last].length + sentence.length < 160) parts[last] += ` ${sentence}`;
    else parts.push(sentence);
  }
  return parts.filter((part) => part.trim());
}

async function browserSpeak(
  text: string,
  language: Language,
  signal: AbortSignal,
  onStart?: () => void,
): Promise<boolean> {
  let spoke = false;
  // Only the first sentence marks the start of playback.
  let pending = onStart;
  const began = () => {
    pending?.();
    pending = undefined;
  };
  for (const part of sentences(text)) {
    if (signal.aborted) break;
    spoke = (await utter(part, language, signal, began)) || spoke;
  }
  return spoke;
}

function utter(text: string, language: Language, signal: AbortSignal, onStart: () => void): Promise<boolean> {
  const engine = synthesis();
  if (!engine) return Promise.resolve(false);
  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = RATE;
    utterance.volume = volume;
    utterance.lang = BCP47[language];
    const voice = findVoice(language);
    if (voice) utterance.voice = voice;
    let started = false;
    let idleChecks = 0;

    const finish = (ok: boolean) => {
      clearInterval(watch);
      clearTimeout(limit);
      signal.removeEventListener("abort", abort);
      utterance.onend = null;
      utterance.onerror = null;
      resolve(ok);
    };
    const abort = () => {
      engine.cancel();
      finish(started);
    };
    // Some browsers drop the end event, so watch the engine as well.
    const watch = setInterval(() => {
      idleChecks = engine.speaking || engine.pending ? 0 : idleChecks + 1;
      if (idleChecks >= 6) finish(started);
    }, 250);
    const limit = setTimeout(abort, 5_000 + text.length * 150);

    utterance.onstart = () => {
      started = true;
      onStart();
    };
    utterance.onend = () => finish(true);
    utterance.onerror = () => finish(false);
    signal.addEventListener("abort", abort);
    engine.speak(utterance);
  });
}
