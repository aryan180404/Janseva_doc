"use client";

import { useEffect, useState, type ReactNode } from "react";
import { DemoVideo } from "./DemoVideo";
import { Icon, type IconName } from "./Icon";

function useClock(): Date | null {
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => {
    const tick = () => setNow(new Date());
    tick();
    const timer = setInterval(tick, 10_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

const MENUS = ["File", "Edit", "View", "Window", "Help"];
const DOCK: { name: IconName; tone: string }[] = [
  { name: "phone", tone: "green" },
  { name: "message", tone: "green" },
  { name: "person", tone: "sand" },
  { name: "mail", tone: "blue" },
  { name: "video", tone: "grey" },
  { name: "file", tone: "white" },
];

/** Own artwork: broad petals of colour, like a computer's default wallpaper. */
function Wallpaper() {
  return (
    <svg className="os-wallpaper" aria-hidden="true" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id="w-sky" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2b6fc4" />
          <stop offset="1" stopColor="#16396f" />
        </linearGradient>
        <linearGradient id="w-a" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ffd166" />
          <stop offset="0.5" stopColor="#f79334" />
          <stop offset="1" stopColor="#c9401f" />
        </linearGradient>
        <linearGradient id="w-b" x1="1" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffb347" />
          <stop offset="0.6" stopColor="#ee6c2d" />
          <stop offset="1" stopColor="#8f2a3b" />
        </linearGradient>
        <linearGradient id="w-c" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#e7562c" />
          <stop offset="1" stopColor="#ffd98a" />
        </linearGradient>
      </defs>
      <rect width="1600" height="1000" fill="url(#w-sky)" />
      <path d="M-100 760C180 420 420 180 900 60c-120 260-60 520 120 700S1240 1010 1300 1100H-100Z" fill="url(#w-a)" />
      <path d="M760 1080C700 720 900 320 1420 120c180-70 300-90 360-80v1060Z" fill="url(#w-b)" />
      <path d="M180 1080C240 760 520 520 980 440c-60 180 40 420 300 660Z" fill="url(#w-c)" opacity="0.92" />
      <path d="M1040 1080c40-260 220-480 640-620v640Z" fill="#f9a03f" opacity="0.55" />
    </svg>
  );
}

/** The caller's computer (or phone): menu bar with Home, wallpaper and dock around whatever is open. */
export function Desktop({
  app,
  onHome,
  atHome,
  dock,
  children,
}: {
  app: string;
  onHome: () => void;
  atHome: boolean;
  dock: boolean;
  children: ReactNode;
}) {
  const now = useClock();
  return (
    <div className="os">
      <Wallpaper />
      <header className="os-bar">
        <button type="button" className="os-home" onClick={onHome} aria-current={atHome ? "page" : undefined}>
          <Icon name="home" size={22} />
          Home
        </button>
        <strong aria-hidden="true">{app}</strong>
        <span className="os-menus" aria-hidden="true">
          {MENUS.map((menu) => (
            <span key={menu}>{menu}</span>
          ))}
        </span>
        <span className="os-clock" aria-hidden="true">
          {now?.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })}{" "}
          <b>{now?.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</b>
        </span>
      </header>
      {children}
      {atHome && <DemoVideo />}
      {dock && (
        <div className="os-dock" aria-hidden="true">
          {DOCK.map((item) => (
            <span key={item.name} data-tone={item.tone}>
              <Icon name={item.name} size={28} />
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function TrafficLights() {
  return (
    <span className="os-lights" aria-hidden="true">
      <i />
      <i />
      <i />
    </span>
  );
}
