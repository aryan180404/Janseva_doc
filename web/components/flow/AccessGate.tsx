"use client";

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { LOCKED_EVENT, setAccessCode } from "@/lib/api";

/** Only on a public site: asks for the access code when the server refuses without one. */
export function AccessGate({ children }: { children: ReactNode }) {
  const [locked, setLocked] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const lock = () => setLocked(true);
    window.addEventListener(LOCKED_EVENT, lock);
    return () => window.removeEventListener(LOCKED_EVENT, lock);
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = inputRef.current?.value.trim();
    if (!code) return;
    setAccessCode(code);
    window.location.reload();
  }

  if (!locked) return children;
  return (
    <div className="jv">
      <form className="jv-code" onSubmit={submit}>
        <h1>JanSeva</h1>
        <label htmlFor="access-code">Enter the access code you were given</label>
        <input id="access-code" ref={inputRef} autoComplete="off" autoFocus />
        <button type="submit" className="jv-primary">
          Continue
        </button>
      </form>
    </div>
  );
}