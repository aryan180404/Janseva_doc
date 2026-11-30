"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Icon, Person, type IconName } from "./Icon";

export type Activity = "idle" | "speaking" | "listening" | "thinking";

export const clock = (seconds: number) =>
  `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;

const BARS = Array.from({ length: 34 }, (_, i) => 0.25 + 0.75 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.6)));

/** The sound of the call, as a row of fine bars. */
export function VoiceBars({ activity, count = 34 }: { activity: Activity; count?: number }) {
  return (
    <span className="os-bars" data-activity={activity} aria-hidden="true">
      {BARS.slice(0, count).map((peak, i) => (
        <i key={i} style={{ height: `${peak * 100}%`, animationDelay: `${((i * 7) % 11) * -0.12}s` }} />
      ))}
    </span>
  );
}

function Key({
  icon,
  label,
  red,
  ...button
}: { icon: IconName; label: string; red?: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <span className="os-key">
      <button type="button" aria-label={label} data-red={red || undefined} {...button}>
        <Icon name={icon} size={34} />
      </button>
      <span aria-hidden="true">{label}</span>
    </span>
  );
}

const DIGITS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];

/** The phone call itself, full screen on a phone. */
export function CallCard({
  ringing,
  seconds,
  activity,
  lines,
  heard,
  problem,
  muted,
  speaker,
  onMute,
  onSpeaker,
  onDigit,
  onSkip,
  onEnd,
  onRetry,
}: {
  ringing: boolean;
  seconds: number;
  activity: Activity;
  lines: { language: string; text: string }[];
  heard: string | null;
  problem: string | null;
  muted: boolean;
  speaker: boolean;
  onMute: () => void;
  onSpeaker: () => void;
  onDigit: (digit: number) => void;
  onSkip: () => void;
  onEnd: () => void;
  onRetry: () => void;
}) {
  const [captions, setCaptions] = useState(true);
  const [open, setOpen] = useState<"more" | "keypad" | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => boxRef.current?.focus({ preventScroll: true }), []);

  return (
    <div ref={boxRef} tabIndex={-1} className="os-phone" role="dialog" aria-modal="true" aria-labelledby="os-call-name">
      <div className="os-island" aria-hidden="true">
        {!ringing && !problem && <i />}
      </div>
      <div className="os-phone-top">
        <p role="status">
          {problem
            ? "Call ended"
            : ringing
              ? "Calling…"
              : muted
                ? `${clock(seconds)}, muted`
                : clock(seconds)}
        </p>
        <h2 id="os-call-name">JanSeva</h2>
        <p>Government forms</p>
      </div>

      <div className="os-phone-middle">
        {problem ? (
          <p className="os-phone-problem" role="alert">
            {problem}
          </p>
        ) : open === "keypad" ? (
          <div className="os-keypad">
            {DIGITS.map((digit) => (
              <button
                key={digit}
                type="button"
                onClick={() => {
                  onDigit(Number(digit) || 0);
                  if ("123".includes(digit)) setOpen(null);
                }}
              >
                {digit}
              </button>
            ))}
          </div>
        ) : (
          <>
            <Person size={96} />
            <VoiceBars activity={ringing ? "idle" : activity} />
            {captions && (
              <div className="os-captions" aria-live="polite">
                {lines.map((line) => (
                  <p key={line.text} lang={line.language}>
                    {line.text}
                  </p>
                ))}
                {heard && <p className="os-heard">{heard}</p>}
              </div>
            )}
          </>
        )}
      </div>

      {problem ? (
        <div className="os-keys os-keys-two">
          <Key icon="hangup" label="Close" red onClick={onEnd} />
          <Key icon="phone" label="Call again" data-green="" onClick={onRetry} />
        </div>
      ) : (
        <div className="os-keys">
          <Key icon="speaker" label="Speaker" aria-pressed={speaker} onClick={onSpeaker} />
          <Key icon="video" label="FaceTime" disabled />
          <Key icon="mute" label="Mute" aria-pressed={muted} onClick={onMute} />
          <span className="os-more">
            {open === "more" && (
              <span className="os-menu">
                <button type="button" aria-pressed={captions} onClick={() => setCaptions(!captions)}>
                  {captions ? "Hide captions" : "Show captions"}
                </button>
                <button
                  type="button"
                  disabled={activity !== "speaking" && activity !== "listening"}
                  onClick={() => {
                    setOpen(null);
                    onSkip();
                  }}
                >
                  {activity === "listening" ? "I have finished speaking" : "Skip what is being said"}
                </button>
              </span>
            )}
            <Key icon="more" label="More" aria-expanded={open === "more"} onClick={() => setOpen(open === "more" ? null : "more")} />
          </span>
          <Key icon="hangup" label="End" red onClick={onEnd} />
          <Key icon="keypad" label="Keypad" aria-pressed={open === "keypad"} onClick={() => setOpen(open === "keypad" ? null : "keypad")} />
        </div>
      )}
    </div>
  );
}

/** The same call, minimised to a corner while the form is open. */
export function FloatingCall({
  active,
  activity,
  seconds,
  line,
  lineLanguage,
  heard,
  problem,
  muted,
  labels,
  sending,
  documentsLeft,
  onType,
  onTyping,
  onDocuments,
  onMute,
  onEnd,
  onResume,
}: {
  active: boolean;
  activity: Activity;
  seconds: number;
  line: string | null;
  lineLanguage: string;
  heard: string | null;
  problem: string | null;
  muted: boolean;
  labels: { listening: string; speaking: string; thinking: string; paused: string; resume: string; youSaid: string; mute: string; unmute: string; endCall: string; transcript: string; typeAnswer: string; send: string; documents: string };
  sending: boolean;
  documentsLeft: number;
  onType: (text: string) => void;
  /** The box has the cursor: the microphone should not hear the keyboard. */
  onTyping: (typing: boolean) => void;
  onDocuments: () => void;
  onMute: () => void;
  onEnd: () => void;
  onResume: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = inputRef.current?.value.trim();
    if (!text || sending) return;
    onType(text);
    if (inputRef.current) inputRef.current.value = "";
  }

  const state = !active
    ? labels.paused
    : activity === "listening"
      ? labels.listening
      : activity === "speaking"
        ? labels.speaking
        : labels.thinking;
  return (
    <div className="os-corner">
    <aside className="os-hud" aria-label="JanSeva call">
      <div className="os-hud-main">
        <Person size={46} />
        <div className="os-hud-info">
          <p>
            <b>JanSeva</b>
            <span role="status">
              {active ? `${clock(seconds)}, ${state}` : state}
            </span>
          </p>
          <VoiceBars activity={active ? activity : "idle"} />
        </div>
      </div>
      <div className="os-hud-actions">
        {active ? (
          <>
            <button type="button" aria-pressed={muted} onClick={onMute}>
              <Icon name="mute" size={18} />
              <span>{muted ? labels.unmute : labels.mute}</span>
            </button>
            <button type="button" className="os-hud-end" onClick={onEnd}>
              {labels.endCall}
            </button>
          </>
        ) : (
          <button type="button" className="os-hud-resume" onClick={onResume}>
            <Icon name="phone" size={18} />
            {labels.resume}
          </button>
        )}
      </div>
    </aside>
    <section className="os-transcript" aria-label={labels.transcript}>
      <div className="os-transcript-talk" aria-live="polite">
        {problem ? (
          <p className="os-transcript-problem" role="alert">
            {problem}
          </p>
        ) : (
          line && (
            <p lang={lineLanguage}>
              <b>JanSeva</b>
              {line}
            </p>
          )
        )}
        {heard && (
          <p>
            <b>{labels.youSaid}</b>
            {heard}
          </p>
        )}
      </div>
      <form className="os-type" onSubmit={submit}>
        <button type="button" className="os-clip" onClick={onDocuments} aria-label={labels.documents}>
          <Icon name="clip" size={22} />
          {documentsLeft > 0 && <i>{documentsLeft}</i>}
        </button>
        <input
          ref={inputRef}
          name="answer"
          autoComplete="off"
          enterKeyHint="send"
          placeholder={labels.typeAnswer}
          aria-label={labels.typeAnswer}
          onFocus={() => onTyping(true)}
          onBlur={() => onTyping(false)}
        />
        <button type="submit" className="os-send" aria-label={labels.send} disabled={sending}>
          <Icon name="up" size={20} />
        </button>
      </form>
    </section>    </div>
  );
}
