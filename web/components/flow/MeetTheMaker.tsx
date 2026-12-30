"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

export const PORTFOLIO = "https://aryanagarwalsportfolio.vercel.app";

/** The sticker's size, as in os.css. */
const W = 280;
const H = 54;
/** Under the sticker: a greeting in each language JanSeva speaks, a new one at every peel. */
const HELLO = [
  { text: "Hi!", lang: "en" },
  { text: "नमस्ते", lang: "hi" },
  { text: "नमस्कार", lang: "mr" },
];

type Point = { x: number; y: number };
/** Where the sticker's right end is. At rest it is a little loose; it never reaches the label. */
const REST = { x: W - 27, y: H / 2 - 9 };
const OPEN = { x: W - 118, y: H / 2 - 8 };
const FLAT = { x: W, y: H / 2 };

const toward = (pointer: Point): Point => ({
  x: W - 122 + 18 * Math.min(1, Math.max(0, pointer.x / W)),
  y: H / 2 + Math.min(H / 2, Math.max(-H / 2, pointer.y - H / 2)),
});

/** Paper folds halfway between where its end was and where it is now; the lifted part is mirrored in that crease. */
function fold(end: Point) {
  const dx = Math.max(0.5, W - end.x);
  // Never so steep that the crease would run along the sticker.
  const dy = Math.min(dx * 0.6, Math.max(dx * -0.6, H / 2 - end.y));
  const length = Math.hypot(dx, dy);
  const [nx, ny] = [dx / length, dy / length];
  const [mx, my] = [W - dx / 2, H / 2 - dy / 2];
  /** The part of the sticker between two distances from the crease. */
  const between = (from: number, to: number) =>
    `polygon(${[[from, -400], [from, 400], [to, 400], [to, -400]]
      .map(([n, t]) => `${(mx + nx * n - ny * t).toFixed(2)}px ${(my + ny * n + nx * t).toFixed(2)}px`)
      .join(",")})`;
  const offset = 2 * (mx * nx + my * ny);
  const mirror = [1 - 2 * nx * nx, -2 * nx * ny, -2 * nx * ny, 1 - 2 * ny * ny, offset * nx, offset * ny];
  const transform = `matrix(${mirror.map((n) => n.toFixed(4)).join(",")})`;
  return {
    front: { clipPath: between(-400, 0) },
    shade: { clipPath: between(0, 400), transform: `translate(-3px, 4px) ${transform}` },
    back: { clipPath: between(0, 400), transform },
    crease: { clipPath: between(-1, 1) },
  };
}
type Layer = keyof ReturnType<typeof fold>;
const LAYERS: Layer[] = ["front", "shade", "back", "crease"];
const RESTING = fold(REST);

/** A link to the portfolio: a sticker that peels toward the pointer and sticks down again when pressed. */
export function MeetTheMaker() {
  const layers = useRef<Partial<Record<Layer, HTMLSpanElement | null>>>({});
  const [peels, setPeels] = useState(0);
  const motion = useRef({ at: { ...REST }, speed: { x: 0, y: 0 }, to: REST, firm: false, frame: 0, last: 0, held: false });
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  /** A light spring, so the paper flops a little; pressing it down is firm. */
  function step(now: number) {
    const m = motion.current;
    const [pull, drag] = m.firm ? [1400, 70] : [240, 17];
    const seconds = Math.min(0.032, (now - m.last) / 1000);
    m.last = now;
    for (let i = 0; i < 4; i++) {
      for (const axis of ["x", "y"] as const) {
        m.speed[axis] += ((m.to[axis] - m.at[axis]) * pull - m.speed[axis] * drag) * (seconds / 4);
        m.at[axis] += m.speed[axis] * (seconds / 4);
      }
    }
    const still = Math.hypot(m.to.x - m.at.x, m.to.y - m.at.y) < 0.1 && Math.hypot(m.speed.x, m.speed.y) < 2;
    if (still) m.at = { ...m.to };
    const next = fold(m.at);
    for (const layer of LAYERS) Object.assign(layers.current[layer]?.style ?? {}, next[layer]);
    m.frame = still ? 0 : requestAnimationFrame(step);
  }

  function move(to: Point, firm = false) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const m = motion.current;
    // Covered up again: time for the next greeting.
    if (m.to === REST && to !== REST && m.frame === 0) setPeels((n) => n + 1);
    m.to = to;
    m.firm = firm;
    if (m.frame) return;
    m.last = performance.now();
    m.frame = requestAnimationFrame(step);
  }

  function hold(to: Point, firm = false) {
    motion.current.held = true;
    move(to, firm);
  }
  function release() {
    motion.current.held = false;
    move(REST);
  }
  function later(run: () => void, after: number) {
    timers.current.push(setTimeout(run, after));
  }

  useEffect(() => {
    // Left alone, the end lifts three times, far apart, and then stays put.
    for (const at of [3_000, 14_000, 32_000]) {
      later(() => {
        if (motion.current.held || document.hidden) return;
        move(OPEN);
        later(() => motion.current.held || move(REST), 1_100);
      }, at);
    }
    const [waiting, m] = [timers.current, motion.current];
    return () => {
      waiting.forEach(clearTimeout);
      cancelAnimationFrame(m.frame);
      m.frame = 0;
    };
  }, []);

  /** The pointer on the sticker itself, whatever its tilt and scale. */
  function on(event: PointerEvent): Point {
    return { x: event.nativeEvent.offsetX, y: event.nativeEvent.offsetY };
  }
  const rest = (event: PointerEvent | KeyboardEvent) =>
    event.currentTarget.matches(":focus-visible") ? hold(OPEN) : release();
  const hello = HELLO[Math.max(0, peels - 1) % HELLO.length];
  const layer = (name: Layer) => ({
    ref: (element: HTMLSpanElement | null) => void (layers.current[name] = element),
    className: `os-maker-${name}`,
    style: RESTING[name],
  });

  return (
    <a
      className="os-maker"
      href={PORTFOLIO}
      target="_blank"
      rel="noopener noreferrer"
      onPointerMove={(event) => event.pointerType === "touch" || event.buttons || hold(toward(on(event)))}
      onPointerDown={(event) => (event.pointerType === "touch" ? hold(toward(on(event))) : hold(FLAT, true))}
      onPointerUp={(event) => (event.pointerType === "touch" ? later(release, 700) : hold(toward(on(event))))}
      onPointerCancel={rest}
      onPointerLeave={(event) => event.pointerType === "touch" || rest(event)}
      onFocus={(event) => event.currentTarget.matches(":focus-visible") && hold(OPEN)}
      onBlur={release}
      onKeyDown={(event) => event.key === "Enter" && hold(FLAT, true)}
      onKeyUp={(event) => event.key === "Enter" && rest(event)}
    >
      <span className="os-maker-sticker">
        <span className="os-maker-under" lang={hello.lang} aria-hidden="true">
          {hello.text}
        </span>
        <span {...layer("front")}>
          <b>Meet the maker</b> <span>Aryan’s portfolio</span>
          <span className="sr-only"> (opens in a new tab)</span>
          <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
            <path d="M6 18 18 6M8 6h10v10" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span {...layer("shade")} aria-hidden="true" />
        </span>
        <span {...layer("back")} aria-hidden="true" />
        <span {...layer("crease")} aria-hidden="true" />
      </span>
    </a>
  );
}
