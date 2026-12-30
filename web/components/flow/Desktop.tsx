"use client";

import { useEffect, useState, type ReactNode } from "react";
import { DemoVideo } from "./DemoVideo";
import { Icon, type IconName } from "./Icon";
import { MeetTheMaker } from "./MeetTheMaker";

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

/** Own artwork: layered blue waves, like a computer's default wallpaper. */
function Wallpaper() {
  // eslint-disable-next-line @next/next/no-img-element
  return <img className="os-wallpaper" src="/wallpaper.webp" alt="" width={2560} height={1440} fetchPriority="high" />;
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
      {atHome && <MeetTheMaker />}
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
