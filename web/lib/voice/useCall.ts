"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "../api";
import type { Application, NextQuestionResult } from "../types";
import type { Run } from "../useApplication";
import { BargeInDetector, LONG_SILENCE_MS, isEcho, rms } from "./audio";
import type { Voice } from "./hooks";
import { browserCanRecognise, canRecord, listen, type Listening } from "./listen";
import { isMuted, openMic, type Mic } from "./mic";
import { MAX_VOICE_FAILURES, delay, speakAloud, stopSpeaking, waitForQuiet } from "./speak";

export type CallPhase = "idle" | "starting" | "speaking" | "listening" | "transcribing" | "thinking";

export interface CallState {
  phase: CallPhase;
  /** The last thing the citizen was heard to say. */
  transcript: string | null;
  /** Something went wrong. */
  notice: string | null;
}

interface CallSource {
  latest: () => Application | null;
  isBusy: () => boolean;
  run: Run;
  apply: (next: Application) => void;
  voice: Voice;
  onTurn: (turn: NextQuestionResult) => void;
}

interface ActiveCall {
  controller: AbortController;
  listening: Listening | null;
  endRequested: boolean;
  mic: Mic | null;
}

/** Audio kept while the assistant speaks, so the start of an interruption is not lost. */
const BARGE_BUFFER_MS = 700;

/** Listens during playback. `stop` returns the captured audio if the citizen cut in, otherwise null. */
export function watchForInterruption(mic: Mic, onInterrupt: () => void) {
  const detector = new BargeInDetector();
  const blocks: Float32Array[] = [];
  let kept = 0;
  let interrupted = false;
  const unsubscribe = mic.subscribe((data) => {
    const duration = (data.length / mic.rate) * 1000;
    blocks.push(data);
    kept += duration;
    while (kept > BARGE_BUFFER_MS && blocks.length > 1) kept -= (blocks.shift()!.length / mic.rate) * 1000;
    if (!interrupted && detector.push(rms(data), duration)) {
      interrupted = true;
      onInterrupt();
    }
  });
  return {
    playbackStarted: () => detector.restart(),
    stop(): Float32Array[] | null {
      unsubscribe();
      return interrupted ? blocks : null;
    },
  };
}

/** Answers people give with pauses in them. */
const PAUSED_ANSWERS = new Set(["address", "previous_address", "mobile", "pincode"]);
const MAX_SILENT_TURNS = 3;
const MAX_FAILURES = 3;

const assistantMessages = (application: Application) =>
  application.conversation.filter((message) => message.role === "assistant");

const IDLE: CallState = { phase: "idle", transcript: null, notice: null };

/**
 * Hands-free loop standing in for a phone call: speak the latest assistant message, record until silence,
 * transcribe, send, repeat. With a server speech engine the microphone stays open and the citizen can always talk
 * over the assistant.
 */
export function useCall(source: CallSource, promptCount: number) {
  const [state, setState] = useState<CallState>(IDLE);
  const sourceRef = useRef(source);
  const callRef = useRef<ActiveCall | null>(null);
  useEffect(() => {
    sourceRef.current = source;
  });

  const finish = useCallback((notice: string | null) => {
    const call = callRef.current;
    if (!call) return;
    callRef.current = null;
    call.controller.abort();
    call.listening?.cancel();
    call.mic?.close();
    call.mic = null;
    stopSpeaking();
    setState((now) => ({ ...now, phase: "idle", notice }));
  }, []);

  useEffect(() => () => finish(null), [finish]);

  // A new prompt (after an upload or a typed answer) interrupts listening, unless someone is talking.
  useEffect(() => {
    const listening = callRef.current?.listening;
    if (listening && !listening.heardSpeech()) listening.cancel();
  }, [promptCount]);

  async function converse(call: ActiveCall) {
    const { signal } = call.controller;
    const current = () => callRef.current === call;
    const update = (patch: Partial<CallState>) => {
      if (current()) setState((now) => ({ ...now, ...patch }));
    };
    const end = (notice: string | null) => {
      if (current()) finish(notice);
    };

    const engines = await sourceRef.current.voice.refresh();
    if (!current()) return;
    let serverStt = canRecord() ? engines.stt : null;
    let serverTts = engines.tts !== null;
    if (!serverStt && !browserCanRecognise()) {
      end("A call needs voice input, but there is no speech service and this browser cannot recognise speech.");
      return;
    }

    let spoken = 0;
    let repeat = true;
    let silentTurns = 0;
    let failures = 0;
    let voiceFailures = 0;
    let echoedLast = false;

    if (serverStt) {
      try {
        const mic = await openMic();
        if (!current()) return mic.close();
        call.mic = mic;
      } catch {
        // The first turn reports why the microphone cannot be used.
      }
    }

    while (current()) {
      const application = sourceRef.current.latest();
      if (!application) return end("The application is no longer loaded.");
      const prompts = assistantMessages(application);

      let seed: Float32Array[] | null = null;
      let spokenText = "";
      if (repeat || prompts.length > spoken) {
        if (prompts.length > spoken && !repeat) silentTurns = 0;
        spoken = prompts.length;
        repeat = false;
        const prompt = prompts.at(-1);
        if (prompt) {
          update({ phase: "speaking" });
          spokenText = prompt.text;
          const watching = call.mic && serverStt ? watchForInterruption(call.mic, stopSpeaking) : null;
          const result = await speakAloud(prompt.text, application.language, serverTts, watching?.playbackStarted);
          seed = watching?.stop() ?? null;
          if (!current()) return;
          if (result.engine === "server" && !result.serverUnavailable) voiceFailures = 0;
          if (result.serverUnavailable && (voiceFailures += 1) >= MAX_VOICE_FAILURES) {
            serverTts = false;
            sourceRef.current.voice.drop("tts");
          }
        }
      }

      if (call.endRequested || application.stage === "confirmed") return end(null);

      // After an interruption, record at once: waiting would cut off the citizen's words.
      if (!seed) await waitForQuiet(signal);
      if (!current()) return;
      // Something new arrived while speaking: say that before listening.
      const now = sourceRef.current.latest();
      if (!now || assistantMessages(now).length > spoken) continue;

      update({ phase: "starting" });
      call.listening = listen({
        language: now.language,
        server: serverStt,
        mic: call.mic,
        seed,
        // Leave more time while the citizen is fetching a document.
        noSpeechMs: now.stage === "documents" ? 15_000 : 8_000,
        endSilenceMs: PAUSED_ANSWERS.has(now.pending_field_id ?? "") ? LONG_SILENCE_MS : undefined,
        onPhase: (phase) => update({ phase }),
        onPartial: (transcript) => update({ transcript }),
      });
      const result = await call.listening.result;
      call.listening = null;
      if (!current()) return;

      if (result.kind === "stopped") continue;
      const echo = result.kind === "text" && seed !== null && isEcho(result.text, spokenText);
      const echoedBefore = echoedLast;
      echoedLast = echo;

      if (result.kind === "silence" && isMuted()) continue;
      if (result.kind === "silence") {
        silentTurns += 1;
        if (silentTurns >= MAX_SILENT_TURNS) return end(null);
        repeat = true;
      } else if (result.kind === "server-unavailable") {
        serverStt = null;
        call.mic?.close();
        call.mic = null;
        sourceRef.current.voice.drop("stt");
        if (!browserCanRecognise()) return end("The speech service is unavailable and this browser has no fallback.");
        repeat = true;
      } else if (result.kind === "unavailable") {
        return end(result.message);
      } else if (result.kind === "error") {
        failures += 1;
        if (failures >= MAX_FAILURES) return end(`${result.message} The call ended.`);
        update({ notice: `${result.message} Please say that again.` });
        await delay(1_000, signal);
      } else if (echo) {
        // Our own voice cut the question off: ask it again without comment, but only once in a row.
        repeat = !echoedBefore;
      } else {
        silentTurns = 0;
        update({ phase: "thinking", transcript: result.text, notice: null });
        while (current() && sourceRef.current.isBusy()) await delay(200, signal);
        if (!current()) return;
        const failure = await sourceRef.current.run("chat", async () => {
          const turn = await api.nextQuestion(now.id, result.text, "voice");
          sourceRef.current.apply(turn.application);
          sourceRef.current.onTurn(turn);
          if (turn.end_call) call.endRequested = true;
        });
        if (!current()) return;
        if (failure) {
          failures += 1;
          if (failures >= MAX_FAILURES) return end(`${failure} The call ended.`);
          update({ notice: failure });
          repeat = true;
        } else {
          failures = 0;
        }
      }
    }
  }

  function start() {
    if (callRef.current) return;
    const call: ActiveCall = { controller: new AbortController(), listening: null, endRequested: false, mic: null };
    callRef.current = call;
    setState({ ...IDLE, phase: "starting" });
    converse(call).catch((error) => {
      if (callRef.current === call) finish(`${errorMessage(error)} The call ended.`);
    });
  }

  return {
    ...state,
    active: state.phase !== "idle",
    start,
    end: () => finish(null),
    /** While speaking: stop talking and listen. While listening: the citizen has finished. */
    skip: () => {
      if (callRef.current?.listening) callRef.current.listening.finish();
      else stopSpeaking();
    },
    /** A typed answer can also end the call. */
    requestEnd: () => {
      if (callRef.current) callRef.current.endRequested = true;
    },
  };
}

export type Call = ReturnType<typeof useCall>;
