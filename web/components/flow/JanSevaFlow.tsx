"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { downloadPdf } from "@/lib/documents";
import { COPY, invite, visit } from "@/lib/flow/copy";
import { langOf } from "@/lib/format";
import { LAST_APPLICATION_KEY, writeStored } from "@/lib/storage";
import { useApplication, useServices } from "@/lib/useApplication";
import { LANGUAGE_QUESTION } from "@/lib/voice/choose";
import { useVoiceStatus } from "@/lib/voice/hooks";
import { setMuted as muteMic } from "@/lib/voice/mic";
import { prepare, setSpeaker as speakerOn, spokenParts, stopSpeaking } from "@/lib/voice/speak";
import { useCall } from "@/lib/voice/useCall";
import { useVoiceStart } from "@/lib/voice/useVoiceStart";
import { CallCard, FloatingCall, type Activity } from "./CallCard";
import { CallManager, LinkCard, type Focus, type FlowMessage } from "./CallManager";
import { Dashboard } from "./Dashboard";
import { Desktop } from "./Desktop";
import { Icon, Person } from "./Icon";
import { previewApplication } from "./preview";

/** manager: recent calls. call: on the phone. arrival: the message lands. thread: it opens. tap: its link is pressed. */
type Scene = "manager" | "call" | "arrival" | "thread" | "tap" | "dashboard" | "submitted" | "visit";

const RING_MS = 1_600;
/** How long each step of the message animation stays before the next one. */
const NEXT: Partial<Record<Scene, { scene: Scene; after: number }>> = {
  arrival: { scene: "thread", after: 2_400 },
  thread: { scene: "tap", after: 2_000 },
  tap: { scene: "dashboard", after: 1_500 },
  submitted: { scene: "visit", after: 5_000 },
};

const spokenOnly = (message: string | null) =>
  message?.replace(/,\s*or type your answer|\s*Type your answer instead\./g, "") ?? null;

export function JanSevaFlow() {
  const search = useSearchParams();
  const parameter = search.get("scene");
  const spokenIn = search.get("lang") === "hi" ? "hi" : "en";
  const previewing = process.env.NODE_ENV !== "production" ? parameter : null;

  const [scene, setScene] = useState<Scene>("manager");
  const [ringing, setRinging] = useState(false);
  const [applicationId, setApplicationId] = useState<string | null>(null);
  const [connectedAt, setConnectedAt] = useState<number | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [muted, setMutedState] = useState(false);
  const [speaker, setSpeakerState] = useState(true);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [typeError, setTypeError] = useState<string | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const ringRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const hungUpRef = useRef(false);
  const submittingRef = useRef(false);

  const { services, error: servicesError, reload: reloadServices } = useServices();
  const live = useApplication(applicationId);
  const { busy, run, apply, latest, isBusy, reload, failure } = live;
  const voice = useVoiceStatus();

  const sample =
    previewing && services ? previewApplication(services.find((s) => s.id === "ration_card") ?? services[0], previewing, spokenIn) : null;
  const application = sample ?? live.application;
  const service = services?.find((s) => s.id === application?.service_id) ?? null;
  const shown: Scene =
    previewing && ["documents", "mismatch", "ready"].includes(previewing)
      ? "dashboard"
      : previewing
        ? (previewing as Scene)
        : scene;

  // Details given in Hindi or Marathi are shown in English too. Each spelling belongs to one exact text.
  const [english, setEnglish] = useState<Record<string, { of: string; text: string }>>({});
  const unspelled = live.application
    ? Object.entries(live.application.fields)
        .filter(([id, f]) => f.value && /[ऀ-ॿ]/.test(f.value) && !f.english && english[id]?.of !== f.value)
        .map(([id, f]) => JSON.stringify([id, f.value]))
        .join("\n")
    : "";
  const liveId = live.application?.id;
  useEffect(() => {
    if (!unspelled || !liveId) return;
    let stale = false;
    const asked: Record<string, string> = Object.fromEntries(
      unspelled.split("\n").map((entry) => JSON.parse(entry) as [string, string]),
    );
    api.english(liveId).then(
      (found) => {
        if (stale) return;
        setEnglish((now) => {
          const next = { ...now };
          // A text without a spelling is remembered as it is, so it is not asked for again.
          for (const [id, of] of Object.entries(asked)) next[id] = { of, text: found[id] ?? "" };
          return next;
        });
      },
      () => {},
    );
    return () => {
      stale = true;
    };
  }, [unspelled, liveId]);

  const promptCount = application?.conversation.filter((m) => m.role === "assistant").length ?? 0;
  const call = useCall({ latest, isBusy, run, apply, voice, onTurn: () => {} }, promptCount);
  const voiceStart = useVoiceStart(
    async (serviceId, language, signal) => {
      // The caller has called, which the API records as consent.
      const created = await api.createApplication(serviceId, language);
      if (signal.aborted) return;
      writeStored(LAST_APPLICATION_KEY, created.id);
      setApplicationId(created.id);
      // Fetched during the closing line and the message, so the first question starts at once.
      const first = created.conversation.findLast((m) => m.role === "assistant");
      if (first && voice.tts) spokenParts(first.text).forEach((part) => prepare(part, language).catch(() => {}));
    },
    () => setScene("arrival"),
  );

  useEffect(() => () => clearTimeout(ringRef.current), []);

  const onCall = ringing || voiceStart.active || call.active || ["arrival", "thread", "tap"].includes(scene);
  useEffect(() => {
    if (!onCall || connectedAt === null) return;
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - connectedAt) / 1000)), 500);
    return () => clearInterval(timer);
  }, [onCall, connectedAt]);

  // The message animation plays itself; pressing a step moves on sooner.
  useEffect(() => {
    if (previewing) return;
    const next = NEXT[scene];
    if (!next) return;
    const timer = setTimeout(() => setScene(next.scene), next.after);
    return () => clearTimeout(timer);
  }, [scene, previewing]);

  // The form is open: carry on with the call there, unless the caller hung up meanwhile.
  const startRef = useRef(call.start);
  useEffect(() => {
    startRef.current = call.start;
  });
  const loaded = Boolean(live.application);
  useEffect(() => {
    if (scene === "dashboard" && loaded && !hungUpRef.current) startRef.current();
  }, [scene, loaded]);

  const { end: endCall } = call;
  const submit = useCallback(async () => {
    if (submittingRef.current) return;
    submittingRef.current = true;
    setSubmitError(null);
    endCall();
    // Let an answer that is still being understood finish first.
    while (isBusy()) await new Promise((resolve) => setTimeout(resolve, 150));
    const problem = await run("submit", async () => {
      const current = latest();
      if (current.status !== "confirmed") apply(await api.confirmApplication(current.id));
      apply(await api.generatePdf(current.id));
    });
    submittingRef.current = false;
    if (problem) setSubmitError(problem);
    else setScene("submitted");
  }, [apply, endCall, isBusy, latest, run]);

  // A clear spoken yes to the final check submits too, once the assistant has finished.
  const confirmed = live.application?.status === "confirmed";
  useEffect(() => {
    if (scene === "dashboard" && confirmed && !call.active && !submitError) void submit();
  }, [scene, confirmed, call.active, submitError, submit]);

  function mute(next: boolean) {
    muteMic(next);
    setMutedState(next);
  }

  function dial() {
    hungUpRef.current = false;
    mute(false);
    // Fetched while it rings, so the greeting starts the moment the call connects.
    LANGUAGE_QUESTION.forEach((line) => prepare(line.text, line.language).catch(() => {}));
    setSeconds(0);
    setConnectedAt(null);
    setApplicationId(null);
    setSubmitError(null);
    setPdfError(null);
    setScene("call");
    setRinging(true);
    ringRef.current = setTimeout(() => {
      setRinging(false);
      setConnectedAt(Date.now());
      voiceStart.start();
    }, RING_MS);
  }

  function hangUp() {
    hungUpRef.current = true;
    clearTimeout(ringRef.current);
    setRinging(false);
    voiceStart.end();
    call.end();
    if (scene === "call") setScene("manager");
  }

  /** Home ends whatever is going on. */
  function goHome() {
    hangUp();
    stopSpeaking();
    mute(false);
    setApplicationId(null);
    setScene("manager");
  }

  function resume() {
    hungUpRef.current = false;
    setConnectedAt(Date.now() - seconds * 1000);
    call.start();
  }

  /** A typed answer joins the same conversation as the spoken ones. */
  async function typed(text: string) {
    if (!application || previewing) return;
    stopSpeaking();
    while (isBusy()) await new Promise((resolve) => setTimeout(resolve, 100));
    const failed = await run("chat", async () => {
      const turn = await api.nextQuestion(application.id, text, "text");
      apply(turn.application);
      if (turn.end_call) call.requestEnd();
    });
    setTypeError(failed);
  }

  async function getPdf() {
    if (!application) return;
    setPdfError(null);
    try {
      await downloadPdf(application.id);
    } catch (error) {
      setPdfError(errorMessage(error));
    }
  }

  const phase = voiceStart.active ? voiceStart.phase : call.phase;
  const activity: Activity =
    phase === "speaking" || phase === "listening"
      ? phase
      : phase === "idle"
        ? "idle"
        : "thinking";

  const language = application?.language ?? "en";
  const copy = COPY[language];
  const messages: FlowMessage[] = [];
  if (application && service) {
    messages.push({
      id: "invite",
      language,
      text: invite(service, language),
      // Once submitted, the form is closed.
      action: shown === "visit" ? null : (
        <LinkCard
          icon="file"
          title={copy.openForm}
          host="janseva"
          tapping={shown === "tap"}
          onClick={() => setScene("dashboard")}
        />
      ),
    });
    if (shown === "visit") {
      messages.push({
        id: "visit",
        language,
        text: visit(service, language),
        action: (
          <>
            <LinkCard icon="download" title={copy.downloadPdf} host="janseva, PDF" onClick={() => void getPdf()} />
            {pdfError && (
              <p className="jv-error" role="alert">
                {pdfError}
              </p>
            )}
          </>
        ),
      });
    }
  }
  const newest = messages.at(-1)?.text ?? null;
  const focus: Focus =
    shown === "call" ? "call" : shown === "arrival" ? "arrival" : ["thread", "tap", "visit"].includes(shown) ? "thread" : "recents";
  const dashboardShown = shown === "dashboard" || shown === "submitted";

  const problem = shown === "call" && !ringing && !voiceStart.active ? spokenOnly(voiceStart.notice) : null;
  const lines = previewing === "call" ? [...LANGUAGE_QUESTION] : voiceStart.asked;

  const prompt = application?.conversation.findLast((m) => m.role === "assistant");
  // The final check reads every value aloud; they are already on the form, so show only the question.
  const line = !prompt
    ? null
    : application?.stage === "review"
      ? (prompt.text.match(/[^.?!।]+[.?!।]+/g) ?? [prompt.text]).slice(-2).join(" ").trim()
      : prompt.text;
  const appName = dashboardShown ? (service?.name.en ?? "JanSeva") : focus === "arrival" || focus === "thread" ? "Messages" : "Phone";

  const banner = (text: string, late: boolean, open: () => void) => (
    <button type="button" className="os-banner" data-late={late || undefined} onClick={open}>
      <span className="os-banner-icon">
        <Icon name="message" size={26} />
      </span>
      <span className="os-row-text">
        <b>JanSeva</b>
        <span lang={language}>{text}</span>
      </span>
      <Person size={40} />
    </button>
  );

  return (
    <div className="jv" data-scene={shown}>
      <Desktop app={appName} onHome={goHome} atHome={shown === "manager"} dock={!dashboardShown}>
        {!dashboardShown && (
          <CallManager
            focus={focus}
            messages={messages}
            preview={shown === "manager" || shown === "call" ? null : newest}
            onCall={dial}
            onOpenThread={() => setScene("thread")}
            onRestart={shown === "visit" ? goHome : undefined}
          />
        )}

        {shown === "call" && (
          <div className="os-call-layer">
            <CallCard
              ringing={ringing}
              seconds={seconds}
              activity={previewing ? "speaking" : activity}
              lines={lines.map((item) => ({ language: langOf(item.text, item.language), text: item.text }))}
              heard={voiceStart.heard}
              problem={problem}
              muted={muted}
              speaker={speaker}
              onMute={() => mute(!muted)}
              onSpeaker={() => {
                speakerOn(!speaker);
                setSpeakerState(!speaker);
              }}
              onDigit={voiceStart.press}
              onSkip={voiceStart.skip}
              onEnd={hangUp}
              onRetry={dial}
            />
          </div>
        )}

        {shown === "arrival" && newest && banner(newest, false, () => setScene("thread"))}

        {dashboardShown &&
          (application && service ? (
            <>
              <Dashboard
                application={application}
                service={service}
                busy={busy}
                run={run}
                isBusy={isBusy}
                english={english}
                apply={apply}
                callActive={call.active || Boolean(previewing)}
                onSubmit={() => void submit()}
                submitError={submitError}
              />
              {shown === "dashboard" && (
                <FloatingCall
                  active={call.active || Boolean(previewing)}
                  activity={previewing ? "listening" : activity}
                  seconds={seconds}
                  line={line}
                  lineLanguage={line ? langOf(line, language) : language}
                  heard={application.conversation.findLast((m) => m.role === "citizen")?.text ?? call.transcript}
                  problem={typeError ?? spokenOnly(call.notice) ?? failure?.message ?? null}
                  sending={busy === "chat"}
                  documentsLeft={application.validation.missing_documents.length}
                  onType={(text) => void typed(text)}
                  onTyping={(typing) => muteMic(typing || muted)}
                  onDocuments={() =>
                    document.getElementById("documents")?.scrollIntoView({ block: "center", behavior: "smooth" })
                  }
                  muted={muted}
                  labels={copy}
                  onMute={() => mute(!muted)}
                  onEnd={hangUp}
                  onResume={resume}
                />
              )}
            </>
          ) : (
            <div className="os-window jv-loading" role="status">
              <p>{failure?.message ?? servicesError ?? "Opening your form…"}</p>
              {(failure || servicesError) && (
                <button
                  type="button"
                  className="jv-primary"
                  onClick={() => {
                    void reload();
                    void reloadServices();
                  }}
                >
                  Try again
                </button>
              )}
            </div>
          ))}

        {shown === "submitted" && application && service && (
          <div className="os-call-layer">
            <div className="jv-done" role="status" lang={language}>
              <span className="jv-done-mark">
                <Icon name="check" size={56} />
              </span>
              <h2>{copy.submitted}</h2>
              <p>{copy.submittedNote}</p>
              <p className="jv-done-id">
                {copy.reference} {application.id}
              </p>
            </div>
            {banner(visit(service, language), true, () => setScene("visit"))}
          </div>
        )}
      </Desktop>
    </div>
  );
}