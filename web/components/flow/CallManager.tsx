"use client";

import type { ReactNode } from "react";
import { TrafficLights } from "./Desktop";
import { Icon, Person } from "./Icon";

export type Focus = "recents" | "call" | "arrival" | "thread";

export interface FlowMessage {
  id: string;
  text: string;
  language: string;
  action: ReactNode;
}

// Made-up people. They are scenery: out of focus and not reachable.
const RECENTS = [
  { name: "Aai", note: "mobile", time: "Yesterday" },
  { name: "Rohan", note: "mobile", time: "Yesterday", missed: true },
  { name: "Society Office", note: "landline", time: "Friday" },
  { name: "Meera Tai", note: "mobile", time: "Friday" },
  { name: "Gas Agency", note: "landline", time: "Thursday", missed: true },
  { name: "Imran", note: "mobile", time: "Wednesday" },
  { name: "Clinic", note: "landline", time: "Tuesday" },
];
const CHATS = [
  { name: "Aai", note: "Call me when you reach home", time: "9:12 am" },
  { name: "Rohan", note: "Match at six, do not be late", time: "8:40 am" },
  { name: "Society Office", note: "Water supply off on Sunday", time: "Friday" },
  { name: "Meera Tai", note: "Sent the recipe you asked for", time: "Friday" },
];
const PINNED = ["Aai", "Rohan", "Imran"];
const TONES = ["a", "b", "c", "d"];

function Initial({ name, size }: { name: string; size: number }) {
  return (
    <span
      className="os-initial"
      data-tone={TONES[name.length % TONES.length]}
      style={{ width: size, height: size, fontSize: size * 0.42 }}
    >
      {name.slice(0, 1)}
    </span>
  );
}

function Search() {
  return (
    <span className="os-search" aria-hidden="true">
      <Icon name="search" size={15} /> Search
    </span>
  );
}

/** The caller's phone: recent calls, and messages. Only JanSeva is ever in focus. */
export function CallManager({
  focus,
  messages,
  preview,
  onCall,
  onOpenThread,
  onRestart,
}: {
  focus: Focus;
  messages: FlowMessage[];
  /** First words of the newest message. */
  preview: string | null;
  onCall: () => void;
  onOpenThread: () => void;
  onRestart?: () => void;
}) {
  const calling = focus === "recents";
  const inMessages = focus === "arrival" || focus === "thread";
  const reading = focus === "thread";

  return (
    <div className="os-stage" data-focus={focus} inert={focus === "call"}>
      <section className="os-window os-contacts" aria-labelledby="os-recents" inert={inMessages}>
        <div className="os-side">
          <TrafficLights />
          <div className="os-soft" aria-hidden="true">
            <span className="os-side-on">Recents</span>
            <span>Contacts</span>
            <span>Favourites</span>
            <span>Voicemail</span>
          </div>
        </div>
        <div className="os-recents">
          <h1 id="os-recents">Recents</h1>
          <div className="os-soft">
            <Search />
          </div>
          <div className="os-rows">
            <button type="button" className="os-row os-row-on" onClick={onCall} aria-label="JanSeva, call">
              <Person size={40} />
              <span className="os-row-text">
                <b>JanSeva</b>
                <span>government forms</span>
              </span>
              <span className="os-row-call">
                <Icon name="phone" size={20} />
              </span>
            </button>
            <div className="os-soft" aria-hidden="true">
              {RECENTS.map((row) => (
                <div key={row.name} className="os-row" data-missed={row.missed || undefined}>
                  <Initial name={row.name} size={40} />
                  <span className="os-row-text">
                    <b>{row.name}</b>
                    <span>{row.note}</span>
                  </span>
                  <span className="os-row-time">{row.time}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="os-card">
          <Person size={104} />
          <h2>JanSeva</h2>
          <p>Government forms, by phone</p>
          <div className="os-actions">
            <span className="os-soft" aria-hidden="true">
              <i>
                <Icon name="message" />
              </i>
              message
            </span>
            <span className="os-action-call">
              <button type="button" onClick={onCall} aria-label="Call JanSeva">
                <Icon name="phone" size={26} />
              </button>
              call
              {calling && (
                <span className="os-here" aria-hidden="true">
                  <svg width="84" height="52" viewBox="0 0 84 52" fill="none" stroke="currentColor" strokeWidth="2.400" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M80 44C56 46 28 36 8 12" />
                    <path d="M10 30 8 12l18 3" />
                  </svg>
                  <b>Call here</b>
                </span>
              )}
            </span>
            <span className="os-soft" aria-hidden="true">
              <i>
                <Icon name="video" />
              </i>
              video
            </span>
            <span className="os-soft" aria-hidden="true">
              <i>
                <Icon name="mail" />
              </i>
              mail
            </span>
          </div>
          <dl className="os-facts">
            <div>
              <dt>speaks</dt>
              <dd>
                English, <span lang="hi">हिंदी</span>, <span lang="mr">मराठी</span>
              </dd>
            </div>
            <div>
              <dt>helps with</dt>
              <dd>Income certificate, domicile certificate, ration card</dd>
            </div>
          </dl>
        </div>
        {calling && (
          <span className="os-here os-here-phone" aria-hidden="true">
            <svg width="62" height="46" viewBox="0 0 62 46" fill="none" stroke="currentColor" strokeWidth="2.400" strokeLinecap="round" strokeLinejoin="round">
              <path d="M4 38c22 2 42-8 52-30" />
              <path d="M40 10 56 8l3 16" />
            </svg>
            <b>Call here</b>
          </span>
        )}
      </section>

      <section className="os-window os-messages" data-reading={reading || undefined} aria-labelledby="os-messages-title" inert={!inMessages}>
        <div className="os-chats">
          <div className="os-chats-top">
            <TrafficLights />
            <span className="os-soft" aria-hidden="true">
              <Icon name="compose" size={18} />
            </span>
          </div>
          <h1 id="os-messages-title">Messages</h1>
          <div className="os-soft" aria-hidden="true">
            <Search />
            <div className="os-pinned">
              {PINNED.map((name) => (
                <span key={name}>
                  <Initial name={name} size={58} />
                  {name}
                </span>
              ))}
            </div>
          </div>
          <div className="os-rows">
            {preview !== null && (
              <button type="button" className="os-chat os-row-on" onClick={onOpenThread}>
                {!reading && <i className="os-dot" aria-label="Unread" />}
                <Person size={42} />
                <span className="os-row-text">
                  <b>JanSeva</b>
                  <span>{preview}</span>
                </span>
              </button>
            )}
            <div className="os-soft" aria-hidden="true">
              {CHATS.map((row) => (
                <div key={row.name} className="os-chat">
                  <Initial name={row.name} size={42} />
                  <span className="os-row-text">
                    <b>{row.name}</b>
                    <span>{row.note}</span>
                  </span>
                  <span className="os-row-time">{row.time}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="os-thread">
          <header className="os-thread-head">
            {reading ? (
              <>
                <span className="os-thread-to">To:</span>
                <span className="os-thread-face">
                  <Person size={46} />
                </span>
                <h2>JanSeva</h2>
              </>
            ) : null}
          </header>
          <div className="os-bubbles" aria-live="polite">
            {reading ? (
              <>
                <p className="os-when">Text Message, Today</p>
                {messages.map((message) => (
                  <div key={message.id} className="os-message" lang={message.language}>
                    <p className="os-bubble">{message.text}</p>
                    {message.action}
                  </div>
                ))}
              </>
            ) : (
              <p className="os-none">No conversation selected</p>
            )}
          </div>
          <footer className="os-compose">
            {onRestart ? (
              <button type="button" className="os-blue" onClick={onRestart}>
                <Icon name="phone" size={18} /> New call
              </button>
            ) : (
              <span className="os-soft" aria-hidden="true">
                <Icon name="plus" size={18} />
                <span>Text Message</span>
              </span>
            )}
          </footer>
        </div>
      </section>

      <div className="os-tabs" aria-hidden="true">
        <span data-on={!reading || undefined}>
          <Icon name="phone" />
          Recents
        </span>
        <span data-on={reading || undefined}>
          <Icon name="message" />
          Messages
        </span>
      </div>
    </div>
  );
}

/** A link inside a message, shown as the preview card phones make of it. */
export function LinkCard({
  title,
  host,
  icon,
  tapping,
  onClick,
}: {
  title: string;
  host: string;
  icon: "file" | "download";
  tapping?: boolean;
  onClick: () => void;
}) {
  return (
    <button type="button" className="os-link" data-tap={tapping || undefined} onClick={onClick}>
      <span className="os-link-picture">
        <Icon name={icon} size={44} />
      </span>
      <span className="os-link-text">
        <b>{title}</b>
        <span>{host}</span>
      </span>
      {tapping && <span className="os-tap" aria-hidden="true" />}
    </button>
  );
}
