"use client";

import { useCallback, useSyncExternalStore } from "react";

// Only non-personal conveniences are kept in the browser: the last application id and the speech toggle.
export const LAST_APPLICATION_KEY = "janseva.applicationId";
export const SPEAK_REPLIES_KEY = "janseva.speakReplies";

const CHANGE_EVENT = "janseva:storage";

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function writeStored(key: string, value: string | null): void {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // Private window or blocked storage: the URL still carries the application id.
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

export function useStored(key: string): string | null {
  const getSnapshot = useCallback(() => read(key), [key]);
  return useSyncExternalStore(subscribe, getSnapshot, () => null);
}
